# Phase 1 — Hardware verification & coordinate system

Status: **Phase 1** — MG90S nominal dims follow the **TowerPro MG90S blueprint** in `cad/params.py`; caliper verification tracked per row. Update params when a value is measured on-hand.

![MG90S Micro Servos with metric ruler](assets/mg90s-servos.jpg)

*On-hand units: translucent smoke case, magenta **MG90S Micro servo** label, metal splined output shaft, 3-wire brown/red/orange JR lead; bags include single, double, and cross horns plus mounting screws.*

---

## MG90S micro servo (TowerPro blueprint → `cad/params.py`)

| Blueprint | Parameter (`params.py`) | Nominal spec (mm) | Caliper verified? | Notes |
|-----------|-------------------------|-------------------|-------------------|--------|
| **A** | `flange_span` | 32.5 | Pending caliper check | Total length incl. mounting ears |
| **B** | `body_len` | 22.8 | Pending caliper check | Main body length (gearhead axis) |
| **C** | (height stack) | 28.4 | Pending caliper check | Total height to top of output shaft: **24.9** bottom-to-gearhead + **3.5** shaft |
| **D** | `body_width` | 12.4 | Pending caliper check | Main body width (excluding tab overhang) |
| **E** | mounting hole pitch | 27.5 | Pending caliper check | Center-to-center in `cad/params.py`. TowerPro’s **32.1 mm** table figure is the **outer open-slot tips** on the **32.5 mm** flange — **not** hole pitch. **Verify with the printed fit test** (`cad/build_fit_test.py`). |
| **F** | `flange_z_from_bottom` | 18.5 | Pending caliper check | Main body depth below mounting ears (**2.5 mm** flange thickness) |

| Parameter | Nominal spec (mm) | Caliper verified? | Notes |
|-----------|-------------------|-------------------|--------|
| Mounting hole diameter | Ø2.0 | Pending caliper check | Self-tap / M2 |
| Gearhead upper boss | Ø11.8 | Pending caliper check | Primary boss |
| Secondary boss | Ø5.0 | Pending caliper check | Opposite end |
| Output shaft diameter | Ø4.8 | Pending caliper check | Metal spline |
| Horn arm length (single arm) | ~16.0 | Pending caliper check | Shaft to hole |
| Wire lead | Brown / Red / Orange | — | GND / +5 V / PWM (JR) |
| Nominal travel | ~180° | — | Bench-measure safe mechanical range before hard stops |

Photo cross-check: on-hand units match smoke case / magenta label batch; ruler photo ~8–10 cm span — caliper + `tim_fit_test.3mf` confirm before locking final pockets.

---

## LilyGO T-Display-S3 AMOLED (1.91″)

Product: [LilyGO T-Display S3 AMOLED](https://lilygo.cc/products/t-display-s3-amoled)  
Reference STEP & schematics: [LilyGo-AMOLED-Series](https://github.com/Xinyuan-LilyGO/LilyGo-AMOLED-Series)

| Parameter | Nominal spec | Caliper verified? | Notes |
|-----------|--------------|-------------------|--------|
| MCU | ESP32-S3R8 | — | 16 MB flash, 8 MB OPI PSRAM, Wi-Fi + BLE 5 |
| Display controller | RM67162 | — | QSPI AMOLED |
| Resolution | 240 × 536 px | — | Portrait panel; TIM head uses **landscape** mounting |
| Active area | 19.8 × 44.22 mm | Pending caliper check | Visible pixels |
| Glass panel | 22.4 × 51.32 mm | Pending caliper check | Including bezel area |
| PCB envelope V1.0 | ~60.0 × 25.5 × 10.0 mm | Pending caliper check | Max cradle envelope in CAD |
| PCB envelope V2.0 | ~55.0 × 25.0 × 10.0 mm | Pending caliper check | Confirm revision before final print |

### Reserved GPIOs (display & board)

| Function | GPIO |
|----------|------|
| QSPI D0 / D1 / D2 / D3 | 18, 7, 48, 5 |
| QSPI SCLK / CS | 47, 6 |
| Display RST / TE | 17, 9 |
| V2.0 display power enable | 38 (V1.0: green LED circuit) |
| Battery ADC | 4 |
| BOOT | 0 |
| USB D± | 19, 20 |
| UART0 TX / RX | 43, 44 |
| Touch I2C (touch variant only) SDA / SCL / IRQ | 3, 2, 21 |

### Servo PWM (LEDC) — `firmware/include/tim_config.h`

| Servo | GPIO | Joint |
|-------|------|--------|
| 1 | 10 | Base yaw |
| 2 | 11 | Lower lateral |
| 3 | 12 | Neck pitch |
| 4 | 13 | Upper lateral |
| 5 | 14 | Head yaw (`invert: true` when mounted inverted behind cradle) |

**Must confirm against the exact board revision and header breakout before soldering.** Full power routing, BOM, and ASCII diagram: **[wiring.md](wiring.md)**.

### Optional PCA9685 (I2C PWM)

- **Qwiic / I2C** through the neck: **SDA + SCL** plus power — replaces five separate PWM conductors with two signal wires.
- Typical address **0x40** (check ADDR strap). Shares logic ground with ESP32-S3.

### Power

| Rail | Guidance |
|------|----------|
| Bench supply | **5 V 3–4 A USB-C** into base (see [wiring.md](wiring.md)) — feeds servos **and** LilyGO from one cord |
| Bulk cap | **1000 µF** across 5 V/GND in base |
| **Common GND** | Required between PSU, all servos, and ESP32-S3 |
| **Do not** | Power five MG90S from laptop USB or the LilyGO onboard 5 V regulator |

---

## Mechanical envelope (CAD v2)

| Parameter | Value | Notes |
|-----------|-------|--------|
| Base | **Ø120 mm × 32.5 mm** | Flat self-stabilizing saucer; **no ballast** (pennies/lead not required) |
| Total height | **~212 mm** | Neutral pose |
| Spine conduit | **Ø8.5 mm** | Continuous internal route base → head |
| Tipping margin | ~**60 mm** radius | CG inside footprint across lean/bow poses |

---

## Mechanical coordinate system

Right-handed frame, **millimeters**, used in `cad/params.py`, `cad/build_tim.py`, and firmware pose math.

| Axis | Direction |
|------|-----------|
| Origin | Center of **bottom face of base** on desk, **Z = 0** |
| **+Z** | Up along TIM’s spine |
| **−Y** | Forward — AMOLED looks toward user at neutral |
| **+X** | Robot’s left (viewer’s right when facing TIM’s front) |

### Joint axes

| Servo | Joint | Rotation axis |
|-------|--------|----------------|
| 1 | Base yaw | **Z** |
| 2 | Lower lateral | **Y** |
| 3 | Neck pitch | **X** |
| 4 | Upper lateral | **Y** (parallel to Servo 2) |
| 5 | Head yaw | **Z** |

**Servo 5 (head yaw):** Inverted inside the head, behind `head_cradle`. Servo 5’s lead stays in the head so **only four servo signal wires** route through the neck (Servos 1–4). Wiring details: [wiring.md](wiring.md).

Mechanical stop targets (design — confirm in CAD/firmware): base yaw ±45°, lateral & pitch ±30°, head yaw ±55°.

---

## Phase 1 checklist

- [ ] Caliper MG90S body, ears, boss, shaft, horn
- [ ] Identify LilyGO PCB revision (V1.0 / V2.0 / Touch) and measure envelope
- [ ] Mark verified fields in `cad/params.py`
- [ ] Assign five PWM pins or PCA9685 address and document in firmware
- [ ] Bench-test servo travel under load before installing mechanical stops

See also [wiring.md](wiring.md), [brief.md](brief.md), and [AGENTS.md](../AGENTS.md).