import sys

from flask import Flask, render_template, jsonify, request
from flask_socketio import SocketIO
import oroverlib as orover
import json
import uuid
import threading
import csv
import os
import sys
import math
from base_process import baseprocess, handler


state = {"temperature": 22,
        "speed": 13,
        "angle": 0,
        "voltage": 14}

###########################################################################
# Handlers
###########################################################################

class handler:
    """ Contains the handlers for messages. Each handler takes a message as input and returns a result string. 
        The handlers are called by the BOSS server when a message with the corresponding reason is received.
        Handlers do not return a response to the sender, but can perform actions based on the message content, 
        like logging or sending new messages to the bus.

        Each message is expected to have the following structure:

            "id"    : UUID
           ,"ts"    : datetime of message in '%Y-%m-%dT%H:%M:%S.%f' format
           ,"src"   : message source, e.g. specific sensor or actuator, should be in class origin
           ,"me"    : sending script name
           ,"host"  : sending node
           ,"prio"  : priority of message, should be in class priority
           ,"reason": type of message, should be in class origin, state, event, origin, actuator, controller, priority, cmd
           ,"body"  : JSON; contains parameters depending on type of message
    """

    def __init__(self):
        # Stuff to send to the browser will be collected in this shared state dict, which handlers 
        # can update and the emit_function will send to the frontend every few seconds.
        pass

    def _as_float(self, value):
        try:
            return float(value)
        except (TypeError, ValueError):
            return None
        

    def event_heartbeat(self, msg):
        if "me" in msg and "ts" in msg:
            p.logger.info(f"Heartbeat received from {msg['me']} at {msg['ts']}")
            socketio.emit("heartbeat", {"me": msg["me"], "ts": msg["ts"]})
            return True
        else:
            p.logger.warning("Received heartbeat message missing 'me' or 'ts' fields")
            return False
    

    def state_battery(self, msg):
        body = msg.get("body", {})
        p.logger.info(f"Battery data - v: {body.get('v')}")
        socketio.emit("battery", body)
        return True
        

    def state_navigation_grid(self, msg):
        p.logger.debug("Received navigation grid update")
        # We do not keep a copy of the grid here. Nor do we validate its contents. We simply forward it to the frontend.
        body = msg.get("body", {})
        if not isinstance(body, dict):
            p.logger.warning("Discarding navigation grid update: body is not an object")
            return False
        # Emit the navigation grid to the frontend, it is already base64 encoded
        socketio.emit("grid", body)
        return True
    
    
class base(baseprocess): 
    pass

ROUTE_DIR = "routes"

def rx_commands(filename):
    #open file and fill commands
    commands.clear()
    filepath = os.path.join(ROUTE_DIR, filename)
    route_payload = {"id": str(uuid.uuid4()), "route": []}
    with open(filepath, "r") as file:
        reader = csv.DictReader(file)
        for row in reader:
            route_payload["route"].append({
                "distance": float(row["distance"]),
                "angle": float(row["angle"]),
            })                                                                                                                          

    commands.append(route_payload)
    p.send_event(src=orover.controller.remote_interface,
                 reason=orover.cmd.moveRoute,
                    body=commands[0])



###########################################################################
# Web server
###########################################################################

# Read config and create Flask/SocketIO BEFORE starting the ZMQ listener thread
# so that handlers can safely reference 'socketio' as soon as messages arrive.
config, _ = orover.readConfig(name_requested=True)


_script = os.path.basename(sys.argv[0])
_app_name = next((name for name, path in config.items("scripts") if _script == os.path.basename(path.strip())), os.path.splitext(_script)[0]) if config.has_section("scripts") else os.path.splitext(_script)[0]

app = Flask(_app_name
           ,static_folder   = config.get("app","static_folder",   fallback="static")
           ,template_folder = config.get("app", "template_folder", fallback="template"))
app.config['debug'] = config.getboolean("app","debug", fallback=True)
app.config['host'] =  config.get("app","host", fallback="localhost")
app.config['port'] = config.getint("app","port", fallback=5000)
app.config['SECRET_KEY'] = config.get("app","secret_key", fallback="default_secret_key")

commands = []  # globals
socketio = SocketIO(app, cors_allowed_origins="*")


def get_active_logfile_path():
    logdir = config.get("orover", "logdir", fallback="logs")
    logfile_name = config.get("orover", "logfile", fallback="orover.log")
    return os.path.join(logdir, logfile_name)


def tail_logfile(filepath, max_lines=300):
    if not os.path.isfile(filepath):
        return []

    block_size = 4096
    newline_count = 0
    chunks = []

    with open(filepath, "rb") as handle:
        handle.seek(0, os.SEEK_END)
        end_pos = handle.tell()
        remaining = end_pos

        while remaining > 0 and newline_count <= max_lines:
            read_size = min(block_size, remaining)
            remaining -= read_size
            handle.seek(remaining)
            chunk = handle.read(read_size)
            chunks.append(chunk)
            newline_count += chunk.count(b"\n")

    data = b"".join(reversed(chunks)).decode("utf-8", errors="replace")
    lines = data.splitlines()
    return lines[-max_lines:]

# Now start the base process (which launches the ZMQ listener thread); socketio is defined above.
p = base(handler=handler(),threadingsubsocket=True)  # WITH threading enabled for ZMQ listener

# ---------------------------
# / route -> frontend sends messages to BOSS
# ---------------------------
@app.route("/")
def index():
    hb_interval = config.getint("orover", "heartbeat_interval", fallback=20)
    return render_template("index.html", heartbeat_interval=hb_interval)


@app.route("/debug")
def debug_view():
    sources = []
    if config.has_section("scripts"):
        for name, path in config.items("scripts"):
            label = name
            script_name = os.path.basename(path.strip())
            if script_name and script_name != name:
                label = f"{name} ({script_name})"
            sources.append({"value": name, "label": label})

    return render_template("debug.html", sources=sources)

@app.route("/debug-log")
def debug_log():
    logfile = get_active_logfile_path()
    tail = int(request.args.get("tail", 300))
    tail = max(1, min(tail, 2000))
    lines = tail_logfile(logfile, tail)
    mtime = os.path.getmtime(logfile) if os.path.isfile(logfile) else None
    return jsonify({
        "logfile": logfile,
        "mtime": mtime,
        "lines": lines,
    })


# ---------------------------
# /publish route -> frontend sends messages to BOSS
# ---------------------------
@app.route("/publish", methods=["POST"])
def publish():

    data = request.json
    message = data.get("message")
    p.logger.debug(f"Received message to publish: {message}")
    pub_socket.send_string(message)

    return jsonify({"status": "sent", "message": message})

# ---------------------------
# /messages route -> frontend fetch messages
# ---------------------------
@app.route("/messages")
def get_messages():  

    messages = []

    while not message_queue.empty():
        messages.append(message_queue.get())

    return jsonify(messages)

# ---------------------------
# /control route -> frontend sends control commands to BOSS
# ---------------------------
@app.route("/control", methods=["POST"])
def control():
   
    data = request.get_json() or {}
    action = data.get("action")
    p.logger.debug(f"Received control command {action}")
    if action == "reset_navigation":
        answer = p.send_event(
            src=orover.controller.remote_interface,
            reason=orover.cmd.reset,
            body={"target": "navigation"},
        )
        if not answer:
            return jsonify({"error": "Could not request navigation reset"}), 503
        return jsonify({"status": "reset_requested"}), 202
    if action == "shutdown":
        answer = p.send_event(
            src=orover.controller.remote_interface,
            reason=orover.cmd.shutdown,
            body={"reason": "web_control_panel"},
        )
        if not answer:
            return jsonify({"error": "Could not publish shutdown request"}), 503
        return jsonify({"status": "shutdown_requested"}), 200

    # Handle actions: forward, back, left, right
    # Replace the following with your actual control logic
    # Map actions to motor speeds
    if action == "joystick":
        x, y = data.get("x"), data.get("y")
        if (type(x) not in (int, float) or type(y) not in (int, float)
                or not -100 <= x <= 100 or not -100 <= y <= 100
                or not math.isfinite(x) or not math.isfinite(y)):
            return {"error": "Joystick coordinates must be numbers between -100 and 100"}, 400
        left, right = y + x, y - x
        scale = max(100, abs(left), abs(right))
        left_speed, right_speed = 0.5 * left / scale, 0.5 * right / scale
    elif action == "forward":
        left_speed = 0.5
        right_speed = 0.5
    elif action == "back":
        left_speed = -0.5
        right_speed = -0.5
    elif action == "left":
        left_speed = -0.3
        right_speed = 0.3
    elif action == "right":
        left_speed = 0.3
        right_speed = -0.3
    elif action == "stop":
        left_speed = 0.0
        right_speed = 0.0
    else:
        return {"error": f"Unknown action: {action}"}, 400

    # Send command to BOSS
    answer = p.send_event(src=orover.controller.remote_interface,
                            reason=orover.cmd.set_motor_speed,   
                            body={"left_speed": left_speed, "right_speed": right_speed})
    if action == "joystick" and not answer:
        return jsonify({"error": "Could not publish joystick command"}), 503
    return jsonify({"status": answer}), 200

    # Example: small temp/voltage drift to show changes
    #state["temperature"] += 0.01
    #state["voltage"] -= 0.001

    #return jsonify({"status": "ok", "action": action, "state": state})

# ---------------------------
# /route-files route -> frontend sends messages to BOSS
# ---------------------------
@app.route("/route-files", methods=["GET"])
def route_files():
    os.makedirs(ROUTE_DIR, exist_ok=True)
    files = sorted(f for f in os.listdir(ROUTE_DIR) if f.endswith(".csv"))
    return jsonify(files=files)

# ---------------------------
# /readroute route -> frontend sends messages to BOSS
# ---------------------------
@app.route("/readroute", methods=["POST"])
def readroute():
    data = request.get_json() or {}
    filename = data.get("filename", "").strip()
    if not filename:
        return jsonify(error="No filename provided"), 400
    filepath = os.path.join(ROUTE_DIR, filename)
    if not os.path.isfile(filepath):
        return jsonify(error=f"File not found: {filename}"), 404
    rx_commands(filename)
    return jsonify(status="route processed", filename=filename)

# -----------------------------
# /route route -> frontend sends route data
# -----------------------------
@app.route('/route', methods=['POST'])
def route():
    data = request.get_json()
    route = data.get('route', [])

    if not route:
        return jsonify(error="No route provided"), 400

    print("Received route:")
    for i, step in enumerate(route):
        distance = step.get('distance')
        angle = step.get('angle')
        print(f" Step {i+1}: distance={distance}, angle={angle}")

    filename = data.get("filename", "").strip()
    if not filename:
        return jsonify(error="No filename provided"), 400

    os.makedirs(ROUTE_DIR, exist_ok=True)
    filepath = os.path.join(ROUTE_DIR, filename)

    # Save route to CSV
    with open(filepath, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=["distance", "angle"])
        writer.writeheader()
        writer.writerows(route)

    return jsonify(status="route accepted", steps=len(route), filename=filename)

###########################################################################
# Main
###########################################################################

if __name__ == "__main__":
    debug_mode = config.getboolean('app', 'debug', fallback=True)
    host = config.get('app', 'host', fallback='localhost')
    port = config.getint('app', 'port', fallback=5000)

    p.logger.info(f"Starting Flask app with debug={debug_mode}, host={host}, port={port}")
    socketio.run(app, host=host, port=port, debug=debug_mode, use_reloader=True,allow_unsafe_werkzeug=True)