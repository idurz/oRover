#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""  o R o v e r  Object Recognition and Versatile Exploration Robot
     License      MIT License, Copyright (C) 2026 C v Kruijsdijk & P. Zengers
     Description  interface for UGV control (motor commands etc)
"""
import oroverlib as orover
from base_process import baseprocess
import serial
import time
import zmq
import json
import sys
import threading


class handler:
    """ Contains the handlers for UGV messages. Each handler takes a message as input and returns a result string. 
        The handlers are called by the UGV server when a message with the corresponding reason is received.
        Handlers do not return a response to the sender, but can perform actions based on the message content, 
        like logging or sending new messages to the bus.
    """
    def __init__(self):
        self.ismoving = False # Checks if robot is currently moving, to prevent sending multiple movement commands at the same time. 

    
    def _route_check(self, route):
        # Check if route is valid, meaning it is a list of segments with valid distance and angle parameters. 
        if not isinstance(route, list) or not route:
            return False
        for step in route:
            if not isinstance(step, dict):
                return False
            if "distance" not in step and "angle" not in step:
                b.logger.error(f"Route step {step} is missing distance or angle parameter") 
                return False
            if "distance" in step and not isinstance(step["distance"], (int, float)):
                b.logger.error(f"Route step {step} has invalid distance parameter")
                return False
            if "angle" in step and not isinstance(step["angle"], (int, float)):
                b.logger.error(f"Route step {step} has invalid angle parameter")
                return False
        return True

    def _start_motion(self, *args, **kwargs):
        self.ismoving = True
        ugv._stop_event.clear() # CvK Clear stop event before starting motion

        self.mv_thread = threading.Thread(target=ugv.move_rover_thread, args=args, kwargs=kwargs, daemon=True)
        self.mv_thread.start()

    def cmd_move(self,message):
        # Handle move command, expects body to contain "left_speed" and "right_speed" parameters, 
        # which are the speeds for the left and right wheels in m/s. This action will nog stop until 
        # a stop command is received, or another move command is received while already moving. 
        # 
        # A move is a route with one segment with the given speeds, and no distance or angle limit. 
        # The robot should keep sending motor commands
        route = None
        if self.ismoving:
            b.logger.warning("cmd_move ignored: robot is already moving")
            return False
        body = message.get('body') or {}
        if "left_speed" not in body:
            b.logger.warning(f"cmd_move received without left_speed parameter in body, defaulting to 0")
            left_speed = self.linear_speed
        else:
            left_speed = body.get('left_speed')
        if "right_speed" not in body:
            b.logger.warning(f"cmd_move received without right_speed parameter in body, defaulting to 0")
            right_speed = self.linear_speed
        else:
            right_speed = body.get('right_speed')  
        route = [{"left_speed": left_speed, "right_speed": right_speed, "distance": None, "angle": None}]
        b.logger.debug(f"cmd_move starting motion with route {route}")
        self._start_motion(route)

    def cmd_moveTo(self,message):
        # Handle moveTo command, expects body to contain "distance" and "angle" parameters, which are the distance in meters 
        # and angle in degrees to move relative to current position. The robot should calculate the required wheel speeds 
        # and durations to achieve the desired movement, and send the appropriate motor commands to the serial port. 
        # 
        # A moveTo is a route with one segment with the given distance and angle, and default speeds. 
        route = None
        if self.ismoving:
            b.logger.warning("cmd_moveTo ignored: robot is already moving")
            return False
        body = message.get('body') or {}

        # check for distance and angle parameters in body, and use default values if not provided
        if "distance" not in body:
            b.logger.warning(f"cmd_moveTo received without distance parameter in body, defaulting to 0")
            distance = 0
        else:
            distance = body.get('distance')

        if "angle" not in body:
            b.logger.warning(f"cmd_moveTo received without angle parameter in body, defaulting to 0")
            angle = 0
        else:
            angle = body.get('angle')

        route = [{"distance": distance, "angle": angle}]
        b.logger.debug(f"cmd_moveTo starting motion with route {route}")
        self._start_motion(route)

    def cmd_moveRoute(self, message):
        # Handle route command, expects body to contain a route list with distance/angle steps.
        if self.ismoving:
            b.logger.warning("cmd_moveRoute ignored: robot is already moving")
            return False
        body = message.get('body') or {}
        if "id" not in body:
            b.logger.warning(f"cmd_moveRoute received without id parameter in body, defaulting to unknown")
            route_id = "unknown"
        else:
            route_id = body.get("id")

        route = body.get("route") or []
        if not isinstance(route, list) or not route:
            b.logger.warning(f"cmd_moveRoute ignored: route {route_id} has invalid or empty route")
            return False
        if not self._route_check(route):
            b.logger.warning(f"cmd_moveRoute ignored: route {route_id} contains invalid steps in message {message.get('id')}")
            return False
        
        b.logger.debug(f"cmd_moveRoute id {route_id} starting motion with route {route}")
        self._start_motion(route)

#    def event_obstacleDetected(self, message):
#        # Handle obstacle detected event, expects body to contain "distance" and "angle" parameters, which are the distance 
#        # in meters and angle in degrees to the detected obstacle relative to the robot. 
#        if not self.ismoving:
#            b.logger.warning("event_obstacleDetected received but robot is not moving, ignoring")
#            return False
#        body = message.get('body') or {}
#        distance = body.get('distance')
#        sensor_angle = body.get('sensor_angle')
#        b.logger.info(f"Obstacle detected at distance {distance} m and angle {sensor_angle} deg")
#
#        if sensor_angle < -25 or sensor_angle > 25: # CvK hardcoded to see if it works
#            b.logger.info(f"Obstacle detected angle between -25 and 25 {sensor_angle} deg")
#            ugv._stop_event.set() # CvK event detected so STOP
#            ugv._stop() # CvK Stop
#
#        return True

    def cmd_getParam(self,message):
        # Retrieve IMU Data {"T":126} Used to obtain IMU information, including heading angle, geomagnetic field, acceleration, attitude, temperature, etc.
        b.logger.debug("cmd_getParam received")
        s = json.dumps({"T":"126"})
        ugv.write_serial(s)

    def cmd_setParam(self,message):
        # Retrieve IMU Data
        b.logger.debug("cmd_setParam received")
        s = json.dumps({"T":3,"lineNum":2,"Text":"Rudi"})
        ugv.write_serial(s)

    def cmd_set_motor_speed(self, message):
        # Handle motor speed command
        body = message.get('body', {})
        b.logger.debug("cmd_set_motor_speed body=%s", body)
        if not "left_speed" in body or not "right_speed" in body:
            b.logger.warning("cmd_set_motor_speed received without left_speed or right_speed")
            return False
        # body={"left_speed": left_speed, "right_speed": right_speed})
        s = json.dumps({"T":1,"L":body.get("left_speed"),"R":body.get("right_speed")})
        # set this speed as default for move and moveTo commands, until another speed command is received
        # ugv.linear_speed = body.get("left_speed")
        # ugv.angular_speed = body.get("right_speed")
        ugv.write_serial(s)

    def cmd_stop(self, message): # CvK Stop if threading is activated to stop
        b.logger.info("Stop command received")
        ugv._stop()
        return True
    
    def event_object_detected(self, message): # CvK receive distance and stop

        body = message.get("body") or {}
        distance = body.get("distance")
        sensor_angle = body.get("sensor_angle")

        b.logger.warning(f"Event_object_detected - Obstacle detected at distance {distance} m, sensor angle {sensor_angle} ")

        if sensor_angle > -25 and sensor_angle < 25: # CvK hardcoded to see if it works
            b.logger.info(f"Obstacle detected angle between -25 and 25 {sensor_angle} deg")
            ugv._stop_event.set() # CvK event detected so STOP
            ugv._stop() # CvK Stopugv._stop()

        return True

class ugv:
    """ Handler class for UGV messages, received via serial port. The handler functions parse the incoming serial data, 
        extract relevant information, and send new messages to the bus based on the content of the serial data. 
    """
    def __init__(self):
        b.logger.debug("Initializing UGV handler")
        self.linear_speed = b.config.getfloat("ugv", "linear_speed", fallback=0.5) # Default linear speed in m/s
        self.angular_speed = b.config.getfloat("ugv", "angular_speed", fallback=90.0) # Default angular speed in degrees/s
        self.cmd_period = b.config.getfloat("ugv", "cmd_period", fallback=0.1) # Default command period in seconds
        self._stop_event = threading.Event()  # CvK Stop event in case of f.e. object_detected
        self.ugv_updates_interval = b.config.getint("ugv", "ugv_updates_interval", fallback=1234) 
        b.logger.debug(f"ugv_updates_interval: {self.ugv_updates_interval}")
        self._serial_rx_buffer = ""
        self.serial_port = None
        self.voltage = 12.0 # Dummy voltage value until we receive real data from the UGV firmware, to prevent None values in the UI and logs before the first battery message is received.
        self.low_voltage = b.config.getfloat("boss", "battery_low_voltage", fallback=3.5)
        self.shutdown_voltage = b.config.getfloat("boss", "battery_shutdown_voltage", fallback=3.2)

        # Stores the current route to follow for moveTo commands, which can be used to implement obstacle avoidance or dynamic path replanning in the future.
        self.routetogo = None 

 

    def _update_loop(self):
        # Heartbeat update loop, sending an update event request at the configured interval
        time.sleep(10) # Initial delay before starting updates, to allow system to initialize and open serial port

        b.logger.debug(f"Starting update loop with interval {self.ugv_updates_interval} and enabled value {self.ugv_updates_enabled}")
        # Initialize the next update type to first one in ugv_updates_enabled and when index larger then count start over
        self._update_index = 0
        self._next_update_type = self.ugv_updates_enabled[self._update_index]
        while b.running:
            if self.ugv_updates_enabled:
                serialmsg = json.dumps({"T":str(self._next_update_type)})
                self.write_serial(serialmsg, source="update_loop")
                self._update_index = (self._update_index + 1) % len(self.ugv_updates_enabled)
                self._next_update_type = self.ugv_updates_enabled[self._update_index]   
            time.sleep(self.ugv_updates_interval)

    def open_serial(self):
        # Open the serial port for communication with the UGV, using the configuration parameters from the config file
        serial_dev = b.config.get("serial", "port", fallback="/dev/ttyUSB0")
        serial_baud = b.config.getint("serial", "baudrate", fallback=115200)
        serial_timeout = b.config.getfloat("serial", "timeout", fallback=0.1)
        b.logger.info(f"Opening serial port {serial_dev} with baudrate {serial_baud}")
        self.serial_port = serial.Serial(serial_dev, baudrate=serial_baud, timeout=serial_timeout)

    def close_serial(self):
        # Ensure serial port is closed on exit
        if self.serial_port and self.serial_port.is_open:
            self.serial_port.close()
            b.logger.info("Serial port closed")

    def handle_serial_input(self, data):
        # ESP serial output is newline-delimited. Buffer chunks to handle partial/multiple frames.
        try:
            chunk = data.decode("utf-8", errors="replace")
        except Exception as e:
            b.logger.error(f"Serial data decode failed for {data!r}: {e}")
            return

        self._serial_rx_buffer += chunk

        while "\n" in self._serial_rx_buffer:
            line, self._serial_rx_buffer = self._serial_rx_buffer.split("\n", 1)
            line = line.strip()
            if not line:
                continue
            self._handle_serial_line(line)

    def _handle_serial_line(self, line):
        # Routes ESP Serial.println output by JSON type and the T field.
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            b.logger.debug(f"serial_text_received -> {line}")
            return

        if not isinstance(msg, dict):
            b.logger.debug(f"serial_json_untyped_received -> {msg}")
            return

        msg_type = msg.get("T")
        if isinstance(msg_type, int):
            self._handle_typed_serial_message(msg_type, msg)  
            return

        b.logger.debug(f"serial_json_untyped_received -> {json.dumps(msg)}")
        self._handle_untyped_serial_message(msg)

    def _handle_untyped_serial_message(self, msg):
        # ESP wifiStatusFeedback() in esp/include/wifi_ctrl.h emits untyped JSON.
        # Other status payloads may use this path as well.
        channel = "serial_json_untyped"
        if any(k in msg for k in ("ip", "rssi", "wifi_mode_on_boot", "sta_ssid", "ap_ssid")):
            channel = "wifi_status"
        elif any(k in msg for k in ("info", "mac", "status", "message", "megs")):
            channel = "system_status"

        b.send_event(
            src=orover.origin.orover_ugv,
            reason=orover.state.sensor_status,
            body={
                "channel": channel,
                "payload": msg,
            },
        )

    def _handle_base_feedback(self, msg):
        # ESP emitter: baseInfoFeedback() in esp/include/ugv_advance.h.
        # json structure has following fields:
        # ------------------------------------
        # "L": left motor speed
        # "R": right motor speed
        # "r": icm_roll => roll angle (side-to-side tilt)
        # "p": icm_pitch => pitch angle (front-to-back tilt)
        # "y": icm_yaw => yaw angle (rotation around vertical axis)
        # "temp": temp
        # "v": loadVoltage
        # for moduleType 1
        #     "x": lastX
        #     "y": lastY
        #     "z": lastZ
        #     "b": radB
        #     "s": radS
        #     "e": radE
        #     "t": lastT
        #     "torB": base Feedback
        #     "torS": shoulder Feedback
        #     "torE": elbow Feedback
        #     "torH": gripper Feedback
        # for moduleType 2
        #     "pan":
        #     "tilt":

        raw_voltage = msg.get("v", self.voltage)
        voltage = round(raw_voltage, 2) # round to 2 decimals to prevent flooding the logs and UI with small voltage changes
    
        if voltage != self.voltage:
            self.voltage = voltage
            b.logger.debug(f"Battery voltage updated to {self.voltage} V")
            b.send_event(
                src=orover.origin.sensor_imu,
                reason=orover.state.battery,
                body={"v": raw_voltage, "low": self.low_voltage, "shutdown": self.shutdown_voltage}
            )

        b.send_event(
            src=orover.origin.sensor_imu,
            reason=orover.state.base_feedback,
            body={key: value for key, value in msg.items() if key != "T"},
        )

    def _handle_imu_feedback(self, msg):
        # ESP emitter: getIMUData() in esp/include/IMU_ctrl.h.
        # json structure has following fields:
        # ------------------------------------
        # "r": icm_roll => roll angle (side-to-side tilt)
        # "p": icm_pitch => pitch angle (front-to-back tilt)
        # "y": icm_yaw => yaw angle (rotation around vertical axis)
        # "ax": accelerometer x-axis; mainly use bump detection; change in velocity along x-axis
        # "ay": accelerometer y-axis
        # "az": accelerometer z-axis
        # "gx": gyroscope x-axis; measures angular velocity around x-axis; robot posistion related to floor
        # "gy": gyroscope y-axis; 
        # "gz": gyroscope z-axis; 
        # "mx": magnetometer x-axis; measures magnetic field along x-axis related to earth's magnetic field
        # "my": magnetometer y-axis; 
        # "mz": magnetometer z-axis; 
        # "temp": temperature
        b.send_event(
            src=orover.origin.sensor_imu,
            reason=orover.state.motion,
            body={key: value for key, value in msg.items() if key != "T"},
        )

    def _handle_esp_now_recv(self, msg):
        # ESP emitter: OnDataRecv() in esp/include/esp_now_ctrl.h.
        b.send_event(
            src=orover.origin.orover_ugv,
            reason=orover.state.sensor_status,
            body={key: value for key, value in msg.items() if key != "T"}
        )

    def _handle_esp_now_send(self, msg):
        # ESP emitter: OnDataSent() in esp/include/esp_now_ctrl.h.
        b.send_event(
            src=orover.origin.orover_ugv,
            reason=orover.state.sensor_status,
            body={
                "channel": "esp_now_send",
                "mac": msg.get("mac"),
                "status": msg.get("status"),
                "message": msg.get("megs"),
            },
        )

    def _handle_servo_bus_status(self, msg):
        # ESP emitters: getFeedback() in esp/include/RoArm-M2_module.h and
        # getGimbalFeedback() in esp/include/gimbal_module.h.
        return True 

    def _handle_speed_rate_feedback(self, msg):
        # ESP emitter: getSpdRate() in esp/include/movtion_module.h.
        b.send_event(
            src=orover.origin.orover_ugv,
            reason=orover.state.actuator_speed,
            body={key: value for key, value in msg.items() if key != "T"}
        )

    def _handle_roarm_feedback(self, msg):
        # ESP emitter: RoArmM2_infoFeedback() in esp/include/RoArm-M2_module.h.
        # The RoArm M2 feedback contains information about the arm's pose and status.
        # id: servo ID
        # status: servo status (true if active)
        # pos: servo position
        # speed: servo speed
        # load: servo load
        # voltage: servo voltage
        # current: servo current
        # temper: servo temperature
        # mode: servo mode
        return True 
        
    def _handle_cmd_speed_control(self, msg):
        # ESP emitter: cmdSpeedControl() in esp/include/movtion_module.h.
        # The command contains information about the desired speed control.
        # cmd: 1
        # L: left motor linear velocity (m/s)
        # R: right motor linear velocity (m/s)
        return True 

    def _handle_typed_serial_message(self, msg_type, msg):

        # ESP feedback emitters are named in the corresponding handler comments above.
        if   msg_type ==    1:  # cmd_speed_control
            return self._handle_cmd_speed_control(msg)  
        elif msg_type ==  139:  # speed_rate_feedback
            return self._handle_speed_rate_feedback(msg)
        elif msg_type == 1001:  # base_feedback
            return self._handle_base_feedback(msg)
        elif msg_type == 1002:  # imu_feedback
            return self._handle_imu_feedback(msg)
        elif msg_type == 1003:  # esp_now_recv
            return self._handle_esp_now_recv(msg)
        elif msg_type == 1004:  # esp_now_send_status
            return self._handle_esp_now_send(msg)
        elif msg_type == 1005:  # servo_bus_status
            return self._handle_servo_bus_status(msg)
        elif msg_type == 1051:  # roarm_feedback
            return self._handle_roarm_feedback(msg)
        else:
            b.logger.error(f"serial_dispatch -> received unknown typed message {msg})")

    def write_serial(self,serialmsg,source="command"):
        if self.serial_port and serialmsg:
            s = f"{serialmsg}\n"
            b.logger.debug("%s Writing to serial port: %s", source, s)
            self.serial_port.write(s.encode())

    def _move_segment(self, left_speed = 0, right_speed = 0, distance=None, angle=None):
        b.logger.debug(f"_move_segment called with left_speed={left_speed}, right_speed={right_speed},   angle={angle}, distance={distance}")
    
        if distance is not None:
            # Drive straight for a calculated duration based on LINEAR_SPEED
            direction = 1.0 if distance >= 0 else -1.0
            if self.linear_speed == 0:
                b.logger.error("Linear speed is set to 0, cannot move for distance")
                return
                
            duration = abs(distance) / self.linear_speed
            start = time.time()
            while time.time() - start < duration:

                # CvK Stop
                if self._stop_event.is_set():
                    b.logger.info("Movement distance interrupted by stop event")
                    return
                
                b.logger.debug(f"Moving straight for distance {distance} m at speed {self.linear_speed} m/s, duration {duration:.2f} s; time elapsed {time.time() - start:.2f} s")
                self._write(left_speed * direction, right_speed * direction)
                time.sleep(self.cmd_period)
        
        if angle is not None:
            # Rotate in-place for a calculated duration based on ANGULAR_SPEED
            direction = 1.0 if angle >= 0 else -1.0
            if self.angular_speed == 0:
                b.logger.error("Angular speed is set to 0, cannot rotate for angle")
                return
                
            duration = abs(angle) / self.angular_speed
            start = time.time()
            while time.time() - start < duration:
                # CvK Stop
                if self._stop_event.is_set():
                    b.logger.info("Movement angle interrupted by stop event")
                    return
                
                b.logger.debug(f"Rotating in-place for angle {angle} deg at speed {self.angular_speed} deg/s, duration {duration:.2f} s; time elapsed {time.time() - start:.2f} s")
                self._write(-left_speed * direction, right_speed * direction)
                time.sleep(self.cmd_period)
        
        if distance is None and angle is None:
            # No distance or angle limit, keep sending the same speed command until another command is received or stop command is received.
            b.logger.debug(f"Moving with left_speed={left_speed} and right_speed={right_speed} indefinitely until next command")
#  CvK Stop while self.ismoving:
            while not self._stop_event.is_set():
                self._write(left_speed, right_speed)
                time.sleep(self.cmd_period)
                
    def move_rover_thread(self,route):
        # This function calculates the required motor commands to move the robot forward with the given speeds, 
        # and optionally rotate by a certain angle or move a certain distance. If angle or distance is provided, 
        # the function calculates the required duration for the movement and send the appropriate (multiple) motor commands
        # a route is a list of segments, where each segment has a distance and angle to move, and the robot should execute them sequentially.
        b.logger.debug(f"move_rover_thread called with route={route}")
        for step in route or []:

            if self._stop_event.is_set(): # CvK Stop
                b.logger.info("Route aborted by stop_event")
                break
            if not h.ismoving:
                b.logger.debug("move_rover_thread stopping early because ismoving was cleared")
                break
            if "left_speed" not in step:
                step["left_speed"] = self.linear_speed
            if "right_speed" not in step:
                step["right_speed"] = self.linear_speed
            if "distance" not in step:
                step["distance"] = None
            if "angle" not in step:                   
                step["angle"] = None
            self._move_segment(step.get("left_speed"), step.get("right_speed"), step.get("distance"), step.get("angle"))
        self._stop()

    def _write(self, left, right):
        cmd = json.dumps({"T": 1, "L": round(left, 2), "R": round(right, 2)}) + "\n"
        self.serial_port.write(cmd.encode())

    def _stop(self):
        self._stop_event.set() # CvK Stop
        self._write(0.0, 0.0)
        h.ismoving = False
    

class base(baseprocess):
    """ Base class for the UGV server, contains the main loop to receive messages from the bus and handle them, 
        as well as the serial data handling logic. We need to overwrite run() to implement the main loop, and 
        handle_serial() to process incoming serial data. The base class provides the infrastructure for message 
        handling and communication with the bus, while the handler class contains the specific logic for handling UGV-related messages.
    """

    def run(self):
        # Main loop to receive messages from the bus and handle them, runs until termination signal is received
        self.fetchtopics() # Fetch the topics and handlers before starting the main loop

        b.logger.debug("Setting UART echo mode off")
        serialmsg = json.dumps({"T":143,"cmd":0})  # set uart echo mode off
        ugv.write_serial(serialmsg, source=f"CMD_UART_ECHO_MODE 0")


        ugv_updates_interval = b.config.getint("ugv", "ugv_updates_interval", fallback=1234) 
        if ugv_updates_interval > 0:
            # Request regular updates from the UGV firmware, which can be used to implement a watchdog or periodic status updates in the future.
            b.logger.debug(f"Requesting regular updates from UGV firmware every {ugv_updates_interval} milliseconds")

            serialmsg = json.dumps({"T":142,"cmd":str(ugv_updates_interval)}) # set interval time: CMD_FEEDBACK_FLOW_INTERVAL
            ugv.write_serial(serialmsg, source=f"CMD_FEEDBACK_FLOW_INTERVAL {ugv_updates_interval}")
        
            serialmsg = json.dumps({"T":131,"cmd":1}) # set CMD_BASE_FEEDBACK_FLOW
            ugv.write_serial(serialmsg, source=f"CMD_BASE_FEEDBACK_FLOW 1")

        while self.running:
            # read topic and message from the SUB socket, then handle the message
            events = dict(self.poller.poll(timeout=10))
            if self.sub in events:
                for _ in range(32):
                    try:
                        topicmsg = self.sub.recv_string(flags=zmq.NOBLOCK)
                    except zmq.Again:
                        break
                    self.handle_message(topicmsg)

            # Read only buffered bytes so serial timeouts cannot delay bus commands.
            serial_bytes_available = ugv.serial_port.in_waiting
            if serial_bytes_available:
                data = ugv.serial_port.read(serial_bytes_available)
                if data:
                    ugv.handle_serial_input(data)


#### Main execution starts here ####
if __name__ == "__main__":
    h = handler() # Instantiate the handler class, which contains the message handlers for the BOSS server
    b = base(handler=h,threadingsubsocket=False) # Instantiate the base class, which contains the main loop and message handling logic for the BOSS server
    ugv = ugv() # Instantiate the UGV class, which contains the logic for handling serial data and sending motor commands
    try:
        ugv.open_serial() # Open the serial port for communication with the UGV, using the configuration parameters from the config file
        b.poller = zmq.Poller()
        b.poller.register(b.sub, zmq.POLLIN)
        b.run()
    except (serial.SerialException, OSError) as exc:
        message = f"UGV serial communication failed: {exc}"
        b.logger.error(message)
        print(message, file=sys.stderr, flush=True)
        sys.exit(1)
    finally:
        b.running = False
        ugv.close_serial()