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
os.execv("/usr/local/bin/python", ["python", "/start.py"])
