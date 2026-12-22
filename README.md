# ivt_rego638
Read registers from IVT Rego638 and send via MQTT &amp; Wifi to Homeassistant

# Research
See [docs/README.md](docs/README.md) for how the Rego 6xx protocol, the service-port hardware and the Home Assistant options work, including what can be controlled. The pump is a Rego 638 and uses the standard Rego 637 register map ([probe results](docs/probe-2026-10-25.md)).

# ESPHome
The ESP connected to the heat pump runs [esphome/esphome-geothermal-bridge.yaml](esphome/esphome-geothermal-bridge.yaml), a raw TCP bridge to the Rego on port 9265. Home Assistant reads and controls the pump through it with [crnjan/regoheatpump-ha](https://github.com/crnjan/regoheatpump-ha) (`socket://esphome-geothermal.local:9265`, Rego 637 profile). [esphome/esphome-geothermal.yaml](esphome/esphome-geothermal.yaml) is the config it ran before. Copy [esphome/secrets.example.yaml](esphome/secrets.example.yaml) to `secrets.yaml` (git-ignored) before building. Build from PowerShell, not Git Bash.

[tools/probe_rego.py](tools/probe_rego.py) reads registers through the bridge (read commands only): `python tools/probe_rego.py esphome-geothermal.local 9265`.

# Todo
1. Build the openhab circuit with a logic gate to act as a buffer for the weak logic signal from the rego6xx.
2. Verify clean logic signal, then the code in this repo should work.
3. Add MQTT to send all sensor and device values to Home Assistant

# Links
* https://www.openhab.org/addons/bindings/regoheatpump/
* http://rago600.sourceforge.net/
* https://forum.arduino.cc/t/read-out-from-heatpump/404703/53
* https://varmepump.one/docs/h60-manual/home-assistant-integration/configuration-yaml-sample-config/
* https://github.com/johellstrand/rego637_v304/blob/master/rego_funcs.h
* https://www.varmepumpsforum.com/vpforum/index.php?topic=20261.120
* https://community.openhab.org/t/new-binding-rego-6xx-based-heat-pumps/17219
* https://github.com/crnjan/rego-simulator
* https://www.mouser.se/datasheet/2/143/EVER_S_A0000095164_1-2548621.pdf
