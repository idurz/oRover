#!/usr/bin/python
# -*- coding: utf-8 -*-
"""  o R o v e r  Object Recognition and Versatile Exploration Robot
     License      MIT License, Copyright (C) 2026 C v Kruijsdijk & P. Zengers
     Description  base process class for all rover processes, providing common functionality like event handling and heartbeat
"""

import datetime
import base64
import binascii
import socket
import json
import os
import signal
import sys
import zmq
import time
import uuid
import threading
import contextvars
import logging, logging.handlers
import oroverlib as orover
import setproctitle

_log_guid = contextvars.ContextVar("log_guid", default="-")
_log_record_factory_installed = False


def new_message_id():
    return base64.urlsafe_b64encode(uuid.uuid4().bytes).rstrip(b"=").decode("ascii")


def _without_message_id(message):
    if not isinstance(message, dict):
        return message
    return {key: value for key, value in message.items() if key != "id"}


def _install_guid_log_record_factory():
    global _log_record_factory_installed
    if _log_record_factory_installed:
        return

    old_factory = logging.getLogRecordFactory()

    def record_factory(*args, **kwargs):
        record = old_factory(*args, **kwargs)
        if not hasattr(record, "guid") or not record.guid:
            record.guid = _log_guid.get()
        return record

    logging.setLogRecordFactory(record_factory)
    _log_record_factory_installed = True

class handler:
    """ Contains the handlers for messages. 
        base process handler will handle all messages which should be handled by all processes, like heartbeat and logging.
    """ 

    def cmd_stop(self, msg):
        # Stop request received
        self.logger.info(f"Received stop command, shutting down {self.myname} process")
        self.terminate(signal.SIGTERM, None)

    def cmd_pause(self, msg):
        # Pause request received. Means: do not accept messages unless cmd_resume is executed 
        self.logger.info(f"Received pause command, pausing {self.myname} process")
        self.pause = True

    def cmd_resume(self, msg):
        # Resume request received. Means: accept messages again
        self.logger.info(f"Received resume command, resuming {self.myname} process")
        self.pause = False


class baseprocess:
    # Base class for all processes, providing common functionality like event handling and heartbeat

    def __init__(self,handler=None,threadingsubsocket=False,heartbeat_enabled=True):
        # Beam me up, Scotty! Initialize the process, read configuration, set up logging and ZMQ sockets, and prepare for message handling and heartbeat

        self.config, self.configfile = orover.readConfig(True)  # Read configuration from config.ini file
        self.myname = self.getmodulename(self.config)  # Get the name of the current script for use in messages
        self.get_lock() # Get a lock to prevent multiple instances of the same script running at the same time

        self.logger = self.setlogger(self.config, self.myname)
        if self.logger is None:
            # Subclasses may override setlogger; always keep a usable logger object.
            self.logger = logging.getLogger(self.myname)
            if not self.logger.handlers:
                self.logger.addHandler(logging.NullHandler())
        setproctitle.setproctitle(f"orover:{self.myname}")
        msg = f"Starting process {self.myname} with PID {os.getpid()} using config file {self.configfile}"
        self.logger.info(msg)
        print(msg)

        # set system state variables
        self.running = True
        self.pause = False

        self.ctx = zmq.Context() # Create ZMQ context
        self.pub = self.create_pub_socket(self.ctx) # Create zmq PUB socket for event bus, connect to port

        if not threadingsubsocket:
            self.sub = self.create_sub_socket(self.ctx) # Create zmq SUB socket for event bus, bind to port
        else:
            threading.Thread(target=self.zmq_threading_listener, daemon=True).start()

        self.dispatch = {}
        self.known_topics = []

        self.handler = handler # Instantiate the handler class, which contains the message handlers for the BOSS server
        if self.handler is not None:
            self.fetchtopics()
        else:
            self.logger.warning(f"No handler class provided for {self.myname}, no message handlers will be registered") 
        
        # Start done, register signal handler for graceful shutdown and log the start of the process
        signal.signal(signal.SIGTERM, self.terminate)
        self.running = True

        # is heart_beat_interval configured? If so, start the heartbeat thread
        self.heart_beart_interval = self.config.getint('orover','heartbeat_interval',fallback=0)
        if heartbeat_enabled and self.heart_beart_interval > 0:
            self.hb_thread = threading.Thread(target=self._heartbeat_loop, daemon=True)
            self.hb_thread.start()

    def zmq_threading_listener(self):
        # ZMQ listener for threading mode, runs in a separate thread and listens for messages on the SUB socket, 
        # then handles the messages. Will not be called if not in threading mode.
        self.sub = self.create_sub_socket(self.ctx)
        while self.running:
            topicmsg = self.sub.recv_string()
            self.handle_message(topicmsg)

    def get_lock(self):
        # Without holding a reference to our socket somewhere it gets garbage collected when the function exits
        #socket.get_lock._lock_socket = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        ##try:
        #    # The null byte (\0) means the socket is created in the abstract namespace instead of being created 
        #    # on the file system itself. Works only in Linux
        #    socket.get_lock._lock_socket.bind('\0' + self.myname)
        #except socket.error:
        #    print(f"Lock exists already for script {self.myname}, please stop previous instance before starting a new one")
        #    sys.exit()
        return
   
    
    def getmodulename(self, config):
        # Returns the name of the current module, based on the filename of the script, or the name defined in the config file if it matches the current 
        # script name. This allows for more flexible naming of processes in the config file
        script_name = os.path.basename(sys.argv[0])
        if config.has_section('scripts'):
            for name, path in config.items('scripts'):  # Find the script entry that matches our current executable script.
                if script_name == os.path.basename(path.strip()):
                    return name
        return os.path.splitext(script_name)[0]


    def log_timestamp(self):
        # Return the current timestamp in a format suitable for logging, e.g. "20240610123045" for June 10, 2024 at 12:30:45
        return datetime.datetime.now().strftime('%Y%m%d%H%M%S')

    
    def setlogger(self,config,myname):
        # Set up logging to send log messages to the boss process via a socket handler
        _install_guid_log_record_factory()
        rootLogger = logging.getLogger()
        rootLogger.setLevel(logging.DEBUG)
        socketHandler = logging.handlers.SocketHandler('localhost',
                     logging.handlers.DEFAULT_TCP_LOGGING_PORT)
        rootLogger.addHandler(socketHandler)
        logger = logging.getLogger(myname)

        loglevel = config.get('orover','loglevel',fallback="UNKNOWN")
        if config.has_section('logging'):
            loglevel = config.get('logging', myname, fallback=loglevel)
        loglevel = loglevel.upper()
        known_level = (loglevel in ["DEBUG","INFO","WARNING","ERROR","CRITICAL"])
        if not known_level:
            logger.setLevel("ERROR")
            logger.error((f"Invalid log level {loglevel} for {myname}, defaulting to 'ERROR'"))
        else:
            logger.setLevel(loglevel.upper())
    
        return logger


    def set_log_guid(self, guid):
        return _log_guid.set(guid if guid else "-")


    def reset_log_guid(self, token):
        _log_guid.reset(token)
 

    def create_pub_socket(self, ctx):
        # Create a ZMQ PUB socket and connect to the event bus for publishing messages
        pub = ctx.socket(zmq.PUB)
        pub.connect(self.config.get("eventbus","client_pub_socket",fallback="tcp://localhost:5556"))
        self.logger.debug(f"Created PUB socket and connected to {self.config.get('eventbus','client_pub_socket',fallback='tcp://localhost:5556')}")
        return pub

    def create_sub_socket(self, ctx):
        # Create a ZMQ SUB socket and connect to the event bus for receiving messages, subscribe to all topics
        sub = ctx.socket(zmq.SUB)
        sub.connect(self.config.get("eventbus","client_sub_socket",fallback="tcp://localhost:5555"))
        sub.setsockopt_string(zmq.SUBSCRIBE, "")
        self.logger.debug(f"Created SUB socket and connected to {self.config.get('eventbus','client_sub_socket',fallback='tcp://localhost:5555')}")
        return sub
        
    
    def enum_to_name(self, val) -> str:
        # Return the best-effort name for a numeric type.
        for cls in (orover.priority, orover.operational_mode, orover.lifecycle_stage, orover.power_source,
                    orover.health_status, orover.origin,orover.actuator, orover.controller, orover.cmd,
                    orover.state, orover.event):
            try:
                return f"{cls(val).__class__.__name__}.{cls(val).name}"
            except ValueError:
                pass
        return None

    
    def name_to_enum(self, name):
        # Return the best-effort number based on a name 
        for cls in (orover.priority, orover.operational_mode, orover.lifecycle_stage, orover.power_source,
                    orover.health_status, orover.origin,orover.actuator, orover.controller, orover.cmd,
                    orover.state, orover.event):
            try:
                return cls[name]
            except KeyError:
                pass
        return None

    
    def terminate(self,signalNumber, frame):
        # Signal handler for graceful shutdown of myself and child processes
        self.pub.close()
        self.sub.close()
        self.ctx.term()
        self.running = False
        sys.exit()

    
    def mogrify(self, topic, msg):
        # json encode the message and prepend the topic
        return topic + ' ' + json.dumps(msg)


    def demogrify(self, topicmsg):
        # Return the topic and JSON decoded message from the topic+message string received from the bus
        # Find first occurrence of '{' to separate topic and message, then JSON decode the message part
        try:
            topic, msgtxt = topicmsg.split(' ', 1)
        except:
            self.logger.error(f"Received malformed message: >>{topicmsg}<<, unable to split topic and message")
            return None, None
        return topic, json.loads(msgtxt)
    

    def send_event(self, src, reason,body={}, prio=None):
        # Publish an event to the bus, with validation of fields and JSON body
        msg_id = new_message_id()
        token = self.set_log_guid(msg_id)

        try:
            # find src in enums for better logging, otherwise log the numeric value
            src_name = self.enum_to_name(src)
            reason_name = self.enum_to_name(reason)
            logged_body = "<redacted>" if reason == orover.event.configChanged else body
            self.logger.debug(f"Preparing to send message {msg_id} for event with src {src_name}, reason {reason_name}, body {logged_body} and prio {prio}")

            if not isinstance (src,(orover.origin, orover.actuator, orover.controller)):
                self.logger.error(f"Invalid 'src' field in message {msg_id}, must be known enum ({src})")
                return False

            if not isinstance(reason, (orover.cmd, orover.state, orover.event)):
                self.logger.error(f"Invalid 'reason' field in message {msg_id}, must be known enum ({reason})")
                return False

            # check if body is valid json
            body_field = body
            if isinstance(body, str):
                try:
                    body_field = json.loads(body)
                except (json.JSONDecodeError, ValueError):
                    self.logger.error(f"Body in message {msg_id} is not valid JSON ({logged_body})")
                    return False

            # priority: accept an int or Priority member
            if prio is None:
                prio = orover.priority.normal
                if not isinstance(prio,orover.priority):
                    self.logger.error(f"Invalid 'prio' field in message {msg_id},  must be known enum ({prio})")
                    return False


            # Construct the message to send to the boss
            msg = {"id"  : msg_id
                  ,"ts"  : time.time_ns() // 1_000_000
                  ,"src" : src
                  ,"me"  : self.myname
                  ,"host": os.uname().nodename
                  ,"prio": prio
                  ,"reason": reason
                  ,"body": body_field
                  }

            # create the topic string and JSON encode the message, then send to the bus
            msgstring = self.mogrify(self.enum_to_name(reason), msg)
            self.logger.debug(f"Publishing event {self.enum_to_name(reason)}")

            self.pub.send_string(msgstring)
        except Exception as e:
            self.logger.error(f"Publishing ZMQ message failed with exception {e}")
            return False
        finally:
            self.reset_log_guid(token)

        return True

    
    def _heartbeat_loop(self):
        # Heartbeat loop, sending a heartbeat event at the configured interval
        while self.running:
            self.send_event(src=self.name_to_enum(f'orover_{self.myname}')
                           ,reason=orover.event.heartbeat
                           ,body={})
            time.sleep(self.heart_beart_interval)

    
    def all_fields_present(self, message):
        # test method to validate if all fields are present in the message
        """ "id"    : compact base64url UUID (legacy UUIDv4 also accepted)
           ,"ts"    : datetime of message in '%Y-%m-%dT%H:%M:%S.%f' format
           ,"src"   : message source, e.g. specific sensor or actuator, should be in class origin
           ,"me"    : sending script name
           ,"host"  : sending node
           ,"prio"  : priority of message, should be in class priority
           ,"reason": type of message, should be in class origin, state, event, origin, actuator, controller, priority, cmd
           ,"body"  : contains parameters depending on type of message
        """
        if message is None:
            return False
        
        # Check that all required fields are present in the message
        for s in ["id","ts","src","me","host","prio","reason","body"]:
            if s not in message:
                return False
        return True

    
    def valid_uuid(self, id):
        # Accept compact UUIDs and legacy canonical UUIDv4 messages.
        if not isinstance(id, str):
            return False
        if len(id) == 22:
            try:
                decoded = base64.b64decode(id.encode("ascii") + b"==", altchars=b"-_", validate=True)
            except (binascii.Error, UnicodeEncodeError):
                return False
            return (
                len(decoded) == 16
                and uuid.UUID(bytes=decoded).version == 4
                and base64.urlsafe_b64encode(decoded).rstrip(b"=").decode("ascii") == id
            )
        try:
            return uuid.UUID(id).version == 4
        except (ValueError, TypeError, AttributeError):
            return False


    def valid_datetime(self, ts):
        # Accept compact epoch milliseconds and legacy ISO timestamps.
        if type(ts) is int:
            return ts > 0
        if not isinstance(ts, str):
            return False
        try:
            date_object = datetime.datetime.strptime(ts,'%Y-%m-%dT%H:%M:%S.%f')
        except (TypeError, ValueError):
            return False
        return True

    
    def valid_source(self, msg):
        # test method to validate source
        try:
            r = msg['src'] in orover.controller or msg['src'] in orover.origin
        except:
            self.logger.error(f"Exception {msg['src']}, must be in orover.controller or orover.origin")
            return False
        return r

    
    def valid_priority(self,prio):
        # test method to validate priority
        return prio in orover.priority

    
    def valid_message(self, msg):
        # Check if the message has the required fields and valid values, return True if valid, False otherwise
        if not self.all_fields_present(msg):
            self.logger.error("Discarding message %s --> Field missing in message", _without_message_id(msg))
            return False
        if not self.valid_uuid(msg['id']):
            self.logger.error("Discarding message with invalid ID: %s", _without_message_id(msg))
            return False
        if not self.valid_datetime(msg['ts']):
            self.logger.error(f"Discarding message >>{msg['ts']}<< is not epoch milliseconds or a legacy ISO timestamp")
            return False
        if not self.valid_source(msg):
            self.logger.error(f"Discarding message >>{msg['src']}<< is not a valid origin")
            return False
        if not self.valid_priority(msg['prio']):
            self.logger.error(f"Discarding message >>{msg['prio']}<< is not a valid priority")
            return False
        return True


    def handle_message(self, topicmsg):
        # retrieve the topic and message from the received zmq message, and validate the message structure and content
        topic, msg = self.demogrify(topicmsg)
        token = self.set_log_guid(msg.get("id") if isinstance(msg, dict) else "-")
        is_navigation_grid = isinstance(topicmsg, str) and topicmsg.startswith("state.navigation_grid ")
        is_config_change = topic == "event.configChanged"

        try:
            if is_config_change:
                self.logger.debug("Message received : event.configChanged (payload redacted)")
            elif is_navigation_grid:
                self.logger.debug("Message received : state.navigation_grid (navigation grid payload not shown due to size)")
            elif isinstance(msg, dict):
                self.logger.debug("Message received : %s", self.mogrify(topic, _without_message_id(msg)))
            else:
                self.logger.debug("Message received : %s", topicmsg)

            if not topic in self.known_topics:
                # this is not an error since we might receive messages that are not relevant for this process, but log it for debugging purposes
                 return None
            
            if self.pause and topic != "cmd_resume":
                self.logger.debug("Process is paused, ignoring message with topic %s", topic)
                return None

            validation_message = msg
            if is_config_change and isinstance(msg, dict) and "body" in msg:
                validation_message = {**msg, "body": "<redacted>"}
            if not self.valid_message(validation_message):
                self.logger.error("Invalid message: %s", _without_message_id(validation_message))
                return None   
                    
            reason = msg['reason']
            try:
                handler_routine = self.dispatch[reason]
            except KeyError:
                self.logger.error("Message discarded, no handler for reason %s available in %s server", self.enum_to_name(reason), self.myname)
                return None
            
            handler_routine(msg)
            if is_config_change:
                self.logger.debug("Message handled : event.configChanged (payload redacted)")
            elif is_navigation_grid:
                self.logger.debug("Message handled : state.navigation_grid")
            else:
                self.logger.debug("Message handled : %s", self.mogrify(topic, _without_message_id(msg)))
            return
        finally:
            self.reset_log_guid(token)
    

    def fetchtopics(self):
        # Fetch the list of topics from the handler methods defined in the handler class, and populate the dispatch dictionary and known_topics list
        for j in dir(self.handler):
            #self.logger.debug(f"Found in dir: {j} ")  
            if callable(getattr(self.handler, j)) and not j.startswith("__"):
                c, topic = j.split("_", 1)
                self.logger.debug(f"Registering handler for topic {topic} as {self.name_to_enum(topic)}")
                self.dispatch[self.name_to_enum(topic)] = getattr(self.handler, j)
                self.known_topics.append(f"{c}.{topic}")
    

    def run(self):
        # Main loop to receive messages from the bus and handle them, runs until termination signal is received
        #self.fetchtopics() # Fetch the topics and handlers before starting the main loop

        while self.running:
            # read topic and message from the SUB socket, then handle the message
            topicmsg = self.sub.recv_string()
            if topicmsg is None or topicmsg == "" or topicmsg is False or topicmsg is True:
                continue
            self.handle_message(topicmsg) 