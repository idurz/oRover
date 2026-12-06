#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""  o R o v e r  Object Recognition and Versatile Exploration Robot
     License      MIT License, Copyright (C) 2026 C v Kruijsdijk & P. Zengers
     Description  ibrary of constants and definitions for the ROVER BOSS system
"""

import argparse

import configparser
from enum import IntEnum, unique
import os
import sys

DEFAULT_CONFIG_PATH = "/etc/orover/config.ini"

# Read configuration from the runtime config file.
def readConfig(name_requested=False):
    import os
    import sys  
    # Check if config file is given as argument, otherwise use default
    parser = argparse.ArgumentParser(description=f"Object Recognition and Versatile Exploration Robot")
    parser.add_argument("--config", default=DEFAULT_CONFIG_PATH
                       ,help=f"Path to configuration file (default: {DEFAULT_CONFIG_PATH})")
    args = parser.parse_args()

    # Expand ~ to the user's home directory
    config_file = os.path.expanduser(args.config)

    # Check if config file exists, otherwise exit with error
    if not os.path.isfile(config_file):
        sys.exit(f"Configuration file {config_file} does not exist")

    # Read configuration from config.ini file
    config = configparser.ConfigParser() 
    config.read(config_file)
    
    if name_requested:
        return config, config_file
    else:
        return config




# -----------------------------------------
# --- Robot Language Definitions ---
# -----------------------------------------

@unique
class priority(IntEnum):
    """Robot message priority levels enumeration."""
    low                                =    1  # Low priority, background messages
    normal                             =    5  # Normal priority, standard messages
    high                               =   10  # High priority, only for critical messages

@unique
class operational_mode(IntEnum):
    """Robot operational modes enumeration."""
    idle                               =  100 # Idle mode, minimal activity, waiting for commands
    active                             =  101 # Active mode, performing tasks and operations
    maintenance                        =  102 # Maintenance mode, for diagnostics and repairs

@unique
class lifecycle_stage(IntEnum):
    """Robot lifecycle stages enumeration."""
    startup                            =  200 # Startup stage, initializing systems and preparing for operation
    running                            =  201 # Running stage, normal operation and task execution
    shuttingdown                       =  202 # Shutdown stage, safely powering down systems and preparing for transport or storage

@unique
class power_source(IntEnum):
    """Robot power sources enumeration."""
    onbattery                            =  300 # Battery power source, providing energy for mobility and operations
    onmains                              =  301 # Mains power source, for stationary operation or charging
    onsolar                              =  302 # Solar power source, utilizing solar panels for energy generation

@unique
class health_status(IntEnum):
    """Robot health status enumeration."""
    healthy                            =  400 # Healthy status, all systems functioning properly
    warning                            =  401 # Warning status, potential issues detected that may require attention
    critical                           =  402 # Critical status, significant issues detected that require immediate attention to prevent damage or failure

@unique
class origin(IntEnum):
    """Robot known message sources grouped as Enums."""
    sensor_ultrasonic_front            = 1001
    sensor_ultrasonic_rear             = 1002
    sensor_ultrasonic_left             = 1003
    sensor_ultrasonic_right            = 1004
    sensor_lidar                       = 1010
    sensor_camera_front                = 1020
    sensor_camera_rear                 = 1021
    sensor_imu                         = 1030
    sensor_gps                         = 1040
    sensor_wheel_encoder_left          = 1050
    sensor_wheel_encoder_right         = 1051
    sensor_temperature                 = 1060
    sensor_battery                     = 1070
    sensor_collision_front             = 1080   
    sensor_collision_rear              = 1081
    sensor_collision_top               = 1082
    test_message                       = 1090
    orover_launcher                    = 1500
    orover_logserver                   = 1501
    orover_eventbus                    = 1502
    orover_boss                        = 1503
    orover_hcsr04                      = 1504
    orover_ugv                         = 1505
    orover_webrover                    = 1506
    orover_stopper                     = 1507   
    orover_testcmd                     = 1508
    orover_user1                       = 1511
    orover_user2                       = 1512
    orover_user3                       = 1513
    orover_user4                       = 1514
    orover_user5                       = 1515
    
@unique
class actuator(IntEnum):
    motor_wheels                       = 2000
    arm_joint_1                        = 2010
    arm_joint_2                        = 2011
    gripper                            = 2020

@unique
class controller(IntEnum):
    motion_controller                  = 3000
    power_manager                      = 3010
    safety_system                      = 3020
    vision_system                      = 3030
    navigation_system                  = 3040
    path_planner                       = 3050
    remote_interface                   = 3060

@unique
class cmd(IntEnum):
    start                              = 4000
    stop                               = 4001
    pause                              = 4002
    resume                             = 4003
    shutdown                           = 4004
    reboot                             = 4005
    reset                              = 4006

    move                               = 4100
    moveTo                             = 4101
    moveRoute                          = 4102
    rotate                             = 4103
    setVelocity                        = 4104
    stopMotion                         = 4105
    dock                               = 4106
    undock                             = 4107
    set_motor_speed                    = 4108

    setPosition                        = 4200
    setSpeed                           = 4201
    setTorque                          = 4202
    open                               = 4203
    close                              = 4204
    enable                             = 4205
    disable                            = 4206

    calibratesensor                    = 4300
    startStream                        = 4301
    stopStream                         = 4302
    setRate                            = 4303
    setRange                           = 4304

    getParam                           = 4400
    setParam                           = 4401
    loadProfile                        = 4402
    saveProfile                        = 4403

@unique
class state(IntEnum):
    system_mode                        = 5000
    system_lifecycle                   = 5001
    system_health                      = 5002
    system_uptime                      = 5003

    pose                               = 5100
    velocity                           = 5101
    goal                               = 5102
    motion                             = 5103
    navigation_grid                    = 5104
    base_feedback                      = 5105

    battery                            = 5200
    charging                           = 5201
    power_source                       = 5202
    power_temperature                  = 5203

    actuator_speed                     = 5301
    actuator_enabled                   = 5302
    actuator_load                      = 5303

    sensor_status                      = 5400
    sensor_lastupdate                  = 5401
    sensor_signalquality               = 5402
    sensor_datarate                    = 5403

@unique
class event(IntEnum):
    emergencyStop                      = 6000
    collisionDetected                  = 6001
    obstacleDetected                   = 6002
    overcurrent                        = 6003
    overtemperature                    = 6004
    lowBattery                         = 6005

    startupComplete                    = 6100
    shutdownInitiated                  = 6101
    modeChanged                        = 6102
    faultRaised                        = 6103
    faultCleared                       = 6104

    goalReached                        = 6200
    goalFailed                         = 6201
    docked                             = 6202
    undocked                           = 6203

    object_detected                    = 6300
    pathBlocked                        = 6301
    marker_detected                    = 6302
    human_detected                     = 6303
    lineLost_detected                  = 6304

    manualOverride                     = 6400
    remoteCommand                      = 6401
    heartbeat                          = 6402
    configChanged                      = 6403
    test_message                       = 6499