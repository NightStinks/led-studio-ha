## 0.3.2
- A saved effect leaves a WLED controller alone while its Live override is set (for example while an automation holds the strip white), as streaming already did. It takes the strip again the next time it is played.

## 0.3.1
- Saving an effect to a Twinkly set no longer switches the set over to it: whatever the set was showing carries on.

## 0.3.0
- Save to the lights (remote: Timers and more → Saved to the lights): a design is stored on every Twinkly set
  (as one of its own effects) and on each WLED controller (as a GIF for WLED's Image effect). Playing it then
  streams nothing: every controller starts together and plays from its own memory, and keeps going if Home
  Assistant or this add-on stops. Every 5 minutes, at the end of a loop, all are put back on frame 0 together, so
  they stay in step all night. Anything else that takes the lights over (Home Assistant, the apps) wins at once.
- Saved effects play at 20 frames a second. A Twinkly set keeps at most 16 effects and can only clear them all at
  once (from the Twinkly app), so a saved effect takes its place there for good.
- WLED power on/off now switches only the segments under LED Studio's lights, not the whole controller.

## 0.2.0
- Home Assistant entities, by MQTT discovery through the Mosquitto add-on: for each scene, a light (on/off and
  brightness) and an "Effect" select that plays any saved effect. Use them in automations with light.turn_on/off
  and select.select_option. Turn off with the "home_assistant_entities" option.
- WLED "Live override" is respected: while it is set (for example by an automation that needs the strip for
  something else), LED Studio's power-off leaves that controller alone, and the controller shows its own state.

## 0.1.1
- 3D map editor: "Place a strip" puts a WLED (or Govee) strip in place like a line in a drawing program: drag
  either end to aim it, or along it to move it. Its lights stay straight and evenly spread, and it can be kept at
  its real length (from its LEDs per metre), measured against the Twinkly sets in the same scene.
- Buttons to flip its ends, lay it level or stand it upright.

## 0.1.0
- First version: LED Studio with WLED support, in the Home Assistant sidebar.
