<div align="center">

<img src="assets/icon.svg" alt="Schematic Sleuth" width="720">

# 🕵️ Schematic Sleuth

### Find what's *actually* wrong in your schematic — proven with coordinates, not eyeballed.

A **portable skill for any coding-agent harness** that turns a schematic + netlist + DRC into an
evidence-backed review: every finding cites a designator, pin, coordinate, or net name, and every
fix is harm-checked before it's proposed. Plain `SKILL.md` + Python 3 (stdlib-only) scripts — no
harness-specific dependencies.

</div>

---

## 🎯 Why eyes aren't enough

Big schematic exports hide bugs the eye rationalizes away:

- 🚩 A net flag placed **directly on a pin** (no wire) — invisible to wire-following.
- 🪤 **Zero-length "wires"** that connect *nothing* — decoys that look like connections.
- 🎯 A **near-miss** power flag a few units from a pin — kills a whole rail, *looks fine*.
- 🔀 An **SDA→SCL crossover** that passes DRC and every connectivity check.

Schematic Sleuth builds a **connectivity graph** and reconciles it against your **netlist + DRC**
(ground truth), so findings are *proven*, not plausible.

## ✨ What you get

- 🔴🟠🟡 **Severity-graded findings** — each with *what & where*, *why it matters*, and an exact *fix*; 🟡 housekeeping as a scannable punch-table (one row per item).
- 🖼️ **Annotated SVG figures** — the finding and its fix marked right on the drawing.
- 📚 **Cited standards** — datasheets/specs fetched and cited inline (MIDI CA-033, pinouts, rail ranges…), collected in a Sources section that closes the report.
- ✅ **Verified-good** — what looked suspicious but checked out, so you know the review had teeth.
- 🆚 **Carryover ledger** — on re-reviews, the status of every previously-flagged item.
- ✅ **Fixed** section — confirmed-fixed items moved out of the open findings, so you never re-fix done work.
- 🧪 **Red-team disproof pass** — an independent adversarial check before anything ships.

## 🔧 The toolbox

| Script | What it does |
|---|---|
| `scripts/to_svg.py` | Normalizes input to SVG (vector PDF → SVG; refuses rasters — they carry no netlist). |
| `scripts/schematic_connect.py` | Connectivity graph: triage (🚨orphans 👻floaters 🕳️stubs), `--query`/`--region`, `--diff`, `--netlist`, `--bom`, `--scaffold`. |
| `scripts/schematic_figs.py` | Annotated SVG figure crops for the report (severity box + label + fix marker). |
| `scripts/check_report.py` | 🚦 Pre-submission lint gate: structure, contract, fabrication signatures, evidence. |

## 📥 What to feed it

The **big three** — all required for a full review:

1. **Schematic SVG** — from any EDA tool (EasyEDA/JLCEDA parsed natively; KiCad/Altium/Eagle via `references/formats.md`).
2. **Netlist** — EasyEDA `$NETS` or `.tel` export (ground truth for connectivity).
3. **DRC/ERC report** — the tool's own orphan/floating-pin lists (validates the graph).

➕ Optional **BOM** (CSV) — authoritative designator → part + footprint, for surgical datasheet checks.

## 🚀 Install & use

`~/.agents/skills/` is the cross-harness convention ([Agent Skills](https://agentskills.io)
ecosystem) — scanned by Codex, Gemini CLI, GitHub Copilot, Cursor, Warp, and OpenCode. One
clone, every compliant harness:

```bash
mkdir -p ~/.agents/skills
git clone https://github.com/nervousapps/schematic-sleuth.git ~/.agents/skills/schematic-sleuth
```

Harnesses with a client-specific dir (`~/.claude/skills/`, `~/.config/opencode/skills/`, …)
can symlink the same copy or clone into their native path; teams can check the skill into a
repo at `.agents/skills/` for project-level use.

Then ask your agent:

> *"Review this schematic — SVG + netlist + DRC attached."*

It runs the orchestrated workflow (graph → parallel subsystem analysis → reconcile → red-team
→ report) and writes a `report.md` + `figs/` you can act on. Harnesses without subagents run the
same phases serially; harnesses without a question tool get one numbered message instead.

### 🔄 Updating

The skill is a git clone — pull to get the latest workflow, references, and scripts:

```bash
git -C ~/.agents/skills/schematic-sleuth pull
```

## 📄 License

MIT — see [LICENSE](LICENSE).