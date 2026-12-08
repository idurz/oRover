#!/usr/bin/env python3

import os
import sys
import types
import unittest
import uuid
import base64
import json
from unittest.mock import Mock, patch


PI_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PI_DIR not in sys.path:
    sys.path.insert(0, PI_DIR)

with patch.dict(sys.modules, {
    "zmq": types.ModuleType("zmq"),
    "setproctitle": types.ModuleType("setproctitle"),
}):
    from base_process import baseprocess, new_message_id


class MessageIdTest(unittest.TestCase):
    def setUp(self):
        self.process = baseprocess.__new__(baseprocess)

    def test_generated_id_is_compact_base64url_uuid(self):
        message_id = new_message_id()

        self.assertEqual(len(message_id), 22)
        self.assertTrue(self.process.valid_uuid(message_id))

    def test_accepts_legacy_uuid4(self):
        self.assertTrue(self.process.valid_uuid(str(uuid.uuid4())))

    def test_accepts_epoch_milliseconds_and_legacy_timestamp(self):
        self.assertTrue(self.process.valid_datetime(1_775_651_696_123))
        self.assertTrue(self.process.valid_datetime("2026-04-08T12:34:56.123456"))
        self.assertFalse(self.process.valid_datetime("not-a-timestamp"))
        self.assertFalse(self.process.valid_datetime(True))

    def test_incoming_message_id_is_only_in_log_guid(self):
        message_id = new_message_id()
        log_calls = []
        call_order = []
        self.process.logger = types.SimpleNamespace(
            debug=lambda *args: (log_calls.append(args), call_order.append("log")),
            error=lambda *args: (log_calls.append(args), call_order.append("log")),
        )
        self.process.set_log_guid = lambda value: call_order.append(("guid", value)) or object()
        self.process.reset_log_guid = lambda token: None
        self.process.known_topics = ["state.motion"]
        self.process.pause = False
        self.process.valid_message = lambda message: True
        self.process.dispatch = {5103: lambda message: None}
        message = {
            "id": message_id,
            "ts": 1_775_651_696_123,
            "src": 1030,
            "me": "ugv",
            "host": "robot",
            "prio": 5,
            "reason": 5103,
            "body": {},
        }

        self.process.handle_message("state.motion " + json.dumps(message))

        self.assertEqual(call_order[0], ("guid", message_id))
        self.assertEqual(call_order[1], "log")
        self.assertNotIn(message_id, " ".join(str(arg) for call in log_calls for arg in call))

    def test_rejects_malformed_ids(self):
        self.assertFalse(self.process.valid_uuid("not-a-uuid"))
        self.assertFalse(self.process.valid_uuid("=" * 22))
        non_v4_id = base64.urlsafe_b64encode(bytes(16)).rstrip(b"=").decode("ascii")
        self.assertFalse(self.process.valid_uuid(non_v4_id))

    def test_config_change_payload_is_not_logged_on_send_or_receive(self):
        oroverlib = baseprocess.send_event.__globals__["orover"]

        self.process.logger = Mock()
        self.process.pub = Mock()
        self.process.myname = "boss"
        secret = "sensitive-config-value"
        sent_ok = self.process.send_event(
            src=oroverlib.origin.orover_boss,
            reason=oroverlib.event.configChanged,
            body={"config": {"app": {"secret_key": secret}}},
        )
        self.assertTrue(sent_ok, str(self.process.logger.mock_calls))
        sent = self.process.pub.send_string.call_args.args[0]
        self.assertIn(secret, sent)

        self.process.known_topics = ["event.configChanged"]
        self.process.pause = False
        receiver = Mock()
        self.process.dispatch = {oroverlib.event.configChanged: receiver}
        self.process.handle_message(sent)
        self.assertEqual(receiver.call_args.args[0]["body"]["config"]["app"]["secret_key"], secret)

        # A malformed envelope must not expose the payload in validation logs either.
        topic, payload = sent.split(" ", 1)
        message = json.loads(payload)
        del message["id"]
        self.process.handle_message(topic + " " + json.dumps(message))
        self.assertNotIn(secret, str(self.process.logger.mock_calls))


if __name__ == "__main__":
    unittest.main()