# 📝 Report template & tone

The report is the deliverable. Standing orders, in priority:

1. **Findings FIRST.** The user opened this file to see what to fix in their schematic. Nothing
   about methodology, connectivity counts, or triage tables may appear above the findings.
2. **Concise.** The user acts on this report; every line must earn its place. No preambles, no
   narration of the review, no restating the question, no summaries. The caps in this file are
   hard limits, not suggestions.
3. **Questions before the report.** Intent questions are asked to the user BEFORE writing — via
   the harness question tool (SKILL.md step 9) — because their answers shape the findings. A 🙋
   section inside the report holds only deferred/unanswered items; it is never where a question
   is first asked.
4. **Status messages live in colored boxes** — green for good, yellow for warning, red for
   error. A bare paragraph saying "decoupling looks adequate" is a template violation.
5. **Show, don't tell.** Every 🔴/🟠 finding gets an annotated SVG crop (from
   `scripts/schematic_figs.py`) with the proposed fix marked directly on the drawing.
6. **Cite every standard.** Any claim resting on a spec/datasheet carries the document —
   inline and in the 📚 Sources section.
7. **Fun: use emojis** (the user's standing order). Emojis mark severity and section type;
   they never replace evidence.

## Emoji legend

| Emoji | Meaning | | Emoji | Meaning |
|---|---|---|---|---|
| 🔴 | critical — board won't work as drawn | | 🎯 | near-miss hint from the graph |
| 🟠 | probably broken / verify intent | | 🕳️ | decoy stub (connects nothing) |
| 🟡 | minor & hygiene | | 🆚 | version diff |
| ✅ | verified good (checked, correct) | | 🔁 | netlist/DRC cross-check |
| 🎉 | fixed since last pass | | 🧮 | analog math / transfer function |
| 🚨 | orphan flag | | 🧩 | interface mapping |
| 👻 | floating pin / missing bias | | 🙋 | deferred question (asked pre-report) |
| 🔗 | short | | 🙈 | "eyes trap" warning |
| 🧭 | orientation / polarity | | ⚡ | power rail issue |
| 🎚️ | analog scaling | | 📦 | counts / summary |
| 🖼️ | figure (annotated crop) | | 📚 | cited source |

## Required structure — in THIS order

```markdown
# 🕵️ Schematic review — <board name / version>

> [!CAUTION]  ← [!WARNING] if partial
> **Artifacts:** SVG ✅ · netlist ✅/❌ · DRC/ERC ✅/❌
> <If anything was missing AND the user explicitly agreed to proceed: say what is missing,
> which verifications were skipped, and the confidence impact. If all three are present,
> this becomes one green [!TIP] line: "✅ Artifacts: SVG + netlist + DRC — full triangulation.">

## 🎯 Verdict
One or two sentences: clean or not, and the headline problems. No tables. No method.

## 🔴 Findings — fix these
**OPEN items only.** A confirmed-fixed item is MOVED to the ✅ Fixed section (below), never left
here — "fix these" that lists something already fixed tells the user to do work done. Numbered
F1, F2, … severity-ordered (🔴 → 🟠 only — 🟡 minor items live in the 🟡 Minor & hygiene
section below; this block is what must change before fab).
Every finding carries, in this order — and stays under ~90 words of prose total:

- **What & where** — ≤25 words, one sentence: designator.pin, coordinates, net names (evidence
  from graph/netlist/DRC). No narration.
- **Why it matters** — ≤20 words, one sentence: the physical consequence, with the number.
- **Fix** — ≤30 words: the exact wire/flag/value change. A harm-check caveat gets one clause.
- 🖼️ **Figure** — `![F1 — title](figs/F1.svg)`  (annotated crop, fix marked on the drawing)
- 📚 **Source** — when a standard/datasheet drives the claim: citation inline, entry in Sources

## 🟡 Minor & hygiene — housekeeping & notes   (only when 🟡 items exist)
The "not broken, but worth knowing" list — a **punch-table** you scan top to bottom. One row per
item; the **Action** column is the to-do list ("None" = note only).

| # | Item | What's off | Action |
|---|------|------------|--------|
| F6 | R18 10 kΩ on 6N139 pin 7 (VB) | <47 kΩ on pins 5–7 cuts gain (Note 4) — harmless here, ≥30× margin | Remove R18 or ≥47 kΩ; opt. 0.1 µF 8–5 📚AV02 |

- **Item** = designator/value + the issue in a phrase (≤10 words). **What's off** = the electrical
  reason + why it's only minor (≤20 words). **Action** = the fix, "Optional: …", or "None"
  (≤15 words). Keep cells punchy — long cells wrap ugly; detail lives in work/ notes.
- Citations stay inline (📚[…]) — no separate column. Cosmetic DRC infos collapse into ONE row.
- **OPEN items only** — anything resolved or fixed moves to ✅ Fixed with its F-number.

## ✅ Fixed   (only when items were fixed — by the user's export or verified at re-review)
Items that WERE findings and are now confirmed fixed — MOVED here out of 🔴 Findings. One block
per item, KEEPING the F-number (verdict/ledger cross-refs stay valid): the fix applied + the
verification evidence (netlist diff / designator / coords), then the original finding kept for the
record, under a 🎉 green [!TIP] box. Prior-review carryovers confirmed fixed go HERE too — not in
✅ Verified good, which is for things that were never a problem. A fixed item left under "fix
these" is a contract violation (`check_report.py` flags it).

## 🙋 Open questions
Only what the user deferred at the pre-report gate (SKILL.md step 9) — numbered, one line each.
All resolved? One line: "None — intent questions answered pre-report." (or drop the section).

## ✅ Verified good
Status messages in GREEN boxes (below). Include things that *looked* suspicious but weren't —
this is what proves the review had teeth.

## 🆚 Since last pass   (only when a previous version exists)
🎉 fixes confirmed, ⚠️ regressions, 🆚 diff summary — each item also may carry a figure.
**Carryover ledger:** every known open item from the prior review gets one row here with its
CURRENT status — fixed / unchanged / worse / not-rechecked-because. Silence on a known open
item is a miss (the reader remembers what you knew last time).

## 📎 Appendices — NEVER above the findings
- 📦 Connectivity summary (wire/pin counts, orphan/floating/decoy counts)
- 👻 Floating-pin triage table
- ⚡ Rail audit table
- 🔁 Cross-checks performed
- Method notes

## 📚 Sources — the LAST section of the report
Every standard/datasheet used: **name + doc number/revision + URL + date fetched**.
```

## Colored status boxes (hard requirement)

Every status/verdict message goes in a box, never a bare paragraph. GitHub alert syntax renders
as colored boxes on GitHub, VS Code, and most modern viewers:

- ✅ **good → green** `> [!TIP]`
- 🟠 **warning → yellow** `> [!WARNING]`
- 🔴 **error → red** `> [!CAUTION]`

Examples (copy the pattern exactly):

```markdown
> [!TIP]
> ✅ **Decoupling looks adequate:** one 100 nF per +3.3 V rail tap plus 10 µF bulk at each
> regulator. No rail missing its decoupling cap at the IC.
```

```markdown
> [!WARNING]
> 🟠 **THRU loop current:** worst case ≈ 35 mA (3.3 V / 94 Ω) vs the ~5 mA MIDI loop spec —
> see F1 for the fix.
```

```markdown
> [!CAUTION]
> 🔴 **U8 VOUT shorted to GND** — the +3.3 V rail is dead as drawn. See F1.
```

On renderers without alert support the leading emoji carries the semantics — always keep the
emoji **inside** the box. Boxes are for status messages; detailed findings live in the Findings
section (a box + pointer to the F-item is the right combo).

## Figures (hard requirement)

Every 🔴/🟠 finding gets an annotated crop via `scripts/schematic_figs.py`:

```bash
python3 scripts/schematic_figs.py SCH.svg --out figs/ \
    --fig F1=err=280,-320 \
    --note "F1=U8 VOUT–GND short" \
    --fix "F1=280,-300:move +3.3V flag here"
```

- The tool prints the embed line `![F1 — note](figs/F1.svg)` — paste it into the finding.
- `--auto` marks every triage finding (orphans 🔴 / floaters 🟠 / decoys) — use for bulk
  reviews and appendix figures.
- The green fix marker (circle + text) shows the proposed change **on the drawing** — the user
  sees *where* and *what* without hunting through coordinates.
- Legibility is built in: **label text never sits on the drawing** — all finding/fix text goes in
  a solid caption margin strip outside the crop, leaving only thin markers (highlight box, fix
  target circles) on the schematic, so no component is ever covered. The tool also paints an
  opaque sheet-colored background across the crop (never transparent/dark in dark-mode viewers;
  blue part names stay visible) and keeps labels compact (crop-scaled font, deep severity-hued
  text on white chips). Figures are always standalone SVG — never rasterize one to check it;
  read the SVG as text.
- Keep the report folder portable: `report.md` + `figs/` side by side, relative paths only.
- Findings without a sensible crop region (systemic issues, missing-protection classes) may
  skip the figure — say "no single location" instead of inventing coordinates.

## 🚦 Pre-submission gate

Before you call the report done:

1. `python3 scripts/check_report.py report.md` — fix every FAIL and ⛔ signature hit (or justify
   each in work/ notes); skim WARNs.
2. Checks the linter cannot do: every URL in Sources was actually **fetched** (and the domain
   resolves to the claimed org); every finding survived the evidence ladder; every fix is
   harm-checked against pin tolerance/levels; and — in fix-verification tasks — the claimed-fix
   verification **leads** the report.

## Tone rules

- **Findings first.** A connectivity table above the verdict is a bug in the report itself.
- **Evidence first.** Every 🔴/🟠 cites a designator, pin, coordinate, or net name straight
  from the graph/netlist/DRC. "Check your power section" is not a finding; "U8 pin 1 (VOUT)
  shares a net with pin 2 (GND) via wire (280,−325)→(280,−315)" is.
- **Exact fixes.** Give the wire/flag/value change to make, not a vague direction.
- **Sourced standards.** MIDI Type A/B, CA-033, I²C pull-up sizing, logic-family Vcc ranges,
  connector pinouts — fetch the document, cite name + URL (+ revision/date) inline and in
  Sources. "Per spec" without a citation is not a source.
- **Own your misses.** If a previous pass (yours or anyone's) was wrong, say it in one line
  with the miss-mode, then move on. No defensiveness, no erasing history.
- **Fact / inference / question.** Keep them visually separable: facts cite artifacts;
  inferences are labeled ("this implies…"); intent questions go to the pre-report gate (🙋).
- **Don't pad.** Cosmetic DRC infos get one line in 🟡. Zero 🔴? Say "🎉 clean" loudly in a
  green box — that's good news, celebrate it.
- **No chatter.** The report states facts; it never narrates the review. No "let me walk you
  through…", no "it's worth noting…", no process recap, no restating the user's question, no
  summaries of what was just read. If a line doesn't change what the user does, delete it.
- **Figures follow reconciliation.** Only findings that survived ground-truth checks get
  figures; never promote an unadjudicated `--auto` mark. Annotated crops amplify false
  positives — a figure makes a lie look located, not true.
- **No invented identities.** Floaters with no pin-number text are "unidentifiable stubs";
  never fabricate pin functions ("wiper", "DAC control", "codec") for them.
- **Fixes are harm-checked.** Before proposing any value/net/rail change, check it against pin
  tolerance and level constraints — connectivity-correct advice can still damage the board.
- **Fun but professional.** Emojis carry the mood; the engineering carries the trust.

## Example finding (the full contract in one block — ~70 words of prose: the cap in action)

### F1 🔗 U8 VOUT shorted to GND

🖼️ ![F1 — U8 VOUT–GND short](figs/F1.svg)

- **What & where:** wire (280,−325)→(280,−315) puts VOUT pin 1 and GND pin 2 on one net
  (`--query 280,-325` shows GND among members); the +3.3 V flag sits at (240,−325) on C2's
  *ground* side.
- **Why:** rail dead **and** regulator in current limit — everything on +3.3 V is unpowered.
- **Fix:** delete that wire; move the +3.3 V flag to (280,−325); re-add (240,−325)→(240,−315)
  so C2 becomes a proper VOUT→GND output cap — ST L78L reference design wants CIN 0.33 µF /
  COUT 0.1 µF 📚 [ST L78L datasheet](https://www.st.com/resource/datasheet/l78l-en.pdf).

> [!CAUTION]
> 🔴 **Power rail dead as drawn** — fix F1 before anything else on this board.