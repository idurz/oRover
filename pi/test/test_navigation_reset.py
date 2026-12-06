import os
import runpy
import sys
import threading
import types
import unittest
from configparser import ConfigParser
from unittest.mock import Mock, patch


PI_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PI_DIR not in sys.path:
    sys.path.insert(0, PI_DIR)

import oroverlib


class FakeFlask:
    def __init__(self, *args, **kwargs):
        self.config = {}

    def route(self, *args, **kwargs):
        return lambda function: function


class NavigationResetTest(unittest.TestCase):
    def test_control_request_reaches_boss(self):
        base = types.ModuleType("base_process")
        base.baseprocess = type("FakeBase", (), {
            "__init__": lambda self, **kwargs: setattr(self, "logger", Mock()),
        })
        base.handler = object
        flask = types.ModuleType("flask")
        flask.Flask = FakeFlask
        flask.render_template = Mock()
        flask.jsonify = lambda data: data
        flask.request = types.SimpleNamespace(get_json=lambda: {"action": "reset_navigation"})
        socketio = types.ModuleType("flask_socketio")
        socketio.SocketIO = Mock()
        with patch.dict(sys.modules, {"base_process": base, "flask": flask, "flask_socketio": socketio}), \
                patch.object(oroverlib, "readConfig", return_value=(ConfigParser(), None)):
            boss = runpy.run_path(os.path.join(PI_DIR, "boss.py"), run_name="reset_test_boss")
            app = runpy.run_path(os.path.join(PI_DIR, "app.py"), run_name="reset_test_app")

        process = types.SimpleNamespace(
            nav_state={
                "grid": {"size": 5},
                "occupancy": bytearray([0x33] * 13),
                "pose": {"x_m": 2.0, "y_m": 1.0, "heading_deg": 90.0, "last_update_ts": 0.0},
            },
            nav_state_lock=threading.Lock(),
        )
        boss["handler"].cmd_reset.__globals__["p"] = process
        handler = boss["handler"]()

        def send_event(**event):
            self.assertEqual(event["reason"], oroverlib.cmd.reset)
            handler.cmd_reset({"body": event["body"]})
            return True

        app["p"].send_event = send_event
        with patch.object(boss["time"], "time", return_value=100.0):
            response, status = app["control"]()
        self.assertEqual((response, status), ({"status": "reset_requested"}, 202))
        expected = bytearray(13)
        expected[6] = 4
        self.assertEqual(process.nav_state["occupancy"], expected)
        self.assertEqual(process.nav_state["pose"], {
            "x_m": 0.0, "y_m": 0.0, "heading_deg": 0.0, "last_update_ts": 100.0,
        })


if __name__ == "__main__":
    unittest.main()
