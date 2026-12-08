"""Starts LED Studio with the add-on's options (from /data/options.json, written by Home Assistant)."""
import json
import os

try:
    with open("/data/options.json", encoding="utf-8") as f:
        options = json.load(f)
except (OSError, ValueError):
    options = {}
find_in = ",".join(str(n).strip() for n in options.get("find_in") or [] if str(n).strip())
if find_in:
    os.environ["LED_STUDIO_FIND_IN"] = find_in      # networks the Setup Wizard also asks address by address
# Home Assistant's own MQTT broker, for LED Studio's entities in Home Assistant (see app/ha_mqtt.py)
token = os.environ.get("SUPERVISOR_TOKEN")
if token and options.get("home_assistant_entities", True):
    import urllib.request
    try:
        req = urllib.request.Request("http://supervisor/services/mqtt", headers={"Authorization": "Bearer " + token})
        with urllib.request.urlopen(req, timeout=10) as r:
            mqtt = json.load(r).get("data") or {}
        if mqtt.get("host"):
            os.environ["LED_STUDIO_MQTT"] = " ".join(str(mqtt.get(k) or "") for k in ("host", "port", "username", "password"))
            print("Home Assistant entities: by MQTT, through %s" % mqtt["host"], flush=True)
    except Exception as e:                          # no broker: LED Studio works as before, without the entities
        print("Home Assistant entities are off: no MQTT broker was found (%s)" % e, flush=True)
os.execv("/usr/local/bin/python", ["python", "/start.py"])
