"""Regression cases for editing tunnel YAML through the standalone manager."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

SCRIPT = Path(__file__).resolve().parents[1] / "paqet-manager.sh"


class ConfigEditorTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)

    def config(self, name, data):
        path = self.directory / name
        path.write_bytes(data.encode("utf-8"))
        path.chmod(0o640)
        return path

    def edit(self, field, value, *paths):
        return subprocess.run(
            [
                "bash",
                "-c",
                'source "$1"; shift; kcp_config "$@"',
                "paqet-test",
                str(SCRIPT),
                field,
                value,
                *map(str, paths),
            ],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )

    def test_scoped_update_preserves_comments_and_permissions(self):
        path = self.config(
            "persian.yml",
            """# تنظیم سرور
role: client
other:
  mtu: 1492
transport:
  protocol: kcp
  kcp:
    mtu: 1350 # keep this comment
    key: test-key
""",
        )
        result = self.edit("mtu", "1280", path)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), str(path))
        self.assertIn("mtu: 1280 # keep this comment", path.read_text())
        self.assertIn("# تنظیم سرور", path.read_text())
        self.assertIn("mtu: 1492", path.read_text())
        self.assertEqual(path.stat().st_mode & 0o777, 0o640)
        self.assertEqual(self.edit("mtu", "1280", path).stdout, "")

    def test_missing_fields_in_block_and_flow_mappings(self):
        inline = self.config("inline.yaml", "transport: {protocol: kcp, kcp: {}}\r\n")
        block = self.config("block.yaml", "transport:\n    protocol: kcp\n")
        self.assertEqual(self.edit("mode", "fast2", inline, block).returncode, 0)
        self.assertEqual(self.edit("conn", "3", block).returncode, 0)
        self.assertTrue(inline.read_bytes().endswith(b"\r\n"))
        self.assertEqual(
            yaml.safe_load(inline.read_text())["transport"]["kcp"], {"mode": "fast2"}
        )
        self.assertEqual(
            yaml.safe_load(block.read_text())["transport"],
            {
                "protocol": "kcp",
                "conn": 3,
                "kcp": {"mode": "fast2"},
            },
        )

    def test_invalid_non_kcp_and_symlink_are_untouched(self):
        bad = self.config("invalid.yaml", "transport: {kcp: {mode: [}}\n")
        duplicate = self.config("duplicate.yaml", "transport: {conn: 2, conn: 7}\n")
        non_kcp = self.config("other.yaml", "transport: {protocol: tcp, conn: 2}\n")
        alias = self.directory / "symlink.yaml"
        os.symlink(non_kcp, alias)
        valid = self.config("valid.yaml", "transport: {protocol: kcp, conn: 1}\n")
        before = {path: path.read_bytes() for path in (bad, duplicate, non_kcp)}
        result = self.edit("conn", "4", bad, duplicate, non_kcp, alias, valid)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout.strip(), str(valid))
        self.assertIn("duplicate YAML field: conn", result.stderr)
        self.assertTrue(alias.is_symlink())
        for path, original in before.items():
            self.assertEqual(path.read_bytes(), original)
        self.assertEqual(yaml.safe_load(valid.read_text())["transport"]["conn"], 4)

    def test_unrelated_aliases_are_preserved(self):
        path = self.config(
            "aliases.yaml",
            """notes: &notes {mode: other}
other: *notes
transport:
  protocol: kcp
  kcp: {mode: fast}
""",
        )
        result = self.edit("mode", "fast3", path)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("other: *notes", path.read_text())
        self.assertIn('kcp: {mode: "fast3"}', path.read_text())

        shared = self.config(
            "shared.yaml",
            """transport: &transport
  protocol: kcp
  conn: 2
other: *transport
""",
        )
        before = shared.read_bytes()
        result = self.edit("conn", "3", shared)
        self.assertEqual(result.returncode, 1)
        self.assertIn("transport is shared", result.stderr)
        self.assertEqual(shared.read_bytes(), before)

    def test_peer_mtu_matches_only_remote_endpoint_and_creates_private_backup(self):
        right = self.config(
            "intended.yml",
            """role: client
server: {addr: '203.0.113.12:443'}
transport: {protocol: kcp, kcp: {mtu: 1350}}
""",
        )
        wrong = self.config(
            "other.yaml",
            """role: client
server: {addr: '203.0.113.123:443'}
transport: {protocol: kcp, kcp: {mtu: 1350}}
""",
        )
        before = right.read_bytes()
        result = self.edit("mtu-for-peer", "1280", "203.0.113.12", wrong, right)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("mtu: 1280", right.read_text())
        self.assertIn("mtu: 1350", wrong.read_text())
        (backup,) = self.directory.glob("intended.yml.backup-*")
        self.assertEqual(backup.read_bytes(), before)
        self.assertEqual(backup.stat().st_mode & 0o777, 0o600)

        duplicate = self.config("same-peer.yaml", before.decode("utf-8"))
        result = self.edit("mtu-for-peer", "1200", "203.0.113.12", right, duplicate)
        self.assertEqual(result.returncode, 1)
        self.assertIn("found 2", result.stderr)
        self.assertIn("mtu: 1280", right.read_text())
        self.assertEqual(duplicate.read_bytes(), before)

    def test_summary_reads_the_same_flow_mapping_as_the_editor(self):
        path = self.config(
            "summary.yml",
            "role: server\ntransport: {conn: 3, kcp: {mode: fast2, mtu: 1350}}\n",
        )
        result = self.edit("summary", str(path))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "server fast2 1350 3")


class CronFilterTest(unittest.TestCase):
    def test_exact_unit_matches_preserve_similar_and_manual_commands(self):
        crontab = "\n".join(
            (
                "# existing comments",
                "0 * * * * systemctl restart paqet-iran",
                "@daily systemctl restart paqet-iran.service # legacy schedule",
                "0 * * * * systemctl restart paqet-iran-backup",
                "0 * * * * systemctl restart paqet-iran && /usr/local/bin/notify",
                "0 * * * * echo systemctl restart paqet-iran",
                "",
            )
        )
        command = [
            "bash",
            "-c",
            'source "$1"; paqet_cron_rows "$2" paqet-iran.service',
            "paqet-test",
            str(SCRIPT),
        ]
        matching = subprocess.run(
            command + ["show"],
            input=crontab,
            text=True,
            capture_output=True,
            check=True,
            timeout=5,
        ).stdout
        remaining = subprocess.run(
            command + ["keep"],
            input=crontab,
            text=True,
            capture_output=True,
            check=True,
            timeout=5,
        ).stdout
        self.assertEqual(matching.splitlines(), crontab.splitlines()[1:3])
        self.assertEqual(
            remaining.splitlines(), [crontab.splitlines()[0], *crontab.splitlines()[3:]]
        )


class ManagerReleaseTest(unittest.TestCase):
    def test_validation_precedes_atomic_replace_and_preserves_backup(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            candidate = root / "candidate.sh"
            command = root / "bin" / "paqet-manager"
            command.parent.mkdir()
            backup = root / "backups"
            old = b'readonly SCRIPT_VERSION="7.2"\n'
            command.write_bytes(old)
            arguments = [
                "bash",
                "-c",
                'source "$1"; publish_manager "$2" "$3" "$4"',
                "paqet-test",
                str(SCRIPT),
                str(candidate),
                str(command),
                str(backup),
            ]

            candidate.write_text('readonly SCRIPT_VERSION="7.3"\nif\n')
            broken = subprocess.run(
                arguments, text=True, capture_output=True, timeout=5, check=False
            )
            self.assertEqual(broken.returncode, 1)
            self.assertEqual(command.read_bytes(), old)
            self.assertFalse(backup.exists())

            new = b'readonly SCRIPT_VERSION="7.3"\n'
            candidate.write_bytes(new)
            update = subprocess.run(
                arguments, text=True, capture_output=True, timeout=5, check=False
            )
            self.assertEqual(update.returncode, 0, update.stderr)
            self.assertEqual(command.read_bytes(), new)
            self.assertEqual(command.stat().st_mode & 0o777, 0o755)
            (saved,) = backup.iterdir()
            self.assertEqual(saved.read_bytes(), old)
            self.assertEqual(saved.stat().st_mode & 0o777, 0o600)

    def test_switch_uses_the_matching_archive_in_this_repository(self):
        listed = subprocess.check_output(
            [
                "bash",
                "-c",
                'source "$1"; printf "%s\\n" "${MANAGER_VERSIONS[latest]}" "${MANAGER_VERSIONS[7.2]}"',
                "paqet-test",
                str(SCRIPT),
            ],
            text=True,
            timeout=5,
        )
        self.assertEqual(
            listed.splitlines(),
            [
                "https://raw.githubusercontent.com/danialrad04-sketch/Paqet-Tunnel-Manager/main/paqet-manager.sh",
                "https://raw.githubusercontent.com/danialrad04-sketch/Paqet-Tunnel-Manager/main/paqet-manager7-2.sh",
            ],
        )


class GuidedCLISetupTest(unittest.TestCase):
    def shell(self, script, *args):
        return subprocess.run(
            [
                "bash",
                "-c",
                'source "$1"; shift; ' + script,
                "paqet-test",
                str(SCRIPT),
                *map(str, args),
            ],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )

    def test_renderer_quotes_credentials_and_keeps_optional_settings(self):
        secret = 'قفل"test\\literal\nnext'
        password = "special\u2028break\\x"
        result = self.shell(
            """
            routes=$(render_socks_yaml 1080 "$1" "$2") || exit
            render_cli_tunnel_yaml client 203.0.113.12:443 192.0.2.10:0 eth0 02:00:00:00:00:01 0640 "$routes" \
                003 '' 65536 "$1" manual aes 01350 $'mode: "manual"\nacknodelay: true\ninterval: 08'
            """,
            secret,
            password,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        config = yaml.safe_load(result.stdout)
        self.assertEqual(
            config["socks5"],
            [
                {
                    "listen": "127.0.0.1:1080",
                    "username": secret,
                    "password": password,
                }
            ],
        )
        self.assertEqual(
            config["transport"],
            {
                "protocol": "kcp",
                "conn": 3,
                "udpbuf": 65536,
                "kcp": {
                    "key": secret,
                    "mode": "manual",
                    "block": "aes",
                    "mtu": 1350,
                    "acknodelay": True,
                    "interval": 8,
                },
            },
        )
        self.assertEqual(config["network"]["pcap"], {"sockbuf": 640})

    def test_creation_and_failed_update_preserve_existing_unit_and_config(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            configs, units = root / "configs", root / "units"
            units.mkdir()
            config = configs / "test.yaml"
            fragment = units / "paqet-test.service"
            apply = """
            configs=$1 units=$2 value=$3
            expected=$(cli_tunnel_revision "$configs/test.yaml" "$units/paqet-test.service") || exit
            fake_render() { printf 'mode: %s\n' "$value"; }
            sleep() { :; }
            systemctl() {
                case $1 in
                    list-unit-files) ;;
                    is-enabled) [[ -f "$units/enabled" ]] && echo enabled ;;
                    is-active) [[ -f "$units/active" ]] ;;
                    enable) touch "$units/enabled" ;;
                    disable) rm -f "$units/enabled" ;;
                    stop) rm -f "$units/active" ;;
                    start) touch "$units/active" ;;
                    restart)
                        if grep -Fq 'mode: broken' "$configs/test.yaml"; then return 23; fi
                        touch "$units/active"
                        ;;
                    daemon-reload) ;;
                    *) return 2 ;;
                esac
            }
            provision_cli_tunnel "$configs" "$units" /bin/paqet test "$expected" fake_render
            """
            first = self.shell(apply, configs, units, "fast")
            self.assertEqual(first.returncode, 0, first.stderr)
            self.assertEqual(config.read_text(), "mode: fast\n")
            self.assertEqual(config.stat().st_mode & 0o777, 0o600)
            fragment.write_text(fragment.read_text() + "\n# Local systemd tuning\n")
            previous = fragment.read_bytes()
            failed = self.shell(apply, configs, units, "broken")
            self.assertNotEqual(failed.returncode, 0)
            self.assertIn("previous tunnel state was restored", failed.stderr)
            self.assertEqual(config.read_text(), "mode: fast\n")
            self.assertEqual(fragment.read_bytes(), previous)
            self.assertTrue((units / "active").exists())
            self.assertTrue((units / "enabled").exists())

    def test_conflicting_port_reports_the_conflict_without_terminating_a_process(self):
        result = self.shell("""
            ss() { printf '%s\n' 'LISTEN 0 64 127.0.0.1:8080 0.0.0.0:*'; }
            kill() { printf '%s\n' 'unexpected process termination'; return 1; }
            check_port_conflict 08080
            """)
        self.assertEqual(result.returncode, 1)
        self.assertIn("TCP port 8080 is already in use", result.stdout)
        self.assertNotIn("unexpected process termination", result.stdout)
