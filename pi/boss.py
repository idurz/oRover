#!/usr/bin/python
# -*- coding: utf-8 -*-
"""  o R o v e r  Object Recognition and Versatile Exploration Robot
     License      MIT License, Copyright (C) 2026 C v Kruijsdijk & P. Zengers
     Description  The BOSS server for the ROVER. Handles messages related to
                  object recognition, versatile exploration, and navigation state.
"""

import threading
import oroverlib as orover
from base_process import baseprocess
import time
import base64
import configparser
import os
from math import cos, isfinite, pi, radians, sin, degrees

CONFIG_CHECK_INTERVAL = 1.0
CONFIG_SETTLE_SECONDS = 2.0

CELL_UNKNOWN  = 0
CELL_FREE     = 1
CELL_BLOCKED  = 2
CELL_PATH     = 3
CELL_CURRENT  = 4
CELL_GOAL     = 5

# ---------------------------------------------------------------------------
# Message handlers
# ---------------------------------------------------------------------------

class handler:
    """ Contains the handlers for BOSS messages. Each handler takes a message as input and returns a result string.
        The handlers are called by the BOSS server when a message with the corresponding reason is received.
        Handlers do not return a response to the sender, but can perform actions based on the message content,
        like logging or sending new messages to the bus.
    """

    def __check_required_fields_present_and_float(self, body, field_keys):
        for key in field_keys:
            if key not in body:
                p.logger.error(f"Missing field {key} in message")
                return False
            try:
                float(body[key])
            except (ValueError, TypeError):
                if body[key] == "null":
                    p.logger.warning(f"Field {key} is null in message")
                    return True
                else:
                    p.logger.error(f"Field {key} is not a valid float in message")
                    return False
        return True
    
    def event_heartbeat(self, msg):
        global heartbeats
        if "me" in msg and "ts" in msg:
           heartbeats[msg["me"]] = msg["ts"]
           p.logger.debug(f"Stored heartbeat from {msg['me']}")

    def cmd_reset(self, msg):
        body = msg.get("body")
        if isinstance(body, dict) and body.get("target") == "navigation":
            reset_navigation()


    def event_object_detected(self, message):
        body = message.get('body', {})
        field_keys = ("distance", "sensor_angle")
        for key in field_keys:
            if key not in body:
                p.logger.error(f"Missing field {key} in message {message}")
                return False
        distance = _as_float(body["distance"])
        angle = _as_float(body["sensor_angle"])
        update_navigation_obstacle(p.nav_state, distance / 100.0, angle)
    

    def state_motion(self, message):
        # NOT IMPLEMENTED
        # Handle motion state updates from the UGV. Based on request to UGV T=126 and Response T=1002 messages.
        #body = message.get("body", {})
        #field_keys = ("r",  # "r": roll angle (side-to-side tilt)
        #              "p",  # "p": pitch angle (front-to-back tilt)
        #              "y",  # "y": yaw angle (rotation around vertical axis)
        #              "ax",  # "ax": acceleration in x-axis
        #              "ay",  # "ay": acceleration in y-axis
        #              "az",  # "az": acceleration in z-axis
        #              "gx",  # "gx": gyroscope x-axis
        #              "gy",  # "gy": gyroscope y-axis
        #              "gz",  # "gz": gyroscope z-axis
        #              "mx",  # "mx": magnetometer x-axis
        #              "my",  # "my": magnetometer y-axis
        #              "mz",  # "mz": magnetometer z-axis    
        #             "temp")  # "temp": temperature
        #if not self.__check_required_fields_present_and_float(body, field_keys):
        #    return False
        p.logger.debug("Received UGV motion fields: %s. NO ACTION TAKEN on this message")
        return True


    def state_base_feedback(self, message):
        # Handle base feedback updates from the UGV. Based on request to UGV T=130 and Response T=1001 messages.
        body = message.get("body", {})

        field_keys = ("L",  # "L": left motor speed
                      "R",  # "R": right motor speed
                      "r",  # "r": roll angle (side-to-side tilt)
                      "p",  # "p": pitch angle (front-to-back tilt)
                      "y")  # "y": yaw angle (rotation around vertical axis)
        if not self.__check_required_fields_present_and_float(body, field_keys):
            p.logger.warning("Missing required base feedback fields: %s", body)
            return False

        # We have a left speed and a right speed, together with a timestamp, we can update the navigation grid accordingly.
        with p.nav_state_lock:
            return update_navivation_state(p.nav_state,
                                           _as_float(body.get("L")),
                                           _as_float(body.get("R")))


    def state_battery(self, message):
        body = message.get("body", {})
        voltage = _as_float(body.get("v", body.get("voltage")))
        if voltage is None:
            return True

        # Recovery: clear low-battery flag once voltage returns above low threshold
        if voltage >= p.battery_low_voltage:
            if p.battery_low_warned:
                p.logger.info("Battery voltage recovered to %.2fV (threshold %.2fV)", voltage, p.battery_low_voltage)
            p.battery_low_warned = False
            p.battery_shutdown_sent = False
            return True

        # Below shutdown threshold — send shutdown once
        if voltage <= p.battery_shutdown_voltage and not p.battery_shutdown_sent:
            p.logger.critical("Battery voltage %.2fV at or below shutdown threshold %.2fV — sending shutdown", voltage, p.battery_shutdown_voltage)
            p.battery_shutdown_sent = True
            p.battery_low_warned = True
            p.send_event(
                src=orover.origin.orover_boss,
                reason=orover.cmd.shutdown,
                body={"reason": "battery_critical", "voltage": voltage},
            )
            return True

        # Below low threshold — warn once
        if not p.battery_low_warned:
            p.logger.warning("Battery voltage %.2fV below low threshold %.2fV — sending lowBattery event", voltage, p.battery_low_voltage)
            p.battery_low_warned = True
            p.send_event(
                src=orover.origin.orover_boss,
                reason=orover.event.lowBattery,
                body={"voltage": voltage},
            )
        return True


class base(baseprocess):
    def run(self):
        watcher = ConfigWatcher(self)
        next_check = time.monotonic()
        while self.running:
            now = time.monotonic()
            if now >= next_check:
                watcher.check()
                next_check = time.monotonic() + CONFIG_CHECK_INTERVAL

            timeout_ms = max(0, int((next_check - time.monotonic()) * 1000))
            if self.sub.poll(timeout_ms):
                self.handle_message(self.sub.recv_string())


def config_snapshot(config):
    snapshot = {
        section: dict(config.items(section, raw=True))
        for section in config.sections()
    }
    if config.defaults():
        snapshot[config.default_section] = dict(config.defaults())
    return snapshot


class ConfigWatcher:
    def __init__(self, process):
        self.process = process
        self.last_snapshot = config_snapshot(process.config)
        self.last_signature = None
        self.pending_signature = None
        self.pending_since = 0.0

    def check(self):
        try:
            signature = self._signature(os.stat(self.process.configfile))
        except OSError as exc:
            self.pending_signature = None
            self.process.logger.error("Cannot stat configuration file: %s", exc)
            return

        if signature == self.last_signature:
            self.pending_signature = None
            return
        if signature != self.pending_signature:
            self.pending_signature = signature
            self.pending_since = time.monotonic()
            return
        if time.monotonic() - self.pending_since < CONFIG_SETTLE_SECONDS:
            return

        config = configparser.ConfigParser()
        try:
            with open(self.process.configfile, encoding="utf-8") as config_file:
                config.read_file(config_file)
                file_signature = self._signature(os.fstat(config_file.fileno()))
            if file_signature != signature or self._signature(os.stat(self.process.configfile)) != signature:
                self.pending_signature = None
                return
        except (OSError, UnicodeError, configparser.Error) as exc:
            self.process.logger.error("Cannot read configuration file (%s)", type(exc).__name__)
            return

        snapshot = config_snapshot(config)
        if self.last_signature is not None or snapshot != self.last_snapshot:
            if not self.process.send_event(
                src=orover.origin.orover_boss,
                reason=orover.event.configChanged,
                body={"config": snapshot},
            ):
                self.process.logger.error("Cannot publish configuration change")
                return
            self.last_snapshot = snapshot
            self.process.logger.info("Published configuration change")

        self.last_signature = signature
        self.pending_signature = None

    @staticmethod
    def _signature(stat):
        return (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)


def _as_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def set_cell(x, y, value, nav_state=None):
    if nav_state is None:
        nav_state = p.nav_state
    grid_size = nav_state["grid"]["size"]
    if not (0 <= x < grid_size and 0 <= y < grid_size):
        return
    index = y * grid_size + x
    byte_index = index // 2
    shift = (index % 2) * 4
    occupancy = nav_state["occupancy"]
    occupancy[byte_index] &= ~(0b1111 << shift)
    occupancy[byte_index] |= (value & 0b1111) << shift


def get_cell(x, y, nav_state=None):
    if nav_state is None:
        nav_state = p.nav_state
    grid_size = nav_state["grid"]["size"]
    if not (0 <= x < grid_size and 0 <= y < grid_size):
        return CELL_UNKNOWN
    index = y * grid_size + x
    byte_index = index // 2
    shift = (index % 2) * 4
    return (nav_state["occupancy"][byte_index] >> shift) & 0b1111


def reset_navigation():
    with p.nav_state_lock:
        nav_state = p.nav_state
        nav_state["occupancy"][:] = bytes(len(nav_state["occupancy"]))
        nav_state["pose"].update(x_m=0.0, y_m=0.0, heading_deg=0.0, last_update_ts=time.time())
        origin = nav_state["grid"]["size"] // 2
        set_cell(origin, origin, CELL_CURRENT)


def update_navigation_obstacle(nav_state, distance, angle):
    # Mark free cells along a sensor ray and its measured endpoint as blocked

    distance = _as_float(distance) # meters
    angle = _as_float(angle) # degrees

    # Extract relevant navigation grid and robot pose information.
    grid = nav_state["grid"]
    grid_size = grid["size"]
    cellsize = _as_float(grid["cellsize"])
    pose = nav_state["pose"]
    pose_x = _as_float(pose.get("x_m", 0.0))
    pose_y = _as_float(pose.get("y_m", 0.0))
    heading = _as_float(pose.get("heading_deg", 0.0))

    with p.nav_state_lock:
        origin = grid_size // 2
        start_x = round(origin + pose_x / cellsize)
        start_y = round(origin + pose_y / cellsize)
        # Rotate the sensor bearing into the map frame and project the range.
        theta = radians(heading + angle)
        endpoint_x = origin + (pose_x + distance * cos(theta)) / cellsize
        endpoint_y = origin + (pose_y + distance * sin(theta)) / cellsize
        if not isfinite(endpoint_x) or not isfinite(endpoint_y):
            p.logger.error("Obstacle endpoint is outside the representable grid range")
            return False
        end_x = round(endpoint_x)
        end_y = round(endpoint_y)

        if not (0 <= start_x < grid_size and 0 <= start_y < grid_size):
            p.logger.warning("Robot pose is outside the navigation grid")
            return False

        # Initialize Bresenham's line algorithm variables for ray tracing.
        x, y = start_x, start_y
        dx = abs(end_x - start_x)
        dy = abs(end_y - start_y)
        step_x = 1 if start_x < end_x else -1
        step_y = 1 if start_y < end_y else -1
        error = dx - dy

        # Bresenham's line walk visits each grid cell crossed by the measurement.
        while True:
            if not (0 <= x < grid_size and 0 <= y < grid_size):
                break

            at_endpoint = x == end_x and y == end_y
            if at_endpoint:
                if (x, y) != (start_x, start_y):
                    set_cell(x, y, CELL_BLOCKED, nav_state)
            # Only clear unknown cells; don't erase earlier obstacle or path data.
            elif get_cell(x, y, nav_state) == CELL_UNKNOWN:
                set_cell(x, y, CELL_FREE, nav_state)

            if at_endpoint:
                break
            twice_error = 2 * error
            if twice_error > -dy:
                error -= dy
                x += step_x
            if twice_error < dx:
                error += dx
                y += step_y

    return True


def update_navivation_state(nav_state, left_speed, right_speed):
    # update navigation pose based on current motion and time difference
    now = time.time()
    timedif = max(0.0, now - nav_state["pose"]["last_update_ts"])
    nav_state["pose"]["last_update_ts"] = now
        
    velocity = 0.5 * (left_speed + right_speed)
    theta = radians(nav_state["pose"].get("heading_deg", 0.0) or 0.0)
    angular_velocity = (right_speed - left_speed) / nav_state["wheel_separation_m"]   
    delta_theta = angular_velocity * timedif
    
    theta_mid = theta + delta_theta / 2
    current_x = nav_state["pose"]["x_m"]
    current_y = nav_state["pose"]["y_m"]
    new_x = current_x + velocity * timedif * cos(theta_mid)
    new_y = current_y + velocity * timedif * sin(theta_mid)
    new_heading = (degrees(theta + delta_theta)) % 360
    
    cellsize = nav_state["grid"]["cellsize"]
    if not isfinite(cellsize) or cellsize <= 0:
        p.logger.error("Invalid navigation grid cell size: %s", cellsize)
        return False

    # create path the robot has traveled on the occupancy grid    
    origin = nav_state["grid"]["size"] // 2
    x = round(origin + current_x / cellsize)
    y = round(origin + current_y / cellsize)
    end_x = round(origin + new_x / cellsize)
    end_y = round(origin + new_y / cellsize)

    dx = abs(end_x - x)
    dy = abs(end_y - y)
    step_x = 1 if x < end_x else -1
    step_y = 1 if y < end_y else -1
    error = dx - dy

    while True:
        set_cell(x, y, CELL_PATH)
        if x == end_x and y == end_y:
            break
        twice_error = 2 * error
        if twice_error > -dy:
            error -= dy
            x += step_x
        if twice_error < dx:
            error += dx
            y += step_y

    set_cell(end_x, end_y, CELL_CURRENT)
    nav_state["pose"]["x_m"] = new_x
    nav_state["pose"]["y_m"] = new_y
    nav_state["pose"]["heading_deg"] = new_heading
    return True


def publish_grid_loop(process, publish_interval):
    # when grid_publish_interval > 0, start this loop in a background thread
    # publish the grid each interval_seven if it hasn't changed
    while process.running:
        time.sleep(publish_interval)
        with process.nav_state_lock:
            grid_size = process.nav_state["grid"]["size"]
            map_data = {
                        "width": grid_size,
                        "height": grid_size,
                        "occupancy": base64.b64encode(process.nav_state["occupancy"]).decode("ascii"),
                        "bits_per_cell": 4,
                        "resolution_m": process.nav_state["grid"]["cellsize"],
                        "origin_cell": grid_size // 2,
                        "heading_deg": process.nav_state["pose"]["heading_deg"],
                       }
        process.send_event(
                           src=orover.origin.orover_boss,
                           reason=orover.state.navigation_grid,
                           body=map_data,
                          )


#### Main execution starts here ####
if __name__ == "__main__":
    heartbeats = {}
    h = handler()
    p = base(handler=h)

    # Initialize navigation state lock and state
    grid_size = p.config.getint("boss", "grid_size", fallback=40)
    grid_cellsize = p.config.getfloat("boss", "grid_resolution_m", fallback=0.1)
    publish_interval = p.config.getfloat("boss", "grid_publish_interval", fallback=0.5)
    # Wheel separation for kinematics calculations
    wheel_separation_m = p.config.getfloat("boss", "wheel_separation_m", fallback=0.3)    
    if wheel_separation_m <= 0:
        p.logger.error("Invalid wheel separation: %.2f", wheel_separation_m)
        wheel_separation_m = 0.3  # fallback to default value

    p.nav_state = {"pose": {"x_m": 0.0,
                            "y_m": 0.0,
                            "heading_deg": 0.0,
                            "last_update_ts": time.time()
                           },
                    "grid": {"size": grid_size,
                             "cellsize": grid_cellsize,
                             "publish_interval": publish_interval
                            },
                    "occupancy": bytearray((grid_size * grid_size + 1) // 2),
                    "wheel_separation_m": wheel_separation_m
                   }
    p.nav_state_lock = threading.Lock()
    set_cell(grid_size // 2, grid_size // 2, CELL_CURRENT)

    # Start background task for pose publishing
   
    if publish_interval > 0:
        threading.Thread(target=publish_grid_loop,
                         args=(p, publish_interval),
                         daemon=True).start()

    # Battery protection state
    p.battery_low_voltage = p.config.getfloat("boss", "battery_low_voltage", fallback=3.5)
    p.battery_shutdown_voltage = p.config.getfloat("boss", "battery_shutdown_voltage", fallback=3.2)
    p.battery_low_warned = False
    p.battery_shutdown_sent = False
    
    p.run()