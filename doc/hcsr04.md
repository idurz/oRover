# HC-SR04 ultrasonic sensor

## Purpose

[`pi/hcsr04.py`](../pi/hcsr04.py) reads one or more HC-SR04 ultrasonic
distance sensors connected to Raspberry Pi GPIO pins. It publishes
`event.object_detected` messages to the oRover event bus when a measured
distance is below the configured threshold. The BOSS process consumes these
events for navigation obstacle updates.

The sensor process does not handle incoming bus messages. Like other
`baseprocess` clients, it can publish `event.heartbeat` when
`heartbeat_interval` is greater than zero; see [configuration.md](configuration.md).

## Hardware and GPIO

- The process uses BCM GPIO numbering. The trigger and echo pin numbers in
  configuration are BCM pin numbers in the range 2 through 27.
- Each sensor needs one trigger pin and one echo pin. Assign distinct GPIO pins
  to the sensors.
- HC-SR04 echo output is typically 5 V, while Raspberry Pi GPIO inputs are not
  5 V tolerant. Use an appropriate voltage divider or logic-level shifter on
  each echo connection; do not connect a 5 V echo output directly to a Pi GPIO.
- Connect sensor ground to Raspberry Pi ground and power the sensor according
  to its hardware specifications.

## Configuration

Define sensors in the `[hcsr04]` section of `config.ini`. Sensor entries are
numbered consecutively starting at `sensor1` and have four comma-separated
values:

```ini
[hcsr04]
sensor1 = sensor_ultrasonic_front, 25, 5, 0
sensor2 = sensor_ultrasonic_right, 24, 6, 90
sensor3 = sensor_ultrasonic_left, 22, 23, -90
min_obj_distance = 20
polling_interval = 1
```

For each sensor entry, the values are:

1. A known sensor origin, such as `sensor_ultrasonic_front`,
   `sensor_ultrasonic_right`, or `sensor_ultrasonic_left`.
2. Trigger GPIO pin (BCM numbering).
3. Echo GPIO pin (BCM numbering).
4. Sensor angle as a number in degrees, forwarded with detections for the
   navigation system.

The example angles are illustrative; set them to match the sensors' physical
orientation and the robot's navigation coordinate convention.

The origins and event names are listed in [enumeration.md](enumeration.md).
The configurable `[hcsr04]` options are also summarized in
[configuration.md](configuration.md).

| Option | Default | Behavior |
|---|---:|---|
| `sensor1` ... `sensorN` | none | Sensor origin, trigger pin, echo pin, and angle; entries are read consecutively from `sensor1`. |
| `min_obj_distance` | `20.0` cm | Publish a detection only when the measured distance is less than this threshold. A zero value does **not** disable the threshold. |
| `polling_interval` | `0.5` s | Delay after each sensor measurement before proceeding to the next sensor. |
| `echo_timeout` | fixed at `0.04` s | A config value with this name is currently ignored; both echo waits use a fixed 40 ms timeout. |
| `speed_of_sound` | fixed at `34300.0` cm/s | A config value with this name is currently ignored; distance calculation uses this fixed speed. |

With the current condition, a reading is published when it is below
`min_obj_distance` or is non-positive. Consequently, setting the threshold to
zero will not publish every positive reading.

## Measurement and event format

The process scans configured sensors sequentially. For each one, it sends a
10-microsecond trigger pulse, waits up to 40 ms for the echo to start and end,
then calculates the distance in centimeters using a sound speed of 34300 cm/s.
The reported distance is rounded to one decimal place. A missing echo produces
no detection event.

An obstacle event is published with the configured sensor origin as `src`,
`event.object_detected` as `reason`, and this body:

```json
{
  "distance": 18.4,
  "sensor_angle": 0.0
}
```

`distance` is in centimeters. `sensor_angle` is the configured angle in degrees.
See [eventbus.md](eventbus.md) for the common message envelope and
[boss_server.md](boss_server.md) for the BOSS event handling.

## Startup and cleanup

The launcher can start `hcsr04.py` when it is listed in the `[scripts]` section;
see [launcher.md](launcher.md). The process configures each sensor's GPIO pins
and cleans up GPIO resources when its main loop exits. If no valid sensors are
configured, it logs an error and stops the sensor loop.

For direct hardware checks, [the demo test](../demos/hcsr04_test.py) exercises
one sensor outside the event-bus process.
