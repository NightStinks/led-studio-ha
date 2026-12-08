"""Home Assistant entities for LED Studio, by MQTT discovery.

Each scene that has lights becomes a device in Home Assistant with:
  light.led_studio_<scene>         on/off and brightness, as the remote's power and brightness do
  select.led_studio_<scene>_effect the effect playing; choosing one plays it ("None" switches the scene off)
so automations can play a saved effect with select.select_option, and turn the lights off with light.turn_off.

It needs a broker: LED_STUDIO_MQTT holds "host port user password" (the add-on's run.py asks the Supervisor for
Home Assistant's own broker). Without it nothing here runs. The client is a small MQTT 3.1.1 one written here, so
the add-on needs nothing from the internet to build.
"""
import json
import os
import re
import socket
import struct
import threading
import time

PREFIX = "led_studio"
DISCOVERY = "homeassistant"
POLL = 4.0                  # seconds between looks at what each scene is doing
NONE = "None"


def log(text):
    print("[Home Assistant] " + text, flush=True)


def slug(text):
    return re.sub(r"[^a-z0-9]+", "_", (text or "").lower()).strip("_") or "scene"


# ---------- a small MQTT 3.1.1 client ----------

def _string(text):
    data = text.encode() if isinstance(text, str) else text
    return struct.pack("!H", len(data)) + data


def _length(n):
    out = bytearray()
    while True:
        byte, n = n % 128, n // 128
        out.append(byte | (0x80 if n else 0))
        if not n:
            return bytes(out)


class Mqtt:
    def __init__(self, host, port, user, password, will_topic, on_message, on_connect):
        self.host, self.port, self.user, self.password = host, port, user, password
        self.will_topic, self.on_message, self.on_connect = will_topic, on_message, on_connect
        self.sock, self.lock, self.packet_id = None, threading.Lock(), 0

    def _send(self, kind, body):
        with self.lock:
            if self.sock is None:
                raise OSError("not connected")
            self.sock.sendall(bytes([kind]) + _length(len(body)) + body)

    def _read(self, n):
        data = b""
        while len(data) < n:
            chunk = self.sock.recv(n - len(data))
            if not chunk:
                raise OSError("the broker closed the connection")
            data += chunk
        return data

    def _packet(self):
        kind = self._read(1)[0]
        length, shift = 0, 0
        while True:
            byte = self._read(1)[0]
            length += (byte & 0x7F) << shift
            shift += 7
            if not byte & 0x80:
                break
        return kind, self._read(length) if length else b""

    def publish(self, topic, payload, retain=False):
        if not isinstance(payload, (bytes, str)):
            payload = json.dumps(payload)
        payload = payload.encode() if isinstance(payload, str) else payload
        self._send(0x30 | (1 if retain else 0), _string(topic) + payload)

    def subscribe(self, topics):
        self.packet_id = self.packet_id % 65535 + 1
        self._send(0x82, struct.pack("!H", self.packet_id) + b"".join(_string(t) + b"\x00" for t in topics))

    def _connect(self):
        sock = socket.create_connection((self.host, self.port), timeout=10)
        flags = 0x02 | 0x04 | 0x20                     # clean session, a will (QoS 0, retained)
        if self.user:
            flags |= 0x80
        if self.password:
            flags |= 0x40
        body = _string("MQTT") + bytes([4, flags]) + struct.pack("!H", 60) + _string("led-studio-%d" % os.getpid())
        body += _string(self.will_topic) + _string("offline")
        if self.user:
            body += _string(self.user)
        if self.password:
            body += _string(self.password)
        self.sock = sock
        self._send(0x10, body)
        kind, data = self._packet()
        if kind != 0x20 or len(data) < 2 or data[1] != 0:
            raise OSError("the broker refused the connection (code %s)" % (data[1] if len(data) > 1 else "?"))
        sock.settimeout(1.0)

    def run(self):
        """Stays connected for good, reconnecting after a pause whenever the connection drops."""
        pause = 5
        while True:
            try:
                self._connect()
                log("Connected to the MQTT broker at %s:%d" % (self.host, self.port))
                pause = 5
                self.on_connect()
                last_ping = time.time()
                while True:
                    if time.time() - last_ping > 30:
                        self._send(0xC0, b"")
                        last_ping = time.time()
                    try:
                        kind, data = self._packet()
                    except socket.timeout:
                        continue
                    if kind & 0xF0 == 0x30:
                        n = struct.unpack("!H", data[:2])[0]
                        start = 2 + n + (2 if kind & 0x06 else 0)
                        try:
                            self.on_message(data[2:2 + n].decode(), data[start:].decode("utf-8", "replace"))
                        except Exception as e:      # one bad command must not take the connection down
                            log("A command could not be carried out: %s" % e)
            except (OSError, ValueError) as e:
                log("MQTT: %s; trying again in %d s" % (e, pause))
            with self.lock:
                try:
                    if self.sock:
                        self.sock.close()
                except OSError:
                    pass
                self.sock = None
            time.sleep(pause)
            pause = min(pause * 2, 60)


# ---------- the bridge between the scenes and Home Assistant ----------

class Bridge:
    def __init__(self, scenes, mirror):
        self.scenes, self.mirror = scenes, mirror     # server.py's list of scenes, and how it repeats an action on synced ones
        self.sent = {}                                # topic -> payload last published, so only changes go out
        self.names = {}                               # scene id -> {effect name shown in HA: effect id}
        self.wake = threading.Event()
        host, port, user, password = (os.environ.get("LED_STUDIO_MQTT", "").split(" ", 3) + ["", "", "", ""])[:4]
        self.client = Mqtt(host, int(port or 1883), user, password, PREFIX + "/status", self.message, self.connected)

    def start(self):
        threading.Thread(target=self.client.run, daemon=True).start()
        threading.Thread(target=self.watch, daemon=True).start()

    def connected(self):
        self.sent.clear()
        self.client.subscribe([PREFIX + "/+/light/set", PREFIX + "/+/effect/set", DISCOVERY + "/status"])
        self.client.publish(PREFIX + "/status", "online", retain=True)
        self.wake.set()

    def put(self, topic, payload, retain=True):
        text = payload if isinstance(payload, str) else json.dumps(payload, sort_keys=True)
        if self.sent.get(topic) != text:
            self.client.publish(topic, text, retain=retain)
            self.sent[topic] = text

    def scene(self, sid):
        return next((s for s in self.scenes if s["id"] == sid), None)

    def act(self, scene, path, body):
        problems = scene["engine"].apply_action(path, body)
        self.mirror(scene, path, body)
        if problems:
            log('"%s": %s' % (scene["name"], "; ".join(problems)))
        self.wake.set()

    def message(self, topic, payload):
        if topic == DISCOVERY + "/status":
            if payload == "online":                 # Home Assistant restarted: tell it everything again
                self.sent.clear()
                self.wake.set()
            return
        parts = topic.split("/")
        scene = self.scene(parts[1]) if len(parts) == 4 else None
        if not scene:
            return
        if parts[2] == "light":
            try:
                command = json.loads(payload)
            except ValueError:
                command = {"state": payload}
            if "brightness" in command:
                value = max(1, min(100, int(round(float(command["brightness"])))))
                self.act(scene, "/api/brightness", {"value": value})
            if command.get("state") in ("ON", "OFF"):
                if command["state"] == "OFF" or not self.sent.get(self.topic(scene, "light/state"), "").count('"ON"'):
                    self.act(scene, "/api/power", {"on": command["state"] == "ON"})
        elif parts[2] == "effect":
            if payload == NONE:
                self.act(scene, "/api/power", {"on": False})
                return
            uid = self.names.get(scene["id"], {}).get(payload)
            if uid:
                self.act(scene, "/api/play", {"id": uid})
            else:
                log('"%s" has no effect called "%s"' % (scene["name"], payload))

    def topic(self, scene, what):
        return "%s/%s/%s" % (PREFIX, scene["id"], what)

    def announce(self, scene, options):
        key = "%s_%s" % (PREFIX, slug(scene["name"]))
        device = {"identifiers": ["led_studio_" + scene["id"]], "name": "LED Studio " + scene["name"],
                  "manufacturer": "LED Studio", "model": "Scene"}
        avail = [{"topic": PREFIX + "/status"}]
        self.put("%s/light/%s/config" % (DISCOVERY, key), {
            "name": None, "unique_id": key, "object_id": key, "device": device, "availability": avail,
            "schema": "json", "brightness": True, "brightness_scale": 100, "supported_color_modes": ["brightness"],
            "command_topic": self.topic(scene, "light/set"), "state_topic": self.topic(scene, "light/state"),
            "icon": "mdi:led-strip-variant"})
        self.put("%s/select/%s_effect/config" % (DISCOVERY, key), {
            "name": "Effect", "unique_id": key + "_effect", "object_id": key + "_effect", "device": device,
            "availability": avail, "options": options, "icon": "mdi:animation-play",
            "command_topic": self.topic(scene, "effect/set"), "state_topic": self.topic(scene, "effect/state")})

    def update(self, scene):
        state = scene["engine"].get_state()
        names, by_id = {}, {}
        for e in state.get("effects", []):
            name = (e.get("name") or "Effect").strip()
            shown, n = name, 2
            while shown in names or shown == NONE:
                shown, n = "%s (%d)" % (name, n), n + 1
            names[shown] = e["id"]
            by_id[e["id"]] = shown
        self.names[scene["id"]] = names
        self.announce(scene, [NONE] + list(names))
        self.put(self.topic(scene, "light/state"), {"state": "ON" if state.get("on") else "OFF",
                                                    "brightness": int(state.get("brightness") or 100)})
        self.put(self.topic(scene, "effect/state"), by_id.get(state.get("current"), NONE) if state.get("on") else NONE)

    def watch(self):
        while True:
            self.wake.wait(POLL)
            self.wake.clear()
            if self.client.sock is None:
                continue
            for scene in list(self.scenes):
                if not scene["engine"].CONTROLLERS:
                    continue
                try:
                    self.update(scene)
                except OSError:
                    pass                            # the broker went away: run() reconnects
                except Exception as e:
                    log('Could not read "%s": %s' % (scene["name"], e))


def start(scenes, mirror):
    if not os.environ.get("LED_STUDIO_MQTT"):
        return None
    bridge = Bridge(scenes, mirror)
    bridge.start()
    return bridge
