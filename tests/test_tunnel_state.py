"""Integration tests for tunnel writes with real files and stubbed systemd."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web"))
from panel import Manager
from panel_common import Problem
from tunnel_state import TunnelFiles, TunnelServices, revision, tunnel_write_lock

ROOT = Path(__file__).resolve().parents[1]
NAME = "tunnel-a"
OLD = (
    "role: server\r\n"
    "listen: {addr: ':16443'}\r\n"
    "transport: {protocol: kcp, kcp: {key: secret-key, mode: fast}}\r\n"
)
NEW = OLD.replace("mode: fast", "mode: fast2")


class TunnelStateTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.config = self.root / "tunnel-a.yaml"
        self.fragment = self.root / "paqet-tunnel-a.service"
        self.files = TunnelFiles(self.config, self.fragment)
        self.systemctl = Mock(return_value=Mock(stdout="active\n"))
        self.services = TunnelServices(self.systemctl, lambda _name, error: str(error))
        idle = patch("tunnel_state.time.sleep")
        idle.start()
        self.addCleanup(idle.stop)

    def manager(self):
        with patch("panel.systemctl", self.systemctl):
            manager = Manager(False)
        manager.operations.native_validation = Mock()
        manager.operations.remember = Mock()
        manager.inventory = Mock(
            return_value=[
                {
                    "name": NAME,
                    "role": "server",
                    "endpoint": ":16443",
                    "config_file": self.config.name,
                    "state": "active",
                    "enabled": True,
                    "archivable": True,
                }
            ]
        )
        return manager

    def test_edit_and_restore_preserve_line_endings_and_private_config_mode(self):
        self.config.write_bytes(OLD.encode())
        manager = self.manager()
        with patch.multiple(
            "panel", CONFIG=self.root, STATE=self.root, systemctl=self.systemctl
        ):
            before = manager.full_config(NAME)
            manager.replace_config(NAME, {"revision": before["revision"], "yaml": NEW})
            self.assertEqual(self.config.read_bytes(), NEW.encode())
            self.assertEqual(self.config.stat().st_mode & 0o777, 0o600)
            point = json.loads(manager.backup_path(NAME).read_text())
            self.assertEqual(point, {"updated": revision(NEW), "original": OLD})
            manager.replace_config(NAME, {"revision": revision(NEW), "yaml": NEW})
            self.assertEqual(json.loads(manager.backup_path(NAME).read_text()), point)
            manager.restore(NAME)
            self.assertEqual(self.config.read_bytes(), OLD.encode())
            self.assertFalse(manager.backup_path(NAME).exists())
        self.assertEqual(
            [call.args[0] for call in self.systemctl.call_args_list].count("restart"), 2
        )

    def test_failed_edit_restores_content_and_keeps_previous_restore_point(self):
        self.config.write_bytes(OLD.encode())
        manager = self.manager()

        def run(*args, **_kwargs):
            if args[0] == "restart" and self.config.read_bytes() == NEW.encode():
                raise OSError("failed to contact systemd")
            return Mock(stdout="active\n")

        self.systemctl.side_effect = run
        with patch.multiple(
            "panel", CONFIG=self.root, STATE=self.root, systemctl=self.systemctl
        ):
            manager.services.failure_detail = self.services.failure_detail
            backup = manager.backup_path(NAME)
            backup.parent.mkdir()
            backup.write_text("previous restore point")
            with self.assertRaisesRegex(Problem, "فایل قبلی بازیابی شد"):
                manager.replace_config(NAME, {"revision": revision(OLD), "yaml": NEW})
            self.assertEqual(backup.read_text(), "previous restore point")
        self.assertEqual(self.config.read_bytes(), OLD.encode())
        self.assertEqual(
            [call.args[0] for call in self.systemctl.call_args_list],
            ["is-active", "restart", "restart", "is-active"],
        )

    def test_rollback_restart_failure_is_reported(self):
        self.config.write_bytes(OLD.encode())
        self.systemctl.side_effect = OSError("systemd unavailable")
        with (
            self.assertLogs("tunnel_state"),
            self.assertRaisesRegex(Problem, "سرویس بالا نیامد"),
        ):
            with self.services.change_config(NAME, self.config, OLD, NEW, active=True):
                self.fail("activation should not succeed")
        self.assertEqual(self.config.read_bytes(), OLD.encode())

    def test_concurrent_file_prevents_publication_without_replacing_it(self):
        self.fragment.write_text("another operator's unit")
        with self.assertRaisesRegex(Problem, "با همین نام"):
            self.services.publish(NAME, self.files, self.record())
        self.assertEqual(self.fragment.read_text(), "another operator's unit")
        self.assertFalse(self.config.exists())
        self.assertNotIn(
            "disable", [call.args[0] for call in self.systemctl.call_args_list]
        )

    def record(self):
        return {
            "config": OLD,
            "unit": "[Service]\nType=exec\n",
            "enabled": True,
            "active": True,
        }

    def test_failed_new_service_cleans_up_only_when_stopped(self):
        for stop_succeeds in (True, False):
            with self.subTest(stop_succeeds=stop_succeeds):

                def run(*args, **_kwargs):
                    if args[0] == "is-active" or (
                        args[0] == "disable" and not stop_succeeds
                    ):
                        raise Problem("systemd rejected the operation")
                    return Mock(stdout="")

                self.systemctl.side_effect = run
                if stop_succeeds:
                    with self.assertRaisesRegex(Problem, "systemd rejected"):
                        self.services.publish(NAME, self.files, self.record())
                    self.assertFalse(self.config.exists())
                    self.assertFalse(self.fragment.exists())
                else:
                    with (
                        self.assertLogs("tunnel_state"),
                        self.assertRaisesRegex(Problem, "بازگشت خودکار کامل نشد"),
                    ):
                        self.services.publish(NAME, self.files, self.record())
                    self.assertTrue(self.config.exists())
                    self.assertTrue(self.fragment.exists())

    def test_archive_file_is_kept_until_reactivation_succeeds(self):
        self.config.write_bytes(OLD.encode())
        self.fragment.write_text(self.record()["unit"])
        archive = self.root / "archive.json"
        self.services.archive(NAME, self.files, archive, enabled=True, active=True)
        self.assertFalse(self.config.exists())
        self.assertFalse(self.fragment.exists())
        record = json.loads(archive.read_text())
        self.assertEqual(record, self.record())

        def run(*args, **_kwargs):
            if args[0] == "start":
                raise Problem("could not start")
            return Mock()

        self.systemctl.side_effect = run
        with self.assertRaisesRegex(Problem, "could not start"):
            self.services.publish(NAME, self.files, record, archive=archive)
        self.assertTrue(archive.exists())
        self.assertFalse(self.config.exists())
        self.systemctl.side_effect = None
        self.services.publish(NAME, self.files, record, archive=archive)
        self.assertFalse(archive.exists())
        self.assertEqual(self.config.read_bytes(), OLD.encode())

    def test_panel_lock_also_serializes_the_cli_editor(self):
        self.config.write_bytes(OLD.encode())
        with tunnel_write_lock(self.root):
            result = subprocess.run(
                [
                    "bash",
                    "-c",
                    'source "$1"; kcp_config mode fast2 "$2"',
                    "paqet-test",
                    str(ROOT / "paqet-manager.sh"),
                    str(self.config),
                ],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
        self.assertEqual(result.returncode, 1)
        self.assertIn("another configuration change", result.stderr)
        self.assertEqual(self.config.read_bytes(), OLD.encode())

    def test_validation_cannot_commit_over_a_newer_file(self):
        self.config.write_bytes(OLD.encode())
        manager = self.manager()
        manager.operations.native_validation.side_effect = lambda _config: (
            self.config.write_bytes(b"new external file")
        )
        with patch.multiple(
            "panel", CONFIG=self.root, STATE=self.root, systemctl=self.systemctl
        ):
            with self.assertRaisesRegex(Problem, "فایل تغییر کرده"):
                manager.replace_config(NAME, {"revision": revision(OLD), "yaml": NEW})
            self.assertFalse(manager.backup_path(NAME).exists())
        self.assertEqual(self.config.read_bytes(), b"new external file")
        self.assertNotIn(
            "restart", [call.args[0] for call in self.systemctl.call_args_list]
        )

    def test_failed_archive_reload_restores_files_and_service(self):
        self.config.write_bytes(OLD.encode())
        self.fragment.write_text(self.record()["unit"])
        archive = self.root / "archive.json"
        reloads = 0

        def run(*args, **_kwargs):
            nonlocal reloads
            if args[0] == "daemon-reload":
                reloads += 1
                if reloads == 1:
                    raise Problem("reload failed")

        self.systemctl.side_effect = run
        with self.assertRaisesRegex(Problem, "reload failed"):
            self.services.archive(NAME, self.files, archive, enabled=True, active=True)
        self.assertFalse(archive.exists())
        self.assertEqual(self.config.read_bytes(), OLD.encode())
        self.assertEqual(self.fragment.read_text(), self.record()["unit"])
        self.assertEqual(
            [call.args[0] for call in self.systemctl.call_args_list],
            [
                "disable",
                "daemon-reload",
                "daemon-reload",
                "enable",
                "start",
                "is-active",
            ],
        )
