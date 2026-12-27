# 🗂️ Schematic formats guide — SVG schematics from any EDA tool

**Scope: the schematic artifact is an SVG export — and imagery is ALWAYS SVG.** EasyEDA/JLCEDA
SVGs are the natively parsed dialect; other tools' SVG exports are handled by dialect triage
below. Netlists and DRC/ERC reports are the companion ground-truth artifacts (intake step 1).
A vector PDF schematic is converted to SVG with `scripts/to_svg.py` before triage (usually
plot-only → Path C). Screenshots/rasters and native project files are NOT schematic input: a
raster has no extractable netlist and cannot become an analyzable SVG, so if that's all the user
has, ask for an SVG export (every real EDA tool can plot one). Rasters are never sent to the
model as image parts. The netlist-first path still works without any schematic — but the big
three are **required** (SKILL.md step 1): a netlist-first run needs the user's explicit
confirmation, and the report opens with the caveat box.

## 🎯 SVG dialect triage

1. **Is it SVG at all?** Sniff the first bytes (`<svg` / `<?xml` + `<svg`). Not SVG → run
   `scripts/to_svg.py` (converts a vector PDF → SVG; refuses a raster with guidance). If it
   can't become SVG → ask for an SVG export, or — with the user's explicit confirmation — go
   netlist-first (netlist + ERC are enough for a full review minus geometry).
2. **EasyEDA / JLCEDA dialect?** Markers: `c_partid="part|part_pin|wire|netport|netflag|noconnect"`
   groups, per-pin coordinate paths, `<tspan>` pin text. → **Path A**: bundled toolbox.
   Format notes: `easyeda-svg.md`.
3. **Other SVG — semantic or plot-only?**
   - **Semantic** (rare outside EasyEDA-likes): contains per-pin coordinates + net/label metadata
     as structured elements (the same *shape* of information as the EasyEDA dialect, different
     markup). → **Path B**: write an adapter to the contract below, fixture-validate it.
   - **Plot-only** (the common case — KiCad *Plot→SVG*, Altium SVG/PDF output, Eagle SVG
     exports, Fusion 360 exports are rendered drawings: `<path>`/`<text>` with transforms and
     no net metadata): connectivity CANNOT be extracted from the drawing, and guessing from
     rendered geometry is exactly the eyeballing trap this skill exists to avoid. → **Path C**
     netlist-first review, **with the SVG as a first-class orientation source** (polarity
     graphics, pin-1 markers, annotations, stage layout — things netlists are blind to).
4. Rule of thumb for the sniff: *can you read a pin's net membership out of the markup without
   tracing drawn lines?* Yes → semantic. No → plot-only.

## Per-tool SVG notes

| Tool | SVG export | Dialect | Path |
|---|---|---|---|
| EasyEDA / JLCEDA | File → Export → SVG (schema) | **semantic** | A (bundled) |
| KiCad | Plot → SVG | plot-only | C (+ SVG for orientation) |
| Altium | File → Smart PDF / SVG output | plot-only | C |
| Eagle | SVG export (ULP/built-in) | plot-only | C |
| Fusion 360 Electronics | Export → SVG/PDF | plot-only | C |
| DipTrace / OrCAD / PADS | SVG/PDF plot | plot-only (verify) | C |
| Unknown | — | sniff per triage | A/B/C |

Verify a "plot-only" claim on the actual file before relying on it — if a tool's SVG turns out
to carry semantic structure (some exporters embed attributes), it's Path B, and the fixture
recipe applies.

## 🔌 Adapter contract (Path A/B interchange)

The bundled `Graph` consumes exactly two structures. Emit these and every command works
(triage, `--query`, `--region`, `--diff`, `--json`):

```python
wires: list[list[tuple[float, float]]]   # one polyline per wire; consecutive points = segments.
                                         # A zero-length polyline (start == end) is a decoy
                                         # stub and connects NOTHING.

pins:  list[dict] with keys:
  id      str    # unique element id
  nc      int    # 1 = explicitly marked no-connect (excluded from floating warnings)
  x, y    float  # connection point in the schematic coordinate space
  kind    str    # "part" (component pin) | "netflag" | "netport" | "sheet" | "table"
  labels  list   # text fragments on the element (pin name/number for parts)
  label   str|None  # net name for netflag/netport (None for part pins)
  desig   str|None  # designator ("U3", "R20") for part pins
  pinnum  str|None  # pin number ("24"); None when the symbol carries no pin numbers
```

Semantics the graph assumes — mirror them exactly:

- A pin connects at its exact `(x, y)`; wires connect at **shared endpoints**; a pin landing
  anywhere **along** a wire segment (T-junction) connects.
- Wires **crossing** without a shared endpoint do **not** connect.
- `netflag`/`netport` `label` resolves the net name at that point; part pins inherit the net of
  the node they sit on.
- `nc=1` pins are declared-unused: excluded from floating-pin warnings, but still reported.

Coordinate-space quirks to record per dialect: Y-axis direction (SVG is Y-down; EDA internals
often Y-up), units (EasyEDA export units vs mm/mil), rotation/mirror transforms on symbol
groups — flatten them to absolute pin coordinates in the adapter, not in the graph.

### ✅ Fixture validation recipe (mandatory before trusting an adapter)

1. Hand-build a tiny fixture (~10 elements) with **known** answers: one orphan flag (a few units
   off a pin), one floating `nc=0` pin, one decoy stub, one T-junction (MUST connect), one
   crossing (MUST NOT connect).
2. Run triage — counts must match exactly (orphans=1, floating=1, decoys=1).
3. If the tool exported a netlist for the same schematic: `--netlist` cross-check → 0 mismatches.
4. Record coordinate-space quirks in this file under the tool.
5. An adapter that parses a real export to "0 wires/pins" or fails the fixture is **not done** —
   fix it or fall back to Path C.

## 🩹 Netlist-first doctrine (Path C — works with EVERY tool)

With no parseable geometry, the netlist + ERC report *is* the graph. You can still conclude:

- **Net membership** per pin; the **one-driver rule** per net (count output-role pins — roles
  from datasheets, never from pin-number guesses; see error class 11).
- **Power integrity**: every VCC/GND pin present on its rail net; decoupling pairs by joining
  the BOM (cap value + both pins' nets); rail load lists.
- **Floating pins**: the ERC unconnected list, classified benign (NC-flagged/unused) vs real.
- **Analog math**: transfer functions, loop-current budgets, scaling — from BOM values.
- **Interface mapping**: connector/bus pins vs vendor tables (both-ends role check!).

You **cannot** conclude from netlists alone (use the plot-only SVG where possible, else
screenshot/datasheet/user — never guess):

- Orientation & polarity (diodes, LEDs, electrolytics, regulator packages — netlists are blind;
  a plot-only SVG often SHOWS the symbol graphics, so look there first).
- Label placement near-misses, decoy stubs, tip/ring jack contact mapping, layout intent.

Mark every such item in the report as 🙋 open question or "needs visual verification", and say
plainly which verifications the format forced you to skip (intake rule, step 1).