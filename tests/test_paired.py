"""Private pairing, lease expiry and uncertain two-host commits."""

import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web"))
from paired import Paired
from panel import Manager
from panel_common import Problem


class PairTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.s = Paired(self.root / "s", Manager(True), threading.Lock())
        self.c = Paired(self.root / "c", Manager(True), threading.Lock(), self.send)
        self.packets = []

    def send(self, port, body):
        self.packets.append(body)
        return self.s.receive(body)

    def connect(self, write=True):
        invite = self.s.command(
            dict(action="invite", name="frankfurt-core", write=write)
        )
        self.c.command(
            dict(action="join", code=invite["code"], port=18765, name="tehran-edge")
        )

    def trial(self):
        pair = self.c.command(dict(action="read"))
        return self.c.command(
            dict(
                action="trial",
                local=pair["local"]["rev"],
                remote=pair["remote"]["rev"],
                mode="fast2",
                mtu=1250,
            )
        )

    def test_scoped_read_and_replay(self):
        self.connect(False)
        view = self.c.command(dict(action="read"))
        self.assertNotIn("example-demo-key", json.dumps(view))
        self.assertNotIn("secret", json.dumps(view))
        self.assertEqual(self.s.path.stat().st_mode & 0o777, 0o600)
        for packet in self.packets:
            with self.assertRaises(Problem):
                self.s.receive(packet)
        with self.assertRaises(Problem):
            self.c.call(
                "trial", tx="a" * 32, rev=view["remote"]["rev"], mode="fast", mtu=1270
            )
        self.s.command(dict(action="revoke"))
        with self.assertRaises(Problem):
            self.c.command(dict(action="read"))

    def test_trial_survives_reload_then_expires(self):
        self.connect()
        self.trial()
        for side in self.c, self.s:
            self.assertEqual(side.local()["mtu"], "1250")
            restarted = Paired(side.path, side.manager, threading.Lock())
            with patch("paired.time.time", return_value=side.view()["until"] + 1):
                restarted.reconcile()
            self.assertEqual(restarted.local()["mtu"], "1350")
            self.assertFalse(restarted.view()["pending"])

    def test_lost_commit_reply_is_reconciled(self):
        self.connect()
        tx = self.trial()["tx"]

        def drop(port, body):
            reply = self.send(port, body)
            if self.s.completed(tx, "saved"):
                raise Problem("disconnect")
            return reply

        self.c.send = drop
        with self.assertRaisesRegex(Problem, "disconnect"):
            self.c.command(dict(action="commit", tx=tx))
        client = Paired(self.c.path, self.c.manager, threading.Lock(), self.send)
        client.reconcile()
        for side in client, self.s:
            self.assertTrue(side.completed(tx, "saved"))
            self.assertEqual(side.local()["mode"], "fast2")

    def test_manual_edit_survives_undo(self):
        self.connect()
        tx = self.trial()["tx"]
        self.c.manager.tune("tehran-edge", dict(mtu=1290))
        with self.assertRaises(Problem):
            self.c.command(dict(action="undo", tx=tx))
        self.assertEqual(self.c.local()["mtu"], "1290")
        self.assertEqual(self.s.local()["mtu"], "1350")
        self.assertEqual(self.c.view()["problem"], "conflict")

    def test_failed_local_write_undoes_remote(self):
        self.connect()
        with patch.object(
            self.c.manager, "replace_config", side_effect=Problem("write")
        ):
            with self.assertRaisesRegex(Problem, "write"):
                self.trial()
        self.assertEqual(self.s.local()["mtu"], "1350")
        self.assertFalse(self.s.view()["pending"])

    def test_expired_invite_and_stale_tx(self):
        invite = self.s.command(dict(action="invite", name="frankfurt-core"))
        self.s.invite["until"] = 0
        with self.assertRaises(Problem):
            self.c.command(
                dict(action="join", code=invite["code"], port=18765, name="tehran-edge")
            )
        self.connect()
        view = self.trial()
        with self.assertRaises(Problem):
            self.c.command(dict(action="commit", tx="old"))
        self.c.command(dict(action="undo", tx=view["tx"]))
        self.assertEqual(self.c.local()["mtu"], "1350")
