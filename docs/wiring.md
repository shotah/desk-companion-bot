# TIM wiring & power — practical build guide

Step-by-step power and signal routing for a **single USB-C desk cord** into the base, with the LilyGO in the head driving all five servos.  
Also see [hardware.md](hardware.md) (pinout, coordinates) and `firmware/include/tim_config.h` (GPIO map).

---

## 1. Do you need a PCA9685 servo driver?

**Short answer: No.**

The LilyGO T-Display-S3 AMOLED’s **ESP32-S3** has **8 hardware PWM (LEDC)** channels — enough to drive all **5** MG90S servos directly. Firmware uses **`GPIO 10–14`** (`firmware/include/tim_config.h`):

| Servo | Joint | GPIO (signal) |
|-------|--------|----------------|
| 1 | Base yaw | 10 |
| 2 | Lower lateral | 11 |
| 3 | Neck pitch | 12 |
| 4 | Upper lateral | 13 |
| 5 | Head yaw | 14 |

Verify these against your **exact V2.0 header breakout** before soldering.

**PCA9685 is optional** — add later only if you want the neck’s **four** PWM lines replaced by **two** I2C wires, or if you need more PWM outputs (extra servos, LEDs).

---

## 2. What to order (minimal BOM)

You already have: **5× MG90S** (horns & screws), **LilyGO T-Display-S3 AMOLED**, and solder/wire. Order **only** what’s below to power and wire TIM safely.

| Qty | Part | Why |
|-----|------|-----|
| **1×** | **5 V 3–4 A USB-C power supply** (e.g. Raspberry Pi 5 V 3 A/4 A USB-C PSU) | One desk cord powers **all 5 servos + LilyGO** via the base rear entry. **Never** run 5× MG90S from a laptop USB port or the LilyGO’s onboard regulator — stall bursts **~1.5–2.5 A** will brown-out and reboot the ESP32. |
| **1×** | **USB-C 5 V breakout** (with **5.1 kΩ CC** resistors on CC1/CC2) | ~$1–2; mounts in the base rear slot → `VBUS (5 V)` + `GND`. **Or:** 5.5 × 2.1 mm barrel jack + matching 5 V 3 A wall wart. |
| **1×** | **1000 µF electrolytic** (10 V or 16 V) | ~$0.25; solder across **5 V / GND** on the base bus to absorb startup/stall spikes. |
| **—** | **Flexible silicone wire**: **22 AWG** red/black (5 V/GND trunk); **26–28 AWG** (4 neck PWM signals) | Silicone flexes through ±30° neck bends without work-hardening. |
| **Opt.** | Small perfboard or 2×6 pin header (base distribution), heat-shrink, **M2 × 6–8 mm** (cradle/back; MG90S bags include ear/horn screws), **4× M2.5 × 8 mm** (head yaw mount → head shell) | Tidiness and fasteners only. |

---

## 3. Single-cable power & spine routing (ASCII)

Desk power enters the **rear (+Y) notch** of the **Ø120 mm** flat base. A **Ø8.5 mm** internal spine conduit runs base → turntable → joints 2–4 → head yaw slot → open bay behind Servo 5.

```text
  [Desk: 5 V 3 A USB-C PSU]
            |
            v
  +---------------------------+  rear +Y notch, Ø120 mm base
  |  USB-C 5V Breakout        |
  |  +=== 1000 µF ===+        |  cap: + to 5V, - to GND
  |  |  5V BUS  GND BUS  |    |  perfboard / header distribution
  +--|---------------------+--+
     |                     |
     |  Servo 1 (base yaw) |  Brown=GND, Red=5V from bus
     |  in base            |  Orange signal → UP spine → head GPIO 10
     |
     |  Ø8.5 mm SPINE (continuous conduit)
     |
     |  22 AWG  5V + GND TRUNK  ───────────────┐
     |       (straight to head)               |
     |                                          v
     |  Servo 2,3,4 (neck pockets)              |
     |    each ribbon → wire-exit channel       |
     |    Red/Brown tap trunk (or bus at base)  |
     |    Orange signals → UP ── GPIO 11,12,13  |
     |                                          |
     +------------------------------------------+
                        |
                        v
              +---------------------+
              |  HEAD (behind cradle)|
              |  LilyGO: 5V+GND trunk|
              |  PWM out GPIO 10-14  |
              |  Servo 5 INVERTED    |  all 3 wires LOCAL
              |  5V,GND,GPIO 14      |  (nothing down neck)
              +---------------------+
                        ^
              AMOLED face  -Y (forward)
```

**MG90S wire colors (JR):** Brown = GND, Red = +5 V, Orange = PWM signal.

### Wire count per section

| Section | What passes through | Notes |
|---------|---------------------|--------|
| **Base → joint 2** | 22 AWG **5 V + GND** trunk; **1×** signal (S1 → GPIO 10); S2/S3/S4 ribbons joining conduit | If power taps at each joint, bundle is roughly **2 power + 4 signals** ≈ **6–7 thin wires** (~4.5 mm OD) — fits **Ø8.5 mm** with margin. |
| **Joint 4 → head** | **2×** power (5 V/GND) + **4×** signals (S1–S4) = **6** silicone lines | Through **+Y** arcuate yaw slot into **~16.5 mm** bay behind inverted Servo 5. |
| **Head interior** | Servo 5: **5 V, GND, GPIO 14** only — **no neck run** | Set `invert: true` for `JOINT_HEAD_YAW` in `tim_config.h` once Servo 5 is mounted upside-down. |

### Flashing safety (read this)

Before plugging a **computer USB-C** into the **side of TIM’s head** to flash firmware:

1. **Unplug the base 5 V supply** so two 5 V sources never fight on the same rail, **or**
2. Add a **slide switch** or **Schottky diode** on the head’s 5 V feed from the trunk.

Data-only USB from the PC is fine; the risk is **dual 5 V power**.

---

## 4. Base stability (no ballast)

TIM’s base is a **low-profile saucer: Ø120 mm × 32.5 mm** (flat footprint, widened in CAD). **Total height ~212 mm** in neutral pose. Center of gravity stays inside a **~60 mm** tipping radius across lean/bow poses — **no pennies, lead, or sand ballast** required. The wide internal bay fits the USB-C breakout and **1000 µF** cap comfortably.

---

## Quick checklist

- [ ] One **5 V 3–4 A** supply → base breakout → bus + cap  
- [ ] **Common GND** everywhere (servos, LilyGO, PSU)  
- [ ] **Four** PWM lines in the neck; Servo 5 fully inside head  
- [ ] Confirm **GPIO 10–14** on real LilyGO headers  
- [ ] **Unplug base power** before head USB flash  

Return to [README.md](../README.md) for CAD/print commands; [hardware.md](hardware.md) for dimensions and coordinates.