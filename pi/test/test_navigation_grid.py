#!/usr/bin/env python3

import json
from math import cos, sin
import os
import sys
import threading
import types
import unittest
from configparser import ConfigParser
from unittest.mock import Mock, patch


PI_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PI_DIR not in sys.path:
    sys.path.insert(0, PI_DIR)

import demos.navigation as nav
import boss as boss


class NavigationGridTest(unittest.TestCase):
    def test_start_navigation_tasks_starts_configured_loops(self):
        config = ConfigParser()
        config.add_section("boss")
        config.set("boss", "snapshot_log_interval", "1.5")
        config.set("boss", "pose_publish_interval", "0.25")
        config.set("boss", "grid_refresh_interval", "7.5")
        process = types.SimpleNamespace(config=config)
        thread_factory = Mock()

        with patch("navigation.threading.Thread", thread_factory):
            nav.start_navigation_tasks(process)

        self.assertEqual(
            thread_factory.call_args_list,
            [
                unittest.mock.call(
                    target=nav.snapshot_logger_loop,
                    args=(process, 1.5),
                    daemon=True,
                ),
                unittest.mock.call(
                    target=nav.publish_pose_loop,
                    args=(process, 0.25, 7.5),
                    daemon=True,
                ),
            ],
        )
        self.assertEqual(thread_factory.return_value.start.call_count, 2)

    def test_create_nav_state_uses_config_and_initializes_grid(self):
        config = ConfigParser()
        config.add_section("boss")
        config.set("boss", "grid_size", "5")
        config.set("boss", "grid_resolution_m", "0.2")
        config.set("boss", "max_obstacle_range_m", "4.0")
        config.set("boss", "grid_preview_size", "3")

        nav_state = nav.create_nav_state(config)

        self.assertEqual(nav_state["grid"]["size"], 5)
        self.assertEqual(nav_state["grid"]["resolution_m"], 0.2)
        self.assertEqual(nav_state["grid"]["max_obstacle_range_m"], 4.0)
        self.assertEqual(nav_state["grid"]["preview_size"], 3)
        self.assertEqual(nav_state["grid"]["origin_cell"], 2)
        self.assertEqual(nav_state["grid"]["cells"], [[0.0] * 5 for _ in range(5)])
        self.assertEqual(nav_state["pose"], {"x_m": 0.0, "y_m": 0.0, "heading_deg": 0.0})

    def test_sparse_grid_round_trip_is_smaller_than_dense_grid(self):
        grid = [[0.0] * 21 for _ in range(21)]
        grid[1][2] = 0.25
        grid[20][20] = 1.0

        encoded = nav.encode_grid(grid, 0.05, 10)
        decoded, resolution, origin = nav.decode_grid(encoded)

        self.assertEqual(encoded["cells"], [[23, 25], [440, 100]])
        self.assertEqual(decoded, grid)
        self.assertEqual(resolution, 0.05)
        self.assertEqual(origin, 10)
        self.assertLess(len(json.dumps(encoded)), len(json.dumps(grid)))

    def test_rejects_malformed_sparse_grid(self):
        with self.assertRaises(ValueError):
            nav.decode_grid({"width": 2, "height": 2, "cells": [[4, 100]], "resolution_m": 0.05, "origin_cell": 1})

    def test_navigation_helpers_separate_pose_from_grid_snapshot(self):
        grid = [[0.0] * 3 for _ in range(3)]
        grid[1][2] = 1.0
        nav_state = {
            "pose": {"x_m": 1.0, "y_m": 2.0, "heading_deg": 30.0},
            "motion": {"left_speed": 0.1, "right_speed": 0.1},
            "obstacles": {},
            "last_update_ts": "2026-11-13T12:00:00.000000",
            "grid": {
                "cells": grid,
                "size": 3,
                "preview_size": 3,
                "resolution_m": 0.05,
                "origin_cell": 1,
            },
        }

        pose = nav.build_snapshot_payload(nav_state)
        sparse_grid = nav.build_grid_payload(nav_state)

        self.assertNotIn("grid", pose)
        self.assertEqual(sparse_grid["cells"], [[5, 100]])

    def test_obstacle_update_marks_sensor_and_obstacle_cells(self):
        nav_state = {
            "pose": {"x_m": 0.0, "y_m": 0.0, "heading_deg": 0.0},
            "grid": {
                "size": 5,
                "resolution_m": 0.1,
                "origin_cell": 2,
                "cells": [[0.0] * 5 for _ in range(5)],
            },
        }

        nav.update_grid_with_obstacle(nav_state, "front", 10, 3.5)

        self.assertEqual(nav_state["grid"]["cells"][2][2], 0.25)
        self.assertEqual(nav_state["grid"]["cells"][2][3], 1.0)

    def test_pose_update_integrates_wheel_speed_over_elapsed_time(self):
        nav_state = {
            "kinematics": {"last_time": 10.0},
            "pose": {"x_m": 0.0, "y_m": 0.0, "heading_deg": 0.0},
        }

        with patch("navigation.time.time", return_value=12.0):
            boss.nav_update_pose_from_motion(nav_state,  1.0, 1.0, 0.3)

        self.assertEqual(nav_state["pose"]["x_m"], 2.0)
        self.assertEqual(nav_state["pose"]["y_m"], 0.0)
        self.assertEqual(nav_state["kinematics"]["last_time"], 12.0)

    def test_base_feedback_updates_pose_and_marks_previous_cell_as_path(self):
        process = types.SimpleNamespace(
            nav_state={
                "pose": {
                    "x_m": 0.0,
                    "y_m": 0.0,
                    "heading_deg": 0.0,
                    "last_update_ts": 10.0,
                },
                "grid": {"size": 5, "cellsize": 0.5},
                "occupancy": bytearray((5 * 5 + 3) // 4),
                "wheel_separation_m": 1.0,
            },
            logger=Mock(),
        )

        with patch.object(boss, "p", process, create=True), patch(
            "boss.time.time", return_value=11.0
        ):
            result = boss.handler().state_base_feedback(
                {"body": {"L": 1.0, "R": 2.0, "r": 0, "p": 0, "y": 0}}
            )
            path_cell = boss.get_cell(2, 2)

        self.assertTrue(result)
        self.assertEqual(path_cell, boss.CELL_PATH)
        self.assertAlmostEqual(process.nav_state["pose"]["x_m"], 1.5 * cos(0.5))
        self.assertAlmostEqual(process.nav_state["pose"]["y_m"], 1.5 * sin(0.5))
        self.assertAlmostEqual(process.nav_state["pose"]["heading_deg"], 57.29577951308232)

    def test_publish_pose_loop_sends_pose_and_grid(self):
        events = []
        process = types.SimpleNamespace(
            running=True,
            nav_state_lock=threading.Lock(),
            nav_state={
                "pose": {"x_m": 1.0, "y_m": 2.0, "heading_deg": 30.0},
                "motion": {},
                "obstacles": {},
                "last_update_ts": None,
                "grid": {
                    "cells": [[0.0]],
                    "size": 1,
                    "preview_size": 1,
                    "resolution_m": 0.05,
                    "origin_cell": 0,
                },
            },
            send_event=lambda **event: events.append(event) or True,
        )

        def stop_after_iteration(_interval):
            process.running = False

        with patch("navigation.time.sleep", side_effect=stop_after_iteration), patch(
            "navigation.time.monotonic", return_value=1.0
        ):
            nav.publish_pose_loop(process, 1.0, 5.0)

        self.assertEqual(
            [event["reason"] for event in events],
            [nav.orover.state.pose, nav.orover.state.navigation_grid],
        )

    def test_snapshot_logger_loop_uses_passed_process(self):
        process = types.SimpleNamespace(
            running=True,
            nav_state_lock=threading.Lock(),
            nav_state={
                "pose": {"x_m": 0.0, "y_m": 0.0},
                "motion": {},
                "obstacles": {},
                "battery_voltage": 12.0,
            },
            logger=Mock(),
        )

        def stop_after_iteration(_interval):
            process.running = False

        with patch("navigation.time.sleep", side_effect=stop_after_iteration):
            nav.snapshot_logger_loop(process, 1.0)

        process.logger.debug.assert_called_once()


if __name__ == "__main__":
    unittest.main()