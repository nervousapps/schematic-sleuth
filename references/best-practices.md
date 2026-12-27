# 📚 Design best practices & generic circuit patterns

Web-sourced reference (compiled 2026-12). Two halves:

- **A. Best-practice checklist** — each item phrased so it can be checked against the
  connectivity graph, netlist, or BOM values. Run it as a pass over the review; findings that
  miss a best practice are 🟠/🟡 material, never silence.
- **B. Generic circuit-pattern catalog** — standard blocks, what correct looks like, how they
  commonly fail, and what the graph can see. Pattern-match the *shape* of each stage.

Ground rule: a checklist is a prompt for review, not a record of one, and **a clean ERC/DRC does
not confirm intent** — two labels on one net, a typo that splits a net, or SDA wired to SCL all
pass every automated rule. Verify intent against vendor docs and standards.

## A. Best-practice checklist

### ⚡ Power

- [ ] **Decoupling per IC power pin**: ~100 nF ceramic at every VCC/GND pair (datasheet value),
  plus one **bulk** cap (10–100× the local value) per rail near the regulator / power entry.
  Two moderate caps beat one double-size cap (lower connection inductance). *(ADI MT-101, TI
  SPRABV2, Clemson EMC05)*
- [ ] **Regulator I/O caps exactly per the datasheet reference design** — LDO stability depends on
  output cap value *and ESR*; input cap needed even "close to" a bulk source.
- [ ] **Rail audit**: every rail has one named source pin, a load list whose worst-case total is
  within regulator capacity, and a GND return. Hunt back-power paths between rails (MCU 3V3 pin
  vs a separate LDO's 3.3 V; VUSB ties; module feed from two sources).
- [ ] **Headroom & dissipation**: Vin ≥ Vout + dropout at the worst-case input; linear-reg
  dissipation (Vin−Vout)·I vs package θJA (a 7805 from 12 V at 400 mA ≈ 2.8 W — heatsink talk).
- [ ] **Resistor power**: I²R within rating *and* temperature for every series/limit resistor.
- [ ] **Cap voltage & polarity**: derate (tantalum/electrolytic ≥ ~2× applied per TI guidance);
  electrolytic polarity checked against the actual rail.
- [ ] **Power entry protection**: fuse/polyfuse, reverse-polarity protection, TVS/bulk — note
  which of the three is missing on any board taking external power.

### 🛡️ Protection at external interfaces

- [ ] **Every pin that leaves the board has an ESD story**: TVS/clamp diodes at the connector, or
  series-R + receiver clamp, or galvanic isolation (opto/digital). Missing protection on an
  exposed connector is a finding. *(TI SSZB130, ST AN5612, Altium ESD guides)*
- [ ] **TVS selection sanity**: VRWM ≥ max normal signal voltage; **bidirectional** for bipolar /
  AC / analog lines, **unidirectional** for unipolar rails; low capacitance on high-speed lines;
  clamp voltage below the protected IC's withstand.
- [ ] **MIDI IN**: galvanically isolated (optocoupler — 6N138/6N139 class, *not* PC817 without a
  speed-up transistor), ~220 Ω loop limiter, anti-parallel diode across the opto LED for reverse
  polarity, loop ≤ 5 mA. *(n-audio.net MIDI design guide; MIDI spec RP/CA docs)*
- [ ] **MIDI OUT/THRU**: series current-limit per output conductor; TRS **Type A vs B** decided
  deliberately (tip/ring swap) and consistent across the user's gear ecosystem.
- [ ] **Inductive loads** (relays, solenoids): flyback/clamp diode across the coil.
- [ ] **Long cables**: isolation or series-R + clamps; treat noisy pin pairs as pseudo-differential.

### 🔌 Digital & interfaces

- [ ] **I²C**: pull-ups present, **one set per bus** (parallel sets can over-load the weakest
  driver), sized for bus capacitance/speed. **Check SDA/SCL roles at BOTH ends of every
  connector** — a crossover passes DRC and kills the bus silently. *(Westlake 3.6; session's real
  bug: Teensy SDA→adapter SCL and SCL→SDA, caught only by composing symbol pin names + PJRC's
  1:1 pad numbering + the netlist.)*
- [ ] **UART**: TX↔RX crossed at both ends — verify from datasheet pin *direction*, not pin
  labels ("some parts name their pins from the other side"). *(Westlake 3.8)*
- [ ] **Reset / boot / strap / enable pins**: defined state at power-up and while the MCU is in
  reset (pull R, reset cap per datasheet). Peripherals should sit safe (disabled / hi-Z) until
  firmware takes over. *(Schemalyzer; Westlake 3.5/3.12)*
- [ ] **Open-drain / open-collector outputs have pull-ups** (I²C, interrupt lines, shared buses).
- [ ] **Voltage domains agree at every connection**; level shifters where they don't — including
  "5 V-tolerant?" checks on both sides of a shared bus (OLED-on-5 V with non-tolerant MCU pins is
  a classic 🟠).
- [ ] **One driver per net**; no dueling outputs; unused gate *inputs* tied per datasheet — but
  confirm the pin ROLE from the datasheet table first (error class 11).
- [ ] **Logic-family supply ranges**: check the recommended Vcc for the EXACT manufacturer's
  exact part-number row against the rail the device sits on — "VCC pin connected ✓" is not the
  check, and family-wide lore is not a source either. Rows disagree: onsemi MC74AC14's **AC row
  recommends VCC 2.0–6.0 V** (so 3.3 V is in range), while its **ACT row** and TI's SN74AC list
  **4.5–5.5 V**. Fetch the vendor datasheet for the ordered part; note when DC/AC switching
  specs are only characterized at a higher VCC than the rail — and carry the **output-drive
  derating** into every current budget: a 74AC14 at VCC=3 V delivers ±12 mA (vs ±24 mA at
  4.5–5.5 V, TI SCAS522 §5.3), so loop-current worst cases must be checked against the derated
  number. (This item's first draft claimed "74AC needs 4.5–5.5 V, so an AC14 on 3.3 V is out of
  spec" — iteration-3 eval runs caught the error by following the skill's own
  fetch-the-primary-source doctrine, and a third run added the derating nuance. Vendor-specific
  wins; cite the row.)
- [ ] **ADC inputs**: source impedance within the MCU's recommendation (divider + mux + any series
  R all count); series R for fault limiting where the pin can see out-of-range voltage.

### 🎚️ Analog

- [ ] **Transfer function on paper for every stage**, from netlist values with tolerances: check
  the output window against the *real* rails and the ADC reference; find the clipping point.
  Inverting stage with offset: `Vout = Vref·(Rf/Roff) − Vin·(Rf/Rin)`. *(TI SBOA261/SBOA262 show
  the canonical offset-scale designs — e.g. −5…−1 V → 0.05…3.3 V.)*
- [ ] **Every amp/comparator input has a DC bias or return path.** Truly floating pins show in the
  👻 list; a "connected but unbiased" node needs a `--query` and a think.
- [ ] **Unused op-amp sections terminated per datasheet** (typically unity follower with the input
  at a valid potential) — floating unused inputs can oscillate and burn supply current.
- [ ] **Divider loading**: check what hangs off a wiper/midpoint (mux input impedance, leakage,
  the next stage's bias network) before trusting the ratio.
- [ ] **Anti-alias / noise filter** ahead of ADCs on dynamic signals; reference nodes decoupled.

### 🧩 Connectors & cables

- [ ] **I/O pins have pull-up/down defining their disconnected default state** (Altium checklist).
- [ ] **Connector power pins**: decoupling per the connector's power pin; pin-count current share
  sane for the rail.
- [ ] **Isolation intent is explicit**: e.g. MIDI IN sleeve tied to board GND vs CA-033's
  isolation expectation — a design-intent 🙋 question, not a silent pass.
- [ ] **Unannotated connectors**: a power connector with no voltage/polarity/range annotation is
  an undocumented spec — flag it (session example: a −5 V-producing header with no "negative
  input here" note).

### 📋 Components, BOM & hygiene

- [ ] **Every symbol pinout checked against the datasheet for the exact part number AND package**
  — "I've used this IC before" is how crossovers and gate-role panics happen. Regulator pin
  orders differ by package (TO-92 vs TO-220 vs SOT-89)! *(Altium; Westlake 3.1)*
- [ ] Every passive has a value; every LED has a color and a series-R calculated from Vf at the
  real rail (a green LED at Vf ≈ 3 V on a 3.3 V rail is dim — compute it, don't eyeball it).
- [ ] Actives: availability / NRND / EOL check — 🟡 housekeeping, but say it.
- [ ] Net names consistent and meaningful; no auto-names on critical nets; beware **double names**
  (VCC vs +5V as two nets; AGND vs GND split without isolation).
- [ ] One ground, unless grounds are galvanically isolated — and then label each type.
- [ ] **Every DRC/ERC warning triaged and explained**; never suppress silently; document why a
  warning is safe to ignore. *(Schemalyzer; e-sharp)*
- [ ] **BOM ↔ sheet reconcile** (when a BOM export is available): every BOM line has a symbol and
      every symbol a BOM line; verify each active's pinout against the footprint-named package
      (see `cross-checks.md`).

## B. Generic circuit-pattern catalog

For each pattern: ✅ correct looks like · 💀 common failures · 🕸️ graph visibility.

1. **Linear regulator stage (78xx / LDO / 79xx)**
   ✅ IN/GND/OUT with datasheet I/O caps; caps' GND side on the same ground as the regulator's;
   pin order verified for the *package*.
   💀 VOUT–GND short wire; output cap's far plate carrying the rail flag instead of VOUT
   (session's U8: rail dead both ways); TO-92 pin order assumed on a SOT-89 part; missing input
   cap when the source is far.
   🕸️ Shorts and flag misplacement are exactly what `--query` + orphan triage catch. Pin order is
   NOT — datasheet check.

2. **Opto-isolated digital input (MIDI IN class)**
   ✅ Connector → series R (~220 Ω) → opto LED with anti-parallel protection diode → output side with
   pull-up → Schmitt buffer → MCU. Isolation barrier respected (no copper return across it).
   💀 Loop current over spec; missing pull-up on open-collector VO; slow opto (PC817) on a
   31.25 kbaud bus; reverse polarity without the clamp diode.
   🕸️ Connectivity fully visible; polarity/orientation from symbol graphics; loop current is
   arithmetic (class 10).

3. **Current-loop output / THRU (TRS Type A/B)**
   ✅ One conductor = source through a limit R, the other = switched sink through a limit R,
   sleeve/return per the standard; Type A vs B chosen for the ecosystem.
   💀 Tip/ring backwards vs the rest of the system; **loop current budget ignored** — worst case
   is the board's own series R's only: 3.3 V / (47+47) ≈ 35 mA before the LED drop, vs a 5 mA
   loop spec and a logic gate's sink rating (session's open item: 47 Ω → 220–330 Ω).
   🕸️ Net topology visible; tip/ring mapping needs the jack's contact table; current needs math.

4. **Inverting op-amp conditioning stage (gain + offset)**
   ✅ `Vout = Vref·Rf/Roff − Vin·Rf/Rin`; offset reference low-impedance; output window inside
   the real rails at the input extremes.
   💀 Offset resistor sized for a different rail (session: 75 k → clips below −3.3 V input where
   100 k maps ±5 V → 0–3.3 V exactly); feedback resistor actually spanning input↔output vs
   input↔ground (a misread of exactly this shape produced a hallucinated "mis-wired channel"
   finding — verify from the netlist, class 11).
   🕸️ Netlist gives every node membership; the transfer function is arithmetic on values.

5. **Pot/slide divider → mux/ADC**
   ✅ Excitation rail at top, ground at bottom, wiper → channel; source impedance acceptable to
   the mux/ADC; all channels share the excitation/ground.
   💀 Column "floating" (rarely true — query it); wiper on a dead mux VCC (session's orphan-flag
   bug killed every reading downstream of a connected divider); over-large pot value loading the
   ADC sample cap.
   🕸️ The whole column is one `--query` away; the *consequence* chain (dead rail → garbage
   readings) is inference — label it as such.

6. **I²C bus (MCU + peripherals)**
   ✅ One pull-up set per rail segment; SDA↔SDA, SCL↔SCL end to end; address straps defined;
   levels consistent across the bus.
   💀 **SDA/SCL crossover at a connector** (session's real 🔴 — symbol names + vendor pad table +
   netlist composed the proof); two pull-up sets in parallel too strong; 5 V peripherals on a
   3.3 V bus without shifters.
   🕸️ Crossover is visible IF you check pin *names/roles* on both sides — membership alone won't
   tell you SDA met SCL.

7. **LED indicator**
   ✅ Series R = (Vrail − Vf)/I_target computed for the actual rail and LED color; drive source is
   a real output (or a deliberate rail tie).
   💀 Vf ≈ rail (dim/no light); R sized for 5 V but driven from 3.3 V; LED into a CMOS input
   instead of an output; missing R (LED across the rail).
   🕸️ Topology visible; brightness is arithmetic.

8. **Rotary encoder + push switch**
   ✅ A/B quadrature + common with pull-ups (internal or external); switch commons returned;
   footprint pads mapped to symbol pins.
   💀 Switch common floating (encoder still "works", push never does); A/B swapped vs firmware;
   **footprint pad mismatch** (DRC pad-vs-symbol info — a layout blocker: session's
   Rotary_Encoder_Switch pads 1/2, RA300BF pad 2_2).
   🕸️ Connectivity visible; pad mapping lives in the DRC log, not the graph.

9. **Power entry (jack/header → protection → regulation)**
   ✅ Connector → fuse → reverse-polarity (diode or ideal-diode FET) → TVS → bulk → regulators,
   with polarity/voltage annotated on the connector.
   💀 No fuse, no reverse protection, no TVS (each missing = a named finding); annotation-less
   connector hiding a negative-rail expectation; bulk cap sized so startup ramp breaks sequencing.
   🕸️ Connectivity visible; protection *absence* is noticed by checklist, not by the graph.

10. **MCU minimum system**
    ✅ Decoupling per power pin, reset pull-up (+cap if datasheet says), programming/UART header,
    boot straps defined, unused pins either NC-flagged or tied per datasheet.
    💀 Missing reset R; boot strap readable-wrong at power-up; VIN↔VUSB tie back-feeding a PC
    over USB while externally powered (session's 🟠 — PJRC says cut the jumper); unflagged
    dangling pins polluting every DRC run.
    🕸️ Mostly visible; strap/sequencing needs datasheet reading.

11. **I/V and V/I converters (audio DAC / 4–20 mA class)**
    ✅ I/V: transimpedance R (and C for stability) at the summing node; V/I: precision ratio
    resistors, load within compliance.
    💀 Summing node without DC return; stability cap missing; ratio resistors mismatched (CMRR /
    gain error).
    🕸️ Node membership visible; stability is a datasheet/loop question.

12. **RC filter / anti-alias**
    ✅ Corner computed from real R and C; source impedance accounted for; placed before the ADC.
    💀 Corner orders of magnitude off (kΩ × nF vs kΩ × µF typos); filter after a high-Z node.
    🕸️ Values from SVG text / `--diff` text multiset; the math is on you.

13. **Level shifting (resistive divider / bidirectional FET)**
    ✅ Divider ratio for slow lines; BSS138-style FET shifter for I²C with both-side pull-ups;
    direction-aware (which side is the "fast" side).
    💀 Divider too slow for the bus capacitance; FET orientation reversed (body diode conducts);
    shift applied to only one side of a differential-ish pair.
    🕸️ Connectivity visible; device orientation from symbol graphics + datasheet.

## 🔗 Sources

- Altium — Schematic Review Checklist: resources.altium.com/p/schematic-review-checklist
- Altium — ESD protection guides: resources.altium.com/p/beginners-guide-esd-protection-circuit-design-pcbs
- EMA Design Automation — Schematic review checklist: ema-eda.com (blog, 2024)
- e-sharp — Design review checklist & "what DRC misses": eshp.se/en/insights
- Westlake Systems — Design review checklist (numbered, incl. errata & power-up state rules): westlakesys.com/tools/checklists/design-review
- Schemalyzer — How to review a schematic (2025): schemalyzer.com/en/blog/schematic-review
- Embedded Systems Design — Schematic checklist: embedded-systems-design.github.io/schematic-checklist
- TheHardwareAcademy — Design review checklist PDF (pull-ups on I²C, clamp diodes on exposed connections, unused pins)
- ADI — MT-101 Decoupling Techniques; Student Zone "Grounding and Decoupling" (analog.com)
- TI — SPRABV2 BGA decoupling (0.1 µF/2 power pins, bulk ≥15 µF/10 pins, 2× cap derating);
  SSZB130 System-Level ESD guide; SLVA680 TVS layout; SBOA261/SBOA262 offset op-amp circuits;
  Analog Engineer's Circuit Cookbook (I/V, INA, references)
- Infineon — AP24026 EMC/System-ESD board guidelines; ST — AN5612 ESD protection of STM32
- Toshiba — TVS/ESD diode selection guidelines (VRWM, polarity, capacitance, RDYN, clamp)
- n-audio.net — "Designing MIDI in and MIDI out schematics" (6N138/6N137/PC817, 220 Ω, isolation)
- PJRC — Teensy audio adaptor pinout table (SDA=18, SCL=19, 1:1 pads) — pjrc.com/store/teensy3_audio.html
- Session ground truth — a real Teensy 4.1 synth-controller board, v2/v3 (orphan flags, VOUT–GND short, I²C crossover,
  47 Ω THRU loop current): see error-classes.md examples.