#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
to_svg.py 🐛➡️📐 — normalize a schematic / figure input to SVG.

The schematic-sleuth contract: **imagery handled or sent to the model is ALWAYS
SVG.** SVG is text/XML, so it stays on the text path — no base64 image part is
ever created. A raster image (PNG/JPEG/...) sent to a provider becomes a base64
image part, which (a) counts against the provider's per-model image cap and
(b) goes through media screening; either can hard-fail the request with a
misleading "input rejected by content safety screening" error. So: convert,
never attach.

  SVG   -> validated and passed through (already text).
  PDF   -> a VECTOR pdf is converted to SVG with the first converter found on
           PATH: pdftocairo | pdf2svg | inkscape. (KiCad/Altium/Fusion plot to
           vector PDF; the result is usually plot-only -> Path C, netlist-first
           with the SVG kept as the orientation source.)
  raster (PNG/JPEG/GIF/WebP/BMP/TIFF) -> a screenshot has no netlist or pin
           semantics, and auto-tracing turns text into unreadable paths, so it
           CANNOT become an analyzable SVG. This script deliberately REFUSES a
           raster instead of emitting a fake "SVG"; ask the user for a true SVG
           export from their EDA tool (every tool can plot one).

Usage:
  python3 to_svg.py INPUT [--out OUT.svg]

On success prints the produced SVG path(s), one per line (a multi-page PDF
yields OUT-p1.svg, OUT-p2.svg, ...). On refusal / missing converter it prints
guidance and exits non-zero.
"""
import argparse
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile

RASTER_KINDS = ("png", "jpeg", "gif", "bmp", "webp", "tiff")


def detect(path):
    """Classify by magic bytes — never trust the extension. Returns a tag string."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(32)
    except OSError as exc:
        sys.exit(f"to_svg: cannot read {path}: {exc}")
    if head.startswith(b"%PDF-"):
        return "pdf"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if head.startswith(b"GIF87a") or head.startswith(b"GIF89a"):
        return "gif"
    if head.startswith(b"BM"):
        return "bmp"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    if head.startswith(b"II*\x00") or head.startswith(b"MM\x00*"):
        return "tiff"
    # SVG is text: allow a leading BOM / <?xml ...?> / whitespace before <svg.
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            chunk = fh.read(4096)
        if re.search(r"<svg[\s>]", chunk):
            return "svg"
    except OSError:
        pass
    return "unknown"


# PDF -> SVG converters, tried in order. argv-builder(src, tmpdir) -> list[str].
# (rsvg-convert / cairosvg render SVG->raster, i.e. the WRONG direction, so they
# are intentionally not listed.)
PDF_CONVERTERS = [
    ("pdftocairo", lambda src, tmp: ["pdftocairo", "-svg", src, os.path.join(tmp, "sheet")]),
    ("pdf2svg", lambda src, tmp: ["pdf2svg", src, os.path.join(tmp, "sheet.svg")]),
    ("inkscape", lambda src, tmp: [
        "inkscape", src, "--export-type=svg",
        f"--export-filename={os.path.join(tmp, 'sheet.svg')}"]),
]


def convert_pdf(src, out):
    """Vector PDF -> SVG via the first converter on PATH. Prints produced path(s)."""
    produced = []
    for name, build in PDF_CONVERTERS:
        if not shutil.which(name):
            continue
        with tempfile.TemporaryDirectory(prefix="tosvg-") as tmp:
            cmd = build(src, tmp)
            try:
                subprocess.run(cmd, capture_output=True, text=True, timeout=300)
            except (subprocess.TimeoutExpired, OSError):
                continue  # this converter failed; try the next one
            svgs = sorted(glob.glob(os.path.join(tmp, "*.svg")))
            if not svgs:
                continue
            for i, svg in enumerate(svgs, 1):
                if len(svgs) == 1:
                    dest = out
                else:
                    dest = re.sub(r"\.svg$", "", out) + f"-p{i}.svg"
                shutil.move(svg, dest)
                produced.append(dest)
            break
    if not produced:
        sys.exit(
            "to_svg: no PDF->SVG converter found on PATH. Install one of:\n"
            "    sudo apt-get install poppler-utils   # provides pdftocairo + pdf2svg\n"
            "    sudo apt-get install inkscape\n"
            "then re-run. Note: only a VECTOR pdf converts; a scanned/raster 'pdf'\n"
            "is an image container and cannot become an analyzable SVG."
        )
    for p in produced:
        print(p)


RASTER_HINT = """to_svg: {fmt} is a raster image, not a schematic.
A screenshot carries no netlist or pin semantics, and auto-tracing turns text
into unreadable paths — it cannot become an analyzable SVG. Do NOT send it to
the model as an image part (it trips the provider image-count cap and media
screening). Ask the user for a true SVG export from their EDA tool (every tool
can plot one), or proceed netlist-first with the user's explicit confirmation."""


def main():
    ap = argparse.ArgumentParser(description="Normalize a schematic/figure input to SVG.")
    ap.add_argument("input", help="path to an SVG, PDF, or raster file")
    ap.add_argument("--out", help="output .svg path (default: <input stem>.svg next to input)")
    args = ap.parse_args()

    src = args.input
    kind = detect(src)
    out = args.out or (os.path.splitext(os.path.abspath(src))[0] + ".svg")

    if kind == "svg":
        # Already SVG (text): hand back a real path so downstream steps are uniform.
        if os.path.abspath(out) != os.path.abspath(src):
            shutil.copyfile(src, out)
        print(out)
        return

    if kind == "pdf":
        convert_pdf(src, out)
        return

    if kind in RASTER_KINDS:
        sys.exit(RASTER_HINT.format(fmt=kind.upper()))

    sys.exit(f"to_svg: unrecognized input format for {src}")


if __name__ == "__main__":
    main()