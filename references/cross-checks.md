# 📡 Cross-checks playbook

Claims about parts, standards, and modules must be verified against sources, not memory. This
playbook is how the session's review went from "five wrong criticals" to a verified-clean v3.

## Datasheets & pinouts

- Search "<part number> pinout" / fetch the datasheet page; confirm the symbol's pin numbering
  and function (e.g. 6N139: 2=anode, 3=cathode, 5=GND, 6=VO open-collector, 7=VB, 8=VCC →
  a pull-up on VO is required). ⚠️ **VB (pin 7) is base access — leave it open.** Broadcom
  AV02-1359EN Note 4: a resistor between pins 5–7 **below 47 kΩ significantly reduces gain**
  and delay; the documented noise measure is a 0.1 µF bypass (pins 8–5). (This reference's
  earlier "VB–GND resistor is a legit noise choice" was WRONG — an iteration-4 eval run caught
  it by fetching the primary source, and every earlier run had certified the board's 10 K VB
  resistor verified-good. **Cite the exact note/section for any verified-good claim** —
  generic "documented practice" phrasing hides specific counter-indications.)
- Cite only URLs you **actually fetched** (page title matching the document). When a fetch
  degrades (PDF endpoint blocks), disclose the degraded basis in Sources ("read from the
  search-index extract of the official URL") instead of implying a full fetch — and never
  construct a URL path from memory.
- **Keep the fetched payload lean (screening resilience).** The harness re-sends the whole
  history each turn, and the provider's content screen false-positives on large, dense scraped
  text — a misleading `input rejected by content safety screening` 422 with no images involved.
  Pull the pinout/conditions table only, write it to `work/ds-*.md`, and don't re-quote raw
  page/PDF text into context. A fetch that dies this way isn't retried: fall back to serial, or
  relaunch fresh with the distilled facts (see the orchestration screening note).
- **Let a BOM's footprint column pick the package to verify.** Pin order is package-specific (the
  regulator note below): checking a TO-220 table for a TO-92 part is a false pass. The BOM names
  the package; the DRC and the symbol graphics usually don't.
- Regulators: pin order differs by package/manufacturer (TO-220 79xx is GND-IN-OUT; SOT-89
  78L/79L parts vary — ST's L78L **TO-92** is 1=VOUT/2=GND/3=VIN, the *reverse* of TO-220 78xx).
  Verify against the footprint you'll actually use; the DRC won't tell you.
- The netlist proves connectivity, **never orientation**. Polarity/pin order = graphics + datasheet.
- ⚠️ **Sanity-check any pinout table you cite.** A transposed table is the signature of a
  hallucinated or mis-read source: if it claims "inputs floating / outputs grounded" on a
  hex inverter, compare against the known-correct shape (74AC14: 8=4Y, 9=4A, 10=5Y, 11=5A,
  12=6Y, 13=6A — unused-gate *inputs* grounded and *outputs* floating is correct practice).
  Same trap family as MCP6004 ≠ LM324 pin order. When a finding inverts under a plausible
  alternative mapping, re-fetch the table before reporting anything (error class 11).
- **Jack contact mapping when tip/ring isn't labeled**: derive it from sibling jacks using the
  same symbol in the same schematic (e.g. audio jacks: pin 3 → LIN = tip = left channel), and
  from the vendor family convention (Thonkiconn: 1 = GND/sleeve, 3 = TIP). If one contact
  (the stereo variant's ring pad) still isn't in a published table, say so and file an open
  question — don't assert the mapping.

## 📚 Citing standards (report requirement)

Any claim that rests on a standard or datasheet — MIDI TRS Type A/B, CA-033 loop spec, I²C
pull-up sizing, logic-family Vcc ranges, connector pinouts — must carry its document: **fetch
it** (never cite from memory), record **name + doc number/revision + URL + date fetched**, cite
inline at the claim, and list every source in the report's 📚 Sources section. "Per spec"
without a citation is not a source. And a cited spec can still be applied wrong — check the
numbers against the actual rail (a "5 V" current-loop calculation on a 3.3 V rail is a real
missed-from-a-previous-report error).

## Standards that decide wiring

- **MIDI over TRS**: Type A = Tip→DIN5, Ring→DIN4, Sleeve→DIN2; Type B swaps tip/ring. DIN pin 4
  is the current *source* side, pin 5 the sink; MIDI IN should be DC-isolated from ground
  (CA-033) — tying the sleeve to GND defeats the opto isolation. Get the user's A/B intent before
  calling a connector "wrong".
- I²C pull-ups, USB sense, etc.: check the module's own documentation before adding "fixes".
- **Check bus pin roles at BOTH ends of every connector.** An SDA↔SCL crossover passes DRC and
  every connectivity check; only composing symbol pin names + the vendor pad table + net
  membership proves it (the session's real adapter bug — and one the human review shipped).

## Known modules & boards

- Match against the vendor's published pinout, fetched fresh. Example that worked: the Teensy 4.x
  audio adaptor board's mapping (MCLK 23, BCLK 21, LRCLK 20, DIN 7, DOUT 8, SCK 13, MOSI 11,
  MISO 12, SDCS 10, MEMCS 6, I²C 18/19, VOL 15/A1) — the schematic matched it pin-for-pin, which
  converted a suspected interface error into a ✅ verified-good.
- MCU pin capabilities: verify ADC/PWM/UART-capable pins per family before assigning analog or
  interface nets (e.g. Teensy 4.1: A10–A13, A16, A1, A14/A15/A17 are ADC-capable; audio-library
  `AudioInputAnalog` caveats apply only to analog mic input, not I²S audio).

## Ground-truth artifacts from the user

- **Netlist (`$NETS`)**: authoritative connectivity. `--netlist` cross-checks per-pin nets;
  mismatches = parser bug or real inconsistency; unmatched refs are usually pins with no
  pin-number text in the symbol (honest gap, not an error).
- **DRC/ERC log**: floating-pin list and orphan-flag warnings must reconcile with the graph's
  👻/ lists. An exact match validates your parser; a mismatch means one of them is wrong —
  investigate before reporting anything.
- **Screenshots/images**: readable, but never the source of truth for connectivity; use them for
  intent (which stage came from where, annotations the user added).
- **BOM export** (*optional*): authoritative designator → part number + value + footprint. Use it
  to (a) plan surgical datasheet fetches per unique family — actives before passives, one table per
  family, not a scrape per instance; (b) verify each pinout against the *actual* package named in
  the footprint column; and (c) reconcile BOM ↔ sheet — every BOM line should have a symbol and
  every symbol a BOM line (`schematic_connect.py SCH.svg --json` lists the sheet's designators); a
  part on one side but not the other is a real discrepancy, not housekeeping.

## 🙋 Pushback protocol (when the user disputes a finding)

1. Re-run the exact query/command for the disputed point. Do not argue from memory.
2. If the graph/netlist/DRC says you were wrong: **say so plainly**, name the miss-mode
   ("I missed a flag placed directly on the pin — wire tracing can't see it"), and correct the
   record in the next report. This happened five times in the source session and costing
   credibility was optional every time.
3. If the evidence supports you: show the coordinates/net members and the DRC line that agree.
4. If it's a design-intent call (isolation vs ground loop, ±5 V vs 0–5 V sources, Type A vs B):
   present the trade-off and let the user choose; never file it as an error.
5. Distinguish fact (graph/netlist/DRC), inference (your electrical reasoning), and question
   (intent) in every report — see `report-template.md`.
