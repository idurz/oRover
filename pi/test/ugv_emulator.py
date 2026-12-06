#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""Emulate the UGV answer to T=130 (base feedback) to test the pose system.

Reads a command file with one segment per line:

    <left_speed> <right_speed> <seconds>

(whitespace or comma separated, '#' starts a comment). For every segment the
script publishes state.base_feedback events (the same event ugv.py creates from
a T=1001 serial answer) at a fixed interval, carrying L, R, r, p, y, v, temp.
Yaw is integrated from the wheel speeds so the feedback stays consistent.
"""

from __future__ import annotations

import argparse
import math
import os
import sys
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
_PI_DIR = os.path.abspath(os.path.join(_HERE, ".."))
if _PI_DIR not in sys.path:
    sys.path.insert(0, _PI_DIR)

import oroverlib as orover

from bus_testlib import BusProbe, build_message, default_config_path, enum_to_topic, read_eventbus_config


def read_commands(path: str) -> list[tuple[float, float, float]]:
    commands: list[tuple[float, float, float]] = []
    with open(path, "r", encoding="utf-8") as fh:
        for lineno, raw in enumerate(fh, start=1):
            line = raw.split("#", 1)[0].replace(",", " ").split()
            if not line:
                continue
            if len(line) != 3:
                raise SystemExit(f"{path}:{lineno}: expected '<left> <right> <seconds>', got {raw.strip()!r}")
            try:
                left, right, seconds = (float(v) for v in line)
            except ValueError:
                raise SystemExit(f"{path}:{lineno}: non-numeric value in {raw.strip()!r}")
            if seconds < 0:
                raise SystemExit(f"{path}:{lineno}: duration must be >= 0")
            commands.append((left, right, seconds))
    return commands


def main() -> int:
    parser = argparse.ArgumentParser(description="Emulate UGV T=130 base feedback from a command file")
    parser.add_argument("file", help="Command file: '<left> <right> <seconds>' per line")
    parser.add_argument("--config", default=default_config_path(), help="Path to config.ini")
    parser.add_argument("--interval", type=float, default=0.1, help="Feedback interval in seconds (default: 0.1)")
    parser.add_argument("--wheel-separation", type=float, default=0.17,
                        help="Wheel separation in meters, used to integrate yaw (default: 0.17)")
    parser.add_argument("--voltage", type=float, default=12.0, help="Reported battery voltage (default: 12.0)")
    parser.add_argument("--loops", type=int, default=1, help="Repeat the file N times (0 = infinite)")
    parser.add_argument("--stop-after", action="store_true",
                        help="Send a final feedback with L=R=0 after the last segment")
    args = parser.parse_args()

    if args.interval <= 0 or args.wheel_separation <= 0:
        raise SystemExit("interval and wheel-separation must be > 0")

    commands = read_commands(args.file)
    if not commands:
        raise SystemExit("No commands found in file")

    pub_endpoint, sub_endpoint = read_eventbus_config(args.config)
    topic = enum_to_topic(orover.state.base_feedback)
    print(f"INFO: pub={pub_endpoint} sub={sub_endpoint} topic={topic} segments={len(commands)}")

    yaw_deg = 0.0

    def send(probe: BusProbe, left: float, right: float) -> None:
        body = {
            "L": left, "R": right,
            "r": 0.0, "p": 0.0, "y": round(yaw_deg, 2),
            "temp": 25.0, "v": args.voltage,
        }
        msg = build_message(src=orover.origin.sensor_imu, reason=orover.state.base_feedback,
                            body=body, me="ugv_emulator")
        probe.publish(topic, msg, repeat=1, interval_s=0.0)

    with BusProbe(pub_endpoint, sub_endpoint, subscriptions=[]) as probe:
        try:
            loops_done = 0
            while args.loops == 0 or loops_done < args.loops:
                for left, right, seconds in commands:
                    print(f"INFO: left={left} right={right} for {seconds}s")
                    end = time.monotonic() + seconds
                    last = time.monotonic()
                    while True:
                        send(probe, left, right)
                        remaining = end - time.monotonic()
                        if remaining <= 0:
                            break
                        time.sleep(min(args.interval, remaining))
                        now = time.monotonic()
                        yaw_deg = (yaw_deg + math.degrees((right - left) / args.wheel_separation * (now - last))) % 360.0
                        last = now
                loops_done += 1
            if args.stop_after:
                send(probe, 0.0, 0.0)
        except KeyboardInterrupt:
            print("\nINFO: stopped by user")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
