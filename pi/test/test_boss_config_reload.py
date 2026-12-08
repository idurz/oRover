import configparser
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch


PI_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PI_DIR not in sys.path:
    sys.path.insert(0, PI_DIR)

with patch.dict(sys.modules, {
    "zmq": types.ModuleType("zmq"),
    "setproctitle": types.ModuleType("setproctitle"),
}):
    import boss
    import oroverlib


class BossConfigReloadTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "config.ini"
        self.initial = "[orover]\nloglevel = DEBUG\n"
        self.path.write_text(self.initial, encoding="utf-8")
        config = configparser.ConfigParser()
        config.read_string(self.initial)
        self.process = types.SimpleNamespace(
            config=config,
            configfile=str(self.path),
            logger=Mock(),
            send_event=Mock(return_value=True),
        )
        self.clock = 0.0
        clock_patch = patch.object(boss.time, "monotonic", side_effect=lambda: self.clock)
        clock_patch.start()
        self.addCleanup(clock_patch.stop)
        self.watcher = boss.ConfigWatcher(self.process)
        self.watcher.check()
        self.clock += 2.0
        self.watcher.check()

    def test_broadcasts_full_stable_configuration_only_once(self):
        replacement = self.path.with_suffix(".tmp")
        replacement.write_text(
            "[DEFAULT]\ncommon = shared\n"
            "[orover]\nloglevel = WARNING\nlogformat = %(name)s\n"
            "[hcsr04]\npolling_interval = 0.5\n",
            encoding="utf-8",
        )
        replacement.replace(self.path)

        self.watcher.check()
        self.process.send_event.assert_not_called()
        self.clock += 1.0
        self.watcher.check()
        self.process.send_event.assert_not_called()
        self.clock += 1.0
        self.watcher.check()
        self.watcher.check()

        self.process.send_event.assert_called_once_with(
            src=oroverlib.origin.orover_boss,
            reason=oroverlib.event.configChanged,
            body={"config": {
                "DEFAULT": {"common": "shared"},
                "orover": {
                    "common": "shared",
                    "loglevel": "WARNING",
                    "logformat": "%(name)s",
                },
                "hcsr04": {"common": "shared", "polling_interval": "0.5"},
            }},
        )
        self.assertEqual(self.process.config.get("orover", "loglevel"), "DEBUG")

    def test_invalid_or_missing_config_does_not_replace_last_valid_snapshot(self):
        self.path.write_text("[orover\nsecret\n", encoding="utf-8")
        self.watcher.check()
        self.clock += 2.0
        self.watcher.check()
        self.process.send_event.assert_not_called()
        self.assertEqual(self.process.logger.error.call_count, 1)

        self.path.unlink()
        self.watcher.check()
        self.process.send_event.assert_not_called()

        self.path.write_text("[orover]\nloglevel = INFO\n", encoding="utf-8")
        self.watcher.check()
        self.clock += 2.0
        self.watcher.check()
        self.assertEqual(self.process.send_event.call_count, 1)

    def test_retries_failed_publication(self):
        self.path.write_text("[orover]\nloglevel = INFO\n", encoding="utf-8")
        self.process.send_event.side_effect = [False, True]
        self.watcher.check()
        self.clock += 2.0
        self.watcher.check()
        self.watcher.check()
        self.watcher.check()
        self.assertEqual(self.process.send_event.call_count, 2)

    def test_formatting_only_change_publishes_config(self):
        self.path.write_text("# comment\n" + self.initial, encoding="utf-8")
        self.watcher.check()
        self.clock += 2.0
        self.watcher.check()
        self.process.send_event.assert_called_once()


if __name__ == "__main__":
    unittest.main()
