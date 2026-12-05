# TIM — Articulated Desktop AI Companion

TIM is a 5-DOF desktop robot with an AMOLED “face,” built from 3D-printed mechanics and driven by micro servos. A Docker-hosted AI assistant / MCP server plans motion and personality; a local **ESP32-S3** on a [LilyGO T-Display S3 AMOLED](https://lilygo.cc/products/t-display-s3-amoled) runs real-time PWM, display, and connectivity.

**[Live showcase →](https://shotah.github.io/desk-companion-bot/)** — GitHub Pages gallery with studio renders, mechanical breakdowns, and AMOLED face variants.

<table>
<tr>
<td valign="top" width="52%">

TIM stacks **five MG90S** joints on a **Ø120 mm** base (~**212 mm** standing height), routes four neck PWM lines through an **Ø8.5 mm** spine conduit, and drives a **1.91″** AMOLED with on-device expression GIFs. Jump to [Architecture](#architecture), [Mechanical views](#mechanical-views), or [AMOLED expressions & firmware](#amoled-expressions--firmware).

</td>
<td align="center" width="48%">

![TIM — hero 3/4 studio view](renders/tim_hero_3q.png)

*Hero 3/4 view — parametric CAD + Blender studio pipeline*

</td>
</tr>
</table>

## Architecture

```text
┌─────────────────────────────┐
│  AI Assistant / MCP Server  │
│         (Docker)            │
└──────────────┬──────────────┘
               │  Wi-Fi / API
               ▼
┌─────────────────────────────┐
│  ESP32-S3 Local Controller  │
│  LilyGO T-Display S3 AMOLED │
└──────────────┬──────────────┘
               │  PWM + power (common GND)
               ▼
┌─────────────────────────────┐
│  5× MG90S micro servos      │
│  + AMOLED face (eyes/UI)    │
└─────────────────────────────┘
```

## Hardware summary

| Component | Notes |
|-----------|--------|
| **5× MG90S** | Micro servos (base yaw, dual lateral, pitch, head yaw) |
| **LilyGO T-Display S3 AMOLED** | 1.91″ RM67162, 240×536, ESP32-S3R8 |
| **Base** | **Ø120 mm × 32.5 mm** flat saucer — self-stabilizing, **no ballast**; single **5 V 3–4 A USB-C** inlet at rear |
| **Height** | **~212 mm** neutral standing height |
| **Servo power** | Same **5 V** bus as LilyGO from base PSU; **common GND**; never laptop USB or LilyGO regulator for stall current |
| **Optional** | PCA9685 (I2C PWM), 8×8 LED matrix accent |

**Build wiring & shopping list:** [docs/wiring.md](docs/wiring.md) · **Dimensions & pinout:** [docs/hardware.md](docs/hardware.md)

## 5-DOF kinematic stack

| # | Joint | Axis | Role |
|---|--------|------|------|
| 1 | Base yaw | `Z` | Turn toward user / room |
| 2 | Lower lateral | `Y` | Lean left/right (lower neck) |
| 3 | Neck pitch | `X` | Bow forward / lean back |
| 4 | Upper lateral | `Y` | Upper S-bend / smooth curve |
| 5 | Head yaw | `Z` | Head turn independent of base |

Neutral pose: AMOLED faces **−Y**; **+Z** is up. See [AGENTS.md](AGENTS.md) and [docs/hardware.md](docs/hardware.md).

## Build & wire

**[docs/wiring.md](docs/wiring.md)** — minimal BOM, single USB-C power into the **Ø120 mm** base, PCA9685 (not required), GPIO **10–14** PWM map, spine conduit diagram, and flash-safety notes. No PCA9685 needed for v1.

## Quick start (CAD & renders)

From the repo root on SteamOS/Linux (Flatpak):

```bash
# MG90S + LilyGO fit-test plate (print before locking pockets)
flatpak run --command=freecadcmd org.freecad.FreeCAD cad/build_fit_test.py

# Parametric assembly + STL/STEP export
flatpak run --command=freecadcmd org.freecad.FreeCAD cad/build_tim.py

# Solid validity, envelope, interference checks
flatpak run --command=freecadcmd org.freecad.FreeCAD cad/verify.py

# Studio render (after CAD metadata exists)
flatpak run org.blender.Blender --background --python "$PWD/blender/render_tim.py"
```

### Bambu Studio (`.3mf` in `cad/out/3mf/`)

| File | Purpose |
|------|---------|
| `cad/out/3mf/tim_fit_test.3mf` | Fast zero-support calibration plate — 5× MG90S coupon, horn, pivot pin, LilyGO rail (**103 × 70 × 28.4 mm**) |
| `cad/out/3mf/tim_all_parts_plate.3mf` | Full 12-object TIM build plate (**211.6 × 212.3 × 48.0 mm**) |
| `cad/out/3mf/<part>.3mf` | Individual print-ready parts |

Regenerate after CAD changes via `cad/build_fit_test.py` / `cad/build_tim.py`.

## Mechanical views

Blender studio renders from the parametric assembly (`cad/build_tim.py` → `blender/render_tim.py`). More angles on the **[live showcase](https://shotah.github.io/desk-companion-bot/)**.

<table>
<tr>
<td align="center" width="50%">

![TIM — X-ray cutaway](renders/tim_xray_cutaway.png)

**X-ray cutaway** — internal **5× MG90S** servo stack, opposing coaxial pivots, and **Ø8.5 mm** spine conduit for neck-routed PWM.

</td>
<td align="center" width="50%">

![TIM — exploded assembly](renders/tim_exploded.png)

**Exploded assembly** — base, turntable, three neck joints, head-yaw mount, cradle, shell, and back cover.

</td>
</tr>
</table>

## AMOLED expressions & firmware

On-device UI uses animated **536×240** GIFs baked into LittleFS. Four visual variants (**Male/Female × Dark/Light**) across six core expressions — preview PNGs from `assets/faces/build_gifs.py`.

![TIM — AMOLED face contact sheet](assets/faces/preview_contact_sheet.png)

**Contact sheet** — **Male/Female × Dark/Light** variants across six expressions.

<p align="center">
  <img src="assets/faces/preview_closeup.png" alt="TIM — AMOLED expression close-up" width="720"/>
</p>

<p align="center"><strong>Close-up</strong> — animated expression frames on the 1.91″ AMOLED.</p>

From the repo root (PlatformIO + face tooling):

```bash
make build          # Compile ESP32-S3 firmware
make flash-all      # Flash firmware + LittleFS GIFs, then serial monitor
make faces-preview  # Regenerate contact sheet & close-up PNGs
```

## Roadmap

| Phase | Focus |
|-------|--------|
| **1** | Hardware verification — caliper MG90S & LilyGO; pinout; coordinate system ([docs/hardware.md](docs/hardware.md)) |
| **2** | Parametric FreeCAD mechanical prototype — `cad/params.py`, `build_tim.py`, `verify.py` |
| **3** | Blender studio renders, print prep, first FDM prototypes |
| **4** | Bench assembly, servo limits, mechanical stop tuning |
| **Software** | Firmware (LEDC/PCA9685), Docker/MCP motion + expression API, AMOLED UI |

Full intent and proportions: [docs/brief.md](docs/brief.md).

## For agents

Read [AGENTS.md](AGENTS.md) before editing CAD, firmware, or docs. **3D work: Gemini 4 Neon+ only** — no Composer/Grok for geometry, no AI image generation for mechanical visuals.