# Manuals for the Rego 638 heat pump

Found on 2026-10-25. The manuals forbid copying, so this repo only links to them and summarises them. Page numbers refer to the PDFs.

## Which model is this?

The Rego 638 controller was used in two IVT ranges:

- **IVT Greenline Plus C6/C7/C9 and E6–E17**, about 2004–2006
- **IVT Greenline C6/C7/C9**, about 2007–2010

The years come from document dates, not from IVT. The C models have a built-in 165 l tank, which matches this pump (GT3 tank sensor, 3/6/9 kW electric heater). It is not a Greenline HT Plus; those use Rego 637.

To confirm the exact model:

1. **Rating plate (typskylt)** on the top panel: model and serial number.
2. **Service menu 5.12** shows the controller version. Hold **Meny** for about 10 s until "ACCESS = SERVICE", then open menu 5.
3. **Menu check:** if the Värme button offers "Extra VV" (menu 2.1), the 2010 Greenline C6–C9 manual matches this unit better than the 2005 Greenline Plus handbook, which has no such menu.

## Documents

| ID | Document | Controller | Language | Pages | Source |
|---|---|---|---|---|---|
| A | *Greenline Plus C och E – Handledning i montage, drifttagning och skötsel*, IVT, edition 2.0, 2005-04-25. Combined user and installer handbook. **The main reference.** | Rego 638 | sv | 81 | [IVT archive](https://backend.omnishare.net/gfx/Files/116/SE%20-%20Dokumentarkiv/Installations-%20och%20anvandarhandledningar/Bergvarmepumpar/IVT/IVT%20Greenline%20Plus/Handledning_GreenlinePlus.pdf) (via [ivt.se/support/manualer](https://www.ivt.se/support/manualer/)) |
| B | *Greenline C6 - C9 Användarhandledning*, art. 6 720 646 254, 2010/10 | Rego 638 | sv | 32+ | Original host is offline; [archived text copy](https://web.archive.org/web/20170703182207/https://docplayer.se/5011376-Greenline-c6-c9-anvandarhandledning-art-nr-6-720-646-254-2010-10.html) |
| C | Service handbook extract: fault finding for Rego 600/634/637/638 | Rego 6xx | sv | 14 | [jseducation.se](https://jseducation.se/files/pages/htplus-rego-600.pdf) |
| D | Bosch *Konvertering från Rego 63x till Rego 1000*, 2022 | Rego 63x | sv | 68 | [jseducation.se](https://jseducation.se/files/pages/ombyggnad-rego-600-1000_compressed_compressed.pdf) |
| E | *Greenline HT Plus C och E Användarhandledning*, 2010/10 (sibling model, comparison only) | Rego 637 | sv | 40 | [IVT archive](https://backend.omnishare.net/gfx/Files/116/SE%20-%20Dokumentarkiv/Installations-%20och%20anvandarhandledningar/Bergvarmepumpar/IVT/IVT%20Greenline%20HT%20Plus/Anvandarmanual_GreenlineHTPlus.pdf) |
| F | *Greenline HT Plus User Guide*, 2004 (English terminology only) | Rego 637 | en | 43 | [third-party copy](https://static1.squarespace.com/static/5894a3b0be659481ff6f152c/t/5e58f974ab6a4f4afcecfe9d/1582889334465/IVT_Greenline_HT_Plus_User_Manual.pdf) |
| G | *Greenline HT C och E Handledning*, 2003 (predecessor; shows the EXT terminal label) | Rego 634 | sv | 94 | [jseducation.se](https://jseducation.se/files/pages/manual_htc.pdf) |

Not found: the Greenline C6–C9 installer manual (art. 6 720 646 255), and any English manual for a Rego 638 model.

## Key facts

### Heat curve

- The Rego 63x regulates on the **return** temperature (GT1). Flow is normally 7–10 °C higher (A p.15).
- The curve number (menu 1.1) is a slope from 0 to 10; factory 4. Curve 4 aims for about 35 °C return at 0 °C outdoor and about 40 °C at −10 °C. Return is capped at 54 °C (A pp.15–16).
- Typical values: 2–4 for floor heating, 4–6.5 for radiators; above 7 is abnormal (A p.16, C).
- **Fine adjust** (menu 1.2) shifts the whole curve, −10 to +10, factory 0 (A pp.14, 17).
- **Tuning rule:** correct cold-weather comfort (below +5 °C) with the curve slope and mild-weather comfort (above +5 °C) with the fine adjust. Change the curve 0.2–0.6 and the fine adjust 0.5–1.0 at a time, and wait 1–2 days between changes (A pp.16–17; C).
- **Bending the curve** (menu 1.3, K2 level): raise or lower the return target at any 5 °C outdoor point, 1–2 °C at a time. To reach K2, hold **Värme** until "Access = KUND2" (A pp.21–22).
- **Coupling difference** (menu 1.4): factory 5 °C; avoid values below 5 (A p.71).

### Summer disconnection

Menu 1.14: above this outdoor temperature the pump only makes hot water. Factory **18 °C** (A pp.22, 77). The service book suggests raising it to 30 °C only if the basement gets too cold in summer (C).

### Hot water

- Hot water has priority over heating. Charging starts on GT3 and stops on the return sensor GT9 (A pp.10, 54).
- **GT3 sits in the tank's outer jacket and reads about 5 °C below the tap water** (A pp.15, 19).
- **Stop temperature** (menu 2.3): factory 51 °C, max 54 °C. **Difference** (menu 2.4): factory 4 °C, split above and below the stop temperature (A pp.71–72).
- **Periodic peak** (menu 2.2, set in days): raises the tank a further 5 °C with the electric heater. Off from the factory. No time-of-day setting; the hot-water lamp flashes during a peak (A pp.8, 12, 23, 69). The manuals don't mention legionella.
- **Extra hot water** (menu 2.1, only in the 2010 C6–C9 manual): runs the electric heater for 1–48 h (B pp.13, 17).
- **Time blocking** (menu 4.3): block hot-water charging in weekly time windows, for example during high tariff (A p.25).
- Normal tap temperature is 46–50 °C (C).

### External control input

Menu 5.7 (installer level). The input triggers when shorted by a potential-free contact (A pp.66, 72):

| Value | Effect |
|---|---|
| 0 | No effect (factory) |
| 1 | Heat pump, add heat and hot water all stop |
| 2 | Add heat and hot water stop; heat pump unaffected |
| 3 | Add heat stops (load guard) |
| 4 | Hot water stops |

The terminal is on the low-voltage board for external connections. On the predecessor Rego 634 it is labelled **"EXT"** next to "ALARM LED" and "SUMMA LARM" (G p.76); check the label on this board. A room sensor is ignored for 24 h after an external stop (A pp.11, 24).

### Electric heater (add heat)

- Power (menu 5.2): 1/3, 2/3 or 3/3 of 9 kW; factory 2/3 = 6 kW (A pp.71, 77).
- Start delay (menu 8.1): factory 60 min before add heat may start (A p.69).
- Ramp up / down (menus 8.3.4 / 8.3.5): factory 20 min / 3 min (A p.69).
- Menu 5.5 can turn add heat off; it then only runs at alarms and hot-water peaks (A p.72). Menu 4.2 blocks add heat in weekly time windows (A p.68).
- After an alarm stop, add heat starts after 60 min so the house doesn't go cold (A p.69).

### Alarms

- **"Värmebärare ut max (GT8)"** stops the compressor when the water leaving the pump is too hot. The maximum outgoing temperature is 60 °C; the trip limit itself isn't stated (A pp.36, 43).
  - Causes: too little flow (stuck or slow P2, closed valves) or a clogged warm-side particle filter.
  - Check: GT8 − GT9 should be 7–10 °C while running (C).
- **High pressure (HP):** air in the system, too little flow, or a clogged warm-side filter. Fixes: bleed (including the tank's double jacket), open all valves, raise the P2 speed one step, clean the filter, and lower the hot-water setting 2–5 °C, then raise it 1 °C at a time (A p.35; C).
- **High return (GT9), about 54 °C:** heat curve too high, closed radiator valves, hot-water setting too high, or, with an external P1 and bypass, P2 flow larger than the system flow (A p.37; C).
- The Rego 638 has no "high heat-carrier delta" alarm; that is HT series only (C).
- After an alarm the pump restarts within 15 min. Menu 11 is the alarm log (A pp.26, 31).

### Room sensor (optional)

A GT5 room sensor connects to terminal **GT5**, with its lamp on **ALARM LED**, and must be confirmed in menu 5.13. Room setpoint (menu 1.10) 10–30 °C, factory 20; influence (menu 1.11) factory 5. It only fine-tunes the curve, so set the curve right first. Only the room where it sits counts (A pp.11, 18, 22, 64, 71).

### Maintenance

A few times in the first year, then yearly (A pp.27–29; B p.29):

- **Sight glass:** bubbles for a minute after start are normal; constant bubbles, or yellow instead of green, mean call the installer.
- **Brine expansion vessel:** keep the level between 1/3 and 2/3; top up while the pump runs.
- **Particle filters, warm and cold side:** on the C models both are **outside the heat pump**, possibly under insulation. Switch off, close the valve, remove the strainer, rinse, refit, open.
- **Anode** (stainless tanks): the lamp inside the front panel should be green.
- Max pressure: 1.5 bar heating, 4 bar brine. Commissioning targets: 7–10 °C across the heating side (GT8–GT9), 2–4 °C across the brine side (GT10–GT11) (A pp.76, 78).

## Factory settings vs this pump

| Menu | Setting | Factory (A p.77) | This pump (2026-10-25) | Register |
|---|---|---|---|---|
| 1.1 | Heat curve | 4 | 5.5 | `0x0000` |
| 1.2 | Fine adjust | 0 | 0.0 | `0x0001` |
| 1.4 | Coupling difference | 5 | 5.0 | `0x0002` |
| 1.9 | (probably max return) | 60 | 60.0 | `0x0006`, probable |
| 1.10 / 1.11 | Room setpoint / influence | 20 / 5 | 20.0 / 5 | `0x0021` / `0x0022` |
| 1.14 | Summer disconnection | 18 | 20.0 | `0x0024` |
| 1.16 / 1.17 | not described | 48 / 5 | 48.0 / 5.0 | `0x0026` / `0x0027`, probable |
| 2.2 | Hot-water peak interval | off | probably 14 days | `0x002A` = 20 160 min, probable |
| 2.3 / 2.4 | Hot water stop / difference | 51 / 4 | 46.0 / 6.0 | `0x002B` / `0x002C` |
| 5.2 | Electric heater power | 2/3 | 2 | `0x006B` |
| 5.7 | External control | 0 | 0 | `0x003C` |
| 8.1 | Add-heat start delay | 60 min | 3600 s | `0x0052` |
| 8.3.4 / 8.3.5 | Ramp up / down | 20 / 3 min | 1200 / 180 s | `0x0042` / `0x0043` |

"Probable" means the register value matches the manual's factory value but no source maps the menu to the register.
