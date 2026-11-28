<div align="center">

<img src="_icon.svg" alt="HomePlan Studio" width="76" height="76" />

<h1>HomePlan Studio · Floorplan Audit & Offline 3D Renovation Workbench</h1>

**Zero-dependency AI Agent Skill for millimeter-accurate floorplan collision auditing, 2D lighting sheets, 3-tier transparent budgets, offline Three.js 3D walkthroughs, and consistent multi-camera photorealistic rendering (< 0.85 MB, zero pip/npm deps).**

[![GitHub stars](https://img.shields.io/github/stars/magicjacky/homeplan-studio?style=flat-square&color=E5B162&logo=github)](https://github.com/magicjacky/homeplan-studio/stargazers)
[![WorkBuddy](https://img.shields.io/badge/WorkBuddy-Native%20ZH-174A66?style=flat-square)](#installation)
[![Zero Deps](https://img.shields.io/badge/Dependencies-Zero%20pip%20%2F%20npm-059669?style=flat-square)](#cli-workflow)
[![License](https://img.shields.io/badge/License-MIT-0D7A55?style=flat-square)](LICENSE)

[简体中文](./README.md) · **English**

</div>

<p align="center">
  <img src="docs/images/hero-3d-walkthrough.webp" alt="HomePlan Studio offline 3D walkthrough simulator and live 3-tier budget" width="920" />
</p>

## Key Capabilities

1. **Zero-Dependency Floorplan Scan (`inspect-image`)**: Extracts room labels with exact relative coordinates (`rel_xy`), a `48×34` ASCII structural X-ray map (shear walls, interior walls, windows, sliding doors, door swings), and exterior openings in ~2 seconds using Windows native OCR + stdlib/PIL heuristics.
2. **6-Point Millimeter Collision Audit (`check`)**: Single JSON source of truth verified against 6 architectural rules — 90° door swing arcs, living-room depth formula (dual corridors ≥550 mm), dining chair pull-out aisle (≥900 mm), wardrobe/shoe-cabinet swing clearances (≥600 mm / ≥500 mm), zero furniture overlap, and structural shear-wall lock + entry-door delivery check.
3. **One-Command Build & 3-Camera Clay Capture (`build-all`)**: Generates 2D colored architectural & 3000K/3500K/2700K lighting plans, UTF-8 BOM 3-tier budget CSV, a single-file offline Three.js 3D simulator (flawed vs. fixed toggle, 500 mm floor grid, live paint/floor swatches updating budget, 3-tier furniture selector), wall-occluded dual-reference photoreal prompts, and 3 clean 16:9 clay camera plates via local Chrome/Edge.
4. **Built-in Multi-Reference `ImageGen` & Auto-Fit `↔` Curtain Comparison (`embed-renders`)**: In WorkBuddy, invoke native `ImageGen` (`image1`/`image2`, `input_fidelity="high"`) directly from the 3 clay renders to produce consistent photorealistic interior scenes without leaving the chat; `embed-renders` automatically center-crops and compresses them to match the 16:9 clay plates (~1.3 MB single-file HTML).

## Installation

```bash
# 1. Via skills CLI
npx skills add https://github.com/magicjacky/homeplan-studio --skill homeplan-studio

# 2. Or tell your AI Agent (WorkBuddy / Claude Code / Codex)
# "Install magicjacky/homeplan-studio into my global skills folder and run scripts/homeplan.py doctor."
```

## CLI Workflow

```bash
python scripts/homeplan.py doctor
python scripts/homeplan.py inspect-image "01-原始户型/floorplan.png" --out "work/scan.json"
python scripts/homeplan.py check "work/floorplan_v1.json" --out "work/audit_v1.json"
python scripts/homeplan.py check "work/floorplan_v2.json" --out "work/audit_v2.json"
python scripts/homeplan.py build-all "work/floorplan_v2.json" --flawed "work/floorplan_v1.json" --out-dir "output" --plates-dir "work/plates"
python scripts/homeplan.py embed-renders "output/04_3D装修样板间模拟器.html" \
  --cam1 "work/plates/cam1_3d.png|renders/cam1_real.png" \
  --cam2 "work/plates/cam2_3d.png|renders/cam2_real.png" \
  --cam3 "work/plates/cam3_3d.png|renders/cam3_real.png" \
  --out "output/04_3D装修样板间模拟器_含写实卷帘.html"
```

## License

MIT License — see [LICENSE](LICENSE).
