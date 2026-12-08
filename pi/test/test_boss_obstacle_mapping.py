import threading
import types
import unittest
from unittest.mock import Mock, patch

import boss


class BossObstacleMappingTest(unittest.TestCase):
    def setUp(self):
        size = 7
        self.nav_state = {
            "pose": {"x_m": 0.0, "y_m": 0.0, "heading_deg": 0.0},
            "grid": {"size": size, "cellsize": 0.1},
            "occupancy": bytearray((size * size + 1) // 2),
        }
        self.origin = size // 2
        boss.set_cell(self.origin, self.origin, boss.CELL_CURRENT, self.nav_state)
        self.process = types.SimpleNamespace(
            nav_state_lock=threading.Lock(),
            logger=Mock(),
        )

    def test_marks_ray_free_and_obstacle_endpoint_blocked(self):
        with patch.object(boss, "p", self.process, create=True):
            result = boss.update_navigation_obstacle(self.nav_state, 0.2, 0.0)

        self.assertTrue(result)
        self.assertEqual(
            boss.get_cell(self.origin, self.origin, self.nav_state),
            boss.CELL_CURRENT,
        )
        self.assertEqual(
            boss.get_cell(self.origin + 1, self.origin, self.nav_state),
            boss.CELL_FREE,
        )
        self.assertEqual(
            boss.get_cell(self.origin + 2, self.origin, self.nav_state),
            boss.CELL_BLOCKED,
        )

    def test_handler_accepts_hcsr04_payload_and_maps_sensor_angle(self):
        with patch.object(boss, "p", self.process, create=True):
            result = boss.handler().event_object_detected(
                {"body": {"distance": 20.0, "sensor_angle": 90.0}}
            )

        self.assertTrue(result)
        self.assertEqual(
            boss.get_cell(self.origin, self.origin + 2, self.nav_state),
            boss.CELL_BLOCKED,
        )


if __name__ == "__main__":
    unittest.main()
