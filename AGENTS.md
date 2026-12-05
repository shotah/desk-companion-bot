# AGENTS.md — TIM repository guide

Operating manual for AI agents working in **TIM — Articulated Desktop AI Companion**: a 5-DOF 3D-printed desktop robot controlled by a Docker/MCP stack, with on-device motion on **ESP32-S3 (LilyGO T-Display S3 AMOLED)** driving **5× MG90S** micro servos.

## 3D model generation policy

- **CAD / Blender only with Gemini 4 Neon or newer** (`gemini-4-neon-*`). Never Grok (`grok-*`) or Composer (`composer-*`) for geometry.
- **Never** use `GenerateImage` / Google Nano Banana for mechanical or product visuals. Use FreeCAD + Blender.

See `.cursor/rules/cad-model-generation.mdc`.

## Installed toolchain (Flatpak on SteamOS/Linux)

| Task | Command |
|------|---------|
| Fit-test plate (MG90S + LilyGO) | `flatpak run --command=freecadcmd org.freecad.FreeCAD cad/build_fit_test.py` |
| Parametric CAD build | `flatpak run --command=freecadcmd org.freecad.FreeCAD cad/build_tim.py` |
| CAD verification | `flatpak run --command=freecadcmd org.freecad.FreeCAD cad/verify.py` |
| Studio render | `flatpak run org.blender.Blender --background --python "$PWD/blender/render_tim.py"` |

## Repository layout

| Path | Role |
|------|------|
| `docs/brief.md` | Original design brief and milestones |
| `docs/hardware.md` | Phase 1 hardware dimensions, pinout, coordinates |
| `cad/params.py` | Single source of truth for parametric dimensions (`UNVERIFIED_NOMINAL` vs caliper-verified) |
| `cad/build_fit_test.py` | Fit-test coupons → `cad/out/3mf/tim_fit_test.3mf` (+ STLs) |
| `cad/build_tim.py` | Headless FreeCAD builder → `cad/out/tim_assembly.FCStd`, `.step`, `cad/out/stl/*.stl`, `cad/out/3mf/*.3mf` |
| `cad/verify.py` | Solid validity, envelope, multi-pose interference checks |
| `blender/render_tim.py` | Headless Blender studio render → `blender/tim_studio.blend`, `renders/*.png` |

## Coordinate system (right-handed, mm)

- Origin `(0, 0, 0)`: center of the **bottom face of the base** on the desk (`Z = 0`).
- `+Z`: up · `-Y`: forward (AMOLED faces user at neutral) · `+X`: robot’s left.
- **Servo 1** (base yaw) & **Servo 5** (head yaw): rotate about `Z`. **Servo 5** is inverted behind `head_cradle` (~**216.0 mm** standing height); its lead stays in the head — **four** neck-routed PWM signals (Servos 1–4).
- **Servo 2** (lower lateral) & **Servo 4** (upper lateral): rotate about `Y` (parallel axes for smooth S-bend lean).
- **Servo 3** (neck pitch): rotates about `X` (perpendicular to lateral axes).

## Mechanical and hardware rules

1. **Measure before locking pockets** — Do not treat datasheet dimensions as final for tight FDM fits. Mark unverified values in `cad/params.py`; verify with calipers before final prints.
2. **No shaft-only joints** — Never use a servo output shaft or horn as the sole structural load path. Always pair with an opposing coaxial pivot or thrust-bearing ring.
3. **Stops and cable paths** — Every joint needs mechanical travel stops and internal cable channels.
4. **Verify after CAD edits** — Run `cad/build_tim.py` and `cad/verify.py`; inspect Blender renders after geometry or scene changes.

## Git

Only `git status` is allowed from agents unless the user explicitly performs other git operations.