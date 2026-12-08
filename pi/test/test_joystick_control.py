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


class JoystickControlTest(unittest.TestCase):
    def setUp(self):
        base = types.ModuleType("base_process")
        base.baseprocess = type("FakeBase", (), {
            "__init__": lambda self, **kwargs: setattr(self, "logger", Mock()),
        })
        base.handler = object
        flask = types.ModuleType("flask")
        flask.Flask = FakeFlask
        flask.render_template = Mock()
        flask.jsonify = lambda data: data
        self.request = types.SimpleNamespace(get_json=Mock())
        flask.request = self.request
        socketio = types.ModuleType("flask_socketio")
        socketio.SocketIO = Mock()
        with patch.dict(sys.modules, {"base_process": base, "flask": flask, "flask_socketio": socketio}), \
                patch.object(oroverlib, "readConfig", return_value=(ConfigParser(), None)):
            self.app = runpy.run_path(os.path.join(PI_DIR, "app.py"), run_name="joystick_test_app")
        self.app["p"].send_event = Mock(return_value=True)

    def test_wheel_speeds_and_stop(self):
        for x, y, expected in [
            (0, 100, (0.5, 0.5)),
            (100, 0, (0.5, -0.5)),
            (100, 100, (0.5, 0)),
            (-50, -100, (-0.5, -1 / 6)),
            (0, 0, (0, 0)),
        ]:
            with self.subTest(x=x, y=y):
                self.request.get_json.return_value = {"action": "joystick", "x": x, "y": y}
                response, status = self.app["control"]()
                self.assertEqual(status, 200)
                self.assertTrue(response["status"])
                event = self.app["p"].send_event.call_args.kwargs
                self.assertEqual(event["reason"], oroverlib.cmd.set_motor_speed)
                self.assertAlmostEqual(event["body"]["left_speed"], expected[0])
                self.assertAlmostEqual(event["body"]["right_speed"], expected[1])

    def test_invalid_or_failed_commands(self):
        for value in (None, True, "50", 101, float("nan"), 10 ** 400):
            with self.subTest(value=value):
                self.request.get_json.return_value = {"action": "joystick", "x": value, "y": 0}
                self.assertEqual(self.app["control"]()[1], 400)
                self.app["p"].send_event.assert_not_called()
        self.request.get_json.return_value = {"action": "joystick", "x": 0, "y": 0}
        self.app["p"].send_event.return_value = False
        self.assertEqual(self.app["control"]()[1], 503)


if __name__ == "__main__":
    unittest.main()
