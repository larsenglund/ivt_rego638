# IVT Rego 637 -> Home Assistant: prior art and architecture

Research date: 2026-10-25. GitHub numbers (stars, last commit) come from the GitHub API on that date.
"Last commit" means the newest commit on the default branch.

> Part of the research set in [README.md](README.md).

---

## TL;DR

* **There is now a mature-enough, Rego 637-first HA integration:**
  [crnjan/regoheatpump-ha](https://github.com/crnjan/regoheatpump-ha). It is a HACS custom integration
  written by Boris Krivonog, who also wrote the official openHAB `regoheatpump` binding (2016 onwards).
  Its default model is **Rego 637**, and a second user has confirmed it works on a 637.
  It reads 11 temperatures, 8 device states, 5 panel lamps, runtime counters and the last error.
  It **writes 22 settings**: heat curve, fine adjustment, the 12 curve break points, indoor setting,
  curve influence, hot water target and hysteresis, summer disconnection, heat curve 2 and its fine adjustment, and coupling difference.
  It connects through `serialx` URLs, so the serial port can be `/dev/ttyUSB0`, `socket://ip:port` (ser2net or
  any transparent bridge), or **`esphome://ip:6053/?port_name=...`**. That last one uses ESPHome's built-in `serial_proxy` component.
* Because of that, the **lowest-effort, full read/write path** is to reflash the existing ESP32 hardware with a
  ~30-line ESPHome YAML (`uart` + `api` + `serial_proxy`) and install that integration. No protocol code is needed on the ESP.
* If the protocol should live on the ESP instead (standalone, no HACS dependency, display and buttons, device-side
  limits), the best starting point is **[BlueAndi/IVTRego6xxControl](https://github.com/BlueAndi/IVTRego6xxControl)**.
  It is an actively maintained ESPHome external component, updated for ESPHome 2026.10.0 on 2026-10-23.
  Extend it, or use its structure as the template for your own component.
* Continuing the Arduino and MQTT-discovery sketch (option b) has the most work and the least payoff. It is not recommended.
* Husdata H66 (the H60's successor) costs **1 695 kr Wi-Fi / 2 295 kr Ethernet, cable included**. It is plug-and-play,
  works with HA MQTT discovery, and writes a few things the open register maps don't cover: extra hot water, holiday mode,
  electric heater limit, alarm reset and external control. It is the fair choice if you don't want to touch electronics.
  Here the hardware already exists.

**Important register-map caveat:** two address maps exist for Rego 6xx sensor and device registers.
In the "600-635" map, GT1 is 0x0209, GT2 0x020A and compressor 0x01FE. The "636" map shifts these by +2:
GT1 0x020B, compressor 0x0200.
**This repo's pump is a Rego 638 and uses the unshifted 637 map**, verified by a live probe ([probe-2026-10-25.md](probe-2026-10-25.md)). Choose the **Rego 637** profile in crnjan's integration. The rest of this caveat explains the two maps.
For the **Rego 637**, three sources agree on the **unshifted (0x0209) map**: crnjan's `rego637.py`,
openHAB's single `REGO600` mapper, and the user's own `REGO637.h` (from the 2021 sketch). Some
projects (henols, the rago600 "636-..." column) suggest otherwise. The version command (0x7F) returns 600 on every 6xx
model, so the model **cannot be auto-detected**. Check by reading GT2 (outdoor temperature) at both 0x020A and 0x020C and comparing with the display.
Settings (0x0000-0x002C) and operating hours (0x0048-0x004E) are the same in both maps. crnjan's 636 profile also shifts control data by +1.

---

## 1. Existing ESPHome solutions for Rego 6xx

| Project | Stars / last commit | Type | Rego version | R/W | Works on current ESPHome? | Verdict |
|---|---|---|---|---|---|---|
| [BlueAndi/IVTRego6xxControl](https://github.com/BlueAndi/IVTRego6xxControl) | 0 stars; created 2024-10; 57 commits; v1.6.0 2026-09-02; **last commit 2026-10-23** ("Updated to esphome 2026.10.0"); MIT | ESPHome **external component** (local path `src/ivt_rego6xx_ctrl`) plus a protocol library (`lib/Rego6xx`, pulled in through `esphome: includes:`) | Rego 600/601 (Junkers built by IVT). The config is generic, so you choose the cmd and address per entity. The README tables list both the 600-635 and 636+ maps | **R/W**: sensor, binary_sensor (LEDs), text_sensor (4 display rows), button (panel keys and wheel), number (control data 0x006C-0x0074 plus HW target 0x002B) | Yes (2026.10.0) | **Best ESPHome base.** Active, documented (PlantUML architecture, register tables), clean hub-and-child structure. Enables both `api:` and `mqtt:` plus web_server v3. Hardware is an Olimex ESP32-POE-ISO with MOD-RS232. It lacks numbers for the real *settings* (heat curve 0x0000, fine adj 0x0001, indoor 0x0021), but the generic number platform makes them a few lines of YAML each. |
| [dala318/esphome-rego600](https://github.com/dala318/esphome-rego600) | 4 stars, 3 forks; created 2023-05; last commit 2026-02-26 (contributor PR "Update to use new schema methods"). The author's own last work was 2025-04 | ESPHome external component (`github://dala318/esphome-rego600`). Hub plus child platforms: sensor, binary_sensor, number, button, switch. climate and text_sensor are disabled. Generic `rego_variable:` per entity, `value_factor` | "Rego600" (generic) | R plus *untested* W (the README says "number: # UNTESTED!", issue #9 is open) | Probably (schema methods updated 2026-02) | **Alpha.** The read path uses blocking `delay()` with retry loops. Issue #5 is a **Rego 638 user getting no or incorrect responses**, a timing problem. The pattern follows DSMR and the rego1000 component. Useful reference, not a base. |
| [dankar/rego600](https://github.com/dankar/rego600) | 6 stars; last commit 2023-04-13 | ESPHome YAML + `custom_component:` / `platform: custom` + `includes:` | **Rego 600 only** (author is explicit) | Mostly R (temps, states, targets as sensors, display rows). W only via panel buttons and the wheel | **No.** Custom components were removed in ESPHome 2025.2.0 | Abandoned. Useful knowledge: the display "Info screen" bug causes timeouts, and holding a button can't be emulated. |
| [henols/esphome-rego600](https://github.com/henols/esphome-rego600) | 2 stars; 2 commits, both 2022-08-30 | Single header + `custom_component`, ESP8266, tested on ESPHome 2022.3.0 | Claims Rego 600 but uses the **636-style addresses** (0x020B...) | R | **No** (custom components removed) | Abandoned. |
| [jagheterfredrik/esphome-rego1000](https://github.com/jagheterfredrik/esphome-rego1000) | 24 stars; last commit 2026-10-23 | External component, **CAN bus** | Rego 1000 only | R/W | Yes | Not applicable (different protocol), but a well-run sibling project. dala318 copied its external design. |
| [jeppenejsum/esphome-rego800](https://github.com/jeppenejsum/esphome-rego800) | 1 star; last commit 2026-10-11 | External component, CAN | Rego 800 | R/W | Yes | Not applicable. |

HA community forum: there is no dedicated ESPHome Rego 6xx thread. The relevant thread is
[Rego 6xx based heat pumps](https://community.home-assistant.io/t/rego-6xx-based-heat-pumps/986807)
(crnjan, 2026-02-16; see section 2). It includes a Rego 637 confirmation and the author's own move to ESPHome `serial_proxy` on 2026-05-18.

Other reference material:
* [rago600.sourceforge.io](https://rago600.sourceforge.io/): the original protocol notes. 9-byte request:
  `0x81, cmd, addr(3x7-bit), data(3x7-bit), XOR checksum`. 5-byte reply (42 bytes for display or error lines).
  Commands: 00/01 front panel R/W, 02/03 system register R/W, 04/05 timers, 20 display, 40/42 error log, 7F version.
  It covers wiring, optocoupler isolation (6N137 for the ESP-01 variant) and the two address columns.
* [manicken/rego600_reverseEngineer](https://github.com/manicken/rego600_reverseEngineer): active (2026-09). A browser-based
  80C552 simulator running the original Rego 600 firmware, with a disassembler. It is the most promising route to
  undocumented registers (for example the ones Husdata writes, see section 3).
* [openHAB RegoRegisterMapper.java](https://github.com/openhab/openhab-addons/blob/main/bundles/org.openhab.binding.regoheatpump/src/main/java/org/openhab/binding/regoheatpump/internal/rego6xx/RegoRegisterMapper.java): the canonical register list.

---

## 2. HA custom integrations and Python libraries (serial or TCP)

| Project | Stars / last commit | What | Rego | R/W | Notes |
|---|---|---|---|---|---|
| **[crnjan/regoheatpump-ha](https://github.com/crnjan/regoheatpump-ha)** | 2 stars; created 2026-02-03; v0.0.8 2026-05-05; last commit 2026-07-17; MIT | HACS custom integration `regoheatpump`, config flow, `iot_class: local_polling`. Pure-Python protocol package inside (`rego600/`: decoders, register repositories, checksum). Unit tests plus hassfest and HACS validation CI | Model select: **Rego 637 (default)** or Rego 636/636MBK (added 2026-04-23) | **R/W**: 22 writable `number` entities (settings group). Temps and hours as `sensor`, device and lamp states as `binary_sensor`, last error as a sensor with a timestamp attribute | Transport is `serialx` (`requirements: serialx>=1.4.1`), so the URL can be `/dev/tty...`, `socket://host:port` or `esphome://host:6053/?port_name=<name>[&key=<api key>]`. All requests are serialized by an asyncio lock. Each request has a 2 s timeout and 3 retries, with reconnect and buffer flush. Each entity polls every **60 s** (no coordinator, `PARALLEL_UPDATES=1`). Number ranges are hard-coded: HW target 35-54, hysteresis 2-15, heat curve 0-10, summer 10-30. **Everything else defaults to -10..+10, including `indoor_temp_setting` (0x0021).** Verified in `number.py` (v0.0.8). The register holds an absolute setpoint with a 10-30 °C menu range (see [protocol.md](protocol.md) §3.5), so the integration cannot set it above 10 °C. That needs a local patch or an upstream PR. It only matters with a room sensor (GT5). Many entities are disabled by default. Confirmed on a Rego 637 with ser2net on a Pi (user chriswein, 2026-02-21) and on a 636MBK. The author runs it on ESPHome serial_proxy ("works nicely", 2026-05-18). |
| [DewGew/Rego600](https://github.com/DewGew/Rego600) | 0 stars; created 2026-01; last commit 2026-05-28 | Python MQTT bridge (systemd on a Pi) with **HA MQTT discovery** | Rego 600/635 | R/W (settings, display, keys, wheel). Estimated power and energy | Needs a local serial port on the Pi. Young. |
| [DewGew/rego6xx](https://github.com/DewGew/rego6xx) | 0 stars; created 2026-09-28; last commit 2026-09-29; GPL-3.0 | HACS integration that talks to the author's **FastAPI REST server** (in `server/`, Docker, port 8600), which owns the serial port | Rego 600 | R/W (numbers from `/api/v1/settings`, buttons) | Two-piece design. Very new. |
| [magapp/rego6xx](https://github.com/magapp/rego6xx) | 8 stars; last commit 2013-12 | Python CLI, read-only | 6xx | R | Abandoned. |
| [hlounent/rego](https://github.com/hlounent/rego) | 0 stars; last commit 2020-11 | C++ protocol library, `regoctl` CLI, `regod` D-Bus daemon | 600 | R/W | Abandoned. |
| [johellstrand/rego637_v304](https://github.com/johellstrand/rego637_v304) | 4 stars; last commit 2018-12 | C for Raspberry Pi over a Husdata USB-serial cable | **637** | R/W | Abandoned. Likely ancestor of the user's `REGO637.h` (same names and address set). |
| [BlueAndi/Rego6xxSrv](https://github.com/BlueAndi/Rego6xxSrv) | 0 stars; last commit 2024-03 | AVR-NET-IO REST server | 6xx | R/W | Superseded by IVTRego6xxControl. |
| [fuatsengul/ivt-heatpump-ha](https://github.com/fuatsengul/ivt-heatpump-ha) | 1 star; 2026-02 | IVT **cloud** (PoinTT/K30) integration, labelled "vibecoded" | Not Rego 6xx | | Not applicable. |

There is **no Rego integration in HA core**.

Relevant HA platform change: HA is moving integrations from pyserial to
[serialx](https://github.com/puddly/serialx) ([HA contributors blog 2026-04-27](https://contributors.home-assistant.io/blog/2026/04/27/pyserial-to-serialx/)),
which "will allow your integrations and libraries to take advantage of ESPHome serial proxies". crnjan's integration already uses it.

---

## 3. Husdata H60 / H66 (commercial alternative)

Note: the `varmepump.one/docs/h60-manual/...` URL in the brief failed DNS resolution on 2026-10-25. The same manual is served at
**https://husdata.se/docs/h60-manual/** (for example
[configuration.yaml sample](https://husdata.se/docs/h60-manual/home-assistant-integration/configuration-yaml-sample-config/)).

**What it is:** a small Wi-Fi (or Ethernet) gateway with a heat-pump-specific interface cable. Cable **00 = Rego 600/637**.
It plugs into the Rego service socket inside the front door and is powered from a separate 5 V USB supply.
The H60 is the previous generation. The shop now sells the **H66** and offers "H60 till H66 uppgradering" for 600 kr.
* [H66 WiFi Gateway](https://husdata.se/produkt/h66-wifi-gateway/): **1 695 kr**, cable included. The Ethernet version is **2 295 kr**.
  Modbus RTU accessory 600 kr. Husdata Online cloud is optional (subscription).
* Compatibility ([Rego 600 tips](https://husdata.se/docs/heat-pump-installation/installation-i-varmepump/rego-600-tips-and-tricks/)):
  Rego 600 v2.26 and later (the installation page says 2.24 or later), all Rego 637 and 638, but not Rego 612.
* Installation warning ([Rego 600 installation](https://husdata.se/docs/heat-pump-installation/installation-i-varmepump/rego-600-installation/)):
  when powering from a mains adapter, the purple 5 V wire to the interface card must be cut. Otherwise the Rego is back-fed
  and can raise a phase-sequence alarm at start-up. The same applies to a DIY ESP32: don't back-feed the Rego's 5 V pin.

**Home Assistant integration (MQTT)** ([setup](https://husdata.se/docs/h60-manual/home-assistant-integration/setup-home-assistant-for-h60/),
[MQTT spec](https://husdata.se/docs/h60-manual/home-assistant-integration/mqtt-specification/)):
* Connects as an MQTT client to Mosquitto. Settings: `MQTT_SRVR`, `MQTT_PORT`, `MQTT_USER`/`MQTT_PASS`,
  **`MQTT_SUBS=1`** (allow HA to change settings; 0 = read-only), `MQTT_PUBALL` (republish interval in minutes),
  **`MQTT_DISCOV`** (0 off, 1 HA auto-discovery, 2 persistent discovery). Discovery is the recommended method, and
  "nothing should be configured in configuration.yaml".
* Topics: state `<mac>/HP/<idx>` (for example `+/HP/0007`). Write: publish the value to `<mac>/HP/SET/<idx>`.
  Commands: `<mac>/HP/CMD` with `STATUS`, `GETALL`, `CFG k=v`, `RESET`, and `SCH...` for the scheduler (H66).
* The manual YAML sample on the page is for **Rego 1000** and uses `climate:` entities as setters (old pattern).
* **HTTP API** ([API integration](https://husdata.se/docs/h60-manual/api-integration/)): `API_ENABLED=1` read-only, `=2` write.
  `GET /api/alldata` (JSON, raw values x10), `/api/get?idx=0002`, `/api/set?idx=0203&val=220` (= 22.0 °C),
  `/api/status`, `/api/log`. `{"response":Ok}` is returned even for an invalid idx.
* Also available: **Modbus TCP server**, webhooks (IFTTT), Homey app, and on the H66 a scheduler and notifier.

**Rego 600/637 variables** (Husdata [C00.pdf](https://online.husdata.se/h-docs/C00.pdf), H66, 2026-01-14; Husdata IDs, not Rego addresses):
* Read: 0001-000B temperatures (radiator return/forward, heat carrier, brine in/out, outdoor, indoor, WW top/mid, hot gas),
  3104 add-heat %, 0107 heating setpoint, 0111 WW setpoint, 1A01-1A07 compressor, add-heat steps, pumps and valve,
  1A20 alarm, BA91 alarm code (table 1-23), 6C55-6C59 runtime hours.
* **Writable:** 0203 room temp setpoint (needs a room sensor), 2204 room sensor influence, **2205 heat curve**,
  **0207 parallel offset (fine adjust)**, **0208 WW stop temp**, 020B WW difference, **7209 extra hot water (minutes)**,
  1215 electric heater on/off, B21B electric heater max steps (3/6/9 kW), 1233 external control (write-only), 020A summer mode temp,
  2210 holiday mode (days), 12F2 alarm reset. Custom register 0008 is "switch on Rego" from standby.
* The open-source maps (openHAB, crnjan, BlueAndi) **do not cover** extra hot water, holiday, electric heater limit,
  external control or alarm reset. These may use undocumented registers, timer registers or panel emulation.

**Fair comparison vs DIY:**
| | Husdata H66 | DIY ESP32 |
|---|---|---|
| Cost | 1 695-2 295 kr | ~0 (hardware already exists) |
| Effort and risk | Plug-in cable, vendor-tested isolation and power, vendor support | Own level-shifting and isolation, own risk |
| HA integration | MQTT discovery, REST, Modbus TCP | Native ESPHome API, or HACS integration |
| Writable set | Heat curve, offset, room setpoint, WW stop and diff, **extra WW, holiday, el-heater limit, alarm reset, ext control** | 22 settings via crnjan (curve, 12 break points, indoor, WW target and hysteresis, summer...). No extra WW or holiday without reverse engineering |
| Flexibility | Closed firmware (has a "custom registers" feature) | Anything, any register, local only |
| Longevity | Commercial product line (H1 manual dates from 2015, then H60, now H66) | Depends on you and small open-source projects |

---

## 4. openHAB regoheatpump binding: TCP/IP mode

Docs: https://www.openhab.org/addons/bindings/regoheatpump/ ;
source: [openhab-addons/bundles/org.openhab.binding.regoheatpump](https://github.com/openhab/openhab-addons/tree/main/bundles/org.openhab.binding.regoheatpump)

* Thing types: `ipRego6xx` (`address`, `tcpPort` default **9265**, `refreshInterval` 60 s), `serialRego6xx`,
  plus `ipHusdata` and `serialHusdata` (Husdata H1-style, read-only).
* **Wire protocol in IP mode:** `IpRegoConnection.java` opens a **plain TCP client socket** (connect timeout 3 s,
  read timeout 2 s, keep-alive) and writes and reads **exactly the same bytes as on the serial line**. There is no RFC 2217,
  telnet negotiation, or extra framing. The docs call it "a transparent bridge between the serial interface of the heat pump and network".
  Line settings (19200 8N1) must be set on the bridge. The author used an ESP8266 with ESPEasy "Ser2Net" (P020); ser2net, esp-link and esp8266-bridge also work.
* Rego version check: the binding (and crnjan's integration) sends cmd 0x7F and requires the reply **600**.
  openHAB has only one register map (the unshifted "REGO600" map). Writable channels are the settings group only.
* **So yes: the ESP32 can just be a transparent bridge.** Options on the ESP32 today:
  * ESPHome **`uart_tcp`** (built in since **ESPHome 2026.10.0**, released 2026-10-21): `role: server`, `port: 9265`.
    One connection at a time; a new client is only accepted after the current one closes. It has no "kick old user" option,
    so a half-dead TCP session will likely block reconnects until it times out (an inference from the docs, not tested).
    Use `allowed_ips`. It comes with a `connected` binary_sensor and a `disconnects` sensor. Docs: https://esphome.io/components/uart_tcp/
  * ESPHome **`serial_proxy`** (built in since **ESPHome 2026.3.0**, marked *experimental*): exposes the UART over the
    *native API* (encrypted if `api: encryption` is set). The client (serialx) connects with
    `esphome://<ip>:6053/?port_name=<name>&key=<base64 api key>`. One subscriber per port. Writes are not flow-controlled,
    which is irrelevant for 9-byte frames. Docs: https://esphome.io/components/serial_proxy/
  * Legacy: [oxan/esphome-stream-server](https://github.com/oxan/esphome-stream-server) (320 stars, last commit 2026-03),
    ESPEasy P020, esp-link.
* **HA equivalent:** crnjan/regoheatpump-ha with `socket://<esp>:9265` (uart_tcp, stream_server or ser2net) or
  `esphome://...` (serial_proxy). Same author, same protocol code lineage as the openHAB binding.
  The precedent for this split design in HA core is the NIBE integration with [elupus/esphome-nibe](https://github.com/elupus/esphome-nibe) as a dumb gateway.

---

## 5. Architecture recommendation (DIY ESP32)

### Options compared

| | (a) ESPHome external component (C++) | (b) Arduino sketch + MQTT discovery | (c) ESP as serial bridge + HA integration |
|---|---|---|---|
| Effort | From scratch: 2-5 days for a robust hub (queue, timeouts, typed registers, number/select/water_heater). **Starting from BlueAndi: 0.5-1 day** (YAML: pins, Wi-Fi, add numbers for 0x0000/0x0001/0x0021/0x002B) | 3-5 days to match ESPHome robustness (Wi-Fi and MQTT reconnect, LWT and availability, discovery JSON per entity, command topics, OTA, config), plus ongoing maintenance | **1-3 hours**: ~30 lines of YAML plus the HACS install. No protocol code |
| Where the protocol lives | ESP (C++) | ESP (C++) | HA (Python, crnjan) |
| Robustness | Best: UART timing is handled locally, the device works standalone (web_server UI), entities go `unavailable` cleanly | Whatever you build | Good: retries, reconnect, 2 s timeouts. Each transaction is a Wi-Fi round trip. `serial_proxy` is experimental. Depends on one maintainer (with a 10-year openHAB track record) |
| OTA | ESPHome OTA / Device Builder | ArduinoOTA, DIY | ESPHome OTA, rarely needed (firmware is generic); integration updates via HACS |
| Control entities | Anything: number, select, water_heater, climate, button, with device-side min/max | MQTT `number`/`select`/`climate` via discovery JSON | The integration's 22 `number` entities as-is. Changing them means a PR or fork in Python |
| Extending registers | Recompile and OTA | Recompile and OTA | Edit the Python register repo (no ESP change) |
| Non-HA consumers | ESPHome MQTT can be enabled alongside the API (BlueAndi does both) | Native | HA only |

### Recommendation

1. **Start with (c), today.** Flash the ESP32 (existing level-shift and optocoupler wiring) with ESPHome:

   ```yaml
   esphome:
     name: rego637
   esp32:
     board: esp32dev
   logger:                 # logs stay on UART0 / USB; the Rego uses UART2 below
   api:
     encryption:
       key: !secret api_key
   ota:
     - platform: esphome
   wifi:
     ssid: !secret wifi_ssid
     password: !secret wifi_password
   uart:
     id: rego_uart
     tx_pin: GPIO17        # no inversion needed with the opto circuit in hardware.md §6:
                           # its output stage cancels the Rego's inverted TxD. Only a
                           # non-inverting path (digital isolator) needs rx_pin inverted: true.
     rx_pin: GPIO16
     baud_rate: 19200      # 8N1 is the default
   serial_proxy:
     - id: rego_proxy
       uart_id: rego_uart
       name: hp
       port_type: TTL
   # Alternative without the experimental component (ESPHome >= 2026.10.0):
   # uart_tcp:
   #   - uart_id: rego_uart
   #     role: server
   #     port: 9265
   #     allowed_ips: [192.168.1.10]   # the HA host
   ```
   Then in HA: HACS, then Custom repositories, add `https://github.com/crnjan/regoheatpump-ha`, then add the "Rego Heat Pump"
   integration with URL `esphome://<esp-ip>:6053/?port_name=hp&key=<api key>` (or `socket://<esp-ip>:9265`),
   model **Rego 637** (this pump's Rego 638 uses that map; see TL;DR). Check the address map (GT2 at 0x020A should match the display), enable the disabled
   entities you want, and **test writes on harmless settings first** (for example hot water hysteresis), confirming on the panel.
   The firmware is the same one you'd later need for (a), so nothing is lost.

2. **Move to (a) if or when** you want the logic on the device, display and buttons, device-side write limits,
   a `water_heater` entity, or independence from the HACS integration. Fork or extend
   [BlueAndi/IVTRego6xxControl](https://github.com/BlueAndi/IVTRego6xxControl) rather than starting from scratch
   (MIT, active, same protocol, generic cmd and address per entity). Writing your own is also reasonable. The user's
   `REGO637.cpp/.h` frame and checksum code ports almost 1:1 into a hub component.

3. **Skip (b).** You would re-implement what ESPHome or the HACS integration already provide.

### Control mapping (Rego 637, unshifted map; raw value = signed 16-bit, tenths unless noted)

This repo's pump (a Rego 638) uses these addresses as listed, verified by the live probe.

| HA entity | Register | Notes |
|---|---|---|
| `number` Heat curve | 0x0000 | 0-10 (crnjan), step 0.1. The main "how warm" knob |
| `number` Heat curve fine adjust (parallel offset) | 0x0001 | °C, roughly ±10. Best knob for price or occupancy automations |
| `number` Curve break points at +20..-35 °C | 0x001E, 0x001C ... 0x0008 (even addresses) | °C offsets |
| `number` Indoor temp setting | 0x0021 | Only meaningful with room sensor GT5. Range 10-30 °C; crnjan's integration caps it at ±10 (bug) |
| `number` Curve influenced by indoor temp | 0x0022 | Unitless |
| `number` Summer disconnection | 0x0024 | 10-30 °C |
| `number` / `water_heater` Hot water target | 0x002B | 35-54 °C (crnjan). ESPHome has a `water_heater` entity since 2026.1.0 (target 0x002B, current GT3 0x020B) |
| `number` Hot water hysteresis | 0x002C | 2-15 |
| `sensor` GT1-GT11, GT3X | 0x0209-0x0213 | Unconnected sensors read -48.3 °C. Map those to NaN or unavailable (dala318 issue #13) |
| `sensor` (read-only) GT1 target/on/off, GT3 on/off, GT4 target, add-heat % | 0x006C-0x0074 | *Computed* control data. BlueAndi exposes them as writable numbers, but writing them is probably overwritten by the controller. Keep them read-only |
| `binary_sensor` P3, compressor, 3 kW, 6 kW, P1, P2, VXV, alarm | 0x01FD-0x0206 | |
| `binary_sensor` panel LEDs | front panel 0x0012-0x0016 (cmd 0x00) | |
| `text_sensor` display rows 1-4 | cmd 0x20, 0x0000-0x0003 | latin-1 to UTF-8. Avoid while the "Info" menu is open (dankar) |
| `text_sensor`/`sensor` last error | cmd 0x40 | 42-byte reply |
| `sensor` operating hours | 0x0048, 0x004A, 0x004C, 0x004E | **unsigned** 16-bit |
| `button` panel keys and wheel | cmd 0x01, 0x0008-0x000B, 0x0044 | Optional and risky. Holding a key isn't possible |
| `climate` | (indoor setting 0x0021 + GT5) | Only if a room sensor is installed. Otherwise use plain numbers |
| `select` | none | No known enum-type writable registers in the open maps. Husdata's extra hot water, holiday and el-heater-limit registers are unknown |

Safety notes: crnjan polls every 60 s and only writes on user action. Write wear on the Rego's settings storage is
undocumented, so avoid automations that rewrite settings every few minutes. Isolate galvanically: the service port is
5 V TTL, the interface is next to 3-phase wiring, and rago600 recommends optocouplers. Do not back-feed the Rego's +5 V pin (DB9 pin 4).

### If you go (a): current ESPHome APIs (checked against esphome/esphome `dev`, ESPHome 2026.10)

* `custom_component:` and `platform: custom` are **gone since ESPHome 2025.2.0**
  ([blog](https://developers.esphome.io/blog/2025/02/19/about-the-removal-of-support-for-custom-components/)).
  Use **external components**:
  ```yaml
  external_components:
    - source: github://<you>/esphome-rego6xx@main   # or {type: git, url: ..., ref: ..., path: components}
      components: [rego6xx]
    # - source: {type: local, path: components}
  ```
* Hub (C++): `class Rego6xx : public PollingComponent, public uart::UARTDevice`. `update()` only *enqueues*
  reads for registered children. `loop()` runs a non-blocking state machine (send 9-byte frame, wait for 5 or 42 bytes
  using `available()`/`read_array()` and a `millis()` timeout of ~300-500 ms, XOR-check, dispatch, small inter-frame pause).
  Writes go to a priority queue, followed by a read-back. Never call `delay()` (dala318's weakness).
* Python hub: `CONFIG_SCHEMA = cv.Schema({...}).extend(cv.polling_component_schema("30s")).extend(uart.UART_DEVICE_SCHEMA)`;
  `FINAL_VALIDATE_SCHEMA = uart.final_validate_device_schema("rego6xx", baud_rate=19200, require_tx=True, require_rx=True, parity="NONE", stop_bits=1)`;
  `var = cg.new_Pvariable(config[CONF_ID]); await cg.register_component(var, config); await uart.register_uart_device(var, config)`.
* Child platforms (sub-packages `sensor/`, `binary_sensor/`, `number/`, `select/`, `water_heater/`...):
  * sensor: `sensor.sensor_schema(unit_of_measurement=..., accuracy_decimals=1, device_class=..., state_class=...)`, then `await sensor.new_sensor(config)`.
  * number: `number.number_schema(RegoNumber, ...)` and `await number.new_number(config, min_value=..., max_value=..., step=...)`
    (or `register_number(var, config, min_value=, max_value=, step=)`). C++: `class RegoNumber : public number::Number, public Component`,
    override `void control(float value)`: enqueue the write, then `publish_state(value)` after the ACK.
  * select: `select.select_schema(RegoSelect)` and `await select.new_select(config, options=[...])`. C++: override
    `void control(size_t index)` (preferred in current ESPHome) or `control(const std::string &)`.
  * water_heater: `water_heater.water_heater_schema(...)` and `new_water_heater(...)` (since 2026.1.0).
  * Link to the hub: `cv.GenerateID(CONF_REGO6XX_ID): cv.use_id(Rego6xx)`, `paren = await cg.get_variable(...)`,
    `cg.add(paren.register_number(var, address))`.

**Template components to copy structure from:**
1. **[esphome-econet/esphome-econet](https://github.com/esphome-econet/esphome-econet)** (373 stars, last commit 2026-10-11):
   a polled request/response UART protocol for Rheem water heaters and HVAC. Hub `Econet : Component, uart::UARTDevice` plus child
   platforms `sensor`, `binary_sensor`, `number`, `select`, `switch`, `climate`, `text_sensor`, each bound to a datapoint
   with per-entity request intervals. This is the closest structural match for a heat-pump or boiler protocol with control entities.
2. **[BlueAndi/IVTRego6xxControl](https://github.com/BlueAndi/IVTRego6xxControl)**: the same protocol, with child platforms
   sensor, binary_sensor, text_sensor, button and number, a state machine with an inter-request pause, and a simulator class.
3. ESPHome's built-in [modbus_controller](https://github.com/esphome/esphome/tree/dev/esphome/components/modbus_controller):
   the canonical polled-register hub with a command queue and number, select and switch children. Heavier, but a good reference for queueing and write-then-read-back.
4. [echavet/MitsubishiCN105ESPHome](https://github.com/echavet/MitsubishiCN105ESPHome) (1 151 stars, last commit 2026-10-21):
   a UART heat-pump protocol with climate, selects and sensors, if you want a climate-centric design.
