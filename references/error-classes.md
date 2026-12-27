# 🚨 Error-class catalog

Each class: what it looks like, how to catch it with the toolbox, and a real example from the
session this skill came from (a real Teensy 4.1 synth-controller board). Examples are there so you pattern-match the
*shape* of the bug, not the specific net name.

## 1. 🚩 Orphan / near-miss power flags

A net flag whose pin touches nothing — or sits a few units short of the pin it was meant for.
The rail looks labeled but is unpowered; the eye glazes right over it.

- Detect: `--json` / default triage → 🚨 section; the 🎯 near-miss line names the pin it almost
  touched. Cross-check with the DRC's "NetFlag … is not connected" warnings.
- Example: +3.3 V flag at (405,−670), 5 units from U4's VCC pin at (400,−670) → the whole mux
  (and every slider/pot reading through it) was dead in two consecutive schematic versions.

## 2. 🔗 Stray shorts

Two nets that should be separate sharing a node: regulator VOUT wired to its GND pin, an op-amp
output shorted to its inverting input (feedback network shorted out), a jack ring tied to sleeve
where the standard wants isolation.

- Detect: `--query X,Y` on the suspect pin; if GND (or the other net's label) shows up as a net
  member, it's a short. Also scan `--diff` output for brand-new short wires between adjacent pins.
- Example: a 10-unit wire (280,−325)→(280,−315) tying a 78L33's VOUT straight to its GND pin,
  added while "fixing" a different power bug; meanwhile the +3.3 V flag sat on the *ground side*
  of the output cap, so the rail was dead both ways.

## 3. 👻 Floating pins & missing bias/return

Pins with `noconnect=0` that touch nothing, and — sneakier — nodes that *look* connected but have
no DC path: op-amp non-inverting inputs hanging off a capacitor, a pot's bottom leg ungrounded
(constant wiper output), a regulator GND pin tied only to its caps, an encoder switch commons left
open.

- Detect: 👻 list (must match the DRC floating list exactly — that match validates your graph);
  then `--query` every node that matters (each amp input, each divider midpoint, each regulator
  GND) and check the net label resolves to a real rail.
- Example: pot divider column grounded only via a flag at its far end that existed all along —
  a manual trace called it floating and was wrong; the graph settled it in one query.

## 4. 🧭 Orientation & polarity

The netlist cannot express direction. Diode anode/cathode vs intended current flow, LED anode vs
connector contact (MIDI TRS Type A vs B swaps tip/ring!), regulator pin order vs the actual
package, cap polarity.

- Detect: read symbol graphics (triangle apex = cathode side bar) and pin numbering from the SVG;
  compare with the current path you derived; verify package pinout from the datasheet
  (see `cross-checks.md`). A moved (not rotated) part keeps its orientation — check `--diff`
  "pins moved" before panicking.
- Example: MIDI IN opto LED anode on the tip is correct for TRS **Type B** but dead with Type A
  cables (the anti-parallel protection diode steals the loop current). Same wiring, opposite verdicts.

## 5. ⚡ Power integrity

Every rail needs: one source pin, a sane load list, a GND return, local decoupling (≈100 nF per
IC + bulk per regulator), and no accidental ties between rails that should be separate (e.g. a
module's 3.3 V fed from the MCU's 3V3 pin while an LDO makes another 3.3 V — check back-power
paths and sequencing).

- Detect: `--query` each rail's flag point and list members; check each IC's VCC/GND pins appear;
  look for decoupling caps per IC in `--region` dumps.
- Example: audio adapter's 3.3 V taken from the Teensy 3V3 pin — fine, but worth a budget check;
  a second 3.3 V from an LDO fed VCC (pre-regulator) vs +5 V changes dissipation.

## 6. 🎚️ Analog scaling & range

Write the transfer function from the netlist values (inverting stage: Vout = Vref·Rf/Roff −
Vin·Rf/Rin), then check the output window against the *real* rails and the ADC reference. A stage
copied from a ±12 V module can clip badly on a 3.3 V single supply.

- Detect: values from the SVG text (or `--diff` text multiset for changes); rails from step 5.
- Example: 100 K in / 33 K feedback / 75 K to −5 V gives Vout = 2.2 − 0.33·Vin → clips for
  Vin < −3.3 V on a 3.3 V rail; 100 K offset resistors would map ±5 V → 0–3.3 V exactly.

## 7. 🧩 Interface mapping

Module/connector pin assignments vs the vendor's documentation or the standard: audio adapter
pinouts, I²C bus splits (two buses vs one), encoder A/B/switch returns, MIDI loop direction,
SPI vs I²S roles.

- Detect: `--query` each interface pin on both sides; compare against the vendor pinout table
  fetched from the web (don't trust memory — see `cross-checks.md`). For buses, check pin *names/
  roles* at BOTH ends, not just net membership.
- Example: the Teensy 4.x audio adapter mapping (MCLK 23, BCLK 21, LRCLK 20, DIN 7, DOUT 8,
  SCK 13, MOSI 11, MISO 12, SDCS 10, MEMCS 6, I²C 18/19, VOL 15/A1) matched the commercial board
  pin-for-pin once looked up — which turned a suspected error into a ✅.
- Example (the failure to learn from): the same board's I²C to the adapter was **crossed** —
  netlist `SCL={U1.41, U2.18}`, `SDA={U1.40, U2.19}` while the symbol labels read U1.40 =
  `18_A4_SDA`, U2.18 = `SDA`. The three sources *compose into proof* (Teensy SDA→adapter SCL);
  no single one shows it alone, DRC passes it, and the human review shipped without it. Eval
  agents caught it; the skill now mandates the role check at both ends.

## 8. 🏷️ Housekeeping & DRC reconciliation

Designator suggestions, supplier-standardization warnings, unused-gate inputs left floating,
decoy stubs (🕳️), and **pad-vs-symbol mismatches** from the DRC (footprint pads with no symbol
pin will simply not connect on the PCB — a layout blocker, not cosmetics).

- Detect: read the DRC log line by line; every 👻 should be explainable (benign unused pin vs
  real miss); every pad-mismatch info needs a footprint-editor check.
- Example: "Rotary_Encoder_Switch pad 1/2 has no corresponding pin" → if those pads are the
  switch terminals, the encoder pushes would never work on the board.

## 9. 🙋 Verifying claimed fixes & regressions

When the user says "fixed": re-run the graph on the new version, diff old→new, and confirm each
claimed fix *and* look for what the fix broke. Fixes applied to a misdiagnosis often introduce the
next bug (see class 2's example: the U8 "fix" added a VOUT–GND short).

- Detect: `--diff old new` + targeted `--query` on each formerly-bad node + full triage.

## 10. 🔌 Current budgets & loop currents

A perfectly connected output can still violate its interface spec. Compute I for every driven
path: interface loops (MIDI!), LED drives, rail loads vs regulator capacity, resistor dissipation.
Do the **worst case** (minimum series R in the path — e.g. ignore assumed downstream limiting)
and the typical case; report both if they straddle the spec.

- Detect: arithmetic on netlist values + the interface's spec (fetched, not remembered). For a
  current-loop output: `I = (Vrail − Vdrop) / ΣR_series`; compare against the loop spec (~5 mA
  MIDI) and the driver's source/sink rating.
- Example: MIDI THRU through 47 Ω+47 Ω from +3.3 V — worst case ≈ 35 mA before the LED drop
  (~10–20 mA with it), vs a 5 mA loop spec and a 74AC14 sink rating. Every iteration-1 eval run
  missed flagging this; one computed ~6 mA *assuming* a downstream 220 Ω and cleared it. State
  the assumption or flag the worst case. Fix: 220–330 Ω.

## 11. 🎭 Pin-role verification (anti-fabrication)

The most dangerous findings are confident fabrications. Before reporting "output tied to GND",
"input floating", "outputs paralleled", or any claim about a pin's *function*: confirm the pin's
**role (direction)** from the datasheet pinout table for the exact part number AND package.
Reconciled netlist/DRC facts outrank symbol-graphics intuition and memory.

- Detect: self-check every functional claim — pull the pinout table; write down pin→role; redo
  the claim. If the claim **inverts under a plausible alternative pin mapping**, you have a role
  misread, not a bug. Unused-gate inputs tied to GND and unused outputs left floating are
  *correct* practice, not defects.
- Example (fabrication caught in eval): "74AC14 4Y/5Y outputs tied to GND, 6Y paralleled with 1Y,
  LED fed into a CMOS input" — all four invert under the real pinout (9/11 = inputs, grounded =
  correct; 8/10 = unused outputs, floating = benign; 12 = output driving the LED via R23; 13 =
  input). Another run claimed MCP6004 channels "mis-wired, outputs tied to GND" while the netlist
  in hand showed correct feedback ($1N321 = {C3.2, R2.2, R7.2, U3.7}) and no GND in the output
  net. Both would have sent the user rewiring good circuits.
