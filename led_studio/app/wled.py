"""Talking to WLED controllers over the home network.

WLED is open firmware for ESP8266/ESP32 LED controllers. It answers plain HTTP with JSON (/json/info, /json/cfg,
/json/state) and takes live frames over DDP on UDP port 4048. While frames keep coming it shows them; when they
stop it goes back by itself to whatever it was showing (its effect or preset) after its "realtime timeout",
2.5 seconds unless changed in its Sync settings. So, like a Twinkly string, it keeps its own effects.

A controller can drive several strips (its LED outputs) and can be split into named segments. Each output or
segment is set up here as a light of its own: its address is "<controller address>~<first LED>", so one
controller can be several devices, each in its own scene, each bent into its own shape in the Scene Builder.

Nothing here changes how a controller is set up. The one thing ever stored on it is an effect saved to the
lights (see "Effects saved to the lights" in engine.py): a GIF file, played by WLED's own "Image" effect.
"""
import ipaddress
import json
import socket
import struct
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor

DDP_PORT = 4048
DDP_MOST = 1440                     # bytes of colors in one DDP packet (480 RGB LEDs): what WLED itself sends
DEFAULT_SPACING_CM = round(100 / 60, 3)    # 60 LEDs a metre, the commonest strip


class WledError(Exception):
    pass


def split(address):
    """("192.168.1.50", 38) from "192.168.1.50~38"; a bare address is the whole controller, from LED 0."""
    host, _, start = str(address).partition("~")
    try:
        return host, max(0, int(start or 0))
    except ValueError:
        return host, 0


def is_wled(address):
    return isinstance(address, str) and "~" in address


def _get(ip, path, timeout=2.0):
    try:
        with urllib.request.urlopen("http://%s/%s" % (ip, path), timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8", "replace"))
    except (OSError, ValueError) as e:
        raise WledError("%s did not answer as WLED does (%s)" % (ip, e.__class__.__name__))
    if not isinstance(data, dict):
        raise WledError("%s did not answer as WLED does" % ip)
    return data


def info(ip, timeout=2.0):
    """/json/info: name, version, LED count, MAC. Raises WledError if it is not a WLED controller."""
    data = _get(ip, "json/info", timeout)
    if data.get("brand") not in (None, "WLED") or not isinstance(data.get("leds"), dict):
        raise WledError("%s is not a WLED controller" % ip)
    return data


def parts(ip):
    """The ways this controller's LEDs can be taken as lights of their own: each segment (named, as set in WLED)
    and each LED output. [{"kind": "segment"|"output", "name", "start", "leds", "rgbw"}]"""
    i = info(ip)
    total = int(i["leds"].get("count") or 0)
    found = []
    try:
        state = _get(ip, "json/state")
        for s in state.get("seg") or []:
            start, stop = int(s.get("start", 0)), int(s.get("stop", 0))
            if stop > start:
                found.append({"kind": "segment", "name": str(s.get("n") or "Segment %d" % (int(s.get("id", 0)) + 1)),
                              "start": start, "leds": stop - start})
    except (WledError, ValueError, TypeError):
        pass
    try:
        cfg = _get(ip, "json/cfg")
        for n, b in enumerate(((cfg.get("hw") or {}).get("led") or {}).get("ins") or []):
            start, length = int(b.get("start", 0)), int(b.get("len", 0))
            if length > 0:
                found.append({"kind": "output", "name": "Output %d (pin %s)" % (n + 1, ",".join(str(p) for p in b.get("pin") or []) or "?"),
                              "start": start, "leds": length})
    except (WledError, ValueError, TypeError):
        pass
    if not found and total:
        found.append({"kind": "output", "name": "All LEDs", "start": 0, "leds": total})
    return {"name": str(i.get("name") or "WLED"), "version": str(i.get("ver") or ""), "mac": str(i.get("mac") or ""),
            "leds": total, "parts": found}


def _own_network():
    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.connect(("10.255.255.255", 1))            # sends nothing: just learns this machine's own address
        mine = probe.getsockname()[0]
        probe.close()
        net = ipaddress.IPv4Network(mine + "/24", strict=False)
        return [str(h) for h in net.hosts()] if net.is_private else []
    except (OSError, ValueError):
        return []


def search(also=(), more=()):
    """WLED controllers on this machine's own /24 network, at `more` (further addresses to ask), and at `also`
    (addresses typed in). Asks each one /json/info, many at a time. Returns {ip: info}."""
    hosts = list(dict.fromkeys(list(also) + list(more) + _own_network()))

    def ask(ip):
        try:
            return ip, info(ip, timeout=0.8 if ip not in also else 3.0)
        except WledError:
            return ip, None

    with ThreadPoolExecutor(max_workers=64) as pool:
        return {ip: i for ip, i in pool.map(ask, hosts) if i is not None}


def packets(block, start, seq):
    """DDP packets carrying `block` (RGB bytes) for the LEDs from `start` on. The last one says "show it now"."""
    out, offset = [], start * 3
    for at in range(0, len(block), DDP_MOST):
        piece = block[at:at + DDP_MOST]
        last = at + DDP_MOST >= len(block)
        # flags: version 1, and "push" on the last; sequence 1-15; data type 8-bit RGB; output id 1
        out.append(struct.pack("!BBBBIH", 0x41 if last else 0x40, seq, 0x0B, 1, offset + at, len(piece)) + bytes(piece))
    return out


# ---------- effects saved to the lights: a GIF file, played by WLED's "Image" effect ----------
IMAGE_FX = "Image"                  # the effect that plays /<segment name> when the name ends in .gif


def post(ip, body, timeout=3.0):
    """Sends a change of state (/json/state) and returns the state WLED answers with."""
    body = dict(body, v=True)
    req = urllib.request.Request("http://%s/json/state" % ip, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8", "replace"))
    except (OSError, ValueError) as e:
        raise WledError("%s did not take the change (%s)" % (ip, e.__class__.__name__))
    return data if isinstance(data, dict) else {}


def image_fx(ip):
    """The number of the Image effect on this controller (its list differs between versions), or None."""
    try:
        with urllib.request.urlopen("http://%s/json/eff" % ip, timeout=3.0) as r:
            names = json.loads(r.read().decode("utf-8", "replace"))
        return names.index(IMAGE_FX)
    except (OSError, ValueError):
        return None


def color_gamma(ip):
    """The gamma WLED puts on colors before they reach the LEDs (1.0 when its correction is off)."""
    try:
        gc = (_get(ip, "json/cfg").get("light") or {}).get("gc") or {}
        value = float(gc.get("col", 1.0))
        return value if value > 1.0 else 1.0
    except (WledError, ValueError, TypeError):
        return 1.0


def free_bytes(ip):
    fs = info(ip).get("fs") or {}
    return max(0, int(fs.get("t", 0)) - int(fs.get("u", 0))) * 1024


def upload(ip, name, data, timeout=30.0):
    """Puts a file on the controller, as its own file manager (/edit) does."""
    boundary = uuid.uuid4().hex
    body = (("--%s\r\nContent-Disposition: form-data; name=\"data\"; filename=\"/%s\"\r\n"
             "Content-Type: application/octet-stream\r\n\r\n" % (boundary, name)).encode() + data + ("\r\n--%s--\r\n" % boundary).encode())
    req = urllib.request.Request("http://%s/upload" % ip, data=body, method="POST",
                                 headers={"Content-Type": "multipart/form-data; boundary=" + boundary})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            reply = r.read().decode("utf-8", "replace")
    except OSError as e:
        raise WledError("%s did not take the file (%s)" % (ip, e.__class__.__name__))
    if "upload" not in reply.lower():
        raise WledError("%s did not take the file: %s" % (ip, reply[:80]))


def has_file(ip, name, size):
    """True if the controller holds this file at this size (its file list, /edit?list=/)."""
    try:
        with urllib.request.urlopen("http://%s/edit?func=list" % ip, timeout=4.0) as r:
            files = json.loads(r.read().decode("utf-8", "replace"))
        return any(f.get("name", "").lstrip("/") == name and int(f.get("size", -1)) == size for f in files if isinstance(f, dict))
    except (OSError, ValueError, TypeError):
        return False


def delete(ip, name):
    try:
        urllib.request.urlopen("http://%s/edit?func=delete&path=/%s" % (ip, urllib.request.quote(name)), timeout=4.0).close()
    except OSError:
        pass
