---
name: schematic-sleuth
description: >
  Review, debug, and verify electronic schematics — SVG exports from any EDA tool (EasyEDA/
  JLCEDA parsed natively; KiCad, Altium, Eagle, Fusion 360, DipTrace SVGs covered), plus
  netlists and DRC/ERC logs — using a connectivity graph instead of eyeballing. Use this
  skill whenever the user asks to review, check, debug, verify, or diff a schematic or PCB
  design, compares two schematic versions for a changelog, pastes or points at an SVG
  schematic, netlist text, DRC/ERC logs, or schematic images, or asks "why doesn't my circuit
  work" / "did I fix it right" / "is this ready for fab" — even if they never say the word
  "schematic". Produces a severity-graded, emoji-flavored report (🔴🟠🟡✅🎉).
---

# 🕵️ Schematic Sleuth

Find what is *actually* wrong in a schematic, prove it with coordinates / designators / net
names, and say so in a report the user can act on. The trap this skill exists to avoid is
eyeballing: big exports hide net flags sitting directly on pins, bridge wires, and five-unit
near-misses. In the session this skill came from, a purely visual first pass shipped five wrong
"critical" findings; the connectivity graph plus the user's netlist/DRC got it right.

## 🙈 Why eyes are not enough

- A net flag placed **directly on a pin** (no wire) is invisible to wire-following. You will
  conclude a rail is unconnected when it isn't — or worse, the reverse.
- **Zero-length "wires"** (`polyline points="X Y X Y"`) connect *nothing*. They are decoys that
  look like connections in a trace.
- A pin landing **mid-wire** (T-junction) IS connected; two wires **crossing without a junction
  dot** are NOT; two **pin bars overlapping** are NOT a connection.
- The netlist and the DRC/ERC log are **ground truth**. If the user pasted them, reconcile
  against them: a floating-pin list that matches the DRC exactly is proof the graph is right.
- When the user pushes back ("but VCC is connected!"), re-run the exact query before defending
  anything. If you were wrong, say so plainly and name the miss-mode. Trust is the deliverable.

## 🔧 Workflow — 10 steps in 5 phases (⟂ = parallelizable)

> ⚡ **Subagents are REQUIRED — this is both the rigor protocol and the speed mechanism.**
> Phases marked ⟂ run as subagents launched ALL IN ONE TURN so they execute concurrently; a
> fan-out review finishes in a fraction of the serial wall-clock time. Launching fan-out members
> one-by-one forfeits the speedup and defeats the protocol. The orchestrated structure always
> runs — only the fan-out *width* scales to the sheet (a small board may use 1–2 subsystem
> reviewers instead of 5). The sole fallback is physical: a harness with no subagent/delegation
> tools at all runs the same phases serially in one session — the red-team disproof pass remains
> mandatory. Never skip orchestration to save turns.

**Execution model — who does what, and where the speed comes from:**

| Phase | Steps | Executor | Parallelism |
|---|---|---|---|
| 1 · Intake & graph | 1–2 (+ whole-sheet pass of 3–4) | orchestrator | serial |
| 2 · Analysis fan-out ⟂ | 3–7 per subsystem | **subagents** | 1 reviewer per subsystem + 1 datasheet fetcher per part family — ONE turn |
| 3 · Cross-section reconcile | 4 (cross-section merge) | orchestrator | serial |
| 4 · Red team ⟂ | disproves the output of 3–7 | **subagent** | independent, single |
| 5 · Questions & report | 8–10 | orchestrator | serial |

Phases 1/3/5 stay with the orchestrator on purpose: one source of truth (subagents never rebuild
the graph), and cross-section claims need the full graph. The wall-clock win is Phases 2+4, where
the heavy reading happens.

### Phase 1 — Intake & graph (serial, orchestrator)

1. **🎒 Intake — the big three are REQUIRED.** SVG schematic + netlist + DRC/ERC report. If any
   is missing, your first action is to **ask for it** (once, in a single message, saying what it
   unlocks) — do not start the analysis without all three:
   - **Schematic export — an SVG, from any EDA tool** (EasyEDA/JLCEDA `.svg` parsed natively;
     other tools' SVGs follow the `references/formats.md` dialect triage). **Imagery is ALWAYS
     SVG — convert it, never attach a raster:** normalize any input with
     `python3 scripts/to_svg.py SCH.<ext>` before triage. A vector PDF converts cleanly to SVG;
     a PNG/JPEG screenshot carries no extractable netlist and **cannot** become an analyzable
     SVG, so ask for a true SVG export (every EDA tool can plot one). Never send a raster to the
     model as an image part — it trips the provider's image-count cap and media screening
     (surfacing as a misleading "content safety screening" error). Native project files are not
     schematic input.
   - **Netlist** (EasyEDA `$NETS` section or `.tel` export): ground truth for connectivity. Ends
     every "but pin X *is* connected!" argument and catches crossover/short bugs the eye
     rationalizes.
   - **DRC/ERC report** (the name varies by tool): the tool's own orphan-flag and floating-pin
     lists. Validates your graph (a matching 👻 list is proof) and surfaces pad-vs-symbol
     mismatches the graph can't see.
   - **BOM export** (*optional — the highest-leverage extra*): CSV/list from any EDA tool, giving
     authoritative designator → part number + value + **footprint**. It lets you plan surgical
     datasheet fetches per unique part family (actives before passives) and verify each pinout
     against the *actual* package — without it, parts are parsed from the SVG value text, which can
     mis-associate value and designator. See step 5 + `references/cross-checks.md`.

   The only exception: the user **explicitly confirms** proceeding without an artifact — that
   includes acknowledging the gap in their request ("no DRC this time, just review it") or their
   tool having no ERC. Then run the reduced review — but the report MUST open with a red
   `[!CAUTION]` / yellow `[!WARNING]` box stating what is missing, which verifications were
   skipped, and the confidence impact (see `report-template.md`). Also welcome when available:
   earlier versions (for diffs), the user's claimed fixes, and datasheets/standards for
   part-specific claims.
2. **🔌 Build the graph.** SVG dialect triage first (`references/formats.md`): EasyEDA/JLCEDA →
   bundled toolbox below; a *semantic* SVG from another tool → write an adapter to the documented
   contract and fixture-validate it before trusting a finding; a *plot-only* SVG (KiCad/Altium/
   Eagle exports are rendered drawings) → netlist-first review from the netlist + ERC/DRC, with
   the SVG as your orientation source. For the native dialect, run the toolbox:

   ```bash
   python3 scripts/schematic_connect.py SCH.svg                    # triage: 🚨orphans 👻floaters 🕳️stubs
   python3 scripts/schematic_connect.py SCH.svg --query 400,-670   # what net is here?
   python3 scripts/schematic_connect.py SCH.svg --region 400,800,-1130,-900
   python3 scripts/schematic_connect.py NEW.svg --diff OLD.svg     # wires/flags/noconnect/moves/text
   python3 scripts/schematic_connect.py SCH.svg --netlist nets.txt # cross-check vs $NETS
   python3 scripts/schematic_connect.py SCH.svg --bom bom.csv      # BOM ↔ sheet designators
   python3 scripts/schematic_connect.py SCH.svg --json             # machine-readable
   ```

   If it reports 0 wires/pins, the export format changed — read
   `references/easyeda-svg.md` and patch the regexes at the top of the script.

   **Export shared facts to `work/` before the fan-out:** net table, region maps, rail membership,
   and (from the BOM if provided) a unique part-family list with part numbers + footprints. One
   source of truth — subagents never rebuild or re-derive it.

### Phase 2 — Analysis fan-out ⟂ (parallel subagents, ONE turn)

The orchestrator has run steps 3–4 whole-sheet already (Phase 1). Now fan out in ONE turn: one
subagent per subsystem (power / digital-MCU / MIDI / analog-CV / connectors-interfaces) runs the
same steps 3–7 scoped to its `--region`, and — in the same fan-out — one datasheet fetcher per
unique part family from the BOM family list (regulators / logic / opto / mux / connectors), each
returning pinout tables + recommended conditions + fetched URLs scoped to that family's exact part
numbers + footprint, never the whole sheet. Every reviewer prompt carries: the skill path (the
subagent reads the doctrine itself), its `--region` scope, the shared-facts files, and the output
contract — findings to `work/subsys-<name>.md` with evidence citations (coordinates,
designator.pin, net names) for EVERY claim.

3. **🚨 Triage findings** against `references/error-classes.md` — each class has a detection
   recipe and a real example. The 🎯 near-miss hints are load-bearing: a power flag a few units
   off a pin kills a whole rail and looks fine to the eye. Then run the
   `references/best-practices.md` checklist as a second pass — it catches what the graph can't
   (missing protection, unbudgeted currents, unchecked pin roles).
4. **⚖️ Reconcile with ground truth.** Compare the 👻 list to the DRC floating-pin list and the
   🚨 list to DRC orphan-flag warnings. Every mismatch is either a parser bug (fix it) or a real
   discrepancy (investigate it). Use `--netlist` to compare per-pin nets.
5. **📡 Verify part-specific claims externally** — `references/cross-checks.md`: datasheet
   pinouts, symbol-vs-package orientation (the netlist can't show polarity!), interface standards
   (e.g. TRS MIDI Type A/B), module pinouts vs vendor docs, MCU ADC-capable pins. **If a BOM is
   available, plan the fetches from it first:** group into unique part families, fetch actives
   (ICs / opto / regulators / connectors) before passives, and use each line's footprint to verify
   the *actual* package's pinout — one surgical table per family, not a scrape per instance.
6. **🧮 Analog & budget sanity pass.** For each stage: write the transfer function from netlist
   values, check clipping against the real rails, check bias/return paths for every input and
   reference, decoupling per IC, pull-ups where switches float, source impedance into ADCs/muxes.
   **Budget every current path** — MIDI/loop outputs, LED drives, rail loads (error class 10).
   Pattern-match stages against `references/best-practices.md` §B.
7. **🆚 Versions.** `--diff old new` shows wire/flag/noconnect changes, moved pins, and the text
   multiset diff (that's where value edits like 47 Ω → 220 Ω show up). Recompute anything affected.

**Datasheet fetchers carry the top screening risk.** The harness re-sends the full history every
turn, and a large scraped payload can trip the provider's *text* content screen — a misleading
`input rejected by content safety screening` 422 that hits even with zero images (the iteration-5
datasheet subagent died exactly this way at ~135K tokens of scraped pages). Fetch surgically —
the pinout/conditions table only — write the extract to `work/ds-<family>.md` at once, and never
re-quote or re-read the raw page/PDF text into context. A fetcher that dies this way is not
retried: fall back to a serial orchestrator fetch, or relaunch a fresh fetcher seeded only with
the distilled facts.

### Phase 3 — Cross-section reconciliation (serial, orchestrator)

Cross-section reconciliation of the fan-out output — rails feeding multiple sections, bus roles at
both ends, current budgets spanning jack+driver, designator consistency, dedup, severity ordering.
Cross-section claims belong to the orchestrator: subagents must not make them without full-graph
access.

### Phase 4 — Red-team disproof ⟂ (independent subagent)

An independent subagent whose only job is to DISPROOF each finding: re-query the graph/netlist for
its evidence, check part identities against value text, check every fix against pin-tolerance
constraints, run `scripts/check_report.py`. A finding that survives gets its report slot and
figure; one that doesn't becomes a 🙋 queue item or dies. Every surviving ambiguity joins the
step 9 question queue. Iteration-3 proved single-pass adjudication misses confident lies — an
adversarial verifier with no stake in the report is the structural fix.

### Phase 5 — Questions & report (serial, orchestrator)

8. **🖼️ Figures.** For every 🔴/🟠 finding, generate an annotated crop with the figure tool —
   severity box, label, and the proposed fix marked directly on the drawing:

   ```bash
   python3 scripts/schematic_figs.py SCH.svg --out figs/ \
       --fig F1=err=280,-320 --note "F1=U8 VOUT–GND short" \
       --fix "F1=280,-300:move +3.3V flag here"
   # --auto marks every triage finding (orphans/floaters/decoys) for bulk reviews
   ```

   It prints the markdown embed line — paste it into the finding. Keep `report.md` + `figs/`
   side by side with relative paths.

   **Figure legibility is built in — don't fight it.** Two rules the tool enforces so a figure can
   never obscure what it is meant to show:
   - **Text never sits on the drawing.** All finding/fix labels are laid out in a solid caption
     MARGIN strip that lies entirely OUTSIDE the crop (the viewBox is extended to reserve it and a
     sheet-colored rect paints over it). Only thin markers stay on the drawing: the semi-transparent
     highlight box and the green fix-target circles (fix chips are x-aligned under/over their
     circle). A label must never cover a component — if a crop is so dense that no margin fits,
     widen the crop (`--fig ID=SEV@X,Y,W,H`) rather than letting text overlap parts.
   - **Opaque background.** The tool rewrites the sheet's `fillBg` to cover the whole cropped
     `viewBox`; a cropped viewBox would otherwise leave the figure TRANSPARENT, which dark-mode
     viewers paint dark and which hides the light-theme schematic's blue/navy part names.
   Labels stay compact (font scaled to crop width, capped low; deep severity-hued text on white
   chips). Output is always standalone SVG. **Never rasterize a figure to PNG/JPEG to "check" it**
   — that creates a base64 image part (provider image-cap + media-screening risk); if you must
   inspect a figure, read the SVG as text. Same rule as intake: convert any image to SVG, never a raster.

   ⚠️ **Figures follow reconciliation, not precede it.** `--auto` marks are triage INPUT, not a
   findings list: reconcile every floater against the netlist / prior DRC / pin-number text
   before promoting it, and only reconciled findings get figures. Annotated crops make false
   findings look authoritative — iteration-3 saw two runs dress fabrications in 11 and 15
   figures respectively. Floaters with no pin-number text are **"unidentifiable stubs"** —
   never invent pin identities ("wiper pin 2", "DAC control") for them.
9. **🙋 Question gate — ask BEFORE writing the report, via the harness question tool.** Collect
   every open question — intent calls ("is this isolation intentional?"), ambiguous placements,
   findings that hinge on what the user meant — and ask ALL of them in ONE harness question-tool
   call (e.g. OpenCode's `question` tool; one item per question, concrete options where you can offer them).
   A harness with no question tool? One numbered message instead. Then STOP and wait for answers.
   Answers change the report: an answered question becomes a finding, a ✅ verified-good, or is
   dropped. Only questions the user defers go into the report's 🙋 section. Never write a report
   around a question you could have asked first.
10. **📝 Report** using `references/report-template.md` — hard contract: **concise** (word caps
   per finding, no chatter — the report states facts, it never narrates the review), **findings
   FIRST** (no tables or methodology above them — those are appendices), status messages in
   **colored boxes** (green `[!TIP]` good / yellow `[!WARNING]` / red `[!CAUTION]` error),
   **a figure per 🔴/🟠 finding**, every standards/datasheet claim **cited** inline + in the
   📚 Sources section, then ✅ verified-good and 🙋 deferred questions only. **📚 Sources is
   the report's LAST section** (appendices come before it); 🟡 housekeeping lives in its own
   **Minor & hygiene** punch-table — one scannable row per item (template contract).

   **Persist incrementally — and INTERLEAVE:** start from the generated skeleton
   (`python3 scripts/schematic_connect.py SCH.svg --scaffold report.md`), then: triage →
   verdict → **per finding: write its section text, THEN generate its figure, SAVE — repeat**.
   Figures are per-finding, never batched before writing. Output-limited runs die
   mid-generation; an iteration-3 model lost runs to truncation saving *nothing*, and an
   iteration-4 model batched all five figures first and died with an unfilled skeleton —
   the figures proved its analysis was done, and none of it was saved.

   **Carryover ledger.** In fix-verification tasks and re-reviews, enumerate every known open
   item from the prior review (the user's earlier report, your earlier pass, or the task history)
   and state its CURRENT status explicitly — fixed / unchanged / worse / not-rechecked-because.
   Silence on a known open item is a miss: "make sure I didn't break anything else" includes the
   items you previously flagged. The 🆚 Since-last-pass section is the ledger's home; one row per
   prior finding. (Iteration-5, third-generation failure migration: a verify run said nothing
   about the THRU carryover its own prior pass had flagged; a review run omitted the I²C
   confirmation and every part identity. Invented defects → invented safety → silence: gates
   change what models say; only reconciliation changes what they know.)

   **Fixed items move to the ✅ Fixed section.** Anything confirmed fixed (by the user's export,
   or verified at re-review) is MOVED out of 🔴 Findings into the ✅ Fixed section — Findings
   lists OPEN items only. Each keeps its F-number (verdict/ledger cross-refs stay valid) and
   carries the fix applied + verification evidence + the original finding kept for the record.
   Prior-review carryovers confirmed fixed go to ✅ Fixed too, NOT ✅ Verified good (that section
   is for things that were never a problem). A fixed item left under "fix these" tells the user
   to do work already done — `check_report.py` flags it.

   **Gate yourself:** before finalizing, run `python3 scripts/check_report.py report.md` and fix
   every FAIL and ⛔ signature hit (or justify each in work/ notes). Read
   `references/exemplar.md` once before your first review: the gold block and the fabrication
   autopsy are the fastest calibration there is.

Guardrails: normalized coordinates throughout; every finding cites a `work/` artifact; no
parallelism for figure generation (scripts take seconds — subagent overhead exceeds the
savings).

## 🤖 Executor guidance (all models)

Iteration-3 eval runs showed exactly how reviews fail on weaker executors — template shape
without doctrine, verbosity until truncation, invention when evidence ran out. Follow these
literally:

- **Fan out to subagents in ONE turn.** Every subsystem reviewer, every datasheet fetcher, and
  the red team are subagents launched concurrently — never one-by-one. Doing parallel work
  serially is the most common orchestration failure: it multiplies wall-clock time and tempts
  you to skip the disproof pass.
- **Budget your output.** Never paste raw tool output into context or the report: redirect to
  `work/` and grep what you need. Per-finding prose ≤~90 words (the caps in `report-template.md`);
  detail lives in work notes. The same binds `webfetch`/datasheet pulls — fetch the one table you
  need, write the extract to `work/`, and let the raw page drop out of context (see the Phase 2
  screening note).
- **Persist incrementally.** `--scaffold` first; fill one section at a time; save after each.
- **Concise is the contract.** No preamble, no process narration, no restating the question, no
  summaries. Every line must change what the user does; delete the rest.
- **Evidence ladder.** Evidence (graph/netlist/DRC/datasheet) → finding. Ambiguous → 🙋 ask the
  user at the step 9 gate (harness question tool), before the report. None → silence. *A missing
  finding is recoverable; a fabricated finding costs a board respin.*
- **Unidentifiable stubs are not findings.** Floaters with no pin-number text get reconciled
  and reported as stubs — never given invented pin functions ("wiper pin 2", "DAC control").
- **Gate yourself.** `scripts/check_report.py report.md` before submitting; fix every FAIL/⛔.
- **Verification tasks lead with the verification.** If the user says "I fixed X, verify",
  the first thing in the report is whether X is really fixed.

## 🚧 Provider screening refusals — recovery & prevention

The provider screens the whole request payload (text + images) before the model runs and returns a
**deterministic** HTTP 422 `input rejected by content safety screening` — the same payload fails on
every retry. Most harnesses re-send the full history every turn, so a session that accumulates a
big/dense payload or too many images eventually gets stuck. (Datasheet-fetch specifics: the Phase 2
screening note; payload hygiene: the executor guidance above.)

- **Don't retry, and `/compact` won't help** — both re-send the same payload. Recover with a
  **fresh session** seeded only with the distilled facts (net table, rails, findings so far),
  never the raw history. **Start a fresh session per review**; don't carry payload across reviews.
- **Prevention = payload hygiene + SVG-only imagery** (intake rule): keep scraped content out of
  context and never create base64 image parts — imagery is always SVG (see `scripts/to_svg.py`).
- **If it still trips, switch models** — other models on the same endpoint often accept what this
  one refuses; for image work avoid `qwen4-35b-a3b` (4-image cap), `minimax-m3.1-flash` /
  `glm-5.3-flash` allow 8 (glm reported flaky). A non-NVIDIA provider has no such screen.

## ⚠️ Pitfalls that bite

- **Shorts hide as wires.** Query the net of a regulator output or op-amp output pin; if GND or
  the input pin appears in the same net, you found a short (session example: a stray 10-unit wire
  tying 78L33 VOUT to its GND pin while the +3.3 V flag sat on the wrong side of the output cap).
- **Floating reference = dead analog.** Op-amp non-inverting inputs, pot bottom legs, regulator
  GND pins, encoder switch commons: every one needs a return path. Query each pin's net.
- **Orientation is not in the netlist.** Diode/LED/regulator direction lives in the symbol
  graphics (triangle + bar) and pin numbering. Check against intended current flow by hand.
- **Standards decide connector wiring.** MIDI-over-TRS Type A vs B swaps tip/ring; getting it
  backwards makes an opto input dead while everything "connects". Look it up, don't guess.
- **Bus pins need role checks at BOTH ends.** SDA→SCL crossover passes DRC and every
  connectivity check; it takes composing the symbol's pin *names* + the vendor's pad table +
  the netlist to prove (session's real I²C bug — found only in eval, after the human review
  shipped).
- **Pin roles come from the datasheet, not symbol intuition.** Before claiming "output shorted to
  GND" or "input floating", confirm the pin's direction for the exact part number AND package.
  Two eval runs hallucinated defect clusters by transposing input/output pins (74AC14 gates,
  MCP6004 channels). If a finding inverts under a plausible alternative pin mapping, you found a
  role misread, not a bug (error class 11).
- **Budget every current path.** A connected, "verified-good" output can still violate its
  interface spec: 47 Ω+47 Ω on a MIDI THRU is ~10–35 mA worst case vs a 5 mA loop spec — and use
  the *derated* drive numbers at the actual rail (a 74AC14 at 3 V sources/sinks ±12 mA, not ±24).
  Arithmetic is part of the review (error class 10).
- **Check fixes for harm before proposing them.** A fix must respect pin tolerance and level
  constraints, not just connectivity: re-powering a 3.3 V buffer whose outputs feed the MCU to
  +5 V swings 5 V into non-5V-tolerant pins — a "fix" that damages the board. Iteration-3: two
  reports gave this advice; one run caught it and said "keep U10 at 3.3 V."
- **Unlabeled stubs have no pin identities.** If a floating pin carries no pin-number text in
  the symbol, it is an "unidentifiable stub" — reconcile it against the netlist (if the
  functional pins are connected, the stubs are artifacts) and say so. Iteration-3 fabrications:
  "wiper pin 2 floating", "unused DAC control pins" (no DAC exists), "USB floats prevent
  enumeration" (it was a second PHY pad pair).
- **Verify the claimed fix FIRST.** In fix-verification tasks, confirming (or refuting) the
  user's change is the primary obligation and leads the report. Iteration-3: a full-board review
  never once checked the I²C fix the task existed for.
- **Shape ≠ substance.** A report can satisfy every template rule — boxes, figures, structure,
  a Sources header — while fabricating findings (one iteration-3 run cited the skill's own
  internal files as "sources" and committed the exact near-miss trap the docs warn about).
  Only ground-truth reconciliation earns trust.
- **Don't report cosmetics as errors.** Designator suggestions and supplier-standardization
  warnings are housekeeping; say so and move on.
- **Separate fact from inference.** "Pin 5 of U10 has no driver" is fact from the graph; "the
  firmware will misbehave" is inference. Label them.

## 📚 References

- `references/formats.md` — SVG dialect triage for any tool (semantic vs plot-only), adapter
  contract + fixture recipe, netlist-first doctrine (what it can/can't conclude).
- `references/easyeda-svg.md` — EasyEDA SVG export cheat sheet (read when parsing misbehaves).
- `references/error-classes.md` — the bug-class catalog with detection recipes.
- `references/best-practices.md` — web-sourced design best-practice checklist + generic circuit-
  pattern catalog (what correct looks like / how it fails / graph visibility).
- `references/cross-checks.md` — datasheet/standards/module verification + pushback protocol.
- `references/report-template.md` — the emoji report structure, tone rules, and brevity caps.
- `references/exemplar.md` — the gold finding block + the fabrication autopsy (read once
  before your first review; the tells are the lesson).
- `scripts/schematic_connect.py` — the connectivity toolbox (usage above; `--scaffold` writes
  the incremental-persist report skeleton).
- `scripts/schematic_figs.py` — annotated SVG figure crops for reports: severity box + compact
  readable label (deep severity-hued text on a white chip) + green fix marker, over an opaque
  sheet-colored background (crop-safe); or `--auto` over every triage finding (usage in step 8).
- `scripts/check_report.py` — 🚦 pre-submission lint gate: structure, contract, fabrication
  signatures, evidence heuristics. Run it on your own report before finalizing.
