#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
schematic_connect.py 🕵️⚡ — connectivity toolbox for schematic SVG exports. Native dialect:
EasyEDA/JLCEDA. Other tools' SVG exports (semantic → adapter; plot-only → netlist-first):
see references/formats.md. Schematic input is SVG-only.

Why this exists: eyeballing a big schematic misses net flags sitting directly on pins,
bridge wires, and 5-unit near-misses. This script builds the connectivity graph
(wires + pins + flags + ports) with union-find and reports what the eye can't:
orphan flags, floating pins, near-miss flags, decoy stubs, net membership,
region dumps, version diffs, and netlist cross-checks.

Stdlib only. Usage:

  python3 schematic_connect.py SCH.svg                      # full triage report
  python3 schematic_connect.py SCH.svg --query 400,-670     # what net is at this point?
  python3 schematic_connect.py SCH.svg --region 400,800,-1130,-900
  python3 schematic_connect.py SCH_v3.svg --diff SCH_v2.svg # what changed?
  python3 schematic_connect.py SCH.svg --netlist netlist.txt
  python3 schematic_connect.py SCH.svg --bom bom.csv        # cross-check BOM designators vs sheet
  python3 schematic_connect.py SCH.svg --json               # machine-readable findings

EasyEDA SVG format assumptions are documented in references/easyeda-svg.md; support for
other formats is documented in references/formats.md. If it parses 0 pins/wires, the export
format changed — see those references.
"""
import argparse
import json
import os
import re
import sys
from collections import Counter, defaultdict

# ---------------------------------------------------------------- parsing ---

MARKER_RE = re.compile(r'<g c_partid="(part|netflag|netport|sheet|table)"')
PIN_RE = re.compile(
    r'<g id="([^"]+)" c_partid="part_pin" noconnect="(\d)">'
    r'<path d="M ([-\d.]+) ([-\d.]+) ([hv]) ([-\d.]+)"')
WIRE_RE = re.compile(r'<polyline([^>]*)points="([^"]+)"([^>]*)/>')
TSPAN_RE = re.compile(r'<tspan[^>]*>([^<]*)</tspan>')
TEXT80_RE = re.compile(r'<text[^>]*fill:#000080[^>]*>(.*?)</text>', re.S)
DESIG_PAT = re.compile(r'^[A-Za-z]+[0-9]*$')   # U3, C2, LED1, VOL, MIDIIN ... (values like
                                              # MCP6004T-I/SL, 33K, RA300BF never match)

def load(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read()

def key(p):
    return (round(p[0], 1), round(p[1], 1))

def parse(data, desig_hints=()):
    """Return (wires, pins). pins: dict(id, nc, x, y, kind, labels, label, desig, pinnum)."""
    blocks = []
    ms = list(MARKER_RE.finditer(data))
    for i, m in enumerate(ms):
        end = ms[i + 1].start() if i + 1 < len(ms) else len(data)
        text = data[m.start():end]
        cands = []
        for tm in TEXT80_RE.finditer(text):
            for lb in TSPAN_RE.findall(tm.group(1)):
                if DESIG_PAT.match(lb):
                    cands.append(lb)
        blocks.append((m.group(1), m.start(), end, cands))

    def block_of(pos):
        kind, cands = None, []
        for k, s, e, c in blocks:
            if s <= pos < e:
                kind, cands = k, c
        desig = None
        if desig_hints:
            hit = [c for c in cands if c in desig_hints]
            if len(hit) == 1:
                desig = hit[0]
        if desig is None and cands:
            desig = cands[-1]
        return kind, desig

    wires = []
    for m in WIRE_RE.finditer(data):
        if 'c_partid="wire"' in m.group(1) + m.group(3):
            nums = [float(x) for x in m.group(2).split()]
            wires.append(list(zip(nums[0::2], nums[1::2])))

    pins = []
    for m in PIN_RE.finditer(data):
        kind, desig = block_of(m.start())
        x, y = float(m.group(3)), float(m.group(4))
        end = data.find('</g>', m.end())
        chunk = data[m.end():end if end != -1 else m.end() + 400]
        labels = TSPAN_RE.findall(chunk)
        label = None
        if kind in ("netflag", "netport"):
            tm = TSPAN_RE.search(data[m.end():m.end() + 900])
            label = tm.group(1) if tm else None
        pinnum = labels[-1] if labels else None   # last label = pin number when present
        pins.append(dict(id=m.group(1), nc=int(m.group(2)), x=x, y=y, kind=kind,
                         labels=labels, label=label, desig=desig, pinnum=pinnum))
    return wires, pins

# ------------------------------------------------------------ connectivity ---

def on_segment(p, a, b, tol=0.05):
    px, py = p; ax, ay = a; bx, by = b
    cross = (bx - ax) * (py - ay) - (by - ay) * (px - ax)
    dot = (px - ax) * (bx - ax) + (py - ay) * (by - ay)
    len2 = (bx - ax) ** 2 + (by - ay) ** 2
    if len2 == 0:
        return abs(cross) < tol and abs(px - ax) < tol and abs(py - ay) < tol
    if dot < -tol or dot > len2 + tol:
        return False
    return abs(cross) / (len2 ** 0.5) < tol

class Graph:
    def __init__(self, wires, pins):
        self.wires, self.pins = wires, pins
        self.parent = {}
        self.elems = defaultdict(list)   # point -> [desc,...]
        self.segs = []                   # (ka, kb) real wire segments
        self.stubs = []                  # zero-length wire points (connect NOTHING)
        for w in wires:
            ks = [key(p) for p in w]
            if len(ks) < 2 or len(set(ks)) == 1:
                self.stubs.append(ks[0])
                continue
            for i in range(len(ks) - 1):
                self.union(ks[i], ks[i + 1])
                self.segs.append((ks[i], ks[i + 1]))
            for k in set(ks):
                self.elems[k].append(("wire", str(w)))
        for p in pins:
            k = key((p["x"], p["y"]))
            self.elems[k].append((p["kind"], p.get("label") or p["labels"][:2], p["id"]))
            for a, b in self.segs:
                if on_segment(k, a, b):
                    self.union(k, a)
                    self.union(k, b)

    def find(self, x):
        self.parent.setdefault(x, x)
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[ra] = rb

    def touches(self, k, exclude_id=None):
        n_pins = sum(1 for p in self.pins
                     if key((p["x"], p["y"])) == k and p["id"] != exclude_id)
        has_wire = any(on_segment(k, a, b) for a, b in self.segs)
        return n_pins > 0 or has_wire

    def net_label(self, k):
        r = self.find(k)
        labels = set()
        for kk in self.elems:
            if self.find(kk) == r:
                for e in self.elems[kk]:
                    if e[0] in ("netflag", "netport") and e[1]:
                        labels.add(str(e[1]))
        return "/".join(sorted(labels)) if labels else "?"

    def members(self, k, limit=40):
        r = self.find(k)
        out = []
        for kk in self.elems:
            if self.find(kk) == r:
                for e in self.elems[kk]:
                    if e[0] == "wire":
                        continue
                    out.append(f"{e[0]} {e[1]!r} @{kk}")
        seen, dd = set(), []
        for d in out:
            if d not in seen:
                seen.add(d); dd.append(d)
        return dd[:limit]

    def endpoints(self):
        eps = set()
        for a, b in self.segs:
            eps.add(a); eps.add(b)
        for p in self.pins:
            eps.add(key((p["x"], p["y"])))
        return eps

# --------------------------------------------------------------- findings ---

def triage(g, radius=12.0):
    orphans, floatings, nearmiss = [], [], []
    eps = list(g.endpoints())
    for p in g.pins:
        k = key((p["x"], p["y"]))
        if g.touches(k, exclude_id=p["id"]):
            continue
        if p["kind"] in ("netflag", "netport"):
            orphans.append(p)
        elif p["kind"] == "part" and p["nc"] == 0:
            floatings.append(p)
        near = sorted(((abs(a[0] - k[0]) + abs(a[1] - k[1]), a)
                       for a in eps if a != k), key=lambda t: t[0])[:3]
        nearmiss.append((p, [(round(d, 1), a) for d, a in near if d <= radius]))
    decoys = []
    for k in set(g.stubs):
        n_pins = sum(1 for p in g.pins if key((p["x"], p["y"])) == k)
        if n_pins <= 1 and not any(on_segment(k, a, b) for a, b in g.segs):
            decoys.append(k)
    return orphans, floatings, nearmiss, decoys

def fmt_pin(p):
    who = f"{p['desig']}.{p['pinnum']}" if p.get("desig") and p.get("pinnum") \
        else (p["desig"] or p["id"])
    lbl = p.get("label") or (p["labels"][:2] if p["labels"] else "")
    return f"{who} lbl={lbl} @({p['x']},{p['y']})"

# ---------------------------------------------------------------- netlist ---

def parse_netlist(text):
    """Parse an EasyEDA $NETS section: 'NET' ; P1.n P2.n ... or unquoted NET ; ...
    (trailing ',' = continuation). Exports mix quoted and unquoted names, and
    sometimes switch mid-file — split on the first ';' and strip quotes if present."""
    nets = {}
    m = re.search(r"\$NETS(.*?)(\$[A-Z_]+|\Z)", text, re.S)
    body = m.group(1) if m else text
    cur = None
    for raw in body.splitlines():
        line = raw.strip()
        if not line:
            continue
        if ";" in line:
            head, rest = line.split(";", 1)
            name = head.strip()
            if len(name) >= 2 and name.startswith("'") and name.endswith("'"):
                name = name[1:-1]
            if name:
                cur = name
        else:
            rest = line
        if cur is None:
            continue
        for tok in rest.split():
            tok = tok.strip(",")
            if tok and "." in tok:
                nets[tok] = cur
    return nets

def crosscheck(g, nets):
    hints = set(ref.split(".")[0] for ref in nets)
    mism, unmapped, missing = [], 0, []
    svgmap = {}
    for p in g.pins:
        if p["kind"] != "part" or not p.get("desig") or not p.get("pinnum"):
            unmapped += 1
            continue
        svgmap[f"{p['desig']}.{p['pinnum']}"] = g.net_label(key((p["x"], p["y"])))
    for ref, net in nets.items():
        if ref not in svgmap:
            missing.append(ref)
            continue
        got = svgmap[ref]
        if got != "?" and net not in got.split("/") and got != net:
            mism.append((ref, net, got))
    return mism, unmapped, missing

# ------------------------------------------------------------------- diff ---

def diff(old_data, new_data):
    wa, pa = parse(old_data)
    wb, pb = parse(new_data)
    def sig(w):
        return tuple(sorted(key(p) for p in w))
    sa, sb = set(sig(w) for w in wa), set(sig(w) for w in wb)
    out = {"wires_only_new": [w for w in wb if sig(w) not in sa],
           "wires_only_old": [w for w in wa if sig(w) not in sb]}
    def psig(p):
        return (p["kind"], str(p.get("label")), key((p["x"], p["y"])))
    fa = set(psig(p) for p in pa if p["kind"] != "part")
    fb = set(psig(p) for p in pb if p["kind"] != "part")
    out["flags_only_new"] = [f"{p['kind']} {p.get('label')} @({p['x']},{p['y']})"
                             for p in pb if p["kind"] != "part" and psig(p) not in fa]
    out["flags_only_old"] = [f"{p['kind']} {p.get('label')} @({p['x']},{p['y']})"
                             for p in pa if p["kind"] != "part" and psig(p) not in fb]
    na = {p["id"]: p["nc"] for p in pa if p["kind"] == "part"}
    nb = {p["id"]: p["nc"] for p in pb if p["kind"] == "part"}
    out["nc_changes"] = {k: (na.get(k), nb.get(k))
                         for k in set(na) | set(nb) if na.get(k) != nb.get(k)}
    xa = {p["id"]: key((p["x"], p["y"])) for p in pa if p["kind"] == "part"}
    xb = {p["id"]: key((p["x"], p["y"])) for p in pb if p["kind"] == "part"}
    out["pins_moved"] = {k: (xa.get(k), xb.get(k))
                         for k in set(xa) | set(xb) if xa.get(k) != xb.get(k)}
    ta = Counter(TSPAN_RE.findall(old_data))
    tb = Counter(TSPAN_RE.findall(new_data))
    out["text_only_new"] = dict(tb - ta)
    out["text_only_old"] = dict(ta - tb)
    return out

# --------------------------------------------------------------- scaffold ---

def write_scaffold(path, svg, wires, pins, orphans, floatings, nearmiss, decoys):
    """Incremental-persist report skeleton: pre-filled appendices + instruction comments."""
    near_of = {id(p): near for p, near in nearmiss}
    rows = []
    for p in floatings:
        d = p.get("desig") or "?"
        pn = p.get("pinnum")
        pin = f"{d}.{pn}" if pn else f"{d} · UNLABELED stub"
        near = near_of.get(id(p)) or []
        hint = f"near-miss {near[0][0]} @({near[0][1][0]:.0f},{near[0][1][1]:.0f})" if near else "—"
        rows.append(f"| {pin} | ({p['x']:.0f},{p['y']:.0f}) | {hint} | <reconcile → benign stub / NC / finding> |")
    flop_table = "\n".join(rows) if rows else "| — | — | — | none 🎉 |"
    orphan_rows = "\n".join(
        f"| {p.get('label') or '?'} | ({p['x']:.0f},{p['y']:.0f}) | <verify placement> |"
        for p in orphans) or "| — | — | none 🎉 |"
    base = os.path.basename(svg)
    scaffold = f"""# 🕵️ Schematic review — {base}

<!--
  PERSIST INCREMENTALLY + INTERLEAVE: this skeleton is crash insurance. Triage -> verdict ->
  then PER FINDING: write its section text, THEN generate its figure, SAVE. Never batch
  figures before writing. Replace every instruction comment as you go. Before submitting:
      python3 scripts/check_report.py <this file>     (fix every FAIL / ⛔; save output to work/)
  Doctrine: references/exemplar.md — read once. Evidence ladder: evidence -> finding,
  ambiguous -> ask the user at the step 9 gate (harness question tool, BEFORE this report),
  none -> silence. Unidentifiable stubs are NOT findings. Brevity: fields are capped - no chatter.
-->

> [!WARNING]
> **Artifacts:** SVG ✅ · netlist <✅/❌> · DRC/ERC <✅/❌>
<!-- Missing anything (and the user confirmed)? Keep this box; list skipped verifications +
     confidence impact. All present? Collapse to one green [!TIP]: "✅ Artifacts: SVG + netlist
     + DRC — full triangulation." -->

## 🎯 Verdict
<!-- 1–2 sentences: clean or not; headline problems. No tables, no method. -->

## 🔴 Findings — fix these
<!-- One "### F<n> <emoji> <title>" per finding, severity-ordered. Each carries, in this order
     (<= ~90 words of prose TOTAL): What & where (<=25 words: designator.pin + coords + nets)
     · Why (<=20 words, one sentence) · Fix (<=30 words, HARM-CHECKED against pin tolerance/
     levels) · 🖼️ figure · 📚 source. No chatter - facts only.
     Figures:  python3 scripts/schematic_figs.py {base} --out figs/ --fig F1=err=X,Y[,W,H] --note "F1=…" [--fix "F1=X,Y:text"]
     ⚠️ The appendix stubs below are TRIAGE INPUT, not findings — reconcile each first.
     Fix-verification task? The claimed-fix verification LEADS this section. -->

## 🟡 Minor & hygiene — housekeeping & notes   <!-- delete the section if there are no 🟡 items -->
<!-- A punch-TABLE (one row per item), NOT bullets. Item = desig/value + issue (<=10 words) ·
     What's off = electrical reason + why it's only minor (<=20 words) · Action = the fix,
     "Optional: ...", or "None" (<=15 words). Keep cells punchy — they wrap ugly when long.
     Citations inline (📚[...]). Cosmetic DRC infos collapse into ONE row. Resolved/fixed items
     move to the ✅ Fixed section. A row bigger than ~3 lines is a 🔴/🟠 finding in disguise. -->

| # | Item | What's off | Action |
|---|------|------------|--------|

## 🙋 Open questions
<!-- ONLY items the user deferred at the pre-report gate (SKILL.md step 9, harness question
     tool) - numbered, one line each. All resolved? Write: None - intent questions answered
     pre-report. -->

## ✅ Verified good
<!-- Every status message in a > [!TIP] green box. Include things that looked suspicious but aren't. -->

## 🆚 Since last pass   <!-- delete this section if there is no previous version -->
<!-- 🎉 fixes confirmed / ⚠️ regressions / 🆚 diff summary -->

## 📎 Appendices
### 📦 Connectivity summary
- {len(wires)} wires · {len(pins)} pins · 🚨 {len(orphans)} orphan(s) · 👻 {len(floatings)} floating pin(s) · 🕳️ {len(decoys)} decoy stub(s)
- Netlist cross-check: <fill: N refs / M mismatches / K unmatched> · DRC reconciliation: <fill, or "skipped — no DRC provided">

### 🚨 Orphan flags
| Flag | Coords | Verdict |
|---|---|---|
{orphan_rows}

### 👻 Floating-pin triage (pre-filled — RECONCILE every row before anything becomes a finding)
| Pin | Coords | Near-miss hint | Verdict |
|---|---|---|---|
{flop_table}

### ⚡ Rail audit
<!-- fill: rail / source / key loads / decoupling / notes -->

### 🔁 Cross-checks performed
<!-- fill: each check performed + its result -->

## 📚 Sources   ← LAST section of the report (appendices come before it)
<!-- Every FETCHED document: name + revision + URL + (fetched date). Internal files are NOT
     sources. Never cite from memory; verify the domain resolves to the claimed org. -->
"""
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(scaffold)


_DESIG_TOKEN = re.compile(r'^[A-Za-z]{1,4}\d+[A-Za-z0-9]*$')


def _designator_tokens(cell):
    """Split a BOM cell that may hold several designators ('R1,R2 R3') and keep
    designator-shaped tokens. Only ever called on the identified designator
    column, so value-column part numbers never reach it."""
    out = set()
    for tok in re.split(r'[,\s;/]+', cell):
        tok = tok.strip()
        if tok and _DESIG_TOKEN.match(tok):
            out.add(tok)
    return out


def parse_bom_designators(text):
    """Best-effort designator extraction from a BOM export (CSV/list).
    Returns (designators:set, confident:bool). confident=False means no
    designator column could be identified, so the result is NOT authoritative
    and callers must not report BOM->sheet gaps from it."""
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        return set(), False
    header_re = re.compile(r'desig|ref\b|reference|item|component', re.I)
    split_re = re.compile(r'[,\t;]')
    for i, ln in enumerate(lines[:6]):
        cells = split_re.split(ln)
        if len(cells) < 2:
            continue
        for idx, cell in enumerate(cells):
            if header_re.search(cell):
                desigs = set()
                for row in lines[i + 1:]:
                    rc = split_re.split(row)
                    if idx < len(rc):
                        desigs |= _designator_tokens(rc[idx])
                if desigs:
                    return desigs, True
    return set(), False


# ------------------------------------------------------------------- main ---

def main():
    ap = argparse.ArgumentParser(
        description="🕵️ Schematic connectivity toolbox (EasyEDA SVG native; formats.md for the rest)")
    ap.add_argument("schematic", help="schematic export — EasyEDA/JLCEDA SVG natively; "
                                      "other tools: references/formats.md (adapter or netlist-first)")
    ap.add_argument("--query", metavar="X,Y", help="print net membership at a point")
    ap.add_argument("--region", metavar="X0,X1,Y0,Y1", help="dump wires/flags/pins in a box")
    ap.add_argument("--diff", metavar="OTHER.svg", help="diff: what changed INTO this file")
    ap.add_argument("--netlist", metavar="TXT", help="cross-check against a $NETS netlist")
    ap.add_argument("--bom", metavar="FILE", help="cross-check BOM designators against the sheet")
    ap.add_argument("--radius", type=float, default=12.0, help="near-miss radius (default 12)")
    ap.add_argument("--scaffold", metavar="OUT.md",
                    help="write an incremental-persist report skeleton (pre-filled appendices + "
                         "instruction comments) to OUT.md instead of printing triage")
    ap.add_argument("--json", action="store_true", help="machine-readable findings")
    ap.add_argument("--quiet", action="store_true", help="only 🚨/ sections")
    args = ap.parse_args()

    data = load(args.schematic)
    head = data[:2000].lstrip()
    is_svg = (args.schematic.lower().endswith(".svg")
              or head.startswith(("<svg", "<?xml")) or "<svg" in head)
    if not is_svg:
        print("🗂️ Not an SVG file — schematic input is SVG-only for this toolbox.")
        print("   Ask for an SVG export (any EDA tool can plot one), or run the netlist-first")
        print("   review from the netlist + ERC/DRC report. See references/formats.md.")
        print("   Exiting without guessing at unknown geometry.")
        sys.exit(2)
    hints = ()
    if args.netlist:
        hints = tuple(set(r.split(".")[0] for r in parse_netlist(load(args.netlist))))
    wires, pins = parse(data, hints)
    g = Graph(wires, pins)
    orphans, floatings, nearmiss, decoys = triage(g, args.radius)

    if not wires and not pins:
        print("🤔 parsed 0 wires/pins — this export format may differ from EasyEDA SVG;"
              " see references/easyeda-svg.md (patch the regexes) or references/formats.md (adapter)")

    if args.scaffold:
        write_scaffold(args.scaffold, args.schematic, wires, pins, orphans, floatings, nearmiss, decoys)
        print(f"📝 scaffold → {args.scaffold}  ({len(wires)} wires, {len(pins)} pins, "
              f"{len(orphans)} orphans, {len(floatings)} floaters, {len(decoys)} decoys pre-filled)")
        print("   fill findings incrementally (save after each section); "
              "gate with scripts/check_report.py before submitting")
        return

    if args.json:
        print(json.dumps({
            "counts": {"wires": len(wires), "pins": len(pins),
                       "orphans": len(orphans), "floating": len(floatings),
                       "decoys": len(decoys)},
            "orphans": [fmt_pin(p) for p in orphans],
            "floating": [fmt_pin(p) for p in floatings],
            "decoys": [str(k) for k in decoys],
        }, indent=1))
        return

    print(f"📦 {len(wires)} wires, {len(pins)} pins")
    if not args.quiet and decoys:
        print(f"🕳️  {len(decoys)} decoy stub(s) — zero-length wires that connect nothing:")
        for k in decoys:
            holders = [fmt_pin(p) for p in g.pins if key((p['x'], p['y'])) == k]
            print(f"     @{k} holders={holders}")
    if orphans:
        print(f"🚨 {len(orphans)} orphan flag/port(s) — touching NOTHING:")
        for p, near in nearmiss:
            if p in orphans:
                print(f"     {fmt_pin(p)}")
                for d, a in near:
                    print(f"        🎯 near-miss {d} away @{a}")
    else:
        print("🚨 no orphan flags/ports 🎉")
    if floatings:
        print(f"👻 {len(floatings)} floating component pin(s), noconnect=0:")
        for p, near in nearmiss:
            if p in floatings:
                print(f"     {fmt_pin(p)}")
                for d, a in near:
                    print(f"        🎯 near-miss {d} away @{a}")
    else:
        print("👻 no floating pins 🎉")

    if args.query:
        x, y = (float(v) for v in args.query.split(","))
        k = key((x, y))
        print(f"🧵 net @ ({x},{y}) = {g.net_label(k)}")
        for mline in g.members(k):
            print("     ", mline)
    if args.region:
        x0, x1, y0, y1 = (float(v) for v in args.region.split(","))
        print(f"🗺️  region x[{x0},{x1}] y[{y0},{y1}]")
        for w in wires:
            xs = [p[0] for p in w]; ys = [p[1] for p in w]
            if min(xs) >= x0 and max(xs) <= x1 and min(ys) >= y0 and max(ys) <= y1:
                print("   wire", w)
        for p in pins:
            if x0 <= p["x"] <= x1 and y0 <= p["y"] <= y1:
                print(f"   ({p['x']},{p['y']}) {p['kind']} nc={p['nc']} "
                      f"lbl={p.get('label') or p['labels']}")
    if args.netlist:
        nets = parse_netlist(load(args.netlist))
        mism, unmapped, missing = crosscheck(g, nets)
        print(f"🔁 netlist cross-check: {len(nets)} pin refs; {unmapped} svg pins unmappable "
              f"(no pin-number text); {len(missing)} netlist refs unmatched; {len(mism)} mismatches")
        for ref, net, got in mism[:40]:
            print(f"     ⚠️  {ref}: netlist={net} svg={got}")
        for ref in missing[:20]:
            print(f"     ❓ unmatched (likely no pin-number text in symbol): {ref}")
    if args.bom:
        bom_text = load(args.bom)
        sheet_desigs = sorted({p["desig"] for p in pins
                               if p["kind"] == "part" and p.get("desig")})
        missing_in_bom = [d for d in sheet_desigs
                          if not re.search(r'(?<![A-Za-z0-9])' + re.escape(d) + r'(?![A-Za-z0-9])',
                                           bom_text)]
        bom_desigs, confident = parse_bom_designators(bom_text)
        print(f"🧾 BOM cross-check: {len(sheet_desigs)} sheet designators; BOM designator column "
              + ("found" if confident else "NOT identified (BOM->sheet skipped)"))
        if missing_in_bom:
            print(f"   ⚠️  {len(missing_in_bom)} sheet part(s) NOT in the BOM: "
                  + ", ".join(missing_in_bom))
        else:
            print("   ✅ every sheet designator appears in the BOM")
        if confident:
            sheet_set = set(sheet_desigs)
            missing_in_sheet = sorted(d for d in bom_desigs if d not in sheet_set)
            if missing_in_sheet:
                print(f"   ⚠️  {len(missing_in_sheet)} BOM line(s) NOT on the sheet: "
                      + ", ".join(missing_in_sheet))
            else:
                print("   ✅ every BOM designator has a symbol on the sheet")
        else:
            print("   ❓ BOM->sheet not checked: no designator column identified — review the "
                  "BOM header manually (the sheet->BOM direction above is still authoritative)")
    if args.diff:
        d = diff(load(args.diff), data)
        print(f"🆚 diff {args.diff} -> {args.schematic}")
        print(f"   wires only in new: {len(d['wires_only_new'])}; "
              f"only in old: {len(d['wires_only_old'])}")
        for w in d["wires_only_new"]:
            print("     +", w)
        for w in d["wires_only_old"]:
            print("     -", w)
        print("   flags/ports only in new:", d["flags_only_new"])
        print("   flags/ports only in old:", d["flags_only_old"])
        print("   noconnect changes (old->new):", d["nc_changes"])
        print(f"   pins moved: {len(d['pins_moved'])}")
        print("   text only in new:", d["text_only_new"])
        print("   text only in old:", d["text_only_old"])

if __name__ == "__main__":
    main()
