#!/usr/bin/env python3
"""Generate Samurai Jack / graphic anime visor faces (536x240) for TIM AMOLED.

Usage:
    python3 assets/faces/build_gifs.py --preview
    python3 assets/faces/build_gifs.py --gifs
    python3 assets/faces/build_gifs.py --gifs --only male_dark
"""

from __future__ import annotations

import argparse
import math
import os
import subprocess
import tempfile
from dataclasses import dataclass

import cairo

W, H = 536, 240
LEFT_CX = 148.0
RIGHT_CX = 388.0
EYE_CY = 134.0

FPS = 15
FRAME_COUNT = 30  # 2.0 s seamless loop (authentic crisp anime cadence)

PERSONAS = ("male", "female")
THEMES = ("dark", "light")
EXPRESSIONS = (
    "neutral",
    "look",
    "lean",
    "bow",
    "dance",
    "sleepy",
    "look_left",
    "look_right",
    "lean_left",
    "lean_right",
)

CORE_EXPRESSIONS = ("neutral", "look", "lean", "bow", "dance", "sleepy")
DIR_EXPRESSIONS = ("look_left", "look_right", "lean_left", "lean_right")

PREVIEW_PEAK_T: dict[str, float] = {
    "neutral": 0.0,
    "look": 0.28,
    "lean": 0.50,
    "bow": 0.50,
    "dance": 0.125,  # peak energetic groove + playful wink beat
    "sleepy": 0.50,
    "look_left": 0.45,
    "look_right": 0.45,
    "lean_left": 0.50,
    "lean_right": 0.50,
}

COL_LABELS = (
    "NEUTRAL",
    "LOOK AROUND",
    "CURIOUS LEAN",
    "BOW",
    "WIGGLE DANCE",
    "SLEEPY",
)

DIR_COL_LABELS = (
    "LOOK LEFT",
    "LOOK RIGHT",
    "LEAN LEFT",
    "LEAN RIGHT",
)

ROW_SPECS = (
    ("male", "dark", "MALE · DARK"),
    ("male", "light", "MALE · LIGHT"),
    ("female", "dark", "FEMALE · DARK"),
    ("female", "light", "FEMALE · LIGHT"),
)

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ASSETS_FACES = os.path.join(REPO_ROOT, "assets", "faces")
GIF_ROOT = os.path.join(REPO_ROOT, "firmware", "data", "gifs")


def hex_rgb(color: str) -> tuple[float, float, float]:
    c = color.lstrip("#")
    return (int(c[0:2], 16) / 255.0, int(c[2:4], 16) / 255.0, int(c[4:6], 16) / 255.0)


def rgba(color: str, alpha: float = 1.0) -> tuple[float, float, float, float]:
    r, g, b = hex_rgb(color)
    return (r, g, b, alpha)


def clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, v))


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def smoothstep(e0: float, e1: float, x: float) -> float:
    if e0 == e1:
        return 1.0 if x >= e1 else 0.0
    t = clamp((x - e0) / (e1 - e0))
    return t * t * (3.0 - 2.0 * t)


def mirror_x(cx: float, lx: float, is_left: bool) -> float:
    """Map eye-local X (+lx = toward nose bridge, -lx = toward outer temple)."""
    return cx + lx if is_left else cx - lx


@dataclass
class ExprState:
    # Per-eye horizontal & vertical scaling (left, right) for theatrical asymmetry
    scale_x: tuple[float, float] = (1.0, 1.0)
    scale_y: tuple[float, float] = (1.0, 1.0)
    # Per-eye vertical offset & subtle cant angle (radians)
    eye_y_off: tuple[float, float] = (0.0, 0.0)
    eye_rot: tuple[float, float] = (0.0, 0.0)
    # Per-eye iris scale (dilate on excitement/curiosity, tighten on focus)
    iris_scale: tuple[float, float] = (1.0, 1.0)
    # 0 = fully open, 1 = fully closed from top
    top_lid: tuple[float, float] = (0.0, 0.0)
    # 0 = relaxed bottom lid, >0 = narrowed squint from bottom
    bot_lid: tuple[float, float] = (0.0, 0.0)
    # Brow vertical lift (+ = higher, - = lower) per eye
    brow_lift: tuple[float, float] = (0.0, 0.0)
    # Brow inner-end anger/concern tilt (+ = inner dips down / intense, - = inner lifts)
    brow_inner_dip: tuple[float, float] = (0.0, 0.0)
    # Gaze offsets in pixels
    gaze_x: float = 0.0
    gaze_y: float = 0.0
    # Whole-face vertical bounce
    bounce_y: float = 0.0
    # Closed happy crescent per eye (0 = open eye, 1 = happy arc) & arc arch multiplier
    happy_arc: tuple[float, float] = (0.0, 0.0)
    happy_depth: float = 1.0
    # Effects / anime props (0..1)
    star_eyes: float = 0.0
    iris_energy: float = 0.0
    iris_dim: float = 0.0
    blush: float = 0.0
    sparkles: float = 0.0
    question: float = 0.0
    question_side: int = 1  # +1 = right side, -1 = left side
    speed_lines: float = 0.0
    speed_side: int = 0     # 0 = both edges, -1 = left focus, +1 = right focus
    music_notes: float = 0.0
    energy_slashes: float = 0.0
    sleepy_z: float = 0.0
    phase: float = 0.0


def eval_expression(expr: str, t: float) -> ExprState:
    t = t % 1.0
    s = ExprState(phase=t)

    if expr == "neutral":
        s.bounce_y = math.sin(t * math.tau) * 1.5
        # Snappy graphic 2-beat blink
        if 0.76 <= t < 0.80:
            s.top_lid = (0.94, 0.94)
        elif 0.80 <= t < 0.84:
            s.top_lid = (0.35, 0.35)

    elif expr == "look":
        # Dramatic Samurai Jack razor-slit duel standoff!
        s.scale_x = (1.10, 1.10)
        s.scale_y = (0.86, 0.86)
        s.top_lid = (0.34, 0.34)
        s.bot_lid = (0.34, 0.34)
        s.eye_rot = (0.045, -0.045)   # fierce inward cant
        s.iris_scale = (0.86, 0.86)   # intense locked-in pupils
        s.brow_lift = (-13.0, -13.0)
        s.brow_inner_dip = (14.0, 14.0)
        sweep = 35.0
        if t < 0.22:
            u = smoothstep(0.0, 0.22, t)
            s.gaze_x = lerp(0.0, -sweep, u)
            s.speed_lines = smoothstep(0.06, 0.22, t)
        elif t < 0.48:
            s.gaze_x = -sweep
            s.speed_lines = 1.0
        elif t < 0.70:
            u = smoothstep(0.48, 0.70, t)
            s.gaze_x = lerp(-sweep, sweep, u)
            s.speed_lines = 1.0
        elif t < 0.86:
            s.gaze_x = sweep
            s.speed_lines = 1.0 - smoothstep(0.78, 0.86, t)
        else:
            u = smoothstep(0.86, 1.0, t)
            s.gaze_x = lerp(sweep, 0.0, u)

    elif expr == "lean":
        # Big theatrical asymmetry: HUGE wide-eyed left, tight skeptical squint right!
        u = smoothstep(0.0, 0.22, t) * (1.0 - smoothstep(0.82, 1.0, t))
        s.scale_x = (1.0 + 0.16 * u, 1.0 - 0.14 * u)
        s.scale_y = (1.0 + 0.34 * u, 1.0 - 0.26 * u)
        s.eye_y_off = (-8.0 * u, 9.0 * u)
        s.eye_rot = (-0.05 * u, 0.06 * u)
        s.iris_scale = (1.0 + 0.16 * u, 1.0 - 0.10 * u)
        s.top_lid = (0.0, 0.34 * u)
        s.bot_lid = (0.0, 0.16 * u)
        s.brow_lift = (26.0 * u, -14.0 * u)
        s.brow_inner_dip = (-9.0 * u, 14.0 * u)
        s.gaze_x = 22.0 * u
        s.gaze_y = -6.0 * u
        s.question = smoothstep(0.16, 0.32, t) * (1.0 - smoothstep(0.78, 0.92, t))

    elif expr == "bow":
        # Deep, bold, joyous sweeping crescents + elevated happy brows + strong blush
        u = smoothstep(0.05, 0.26, t) * (1.0 - smoothstep(0.84, 1.0, t))
        s.happy_arc = (u, u)
        s.happy_depth = 1.48
        s.scale_x = (1.08, 1.08)
        s.eye_y_off = (-4.0 * u, -4.0 * u)
        s.brow_lift = (18.0 * u, 18.0 * u)
        s.brow_inner_dip = (-11.0 * u, -11.0 * u)
        s.blush = u
        s.sparkles = smoothstep(0.18, 0.38, t) * (1.0 - smoothstep(0.80, 0.96, t))
        s.bounce_y = math.sin(t * math.tau) * 4.0

    elif expr == "dance":
        # Full hype theatrical groove: huge blazing star eye + cheeky alternating wink!
        beat = math.sin(t * math.tau * 2.0)
        s.bounce_y = -abs(beat) * 9.0 + 4.0
        s.star_eyes = 1.0
        s.iris_energy = 0.65 + 0.35 * abs(beat)
        s.music_notes = 1.0
        s.energy_slashes = 0.55 + 0.45 * abs(beat)
        s.blush = 0.75
        s.happy_depth = 1.32

        if beat > 0.30:
            # Left eye HUGE blazing star, right eye cheeky groove wink!
            s.scale_x = (1.14, 1.05)
            s.scale_y = (1.26, 1.0)
            s.iris_scale = (1.18, 1.0)
            s.eye_y_off = (-6.0, 4.0)
            s.eye_rot = (-0.04, 0.04)
            s.brow_lift = (17.0, 4.0)
            s.brow_inner_dip = (-6.0, -4.0)
            s.happy_arc = (0.0, 1.0)
        elif beat < -0.30:
            # Alternate beat: right eye HUGE blazing star, left eye cheeky wink!
            s.scale_x = (1.05, 1.14)
            s.scale_y = (1.0, 1.26)
            s.iris_scale = (1.0, 1.18)
            s.eye_y_off = (4.0, -6.0)
            s.eye_rot = (-0.04, 0.04)
            s.brow_lift = (4.0, 17.0)
            s.brow_inner_dip = (-4.0, -6.0)
            s.happy_arc = (1.0, 0.0)
        else:
            # Mid-beat: BOTH eyes wide blazing stars!
            s.scale_x = (1.12, 1.12)
            s.scale_y = (1.22, 1.22)
            s.iris_scale = (1.16, 1.16)
            s.brow_lift = (14.0, 14.0)
            s.brow_inner_dip = (-5.0, -5.0)
            s.happy_arc = (0.0, 0.0)

    elif expr in ("look_left", "look_right"):
        # Focused directional Samurai Jack whip-glance + intense hold + clean return
        sign = -1.0 if expr == "look_left" else 1.0
        hold = smoothstep(0.0, 0.20, t) * (1.0 - smoothstep(0.82, 1.0, t))
        s.scale_x = (1.0 + 0.10 * hold, 1.0 + 0.10 * hold)
        s.scale_y = (1.0 - 0.14 * hold, 1.0 - 0.14 * hold)
        s.top_lid = (0.34 * hold, 0.34 * hold)
        s.bot_lid = (0.34 * hold, 0.34 * hold)
        s.eye_rot = (0.045 * hold, -0.045 * hold)
        s.iris_scale = (1.0 - 0.14 * hold, 1.0 - 0.14 * hold)
        s.brow_lift = (-13.0 * hold, -13.0 * hold)
        s.brow_inner_dip = (14.0 * hold, 14.0 * hold)
        micro = math.sin(t * math.tau * 2.0) * 2.0 * hold
        s.gaze_x = sign * 36.0 * hold + micro
        s.speed_lines = smoothstep(0.10, 0.24, t) * (1.0 - smoothstep(0.76, 0.90, t))
        s.speed_side = -1 if expr == "look_left" else 1

    elif expr in ("lean_left", "lean_right"):
        # Exaggerated directional curious lean: big wide eye on lean side, skeptical squint opposite
        u = smoothstep(0.0, 0.22, t) * (1.0 - smoothstep(0.82, 1.0, t))
        if expr == "lean_left":
            s.scale_x = (1.0 + 0.16 * u, 1.0 - 0.14 * u)
            s.scale_y = (1.0 + 0.34 * u, 1.0 - 0.26 * u)
            s.eye_y_off = (-8.0 * u, 9.0 * u)
            s.eye_rot = (-0.055 * u, 0.06 * u)
            s.iris_scale = (1.0 + 0.16 * u, 1.0 - 0.10 * u)
            s.top_lid = (0.0, 0.34 * u)
            s.bot_lid = (0.0, 0.16 * u)
            s.brow_lift = (26.0 * u, -14.0 * u)
            s.brow_inner_dip = (-9.0 * u, 14.0 * u)
            s.gaze_x = -24.0 * u
            s.gaze_y = -6.0 * u
            s.question_side = -1
        else:
            s.scale_x = (1.0 - 0.14 * u, 1.0 + 0.16 * u)
            s.scale_y = (1.0 - 0.26 * u, 1.0 + 0.34 * u)
            s.eye_y_off = (9.0 * u, -8.0 * u)
            s.eye_rot = (-0.06 * u, 0.055 * u)
            s.iris_scale = (1.0 - 0.10 * u, 1.0 + 0.16 * u)
            s.top_lid = (0.34 * u, 0.0)
            s.bot_lid = (0.16 * u, 0.0)
            s.brow_lift = (-14.0 * u, 26.0 * u)
            s.brow_inner_dip = (14.0 * u, -9.0 * u)
            s.gaze_x = 24.0 * u
            s.gaze_y = -6.0 * u
            s.question_side = 1
        s.question = smoothstep(0.16, 0.32, t) * (1.0 - smoothstep(0.78, 0.92, t))

    elif expr == "sleepy":
        # Heavy exhausted droop: 64% closed slits, sunken low, drooping outer brows
        breath = math.sin(t * math.tau)
        s.scale_x = (0.96, 0.96)
        s.scale_y = (0.88, 0.88)
        s.eye_y_off = (12.0, 12.0)
        s.eye_rot = (-0.05, 0.05)     # gentle sad/sleepy outer droop
        s.top_lid = (0.64 + 0.06 * breath, 0.64 + 0.06 * breath)
        s.brow_lift = (-10.0 + 2.0 * breath, -10.0 + 2.0 * breath)
        s.brow_inner_dip = (-14.0, -14.0)
        s.gaze_y = 12.0
        s.bounce_y = breath * 2.5
        s.iris_dim = 0.28
        s.sleepy_z = 1.0

    return s


def palette_for(persona: str, theme: str) -> dict[str, tuple[float, float, float, float]]:
    if theme == "light":
        ink = rgba("#111318")
        return {
            "bg": rgba("#F7F2E7"),
            "frame": rgba("#111318", 0.22),
            "sclera": rgba("#FFFFFF"),
            "lid_shadow": rgba("#18222C", 0.16),
            "brow_main": ink,
            "brow_accent": rgba("#0F8E85") if persona == "male" else rgba("#C91E4A"),
            "lash": ink,
            "rim": ink,
            "glow": rgba("#000000", 0.0),
            "blush": rgba("#E84A43"),
            "gold": rgba("#E8A317"),
            "accent": rgba("#0E8A82") if persona == "male" else rgba("#D62849"),
            "prop_ink": ink,
            "lid_fill": rgba("#F7F2E7"),
            "dark_gap": rgba("#F7F2E7"),
        }

    # Dark mode — pure #000000 AMOLED black
    if persona == "male":
        accent = rgba("#26F0D2")
        sclera = rgba("#EEF7F7")
        brow_main = rgba("#ECF5F5")
    else:
        accent = rgba("#FF9638")
        sclera = rgba("#FFF4F0")
        brow_main = rgba("#FFF2EB")

    return {
        "bg": rgba("#000000"),
        "frame": rgba("#000000", 0.0),
        "sclera": sclera,
        "lid_shadow": rgba("#0A151E", 0.24),
        "brow_main": brow_main,
        "brow_accent": accent,
        "lash": brow_main,
        "rim": accent,
        "glow": accent,
        "blush": rgba("#FF5E6C"),
        "gold": rgba("#FFD147"),
        "accent": accent,
        "prop_ink": brow_main,
        "lid_fill": rgba("#000000"),
        "dark_gap": rgba("#000000"),
    }


def iris_palette(persona: str, energy: float, dim: float) -> dict[str, tuple[float, float, float, float]]:
    if persona == "male":
        outer = hex_rgb("#074E54")
        mid = hex_rgb("#13B5A8")
        inner = hex_rgb("#48FFE4")
        pupil = hex_rgb("#061216")
        if energy > 0:
            inner = (
                lerp(inner[0], 1.0, energy * 0.45),
                lerp(inner[1], 0.96, energy * 0.35),
                lerp(inner[2], 0.52, energy * 0.45),
            )
    else:
        outer = hex_rgb("#7A0B2B")
        mid = hex_rgb("#D81C4A")
        inner = hex_rgb("#FFA72B")
        pupil = hex_rgb("#18040B")
        if energy > 0:
            inner = (
                lerp(inner[0], 1.0, energy * 0.35),
                lerp(inner[1], 0.92, energy * 0.45),
                lerp(inner[2], 0.45, energy * 0.35),
            )

    if dim > 0:
        scale = 1.0 - dim
        outer = tuple(c * scale for c in outer)
        mid = tuple(c * scale for c in mid)
        inner = tuple(c * scale for c in inner)

    return {
        "outer": (*outer, 1.0),
        "mid": (*mid, 1.0),
        "inner": (*inner, 1.0),
        "pupil": (*pupil, 1.0),
        "hi": (1.0, 1.0, 1.0, 0.96),
        "hi2": (1.0, 1.0, 1.0, 0.80),
    }


def draw_four_point_star(
    ctx: cairo.Context,
    cx: float,
    cy: float,
    r_outer: float,
    r_inner_ratio: float = 0.24,
    rotation: float = 0.0,
) -> None:
    """Crisp concave 4-point anime star polygon."""
    r_in = r_outer * r_inner_ratio
    ctx.save()
    ctx.translate(cx, cy)
    ctx.rotate(rotation)
    ctx.new_path()
    for i in range(8):
        ang = i * (math.pi / 4.0) - math.pi / 2.0
        r = r_outer if (i % 2 == 0) else r_in
        px = math.cos(ang) * r
        py = math.sin(ang) * r
        if i == 0:
            ctx.move_to(px, py)
        else:
            ctx.line_to(px, py)
    ctx.close_path()
    ctx.restore()


# ---------------------------------------------------------------------------
# Eye aperture geometry (+lx = inner nose bridge, -lx = outer temple)
# ---------------------------------------------------------------------------

def trace_male_aperture(
    ctx: cairo.Context,
    cx: float,
    cy: float,
    is_left: bool,
    sy: float,
) -> None:
    """Sharp angular Samurai Jack trapezoidal widescreen eye (~148x54 px)."""
    pts = [
        (66.0, 10.0),    # inner sharp corner
        (56.0, -14.0),   # inner-upper slope
        (-12.0, -25.0),  # upper brow-line peak
        (-74.0, -26.0),  # outer sharp upper tip
        (-62.0, 4.0),    # outer cheek bevel
        (-36.0, 25.0),   # outer lower corner
        (38.0, 26.0),    # inner lower flat
    ]
    ctx.new_path()
    for i, (lx, ly) in enumerate(pts):
        x = mirror_x(cx, lx, is_left)
        y = cy + ly * sy
        if i == 0:
            ctx.move_to(x, y)
        else:
            ctx.line_to(x, y)
    ctx.close_path()


def trace_female_aperture(
    ctx: cairo.Context,
    cx: float,
    cy: float,
    is_left: bool,
    sy: float,
) -> None:
    """Sleek swept graphic anime almond (~144x68 px) with upturned outer corner."""
    def pt(lx: float, ly: float) -> tuple[float, float]:
        return (mirror_x(cx, lx, is_left), cy + ly * sy)

    p_in = pt(66.0, 12.0)
    p_top = pt(-6.0, -34.0)
    p_out = pt(-74.0, -12.0)
    p_bot = pt(6.0, 34.0)

    ctx.new_path()
    ctx.move_to(*p_in)
    # Inner -> top arch
    ctx.curve_to(*pt(48.0, -20.0), *pt(22.0, -34.0), *p_top)
    # Top arch -> upturned outer corner
    ctx.curve_to(*pt(-38.0, -34.0), *pt(-62.0, -26.0), *p_out)
    # Outer corner -> smooth lower rim
    ctx.curve_to(*pt(-60.0, 20.0), *pt(-26.0, 34.0), *p_bot)
    # Lower rim -> inner corner
    ctx.curve_to(*pt(34.0, 34.0), *pt(56.0, 24.0), *p_in)
    ctx.close_path()


def trace_aperture(
    ctx: cairo.Context,
    persona: str,
    cx: float,
    cy: float,
    is_left: bool,
    sy: float,
) -> None:
    if persona == "male":
        trace_male_aperture(ctx, cx, cy, is_left, sy)
    else:
        trace_female_aperture(ctx, cx, cy, is_left, sy)


# ---------------------------------------------------------------------------
# Sculpted calligraphic brows & lashes (filled polygons / Bezier ribbons)
# ---------------------------------------------------------------------------

def draw_male_brow(
    ctx: cairo.Context,
    cx: float,
    cy: float,
    is_left: bool,
    theme: str,
    pal: dict,
    lift: float,
    inner_dip: float,
) -> None:
    """Signature Samurai Jack heavy chiselled slab brow tapering to a katana tip."""
    base_y = cy - 46.0 - lift

    def pt(lx: float, ly: float) -> tuple[float, float]:
        return (mirror_x(cx, lx, is_left), base_y + ly)

    # Outer contour (clockwise in local coords)
    # +lx = inner nose side (thick chiselled cut), -lx = outer temple (needle point)
    poly = [
        pt(78.0, 4.0 + inner_dip),       # inner bottom corner
        pt(84.0, -17.0 + inner_dip),     # inner top chiselled slant
        pt(-22.0, -26.0 - inner_dip * 0.25),  # crisp upper ridge peak
        pt(-94.0, -14.0 - inner_dip * 0.25),  # razor outer tip
        pt(-30.0, -6.0 - inner_dip * 0.15),   # lower outer bevel
    ]

    ctx.new_path()
    ctx.move_to(*poly[0])
    for p in poly[1:]:
        ctx.line_to(*p)
    ctx.close_path()
    ctx.set_source_rgba(*pal["brow_main"])
    ctx.fill()

    if theme == "dark":
        # Crisp jade lower accent bevel along bottom edge of brow
        bevel = [
            pt(78.0, 5.0 + inner_dip),
            pt(80.0, -1.5 + inner_dip),
            pt(-30.0, -11.0 - inner_dip * 0.15),
            pt(-94.0, -14.0 - inner_dip * 0.25),
            pt(-30.0, -5.0 - inner_dip * 0.15),
        ]
        ctx.new_path()
        ctx.move_to(*bevel[0])
        for p in bevel[1:]:
            ctx.line_to(*p)
        ctx.close_path()
        ctx.set_source_rgba(*pal["brow_accent"])
        ctx.fill()


def draw_female_brow(
    ctx: cairo.Context,
    cx: float,
    cy: float,
    is_left: bool,
    theme: str,
    pal: dict,
    lift: float,
    inner_dip: float,
) -> None:
    """Sleek arched calligraphic Bezier brow tapering sharply to both ends."""
    base_y = cy - 56.0 - lift

    def pt(lx: float, ly: float) -> tuple[float, float]:
        return (mirror_x(cx, lx, is_left), base_y + ly)

    # Top edge inner -> arch -> razor outer tip, then return along lower curve
    p_in_bot = pt(64.0, 6.0 + inner_dip)
    p_in_top = pt(68.0, -4.0 + inner_dip)
    p_out = pt(-84.0, -4.0 - inner_dip * 0.25)

    ctx.new_path()
    ctx.move_to(*p_in_bot)
    ctx.line_to(*p_in_top)
    ctx.curve_to(
        *pt(26.0, -22.0 + inner_dip * 0.2),
        *pt(-24.0, -25.0 - inner_dip * 0.2),
        *p_out,
    )
    ctx.curve_to(
        *pt(-26.0, -13.0 - inner_dip * 0.2),
        *pt(22.0, -10.0 + inner_dip * 0.2),
        *p_in_bot,
    )
    ctx.close_path()
    ctx.set_source_rgba(*pal["brow_main"])
    ctx.fill()

    if theme == "dark":
        # Thin amber-coral luminous under-edge
        ctx.new_path()
        ctx.move_to(*p_in_bot)
        ctx.curve_to(
            *pt(22.0, -10.0 + inner_dip * 0.2),
            *pt(-26.0, -13.0 - inner_dip * 0.2),
            *p_out,
        )
        ctx.set_source_rgba(*pal["brow_accent"])
        ctx.set_line_width(3.2)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ctx.stroke()


def draw_male_upper_lash(
    ctx: cairo.Context,
    cx: float,
    cy: float,
    is_left: bool,
    sy: float,
    pal: dict,
    theme: str,
) -> None:
    """Heavy Samurai Jack upper lid katana bar + crisp lower accent rim."""
    def pt(lx: float, ly: float) -> tuple[float, float]:
        return (mirror_x(cx, lx, is_left), cy + ly * sy)

    # Filled upper lash bar hugging top edge and jutting cleanly outward
    bar = [
        pt(64.0, 4.0),
        pt(56.0, -15.0),
        pt(-12.0, -27.0),
        pt(-86.0, -29.0),  # crisp katana wing overhang
        pt(-72.0, -18.0),
        pt(-12.0, -18.0),
        pt(52.0, -7.0),
    ]
    if theme == "dark":
        # Pure black separation halo behind bright upper lash so it stays razor crisp
        ctx.new_path()
        ctx.move_to(*bar[0])
        for p in bar[1:]:
            ctx.line_to(*p)
        ctx.close_path()
        ctx.set_source_rgba(0.0, 0.0, 0.0, 1.0)
        ctx.set_line_width(5.0)
        ctx.set_line_join(cairo.LINE_JOIN_MITER)
        ctx.stroke()

    ctx.new_path()
    ctx.move_to(*bar[0])
    for p in bar[1:]:
        ctx.line_to(*p)
    ctx.close_path()
    ctx.set_source_rgba(*pal["lash"])
    ctx.fill()

    # Crisp thin lower eye outline (clean graphic line)
    ctx.new_path()
    ctx.move_to(*pt(-70.0, -12.0))
    ctx.line_to(*pt(-62.0, 4.0))
    ctx.line_to(*pt(-36.0, 25.0))
    ctx.line_to(*pt(38.0, 26.0))
    ctx.line_to(*pt(64.0, 11.0))
    ctx.set_source_rgba(*pal["rim"])
    ctx.set_line_width(3.0 if theme == "light" else 2.6)
    ctx.set_line_join(cairo.LINE_JOIN_MITER)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.stroke()


def draw_female_upper_lash(
    ctx: cairo.Context,
    cx: float,
    cy: float,
    is_left: bool,
    sy: float,
    pal: dict,
    theme: str,
) -> None:
    """Single continuous sculpted winged eyeliner + 2 sleek outer lash flicks."""
    def pt(lx: float, ly: float) -> tuple[float, float]:
        return (mirror_x(cx, lx, is_left), cy + ly * sy)

    # Sculpted filled wing: follows exact upper Bezier, thickens toward outer third,
    # sweeps seamlessly upward-outward into a razor point
    p_in = pt(67.0, 11.0)
    p_wing = pt(-95.0, -34.0)
    p_out = pt(-73.0, -11.0)

    def trace_wing() -> None:
        ctx.new_path()
        ctx.move_to(*p_in)
        # Outer (upper) contour of eyeliner
        ctx.curve_to(*pt(48.0, -25.0), *pt(18.0, -42.0), *pt(-14.0, -42.0))
        ctx.curve_to(*pt(-48.0, -42.0), *pt(-72.0, -33.0), *p_wing)
        # Underside of sharp wing sweeping back into outer corner
        ctx.curve_to(*pt(-84.0, -18.0), *pt(-78.0, -13.0), *p_out)
        # Inner (lower) edge hugging the eye aperture tightly
        ctx.curve_to(*pt(-60.0, -25.0), *pt(-36.0, -31.0), *pt(-6.0, -31.0))
        ctx.curve_to(*pt(22.0, -31.0), *pt(48.0, -17.0), *p_in)
        ctx.close_path()

    if theme == "dark":
        trace_wing()
        ctx.set_source_rgba(0.0, 0.0, 0.0, 1.0)
        ctx.set_line_width(5.0)
        ctx.stroke()

    trace_wing()
    ctx.set_source_rgba(*pal["lash"])
    ctx.fill()

    # Two delicate tapered outer lash flicks sprouting directly from the upper wing
    for base_lx, base_ly, tip_lx, tip_ly in (
        (-62.0, -28.0, -78.0, -45.0),
        (-74.0, -24.0, -94.0, -18.0),
    ):
        ctx.new_path()
        ctx.move_to(*pt(base_lx, base_ly - 2.5))
        ctx.line_to(*pt(tip_lx, tip_ly))
        ctx.line_to(*pt(base_lx + 3.0, base_ly + 3.0))
        ctx.close_path()
        ctx.set_source_rgba(*pal["lash"])
        ctx.fill()

    # Delicate clean lower rim (strongest outer-center, tapering cleanly inward)
    ctx.new_path()
    ctx.move_to(*pt(-71.0, -8.0))
    ctx.curve_to(*pt(-58.0, 20.0), *pt(-26.0, 34.0), *pt(6.0, 34.0))
    ctx.curve_to(*pt(34.0, 34.0), *pt(54.0, 24.0), *pt(63.0, 15.0))
    ctx.set_source_rgba(*pal["rim"])
    ctx.set_line_width(2.6 if theme == "light" else 2.2)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.stroke()


# ---------------------------------------------------------------------------
# Cel-shaded Iris (Jade-Teal Male / Crimson-Amber Female)
# ---------------------------------------------------------------------------

def draw_iris(
    ctx: cairo.Context,
    persona: str,
    cx: float,
    cy: float,
    state: ExprState,
    eye_idx: int = 0,
) -> None:
    ic = iris_palette(persona, state.iris_energy, state.iris_dim)
    icx = cx + state.gaze_x
    icy = cy + state.gaze_y + (2.0 if persona == "male" else 3.0)

    iscale = state.iris_scale[eye_idx]
    rx = (32.0 if persona == "male" else 33.0) * iscale
    ry = (30.0 if persona == "male" else 34.0) * iscale

    ctx.save()
    ctx.translate(icx, icy)

    # 1. Outer deep cel ring
    ctx.save()
    ctx.scale(rx, ry)
    ctx.arc(0.0, 0.0, 1.0, 0.0, math.tau)
    ctx.restore()
    ctx.set_source_rgba(*ic["outer"])
    ctx.fill()

    # 2. Saturated mid iris body
    ctx.save()
    ctx.scale(rx * 0.84, ry * 0.84)
    ctx.arc(0.0, 0.02, 1.0, 0.0, math.tau)
    ctx.restore()
    ctx.set_source_rgba(*ic["mid"])
    ctx.fill()

    # 3. Luminous lower cel crescent (clipped inside mid iris)
    ctx.save()
    ctx.save()
    ctx.scale(rx * 0.82, ry * 0.82)
    ctx.arc(0.0, 0.02, 1.0, 0.0, math.tau)
    ctx.restore()
    ctx.clip()

    ctx.save()
    ctx.scale(rx * 0.72, ry * 0.52)
    ctx.arc(0.0, 0.72, 1.0, 0.0, math.tau)
    ctx.restore()
    ctx.set_source_rgba(*ic["inner"])
    ctx.fill()
    ctx.restore()

    # 4. Crisp dark pupil
    prx = rx * (0.40 if persona == "male" else 0.42)
    pry = ry * (0.42 if persona == "male" else 0.44)
    ctx.save()
    ctx.scale(prx, pry)
    ctx.arc(0.0, 0.0, 1.0, 0.0, math.tau)
    ctx.restore()
    ctx.set_source_rgba(*ic["pupil"])
    ctx.fill()

    # 5. Dance golden 4-point star catchlight OR signature anime highlights
    if state.star_eyes > 0.3:
        star_r = rx * (0.56 + 0.08 * math.sin(state.phase * math.tau * 4.0))
        draw_four_point_star(ctx, 0.0, 0.0, star_r, r_inner_ratio=0.25)
        ctx.set_source_rgba(1.0, 0.84, 0.28, 0.98)
        ctx.fill()
        draw_four_point_star(ctx, 0.0, 0.0, star_r * 0.52, r_inner_ratio=0.28)
        ctx.set_source_rgba(1.0, 1.0, 1.0, 0.98)
        ctx.fill()

    # Crisp upper-left angled graphic specular catchlight
    ctx.save()
    ctx.translate(-rx * 0.36, -ry * 0.34)
    ctx.rotate(-0.32)
    if persona == "male":
        # Razor graphic parallelogram catchlight
        ctx.new_path()
        ctx.move_to(-8.0, -4.5)
        ctx.line_to(9.0, -4.5)
        ctx.line_to(6.0, 4.5)
        ctx.line_to(-11.0, 4.5)
        ctx.close_path()
    else:
        # Bright anime oval-diamond catchlight
        ctx.scale(9.0, 6.5)
        ctx.arc(0.0, 0.0, 1.0, 0.0, math.tau)
    ctx.restore()
    ctx.set_source_rgba(*ic["hi"])
    ctx.fill()

    # Crisp secondary lower-right glint
    if persona == "female":
        draw_four_point_star(ctx, rx * 0.34, ry * 0.36, 6.5, r_inner_ratio=0.34)
        ctx.set_source_rgba(*ic["hi2"])
        ctx.fill()
    else:
        ctx.arc(rx * 0.34, ry * 0.34, 3.6, 0.0, math.tau)
        ctx.set_source_rgba(*ic["hi2"])
        ctx.fill()

    ctx.restore()


# ---------------------------------------------------------------------------
# Happy Crescent Smile Eye (Bow / Dance Wink)
# ---------------------------------------------------------------------------

def draw_happy_crescent(
    ctx: cairo.Context,
    persona: str,
    cx: float,
    cy: float,
    is_left: bool,
    pal: dict,
    theme: str,
    depth: float = 1.0,
) -> None:
    """Filled sculpted upward graphic arc (⌒) with bold exaggerated sweep."""
    def pt(lx: float, ly: float) -> tuple[float, float]:
        return (mirror_x(cx, lx, is_left), cy + ly * depth)

    def trace_arc() -> None:
        ctx.new_path()
        if persona == "male":
            # Bold sweeping Samurai Jack joyous arc
            ctx.move_to(*pt(64.0, 16.0))
            ctx.curve_to(*pt(36.0, -28.0), *pt(-32.0, -28.0), *pt(-70.0, 14.0))
            ctx.curve_to(*pt(-32.0, -11.0), *pt(34.0, -11.0), *pt(64.0, 16.0))
            ctx.close_path()
        else:
            # Sweeping winged joyous crescent
            ctx.move_to(*pt(62.0, 18.0))
            ctx.curve_to(*pt(32.0, -30.0), *pt(-32.0, -32.0), *pt(-82.0, 6.0))
            # Swept winged outer tip
            ctx.line_to(*pt(-96.0, -9.0))
            ctx.curve_to(*pt(-80.0, 11.0), *pt(-72.0, 16.0), *pt(-62.0, 16.0))
            ctx.curve_to(*pt(-28.0, -11.0), *pt(30.0, -11.0), *pt(62.0, 18.0))
            ctx.close_path()

    if theme == "dark":
        # Subtle colored AMOLED glow behind bright arc
        trace_arc()
        g = pal["glow"]
        ctx.set_source_rgba(g[0], g[1], g[2], 0.35)
        ctx.set_line_width(9.0)
        ctx.set_line_join(cairo.LINE_JOIN_ROUND)
        ctx.stroke()

    trace_arc()
    ctx.set_source_rgba(*pal["lash"])
    ctx.fill()


# ---------------------------------------------------------------------------
# Anime Props (Blush, 4-point Sparkles, Bold '?', Speed Lines, Music, Zzz)
# ---------------------------------------------------------------------------

def draw_blush(
    ctx: cairo.Context,
    cx: float,
    cy: float,
    amount: float,
    pal: dict,
) -> None:
    if amount <= 0.05:
        return
    c = pal["blush"]
    ctx.save()
    ctx.set_source_rgba(c[0], c[1], c[2], 0.88 * amount)
    ctx.set_line_width(3.8)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    by = cy + 48.0
    for ox in (-32.0, -14.0, 4.0, 22.0):
        ctx.move_to(cx + ox - 5.5, by + 8.5)
        ctx.line_to(cx + ox + 7.5, by - 9.5)
    ctx.stroke()
    ctx.restore()


def draw_bow_sparkles(
    ctx: cairo.Context,
    amount: float,
    phase: float,
    pal: dict,
) -> None:
    if amount <= 0.05:
        return
    pulse = 0.85 + 0.20 * math.sin(phase * math.tau * 2.0)
    g = pal["gold"]
    specs = (
        (54.0, 62.0, 17.0 * pulse),
        (482.0, 58.0, 15.0 * (1.85 - pulse)),
        (268.0, 46.0, 11.0 * pulse),
    )
    for sx, sy, sr in specs:
        draw_four_point_star(ctx, sx, sy, sr, r_inner_ratio=0.22)
        ctx.set_source_rgba(g[0], g[1], g[2], 0.95 * amount)
        ctx.fill()
        draw_four_point_star(ctx, sx, sy, sr * 0.45, r_inner_ratio=0.26)
        ctx.set_source_rgba(1.0, 1.0, 1.0, 0.9 * amount)
        ctx.fill()


def draw_question_mark(
    ctx: cairo.Context,
    amount: float,
    phase: float,
    theme: str,
    pal: dict,
    side: int = 1,
) -> None:
    if amount <= 0.05:
        return
    pop = 0.75 + 0.25 * amount
    bob = math.sin(phase * math.tau * 2.0) * 3.0
    qx = 500.0 if side >= 0 else 36.0
    qrot = 0.14 if side >= 0 else -0.14
    ctx.save()
    ctx.translate(qx, 52.0 + bob)
    ctx.rotate(qrot)
    ctx.scale(pop, pop)
    ctx.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    ctx.set_font_size(54.0)
    ext = ctx.text_extents("?")
    tx = -ext.width / 2.0 - ext.x_bearing
    ty = ext.height / 2.0
    ctx.move_to(tx, ty)
    ctx.text_path("?")

    if theme == "light":
        ctx.set_source_rgba(*pal["accent"])
        ctx.fill_preserve()
        ctx.set_source_rgba(*pal["prop_ink"])
        ctx.set_line_width(3.0)
        ctx.stroke()
    else:
        g = pal["accent"]
        ctx.set_source_rgba(g[0], g[1], g[2], 0.35 * amount)
        ctx.set_line_width(8.0)
        ctx.stroke_preserve()
        ctx.set_source_rgba(g[0], g[1], g[2], amount)
        ctx.fill()
    ctx.restore()


def draw_speed_lines(
    ctx: cairo.Context,
    amount: float,
    phase: float,
    theme: str,
    pal: dict,
    side: int = 0,
) -> None:
    if amount <= 0.08:
        return
    col = pal["prop_ink"]
    alpha = (0.75 if theme == "light" else 0.55) * amount
    ctx.save()
    ctx.set_source_rgba(col[0], col[1], col[2], alpha)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    jitter = math.sin(phase * math.tau * 6.0) * 4.0
    rows = (
        (78.0, 38.0, 3.0),
        (114.0, 52.0, 3.8),
        (148.0, 44.0, 3.2),
        (182.0, 30.0, 2.4),
    )
    for y, length, lw in rows:
        ctx.set_line_width(lw)
        if side <= 0:
            # Left edge (stronger when looking left)
            boost = 1.28 if side < 0 else 1.0
            ctx.move_to(6.0, y)
            ctx.line_to(6.0 + length * boost + jitter, y)
        if side >= 0:
            # Right edge (stronger when looking right)
            boost = 1.28 if side > 0 else 1.0
            ctx.move_to(W - 6.0, y)
            ctx.line_to(W - 6.0 - length * boost + jitter, y)
        ctx.stroke()
    ctx.restore()


def draw_music_and_energy(
    ctx: cairo.Context,
    state: ExprState,
    pal: dict,
) -> None:
    if state.music_notes > 0.08:
        bob = math.sin(state.phase * math.tau * 4.0) * 4.0
        col = pal["gold"]
        ctx.save()
        ctx.translate(22.0, 38.0 + bob)
        ctx.set_source_rgba(col[0], col[1], col[2], 0.95)
        # Double beamed eighth-note (♫)
        ctx.set_line_width(3.6)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        # Note heads
        for nx, ny in ((0.0, 12.0), (22.0, 6.0)):
            ctx.save()
            ctx.translate(nx, ny)
            ctx.rotate(-0.35)
            ctx.scale(6.8, 4.8)
            ctx.arc(0.0, 0.0, 1.0, 0.0, math.tau)
            ctx.restore()
            ctx.fill()
        # Stems + slanted beam
        ctx.move_to(5.5, 11.0)
        ctx.line_to(5.5, -18.0)
        ctx.line_to(27.5, -24.0)
        ctx.line_to(27.5, 5.0)
        ctx.stroke()
        ctx.set_line_width(5.5)
        ctx.move_to(5.5, -18.0)
        ctx.line_to(27.5, -24.0)
        ctx.stroke()
        ctx.restore()

        # Right-side single sparkling note
        ctx.save()
        ctx.translate(492.0, 58.0 - bob)
        ctx.set_source_rgba(*pal["accent"])
        ctx.save()
        ctx.translate(0.0, 10.0)
        ctx.rotate(-0.35)
        ctx.scale(6.5, 4.6)
        ctx.arc(0.0, 0.0, 1.0, 0.0, math.tau)
        ctx.restore()
        ctx.fill()
        ctx.set_line_width(3.4)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ctx.move_to(5.5, 9.0)
        ctx.line_to(5.5, -18.0)
        ctx.curve_to(14.0, -15.0, 18.0, -7.0, 14.0, -1.0)
        ctx.stroke()
        ctx.restore()

    if state.energy_slashes > 0.15:
        c = pal["accent"]
        ctx.save()
        ctx.set_source_rgba(c[0], c[1], c[2], 0.85 * state.energy_slashes)
        ctx.set_line_width(3.2)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        # Left bottom-corner kinetic burst ticks
        ctx.move_to(14.0, 198.0)
        ctx.line_to(44.0, 176.0)
        ctx.move_to(22.0, 214.0)
        ctx.line_to(52.0, 194.0)
        # Right bottom-corner kinetic burst ticks
        ctx.move_to(W - 14.0, 198.0)
        ctx.line_to(W - 44.0, 176.0)
        ctx.move_to(W - 22.0, 214.0)
        ctx.line_to(W - 52.0, 194.0)
        ctx.stroke()
        ctx.restore()


def draw_sleepy_z(
    ctx: cairo.Context,
    amount: float,
    phase: float,
    pal: dict,
) -> None:
    if amount <= 0.05:
        return
    drift = math.sin(phase * math.tau) * 5.0
    col = pal["prop_ink"]
    ctx.save()
    ctx.select_font_face("Sans", cairo.FONT_SLANT_ITALIC, cairo.FONT_WEIGHT_BOLD)
    for char, size, x, y, alpha in (
        ("Z", 42.0, 488.0, 46.0 - drift, 0.96),
        ("z", 27.0, 462.0, 72.0 - drift * 0.65, 0.78),
        ("z", 17.0, 444.0, 90.0 - drift * 0.35, 0.54),
    ):
        ctx.set_font_size(size)
        ctx.set_source_rgba(col[0], col[1], col[2], alpha * amount)
        ctx.move_to(x, y)
        ctx.show_text(char)
    ctx.restore()


# ---------------------------------------------------------------------------
# Full Frame Renderer (536 x 240)
# ---------------------------------------------------------------------------

def render_frame(
    ctx: cairo.Context,
    persona: str,
    theme: str,
    expression: str,
    t: float,
) -> None:
    state = eval_expression(expression, t)
    pal = palette_for(persona, theme)

    # Background
    ctx.set_source_rgba(*pal["bg"])
    ctx.paint()

    if theme == "light":
        # Subtle cinema woodblock hairline border
        ctx.set_source_rgba(*pal["frame"])
        ctx.set_line_width(2.0)
        ctx.rectangle(3.0, 3.0, W - 6.0, H - 6.0)
        ctx.stroke()

    # Background speed lines
    draw_speed_lines(ctx, state.speed_lines, state.phase, theme, pal, side=state.speed_side)

    base_cy = EYE_CY + state.bounce_y

    for idx, (cx, is_left) in enumerate(((LEFT_CX, True), (RIGHT_CX, False))):
        sx = state.scale_x[idx]
        sy = state.scale_y[idx]
        ecy = base_cy + state.eye_y_off[idx]
        rot = state.eye_rot[idx]
        lift = state.brow_lift[idx]
        inner_dip = state.brow_inner_dip[idx]
        happy = state.happy_arc[idx]

        ctx.save()
        ctx.translate(cx, ecy)
        ctx.rotate(rot)
        ctx.scale(sx, 1.0)
        ctx.translate(-cx, -ecy)

        # 1. Draw Eye (either happy crescent OR open clipped Samurai Jack eye)
        if happy > 0.55:
            draw_happy_crescent(
                ctx, persona, cx, ecy + 4.0, is_left, pal, theme, depth=state.happy_depth
            )
        else:
            half_h = (27.0 if persona == "male" else 35.0) * sy
            top_drop = state.top_lid[idx]
            bot_rise = state.bot_lid[idx]
            top_lid_y = (ecy - half_h) + top_drop * (half_h * 1.88)
            bot_lid_y = (ecy + half_h) - bot_rise * (half_h * 0.72)

            if theme == "dark":
                # Soft AMOLED aura clipped to the open slit (pure #000000 outside)
                ctx.save()
                ctx.rectangle(0.0, top_lid_y - 6.0, W, (bot_lid_y - top_lid_y) + 12.0)
                ctx.clip()
                trace_aperture(ctx, persona, cx, ecy, is_left, sy)
                g = pal["glow"]
                ctx.set_source_rgba(g[0], g[1], g[2], 0.24)
                ctx.set_line_width(12.0)
                ctx.stroke()
                ctx.restore()

            # Open eye contents clipped to aperture AND between top_lid_y..bot_lid_y
            if top_lid_y < bot_lid_y - 2.0:
                ctx.save()
                trace_aperture(ctx, persona, cx, ecy, is_left, sy)
                ctx.clip()

                ctx.rectangle(0.0, top_lid_y, W, bot_lid_y - top_lid_y)
                ctx.clip()

                # Sclera fill
                ctx.set_source_rgba(*pal["sclera"])
                ctx.paint()

                # Iris + pupil + specular catchlights
                draw_iris(ctx, persona, cx, ecy, state, eye_idx=idx)

                # Authentic anime upper-eyelid cel shadow strip
                shadow_h = 12.0 if persona == "male" else 14.0
                ctx.set_source_rgba(*pal["lid_shadow"])
                ctx.rectangle(cx - 110.0, top_lid_y, 220.0, shadow_h)
                ctx.fill()

                ctx.restore()

            # Lashes & rims (clipped cleanly below top_lid_y when lid drops so no stray double bar!)
            ctx.save()
            if top_drop > 0.14:
                ctx.rectangle(0.0, top_lid_y - 2.0, W, (bot_lid_y - top_lid_y) + 14.0)
                ctx.clip()
            elif bot_rise > 0.12:
                ctx.rectangle(0.0, 0.0, W, bot_lid_y + 2.0)
                ctx.clip()

            if persona == "male":
                draw_male_upper_lash(ctx, cx, ecy, is_left, sy, pal, theme)
            else:
                draw_female_upper_lash(ctx, cx, ecy, is_left, sy, pal, theme)
            ctx.restore()

            # Crisp graphic upper-eyelid bar at top_lid_y when narrowed/squinting/sleepy
            if top_drop > 0.14:
                inner_x = mirror_x(cx, 66.0, is_left)
                outer_x = mirror_x(cx, -84.0 if persona == "male" else -90.0, is_left)
                lid_thick = 7.5 if persona == "male" else 6.0
                if theme == "dark":
                    ctx.new_path()
                    ctx.move_to(inner_x, top_lid_y)
                    ctx.line_to(outer_x, top_lid_y - (4.0 if persona == "female" else 1.0))
                    ctx.set_source_rgba(0.0, 0.0, 0.0, 1.0)
                    ctx.set_line_width(lid_thick + 4.0)
                    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
                    ctx.stroke()

                ctx.new_path()
                ctx.move_to(inner_x, top_lid_y)
                ctx.line_to(outer_x, top_lid_y - (4.0 if persona == "female" else 1.0))
                ctx.set_source_rgba(*pal["lash"])
                ctx.set_line_width(lid_thick)
                ctx.set_line_cap(cairo.LINE_CAP_ROUND)
                ctx.stroke()

                # Female keeps a sleek upturned lash wing even when half-closed!
                if persona == "female":
                    tip_x = mirror_x(cx, -100.0, is_left)
                    ctx.new_path()
                    ctx.move_to(outer_x, top_lid_y - 6.0)
                    ctx.line_to(tip_x, top_lid_y - 16.0)
                    ctx.line_to(mirror_x(cx, -76.0, is_left), top_lid_y + 1.0)
                    ctx.close_path()
                    ctx.set_source_rgba(*pal["lash"])
                    ctx.fill()

            # Crisp lower squint edge when bot_rise > 0.12
            if bot_rise > 0.12:
                ctx.save()
                trace_aperture(ctx, persona, cx, ecy, is_left, sy)
                ctx.clip()
                ctx.set_source_rgba(*pal["lid_fill"])
                ctx.rectangle(0.0, bot_lid_y, W, H - bot_lid_y)
                ctx.fill()
                ctx.set_source_rgba(*pal["rim"])
                ctx.set_line_width(3.4)
                ctx.move_to(cx - 100.0, bot_lid_y)
                ctx.line_to(cx + 100.0, bot_lid_y)
                ctx.stroke()
                ctx.restore()

        # 2. Always draw sculpted Samurai Jack / Kunoichi brow above the eye
        if persona == "male":
            draw_male_brow(ctx, cx, ecy, is_left, theme, pal, lift, inner_dip)
        else:
            draw_female_brow(ctx, cx, ecy, is_left, theme, pal, lift, inner_dip)

        # 3. Blush slashes under each eye when active
        draw_blush(ctx, cx, ecy, state.blush, pal)
        ctx.restore()

    # Foreground anime props
    draw_bow_sparkles(ctx, state.sparkles, state.phase, pal)
    draw_question_mark(ctx, state.question, state.phase, theme, pal, side=state.question_side)
    draw_music_and_energy(ctx, state, pal)
    draw_sleepy_z(ctx, state.sleepy_z, state.phase, pal)


# ---------------------------------------------------------------------------
# Preview Contact Sheet & Full-Res Close-Up
# ---------------------------------------------------------------------------

def render_surface(persona: str, theme: str, expression: str, t: float) -> cairo.ImageSurface:
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    ctx = cairo.Context(surf)
    ctx.set_antialias(cairo.ANTIALIAS_BEST)
    render_frame(ctx, persona, theme, expression, t)
    return surf


def _render_contact_grid(
    expressions: tuple[str, ...],
    col_labels: tuple[str, ...],
    out_path: str,
) -> str:
    cell_w, cell_h = 268, 120
    left_label_w = 152
    top_header_h = 44
    gap_x, gap_y = 14, 16
    pad = 22

    sheet_w = pad * 2 + left_label_w + len(expressions) * cell_w + (len(expressions) - 1) * gap_x
    sheet_h = pad * 2 + top_header_h + len(ROW_SPECS) * cell_h + (len(ROW_SPECS) - 1) * gap_y

    sheet = cairo.ImageSurface(cairo.FORMAT_ARGB32, sheet_w, sheet_h)
    ctx = cairo.Context(sheet)
    ctx.set_source_rgb(*hex_rgb("#181C24"))
    ctx.paint()

    ctx.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)

    ctx.set_font_size(14.0)
    for c_idx, label in enumerate(col_labels):
        cx = pad + left_label_w + c_idx * (cell_w + gap_x) + cell_w / 2.0
        ext = ctx.text_extents(label)
        ctx.set_source_rgb(*hex_rgb("#D8E0EC"))
        ctx.move_to(cx - ext.width / 2.0, pad + 24.0)
        ctx.show_text(label)

    for r_idx, (persona, theme, row_label) in enumerate(ROW_SPECS):
        ry = pad + top_header_h + r_idx * (cell_h + gap_y)
        ctx.set_font_size(13.0)
        ctx.set_source_rgb(*hex_rgb("#C4CEDE"))
        ctx.move_to(pad, ry + cell_h / 2.0 + 5.0)
        ctx.show_text(row_label)

        for c_idx, expr in enumerate(expressions):
            rx = pad + left_label_w + c_idx * (cell_w + gap_x)
            tile = render_surface(persona, theme, expr, PREVIEW_PEAK_T[expr])

            ctx.save()
            ctx.translate(rx, ry)
            ctx.scale(cell_w / float(W), cell_h / float(H))
            ctx.set_source_surface(tile, 0, 0)
            ctx.paint()
            ctx.restore()

            ctx.set_source_rgb(*hex_rgb("#3A4254"))
            ctx.set_line_width(1.5)
            ctx.rectangle(rx - 0.5, ry - 0.5, cell_w + 1.0, cell_h + 1.0)
            ctx.stroke()

    sheet.write_to_png(out_path)
    return out_path


def build_previews() -> tuple[str, str, str]:
    os.makedirs(ASSETS_FACES, exist_ok=True)

    # 1. Core 4x6 Contact Sheet
    sheet_path = _render_contact_grid(
        CORE_EXPRESSIONS,
        COL_LABELS,
        os.path.join(ASSETS_FACES, "preview_contact_sheet.png"),
    )

    # 2. Directional 4x4 Contact Sheet (Look Left/Right + Lean Left/Right)
    dir_path = _render_contact_grid(
        DIR_EXPRESSIONS,
        DIR_COL_LABELS,
        os.path.join(ASSETS_FACES, "preview_directional.png"),
    )

    # 3. 2x2 Full-Resolution (1:1 536x240) Close-Up
    close_tiles = (
        ("male", "dark", "lean", "MALE · DARK · CURIOUS LEAN"),
        ("male", "light", "look", "MALE · LIGHT · LOOK AROUND"),
        ("female", "dark", "dance", "FEMALE · DARK · WIGGLE DANCE"),
        ("female", "light", "bow", "FEMALE · LIGHT · BOW"),
    )
    c_pad = 24
    c_gap_x = 24
    c_label_h = 26
    c_gap_y = 24
    close_w = c_pad * 2 + 2 * W + c_gap_x
    close_h = c_pad * 2 + 2 * (c_label_h + H) + c_gap_y

    close = cairo.ImageSurface(cairo.FORMAT_ARGB32, close_w, close_h)
    cctx = cairo.Context(close)
    cctx.set_source_rgb(*hex_rgb("#181C24"))
    cctx.paint()
    cctx.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cctx.set_font_size(14.0)

    for idx, (persona, theme, expr, title) in enumerate(close_tiles):
        col = idx % 2
        row = idx // 2
        x = c_pad + col * (W + c_gap_x)
        y_label = c_pad + row * (c_label_h + H + c_gap_y)
        y_tile = y_label + c_label_h

        cctx.set_source_rgb(*hex_rgb("#D8E0EC"))
        cctx.move_to(x, y_label + 18.0)
        cctx.show_text(title)

        tile = render_surface(persona, theme, expr, PREVIEW_PEAK_T[expr])
        cctx.set_source_surface(tile, x, y_tile)
        cctx.paint()

        cctx.set_source_rgb(*hex_rgb("#3A4254"))
        cctx.set_line_width(1.5)
        cctx.rectangle(x - 0.5, y_tile - 0.5, W + 1.0, H + 1.0)
        cctx.stroke()

    close_path = os.path.join(ASSETS_FACES, "preview_closeup.png")
    close.write_to_png(close_path)
    return sheet_path, dir_path, close_path


# ---------------------------------------------------------------------------
# GIF Baking via ffmpeg (2-pass crisp cel palette, zero dithering)
# ---------------------------------------------------------------------------

def bake_gif(persona: str, theme: str, expression: str) -> str:
    out_dir = os.path.join(GIF_ROOT, f"{persona}_{theme}")
    os.makedirs(out_dir, exist_ok=True)
    out_gif = os.path.join(out_dir, f"{expression}.gif")

    with tempfile.TemporaryDirectory() as tmp:
        for i in range(FRAME_COUNT):
            surf = render_surface(persona, theme, expression, i / float(FRAME_COUNT))
            surf.write_to_png(os.path.join(tmp, f"frame_{i:03d}.png"))

        pattern = os.path.join(tmp, "frame_%03d.png")
        palette = os.path.join(tmp, "palette.png")

        subprocess.run(
            [
                "ffmpeg", "-y", "-loglevel", "error",
                "-framerate", str(FPS),
                "-i", pattern,
                "-vf", "palettegen=max_colors=32:stats_mode=diff",
                palette,
            ],
            check=True,
        )
        subprocess.run(
            [
                "ffmpeg", "-y", "-loglevel", "error",
                "-framerate", str(FPS),
                "-i", pattern,
                "-i", palette,
                "-lavfi", "paletteuse=dither=none:diff_mode=rectangle",
                "-loop", "0",
                out_gif,
            ],
            check=True,
        )
    return out_gif


def main() -> None:
    parser = argparse.ArgumentParser(description="Render TIM Samurai Jack visor faces.")
    parser.add_argument("--preview", action="store_true", help="Render contact sheet & close-up PNGs.")
    parser.add_argument("--gifs", action="store_true", help="Bake 536x240 AMOLED GIFs to firmware/data/gifs/.")
    parser.add_argument("--only", type=str, default=None, help="Filter variant, e.g. male_dark.")
    args = parser.parse_args()

    if not args.preview and not args.gifs:
        args.preview = True

    if args.preview:
        sheet_path, dir_path, close_path = build_previews()
        print(f"Preview sheet:       {sheet_path}")
        print(f"Preview directional: {dir_path}")
        print(f"Preview closeup:     {close_path}")

    if args.gifs:
        total_bytes = 0
        count = 0
        for persona in PERSONAS:
            for theme in THEMES:
                tag = f"{persona}_{theme}"
                if args.only and args.only != tag:
                    continue
                for expr in EXPRESSIONS:
                    path = bake_gif(persona, theme, expr)
                    sz = os.path.getsize(path)
                    total_bytes += sz
                    count += 1
                    print(f"Baked {path} ({sz / 1024.0:.1f} KB)")
        print(f"Total: {count} GIFs, {total_bytes / 1024.0:.1f} KB")


if __name__ == "__main__":
    main()
