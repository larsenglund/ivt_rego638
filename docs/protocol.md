# Rego 6xx (Rego 637) service-port protocol and register map: research notes

Compiled 2026-10-25 for an ESP32 to Home Assistant bridge on an IVT heat pump with a Rego 637.
Scope: command set, register map (especially writable registers), how others do "control", safety, and a spot-check of the existing `REGO637.h`.

> Part of the research set in [README.md](README.md). Written by research agents; "my" / "I" below means an inference made during this research, not something a source states.

## 0. Sources and confidence legend

Tags used in the tables:

| Tag | Source | What it is | Confidence |
|---|---|---|---|
| **R6** | http://rago600.sourceforge.net/ (also .io, same file), plus FAQ.html | The original reverse-engineering notes by Jindřich Fučík (Rego 636, Greenline C6+). Licence: "postcardware", attribution and link required if you copy parts. | Docs. Several items are marked "?" by the author. |
| **OH** | openhab-addons `bundles/org.openhab.binding.regoheatpump` (main branch): `CommandFactory`, `ValueConverter`, `Checksum`, `RegoRegisterMapper`, `*ResponseParser`, `Rego6xxHeatPumpHandler`, `thing-types.xml`, `README.md` | The openHAB binding by Boris Krivonog (crnjan). He developed it on a **Greenline 11e with a Rego 637**. | Source code. Writes were tested by forum users on Rego 637 (see FO). |
| **HA** | https://github.com/crnjan/regoheatpump-ha (`rego600/…`, `repositories/rego637.py`, `rego636.py`, `number.py`) | The same author's Home Assistant custom integration (2026). Has a selectable **rego637** / **rego636** register profile. | Source code. |
| **JH** | https://github.com/johellstrand/rego637_v304 (`rego_funcs.h/.c`, `rego.c`, `rego_modify_heatcurve.c`) | C tool for a Rego 637 v3.04 (Greenline). Reads registers and **writes the heat curve** (0x0000). | Source code. Contains bugs (noted below). |
| **SIM** | https://github.com/crnjan/rego-simulator (`RegoServer.cs`, `RegoMapper.cs`) | Simulator used to develop OH. | Source code. Its error-line encoding is not faithful (see 2.3). |
| **DK** | https://github.com/dankar/rego600 (ESPHome, Rego 600) | Reads/writes settings, **emulates front-panel buttons and the wheel**, reads the LCD. | Source code plus the author's notes. |
| **DG** | https://github.com/DewGew/rego6xx (`server/rego600.py`) | FastAPI server plus HA integration (2026). Settings writes and key presses. | Source code. |
| **MK** | https://github.com/manicken/rego600_reverseEngineer: `fullständingt protokoll v3.06.xlsx`, `menu structure from offset 0x1dfc.txt`, `uart_patch*.txt` | **Firmware reverse engineering** (Ghidra plus an 80C552 simulator) of Rego 600 firmware **v3.06**. Gives internal RAM addresses and handler disassembly. | Strong, but it covers one firmware build and not a 637. Part of the disassembly is the author's re-written (patched) handler. The menu-table decoding in section 3.6 is **my own** decoding of his dump. |
| **HD** | Husdata: variable list `https://online.husdata.se/h-docs/C00.pdf` ("IVT Rego 600 / 637 Controllers", 2026-01-14); energy-control guide `https://husdata.se/docs/h60-manual/energistyrning-guider/`; custom registers `https://husdata.se/docs/h60-manual/for-advanced-users/custom-registers/`; H1 manual 10.18 | A commercial interface vendor's documentation. It uses **Husdata's own abstract IDs**, which are not raw Rego addresses. | Vendor documentation. The raw mapping is mostly not published. |
| **FO** | https://community.openhab.org/t/new-binding-rego-6xx-based-heat-pumps/17219 (232 posts, read via `/raw/17219`); https://community.home-assistant.io/t/rego-6xx-based-heat-pumps/986807; https://forum.arduino.cc/t/read-out-from-heatpump/404703 | User reports. | **Hearsay** unless it is corroborated by code. |

---

## 1. Framing and encoding (summary of what you already do, plus the details)

* 19200 bps, 8N1, 5 V TTL on the DB9 service port: 2 = RxD (into the Rego), 3 = TxD, 4 = +5 V, 5 = GND [R6, OH]. The Rego's TxD is weak and inverted: R6 describes it as open-drain with a pull-up, while the reverse-engineered schematic shows a CD4049 inverter output behind 2.7 kΩ. Either way an opto LED needs a driver gate or transistor [R6, FO #12]. See [hardware.md](hardware.md).
* **Request, always 9 bytes:** `0x81, cmd, A2 A1 A0, D2 D1 D0, XOR(A2..D0)` [R6, OH, JH, DK, MK].
  * 16-bit value to 3 bytes: `b0 = (v >> 14) & 0x03`, `b1 = (v >> 7) & 0x7F`, `b2 = v & 0x7F` [OH `ValueConverter`].
  * Every payload byte is below 0x80. Only the header 0x81 has bit 7 set. In MK's receive ISR, a byte with bit 7 set starts a frame (and it must be 0x81, otherwise the receiver resets). Bytes with bit 7 clear are ignored until a start byte arrives. A desynchronised stream therefore re-syncs on the next 0x81 [MK `uart_patch_for_rx_irq.txt`, which is the author's rewrite of the ISR].
  * In the same rewrite, bytes that arrive while a received frame waits to be processed are discarded. So keep **one outstanding request at a time** and do not pipeline [MK, inferred].
* **Responses, always starting with 0x01** (the PC address):
  * Short, 5 bytes: `01, V2 V1 V0, XOR(V2,V1,V0)`. Value = `V2<<14 | V1<<7 | V0`, taken as a **signed 16-bit** number (two's complement) [OH, JH, DK].
  * Write ack, 1 byte: just `0x01`, with no checksum. This applies to cmd 0x01, 0x03, 0x05 and 0x07 [R6 "1char confirm", OH `WriteResponse` length 1, MK sheet: "write requests answer only 0x01, no payload, no crc", FO #228].
  * Long, 42 bytes: `01`, then 20 characters as 40 nibbles (high nibble first), then `XOR(bytes 1..40)` [R6, OH `AbstractLongResponseParser`, DK, MK].
* Negative values (sign-extend; the first byte is 0x03 for negatives):

| Physical | Raw int16 | 3 bytes |
|---|---|---|
| -1.0 °C | -10 = 0xFFF6 | `03 7F 76` |
| -48.3 °C ("sensor not installed") | -483 = 0xFE1D | `03 7C 1D` [R6 example] |
| 21.5 °C | 215 | `00 01 57` |
| wheel left (-1) | 0xFFFF | `03 7F 7F` [DK, DG]. R6's example uses `7F 7F 7F`, which also works. |

* **-483 (-48.3 °C) means "sensor not connected"** [HA `NumericTransformation`, FO #141 (hotWater = -483 on a pump with an external tank)]. Husdata: "uninstalled sensors show -49 degrees" [HD].
* Example frames (checksums computed):
  * `81 02 00 04 0A 00 00 00 0E`: read GT2 outdoor (0x020A)
  * `81 7F 00 00 00 00 00 00 00`: read version. The reply is `01 00 04 58 5C` = 600 [SIM, MK].
  * `81 03 00 00 2B 00 03 42 6A`: write hot-water target 45.0 °C (raw 450)
  * `81 03 00 00 01 03 7F 67 1A`: write heat-curve fine adjust -2.5 °C (raw -25)
  * `81 03 00 00 00 00 00 2D 2D`: write heat curve 4.5 (raw 45)
  * `81 03 00 00 24 00 01 20 05`: write summer disconnection 16.0 °C (raw 160)
  * `81 01 00 00 0A 00 00 01 0B`: press key 2 (middle, "Info")
  * `81 01 00 00 44 00 00 01 45` / `81 01 00 00 44 03 7F 7F 47`: wheel right / left
  * `81 20 00 00 00 00 00 00 00` … `81 20 00 00 03 00 00 00 03`: read LCD line 0 … 3
  * `81 40 00 00 00 00 00 00 00` / `81 42 …`: last / previous error-log line

---

## 2. Command set

"RAM base" is the internal XRAM address that the firmware uses (MK, firmware v3.06): `address = base + 2*index` (LCD: `base + 21*line`). R6's older firmware had every base exactly **0x59 higher** (09FF, 1345, 1B45, 1B61, 0AC7). So **register indexes are the stable interface** and absolute RAM addresses move between firmware versions [R6 vs MK].

| Cmd | Name | Request (addr / data) | Reply | RAM base (v3.06) [MK] | Notes |
|---|---|---|---|---|---|
| 0x00 | Read front panel | index / 0 | 5 bytes, int16 | 0x09A6 (R6: 09FF) | LEDs 0x0012–0x0016, plus keys, wheel, access level, backlight (3.8) [R6, OH, MK] |
| 0x01 | Write front panel | index / value | 1 byte `01` | 0x09A6 | Write 1 = "press" a key. Wheel: +1 right, -1 left [R6, DK, DG, MK] |
| 0x02 | Read system register | index (16-bit) / 0 | 5 bytes, int16 | 0x12EC (R6: 1345) | Sensors, device states, control data, settings, operating hours [all] |
| 0x03 | Write system register | index / value | 1 byte `01` | 0x12EC | **The handler calls a flash-journal routine before storing** (`SaveSettingTo29F040Journal`) [MK uart_patch]. This is how every known integration writes settings [OH, HA, JH, DK, DG]. |
| 0x04 | Read timer/counter register | index / 0 | 5 bytes | 0x1AEC (R6: 1B45) | Second timers (3.9). R6 lists hour counters here, but see 3.7. |
| 0x05 | Write timer/counter register | index / value | 1 byte | 0x1AEC | No known integration uses it. Plain RAM store [MK]. |
| 0x06 | Read "1B61"/menu registers | index / 0 | 5 bytes | 0x1B08 (R6: 1B61) | MK: display timeout and menu-state variables (3.9). Husdata's custom-register prefix "6 = MINTIMER" (minute timers) probably maps here [HD, inferred]. |
| 0x07 | Write "1B61"/menu registers | index / value | 1 byte | 0x1B08 | Plain RAM store [MK]. |
| 0x20 | Read display line | line 0..3 / 0 | 42 bytes (20 chars) | 0x0A6E (R6: 0AC7), 21 bytes per line | R6 lists only lines 0–3. DK passes the line number in the data field too, and it still works. |
| 0x40 | Read last error-log line | 0 / 0 | 42 bytes | – | Resets the log cursor to the newest entry [R6, MK] |
| 0x42 | Read previous error-log line | 0 / 0 | 42 bytes | – | Each call steps one entry older. The end of the log is error number 255 [R6, MK]. (SIM uses 0x41, which is wrong and unimplemented.) |
| 0x7F | Read "Rego version" | 0 / 0 | 5 bytes | – | **Constant 600 (0x0258) on every 6xx**, including 637 [R6, MK disassembly, OH checks `== 600`]. It cannot identify the model. JH's `0x75` is wrong. For the real firmware version read sysreg 0x0041 (3.10). |

R6's open question was whether the 1-byte key-press reply is the only form. All later code (OH, DK, DG) treats every write reply as exactly one `0x01`.

### 2.1 Long (42-byte) replies

* Byte 0 = 0x01. Bytes 1..40 hold 20 characters, each as `hi-nibble, lo-nibble` (e.g. `05 02 06 05` = "Re"). Byte 41 = XOR of bytes 1..40 [R6, OH `stringFromBytes`, DK, MK].
* Validation: OH checks `XOR(bytes[1..40]) == byte[41]`. DK checks `XOR(bytes[1..41]) == 0`. Both are equivalent.

### 2.2 Display text encoding (cmd 0x20)

* The text uses an LCD character set: R6 shows the standard HD44780 character ROM. DG maps `0xDF` to `°` and drops `0xFF`, which matches HD44780 ROM A00. DK assumes Latin-9 instead. The HD44780 reading is better supported. Swedish å/ä/ö may be ROM codes or custom CGRAM characters (MK simulates CGRAM). Not verified for the 637.
* DK warning (hearsay, Rego 600): after entering the **"Info" screen** from the default view, many reads time out until the menu is exited or times out. There is no known way to "hold" a button, which the higher menu levels require [DK README]. MK suggests the access level can be written directly instead (3.8, risky).

### 2.3 Error-log lines (cmd 0x40 / 0x42)

* Char 0 = error number as a binary byte (`hi<<4 | lo`, two nibbles). Chars 1..15 = ASCII `YYMMDD HH:MM:SS`. Chars 16..19 = four more numeric characters with unknown meaning. R6 example: `|22|090319 18:21:05|0|48|2|32|` [R6].
* End of log: error number **255**, and R6 says the "third number" becomes 150 [R6].
* OH/HA decode: `code = (b[1]<<4)|b[2]`, timestamp = string from byte 3, 15 chars. Year = `YY + 1000`, and +1000 again if below 1950, which gives 20YY [OH `ErrorLine`, HA `ErrorDecoder`].
* **Probable bug in OH and HA:** they test `buffer[1] == 0xFF` for "no error". On real hardware buffer[1] is a nibble (0x0F), so code 255 decodes as -1 (OH) or 255 (HA) instead of "none". SIM sends a raw 0xFF in byte 1, which is why it passed in testing. Test `code == 255` after combining the nibbles.
* **Bug in JH:** it uses only `response[2]`, the low nibble. Codes 20 and 22 show up as 4 and 6, which JH annotated as "Fasföljdsfel?" and "Högt värmebärardelta?". That annotation shows nibble packing really is used on a Rego 637.
* Error numbers (0-based, Greenline) [R6, OH]: 0 GT1 radiator return sensor, 1 GT2 outdoor, 2 GT3 hot water, 3 GT4 mixing valve, 4 GT5 room, 5 GT6 compressor, 6 GT8 heat-fluid out, 7 GT9 heat-fluid in, 8 GT10 cold-fluid in, 9 GT11 cold-fluid out, 10 compressor circuit switch (MB1), 11 electrical cassette, 12 HTF pump switch (MB2), 13 low-pressure switch (LP), 14 high-pressure switch (HP), 15 high return HP (GT9), 16 HTF out max (GT8), 17 HTF in under limit (GT10), 18 HTF out under limit (GT11), 19 compressor superheat (GT6), 20 wrong 3-phase order, 21 power failure, 22 high delta GT8/GT9. Husdata's own "BA91 alarm code" uses the same list **1-based** (1..23) [HD].

---

## 3. Register map

### 3.1 Which map applies to a Rego 637?

* **Rego 637 uses the "Rego 600–635" column of R6** (sensors 0x0209…, devices 0x01FD…), **not** R6's "Rego 636-…" column. Evidence:
  * OH was developed on a Rego 637 and maps GT1 to 521 = 0x0209 [OH, FO #1].
  * HA's `rego637.py` profile uses 0x0209.. / 0x01FD.. / 0x006D..0x0074 [HA].
  * JH (Rego 637 v3.04) uses 0x0209.. [JH].
  * The Arduino thread's Rego 637 code started with 0x020B (the 636 column) and was corrected to 0x0209 [FO Arduino].
  * Husdata treats "Rego 600 / 637" as one family [HD].
* **Rego 636 (at least 636MBK) differs.** It has sensors +2 (0x020B–0x0214) and devices +2 (0x01FF–0x0208) [R6 636 column, HA `rego636.py`, confirmed working by a 636MBK user in FO-HA #8–#12]. HA's 636 profile also shifts control data by +1 (0x006E–0x0075), which R6 does not. The FO-HA user said it "seems to be working perfectly", but the profile was AI-generated (hearsay). Settings 0x0000–0x002C and operating hours 0x0048–0x004E are the same in both profiles [HA].
* Rego 600, 601, 603, 634 and 635: R6 groups 600–635 together. The FAQ says any Rego 6xx with **software ≥ 2.24** (about 2002–2003 or later) talks this protocol. IVT Optima with Rego 603 is listed as working [R6 FAQ]. No 601/634/635-specific data was found.
* Practical check: read 0x020A and 0x020C. Whichever matches the outdoor temperature on the display tells you the map. Also read sysreg 0x0041 (firmware version, 3.10).
* **This repo's pump is a Rego 638 and uses the 600–635/637 map**, verified by a live probe ([probe-2026-10-25.md](probe-2026-10-25.md)). GT2 outdoor reads 8.9 °C at 0x020A and −48.3 at 0x020C. Device states match the LEDs only on this map. Control data is unshifted. So a Rego 638 belongs in the 637 column, even though R6's "Rego636-…" heading suggests otherwise.

### 3.2 Sensors (cmd 0x02, int16, ×0.1 °C, read-only)

| Addr (637/600–635) | Addr (636) | Name | Notes / sources |
|---|---|---|---|
| 0x0209 | 0x020B | GT1 radiator return | R6, OH (521), HA, JH, DK, MK, HD-H1 |
| 0x020A | 0x020C | GT2 outdoor | " |
| 0x020B | 0x020D | GT3 hot water (internal tank) | -483 when not fitted (external tank) [FO #141] |
| 0x020C | 0x020E | GT4 forward (mixing-valve circuit) | optional |
| 0x020D | 0x020F | GT5 room | optional |
| 0x020E | 0x0210 | GT6 compressor (hot gas) | |
| 0x020F | 0x0211 | GT8 heat fluid out | |
| 0x0210 | 0x0212 | GT9 heat fluid in | |
| 0x0211 | 0x0213 | GT10 cold fluid (brine) in | |
| 0x0212 | 0x0214 | GT11 cold fluid (brine) out | |
| 0x0213 | 0x0215 | GT3x external hot water | |
| (0x0214) | – | MK v3.06 status screen shows 0x0214 next to GT3 target 0x002B. Unknown on 637. | MK menu dump, unverified |

### 3.3 Device states (cmd 0x02, 0/1, read-only)

| Addr (637) | Addr (636) | Name | Sources |
|---|---|---|---|
| 0x01FB | ? | **External-control (EXT) input state** | MK only |
| 0x01FD | 0x01FF | P3 ground-loop / cold-fluid pump | R6, OH (509), HA, JH, DK, MK |
| 0x01FE | 0x0200 | Compressor | " |
| 0x01FF | 0x0201 | Add heat step 1 (3 kW; 5 kW on 14/16 kW models [DG]) | " |
| 0x0200 | 0x0202 | Add heat step 2 (6 kW; 10 kW on 14/16 kW) | " |
| 0x0203 | 0x0205 | P1 radiator pump | " |
| 0x0204 | 0x0206 | P2 heat-carrier pump | " |
| 0x0205 | 0x0207 | VXV three-way / switch valve (0 = heating, 1 = DHW [HD]) | " |
| 0x0206 | 0x0208 | Alarm | " |

### 3.4 Control data (cmd 0x02, ×0.1, calculated by the controller, treat as read-only)

| Addr | Name | Unit | Sources |
|---|---|---|---|
| 0x006B | Add heat: connected cassette power (menu range 0–3, service level) | – | R6, MK |
| 0x006C | Add heat power in % | ×0.1 % [OH, DK]. HA disabled it "until scaling confirmed". | R6, OH (108), HA, MK |
| 0x006D | GT4 target (forward/mixing-valve target) | 0.1 °C | R6, OH (109), HA, MK |
| 0x006E | GT1 target (radiator return target) | 0.1 °C | " (110) |
| 0x006F | GT1 on (start) value | 0.1 °C | " (111) |
| 0x0070 | GT1 off (stop) value | 0.1 °C | " (112) |
| 0x0073 | GT3 on (start) value | 0.1 °C | " (115) |
| 0x0074 | GT3 off (stop) value | 0.1 °C | " (116) |
| 0x0042 / 0x0043 | Add heat opening / closing time (menu 8.3.4 / 8.3.5) | min, 0–60 [MK menu] | R6, MK. These are settings, not computed values. Service level. |
| 0x0052 | Add heat activation time | min?, 1–300 [MK menu] | R6, MK. Service level. |

OH and HA mark all of these R. Writing a computed value is pointless because the controller recalculates it.

### 3.5 Settings (cmd 0x02 read / **0x03 write**). This is the "control" surface

Scale is ×0.1 unless noted. "Menu range" and "level" come from my decoding of the v3.06 menu table [MK] (raw min/max). Levels: **U1** = basic user (0x0F), **U2** = extended user (0x0E), **S** = service (0x0C), **F** = factory (0x08). The meaning of the mask is inferred from the access-level codes MK documents (0x01, 0x02, 0x04, 0x08).

| Addr | Name | Unit/scale | Menu range [MK] | Level | Writable per | Tested writes on 637 (FO) | Notes |
|---|---|---|---|---|---|---|---|
| 0x0000 | Heat curve | ×0.1, unitless | 0–100 raw → **0.0–10.0** | U1 | OH, HA, DK, DG, **JH (637)**; R6 lists it | JH writes it on 637 v3.04 | MK marks it "stored in flash". |
| 0x0001 | Heat curve fine adjust (parallel offset) | 0.1 °C | **-10.0…+10.0** | U1 | OH, HA, DK, DG | – | MK: stored in flash. Best "nudge" knob. |
| 0x0002 | Heat curve coupling difference | 0.1 °C | **2.0–15.0** | S | OH, HA, DK, DG | – | MK: stored in flash. DK uses 0–15, DG uses step 1. |
| 0x0003 | Heat curve 2 (mixing-valve circuit) | ×0.1 | 0.0–10.0 | U2 | OH, HA | – | Only with a shunt/GT4 circuit [FO #206] |
| 0x0004 | Heat curve 2 fine adjust | 0.1 °C | -10.0…+10.0 | U2 | OH, HA | – | |
| 0x0008, 0x000A … 0x001E (even) | "Adj. curve at -35, -30 … +20 °C out" | 0.1 °C? | (not in the menu table, see note) | – | OH, HA, DK, DG (from R6) | **Reported non-functional on 637** [FO #209] | The registers read about -1…+1 while the display shows absolute temperatures (e.g. 24.5 °C at 0 °C). Changing one on the display did not change the register, and vice versa. The menu table's curve-point items take absolute 10.0–108.0 °C per point and are not addressed by these indexes [MK]. Treat as **do not write**. |
| 0x0021 | Indoor (room) temperature setpoint | 0.1 °C | **10.0–30.0** | U1 | OH, HA, DK, DG | **Yes**, written OK on Rego 637 [FO #208, cgrill75] | Only matters with a room sensor (GT5) |
| 0x0022 | Curve influence by indoor temperature | see note | **0–10 integer** (display format = integer) | U2 | OH, HA, DK, DG | – | OH/HA/DK scale it ×0.1, which shows 0.0–1.0. MK's format byte says the display shows the raw integer (unverified). Write raw 0..10. |
| 0x0024 | **Summer disconnection** (above this outdoor temperature, only hot water is made) | 0.1 °C | **10.0–30.0** | U2 | OH, HA | **Yes** [FO #208] | Husdata's custom-register example "2024" (APPVAR #36, writable) [HD] confirms the index. |
| 0x002B | **Hot water target** (GT3 stop/target) | 0.1 °C | **35.0–54.0** | U2 | OH, HA, DK (R), DG (R) | crnjan changed it in a test build [FO #195] | Husdata warns "too high will trigger pressostat (HP) alarm" [HD "0208"]. |
| 0x002C | Hot water hysteresis | 0.1 °C | **2.0–15.0** | S | OH, HA | – | **Measured on this repo's Rego 638:** the whole on/off band, centred on the target. Target 46.0 and hysteresis 6.0 gave GT3 on/off 43.0 / 49.0 ([probe](probe-2026-10-25.md)), not "start = target − diff". |
| 0x003C | **EXT input function** (what the external-control input blocks) | enum 0–4 | list, max 4 | S | MK only | – | 0 = HP on, add heat on, DHW on (no block); 1 = all off; 2 = HP on, EL off, DHW off; 3 = HP on, EL off, DHW on; 4 = HP on, EL on, DHW off [MK]. Husdata: "service menu 5.7" [HD]. |
| 0x003D | Language | enum | list | S | MK | – | |

### 3.6 Further setting indexes found in the v3.06 menu table (unverified on 637, do not write until verified)

Raw min/max as stored in the firmware menu records. The unit is guessed from the record's unit byte: 06 = °C ×0.1, 02 = hours (operating-hour items use this code), 03 = minutes, 04 = seconds, 01 = days. The unit codes are **my inference**.

| Index | Menu | Raw range | Probable unit | Level | Guess at meaning |
|---|---|---|---|---|---|
| 0x0006 | heat | 300–700 | 30.0–70.0 °C | S | max return/forward limit? Reads 60.0 on this repo's Rego 638, matching the handbook's factory value for menu 1.9 ([manuals.md](manuals.md)). |
| 0x0007 | heat | 0–90 | 0.0–9.0 °C | S | ? |
| 0x0023 | heat | 0–30 | days? | U2 | holiday mode days? (Husdata: holiday mode "0–30 days") |
| 0x0077 | heat | 100–201 | 10.0–20.1 °C | U2 | holiday/reduced room temperature? |
| 0x0026 | heat | 300–500 | 30.0–50.0 °C | U1 | ? Reads 48.0, matching the factory value of menu 1.16. |
| 0x0027 | heat | 20–150 | 2.0–15.0 °C | U1 | ? Reads 5.0, matching the factory value of menu 1.17. |
| 0x0028 | heat | 5–60 | minutes | F | ? |
| **0x0029** | **hot-water menu, first item** | **0–48** | **hours** | **U1** | **Probably "Extra hot water" (hours).** The 2010 Greenline C6–C9 manual's "Extra VV" (menu 2.1) runs 1–48 h, which matches. Husdata exposes an "Extra warm water" setting in minutes (HD "7209") without giving the raw address. |
| 0x002A | hot water | 0–30 | days? | U2 | hot-water peak interval? The handbook's menu 2.2 sets the peak interval in days (factory off). This repo's pump reads raw 20 160, which is 14 days in minutes, so the unit may differ from the menu record. |
| 0x002D | hot water | 250–480 | 25.0–48.0 °C | S | ? |
| 0x002E | hot water | 500–700 | 50.0–70.0 °C | F | Not the peak temperature: the handbook says the peak adds 5 °C. Reads 65.0 on this repo's pump; meaning unknown. |
| 0x002F | hot water | 60–300 | minutes | F | peak max time? |
| 0x0030 | hot water | 5–120 | minutes | F | ? |
| 0x0032 | menu 4 | -200…200 | ±20.0 °C | U2 | ? |
| 0x0053, 0x0055, 0x0056, 0x0020, 0x0044, 0x0058 | menu 8 (add heat) | various | – | S/F | add-heat parameters |
| 0x0059–0x0062, 0x0083 | menu 9 | various | – | F | factory limits. **Never write these.** |

How to verify 0x0029 safely: read it with cmd 0x02, activate "Extra hot water" from the front panel, read again, then cancel from the front panel. Do the same for any other candidate.

### 3.7 Operating times and counters

| Addr | Cmd | Name | Unit | Sources | Notes |
|---|---|---|---|---|---|
| 0x0048 | 0x02 | HP (compressor) hours, radiator heating | h, **uint16** | OH (72), HA, MK menu 7 | Rego 637: equal to menu 7.1 [FO #194]. crnjan: 0x48 + 0x4A = 7.1 [FO #206]. |
| 0x004A | 0x02 | HP hours, DHW | h, uint16 | OH, HA, MK | |
| 0x004C | 0x02 | Add heat hours, radiators | h, uint16 | OH, HA, MK | |
| 0x004E | 0x02 | Add heat hours, DHW | h, uint16 | OH, HA, MK | |
| 0x0046 | 0x02 | probably compressor starts (menu 7, factory level) | count | MK (sysreg); R6 lists it as a timer (?) | FO-HA user reads 0x0046 = starts, cmd unclear |
| 0x0051 | 0x02 | menu-7 item, unknown | – | MK | |
| 0x0049 | 0x04 | "compressor run, minutes/6?" | – | R6 (?) | |

* **Decode the hour counters as unsigned.** HA had to fix negative values above 32767 h [FO-HA #7].
* R6 lists 0x0046–0x004A under *timer* registers (cmd 0x04). OH/HA (cmd 0x02) are the versions verified on 637. In MK v3.06, timer index 0x48 lands on the same RAM as sysreg 0x448 ("previous access level"), so R6's timer-table guess may not match current firmware.

### 3.8 Front panel (cmd 0x00 read / 0x01 write)

| Index | Name | Values | Sources |
|---|---|---|---|
| 0x0001–0x0007 | RTC second, minute, hour, day, month, weekday, year (RAM copy) | int | MK (v3.06 RAM 0x09A8–0x09B4 = front-panel base + 2·idx, my derivation). Read-only use; the real RTC chip is a DS1302. |
| 0x0008 | Power key | write 1 = press | R6, DK, BlueAndi. Husdata: writing 1 "switches on Rego from standby; you cannot switch it off" this way [HD custom reg "0008"]. |
| 0x0009 | Key 1 (left, "Temp") | write 1 | R6, DK, DG, MK |
| 0x000A | Key 2 (middle, "Info") | write 1 | " |
| 0x000B | Key 3 (right, "Menu") | write 1 | " |
| 0x0012 | LED 1 power | 0/1 | R6 ("?"), OH, HA, JH, MK |
| 0x0013 | LED 2 heat pump/compressor | 0/1 | " |
| 0x0014 | LED 3 additional heat | 0/1 | " |
| 0x0015 | LED 4 hot water | 0/1 | " |
| 0x0016 | LED 5 alarm | 0/1 | " |
| 0x0038 | Current menu access level: 0x01 user1, 0x02 user2, 0x04 service, 0x08 factory | int | MK only (risky) |
| 0x003B | LCD backlight on/off | 0/1 | MK only |
| 0x0044 | Rotary wheel | write +1 = right, -1 (0xFFFF) = left | R6, DK, DG, MK |

### 3.9 Timer registers (cmd 0x04/0x05) and 0x06/0x07 registers

| Cmd | Index | Name | Sources |
|---|---|---|---|
| 0x04 | 0x0000 | Add-heat timer (s) | R6, MK |
| 0x04 | 0x0002 | Pump start hold-off | R6, MK |
| 0x04 | 0x000E | Hot-water peak timer | R6, MK |
| 0x04 | 0x0024 | "?summer setting?" (R6 guess). Use sysreg 0x0024 instead. | R6 |
| 0x06 | 0x0028 | Display timeout (default 0x0708). MK: must be 0x708 before a service-menu access request. | MK |
| 0x06 | 0x0038 / 0x0039 | Menu state / which menu is shown (root 0x1EFC) | MK |

### 3.10 Misc system registers

| Addr | Name | Sources |
|---|---|---|
| 0x0041 | Firmware version, e.g. 3060 = v3.06 ("get / set temporary"). **Read only.** | MK |
| 0x0065–0x0069 | calibration data? (stored in flash). **Never write.** | MK |
| 0x0076 | on/off state (stored in flash) | MK |
| any index | Sysreg index × 2 + 0x12EC **wraps around the whole 64 KiB XRAM**, so cmd 0x02/0x03 can read or write *any* RAM (MK uses 0x7B5E… to reach front-panel RAM). | MK |

### 3.11 Husdata H66 variable list for "IVT Rego 600 / 637" (abstract IDs, not raw addresses) [HD C00.pdf]

These show which *functions* a commercial product exposes as writable on a 637:

| Husdata ID | Function | Probable raw equivalent |
|---|---|---|
| 0203 | Room temp setpoint | sysreg 0x0021 |
| 2204 | Room sensor influence | 0x0022 |
| 2205 | Heat curve | 0x0000 |
| 0207 | Heat curve parallel | 0x0001 |
| 0208 | Hot water stop temp ("too high → pressostat alarm") | 0x002B |
| 020B | Hot water difference | 0x002C |
| 020A | Summer mode temp | 0x0024 |
| **7209** | **Extra warm water (minutes)** | unknown; candidate 0x0029 (hours) or a minute timer |
| 1215 | Electric heater on/off (takes effect at next add-heat demand) | unknown |
| B21B | Electric heater max steps (1 = 3 kW, 2 = 6 kW, 4 = 9 kW) | unknown (0x006B?) |
| **1233** | **External control (block per menu 5.7), write-only, momentary** | unknown; MK's EXT input state is sysreg 0x01FB |
| 2210 | Holiday mode 0–30 days ("set 0 first to change") | unknown (0x0023?) |
| 12F2 | Alarm reset (pump off 10 s then on) | unknown |
| 0008 (custom) | Switch on from standby | front panel 0x0008 = 1 |

Husdata custom-register prefix for Rego 600: `0 = HW, 2 = APPVAR, 4 = SEKTIMER, 6 = MINTIMER`, followed by a hex variable number. Example: `2024` = summer disconnection, variable 36 [HD]. These line up with read commands 0x00 / 0x02 / 0x04 / 0x06 (inferred). The custom-register mechanism is therefore a usable recipe for raw access.

---

## 4. How others achieve "control"

1. **Writing system registers with cmd 0x03.** This is the main method in every implementation (OH, HA, JH, DK, DG). One write, one `0x01` ack, no separate "save" command. crnjan, asked about a save telegram [FO #225–228], said sending the write sets the register. MK shows the handler journals the write to flash.
   * **OH writable channels** (all in the `settings#` group; everything else is R): `hotWaterTarget` (0x2B, UI 35–54), `hotWaterTargetHysteresis` (0x2C, 2–15), `heatCurve` (0x00, 0–10), `heatCurveFineAdj` (0x01, -10..10), `heatCurve2` (0x03), `heatCurve2FineAdj` (0x04), `heatCurveCouplingDiff` (0x02), `indoorTempSetting` (0x21), `curveInflByInTemp` (0x22), 12× `adjCurveAtX` (0x08…0x1E), `summerDisconnection` (0x24, 10–30).
   * OH encoding: `raw = Math.round(value / scale)` (scale 0.1), then `createWriteToSystemRegisterCommand(addr, raw)`. The reply is ignored and there is no read-back. The UI min/max is advisory only.
   * The HA integration has the same set. Its `number.py` falls back to a default range of -10..10 for everything except HW target, hysteresis, heat curves and summer disconnection. That makes **indoorTempSetting unsettable above 10 °C** (bug) and coupling diff partly wrong.
2. **Emulating the front panel with cmd 0x01** (DK, DG, BlueAndi). Keys 0x0009–0x000B = 1, wheel 0x0044 = ±1, and cmd 0x20 to read the LCD and confirm where you are. It works, but it is a blind state machine: menu layout differs by firmware and access level, the Info-screen timeout bug applies, and there is no "hold". Use it only for things that have no register, and verify via the display text.
3. **Husdata's playbook for Rego 600/637** [HD energy-control guide]:
   * *Block heating, DHW or add heat:* set service menu 5.7 (EXT function = sysreg 0x003C [MK]). Then write their 1233 = 1. The block is immediate but momentary (it lapses after about 1–20 min depending on Rego version), so resend every ~5 min. It "does not wear flash". It cannot be read back, so H60 logs 3 retries.
   * *Reduce heating:* lower the heat curve or parallel offset (0x0000 / 0x0001), then restore it.
   * *Stop DHW production:* set the HW stop temp (0x002B) to 35 °C. *Extra DHW:* their "Extra warm water (minutes)" variable, or raise 0x002B.
   * *Stop add heat:* their 1215 (takes effect at the next demand), combined with 1233 for an immediate stop.
4. **Operating mode (off / heat / DHW only / auto):** **no "mode" register is documented for Rego 6xx** by any source. Options:
   * (a) Summer disconnection 0x0024 = 10.0 °C. This gives "DHW only" whenever outdoor > 10 °C. It is not a true mode.
   * (b) EXT emulation (Husdata 1233 or MK sysreg 0x01FB, unverified) with 0x003C chosen for "all off", "DHW off" etc.
   * (c) Power from standby via front panel 0x0008 = 1. Switching *off* this way does not work [HD].
5. **Force extra hot water:** confirmed only as a Husdata feature (raw address unpublished). The best raw candidate is sysreg **0x0029** (menu 2.1, 0–48 h, user level) [MK decode]. The fallback is navigating the menu with cmd 0x01 key presses while checking the LCD. The robust fallback is raising 0x002B temporarily, within 54 °C.

---

## 5. Safety and robustness notes

* **No range checking by the controller (assume).** MK's disassembly of the cmd 0x03 path is: journal to flash, then store 2 bytes at `0x12EC + 2·index`. There is no min/max check, and the index wraps over all RAM. Menu min/max is enforced only by the UI. Husdata: "a wrongly entered register can disturb heat pump operation". In your firmware, **whitelist the writable indexes and clamp to the menu ranges** in section 3.5.
* **Flash wear:** settings are written to the controller's flash. Husdata estimates "100–200 thousand" writes and recommends **fewer than about 7000 writes per year** (20-year life). MK shows cmd 0x03 calls `SaveSettingTo29F040Journal` (AM29F040 data flash). The Am29F040B is rated for at least 1 000 000 program/erase cycles per sector, older 29F040 parts typically 100 000, and a journal implies many writes per erase, so Husdata's figure is probably conservative (chip and journal format unverified. Writes via cmd 0x01/0x05/0x07, and the EXT trigger, are RAM-only. So: write only on change (read-compare-write), debounce HA sliders (e.g. apply after 5–10 s idle), and rate-limit per register (e.g. at most one write per 10–15 min and a daily cap). Never write in a control loop on every poll.
* **Persistence:** the flash journal suggests cmd 0x03 writes survive a power cycle. No source reports a test, so treat this as likely but unverified. The EXT trigger reverts by design.
* **Timing used by working implementations:**
  * OH: flush RX, **sleep 80 ms before every command** ("feeding commands too quickly might cause heat pump not to respond"), 2 s reply timeout, 5 retries at 200 ms, default poll 60 s (minimum 10 s).
  * HA: lock so only one request is in flight, flush (80 ms, or 1 s after reconnect), 2 s timeout, 3 retries at 200 ms.
  * DK: 500 ms timeout plus 500 ms hold-off after a timeout. Write, wait 1 s, read back.
  * DG: 50 ms after reads, 100 ms after writes.
  * Recommendation: one outstanding request, ≥ 80–100 ms idle gap, 500–2000 ms timeout, flush RX before TX, re-sync on 0x81. After a write, wait about 1 s and read the register back to confirm.
* **Interface quirks:** a loopback/echo test showed "4 unexpected bytes" (9 sent minus 5 received) in OH logs. If your opto circuit echoes TX, discard the echoed 9 bytes [FO #100–101]. Stray bytes on the line produce "Invalid header" errors, so flush before each request [FO].
* **No service-menu requirement for cmd 0x03:** OH/HA write user and service-level settings (e.g. 0x002C) without any login. Menu access levels apply only to the front-panel UI. MK shows the level lives in front-panel 0x0038, so writing it could unlock service menus. That is risky and untested; avoid it.
* **Negative values:** send the two's complement split into 2+7+7 bits (`03 7F 76` = -10). In C, mask with `& 0x03` for the first byte and use `int16_t` arithmetic. Use `lround(value*10)`, not `(int16_t)(value*10)`: DK truncates, so 21.7 can become 216.
* **High DHW targets** can trip the high-pressure pressostat (alarm 14) [HD]. Keep 0x002B ≤ 54.0 (menu max), and preferably lower.
* The "Adj. curve at X" registers 0x0008–0x001E do not match the displayed values on a 637 [FO #209]. Don't expose them as writable.
* Licence: R6 is "postcardware" and requires attribution and a link if you reuse parts of it.

---

## 6. Spot-check of your `REGO637.h` (read-only review)

All addresses match OH (developed on a 637), HA's `rego637` profile, JH (637) and R6's 600–635 column:

* Sensors 0x0209–0x0213 ✓. Devices 0x01FD, 0x01FE, 0x01FF, 0x0200, 0x0203–0x0206 ✓. Control data 0x006C–0x0070, 0x0073, 0x0074 ✓ (`REGO637_ADD_HEAT_PCT` 0x006C is ×0.1 %).
* Settings 0x0000–0x0004, 0x0008–0x001E (even), 0x0021, 0x0022, 0x0024, 0x002B, 0x002C ✓, identical to OH `RegoRegisterMapper`.
* Command bytes 0x00–0x05, 0x20, 0x40, 0x42, 0x7F ✓.
* Framing: TX checksum XOR of `_TxBuff[2..7]` ✓. RX checksum XOR of bytes 1..3 ✓. Decode `(b1&3)<<14 | b2<<7 | b3` into `int16_t` gives correct negatives ✓.
* Missing, worth adding:
  * Operating hours 0x0048, 0x004A, 0x004C, 0x004E (cmd 0x02, **unsigned**).
  * Front-panel LEDs 0x0012–0x0016 (cmd 0x00).
  * Firmware version, sysreg 0x0041.
  * Error log (cmd 0x40/0x42, 42-byte parser).
  * A write path: cmd 0x03 with a 1-byte ack, plus read-back.
* No mismatches found, and the live probe of this pump (a Rego 638) confirmed the 637 map (section 3.1).

---

## 7. Suggested write whitelist (for the ESP32 bridge)

| Entity | Index | Raw clamp | HA step |
|---|---|---|---|
| Heat curve | 0x0000 | 0…100 | 0.1 |
| Heat curve fine adjust | 0x0001 | -100…100 | 0.1 °C |
| Room setpoint (only with GT5) | 0x0021 | 100…300 | 0.1 °C |
| Room sensor influence | 0x0022 | 0…10 (raw integer) | 1 |
| Summer disconnection | 0x0024 | 100…300 | 0.1 °C |
| Hot water target | 0x002B | 350…540 (consider capping lower) | 0.1 °C |
| Hot water hysteresis | 0x002C | 20…150 | 0.1 °C |
| (optional) Heat curve 2 / fine adjust 2 | 0x0003 / 0x0004 | 0…100 / -100…100 | 0.1 |
| (optional) Coupling difference | 0x0002 | 20…150 | 0.1 °C |
| (experimental, verify first) Extra hot water | 0x0029 | 0…48 h | 1 |
| Buttons (cmd 0x01) | 0x0009/0x000A/0x000B = 1; 0x0044 = ±1 | – | – |

Pair each write with: compare to the last read value, skip if equal, apply the rate limit, send cmd 0x03, expect exactly `0x01`, wait about 1 s, read back, publish.

---

## 8. Bugs and discrepancies found in reference implementations

* **OH / HA:** the error-log "no error" check `buffer[1] == 0xFF` can never match real nibble-packed data. Check the combined code for 255 instead.
* **HA `number.py`:** default range -10..10 for unlisted writable settings, so the indoor setpoint (10–30) and coupling diff (2–15) get wrong limits.
* **OH/HA/DK:** `curveInflByInTemp` is scaled ×0.1, while the firmware menu stores and shows an integer 0–10 [MK]. This is probably a display mismatch only.
* **JH:** the error code reads only the low nibble. The heat-curve bounds check `>= 0 || <= 100` is always true. The version command is 0x75 instead of 0x7F.
* **DK:** float-to-int conversion truncates. Assumes the display is Latin-9.
* **SIM:** the error-line layout (raw byte at index 1, timestamp from index 2) differs from real hardware. Previous-error command is 0x41 instead of 0x42.
* **R6 vs OH:** R6's "Rego636-…" column says control data is unshifted. HA's 636 profile shifts it by +1. This matters only for 636.
* **R6 vs MK:** R6's timer table (0x0046–0x004A) vs sysreg hour counters. Use sysreg (verified on 637).

## 9. URLs

* http://rago600.sourceforge.net/ and http://rago600.sourceforge.net/FAQ.html
* https://www.openhab.org/addons/bindings/regoheatpump/
* https://github.com/openhab/openhab-addons/tree/main/bundles/org.openhab.binding.regoheatpump (files under `src/main/java/org/openhab/binding/regoheatpump/internal/rego6xx/` and `handler/Rego6xxHeatPumpHandler.java`, `src/main/resources/OH-INF/thing/thing-types.xml`)
* https://github.com/crnjan/regoheatpump-ha
* https://github.com/johellstrand/rego637_v304
* https://github.com/crnjan/rego-simulator
* https://github.com/dankar/rego600
* https://github.com/DewGew/rego6xx
* https://github.com/manicken/rego600_reverseEngineer
* https://online.husdata.se/h-docs/C00.pdf
* https://husdata.se/docs/h60-manual/energistyrning-guider/
* https://husdata.se/docs/h60-manual/for-advanced-users/custom-registers/
* https://husdata.se/wp-content/uploads/2015/11/H1-Manual-10.184.pdf
* https://community.openhab.org/t/new-binding-rego-6xx-based-heat-pumps/17219 (key posts: #1 Rego 637, #100–101 echo, #141 -483, #192–195 hours, #206 write support list, #208–209 637 write tests and adj-curve problem, #225–228 write ack)
* https://community.home-assistant.io/t/rego-6xx-based-heat-pumps/986807 (636MBK map, uint16 hours)
* https://forum.arduino.cc/t/read-out-from-heatpump/404703 (origin of the Blackfin `REGO637` class used in this repo)
