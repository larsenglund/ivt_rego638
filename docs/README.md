# Controlling the IVT heat pump (Rego 638) from Home Assistant

Research summary, 2026-10-25. Detailed notes with per-claim sources:

| File | Covers |
|---|---|
| [protocol.md](protocol.md) | Serial protocol, full register map, what is writable, safety and timing |
| [hardware.md](hardware.md) | Service port, signal levels, the isolated ESP32 interface circuit, EL827 pin mapping |
| [home-assistant.md](home-assistant.md) | Existing projects, Husdata H66, architecture options, ESPHome APIs |
| [probe-2026-10-25.md](probe-2026-10-25.md) | Live readings from your Rego 638: registers, display, error log, write test |
| [manuals.md](manuals.md) | Which IVT model this is, links to the Rego 638 manuals, and what they say about settings, alarms and maintenance |

---

## TL;DR

1. **Control is possible.** You write *settings registers* with command `0x03`: heat curve, parallel offset, room setpoint, summer cut-off, and hot water target and hysteresis. No source documents an "operating mode" register (off / heat / hot water only).
2. **Your controller is a Rego 638, and it uses the standard Rego 637 register map.** A live probe on 2026-10-25 confirmed this: the outdoor sensor reads 8.9 °C at `0x020A`, the 637 address. The "Rego636+" note in the old ESPHome config was wrong, so that config read every sensor 2 registers off. All readings are in [probe-2026-10-25.md](probe-2026-10-25.md). A Rego 638 means the pump is an IVT Greenline Plus C (about 2004–2006) or Greenline C (about 2007–2010); the rating plate on the top panel says which ([manuals.md](manuals.md)).
3. **Your ESP and interface work, and the ESP now runs as a TCP bridge.** It is an ESP32-C3 at `esphome-geothermal.local`. Since 2026-10-25 it runs [esphome/esphome-geothermal-bridge.yaml](../esphome/esphome-geothermal-bridge.yaml): raw Rego bytes on TCP port 9265, open only to the HA host and the desktop. Home Assistant talks to the pump through it (item 4).
4. **Someone has already built the Home Assistant side.** [crnjan/regoheatpump-ha](https://github.com/crnjan/regoheatpump-ha) is a HACS integration by the author of the openHAB binding. It has separate Rego 637 and Rego 636 register tables (checked in the source); pick **Rego 637**. It exposes 22 settings as writable `number` entities. It talks to the pump over any serial URL, so `socket://esphome-geothermal.local:9265` works with your bridge.
5. **It's installed and working.** On 2026-10-25, v0.0.8 was installed through HACS and set up with `socket://esphome-geothermal.local:9265` and the Rego 637 profile. Its values match the probe.
   - **Enabled:** 33 entities, including writable numbers for heat curve, offset, hot water target and hysteresis, and summer disconnection.
   - **Disabled by default:** 24 more (curve points, room settings, lamps).
6. **The Arduino sketch in this repo can't work on the ESP32 as written.** The debug port and the heat-pump port are the same UART, so debug text gets sent into the heat pump. Its register addresses are right for your pump. Details are under [Your existing code](#your-existing-code).
7. **For the interface circuit,** an optocoupler plus a 74HC32 buffer is what works for others. The EL827 you linked is **not pin-compatible** with the ILD74 in the openHAB schematic.
8. **The hot-water alarms follow the 14-day hot-water peak**, and price control is feasible with the fine adjust and hot water target.

---

## How the heat pump talks

- Female DE-9 marked **"Service"**, on a small board on the Rego controller box. Pinout: 2 = RxD (into the Rego), 3 = TxD (out of the Rego), 4 = +5 V, 5 = GND. The line runs at 19200 8N1 with 5 V logic.
- The master always asks and the Rego answers. Exactly one request may be outstanding at a time.

| Frame | Format |
|---|---|
| Request (always 9 bytes) | `81 cmd A2 A1 A0 D2 D1 D0 XOR(bytes 2..7)` |
| Read reply (5 bytes) | `01 V2 V1 V0 XOR` |
| Write acknowledgement (1 byte) | `01` |
| Display line or error-log line (42 bytes) | `01`, 20 characters sent as nibble pairs, then `XOR` |

- Addresses and values are 16 bits split into 2 + 7 + 7 bits. Values are signed and in tenths, so 21.5 °C is `00 01 57` and -1.0 °C is `03 7F 76`.
- **Commands:**

  | Code | Command |
  |---|---|
  | `00` / `01` | Read / write front panel (LEDs, emulated key presses, wheel) |
  | `02` / `03` | Read / write system register |
  | `04` / `05` | Read / write timers |
  | `20` | Read display line 0–3 |
  | `40` / `42` | Last / previous error-log entry |
  | `7F` | Version. Always returns 600, even on a 637, so it can't tell the models apart. |

- **First-contact test:** send `81 7F 00 00 00 00 00 00 00` and expect `01 00 04 58 5C`.
- **Timing that works for others:** flush RX, wait about 80 ms between commands, allow a 2 s reply timeout, retry 3–5 times 200 ms apart. Poll every 30–60 s rather than continuously.

The full register map is in [protocol.md §3](protocol.md). It covers sensors, device states, computed control data, settings, operating hours, front-panel LEDs and the firmware version (sysreg `0x0041`). It lists both the 637 and the 636 column; your pump uses the 637 one.

---

## Register map for your pump

Your Rego 638 uses the standard 600–635/637 map. That's the same map as `REGO637.h`, the openHAB binding and crnjan's 637 profile. The [live probe](probe-2026-10-25.md) verified it:

- **Outdoor:** GT2 at `0x020A` reads 8.9 °C. The 636 address `0x020C` reads −48.3, the "not connected" value.
- **Device states** agree with the front-panel LEDs only on the 637 map.
- **Control data is unshifted.** GT1 on/off (`0x006F`/`0x0070`) sit symmetrically around GT1 target (`0x006E`).

The 636 map (sensors and devices +2, and control data +1 in crnjan's 636 profile) doesn't apply to your pump. The old ESPHome config probably used it because the rago600 tables label that column "Rego636-…", which reads as "636 and later".

GT4 forward, GT5 room and GT3x aren't fitted on your pump. Without a room sensor, the room setpoint has no effect.

---

## What "control" means on a Rego 6xx

### Writable settings (command `0x03`)

Your pump's current values are in [probe-2026-10-25.md](probe-2026-10-25.md). For example: heat curve 5.5, offset 0.0, summer disconnection 20.0 °C, hot water target 46.0 °C, hysteresis 6.0.

| Setting | Register | Range (firmware menu) | Confirmed on a 637? |
|---|---|---|---|
| Heat curve | `0x0000` | 0.0–10.0 | Yes, johellstrand's tool writes it |
| Heat curve fine adjust (parallel offset) | `0x0001` | −10.0…+10.0 °C | Yes, via openHAB and HA |
| Room setpoint (only with a GT5 room sensor) | `0x0021` | 10.0–30.0 °C | Yes, forum report |
| Room sensor influence | `0x0022` | 0–10 | Via openHAB and HA |
| Summer disconnection (heating off above this outdoor temperature) | `0x0024` | 10.0–30.0 °C | Yes, forum report |
| Hot water target | `0x002B` | 35.0–54.0 °C | Yes |
| Hot water hysteresis (the whole on/off band, centred on the target) | `0x002C` | 2.0–15.0 °C | Via openHAB and HA; read on your pump |
| Heat curve 2 / fine adjust 2 (mixing-valve circuit) | `0x0003` / `0x0004` | as above | Via openHAB and HA |

### Don't write these

- **"Adjust curve at X"** (`0x0008`–`0x001E`). On a 637 they don't match what the display shows ([protocol.md §3.5](protocol.md)).
- **Computed control data** (`0x006C`–`0x0074`). The controller recalculates these values itself.

### Things that need a workaround or more research

| Goal | Status |
|---|---|
| Operating mode | No register is known. Workarounds: summer disconnection at 10 °C gives hot water only; a hot water target of 35 °C stops hot water production; lower the curve or offset to reduce heating. |
| Extra hot water | Husdata's commercial gateway can do it. The 2010 Greenline C6–C9 manual has "Extra VV" (menu 2.1, 1–48 h with the electric heater), and sysreg `0x0029` (0–48 h, reads 0) matches that range: a strong candidate. Read it before and after starting extra hot water from the panel to confirm. |
| External block | Documented in the manual: the external input (menu 5.7) stops heat pump, add heat and/or hot water while shorted. Needs a relay or opto from the ESP; see [manuals.md](manuals.md#external-control-input). |
| Holiday mode, alarm reset | Husdata exposes these; the open register maps don't. Candidates are in [protocol.md §3.5–3.11](protocol.md). |
| Electric heater limit | Menu 5.2 (`0x006B`, 2 = 6 kW on this pump), installer level. Menus 4.2 and 4.3 block add heat and hot water in weekly time windows. |
| Front-panel emulation | Possible (keys `0x0009`–`0x000B`, wheel `0x0044`) but fragile: blind menu navigation, and a key can't be held down. Use it only as a last resort. |

### Safety rules for writes

- **The controller does not range-check writes.** This comes from a disassembly of v3.06 firmware. The bridge must whitelist registers and clamp values; [protocol.md §7](protocol.md) has a ready table.
- **Writes go to flash.** Husdata advises fewer than about 7000 writes per year, which is about 19 per day. The flash chip family is rated 100 000 to 1 000 000 erase cycles, and the firmware appears to journal writes, so the real limit is probably higher.
  - Write only when the value actually changes.
  - Debounce sliders.
  - Rate-limit writes per register.
  - This matters for electricity-price automations: an hourly offset change that rewrites every hour would exceed the budget.
- **Read back after each write**, about 1 s later.
- **A hot water target near the maximum** can trip the high-pressure alarm.

---

## Hardware interface (summary of [hardware.md](hardware.md))

- **The two signal directions behave differently.**
  - The Rego's **TxD is inverted** (idles low) and comes out through about 2.7 kΩ, so it can't drive an opto LED. Hence the 74HC32 buffer.
  - The Rego's **RxD has normal polarity.**
  - A standard opto stage (collector with pull-up) inverts the Rego→ESP signal back, so the ESP UART needs no inversion.
- **Isolate.** Everyone who has built one recommends optical isolation. Keep the Rego-side lead short (under 20 cm).
- **Power the ESP32 from its own USB supply.** Use the Rego's +5 V pin only for the 74HC32 and the opto output side, a few mA. Never back-feed the Rego's +5 V.
- **Recommended circuit:** the openHAB topology with the EL827.
  - **ESP→Rego:** GPIO17 → 470 Ω → EL827 LED 1–2. The transistor works as an emitter follower: pin 8 → 51 Ω → +5V_R, and pin 7 → Rego RxD with 1 kΩ to GND_R.
  - **Rego→ESP:** Rego TxD → 74HC32 buffer → 470 Ω → EL827 LED 3–4. Pin 6 → GPIO16 with 1 kΩ to 3V3, and pin 5 → GND_E.
  - The two grounds (GND_R and GND_E) must never be connected.
  - The full netlist and tuning steps are in [hardware.md §6](hardware.md).
- **EL827 vs ILD74:** the LED pins 3/4 and transistor pins 7/8 are swapped.
- **The EL827's CTR spread is wide** (50–600 %).
  - Measure your parts and tune R1 and R3.
  - Keep the pull-ups low, at 1 kΩ or less, so edges stay fast enough for the 52 µs bit time.
- **Proven alternative without the buffer:** 2× EL817C with dala318's values, already working on an ESP32 at GPIO16/17.

---

## Software architecture

| Option | Effort | Notes |
|---|---|---|
| **A. ESPHome bridge + crnjan HACS integration** (recommended start) | Hours | ESP runs `uart` + `uart_tcp` (plain TCP, `socket://esp:port`) or `serial_proxy` (experimental, over the native API). Protocol, retries and entities live in HA. 22 writable numbers out of the box (choose the Rego 637 profile). Your ESP already runs this bridge. The ESP firmware is generic and rarely needs touching. |
| **B. On-device ESPHome external component** | ½–1 day from [BlueAndi/IVTRego6xxControl](https://github.com/BlueAndi/IVTRego6xxControl), several days from scratch | Protocol on the ESP, native HA entities, and device-side write limits and rate limiting. Can add display text, error log, panel buttons and a `water_heater` entity. Your frame and checksum code ports almost 1:1. |
| C. Keep the Arduino sketch + MQTT discovery | Days | Rebuilds what ESPHome already provides (Wi-Fi/MQTT reconnect, OTA, discovery). Not recommended. |

Commercial alternative: the **Husdata H66** gateway (1 695 kr Wi-Fi, 2 295 kr Ethernet). It plugs in, supports HA MQTT discovery, and can do extra hot water, holiday mode and external block. That is more than the open register maps cover. Details are in [home-assistant.md §3](home-assistant.md).

### Known issues in crnjan's integration (v0.0.8)

- The room setpoint (`0x0021`) is capped at −10…+10, so it can't be set to a normal 20 °C. The coupling difference (`0x0002`, valid 2–15) gets the same −10…+10 limits. Home Assistant can't override a number entity's limits, so this needs a code fix. It is fixed on a branch of your fork, but the PR to crnjan hasn't been opened yet. On your pump it doesn't matter yet: without a GT5 room sensor the setpoint has no effect, and both entities are disabled by default.
- It polls each entity every 60 s with no shared coordinator. That's fine for this slow controller.
- The two add-heat hour counters have swapped names. "Add. heat in oper. - DHW" shows the radiator counter (`0x004C`, 2 576 h on your pump), and "- radiators" shows the hot water one (`0x004E`, 468 h). The register table is right; the names in `strings.json` and `translations/en.json` are swapped.
- The error text for code 9 said "cold transfer fluid **in** (GT11)" instead of "out". **Fixed locally on your installation** on 2026-10-25 in `custom_components/regoheatpump/translations/en.json` and `strings.json`, edited through the File editor add-on. The next HACS update of the integration will overwrite the local edit.


---

## Your existing code

There are three pieces. The bridge config runs on the ESP now. The old ESPHome config ran on it until 2026-10-25. The Arduino sketch is an earlier attempt.

### Bridge config (running now): [esphome/esphome-geothermal-bridge.yaml](../esphome/esphome-geothermal-bridge.yaml)

- **Flashed** over the air on 2026-10-25 with ESPHome 2026.10.0. It keeps the same device name, API key, OTA password and fallback hotspot, so either config can be flashed over the other.
- **Bridge:** the UART (GPIO21 TX, GPIO20 RX, 19200 baud) is exposed raw on TCP port 9265 through ESPHome's built-in `uart_tcp`. It accepts one client at a time. While Home Assistant is connected, the probe tool can't connect; disable the "Rego Heat Pump" entry in HA first.
- **Access:** only the hosts in `allowed_ips` may connect, because whoever connects can also write to the pump.
- **Sensor:** a `Rego bridge client connected` binary sensor shows when a client is attached.
- **Building:** build from PowerShell, not Git Bash. ESPHome's ESP-IDF installer refuses MSYS shells.
- **Probe tool:** [tools/probe_rego.py](../tools/probe_rego.py) reads registers through the bridge using read commands only: `python tools/probe_rego.py esphome-geothermal.local 9265`.

### Old ESPHome config: [esphome/esphome-geothermal.yaml](../esphome/esphome-geothermal.yaml)

- **Source:** the config the ESP ran before. Its keys and passwords are `!secret` entries; see [secrets.example.yaml](../esphome/secrets.example.yaml).
- **Board:** ESP32-C3 devkit. The Rego is on GPIO21 (TX) and GPIO20 (RX), the C3's UART0 pins. `logger: baud_rate: 0` keeps the log off them, so this config doesn't have the sketch's UART bug.
- **Component:** `github://dala318/esphome-rego600`. It is alpha: it reads with blocking delays, and its number writes are marked untested upstream. The source isn't pinned to a version, so each build pulls the latest commit.
- **Register map: wrong for your pump.** It uses the 636 addresses, so every sensor and device reading was 2 registers off. For example, its "Outdoor GT2" was the unfitted GT4 (−48.3), its "Radiator return GT1" was actually hot water, and its "Additional heat 6kW" was an unknown register that reads 1.
- **Control:** the two writable numbers are computed control data (GT1 target `0x006E`, add-heat % `0x006C`). For real control, add numbers for the settings registers (`0x0000` heat curve, `0x0001` offset, `0x002B` hot water target and so on), using the ranges from [Writable settings](#writable-settings-command-0x03).
- **Logging:** `uart: debug:` and `log_all: true` log every frame. That's useful for bring-up and noisy afterwards.
- **Status:** the ESP ran this config (ESPHome 2024.10.0, built 2024-10-21) until 2026-10-25, when it was replaced by the bridge config. It was never added to Home Assistant. Fix the addresses before flashing it again.

### Arduino sketch: [ESP/rego638](../ESP/rego638)

- **Bug: shared UART.** `main.cpp:6` creates `HardwareSerial MySerial(1)` for the heat pump. `REGO637.h:22` defines `DEBUG_SERIAL` as `Serial1`, which is also `HardwareSerial(1)`. After `Heatpump.start()` moves UART1 to GPIO16/17 at 19200, every debug print goes into the heat pump. That includes `"Flushing RX"`, which is sent right before each request frame.
  - **Fix:** use `Serial` (USB) for debug and `HardwareSerial(2)` for the Rego. On an esp32dev board, UART2's default pins are GPIO16/17 anyway.
  - The ESP8266 build didn't have this problem because there `Serial1` is a separate TX-only debug port.
- **The register addresses are correct for your pump** (637 map, confirmed by the probe). They match the openHAB binding, crnjan's 637 table and johellstrand's 637 tool. Framing, checksum and sign handling are correct too.
- **Missing pieces:**
  - The write path: command `0x03` with a 1-byte ack, then a read-back.
  - Operating hours, as **unsigned** values (`0x0048`–`0x004E`).
  - Front-panel LEDs.
  - Firmware version (sysreg `0x0041`).
  - Error log (the 42-byte replies).

---

## Suggested next steps


1. **Before winter, service the heat-carrier circuit:** clean both particle filters, bleed air and check the P2 pump, following [manuals.md](manuals.md#maintenance). Then watch GT8 and the error log at the next 14-day hot-water peak.
2. **Open the upstream PR** with the fixes on your fork. Update through HACS once crnjan releases them.
3. **Test persistence once:** change a setting, power-cycle the pump at a convenient time, and read it back.
4. **Later, optionally:**
   - Confirm the exact model on the rating plate (top panel) or in service menu 5.12.
   - Enable the lamp entities in HA if you want them; leave the room-sensor ones off, since there's no GT5.
   - Investigate `0x0029` (extra hot water) and the external-control input.
   - Move to an on-device component (option B).

## Open questions

- What are the unknown registers the probe found? `0x0202` reads 1, `0x0214` mirrors GT3, `0x0071`/`0x0072` look like a second on/off pair, and the odd registers between the hour counters hold small numbers.
- Are the six code-16 alarms ("GT8 heat-transfer fluid out max" in openHAB's list, April–August 2026) caused by the 14-day hot-water peak? Most of them are exactly 14 days apart.
- Which flash chip is on the board, and does the firmware really journal writes? That decides the real write limit.
- Do command `0x03` writes survive a power cycle? Very likely, because the firmware journals them to flash, but it is untested.
- Is `0x0029` the "extra hot water" register? Are `0x003C` / `0x01FB` the external-control function and state?
- Probably answered: `0x0022` (room influence) holds a plain integer. It reads 5, the manual's factory value for menu 1.11, so openHAB's and crnjan's ×0.1 scaling shows 0.5 where the panel shows 5.
- What do `0x002E` (65.0), `0x0028`, `0x002F` and `0x0030` hold? The manual rules out `0x002E` as the peak temperature.

## Key sources

- rago600 (the original protocol reverse engineering): http://rago600.sourceforge.net/
- openHAB binding: https://www.openhab.org/addons/bindings/regoheatpump/ and its [source](https://github.com/openhab/openhab-addons/tree/main/bundles/org.openhab.binding.regoheatpump)
- crnjan HA integration: https://github.com/crnjan/regoheatpump-ha
- BlueAndi ESPHome component: https://github.com/BlueAndi/IVTRego6xxControl
- manicken firmware reverse engineering: https://github.com/manicken/rego600_reverseEngineer
- dala318 ESPHome component (ESP32 opto values): https://github.com/dala318/esphome-rego600
- Husdata Rego 600/637 variable list: https://online.husdata.se/h-docs/C00.pdf
- openHAB community thread: https://community.openhab.org/t/new-binding-rego-6xx-based-heat-pumps/17219
- varmepumpsforum thread: https://www.varmepumpsforum.com/vpforum/index.php?topic=20261.0
- ESPHome `uart_tcp`: https://esphome.io/components/uart_tcp/ and `serial_proxy`: https://esphome.io/components/serial_proxy/
- EL827 datasheet: https://www.mouser.se/datasheet/2/143/EVER_S_A0000095164_1-2548621.pdf
