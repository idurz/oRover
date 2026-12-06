#!/usr/bin/env python3

import configparser
import os
import sys
import types
import unittest
from unittest.mock import Mock, patch


PI_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PI_DIR not in sys.path:
    sys.path.insert(0, PI_DIR)

with patch.dict(sys.modules, {
    "zmq": types.ModuleType("zmq"),
    "setproctitle": types.ModuleType("setproctitle"),
}):
    import base_process
    import logserver


class HeartbeatTest(unittest.TestCase):
    def setUp(self):
        self.config = configparser.ConfigParser()
        self.config.read_dict({"orover": {"heartbeat_interval": "30"}})
        patches = (
            patch.object(base_process.orover, "readConfig", return_value=(self.config, "config.ini")),
            patch.object(base_process.baseprocess, "getmodulename", return_value="logger"),
            patch.object(base_process.baseprocess, "get_lock"),
            patch.object(base_process.baseprocess, "setlogger", return_value=Mock()),
            patch.object(base_process.baseprocess, "create_pub_socket", return_value=Mock()),
            patch.object(base_process.baseprocess, "create_sub_socket", return_value=Mock()),
            patch.object(base_process, "zmq", Mock()),
            patch.object(base_process, "setproctitle", Mock()),
            patch.object(base_process.signal, "signal"),
            patch.object(base_process.threading, "Thread"),
        )
        for item in patches:
            item.start()
            self.addCleanup(item.stop)

    def test_logserver_never_starts_heartbeat(self):
        logserver.base()

        base_process.threading.Thread.assert_not_called()

    def test_default_starts_heartbeat_for_positive_interval(self):
        process = base_process.baseprocess()

        base_process.threading.Thread.assert_called_once_with(target=process._heartbeat_loop, daemon=True)
        base_process.threading.Thread.return_value.start.assert_called_once_with()

    def test_opt_out_and_zero_interval_do_not_start_heartbeat(self):
        base_process.baseprocess(heartbeat_enabled=False)
        self.config.set("orover", "heartbeat_interval", "0")
        base_process.baseprocess()

        base_process.threading.Thread.assert_not_called()


if __name__ == "__main__":
    unittest.main()
