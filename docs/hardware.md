# IVT / Rego 637 (Rego 6xx) service port: how to wire an ESP32 to it

Research date: 2026-10-25. Each claim is tagged with where it comes from:

- **[DOC]**: published documentation, either the rago600 site (written by the original reverse engineer, "fulda", Jindřich Fučík), the openHAB binding docs and source code, or a manufacturer datasheet.
- **[RE]**: a community reverse-engineered schematic of the Rego600 CPU board (manicken84, 2026). It was drawn from the real board, but it is not an official IVT document.
- **[FORUM]**: forum posts and anecdotes.
- **[MY]**: an engineering inference or recommendation made during this research. Nobody in the sources reports having built it exactly this way.

> Part of the research set in [README.md](README.md).

Sources are listed at the end, with short keys like (S1) and (S2).

---

## 0. TL;DR

1. **Connector.** The port is a **female DE-9 (DB9)** marked "Service". It sits on a small green breakout PCB on the Rego controller box, so the interface needs a **male DE-9 plug**. Pinout: **2 = RxD (into the Rego), 3 = TxD (out of the Rego), 4 = +5 V, 5 = GND**. Leave the other pins unconnected. Sources: [DOC] S1, S2; [FORUM] photo in S4; [RE] S10.
2. **Polarity.** It is 19200 8N1 at 5 V CMOS levels, but the two directions are not the same:
   - **Rego TxD is inverted.** It idles low, because it is driven through a CD4049 inverter. **Rego RxD is normal polarity**: it idles high and goes straight to the MCU. Sources: [FORUM] fulda S7 #150, crnjan S3 #78/#81, PeteW S3 #92–#108; [RE] S10.
   - Every working circuit therefore puts exactly **one inversion in the Rego→host path** and none in the host→Rego path. The common-emitter optocoupler output provides that inversion "for free".
3. **Why the TX signal is "weak".** TxD is a 5 V CMOS output behind a **2.7 kΩ series resistor** and an SP720 ESD clamp [RE]. It drives a CMOS input perfectly well. It cannot drive an opto LED directly, though: it delivers only about 1.3 mA, which is too little for low-CTR optos such as the ILD74. That is why crnjan added a **74HC32 OR gate as a buffer** [FORUM S3 #12]. This is the circuit your README TODO refers to.
4. **Isolation.** Galvanic isolation is **strongly recommended** by everyone who built these: the original author, the openHAB author, and the Swedish forum regulars. The port has no protection worth relying on [DOC S2 FAQ].
5. **Power.** **Do not power the ESP32 from pin 4.** No current budget is published. Use a separate USB 5 V supply, and draw only the few mA needed for the Rego-side optocoupler and buffer from pin 4.
6. **The linked datasheet** is the **Everlight EL827**, a dual phototransistor photocoupler in DIP-8, CTR 50–600 %. It is a reasonable substitute for the ILD74 in the openHAB circuit, but **it is NOT pin-compatible with the ILD74**: both pins 3/4 and pins 7/8 are swapped. See §5.
7. **A proven ESP32 setup already exists.** dala318's ESPHome rego600 component uses an ESP32 on **GPIO16 (RX) / GPIO17 (TX)**, the same pins as your code, with two EL817C optos and the values in §3.3 (S12, S13). That setup is confirmed working [FORUM].
8. **Software bug that will break your test regardless of hardware** [MY, from reading your repo]. `DEBUG_SERIAL` is `Serial1` (UART1), and the Rego port is `HardwareSerial MySerial(1)`, which is the same UART1. `Rego637::start()` reconfigures UART1 to 19200 baud on GPIO16/17, so all of the debug text gets transmitted into the heat pump. That includes "Tx Bufferz…", "Flushing RX" (sent right before every command) and "RX GOT…". Fix: use `Serial` (UART0/USB) for debug and `HardwareSerial(2)` for the Rego.

---

## 1. Where the port is, and its pinout

**Location** [DOC S1, S2; FORUM S4; RE S10]
- On Rego 6xx units the service port is a DE-9 marked "Service", and it is always close to the controller.
- On a Rego 637 it is a **female DE-9 with jack-screw standoffs**, mounted on a small green PCB beside or on top of the aluminium controller box. The box is labelled "IVT Rego637E" in the Arduino-forum photo (S4, post #49). The same PCB carries the white sensor-terminal connectors.
- That breakout PCB connects to the CPU board through a ribbon cable. The reverse-engineered schematic calls it J27 "SIGNAL I/O", a 2×13 connector [RE S10].
- To reach it you normally remove the heat pump's front cover.
- Firmware note: the Rego 634 and Rego 637 use identical hardware; only the software differs [FORUM/RE, manicken, S7 #170].

**Pinout** (standard DE-9 numbering. Read the numbers moulded into the connector: one forum user lost days to mirrored numbering, S7 #101–#103)

| DE-9 pin | Function | Direction / notes |
|---|---|---|
| 2 | RxD | Into the Rego. Normal UART polarity (idles high). Inside: SP720 clamp, then 2.7 kΩ, then the 80C552 RXD pin [RE]. |
| 3 | TxD | Out of the Rego. **Inverted** (idles low). Inside: 80C552 TXD, then a CD4049 inverter, then 2.7 kΩ, then the SP720 clamp [RE]. |
| 4 | +5 V | The controller's logic rail [DOC]. No current rating is published. |
| 5 | GND | The controller's logic ground [DOC]. |
| 6 | (service ADC input) | Goes to a CD4051 analog mux. **Do not use.** [RE S10 breakout notes] |
| 7 | always LOW | A 4094 shift-register output. **Do not use.** [RE] |
| 1, 8, 9 | n/c | [RE] |

**Connector to buy:** a DE-9 **male** solder or IDC plug. Fulda's BOM lists both a male and a female D-sub: the male goes to the Rego, the female to the PC [DOC S2 FAQ].

**Serial format:** always 19200 bps, 8N1 [DOC S1, S2]. The Rego CPU runs from an 11.0592 MHz crystal, so 19200 baud is exact [RE].

**Firmware requirement:** the protocol only works on Rego firmware **v2.24 or later**. Hold the middle key for a few seconds to see the version, or read it from the label, where "xx-224-xxxxxx" means 2.24 [DOC S2 FAQ; FORUM S7 #78–#79].

---

## 2. Electrical characteristics: levels, inversion, "weakness", ground

### 2.1 Levels
- The rago600 site describes the port as 5 V "CMOS 4000 (TTL)" signals [DOC S1].
- **Rego TxD** swings 0 to 5 V, but with about 2.7 kΩ of source impedance [RE S10, schematic: R34 2k7 between U11 (4049) and the TxD net].
- **Rego RxD** is TTL-compatible. The 80C552's input-high threshold is about 0.2·VDD + 0.9 V, roughly 1.9 V at 5 V [DOC: 80C552 datasheet, linked in S7 #125]. Fulda said the same in 2021: the RxD pin works as **3.3 V logic** and TxD as 5 V logic, which means a 3.3 V output can drive Rego RxD [FORUM S7 #150].
  - One person reported that a Raspberry Pi powered from pin 4 could not get its TX recognised (S7 #128). That was more likely caused by the TX inversion and poor wiring than by the threshold [MY].

### 2.2 Inversion (the key gotcha)
- **TxD is inverted and RxD is not.** Evidence:
  - fulda, 2021: the interface "is not symmetric"; TxD is inverted, RxD is positive logic. With a direct (non-opto) connection you need inverters, such as gates from a 74HC00/74HC04, plus a 3.3/5 V level adaptation (S7 #150).
  - crnjan (openHAB) drew this explicitly: Rego Tx is inverted, Rego Rx is not (S3 #78, #81).
  - PeteW connected a Raspberry Pi through a non-inverting TXS0108E level shifter. He received hundreds of random bytes, because an idle-low line looks like an endless start bit. Adding a 74HC00 NAND as an inverter on Rego TxD fixed it (S3 #92–#108).
  - fulda rejected a CH340-based "isolated USB-TTL" adapter for the same reason: it does not invert TxD (S7 #160).
  - manicken: TX passes through a CD4049 hex inverter; RX is connected directly (S7 #163; schematic S10).
  - Håkke measured 0 V on pin 3 while the port was idle (S7 #47).
- **Practical consequence:**
  - With an optocoupler whose output is common-emitter with a pull-up, the opto stage inverts. So **opto + standard UART = correct**. No software inversion is needed. Every rago600, openHAB and Arduino circuit works this way.
  - With a **non-inverting** path (direct level shifter, TXS0108E, BOB-12009, a digital isolator), you must invert Rego→ESP. Either add a 74HC04/14 or 74HC00, or use `Serial2.setRxInvert(true)` on the ESP32 (see §7).
  - Do **not** use the `invert` argument of `begin()`. It inverts **both** RX and TX [DOC S16].

### 2.3 Why it is "weak"
- [RE] Rego TxD is a CMOS output with **2.7 kΩ in series**. Into an LED (about 1.2 V) plus 470 Ω you get roughly (5 − 1.2) / (2.7 k + 0.47 k) ≈ 1.2 mA.
- An ILD74 has a CTR of about 35 % (typical; the Vishay ordering table lists a 12.5 % CTR grade) [DOC S15]. That gives only about 0.4 mA of collector current, which cannot pull a 3.3 kΩ pull-up low. This is exactly what crnjan saw: "Tx pin does not produce enough current…to drive the diode within the optocoupler" (S3 #12). He fixed it with a 74HC32 between Tx and the LED, and noted that a transistor would also work.
- Fulda's diagnosis back in 2009 was an "open-drain output with a pull-up that cannot supply enough LED current". He fixed it with a transistor (Q1 BC337-40 with 1 kΩ to the base) in Fig. 1b, and later used a BC817 driving a 6N137 [DOC S1]. The mechanism is slightly different, but the conclusion is the same: **put a high-impedance buffer in front of the LED.**
- High-CTR optos (EL817C, 200–400 %) can be driven directly through about 100 Ω. annerborn's and dala318's working circuits do exactly that (S12, S13). The margin is thinner, though.

### 2.4 Ground reference and isolation
- Pin 5 is the controller's logic ground. Pins 4 and 5 are the Rego's own 5 V rail [DOC/RE].
- The 2010 FAQ says the interface has **no protection** against wrong wiring or voltages, and that experiments can destroy the Rego processor [DOC S2 FAQ]. manicken's schematic does show SP720 ESD clamps plus the 2.7 kΩ resistors [RE S10], but that does not make the port robust.
- **Everyone recommends optical isolation**:
  - fulda answered emphatically, in capitals, that the optical isolation cannot be skipped (S7 #154).
  - Håkke recommends galvanic separation to protect the sensitive Rego electronics (S7 #123, #127, #140).
  - hirter: the Rego ground (pin 5) must not be connected to the rest of the interface's ground (S7 #24, #30).
  - crnjan advised against tying the Raspberry Pi and Rego supplies together (S3 #109, #113).
- Non-isolated designs do exist: PeteW's Raspberry Pi with TXS0108E and 74HC00 on a common GND, and crnjan's sketch of it in S3 #113. They work, but they put the Rego at risk from ground loops, relay and compressor transients, and ESD or lightning (S7 #153).
- **Keep the Rego-side wiring very short.**
  - Fulda: the cable from the heat pump to the interface should be under about 20 cm, and the connector on the PCB already counts as about 5 cm (S7 #19, #21). The doc says under 50 cm [DOC S1].
  - srick had a 3 m cable and got pure noise until he shortened it (S7 #18–#21).
  - Long runs belong on the isolated host side: RS-232, Ethernet, or Wi-Fi.

---

## 3. Circuits people actually use successfully

### 3.1 rago600 (fulda): the original reference [DOC S1]
- **Fig. 0, generic** (`generic_com.gif`), using an ILD2/MCT6 dual opto:
  - **Rego→host:** Rego TxD → 470 Ω → LED → Rego GND. The phototransistor's collector is UART-RX with a 4.7 kΩ pull-up ("10k+ for MOS"); its emitter goes to UART-GND. This stage inverts.
  - **Host→Rego:** UART-TX → R4 → LED → UART-GND. R4 is 500 Ω–1 kΩ at 5 V, or 200–400 Ω at 3.3 V. The phototransistor is an emitter follower: collector → 51 Ω → Rego +5 V; emitter → Rego RxD, with 1 kΩ to Rego GND. This stage does not invert.
- **Fig. 1b, fixed**:
  - Rego→host: Rego TxD → 1 kΩ → BC337-40 base. The collector sinks the LED cathode; the LED anode goes to Rego +5 V through 470 Ω.
  - Host→Rego: the branch is turned around so the LED is off at idle (anode to VCC, cathode → 1 kΩ → UART-TX). The phototransistor pulls Rego RxD low against a 10 kΩ pull-up to Rego +5 V.
  - A MAX232 then converts to RS-232.
- **Fig. 6, the 2021 ESP-01 design** (`ivt_serial3_sch.gif`):
  - Rego side: BC817 transistor buffer + 1 kΩ, driving a **6N137** logic-gate opto (inverting, open-collector, 1 kΩ pull-up). The other direction is another 6N137 with a 1 kΩ pull-up to Rego 5 V.
  - Then a MAX232 → RS-232 over FTP cable → MAX232 → 1 kΩ/2 kΩ divider → ESP-01 (with an LF33 regulator on a USB 5 V supply).
  - Fulda switched to 6N137 because his first high-CTR optos were too slow.
  - His IVT_to_ESP01.ino uses plain `Serial.begin(19200)` with no inversion.
- **Tuning advice from fulda** (S7 #74, #150):
  - R1 and R4 depend on the opto's CTR. His values assume optos that need about 10 mA of forward current; modern optos (about 2 mA) need R1 470 Ω → 1 kΩ and R4 1 kΩ → 1.2–1.5 kΩ.
  - A wrong R1 gives replies with a wrong header byte. A wrong R4 gives no reply or the wrong length.
  - If you get too many zero bytes, lower R5 (the pull-up), for example to 4.7 kΩ.
  - The underlying problem is the 100–500 % CTR spread. Pick tighter-binned parts, for example "PC827-C … CTR 200–400 %".

### 3.2 openHAB (crnjan): "the openhab circuit" in your TODO [DOC S5 image; FORUM S3]
Schematic from the openHAB docs (`board.ddd77f8d.png`, the same as S3 #12). The ILD74 is used as two channels, U1.1 and U1.2.
- **ESP side power:** LD1117V33 regulator from a **separate** 5–12 V input, with C1 100 nF and C2 10 µF. RST and GPIO0 each have a 10 kΩ pull-up.
- **ESP TX → Rego RxD:** ESP TX (MTCK) → R1 330 Ω → U1.1 LED pin 1 (A); pin 2 (K) → ESP GND. Phototransistor pin 7 (C) → R5 51 Ω → Rego +5 V (DB9-4); pin 8 (E) → Rego RxD (DB9-2), with R7 1 kΩ to Rego GND. Emitter follower, non-inverting.
- **Rego TxD → ESP RX:** Rego TxD (DB9-3) → **74HC32** input 1; input 2 → Rego GND; so the gate is a non-inverting buffer. Its output (pin 3) → R6 470 Ω → U1.2 LED pin 4 (A); pin 3 (K) → Rego GND. Phototransistor pin 6 (C) → ESP RX (MTDO), with R2 3.3 kΩ to 3.3 V; pin 5 (E) → ESP GND. Common-emitter, inverting, which cancels the Rego's inversion.
- **Field changes:** on the final board crnjan changed **R7 (1 kΩ) and R2 (3.3 kΩ) to about 440 Ω** (S3 #150, #152). Lower pull-ups make the slow phototransistor edges sharper. The updated KiCad files were at a GitHub link that is now dead.
- **ESP8266-specific:** he used `Serial.swap()` to move UART0 to GPIO13/15. This avoids the ROM boot messages on GPIO1 and a GPIO1 strapping problem that the LED load caused (S3 #7, #12, #154; S6). Neither applies to an ESP32 on GPIO16/17.
- **Label caveat:** the schematic labels MTCK as "Tx" and MTDO as "Rx". `Serial.swap()` actually gives TX = GPIO15 (MTDO) and RX = GPIO13 (MTCK). Follow the function (TX → LED, RX ← phototransistor), not the pin names [MY].
- crnjan ran this setup for years at a 30–60 s refresh (S3 #117, #169).

### 3.3 Arduino forum / ESPHome: a proven ESP8266 and **ESP32** circuit [FORUM S12, S13]
annerborn first got this working on an Arduino Nano, then on an ESP8266 NodeMCU after "at least 25 resistor combinations". It uses two **EL817** single optos (S12 #1, #26). dala318 then used the same circuit with an **ESP32 on GPIO16 RX / GPIO17 TX** and EL817**C** parts, and got working readings (S13 issue #5, #1). atliant reproduced it.
- **Rego TxD (DB9-3)** → 102 Ω → EL817 #1 LED A (pin 1); K (pin 2) → Rego GND. Collector (pin 4) → ESP RX, with **3.0 kΩ** pull-up to 3.3 V; emitter (pin 3) → ESP GND. No buffer: this relies on the high CTR.
- **ESP TX** → **1.22 kΩ** → EL817 #2 LED A (pin 1); K (pin 2) → ESP GND. Collector (pin 4) → **51 Ω** → Rego +5 V (DB9-4); emitter (pin 3) → Rego RxD (DB9-2), with **1 kΩ** pull-down to Rego GND.
- **Lesson from the Nano version:**
  - With a 5 V Nano, the TX LED resistor gave: 300–470 Ω = not working, 1 kΩ = about 75 % success, 2 kΩ = fine, 4.7 kΩ = not working.
  - Too little LED current means the Rego RxD high level is too low. Too much means the phototransistor saturates and turns off too slowly at 19200 baud [MY interpretation].
  - At 3.3 V the right value moved to about 1.2 kΩ.
- **dala318's ESPHome settings that worked:** uart rx GPIO16 / tx GPIO17 at 19200; `read_delay: 20ms`, `retry_sleep: 50ms`, `retry_attempts: 10`.
- An earlier attempt with a SparkFun BOB-12009 bidirectional MOSFET level shifter (non-isolated, non-inverting) failed. dala318 saw a distorted echo of TX on RX (S13 #1, #5).

### 3.4 Swedish forum, varmepumpsforum topic 20261 [FORUM S7]
- Most builders used fulda's Fig. 1 with an MCT6 or ILD2 and a MAX232.
- hirter: MCT6, Elfa 75-363-60.
- Håkke: PC817/A817 single optos; he had to double R1 and R4.
- markwyllie: ILD2 plus a Papouch TTL-RS232 board plus a WiFly radio.
- sx3000: an MCT6 on an Arduino Mega protoshield. This is the same person who got Blackfin's Arduino code working in S4.
- Nobody there reports a working **direct** (non-isolated) ESP-to-Rego connection. dala318 asked about exactly that in 2023 (S7 #162) and then solved it with optos (S13).

---

## 4. Can the heat pump's +5 V power the ESP32?

- **Not documented.** No source gives a current rating for pin 4 [DOC S1, S2].
- **Evidence against using it:**
  - Håkke points out that the Rego is fed by two small PCB transformers with probably little reserve, and that the 80C552 needs at least 4.5 V (S7 #123, #125).
  - markwyllie: you cannot take power from the Rego beyond what the optocoupler needs (S7 #68).
  - Every working reference design powers the host side separately: fulda uses USB power with an LF33, crnjan an LD1117 from 5–12 V, annerborn and dala318 the board's USB.
  - Isolation is impossible if the ESP shares the Rego supply.
- **One anecdote:** jojomensan powered a Raspberry Pi B+ (about 250–330 mA) from pin 4. It booted and the Rego survived, but communication did not work (S7 #124, #128). Do not repeat this.
- **ESP32 demand** [MY, general knowledge]: about 100–250 mA average with Wi-Fi on, with short peaks above that.
- **Recommendation:**
  - Power the ESP32 from its **own 5 V USB supply**.
  - Take only the Rego-side interface current from pin 4. With the circuit below that is about 3–5 mA at idle and under about 15 mA peak while the Rego transmits.

---

## 5. The linked datasheet: Everlight EL827

The URL `mouser.se/datasheet/2/143/EVER_S_A0000095164_1-2548621.pdf` is **Everlight "8 PIN DIP PHOTOTRANSISTOR PHOTOCOUPLER – EL827 Series"**, document DPC-0000047 Rev 4 (2014-05-31), 13 pages [DOC S14]. It is a dual-channel phototransistor opto, equivalent to the Sharp PC827.

**Key specs:**

| Parameter | Value |
|---|---|
| Pinout | **1, 3 = anode; 2, 4 = cathode; 5, 7 = emitter; 6, 8 = collector** (LED 1–2 drives transistor 8/7; LED 3–4 drives transistor 6/5) |
| CTR | **50–600 %** at IF = 5 mA, VCE = 5 V (no ranks listed in this datasheet) |
| VF | 1.2 V typ / 1.4 V max at 20 mA |
| IF max | 60 mA |
| VCEO | 80 V |
| IC max | 50 mA |
| VCE(sat) | 0.1 V typ / 0.2 V max at IF = 20 mA, IC = 1 mA |
| tr / tf | **3 / 4 µs typ, 18 µs max**, at VCE = 2 V, IC = 2 mA, **RL = 100 Ω** |
| fc | 80 kHz typ |
| Isolation | 5000 Vrms (pins 1–4 shorted vs pins 5–8 shorted) |
| Operating temperature | −55 to +110 °C |

**Switching time grows steeply with load resistance.**
- Fig. 8 of the datasheet ("Switching Time vs Load Resistance") shows t_off reaching **roughly 100 µs at RL ≈ 1 kΩ** and several hundred µs at 10 kΩ and above, under the plot's test conditions with a hard-driven LED. These figures are read approximately from the plot.
- At 19200 baud a bit lasts 52 µs.
- This is why pull-ups must be low (crnjan went to 440 Ω) and why the LED should not be heavily overdriven. Over-saturation adds storage time.
- It also explains the "try 25 resistor combinations" experiences.

**How it fits:**
- The EL827 is the **two optocouplers in one package** for the openHAB circuit, replacing U1 (the ILD74).
- **It is NOT a drop-in replacement for the ILD74 footprint or pin numbers.** The ILD74 pinout is A1 K1 K2 A2 / E2 C2 C1 E1 [DOC S15]. Mapping:

| Function in the openHAB schematic | ILD74 pin | **EL827 pin** |
|---|---|---|
| ESP→Rego LED anode (from ESP TX via 330 Ω) | 1 | **1** |
| ESP→Rego LED cathode (ESP GND) | 2 | **2** |
| ESP→Rego transistor collector (51 Ω to Rego +5 V) | 7 | **8** |
| ESP→Rego transistor emitter (Rego RxD, 1 k pull-down) | 8 | **7** |
| Rego→ESP LED anode (from 74HC32 via 470 Ω) | 4 | **3** |
| Rego→ESP LED cathode (Rego GND) | 3 | **4** |
| Rego→ESP transistor collector (ESP RX + pull-up) | 6 | **6** |
| Rego→ESP transistor emitter (ESP GND) | 5 | **5** |

**Behaviour versus the ILD74:**
- The EL827's CTR is higher and much more spread (50–600 % against about 35 % typical).
- The 74HC32 buffer is still recommended. Without it, the bottom of the EL827 CTR range only just works.
- The higher CTR lets you use lower LED currents. Tune them as described in §6.

**Isolation caveat for any dual opto used bidirectionally** [MY]:
- In this circuit, pins 1–2 and 5–6 belong to the ESP domain and pins 3–4 and 7–8 to the Rego domain. Domains meet at adjacent pins 2|3 and 6|7, which are 2.54 mm apart.
- The 5 kV rating only applies between the pin 1–4 side and the pin 5–8 side.
- For SELV-to-SELV ground-loop and ESD isolation this is acceptable; the rago600 and openHAB designs both do it.
- For better separation, use two single optos (2× EL817C, as dala318 did).

---

## 6. Recommended ESP32 circuit (GPIO16 = RX2, GPIO17 = TX2)

This is the openHAB/crnjan topology (buffer + dual opto), with ESP32 and EL827 pin numbers and with the values that worked for crnjan and annerborn/dala318 [synthesis: MY, based on DOC/FORUM]. Every element of it has been used successfully by someone. The exact combination (EL827 + ESP32 + 74HC32) has not been reported.

### 6.1 Schematic (text)

```
REGO DOMAIN  (everything referenced to DB9 pin 5 = GND_R, powered from DB9 pin 4 = +5V_R)
=========================================================================================

 DB9-4 (+5V_R) ──┬──────────────┬────────────────────────────┐
                 │              │                            │
              C1 100nF     U2 74HC32 pin14 (VCC)           R5 51Ω
                 │              │                            │
 DB9-5 (GND_R) ──┴──────────────┴── U2 pin7 (GND)            └── EL827 pin 8 (C1)
                                                                  EL827 pin 7 (E1) ──┬──► DB9-2 (Rego RxD)
                                                                                     │
                                                                                  R4 1kΩ
                                                                                     │
                                                                                   GND_R

 DB9-3 (Rego TxD, idle LOW, 2k7 source) ──┬── U2 pin1 (1A)
                                          │
                                       R0 100kΩ (optional, defines input when unplugged)
                                          │
                                        GND_R ── U2 pin2 (1B)          (1A OR 0 = 1A → non-inverting buffer)
                                                 U2 pin3 (1Y) ── R1 470Ω ── EL827 pin 3 (A2)
                                        GND_R ───────────────────────────── EL827 pin 4 (K2)
            Tie unused 74HC32 inputs (pins 4,5,9,10,12,13) to GND_R; leave outputs 6,8,11 open.

ESP32 DOMAIN  (ESP32 dev board powered from its own USB 5 V; GND_E and 3V3 from the board)
=========================================================================================

 GPIO17 (UART2 TX) ── R3 470Ω ── EL827 pin 1 (A1)
 GND_E ──────────────────────── EL827 pin 2 (K1)

 3V3 ── R2 1kΩ ──┬── GPIO16 (UART2 RX)
                 └── EL827 pin 6 (C2)
 GND_E ──────────── EL827 pin 5 (E2)

 *** GND_R and GND_E must NOT be connected. ***
```

**How the signals behave:**
- **Rego→ESP:** Rego TxD idles low, so the gate output is low, LED2 is off, and GPIO16 is pulled up: the idle level is high, which is correct.
  - When the Rego sends a 0 bit, its inverted line goes high. LED2 turns on, and GPIO16 goes low. The bits are restored to normal polarity, so **no software inversion is needed.**
- **ESP→Rego:**
  - GPIO17 idles high, so LED1 is on, the emitter follower pulls Rego RxD high, and the Rego sees the correct idle level.
  - A 0 bit turns LED1 off, and R4 pulls RxD low.
  - While the ESP32 is unpowered or in reset, GPIO17 floats, so Rego RxD sits low (a "break" condition). The crnjan and annerborn designs have the same behaviour and ran for years.

### 6.2 Netlist (build list)

| Net | Connections |
|---|---|
| +5V_R | DB9-4, U2-14, C1, R5 (one end) |
| GND_R | DB9-5, U2-7, C1, U2-2, unused U2 inputs (4,5,9,10,12,13), R4 (one end), R0 (one end), EL827-4 |
| TXD_R | DB9-3, U2-1, R0 |
| BUF | U2-3 → R1 → EL827-3 |
| C1_R | R5 (other end) → EL827-8 |
| RXD_R | EL827-7, R4, DB9-2 |
| ESP TX | GPIO17 → R3 → EL827-1; EL827-2 → GND_E |
| ESP RX | GPIO16, EL827-6, R2 → 3V3; EL827-5 → GND_E |

### 6.3 Parts and value ranges

**Parts:**
- **U2:** 74HC32 (DIP-14). Any 5 V CMOS **non-inverting** buffer works instead: 74HC08 (inputs tied), 74HC125/126 (OE enabled), 74HC244, CD4050, or two cascaded 74HC14 gates. A 1 kΩ-base NPN, as in fulda's Fig. 1b, also works.
- **OC:** EL827, or ILD74/ILD2/MCT6 (rewire per §5), or 2× EL817C.
- **Connector:** DB9 male plug, wired with the shortest possible lead to the board (under 20 cm).

**Resistor and capacitor values:**

| Part | Starting value | Notes |
|---|---|---|
| R1 (Rego-side LED) | **470 Ω** (IF ≈ 7 mA) | crnjan's value. Sized for a minimum CTR around 50 %. With high-CTR parts, raise it to 1–2.2 kΩ to avoid saturation and slow edges. |
| R2 (ESP RX pull-up) | **1 kΩ** | crnjan's final value was 440 Ω; dala318 used 3 kΩ with EL817C. Do not go above about 3.3 kΩ (edges get too slow). |
| R3 (ESP-side LED) | **470 Ω** (IF ≈ 4.5 mA) | crnjan used 330 Ω with ILD74; dala318 used 1.22 kΩ with EL817C. For CTR above about 200 %, use 1–1.2 kΩ. |
| R4 (Rego RxD pull-down) | **1 kΩ** | All designs use this value. |
| R5 (collector resistor) | **51 Ω** | All designs use this value. Limits current if something shorts. |
| R0 | 100 kΩ | Optional. |
| C1 | 100 nF | Ceramic, at U2. |

### 6.4 Tuning and checks (do these before plugging into the heat pump)

1. **Know your CTR** [MY].
   - Drive one LED at IF ≈ 2 mA (3.3 V through 1 kΩ). Put the collector at 5 V, and the emitter to GND through 1 kΩ.
   - CTR ≈ (V_emitter / 1 kΩ) / IF. This holds while V_emitter is below about 4.5 V.
   - Then choose R1 and R3 so that **IC ≈ 2–3× the current the load needs**. The loads are 3.3 V/R2 and about 2.5 V/R4.
2. **Static levels** (multimeter, with a bench 5 V on the Rego side):
   - GPIO17 high → Rego RxD node at **2.5 V or more** (well above the 1.9 V VIH).
   - GPIO17 low → under 0.5 V.
   - Gate input tied to +5V_R → GPIO16 **under 0.4 V**. Gate input at GND → GPIO16 ≈ 3.3 V.
3. **Loopback test**, based on crnjan's echo test (S3 #98):
   - Power the Rego side from a bench 5 V supply and short the board's RXD_R node to its TXD_R node. Do this on your board, not at the heat pump.
   - The Rego-side path inverts, so call `Serial2.setRxInvert(true)` **for this test only**. You should read back exactly what you send.
4. **Edges** (scope or logic analyser):
   - At 19200 baud a bit is 52 µs. Both edges at GPIO16 and at Rego RxD should settle within about 5–10 µs.
   - If the "LED turns off" edge lags, the transistor is over-saturated: raise the LED resistor or lower the pull-up.
5. **First live test on the heat pump** (after verifying pin 3 idles near 0 V):
   - Send the version request `81 7F 00 00 00 00 00 00 00`.
   - The expected reply is `01 00 04 58 5C`, which decodes to 0x0258 = 600 (S3 #96; DOC S1 Tab. 1).

### 6.5 Alternatives
- **No buffer, high-CTR opto:** use the annerborn/dala318 values (§3.3) with 2× EL817C (CTR 200–400 %). This is proven on an ESP32 at GPIO16/17 [FORUM].
- **Faster isolation** [MY]:
  - A logic-output opto such as the 6N137 (fulda's 2021 choice) or the H11L1 removes the CTR and storage-time problem.
  - The 6N137 needs a 4.5–5.5 V supply on its output side. You can take that from the dev board's 5 V pin and pull the open-collector output up to 3.3 V.
  - A CMOS digital isolator (for example the ADuM1201 or ISO7721 class, one channel each way, 3.3 V on one side and 5 V on the other) is also very clean.
  - These are **non-inverting**: add `Serial2.setRxInvert(true)` or an inverter on Rego TxD.
  - Not tried with a Rego in any source I found; check the pinout and default-output state in the datasheet.

---

## 7. Common failure modes and what causes them

| Symptom | Likely cause and fix | Source |
|---|---|---|
| Continuous random bytes; "N unexpected bytes"; replies that change on every request | Rego TxD not inverted: a non-inverting level shifter or USB-TTL adapter is in the path. Add an inverter, use an opto common-emitter stage, or call `setRxInvert(true)`. | S3 #92–#108; S7 #160 |
| No reply at all | (a) Rego TxD cannot drive the opto LED: add a 74HC buffer or transistor (crnjan). (b) LED current on the TX side too low or too high (R4/R3 in the wrong range). (c) Pin numbering mirrored. (d) Interface parts unpowered (for example MAX232 pins 15/16). (e) Rego firmware older than 2.24. | S3 #12; S7 #74, #91–#103, #78; S12 |
| Own request echoed in the received data | A short between TX and RX somewhere: Rego pins 2/3, opto pins, or the level shifter. fulda colour-coded the echo in srick's dump. A distorted echo also appeared with a BOB-12009 MOSFET shifter. | S7 #93; S13 #5 |
| Correct payload but wrong first byte (00 or C0 instead of 01) | Opto LED resistor or pull-up mistuned, poor solder joints or cable, temperature drift: Håkke had 20–30 % header errors once the front cover was closed. Retune with margin, keep the board cool, re-solder. | S7 #57, #72, #74; S13 #5 |
| Garbage that depends on the cable | Rego-side cable too long (3 m failed). Keep it under 20 cm and extend on the isolated side instead. | S7 #18–#21 |
| Bytes arriving "outside request" or timeouts | Reading too early or giving up too soon. The openHAB binding waits **80 ms between commands** ("feeding commands too quickly" can stop the heat pump responding), flushes stale input before sending, waits **up to 2 s** for the reply, and retries 5× with 200 ms gaps. ESPHome: read_delay 20 ms, retry 50 ms × 10. Replies took about 100–180 ms in dala318's logs. | S8; S13 #5 |
| −48.3 °C (`03 7C 1D`) | Sensor not connected. Normal behaviour, not an error. | S7 #58; S4 #47 |
| Values plausible but for the wrong sensor | Register map differs: Rego 600–635 vs 636+, and Rego 637 has Swedish and multi-language variants offset by ±2. | S1; S7 #57–#58, #109–#111 |
| Display or keypad interference? | Not an issue. The service UART is point-to-point. The display and keyboard use a separate I²C link plus an interrupt line, so the DB9 port is not a shared bus. Heavy polling does load the slow Rego main loop, so poll moderately (crnjan used a 30–60 s refresh). | S10; S7 #163, #165; S3 #117 |
| ESP8266 only: junk at boot, module will not boot | ROM boot messages on UART0; GPIO1/GPIO15 strapping affected by the opto LED or pull-up. Use `Serial.swap()` or another port. Not relevant to ESP32 GPIO16/17. | S3 #7, #12, #154 |
| ESP32 only: GPIO16/17 do not work | On WROVER (PSRAM) modules GPIO16/17 are taken by the PSRAM; remap UART2 to other pins. On esp32dev / WROOM boards they are free and are the default UART2 pins. | [MY] |
| **Your code:** debug text appears on the Rego line; no or garbled replies | `DEBUG_SERIAL` = `Serial1` and `MySerial` = `HardwareSerial(1)` share UART1. Debug output goes to GPIO17 at 19200 baud, including "Flushing RX" sent right before every frame. Use `Serial` for debug and `HardwareSerial RegoSerial(2); RegoSerial.begin(19200, SERIAL_8N1, 16, 17);`. | [MY, repo `src/REGO637.h` line 22, `src/main.cpp` line 6, `src/REGO637.cpp` line 20 and lines 250–258] |

**ESP32 inversion API** [DOC S16, arduino-esp32 2.0.17 and master]:
- `HardwareSerial::setRxInvert(bool)` inverts **RX only**. Call it after `begin()`.
- `begin(baud, cfg, rx, tx, /*invert=*/true)` inverts RX **and** TX. Never use that form for the Rego, because Rego RxD must not be inverted.

---

## 8. Sources

- **S1** rago600 (fulda): https://rago600.sourceforge.io/ (http://rago600.sourceforge.net/ redirects there). Schematics: `generic_com.gif`, `ivt_serial.gif`, `ivt_serial_fix.gif` (Fig. 1b), `ivt_plc_c.gif`, `ivt_serial3_sch.gif` (ESP-01, 6N137); `IVT_to_ESP01.ino.zip`.
- **S2** rago600 FAQ, with BOM, version requirement and the "no protection" warning: https://rago600.sourceforge.io/FAQ.html
- **S3** openHAB community thread: https://community.openhab.org/t/new-binding-rego-6xx-based-heat-pumps/17219. Posts #7, #12 (74HC32 buffer), #78/#81 (TX inverted), #92–#113 (PeteW TXS0108E + 74HC00), #150/#152 (resistors changed to 440 Ω), #154, #169.
- **S4** Arduino forum: https://forum.arduino.cc/t/read-out-from-heatpump/404703. Posts #21/#25 (sx3000 MCT6 hardware), #47 (working values on a Rego 637), #49 (photos of the Rego 637 box and DB9).
- **S5** openHAB binding docs: https://www.openhab.org/addons/bindings/regoheatpump/. Pinout, 5 V TTL, 19200 8N1, ESP8266 circuit image at https://www.openhab.org/assets/img/board.ddd77f8d.png
- **S6** crnjan esp8266-bridge: https://github.com/crnjan/esp8266-bridge (`Serial.begin(19200)` + `Serial.swap()`, no inversion).
- **S7** varmepumpsforum "IVT-protokoll (Rego 6xx)": https://www.varmepumpsforum.com/vpforum/index.php?topic=20261.0. Pages .15, .45, .60, .120, .150, .165. Key posts: #18–#21 (cable length), #47–#57 (Håkke, opto resistors), #68, #72, #74 (fulda tuning rules), #93 (echo), #123–#128 (powering from the Rego), #150 (fulda: TX inverted, RX 3.3 V-capable, CTR spread), #154 (isolation mandatory), #160 (CH340 isolated adapter: no), #163, #165, #170 (manicken RE: CD4049, 2k7, display link).
- **S8** openHAB binding source, timing and retry logic: https://github.com/openhab/openhab-addons/blob/main/bundles/org.openhab.binding.regoheatpump/src/main/java/org/openhab/binding/regoheatpump/internal/handler/Rego6xxHeatPumpHandler.java
- **S10** manicken84 Rego600 reverse engineering: https://github.com/manicken/rego600_reverseEngineer. See `schematic/REGO600/REGO600.kicad_sch` (TxD → R34 2k7 → U11 4049; RxD → R33 2k7; U2 SP720 ESD clamp; J27 "SIGNAL I/O") and `sensor_service_breakout_PCB.txt` (DB9 pin map).
- **S12** Arduino forum "Serial communication via optocouplers" (annerborn): https://forum.arduino.cc/t/serial-communication-via-optocouplers/686872. Post #1 is the Nano circuit and resistor sweep; post #26 is the working NodeMCU circuit with EL817.
- **S13** dala318/esphome-rego600: https://github.com/dala318/esphome-rego600/issues/5 and https://github.com/dala318/esphome-rego600/issues/1. ESP32 GPIO16/17 working with the S12 circuit and EL817C.
- **S14** Everlight EL827 datasheet (DPC-0000047 Rev 4), the file you linked: https://www.mouser.se/datasheet/2/143/EVER_S_A0000095164_1-2548621.pdf
- **S15** Vishay ILD74 datasheet (doc 83640), for the pinout: https://www.farnell.com/datasheets/1866417.pdf
- **S16** arduino-esp32 HardwareSerial (`setRxInvert`, `begin(..., invert)`): https://github.com/espressif/arduino-esp32/blob/2.0.17/cores/esp32/HardwareSerial.h and `esp32-hal-uart.c`
