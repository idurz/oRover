#!/usr/bin/env python3

import os
import runpy
import sys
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


class PoseBridgeTest(unittest.TestCase):
    def setUp(self):
        base_module = types.ModuleType("base_process")
        base_module.baseprocess = type("FakeBase", (), {
            "__init__": lambda self, **kwargs: setattr(self, "logger", Mock()),
        })
        base_module.handler = object
        flask_module = types.ModuleType("flask")
        flask_module.Flask = FakeFlask
        flask_module.render_template = Mock()
        flask_module.jsonify = lambda data: data
        flask_module.request = Mock()
        socket_module = types.ModuleType("flask_socketio")
        socket_module.SocketIO = lambda *args, **kwargs: types.SimpleNamespace(emit=Mock())
        config = ConfigParser()
        with patch.dict(sys.modules, {
            "base_process": base_module,
            "flask": flask_module,
            "flask_socketio": socket_module,
        }), patch.object(oroverlib, "readConfig", return_value=(config, None)):
            self.boss = runpy.run_path(os.path.join(PI_DIR, "boss.py"), run_name="pose_test_boss")
            self.app = runpy.run_path(os.path.join(PI_DIR, "app.py"), run_name="pose_test_app")

    def test_feedback_reaches_browser_and_snapshot_in_both_directions(self):
        app_handler = self.app["handler"]()
        events = []

        def publish(**event):
            events.append(event)
            return app_handler.state_pose({"body": event["body"]})

        process = types.SimpleNamespace(
            nav_state={
                "pose": {"x_m": 0.0, "y_m": 0.0, "heading_deg": 0.0, "last_update_ts": 10.0},
                "grid": {"size": 5, "cellsize": 0.5},
                "occupancy": bytearray(7),
                "wheel_separation_m": 1.0,
            },
            logger=Mock(),
            send_event=publish,
        )
        handle_feedback = self.boss["handler"]().state_base_feedback
        handle_feedback.__globals__["p"] = process

        for timestamp, speed in ((11.0, 1.0), (12.0, -1.0)):
            with patch.object(self.boss["time"], "time", return_value=timestamp):
                self.assertTrue(handle_feedback({"body": {"L": speed, "R": speed, "r": 0, "p": 0, "y": 0}}))

        self.assertEqual([event["reason"] for event in events], [oroverlib.state.pose] * 2)
        emits = self.app["socketio"].emit.call_args_list
        self.assertEqual(emits[0].args, ("pose", {"x": 1.0, "y": 0.0, "h": 0.0}))
        self.assertEqual(emits[1].args, ("pose", {"x": 0.0, "y": 0.0, "h": 0.0}))
        self.assertEqual(self.app["grid_data"]()["robot"], [0.0, 0.0, 0.0])

    def test_invalid_pose_is_not_forwarded(self):
        handle_pose = self.app["handler"]().state_pose
        self.assertFalse(handle_pose({"body": {"pose": {"x_m": "nan", "y_m": 0, "heading_deg": 0}}}))
        self.app["socketio"].emit.assert_not_called()
        self.assertEqual(self.app["grid_data"]()["robot"], {})


if __name__ == "__main__":
    unittest.main()
