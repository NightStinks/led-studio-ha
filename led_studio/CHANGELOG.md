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
