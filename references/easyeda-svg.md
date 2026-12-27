# 🗺️ EasyEDA SVG export format cheat sheet

> **Scope:** the EasyEDA/JLCEDA SVG dialect — the bundled parser's native format.
> Other tools' SVG exports (semantic vs plot-only triage) and the netlist-first
> fallback: see `formats.md`.

Read this when `schematic_connect.py` parses 0 wires/pins, when a new EasyEDA export version
changes things, or when you need to write new extraction code. Everything below was reverse-
engineered from real exports (a Teensy 4.1 synth-controller board, Dec 2026).

## Containers and elements

| Thing | Markup | Notes |
|---|---|---|
| Part block | `<g c_partid="part"> … </g>` | contains pin groups + designator/value text |
| Net flag / port | `<g c_partid="netflag">` / `"netport"` | label = first `<tspan>` after the pin group |
| Sheet / table | `<g c_partid="sheet">`, `"table"` | title block etc., ignore for connectivity |
| Wire | bare `<polyline … c_partid="wire" points="x1 y1 x2 y2 …"/>` | points are flat pairs |
| Pin | `<g id="HASH-eN" c_partid="part_pin" noconnect="0\|1"><path d="M x y h/v N"/>` | **connection point = the M coordinate**, not the bar's other end |
| No-connect X | `<path … c_partid="noconnect" stroke="#33CC33">` | pairs with `noconnect="1"` |
| Junction dot | filled `<circle fill="#CC0000">` | marks wire-to-wire connections |

## Text encoding

- **Designator and value** are both `<text style="…fill:#000080…">` + `<tspan>`.
  - Designator matches `^[A-Za-z]+[0-9]*$` (U3, C2, LED1, VOL, MIDIIN, POWER1).
  - Values contain digits-with-units, commas, slashes, underscores (33K, MCP6004T-I/SL,
    74HC4067D,653, RA300BF, 0.1uF) and never match the designator pattern.
  - ⚠️ The **value text can appear BEFORE the designator text** in document order (U3 in the
    source session). Pick the designator as the *last* pattern-matching #000080 text in the
    block, or intersect with the netlist's designator set.
- Pin name text: `fill:#0000ff`. Pin **number**: usually the last `<tspan>` inside the pin group.
  ⚠️ Caps, diodes, LEDs and pot body pins often carry **no pin text at all** — those pins are
  unmappable by number; the netlist cross-check reports them as unmatched, which is honest, not
  a bug. When capturing pin-group text, cut the chunk at the first `</g>` or you will swallow
  the part-level designator/value text as if it were the pin's label.
- Netlist exports may arrive as **`.tel` files** with `$PACKAGES`, `$A_PROPERTIES`, `$NETS`,
  `$SCHEDULE` sections; `schematic_connect.py --netlist` parses the `$NETS` section (verified on
  the 2026-12-17 export: 324 refs, 0 mismatches). `$PACKAGES` also maps designators → footprint
  names (e.g. SOIC-24 vs SOIC-14 distinguishes a 4067 mux from a quad op-amp) — handy for
  catching designator/part conflation in someone else's report.
- ⚠️ **`$NETS` name quoting is inconsistent**: exports mix `'QUOTED' ;` and `UNQUOTED ;` net
  names and can switch style mid-file (the v3 fixture does). Parse by splitting on the first
  `;` and stripping quotes if present — a quote-only regex silently assigns every unquoted
  net's pins to the last quoted net (the bundled parser shipped that bug until iteration-2
  evals hit it twice; fixed and self-tested: 0 mismatches on the v3 fixture, 324 refs).
- Annotation text (user labels like "MIDI TRS TYPE B") is plain `<text>`; diffing the multiset of
  all `<tspan>` contents between versions catches added/removed/renamed labels and values.

## Connectivity semantics (mirror these in any re-implementation)

- Wires connect only at **shared endpoints** (or a pin landing anywhere along a segment).
- A polyline with identical start and end points is a **decoy stub**: it connects nothing.
- Two pins at the same coordinates are connected (no wire needed).
- Wire-to-wire crossings without a junction dot are **not** connected.
- Coordinates are floats on a ~5-unit grid; a flag "5 away" from a pin is a real near-miss bug,
  not rounding. Compare with a small epsilon (0.05–0.1), never exact equality of raw strings.

## Color legend (handy when reading raw XML)

`#008800` wires · `#880000` pin bars · `#A00000` flag/graphics · `#33CC33` noconnect X ·
`#000080` designators AND values (verified on the 2026-12-17 fixture: `74HC4067D,653`, `0.1uF`
are `#000080` — which is why `DESIG_PAT` must exclude value text from designator candidates) ·
`#0000ff` pin names (`part_attr` text) · `#CC0000` junction dots · `#000000` pin numbers.

## If the format changes

Patch only the five regexes at the top of `scripts/schematic_connect.py`
(`MARKER_RE`, `PIN_RE`, `WIRE_RE`, `TEXT80_RE`, `DESIG_PAT`) and re-run the self-test: on the session's v2
export the tool must report exactly 1 orphan flag (+3.3 V at (405,−670) with a 5-unit near-miss)
and 17 floating pins; on v3, 0 orphans and 15 floating pins matching the user's DRC.
