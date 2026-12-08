"""Publish Paqet configurations and units with rollback on failed activation."""

import hashlib
import json
import logging
import os
import stat
import subprocess
import time
from contextlib import contextmanager
from dataclasses import dataclass
from fcntl import LOCK_EX, LOCK_NB, flock
from pathlib import Path

from panel_common import Problem, atomic, unit

MAX_CONFIG = 256 * 1024
MAX_SNAPSHOT = MAX_CONFIG * 12 + 4096
SYSTEM_FAILURES = (OSError, Problem, subprocess.SubprocessError)
LOGGER = logging.getLogger(__name__)


def revision(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_text(path: Path, limit: int = MAX_CONFIG) -> str:
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise Problem("مسیر باید یک فایل تنظیمات معمولی باشد.")
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise Problem("حجم فایل تنظیمات از حد مجاز بیشتر است.")
    try:
        return data.decode("utf-8")
    except UnicodeError as error:
        raise Problem("فایل تنظیمات باید UTF-8 باشد.") from error


def read_record(path: Path) -> dict:
    try:
        data = json.loads(read_text(path, MAX_SNAPSHOT))
    except (ValueError, RecursionError) as error:
        raise Problem("محتوای فایل بازیابی معتبر نیست.") from error
    if not isinstance(data, dict):
        raise Problem("محتوای فایل بازیابی معتبر نیست.")
    return data


@contextmanager
def tunnel_write_lock(directory: Path):
    lock = os.open(
        directory / ".write.lock",
        os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK,
        0o600,
    )
    try:
        if not stat.S_ISREG(os.fstat(lock).st_mode):
            raise Problem("فایل قفل تنظیمات معتبر نیست.")
        try:
            flock(lock, LOCK_EX | LOCK_NB)
        except BlockingIOError as error:
            raise Problem(
                "عملیات دیگری روی تنظیمات تونل در حال اجراست. دوباره تلاش کنید."
            ) from error
        yield
    finally:
        os.close(lock)


def ensure_current(path: Path, expected: str) -> None:
    try:
        current = read_text(path)
    except FileNotFoundError as error:
        raise Problem("فایل تنظیمات دیگر در دسترس نیست.") from error
    if current != expected:
        raise Problem("فایل تغییر کرده است. تنظیمات را دوباره باز کنید.")


@dataclass(frozen=True)
class TunnelFiles:
    config: Path
    fragment: Path

    def entries(self, config: str, fragment: str):
        return ((self.config, config, 0o600), (self.fragment, fragment, 0o644))


class TunnelServices:
    def __init__(self, systemctl, failure_detail):
        self.systemctl = systemctl
        self.failure_detail = failure_detail

    def verify_started(self, service: str) -> None:
        time.sleep(0.7)
        self.systemctl("is-active", "--quiet", service)

    def restart(self, service: str) -> None:
        self.systemctl("restart", service)
        self.verify_started(service)

    @contextmanager
    def change_config(
        self, name: str, path: Path, original: str, updated: str, *, active: bool
    ):
        """Keep the original on disk if restart or the associated state write fails."""
        ensure_current(path, original)
        atomic(path, updated, 0o600)
        service = unit(name)
        try:
            if active:
                self.restart(service)
            yield
        except SYSTEM_FAILURES as error:
            detail = self.failure_detail(name, error)
            try:
                ensure_current(path, updated)
                atomic(path, original, 0o600)
            except SYSTEM_FAILURES:
                LOGGER.exception(
                    "Could not restore the previous configuration for %s", service
                )
                raise Problem(
                    "بازگرداندن فایل تنظیمات کامل نشد. تاریخچهٔ تونل را بررسی کنید. "
                    + detail
                ) from error
            if active:
                try:
                    self.restart(service)
                except SYSTEM_FAILURES:
                    LOGGER.exception(
                        "Could not restart %s after restoring its configuration",
                        service,
                    )
                    raise Problem(
                        "فایل قبلی بازیابی شد ولی سرویس بالا نیامد. " + detail
                    ) from error
            raise Problem("فایل قبلی بازیابی شد. " + detail) from error

    def restore_state(self, service: str, *, enabled: bool, active: bool) -> None:
        if enabled:
            self.systemctl("enable", service)
        if active:
            self.systemctl("start", service)
            self.verify_started(service)

    def publish(
        self,
        name: str,
        files: TunnelFiles,
        record: dict,
        *,
        archive: Path | None = None,
    ) -> None:
        """Create a new pair without replacing a concurrently created file."""
        service = unit(name)
        created = []
        activation_attempted = False
        try:
            for path, content, mode in files.entries(record["config"], record["unit"]):
                atomic(path, content, mode, replace=False)
                created.append((path, content))
            self.systemctl("daemon-reload")
            activation_attempted = record["enabled"] or record["active"]
            if archive is None:
                self.systemctl("enable", "--now", service)
                self.verify_started(service)
            else:
                self.restore_state(
                    service, enabled=record["enabled"], active=record["active"]
                )
                archive.unlink()
        except SYSTEM_FAILURES as error:
            detail = self.failure_detail(name, error)
            try:
                if activation_attempted:
                    self.systemctl("disable", "--now", service)
                for path, content in reversed(created):
                    ensure_current(path, content)
                    path.unlink()
                if created:
                    self.systemctl("daemon-reload")
            except SYSTEM_FAILURES:
                LOGGER.exception(
                    "Could not complete provisioning rollback for %s", service
                )
                raise Problem(
                    "بازگشت خودکار کامل نشد. فایل‌ها و وضعیت سرویس را بررسی کنید. "
                    + detail
                ) from error
            if isinstance(error, FileExistsError):
                raise Problem(
                    "هم‌اکنون فایل یا سرویس دیگری با همین نام وجود دارد."
                ) from error
            raise Problem(detail) from error

    def archive(
        self,
        name: str,
        files: TunnelFiles,
        archive: Path,
        *,
        enabled: bool,
        active: bool,
    ) -> None:
        config = read_text(files.config)
        fragment = read_text(files.fragment)
        record = {
            "config": config,
            "unit": fragment,
            "enabled": enabled,
            "active": active,
        }
        atomic(archive, json.dumps(record), 0o600, replace=False)
        service = unit(name)
        removed = []
        try:
            self.systemctl("disable", "--now", service)
            for path, content, mode in files.entries(config, fragment):
                ensure_current(path, content)
                path.unlink()
                removed.append((path, content, mode))
            self.systemctl("daemon-reload")
        except SYSTEM_FAILURES as error:
            detail = self.failure_detail(name, error)
            try:
                for path, content, mode in removed:
                    atomic(path, content, mode, replace=False)
                if removed:
                    self.systemctl("daemon-reload")
                self.restore_state(service, enabled=enabled, active=active)
                archive.unlink()
            except SYSTEM_FAILURES:
                LOGGER.exception("Could not complete archive rollback for %s", service)
                raise Problem(
                    "بازگشت خودکار کامل نشد. نسخهٔ پشتیبان در آرشیو نگه داشته شد. "
                    + detail
                ) from error
            raise Problem(detail) from error
