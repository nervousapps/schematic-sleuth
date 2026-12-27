#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
schematic_figs.py 🖼️ — annotated SVG figure crops for schematic-sleuth reports.

Every finding in a report should SHOW the user where it is and where the fix goes.
This tool crops the schematic SVG around a finding, draws a severity-colored
highlight box + label, optional green fix markers, and emits a standalone SVG
plus the markdown embed line. Stdlib only. Schematic input: SVG (EasyEDA/JLCEDA
dialect for --auto triage marks; any SVG works for manual boxes — the crop is
just a viewBox window onto the original drawing).

Labels NEVER cover the drawing. All finding/fix text is laid out in a solid
MARGIN strip that sits entirely OUTSIDE the crop: the viewBox is extended to
reserve the strip and a sheet-colored rect is painted over it, so no sheet
content shows behind the text and no component is ever hidden. Only the thin
markers — the semi-transparent highlight box and the green fix target circles —
are drawn on the crop itself; fix chips are x-aligned under/over their marker
and colored to match. Label font is scaled to the CROP WIDTH (not the box
height) and capped low, so a label reads as an annotation and never out-sizes
the schematic's own text. Label TEXT uses deep, readable severity colors
(TEXT_COLORS) on white chips; boxes/marker strokes keep the COLORS hues.

Background: the source sheet's <rect id="fillBg"> is anchored at the ORIGINAL
sheet origin with width/height="100%". Cropping translates the viewBox, so
that rect no longer covers the crop window and the figure would render on a
TRANSPARENT background — which dark-mode viewers paint dark, making the
light-theme schematic (black/navy/blue/green on cream) look dark and hiding
the blue component names. fig_svg() therefore REWRITES the background rect to
explicitly cover the final (margin-extended) viewBox, preserving its fill.

Usage:

  # auto-mark every triage finding (orphans 🔴, floaters/decoys 🟠)
  python3 schematic_figs.py SCH.svg --out figs/ --auto

  # manual findings (region = center X,Y or center X,Y,W,H in user units)
  python3 schematic_figs.py SCH.svg --out figs/ \
      --fig F1=err=280,-320 \
      --note F1="U8 VOUT shorted to GND" \
      --fig F2=warn=1420,-885,120,90 \
      --note F2="THRU 47+47 ohm: ~35 mA worst case vs 5 mA spec" \
      --fix F2=1455,-845:"R20/R24 -> 220-330 ohm"

  Prints one markdown embed line per figure:  ![F1 — note](figs/F1.svg)

Options:
  --pad N     grow every box N user units per side (default 60)
  --scale S   output pixels per user unit (default 2)
  --radius R  near-miss radius for --auto (default 12, same as the toolbox)
"""
import argparse
import os
import re
import sys
from xml.dom import minidom
from xml.sax.saxutils import escape

COLORS = {"err": "#d32f2f", "warn": "#f9a825", "good": "#2e7d32", "fix": "#2e7d32"}
# Deep, readable text fills for the white label chips (severity-hued, not neon:
# a bright fill on white reads as garish and low-contrast at report size).
TEXT_COLORS = {"err": "#c62828", "warn": "#e65100", "good": "#2e7d32", "fix": "#2e7d32"}
DEFAULT_BG = "#FFFCF8"  # EasyEDA sheet cream; used when the source has no fillBg.
SEV_EMOJI = {"err": "🔴", "warn": "🟠", "good": "✅", "fix": "🟢"}


def load(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def svg_frame(data):
    """Return (root_tag, viewBox tuple) from the source SVG."""
    m = re.search(r"<svg\b[^>]*>", data)
    if not m:
        sys.exit("🗂️ not an SVG file — schematic input is SVG-only (see references/formats.md)")
    root = m.group(0)
    vb = re.search(r'viewBox="([-\d.eE]+)[ ,]+([-\d.eE]+)[ ,]+([-\d.eE]+)[ ,]+([-\d.eE]+)"', root)
    if vb:
        box = tuple(float(g) for g in vb.groups())
    else:  # fallback: assume origin-based extent from width/height
        w = re.search(r'width="([\d.eE]+)"', root)
        h = re.search(r'height="([\d.eE]+)"', root)
        box = (0.0, 0.0, float(w.group(1)) if w else 1000.0, float(h.group(1)) if h else 1000.0)
    return m, root, box


CHAR_W = 0.62  # conservative bold-sans advance width, per unit of font size


def est_w(text, fs):
    """Estimated rendered width of bold text (emoji/glyphs > U+2500 count as 2)."""
    units = sum(2 if ord(c) > 0x2500 else 1 for c in text)
    return units * fs * CHAR_W


def wrap_text(text, fs, max_w):
    """Greedy width-based word wrap; hard-splits tokens wider than max_w."""
    lines = []
    for para in text.split("\n"):
        cur = ""
        for wd in para.split():
            cand = f"{cur} {wd}".strip()
            if not cur or est_w(cand, fs) <= max_w:
                cur = cand
            else:
                lines.append(cur)
                cur = wd
        if cur:
            lines.append(cur)
    out = []
    for ln in lines:
        w_ln = est_w(ln, fs)
        while w_ln > max_w and len(ln) > 1:  # hard-split an overlong token
            cut = max(1, int(round(len(ln) * max_w / w_ln)))
            out.append(ln[:cut])
            ln = ln[cut:]
            w_ln = est_w(ln, fs)
        out.append(ln)
    return out or [""]


def chip(cx, baseline, line, fs, color, anchor="middle", text_color=None):
    """White-bg + thin colored-border chip behind one wrapped text line.

    Compact proportions (tight padding, 1-unit border, small radius) so the
    label reads as a neat annotation rather than a heavy banner.
    """
    tw = est_w(line, fs)
    pad = fs * 0.30
    if anchor == "middle":
        rx = cx - tw / 2 - pad
    elif anchor == "end":
        rx = cx - tw - pad
    else:
        rx = cx - pad
    return (f'<rect x="{rx:.1f}" y="{baseline - fs * 1.0:.1f}" width="{tw + 2 * pad:.1f}" '
            f'height="{fs * 1.35:.1f}" fill="white" fill-opacity="0.95" stroke="{color}" '
            f'stroke-width="1" rx="3"/>'
            f'<text x="{cx:.1f}" y="{baseline:.1f}" text-anchor="{anchor}" font-family="sans-serif" '
            f'font-size="{fs:.1f}" font-weight="bold" fill="{text_color or color}">{escape(line)}</text>')


def fig_svg(data, frame, box_crop, marks, scale):
    """Build a standalone cropped SVG: source content (viewBox window) + overlays.

    Labels NEVER sit on the drawing. All finding/fix text is laid out in a solid
    MARGIN strip that lies entirely OUTSIDE the crop: the viewBox is extended to
    reserve the strip and a sheet-colored rect is painted over it, so no sheet
    content shows behind the text and no component is ever covered. Only the thin
    annotation markers — the semi-transparent highlight box and the fix target
    circles — are drawn on the crop itself. The source fillBg is rewritten to
    cover the final viewBox so the figure is never transparent (which would look
    dark in dark-mode viewers and hide the blue/navy part names).
    """
    m, root, _ = frame
    mk = marks[0]
    bx, by, bw, bh = box_crop

    # The sheet's own background color — margin strip + coverage rect.
    mbg_src = re.search(r'<rect[^>]*\bid="fillBg"[^>]*/>', data)
    bg_fill = DEFAULT_BG
    if mbg_src:
        mf = re.search(r'\bfill="([^"]+)"', mbg_src.group(0))
        if mf and mf.group(1).lower() not in ("none", ""):
            bg_fill = mf.group(1)

    color = COLORS[mk["sev"]]
    rx, ry, rw, rh = mk["box"]          # highlight box (drawn on the crop)

    # --- typography: label font scales with the CROP WIDTH (sheet text ~9 units) ---
    vw = bw
    fs = max(9.0, min(15.0, vw * 0.05))
    text = f'{SEV_EMOJI.get(mk["sev"], "")} {mk["id"]}: {mk["note"]}'.strip()
    lines = wrap_text(text, fs, vw * 0.92)
    while len(lines) > 3 and fs > 8.0:
        fs = max(8.0, fs * 0.88)
        lines = wrap_text(text, fs, vw * 0.92)
    line_h = fs * 1.5
    ffs = max(8.0, fs * 0.85)
    fline_h = ffs * 1.45

    # --- fix chips: wrapped, x-aligned near their marker (clamped inside crop) ---
    fix_items = []
    for fx, fy, ftxt in mk.get("fixes", []):
        flines = wrap_text(ftxt, ffs, vw * 0.6)[:2]
        tw_max = max(est_w(l, ffs) for l in flines)
        fcx = min(max(fx, bx + tw_max / 2 + 4), bx + vw - tw_max / 2 - 4)
        fix_items.append((fx, fy, flines, fcx))

    # --- vertical layout inside the margin strip (cursor measured from strip top) ---
    pad = fs * 0.7
    gap = fs * 0.6
    cur = pad
    note_tops = []
    for _ in lines:
        note_tops.append(cur)
        cur += line_h
    cur += fs * 1.35 - line_h            # last note chip is fs*1.35 tall, not line_h
    fix_tops = []
    if fix_items:
        cur += gap
        for (_, _, flines, _) in fix_items:
            tops = []
            for _ in flines:
                tops.append(cur)
                cur += fline_h
            cur += ffs * 1.35 - fline_h
            cur += gap
            fix_tops.append(tops)
    margin_h = cur + pad

    # --- margin side: the one with more room around the highlight box; the strip
    #     is always OUTSIDE the crop (the viewBox is extended to reserve it) ---
    room_above = ry - by
    room_below = (by + bh) - (ry + rh)
    above = room_above >= room_below
    if above:
        vy0 = by - margin_h
        vh = bh + margin_h
        strip_y = vy0
    else:
        vy0 = by
        vh = bh + margin_h
        strip_y = by + bh
    vx0 = bx

    overlays = []
    # 1) solid margin strip — paints over any sheet content in the extension so
    #    the label text never sits on (or hides) a component.
    overlays.append(f'<rect x="{vx0:.1f}" y="{strip_y:.1f}" width="{vw:.1f}" '
                    f'height="{margin_h:.1f}" fill="{bg_fill}" fill-opacity="1"/>')
    # 2) highlight box on the crop (semi-transparent — does not hide the part)
    overlays.append(
        f'<rect x="{rx:.1f}" y="{ry:.1f}" width="{rw:.1f}" height="{rh:.1f}" rx="8" '
        f'fill="{color}" fill-opacity="0.10" stroke="{color}" stroke-width="4"/>')
    # 3) note chips inside the margin strip
    cx = vx0 + vw / 2.0
    for i, ln in enumerate(lines):
        overlays.append(chip(cx, strip_y + note_tops[i] + fs, ln, fs, color,
                             text_color=TEXT_COLORS.get(mk["sev"])))
    # 4) fix chips inside the margin strip + target circles on the crop
    for (fx, fy, flines, fcx), tops in zip(fix_items, fix_tops):
        for i, ln in enumerate(flines):
            overlays.append(chip(fcx, strip_y + tops[i] + ffs, ln, ffs, COLORS["fix"],
                                 "middle", text_color=TEXT_COLORS["fix"]))
        overlays.append(
            f'<circle cx="{fx:.1f}" cy="{fy:.1f}" r="14" fill="none" stroke="{COLORS["fix"]}" '
            f'stroke-width="4"/><circle cx="{fx:.1f}" cy="{fy:.1f}" r="4" fill="{COLORS["fix"]}"/>')

    new_root = root
    new_root = re.sub(r'viewBox="[^"]*"', f'viewBox="{vx0:.1f} {vy0:.1f} {vw:.1f} {vh:.1f}"', new_root)
    new_root = re.sub(r'width="[^"]*"', f'width="{vw * scale:.0f}"', new_root)
    new_root = re.sub(r'height="[^"]*"', f'height="{vh * scale:.0f}"', new_root)
    body = data[:m.start()] + new_root + data[m.end():]  # swap in the cropped root tag
    # --- background coverage fix (see the module docstring) ---
    # The source fillBg sits at the ORIGINAL sheet origin with width/height=
    # "100%". After the viewBox crop those percentages resolve against the new
    # (smaller) viewBox while x/y stay absolute, so the rect no longer covers
    # the crop window -> transparent background -> dark in dark-mode viewers,
    # hiding the blue/navy component names. Rewrite it to cover the final
    # (gutter-extended) viewBox explicitly, preserving the sheet's own fill.
    mbg = re.search(r'<rect[^>]*\bid="fillBg"[^>]*/>', body)
    if mbg:
        bg = (f'<rect id="fillBg" pointer-events="none" x="{vx0 - 2:.1f}" y="{vy0 - 2:.1f}" '
              f'width="{vw + 4:.1f}" height="{vh + 4:.1f}" fill="{bg_fill}" stroke="none"/>')
        body = body[:mbg.start()] + bg + body[mbg.end():]
    else:
        ins = m.start() + len(new_root)  # right after the <svg ...> tag = behind all content
        bg = (f'<rect x="{vx0 - 2:.1f}" y="{vy0 - 2:.1f}" width="{vw + 4:.1f}" height="{vh + 4:.1f}" '
              f'fill="{bg_fill}" stroke="none"/>')
        body = body[:ins] + bg + body[ins:]
    end = body.rfind("</svg>")
    if end != -1:
        body = body[:end] + "".join(overlays) + body[end:]  # overlays on top
    return body


def auto_marks(data, radius):
    """Run the connectivity toolbox triage and turn findings into marks."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    try:
        import schematic_connect as sc
    except ImportError:
        sys.exit("🤔 schematic_connect.py not found next to schematic_figs.py")
    wires, pins = sc.parse(data)
    g = sc.Graph(wires, pins)
    orphans, floatings, nearmiss, decoys = sc.triage(g, radius)
    near_of = {id(p): near for p, near in nearmiss}
    marks = []

    def add(sev, x, y, note, w=0.0, h=0.0):
        marks.append(dict(id=f"A{len(marks) + 1}", sev=sev, x=x, y=y, w=w, h=h, note=note, fixes=[]))

    def hint(p):
        near = near_of.get(id(p)) or []
        if near:
            d, (ax, ay) = near[0]
            return f" — near-miss {d} from @({ax:.0f},{ay:.0f})"
        return ""

    for p in orphans:  # most severe first
        add("err", p["x"], p["y"],
            f"ORPHAN {p.get('label') or '?'} flag @({p['x']:.0f},{p['y']:.0f}){hint(p)}")
    for p in floatings:
        add("warn", p["x"], p["y"],
            f"floating pin {p.get('desig') or '?'}.{p.get('pinnum') or '?'} "
            f"@({p['x']:.0f},{p['y']:.0f}){hint(p)}")
    for k in decoys:
        add("warn", k[0], k[1], f"decoy stub @({k[0]:.0f},{k[1]:.0f}) connects nothing", w=30, h=30)
    return marks


def main():
    ap = argparse.ArgumentParser(description="🖼️ annotated SVG figure crops for reports")
    ap.add_argument("schematic")
    ap.add_argument("--out", required=True, help="output directory for figure SVGs")
    ap.add_argument("--auto", action="store_true", help="mark every triage finding")
    ap.add_argument("--fig", action="append", default=[], metavar="ID=SEV@X,Y[,W,H]",
                    help="finding region; SEV in err|warn|good")
    ap.add_argument("--note", action="append", default=[], metavar="ID=TEXT")
    ap.add_argument("--fix", action="append", default=[], metavar="ID=X,Y:TEXT")
    ap.add_argument("--pad", type=float, default=60.0)
    ap.add_argument("--scale", type=float, default=2.0)
    ap.add_argument("--radius", type=float, default=12.0)
    args = ap.parse_args()

    data = load(args.schematic)
    frame = svg_frame(data)          # (match, root_tag, viewBox)
    vb_full = frame[2]
    marks = []

    if args.auto:
        marks.extend(auto_marks(data, args.radius))

    notes = {}
    for n in args.note:
        k, _, v = n.partition("=")
        notes[k] = v
    fixes = {}
    for f in args.fix:
        k, _, rest = f.partition("=")
        xy, _, txt = rest.partition(":")
        fx, fy = (float(v) for v in xy.split(","))
        fixes.setdefault(k, []).append((fx, fy, txt))
    for spec in args.fig:
        fid, _, rest = spec.partition("=")
        mm = re.match(r"(err|warn|good)[@=]?(.+)$", rest)
        if mm:
            sev, coords = mm.group(1), mm.group(2)
        else:
            sev, coords = "warn", rest.lstrip("@")
        parts = [float(v) for v in coords.split(",")]
        cx, cy = parts[0], parts[1]
        w = parts[2] if len(parts) > 2 else 160.0
        h = parts[3] if len(parts) > 3 else 120.0
        marks.append(dict(id=fid, sev=sev if sev in COLORS else "warn", x=cx, y=cy, w=w, h=h,
                          note=notes.get(fid, fid), fixes=fixes.get(fid, [])))

    if not marks:
        sys.exit("nothing to draw — use --auto and/or --fig ID=SEV@X,Y[,W,H]")

    os.makedirs(args.out, exist_ok=True)
    fx0, fy0, fw, fh = vb_full
    for mk in marks:
        bx, by = mk["x"] - mk["w"] / 2 - args.pad, mk["y"] - mk["h"] / 2 - args.pad
        bw, bh = mk["w"] + 2 * args.pad, mk["h"] + 2 * args.pad
        # keep crops inside the drawing extent when possible
        if fx0 is not None:
            bx = max(bx, fx0)
            by = max(by, fy0)
            bw = min(bw, fx0 + fw - bx)
            bh = min(bh, fy0 + fh - by)
        box = (bx, by, bw, bh)
        overlay_box = (bx + args.pad * 0.35, by + args.pad * 0.35,
                       max(bw - args.pad * 0.7, 40), max(bh - args.pad * 0.7, 40))
        mk2 = dict(mk)
        mk2["box"] = overlay_box
        out = fig_svg(data, frame, box, [mk2], args.scale)
        path = os.path.join(args.out, f"{mk['id']}.svg")
        with open(path, "w", encoding="utf-8") as fo:
            fo.write(out)
        minidom.parseString(out)  # well-formedness gate
        rel = f"{args.out.rstrip('/')}/{mk['id']}.svg"
        print(f"✅ {path}")
        print(f"   ![{mk['id']} — {mk['note']}]({rel})")


if __name__ == "__main__":
    main()