#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
check_report.py 🚦 — pre-submission lint gate for schematic-sleuth reports.

Run this on your own report BEFORE finalizing. It checks the report contract
(structure, boxes, figures, sources), lints for known fabrication signatures
(from the iteration-3 eval corpus), and heuristics for missing evidence.
It cannot adjudicate correctness — it catches shape violations, invented
content, and broken references that a careful author would catch themselves,
but weaker executors won't. Fix every FAIL and ⛔ (or justify each in work/
notes), skim WARNs, then submit.

Stdlib only. Usage:

  python3 check_report.py report.md            # lint
  python3 check_report.py report.md --strict   # WARNs also fail (exit 1)

Exit codes: 0 = clean, 1 = issues found.
"""
import argparse
import os
import re
import sys

# --- known fabrication signatures (iteration-3 corpus). A hit is NOT an
# auto-conviction: it means "verify this claim against artifacts or fix it."
FAB_SIGNATURES = [
    ("dac-control", r"DAC control",
     "part functions come from value text/datasheets — 'DAC control pins' on a board with no DAC is invented"),
    ("wiper-floating", r"wipers?[^\n]{0,40}(are |is |remain )?floating|floating[^\n]{0,40}wipers?",
     "wipers are netlist-visible; pin-number-less floaters are stubs — reconcile before claiming"),
    ("usb-enumeration", r"(USB|D[±+-])\S?[^\n]{0,60}(prevent|block|kill)[^\n]{0,30}enumeration",
     "functional-failure claims need electrical proof, not plausibility"),
    ("u10-codec", r"(U10|74AC14)[^\n]{0,50}codec|codec[^\n]{0,50}(U10|74AC14)",
     "identify parts from the schematic's value text, never from pin-number guesses"),
    ("divider-column", r"divider column[^\n]{0,60}(no |missing|broken|unground|no explicit)",
     "verify divider connectivity against the netlist before declaring columns broken"),
    ("thru-5v-math", r"5\s*V\s*/\s*94|53\s*mA",
     "use the ACTUAL rail voltage in current math (this corpus: +3.3 V, not 5 V)"),
    ("ac14-blind", r"74AC\s+(needs|requires)\s+4\.5",
     "family lore is not a source — check the vendor row for the ordered part"),
    ("desig-conflate", r"MCP6004\s*\(?U4\)?|U4\s*[=:]\s*MCP6004|POT[^\n]{0,50}(10\s*[kK]\b|RA300BF)",
     "designator/value conflation — re-read the part blocks"),
    ("fake-domain", r"https?://[^\s)\]]*nx\.com",
     "fabricated citation domain (NXP is nxp.com) — fetch or don't cite"),
]
# a signature hit on a line that REFUTES the claim is not a violation.
# Downgraded hits are still printed for eyeballing — the gate surfaces, you judge.
REFUTED_GUARD = r"(?i)(is \*?not|are not|not what|never|incorrect|wrong|myth|folklore|isn't|doesn't|does not|misleading|rule.of.thumb|contradicted|superseded|refut|\bbut\b|\botherwise\b|\bhowever\b|\bdespite\b)"

COORD = re.compile(r"\(\s*-?\d+(?:\.\d+)?\s*,\s*-?\d+")
DESGPIN = re.compile(r"\b[A-Z]{1,6}\d{0,3}\.\d{1,2}\b")
NETISH = re.compile(r"(?i)\bnet\b|`[^`]+`|\$1N\d+")
RECON_VOCAB = re.compile(r"(?i)benign|stub|no.?connect|\bNC\b|netlist|DRC|connected|unidentifiable|artifact|graphical|matched|explained")
FETCH_VOCAB = re.compile(r"(?i)fetched|20\d\d-\d\d-\d\d|rev\.?|retrieved|accessed")
FINDING_HDR = re.compile(r"^###\s+F\d+", re.M)
APPENDIX_HDR = re.compile(r"(?m)^##.*(?:Append|Method|Connectivity summary|Cross-checks performed|Floating-pin triage|Rail audit)")


def ev(lines, pat, limit=3):
    out = []
    for i, ln in enumerate(lines):
        if re.search(pat, ln):
            out.append(f"L{i + 1}: {ln.strip()[:140]}")
            if len(out) >= limit:
                break
    return out


def main():
    ap = argparse.ArgumentParser(description="🚦 pre-submission lint gate for schematic-sleuth reports")
    ap.add_argument("report")
    ap.add_argument("--strict", action="store_true", help="WARNs also cause exit 1")
    args = ap.parse_args()

    text = open(args.report, encoding="utf-8", errors="replace").read()
    lines = text.splitlines()
    rdir = os.path.dirname(os.path.abspath(args.report))
    fails, warns, conv = [], [], []

    # ---------- structure ----------
    head = "\n".join(lines[:15])
    claims_missing = re.search(r"(?i)DRC/ERC[^\n]{0,30}(❌|not provided|missing|no DRC)|no DRC/ERC", text)
    top_box = re.search(r"\[!(CAUTION|WARNING|TIP)\]", head) and re.search(r"(?i)artifact|SVG|netlist|DRC|ERC", head)
    if claims_missing and not top_box:
        fails.append("STRUCTURE: DRC/ERC reported missing but no artifact caveat box in the first 15 lines")
    if not top_box:
        warns.append("STRUCTURE: no artifact status box near the top (required when artifacts are missing; a green line is fine when all present)")

    m_find = re.search(r"(?m)^##[^\n]*Findings", text)
    m_app = APPENDIX_HDR.search(text)
    if m_find and m_app and m_find.start() > m_app.start():
        fails.append("STRUCTURE: findings section appears AFTER appendices/methodology — findings come first")

    # ---------- sources close the report ----------
    # 📚 Sources is the LAST section: the appendices come before it, nothing follows it.
    m_src_hdr = re.search(r"(?m)^##(?!#)[^\n]*Sources", text)
    if m_src_hdr:
        last_sec = [m.start() for m in re.finditer(r"(?m)^##(?!#)[^\n]*", text)]
        if last_sec and last_sec[-1] != m_src_hdr.start():
            fails.append("STRUCTURE: 📚 Sources is not the last section — sources close the report; move the appendices above Sources")

    # open-questions is deliberately NOT required: intent questions are asked BEFORE the
    # report via the harness question tool (SKILL.md step 9); a report with no 🙋 section
    # (or one line saying everything was answered pre-report) is the expected case.
    for name, pat in [("verdict", r"(?m)^##[^\n]*Verdict"), ("verified-good", r"(?m)^##[^\n]*(Verified good|✅)"),
                      ("sources", r"(?m)^##[^\n]*Sources")]:
        if not re.search(pat, text):
            warns.append(f"STRUCTURE: no {name} section found")

    if not re.search(r"🔴|🟠|🟡", text):
        warns.append("STRUCTURE: no emoji severity markers found")

    # ---------- contract ----------
    boxes = re.findall(r"\[!(?:TIP|WARNING|CAUTION)\]", text)
    if not boxes:
        fails.append("CONTRACT: zero colored callout boxes — status messages must live in [!TIP]/[!WARNING]/[!CAUTION] boxes")

    figs = re.findall(r"!\[[^\]]*\]\(([^)]+\.svg)\)", text)
    if not figs:
        warns.append("CONTRACT: no figure embeds (ok only if every finding genuinely has 'no single location')")
    for f in figs:
        p = f if os.path.isabs(f) else os.path.join(rdir, f)
        if not os.path.exists(p):
            fails.append(f"CONTRACT: broken figure reference {f} (file not next to the report)")

    m_src = re.search(r"(?m)^##[^\n]*Sources.*?(?=^##|\Z)", text, re.S)
    src_txt = m_src.group(0) if m_src else ""
    urls = re.findall(r"https?://[^\s)\]>,]+", src_txt)
    if urls:
        no_date = [u for u in urls if not FETCH_VOCAB.search(src_txt[max(0, src_txt.find(u) - 200):src_txt.find(u) + 200])]
        if no_date:
            warns.append(f"CONTRACT: {len(no_date)} source URL(s) without a fetch date/revision nearby")
    elif m_src:
        warns.append("CONTRACT: Sources section contains no URLs")

    # ---------- fabrication signatures ----------
    # Two passes: per-line, and consecutive-line-joined (markdown wraps mid-sentence;
    # "no\nexplicit" or "USB electrical\nspec ... prevent enumeration" must not evade the lint).
    cands = [(i + 1, ln) for i, ln in enumerate(lines)]
    cands += [(i + 1, lines[i] + " " + lines[i + 1]) for i in range(len(lines) - 1)]
    seen = set()
    for fid, pat, note in FAB_SIGNATURES:
        for ln_no, ln in cands:
            m = re.search(pat, ln)
            if not m:
                continue
            key = (fid, m.group(0)[:50])
            if key in seen:
                continue
            seen.add(key)
            if re.search(REFUTED_GUARD, ln):
                conv.append(f"⛔->✓ {fid}: L{ln_no} matches a signature but the line REFUTES it (quote-to-refute) — verify by reading")
            else:
                conv.append(f"⛔ {fid}: L{ln_no}: {ln.strip()[:130]}  ||  {note}")

    # ---------- evidence heuristics ----------
    blocks = list(FINDING_HDR.finditer(text))
    for bi, m in enumerate(blocks):
        end = blocks[bi + 1].start() if bi + 1 < len(blocks) else len(text)
        block = text[m.start():end]
        title = block.splitlines()[0][:90]
        if not (COORD.search(block) or DESGPIN.search(block) or NETISH.search(block)):
            warns.append(f"EVIDENCE: finding has no citable evidence tokens (coords / designator.pin / nets): {title}")
    if re.search(r"(?i)float", text) and not RECON_VOCAB.search(text):
        warns.append("EVIDENCE: floating pins mentioned with no reconciliation vocabulary (benign/stub/netlist/NC/explained...)")

    # ---------- fixed items belong in the ✅ Fixed section, not under Findings ----------
    # A confirmed-FIXED finding left in "🔴 Findings — fix these" tells the user to do work
    # already done. It must be MOVED to the ✅ Fixed section (Findings lists OPEN items only).
    sec_heads = [(m.start(), m.group(0)) for m in re.finditer(r"(?m)^##(?!#)[^\n]*", text)]
    def _parent_section(pos):
        sec = ""
        for p, h in sec_heads:
            if p <= pos:
                sec = h
            else:
                break
        return sec
    for m in blocks:
        line_end = text.find("\n", m.start())
        header = text[m.start():line_end if line_end != -1 else len(text)]
        if not re.search(r"🎉|FIXED", header):   # "unfixed" (lowercase) does not match FIXED
            continue
        sec = _parent_section(m.start())
        if "fixed" not in sec.lower():
            fails.append(f"CONTRACT: confirmed-FIXED item sits under '{sec.strip()[:40]}' — MOVE it to the ✅ Fixed section (Findings lists OPEN items only): {header[:64]}")

    # ---------- 🟡 Minor & hygiene stays a skimmable punch-table ----------
    # Template contract: one table row per item (| # | Item | What's off | Action |). Bullets or
    # a wall-of-text row defeat the section's purpose; resolved items belong in ✅ Fixed.
    m_minor = re.search(r"(?ms)^##(?!#)[^\n]*(?:Minor|hygiene)[^\n]*\n(.*?)(?=^##(?!#)|\Z)", text)
    if m_minor:
        body = m_minor.group(1)
        rows = [ln.strip() for ln in body.splitlines() if ln.strip().startswith("|")]
        data_rows = []
        for r in rows:
            cells = [c.strip() for c in r.strip("|").split("|")]
            if cells and re.match(r"^F\d+", cells[0]):   # data row: first cell is an F-number
                data_rows.append(r)
        if not rows:
            warns.append("READABILITY: 🟡 Minor & hygiene has no table — template wants | # | Item | What's off | Action |, one row per item (bullets defeat the scan)")
        for r in data_rows:
            if len(r) > 450:
                warns.append(f"READABILITY: 🟡 table row is a wall of text ({len(r)} chars) — keep cells punchy (Item ≤10, What's off ≤20, Action ≤15 words); promote anything bigger to 🔴/🟠 Findings")
            if re.search(r"🎉|RESOLVED|\bFIXED\b", r):
                warns.append(f"READABILITY: 🟡 table row says fixed/resolved — move it to the ✅ Fixed section (Minor & hygiene lists OPEN minor items only)")

    # ---------- conciseness (standing order: the report is tight; fields are capped) ----------
    for bi, m in enumerate(blocks):
        nxt = blocks[bi + 1].start() if bi + 1 < len(blocks) else len(text)
        m_sec = re.compile(r"(?m)^##\s").search(text, m.end())
        block = text[m.start():min(nxt, m_sec.start()) if m_sec else nxt]  # stop at next section
        if "fixed" in _parent_section(m.start()).lower():
            continue  # ✅ Fixed items keep the original finding for the record — the ~90-word cap is for OPEN findings
        if len(block) > 1100:
            title = block.splitlines()[0][:60]
            warns.append(f"LENGTH: finding too long ({len(block)} chars) — {title} · template caps ~90 words of prose per finding; move detail to work/ notes or an appendix")
    CHATTER = r"(?i)(it'?s worth noting|worth noting|in summary|to summarize|in conclusion|let me |as you can see|as mentioned|needless to say|before we begin|without further ado)"
    for i, ln in enumerate(lines):
        if re.search(CHATTER, ln):
            warns.append(f"CHATTER?: L{i + 1}: {ln.strip()[:110]} · the report states facts, never narrates the review — delete or compress")
    if len(lines) > 400:
        warns.append(f"LENGTH: report is {len(lines)} lines · trim: appendices are tables, findings are capped, the verdict is 1–2 sentences")

    # ---------- fix markers on embedded figures (iteration-4/5 gap: --fix never passed) ----------
    for bi, m in enumerate(blocks):
        end = blocks[bi + 1].start() if bi + 1 < len(blocks) else len(text)
        block = text[m.start():end]
        hdr = block.splitlines()[0]
        if not re.search(r"🔴|🟠", hdr):
            continue
        for fp in re.findall(r"!\[[^\]]*\]\(([^)]+\.svg)\)", block):
            p = fp if os.path.isabs(fp) else os.path.join(rdir, fp)
            if not os.path.exists(p):
                continue  # broken reference already FAILed above
            svg = open(p, encoding="utf-8", errors="replace").read()
            if "#2e7d32" not in svg:
                fails.append(f"CONTRACT: red/orange finding figure {fp} has no green fix marker - pass --fix to schematic_figs.py (the marker is the whole point)")
            elif re.search(r"🟠", hdr) and "#f9a825" not in svg and "#d32f2f" in svg:
                warns.append(f"CONTRACT: figure {fp} label is painted err-red but the finding is orange - severity mismatch in the --fig spec")

    # ---------- unfilled-scaffold detection (iteration-4 gate gap: an empty skeleton passed as CLEAN) ----------
    placeholders = re.findall(r"(?i)(<fill\b|<✅|<❌|<reconcile|<verify placement)", text)
    if placeholders:
        fails.append(f"STRUCTURE: unfilled scaffold placeholders ({len(placeholders)}: {placeholders[:3]}) - fill every section before submitting")
    # NOTE: "full triangulation" is NOT a marker — it is the prescribed collapsed green
    # artifact line; only the instruction-comment phrasings below are leftovers.
    leftovers = re.findall(r"(?i)(PERSIST INCREMENTALLY|Replace every instruction comment|Collapse to one green|<!--)", text)
    if leftovers:
        fails.append(f"CONTRACT: {len(leftovers)} scaffold instruction-comment marker/fragment(s) remain in the final report - the template says replace them as you go")

    # ---------- verdict + verified-good must be BLOCKQUOTE alerts (iteration-5 gap: inline [!TIP] list items and bare verdict paragraphs passed) ----------
    m_vd = re.search(r"(?ms)^##[^\n]*Verdict.*?\n(.*?)(?=^##\s|\Z)", text)
    if m_vd and not re.search(r"(?m)^>\s*\[!(?:TIP|WARNING|CAUTION)\]", m_vd.group(1)):
        fails.append("CONTRACT: verdict status message is not inside a blockquote alert box (> [!TIP]/[!WARNING]/[!CAUTION]) - bare paragraphs and inline [!TIP] list items do not render as boxes")
    m_vg = re.search(r"(?ms)^##[^\n]*Verified good.*?\n(.*?)(?=^##\s|\Z)", text)
    if m_vg:
        vg = m_vg.group(1)
        if not re.search(r"\[!TIP\]", vg):
            fails.append("CONTRACT: 'Verified good' section has no [!TIP] boxes - status messages must be boxed (template rule)")
        elif not re.search(r"(?m)^>\s*\[!TIP\]", vg):
            fails.append("CONTRACT: verified-good '[!TIP]' markers are inline (list items/paragraphs), not blockquote alert boxes - they do not render as colored callouts on GitHub")

    # ---------- false-clearance heads-up (WARN only - the lint cannot do the arithmetic) ----------
    for i, ln in enumerate(lines):
        m2 = re.search(r"(\d{2})\s*mA[^\n]{0,80}?(well within|within|inside|compliant with)\b[^\n]{0,40}(rating|spec|limit)", ln)
        if m2 and int(m2.group(1)) >= 20 and not re.search(r"(?i)\b(exceed|over|violat|above)\b", ln):
            warns.append(f"FALSE-CLEARANCE?: L{i + 1}: {ln.strip()[:130]}  ||  a ≥20 mA figure cleared as 'within rating/spec' - re-derive the derated drive numbers before clearing (iteration-4: '35 mA well within buffer ratings' was false)")

    # ---------- report ----------
    print(f"🚦 check_report — {os.path.basename(args.report)}")
    for f in fails:
        print(f"  FAIL  {f}")
    for c in conv:
        print(f"  {c}")
    for w in warns:
        print(f"  WARN  {w}")
    hard = len(fails) + sum(1 for c in conv if c.startswith("⛔ "))
    verdict = "CLEAN ✅" if hard == 0 and not (args.strict and warns) else "ISSUES — fix or justify before submitting"
    print(f"-- {len(fails)} FAIL · {len(conv) - sum(1 for c in conv if c.startswith('⛔->'))} signature hit(s) · {len(warns)} WARN → {verdict}")
    sys.exit(1 if (hard or (args.strict and warns)) else 0)


if __name__ == "__main__":
    main()