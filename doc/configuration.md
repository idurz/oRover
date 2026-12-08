# Configuration of the system

## Background
`launcher.py` starts oRover components based on a shared INI configuration file.
By default this file is `/etc/orover/config.ini`. The installer preserves an existing system configuration, or copies the old `pi/config.ini` if present; otherwise it uses the example. New files are owned by root and readable by the installing user's primary group (mode `0640`). Edit them with `sudo`.

You can override the file path with:

```
--config=<path-to-config.ini>
```

See [launcher.md](launcher.md).

## Reading config in scripts
Every process should accept `--config` and read values from that file.
Python standard libraries to use:
- [configparser](https://docs.python.org/3/library/configparser.html)
- [argparse](https://docs.python.org/3/library/argparse.html)

## Configuration changes

BOSS checks the active configuration file's metadata approximately once a
second. After the metadata remains unchanged for two seconds, it reads the file
and publishes `event.configChanged`. Replacing the file is detected as well as
editing it in place. A metadata change can trigger an event even when only
comments or formatting changed. BOSS does not publish an initial event when the
file still matches the configuration it loaded at startup.

The event body contains `{"config": {...}}`, with section names mapped to their
option names and raw string values. A `[DEFAULT]` section is included when it
has values, and inherited defaults are also included in each section. For
example:

```json
{
  "config": {
    "hcsr04": {
      "min_obj_distance": "20",
      "polling_interval": "1"
    }
  }
}
```

This example shows only one section; actual events include all sections.
Invalid or unreadable files are logged and retried without replacing the last
published configuration. Editing the file alone does not update BOSS's running
settings.

**No settings currently support dynamic updates.** All values still require a
restart until their script explicitly handles and applies a change. When support
is added, document the dynamic values here; the script should log an INFO
message naming each changed setting it accepts, without logging secrets.

The event includes the complete configuration, including secrets, and can be
received by any event-bus subscriber. Restrict bus access to trusted processes
and hosts. Config-change payloads are redacted from `baseprocess` debug logs,
but other subscribers and tools can still inspect or log them. Pub/sub delivery
is best-effort; processes that are offline can miss a change.

## Format
Each section contains key/value pairs in the form:

```
name = value
```

## Sections used by oRover

### Section [orover]
| name | default | description |
|---|---|---|
| python_exec | python3 | Python executable used by launcher |
| heartbeat_interval | 10 | Interval (seconds) between heartbeat messages; `0` disables heartbeat |
| loglevel | DEBUG | Default log level for processes without a `[logging]` override (`DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`) |
| logdir | logs | Directory where log files are stored |
| logfile | orover.log | Log file basename (timestamp appended automatically) |
| max_logfiles | 10 | Maximum number of log files to retain; older files are automatically deleted |
| logformat | %(asctime)s %(name)-8s %(levelname)-9s guid=%(guid)s %(message)s | Log format string; includes guid for message tracing |
| logdatefmt | %Y-%m-%d %H:%M:%S | Date format used in logs |
| writerecordtoconsole | False | Tells logserver to also print each record to console |

### Section [logging]
Set individual process log levels using the process names from `[scripts]`. These
settings override `[orover] loglevel`; omitted processes inherit the global level.
Only records at or above the selected level are sent to the logserver.

| name | description |
|---|---|
| eventbus, boss, hcsr04, ugv, webrover | Per-process log level (`DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`) |

Example:
```ini
[logging]
eventbus = INFO
boss = DEBUG
hcsr04 = WARNING
ugv = INFO
webrover = INFO
```

### Section [app]
| name | default | description |
|---|---|---|
| static_folder | static | Flask static folder |
| template_folder | template | Flask template folder |
| debug | True | Flask debug mode |
| host | 0.0.0.0 | Flask bind address |
| port | 5000 | Flask bind port |
| secret_key | (set in config) | Flask secret key |
| emit_frequency | 1.0 | frequency of emitting state information to browser in seconds. Set to zero to stop emitting info |

### Section [scripts]
Defines scripts started by launcher.

The `/debug` log viewer also uses this section to populate its Source dropdown, so the names here should match the process names you want to filter by in the browser.

Example:

```
[scripts]
logger = logserver.py
eventbus = eventbus.py
boss = boss.py
ugv = ugv.py
webrover = app.py
```

### Section [eventbus]
| name | default | description |
|---|---|---|
| client_pub_socket | tcp://localhost:5556 | Endpoint where bus clients publish |
| client_sub_socket | tcp://localhost:5555 | Endpoint where bus clients subscribe |
| bus_xsub_socket | tcp://localhost:5556 | Eventbus XSUB connect target |
| bus_xpub_socket | tcp://*:5555 | Eventbus XPUB bind target |
| capture_message_ids | False | If enabled, eventbus logs message ids passing through proxy |

See [eventbus.md](eventbus.md).

### Section [serial]
| name | default | description |
|---|---|---|
| port | /dev/ttyUSB0 | Serial device used by `ugv.py`; the supplied example sets `/dev/serial0` |
| baudrate | 115200 | Serial speed |
| timeout  | 0.1    | Serial read timeout in seconds |

### Section [powercontrol]
| name | default | description |
|---|---|---|
| pin | 4 | GPIO pin (BCM numbering) for power-loss detect |
| sleep_time | 2.0 | Debounce wait (seconds) after signal drop |

See [power.md](power.md).

### Section [hcsr04]

See [hcsr04.md](hcsr04.md) for sensor wiring, event behavior, and configuration
details.

| name | default | description |
|---|---|---|
| sensor1..sensorN | none | `name, triggerpin, echopin, angle` sensor definition; entries are read consecutively |
| min_obj_distance | 20.0 | Distance threshold (cm) for object-detected event. Readings below the threshold (or non-positive readings) are published; setting this to 0 does not publish all positive readings |
| polling_interval | 0.5 | Poll interval per sensor (seconds) |
| echo_timeout | n/a (fixed 0.04 in code) | Config key present in `config.ini`, currently not consumed by `hcsr04.py` |
| speed_of_sound | n/a (fixed 34300.0 in code) | Config key present in `config.ini`, currently not consumed by `hcsr04.py` |

### Section [ugv]
| name | default | description |
|---|---|---|
| linear_speed | 0.3 | Movement helper linear speed (m/s) |
| angular_speed | 45.0 | Movement helper angular speed (deg/s) |
| cmd_period | 0.2 | Command resend period (seconds) |
| ugv_updates_interval | 1000 | Interval between periodic UGV update requests (ms); `0` disables the update thread |

### Section [boss]
| name | default | description |
|---|---|---|
| grid_publish_interval | 30 | Pose/state publish interval (seconds), `0` disables |
| grid_size | 81 | Occupancy grid width/height in cells |
| grid_resolution_m | 0.10 | Grid resolution in meters per cell |
| grid_preview_size | 21 | Preview crop size used in published snapshots |
| max_obstacle_range_m | 3.5 | Maximum obstacle range inserted into the grid |
| wheel_separation_m | 0.3 | Distance between left and right wheels of robot for kinematics calculation |

### Section [lister]
| name | default | description |
|---|---|---|
| ignore_heartbeat | True | `listner.py` option to hide heartbeat topics |

Sensor pins use BCM numbering. Sensor names should match known values from
[enumeration.md](enumeration.md).
