# app (web server)

## Goal
`app.py` provides the web interface for oRover. It exposes HTTP endpoints and
Socket.IO events, and bridges browser actions to eventbus commands.

## Runtime behavior
The process starts as a `baseprocess` client with threaded ZMQ listening enabled.
This allows Flask request handling and eventbus message handling to run together.

## Incoming and outgoing bus connections

### Incoming (handled in `app.py`)
- `event.heartbeat` via `event_heartbeat(msg)`
- `state.battery` via `state_battery(msg)`
- `state.motion` via `state_motion(msg)`
- `state.pose` via `state_pose(msg)`

### Outgoing (published in `app.py`)
- `cmd.moveRoute` from route-loading flow (`rx_commands`)
- `cmd.set_motor_speed` from `POST /control`

### Outgoing inherited from `baseprocess`
- `event.heartbeat` is published periodically by `_heartbeat_loop` when
	`heartbeat_interval > 0` in config.

`app.py` uses its own handler class, so base handler commands (`cmd.stop`,
`cmd.pause`, `cmd.resume`) are not auto-registered here.

## Message handlers
`app.py` registers handlers using the same naming convention as other bus
clients:
- `event_heartbeat(msg)`: emits Socket.IO `heartbeat` event `{me, ts}`
- `state_battery(msg)`: emits Socket.IO `battery` event `{voltage}`
- `state_motion(msg)`: emits Socket.IO `imu` event `{h, p, r}`
- `state_pose(msg)`: validates and emits Socket.IO `pose` event (see below)

## Pose handling
`boss.py` publishes `state.pose` after each base-feedback update. `state_pose`
reads the canonical nested payload:
```
body.pose.x_m
body.pose.y_m
body.pose.heading_deg
body.grid.preview   (optional 2-D list)
body.grid.resolution_m (optional positive resolution)
body.grid.origin_cell (optional grid origin)
body.ts             (optional timestamp)
```
For backward compatibility, flat top-level `body.x_m / body.y_m / body.heading_deg` is also accepted.
All three coordinate fields must be finite numbers; malformed payloads are discarded with a warning log.

The Socket.IO `pose` event emitted to browsers:
```json
{ "x": 0.0, "y": 0.0, "h": 0.0, "ts": "...", "grid": { "preview": [[...]], "resolution_m": 0.05, "origin_cell": 10 } }
```
The `grid` field contains whichever valid preview and metadata fields were received. The main page renders the live grid directly in a canvas, showing the recorded path without a separate robot marker. Its orientation is fixed: the robot's initial forward direction is up, and a left turn points left. Pose coordinates and the grid data sent over the bus are unchanged.

## Emitting states to browser
Each handler emits a Socket.IO event directly when a bus message arrives.
There is no periodic batch-emit thread; updates reach the browser as events occur.

Web UI note (2026-06-04):
- Type-1001 and type-1002 telemetry is forwarded to the browser with the original abbreviated UGV keys (`L`, `R`, `r`, `p`, `y`, `v`, and related fields).
- The browser-side Socket.IO handlers in `pi/static/js/orover.js` normalize numeric values before formatting them.
- This prevents failures like `TypeError: data.roll.toFixed is not a function` when incoming payload values are strings, null, or missing.
- Invalid values display as `--` instead of interrupting real-time UI updates.

## Control path
The **Reset navigation** button requests that BOSS clear the grid and reset
its estimated position and heading. The current position becomes the center,
facing north. It does not stop the robot or clear routes.

Typical control flow:
1. Browser sends POST `/control` with a drive action or `shutdown`
2. `app.py` maps drive actions to wheel speeds, or publishes `orover.cmd.shutdown`
3. The launcher stops child processes gracefully for a shutdown request; power remains on for manual switch-off

The joystick sends `action: "joystick"` with numeric `x` and `y` values from
-100 to 100. The server mixes them into wheel speeds capped at 0.5 m/s.
Pressing or moving sends an update; releasing, cancelling touch, or losing
window focus sends zero speeds. Like the drive buttons, holding still does
not repeat the command. The firmware's default command timeout is 3 seconds.
If communication fails, the release command may not reach the rover; verify
that it has stopped.

Route flow:
1. Browser sends POST `/route` with a filename and a JSON list in `route`
2. `app.py` stores that route as a CSV file in `routes/`
3. POST `/readroute` loads the selected CSV and builds a payload `{id, route:[{distance, angle}, ...]}`
4. `app.py` publishes `orover.cmd.moveRoute` with that payload in `body`

## HTTP routes currently exposed
- `GET /` renders the main UI
- `GET /grid-data` returns the latest map, robot pose, resolution and origin
- `GET /debug` renders the log viewer; `GET /debug-log` returns the log tail
- `POST /publish` publishes a generic bus message
- `GET /messages` returns recent in-memory messages
- `POST /control` sends wheel speed commands or requests graceful oRover shutdown
- `GET /route-files` lists route CSV files
- `POST /readroute` loads a selected route file and sends one `cmd.moveRoute` command
- `POST /route` saves a named route as CSV without starting it

## Config sections used
- `[app]` for Flask host/port/template/static settings
- `[eventbus]` and `[orover]` through shared `baseprocess` setup

See [configuration.md](configuration.md).
