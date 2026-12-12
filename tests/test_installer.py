"""Exercise the actual installer with a private filesystem and simulated systemd."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class InstallTransactionTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = root = Path(directory.name)
        self.source = root / "release"
        self.panel = root / "panel"
        self.units = root / "units"
        self.state = root / "state"
        self.system = root / "system"
        self.bin = root / "bin"
        for path in (self.units, self.system, self.bin):
            path.mkdir()
        shutil.copytree(ROOT / "web", self.source / "web")
        shutil.copytree(ROOT / "core/continuity", self.source / "core/continuity")
        self.engine = self.bin / "paqet-resume"
        self.template = self.units / "pqresume@.service"
        self.config = root / "resume"
        shutil.copyfile(ROOT / "install-web.sh", self.source / "install-web.sh")
        script = self.source / "install-web.sh"
        content = script.read_text()
        for old, new in {
            "$EUID": "0",
            "/run/systemd/system": self.system,
            "/run/lock/paqet-panel-install.lock": root / "install.lock",
            "/usr/bin/apt-get": self.bin / "apt-get",
            "/usr/bin/python3": sys.executable,
            "/usr/local/bin/paqet": self.bin / "paqet",
            "/opt/paqet-panel": self.panel,
            "/etc/paqet-panel": self.state,
            "/etc/paqet-continuity": self.config,
            "/etc/systemd/system/paqetpanel.service": self.units / "paqetpanel.service",
        }.items():
            content = content.replace(old, str(new))
        script.write_text(content)
        helper = self.source / "web" / "install-transaction.sh"
        helper.write_text(
            helper.read_text().replace("/usr/bin/python3", sys.executable)
        )
        self.executable("apt-get", "#!/bin/sh\nexit 0\n")
        self.executable("paqet", "#!/bin/sh\nexit 0\n")
        self.executable(
            "systemctl",
            """#!/bin/bash
case $1 in
    is-active) [[ -e "$SYSTEM/active" ]] ;;
    is-enabled)
        if [[ -e "$SYSTEM/enabled" ]]; then echo enabled; else echo disabled; exit 1; fi ;;
    enable) [[ $* != *paqetpanel.service* ]] || touch "$SYSTEM/enabled" ;;
    disable) rm -f "$SYSTEM/enabled" ;;
    restart) touch "$SYSTEM/active" ;;
    stop) rm -f "$SYSTEM/active" ;;
    daemon-reload) ;;
    *) exit 2 ;;
esac
""",
        )
        self.executable(
            "ip", "#!/bin/sh\necho '2: eth0 inet 192.0.2.10/24 scope global eth0'\n"
        )
        self.verifier = self.source / "web" / "verify_install.py"
        self.verifier.write_text("""import os
import sys
from pathlib import Path
if "--source-only" not in sys.argv:
    assert (Path(os.environ["SYSTEM"]) / "active").is_file()
""")
        self.environment = {
            **os.environ,
            "PATH": f"{self.bin}:{os.environ['PATH']}",
            "SYSTEM": str(self.system),
        }

    def executable(self, name, text):
        path = self.bin / name
        path.write_text(text)
        path.chmod(0o755)

    def install(self, option):
        return subprocess.run(
            ["bash", str(self.source / "install-web.sh"), option],
            env=self.environment,
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )

    def test_installs_and_repairs_engine_preserving_pairs(self):
        for attempt in range(2):
            result = self.install("--local-http")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(subprocess.check_output([self.engine, "--version"]), b"Paqet Resume 2\n")
            self.assertEqual(self.template.read_bytes(), (self.source / "core/continuity/pqresume@.service").read_bytes())
            self.assertTrue((self.state / "resume.sha256").is_file())
            key = self.config / "pair.json"
            if attempt == 0:
                key.write_text("unchanged")
                self.engine.write_bytes(b"damaged")
                self.template.unlink()
            else:
                self.assertEqual(key.read_text(), "unchanged")

    def test_bad_release_rejected_before_install(self):
        for artifact in (self.source / "core/continuity/bin").glob("*.gz"):
            artifact.write_bytes(b"invalid")
        result = self.install("--local-http")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.engine.exists())
        self.assertFalse(self.template.exists())

    def test_failed_upgrade_restores_previous_runtime(self):
        first = self.install("--local-http")
        self.assertEqual(first.returncode, 0, first.stderr)
        bind = self.state / "http.env"
        token = self.state / "token"
        unit = self.units / "paqetpanel.service"
        app = self.panel / "static" / "app.js"
        self.engine.write_bytes(b"previous engine")
        self.template.write_text("previous template")
        receipt = self.state / "resume.sha256"
        receipt.write_text("previous receipt")
        before = {path: path.read_bytes() for path in (bind, token, unit, app, self.engine, self.template, receipt)}
        (self.state / "customers.json").write_text("runtime state")

        self.verifier.write_text(
            'import sys\nif "--source-only" not in sys.argv: raise SystemExit(17)\n'
        )
        (self.source / "web" / "static" / "app.js").write_text("new script")
        (self.source / "web" / "new_release_module.py").write_text("NEW = True\n")
        failed = self.install("--public-http")
        self.assertEqual(failed.returncode, 17, failed.stderr)
        self.assertIn("previous installation state was restored", failed.stderr)
        self.assertFalse((self.panel / "new_release_module.py").exists())
        self.assertTrue((self.system / "active").exists())
        self.assertTrue((self.system / "enabled").exists())
        self.assertEqual((self.state / "customers.json").read_text(), "runtime state")
        self.assertEqual({path: path.read_bytes() for path in before}, before)

    def test_failed_first_install_removes_panel_files_and_enablement(self):
        self.verifier.write_text(
            'import sys\nif "--source-only" not in sys.argv: raise SystemExit(17)\n'
        )
        failed = self.install("--local-http")
        self.assertEqual(failed.returncode, 17, failed.stderr)
        self.assertIn("previous installation state was restored", failed.stderr)
        self.assertFalse((self.system / "active").exists())
        self.assertFalse((self.system / "enabled").exists())
        self.assertFalse((self.units / "paqetpanel.service").exists())
        self.assertFalse((self.state / "token").exists())
        self.assertFalse(self.engine.exists())
        self.assertFalse(self.template.exists())
        self.assertFalse((self.state / "resume.sha256").exists())
        self.assertFalse((self.panel / "static").exists())

    @unittest.skipUnless(shutil.which("git"), "git is required")
    def test_only_clean_checkouts_publish_a_revision(self):
        def git(*args):
            return subprocess.check_output(
                ["git", "-C", str(self.source), *args],
                text=True,
                stderr=subprocess.PIPE,
                timeout=5,
            ).strip()

        git("init", "-b", "main")
        git("add", "web", "install-web.sh", "core/continuity")
        git(
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.org",
            "commit",
            "-m",
            "Release",
        )
        self.assertEqual(self.install("--local-http").returncode, 0)
        revision = self.state / "revision"
        self.assertEqual(revision.read_text().strip(), git("rev-parse", "HEAD"))
        (self.source / "web" / "new_release_module.py").write_text("NEW = True\n")
        self.assertEqual(self.install("--local-http").returncode, 0)
        self.assertFalse(revision.exists())

    def test_failed_release_preflight_keeps_active_installation(self):
        first = self.install("--local-http")
        self.assertEqual(first.returncode, 0, first.stderr)
        verifier = self.panel / "verify_install.py"
        previous = verifier.read_bytes()
        self.verifier.write_text("raise SystemExit(18)\n")
        failed = self.install("--public-http")
        self.assertEqual(failed.returncode, 18)
        self.assertEqual(verifier.read_bytes(), previous)
        self.assertTrue((self.system / "active").exists())
        self.assertIn("127.0.0.1", (self.state / "http.env").read_text())
