# BOSS server

## Goal
`boss.py` is the central monitoring process on the oRover event bus. It listens
for events and state messages, validates message structure via `baseprocess`, and
runs handler routines for known topics.

## Runtime model
BOSS does not use a request/reply socket API. It is a long-running subscriber
process built on `baseprocess`.

At startup it:
- reads config and logging settings
- creates PUB/SUB sockets through `baseprocess`
- discovers handlers from method names
- enters the main receive loop (`run()`)

## Handler registration
Handlers are auto-registered by naming convention in the handler class:
- `event_<name>(msg)`
- `cmd_<name>(msg)`
- `state_<name>(msg)`

`baseprocess.fetchtopics()` scans these methods and maps them to the proper
enum reason values. This is how dispatch is built in the current codebase.

## Incoming and outgoing bus connections

### Incoming (handled in `boss.py`)
- `event.heartbeat` via `event_heartbeat(msg)`
- `event.object_detected` via `event_object_detected(msg)`
- `state.motion` via `state_motion(msg)`
- `state.battery` via `state_battery(msg)`

### Outgoing (published in `boss.py`)
- `cmd.shutdown` when battery is at or below shutdown threshold
- `event.lowBattery` when battery is below low threshold
- `event.configChanged` when a stable configuration file change is detected

### Outgoing inherited from `baseprocess`
- `event.heartbeat` is published periodically by `_heartbeat_loop` when
	`heartbeat_interval > 0` in config.

`boss.py` uses its own handler class, so base handler commands (`cmd.stop`,
`cmd.pause`, `cmd.resume`) are not auto-registered here.

## Message validation
Incoming messages are validated before dispatch. The validation includes:
- required fields present
- valid compact base64url UUID or legacy UUIDv4 in `id`
- epoch-millisecond timestamp or legacy ISO-8601 string in `ts`
- valid source (`src`) enum value
- valid priority (`prio`) enum value

Messages that fail validation are discarded and logged.

## Configuration change notifications

The BOSS receive loop checks the active configuration file's metadata about
once per second. Once a change has been stable for two seconds, BOSS reads the
file and broadcasts its full configuration in `event.configChanged`. Read and
parse failures are logged and retried. Publishing the event does not apply the
new values to BOSS or other processes; all settings currently require a
restart. See [configuration.md](configuration.md) for the event body,
subscriber limitations, and security warning.

## Current BOSS handlers
- `event_heartbeat(msg)`: stores heartbeat timestamps per process
- `event_object_detected(msg)`: validates obstacle distances and updates the local occupancy grid
- `state_motion(msg)`: reads type-1001 wheel speeds from `L`/`R` without treating
  `r` or `y` as a heading; type-1002 abbreviated fields are not remapped, and
  other motion messages use their existing named fields
- `state_battery(msg)`: reads type-1001 voltage from `v` and triggers
  `event.lowBattery` or `cmd.shutdown` based on configured voltage thresholds

## Dead-reckoning pose integration
Navigation calculations and occupancy-grid helpers are implemented in
`pi/navigation_grid.py`; BOSS passes the navigation state into those functions.
`update_pose_from_motion(nav_state, heading, left_speed, right_speed)` is called
for base feedback:
- integrates forward velocity `v = (left + right) / 2` over elapsed time `dt`
- updates `nav_state.pose.x_m` and `y_m` from heading and velocity
- overwrites `heading_deg` from IMU heading when present

## Background loops
`boss.py` starts optional daemon loops (config-driven); their navigation logic
is implemented in `pi/navigation_grid.py`:
- `snapshot_logger_loop`: periodic debug snapshot logging
- `publish_pose_loop`: publishes `state.pose` snapshots at configured interval

Published `state.pose` body (canonical schema):
```
body.pose.x_m          float — robot x position in metres
body.pose.y_m          float — robot y position in metres
body.pose.heading_deg  float — robot heading in degrees
body.speed.left_mps    float — left wheel speed
body.speed.right_mps   float — right wheel speed
body.obstacle_count    int
body.grid.preview      2-D list of occupancy values
body.grid.resolution_m grid resolution in metres
body.grid.origin_cell  origin index within the preview
body.ts                ISO timestamp of last motion update
```

## Configuration
BOSS is started by `launcher.py` via the `[scripts]` section in `config.ini`.
Bus endpoints and log behavior come from shared config sections:
- `[eventbus]`
- `[orover]`

See [configuration.md](configuration.md) and [eventbus.md](eventbus.md).
