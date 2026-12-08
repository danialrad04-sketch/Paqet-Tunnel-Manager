"""Install the checksum-pinned Xray executable used by the panel service."""

import hashlib
import os
import platform
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

from panel_common import Problem

VERSION = "v26.11.9"
BINARY = Path("/usr/local/lib/paqet-panel/xray/xray")
RELEASE = "https://github.com/XTLS/Xray-core/releases/download"
ARCHIVES = {
    "x86_64": ("64", "b651f7e1d9966ee2c1b1ee1bf8b52c72771824d3065dce96bbc8bcc19ed95f82"),
    "aarch64": ("arm64-v8a", "64ed6858982a7f5eb85d88b811089063bd4f17561f4c8f44e0f1dc8e6f6430be"),
}
MAX_BINARY = 64 * 1024 * 1024


def verify_xray(binary, *arguments):
    try:
        subprocess.run([str(binary), *arguments], capture_output=True, check=True, timeout=12)
    except (OSError, subprocess.SubprocessError):
        raise Problem("هستهٔ Xray اجرا نشد یا تنظیمات را نپذیرفت.") from None


def install_xray(binary=BINARY):
    if binary.is_file() and os.access(binary, os.X_OK):
        return
    match = ARCHIVES.get(platform.machine())
    if match is None:
        raise Problem("نصب خودکار Xray برای این معماری در دسترس نیست.")
    architecture, checksum = match
    binary.parent.mkdir(parents=True, mode=0o755, exist_ok=True)
    binary.parent.parent.chmod(0o755)
    binary.parent.chmod(0o755)
    url = f"{RELEASE}/{VERSION}/Xray-linux-{architecture}.zip"
    with tempfile.TemporaryDirectory(dir=binary.parent, prefix=".install-") as stage:
        archive = Path(stage, "xray.zip")
        try:
            subprocess.run(["/usr/bin/curl", "--fail", "--silent", "--show-error", "--location",
                            "--proto", "=https", "--proto-redir", "=https", "--connect-timeout", "10",
                            "--max-time", "90", "--max-filesize", str(MAX_BINARY), "--output", str(archive), url],
                           capture_output=True, check=True, timeout=95)
        except (OSError, subprocess.SubprocessError):
            raise Problem("دانلود Xray از GitHub انجام نشد. دسترسی سرور به GitHub را بررسی کنید.") from None
        digest = hashlib.sha256()
        with archive.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        if digest.hexdigest() != checksum:
            raise Problem("جمع کنترلی بستهٔ Xray با نسخهٔ رسمی مطابقت ندارد.")
        staged = Path(stage, "xray")
        with zipfile.ZipFile(archive) as package:
            entry = package.getinfo("xray")
            if not 0 < entry.file_size <= MAX_BINARY:
                raise Problem("حجم فایل اجرایی Xray معتبر نیست.")
            with package.open(entry) as source, staged.open("xb") as output:
                shutil.copyfileobj(source, output)
        staged.chmod(0o755)
        verify_xray(staged, "version")
        staged.replace(binary)
