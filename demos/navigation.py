#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""  o R o v e r  Object Recognition and Versatile Exploration Robot
     License      MIT License, Copyright (C) 2026 C v Kruijsdijk & P. Zengers
     Description  Navigation grid encoding and decoding
"""

import threading
import time
from math import cos, isfinite, pi, radians, sin, degrees
import oroverlib as orover








def sensor_to_angle_rad(sensor_name):
    # CHECK THIS ONE
    sensor_name = (sensor_name or "").lower()
    if "left" in sensor_name:
        return pi / 2.0
    if "right" in sensor_name:
        return -pi / 2.0
    if "rear" in sensor_name:
        return pi
    return 0.0


def _world_to_grid(nav_state, x_m, y_m):
    # CHECK THIS ONE
    grid = nav_state["grid"]
    origin = grid["origin_cell"]
    resolution_m = grid["resolution_m"]
    gx = int(round(origin + (x_m / resolution_m)))
    gy = int(round(origin + (y_m / resolution_m)))
    return gx, gy


def _mark_cell(nav_state, gx, gy, value):
    # CHECK THIS ONE
    grid = nav_state["grid"]
    size = grid["size"]
    if 0 <= gx < size and 0 <= gy < size:
        grid["cells"][gy][gx] = value


def update_grid_with_obstacle(nav_state, sensor_name, distance_cm, max_range_m):
    # CHECK THIS ONE
    try:
        distance_cm = float(distance_cm)
    except (TypeError, ValueError):
        return
    if distance_cm <= 0:
        return

    distance_m = distance_cm / 100.0
    if distance_m > max_range_m:
        return

    pose = nav_state["pose"]
    theta = radians(pose.get("heading_deg", 0.0) or 0.0) + sensor_to_angle_rad(sensor_name)
    x0 = pose["x_m"]
    y0 = pose["y_m"]
    x1 = x0 + distance_m * cos(theta)
    y1 = y0 + distance_m * sin(theta)

    gx0, gy0 = _world_to_grid(nav_state, x0, y0)
    gx1, gy1 = _world_to_grid(nav_state, x1, y1)

    _mark_cell(nav_state, gx0, gy0, 0.25)
    _mark_cell(nav_state, gx1, gy1, 1.0)


def _grid_preview(cells, max_size=21):
    # CHECK THIS ONE
    size = len(cells)
    if size <= max_size:
        return cells
    start = (size - max_size) // 2
    end = start + max_size
    return [row[start:end] for row in cells[start:end]]


def build_snapshot_payload(nav_state):
    # CHECK THIS ONE
    pose = nav_state["pose"]
    motion = nav_state.get("motion", {})
    obstacles = nav_state.get("obstacles", {})
    return {
        "pose": {
            "x_m": round(pose["x_m"], 3),
            "y_m": round(pose["y_m"], 3),
            "heading_deg": round(float(pose.get("heading_deg", 0.0) or 0.0), 2),
        },
        "speed": {
            "left_mps": motion.get("left_speed"),
            "right_mps": motion.get("right_speed"),
        },
        "obstacle_count": len(obstacles),
        "ts": nav_state.get("last_update_ts"),
    }


def build_grid_payload(nav_state):
    # CHECK THIS ONE
    grid = nav_state["grid"]
    preview = _grid_preview(grid["cells"], max_size=grid["preview_size"])
    origin_cell = grid["origin_cell"] - max(0, (grid["size"] - grid["preview_size"]) // 2)
    return encode_grid(preview, grid["resolution_m"], origin_cell)




def snapshot_logger_loop(process, log_interval_s):
    # CHECK THIS ONE
    """Log a low-rate navigation snapshot while the BOSS process is running."""
    while process.running:
        time.sleep(log_interval_s)
        with process.nav_state_lock:
            motion = process.nav_state.get("motion", {})
            obstacles = process.nav_state.get("obstacles", {})
            pose = process.nav_state.get("pose", {})
            process.logger.debug(
                "navigation snapshot: x=%.2f y=%.2f heading=%s L=%s R=%s batt=%sV obstacles=%d",
                float(pose.get("x_m", 0.0) or 0.0),
                float(pose.get("y_m", 0.0) or 0.0),
                motion.get("heading"),
                motion.get("left_speed"),
                motion.get("right_speed"),
                process.nav_state.get("battery_voltage"),
                len(obstacles),
            )


def encode_grid(cells, resolution_m, origin_cell):
    # CHECK THIS ONE
    if not isinstance(cells, list) or not cells or not isinstance(cells[0], list) or not cells[0]:
        raise ValueError("grid must be a non-empty rectangular list")

    height = len(cells)
    width = len(cells[0])
    if any(not isinstance(row, list) or len(row) != width for row in cells):
        raise ValueError("grid rows must have equal width")

    sparse_cells = []
    for row_index, row in enumerate(cells):
        for column_index, value in enumerate(row):
            numeric_value = float(value)
            if not isfinite(numeric_value):
                raise ValueError("grid values must be finite")
            scaled_value = round(numeric_value * 100)
            if scaled_value:
                sparse_cells.append([row_index * width + column_index, scaled_value])

    resolution_m = float(resolution_m)
    if not isfinite(resolution_m) or resolution_m <= 0:
        raise ValueError("grid resolution must be finite and positive")

    return {
        "width": width,
        "height": height,
        "cells": sparse_cells,
        "resolution_m": resolution_m,
        "origin_cell": int(origin_cell),
    }


def decode_grid(payload):
    # CHECK THIS ONE
    if not isinstance(payload, dict):
        raise ValueError("grid payload must be an object")

    width = payload.get("width")
    height = payload.get("height")
    cells = payload.get("cells")
    if type(width) is not int or type(height) is not int or width < 1 or height < 1:
        raise ValueError("grid dimensions must be positive integers")
    if width * height > 1_000_000:
        raise ValueError("grid dimensions are too large")
    if not isinstance(cells, list):
        raise ValueError("grid cells must be a list")

    grid = [[0.0] * width for _ in range(height)]
    for cell in cells:
        if not isinstance(cell, list) or len(cell) != 2:
            raise ValueError("grid cells must be [index, value] pairs")
        index, value = cell
        if type(index) is not int or type(value) is not int or not 0 <= index < width * height:
            raise ValueError("grid cell index or value is invalid")
        grid[index // width][index % width] = value / 100.0

    resolution_m = float(payload.get("resolution_m"))
    origin_cell = payload.get("origin_cell")
    if not isfinite(resolution_m) or resolution_m <= 0:
        raise ValueError("grid resolution must be finite and positive")
    if type(origin_cell) is not int:
        raise ValueError("grid origin must be an integer")

    return grid, resolution_m, origin_cell