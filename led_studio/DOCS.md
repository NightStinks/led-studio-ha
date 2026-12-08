# LED Studio

Opens in the sidebar. The first time, the Setup Wizard asks which lights to add:

- **Twinkly**: reads each set's own 3D map (map them in the Twinkly app first).
- **WLED**: choose a segment or LED output of a controller, and give its LEDs per metre (60 for most strips).
  Add each strip as its own scene, then place and bend it in the **Scene Builder** so it sits where it really is.
- **Hue** and **Govee** as in the upstream project.

Effects made for the whole scene in the Effect Wizard play across every scene at once, matched up in 3D.
The phone remote is at `http://<home-assistant>:8097/`.

Everything you set up is kept in the add-on's own storage and included in Home Assistant backups.

## Options

`find_in`: up to four home networks (each a /24, such as `192.168.4.0/24`) that the Setup Wizard searches
address by address. Use it when your lights are on a different /24 from Home Assistant. You can also type a
light's address straight into the wizard.
