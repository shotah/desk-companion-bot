"""Parametric FreeCAD 1.1.4 headless builder for TIM — Articulated Desktop AI Companion.

Run directly:
    flatpak run --command=freecadcmd org.freecad.FreeCAD cad/build_tim.py

Or import as a module (e.g. from cad/verify.py) to build/pose shapes at arbitrary
joint angles [yaw_base, lat_low, pitch, lat_up, yaw_head].
"""

import json
import math
import os
import sys
import zipfile
from typing import Dict, List, Optional, Sequence, Tuple
from xml.sax.saxutils import escape as xml_escape

# Ensure sibling params.py is importable under freecadcmd
_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

import FreeCAD as App
import Mesh
import MeshPart
import Part
from FreeCAD import Matrix, Placement, Rotation, Vector

import params as P


# ===========================================================================
# Low-level robust geometry helpers
# ===========================================================================

def safe_fillet(shape: Part.Shape, radius: float, edges: Optional[Sequence] = None) -> Part.Shape:
    """Apply a fillet safely, returning the original shape if OpenCASCADE rejects it."""
    if radius <= 0.0:
        return shape
    target_edges = list(edges) if edges is not None else list(shape.Edges)
    if not target_edges:
        return shape
    try:
        res = shape.makeFillet(radius, target_edges)
        if res is not None and not res.isNull() and res.isValid() and res.Volume > 0.0:
            return res
    except Exception:
        pass
    return shape


def make_rounded_rect_wire_xy(w: float, h: float, r: float, z: float = 0.0) -> Part.Wire:
    """Closed rounded-rectangle wire in XY plane centered at (0, 0, z)."""
    r = min(r, 0.49 * min(w, h))
    hw = 0.5 * w
    hh = 0.5 * h
    ix = hw - r
    iy = hh - r
    s = r * math.sqrt(0.5)

    p1 = Vector(ix, -hh, z)
    p2 = Vector(hw, -iy, z)
    p3 = Vector(hw, iy, z)
    p4 = Vector(ix, hh, z)
    p5 = Vector(-ix, hh, z)
    p6 = Vector(-hw, iy, z)
    p7 = Vector(-hw, -iy, z)
    p8 = Vector(-ix, -hh, z)

    edges = [
        Part.LineSegment(p8, p1).toShape(),
        Part.Arc(p1, Vector(ix + s, -iy - s, z), p2).toShape(),
        Part.LineSegment(p2, p3).toShape(),
        Part.Arc(p3, Vector(ix + s, iy + s, z), p4).toShape(),
        Part.LineSegment(p4, p5).toShape(),
        Part.Arc(p5, Vector(-ix - s, iy + s, z), p6).toShape(),
        Part.LineSegment(p6, p7).toShape(),
        Part.Arc(p7, Vector(-ix - s, -iy - s, z), p8).toShape(),
    ]
    return Part.Wire(edges)


def make_rounded_rect_prism(
    w: float, h: float, length: float, r: float, axis: str = "Z"
) -> Part.Shape:
    """Extrude a centered rounded rectangle along Z (0..length), Y (0..length), or X (0..length)."""
    face = Part.Face(make_rounded_rect_wire_xy(w, h, r, 0.0))
    solid = face.extrude(Vector(0, 0, length))
    if axis == "Z":
        return solid
    if axis == "Y":
        # Map local X->X, local Y->Z, local Z->Y (rotate -90° around X)
        m = Matrix()
        m.rotateX(-math.pi / 2.0)
        return solid.transformed(m)
    if axis == "X":
        # Map local X->Y, local Y->Z, local Z->X
        m = Matrix()
        m.rotateY(math.pi / 2.0)
        m.rotateX(math.pi / 2.0)
        return solid.transformed(m)
    raise ValueError(f"Unsupported axis: {axis}")


def make_capsule_shell_box(
    sx: float, sy: float, sz: float, r_side: float, r_edge: float
) -> Part.Shape:
    """Create a smooth rounded box centered at origin with larger vertical-corner fillet
    (r_side) and smaller top/bottom perimeter fillet (r_edge)."""
    # Build rounded rectangle in XY (width sx, depth sy, corner radius r_side) extruded in Z
    base = make_rounded_rect_prism(sx, sy, sz, r_side, axis="Z")
    base.translate(Vector(0, 0, -0.5 * sz))
    # Select top and bottom perimeter edges (edges lying entirely at z ≈ ±sz/2)
    z_top = 0.5 * sz
    z_bot = -0.5 * sz
    perim_edges = [
        e for e in base.Edges
        if abs(e.BoundBox.ZMin - z_top) < 1e-3 and abs(e.BoundBox.ZMax - z_top) < 1e-3
        or abs(e.BoundBox.ZMin - z_bot) < 1e-3 and abs(e.BoundBox.ZMax - z_bot) < 1e-3
    ]
    return safe_fillet(base, r_edge, perim_edges)


def make_arc_sector_z(
    r_in: float, r_out: float, z0: float, z1: float, deg_start: float, deg_end: float
) -> Part.Shape:
    """Annular sector in XY extruded along Z from z0 to z1.

    Angle convention: 0° = -Y (forward), +90° = +X (CCW around +Z).
    """
    a0 = math.radians(deg_start)
    a1 = math.radians(deg_end)
    am = 0.5 * (a0 + a1)

    def pt(r: float, a: float) -> Vector:
        return Vector(r * math.sin(a), -r * math.cos(a), z0)

    p_in0, p_inm, p_in1 = pt(r_in, a0), pt(r_in, am), pt(r_in, a1)
    p_out0, p_outm, p_out1 = pt(r_out, a0), pt(r_out, am), pt(r_out, a1)

    wire = Part.Wire([
        Part.LineSegment(p_in0, p_out0).toShape(),
        Part.Arc(p_out0, p_outm, p_out1).toShape(),
        Part.LineSegment(p_out1, p_in1).toShape(),
        Part.Arc(p_in1, p_inm, p_in0).toShape(),
    ])
    return Part.Face(wire).extrude(Vector(0, 0, z1 - z0))


def make_arc_sector_y(
    r_in: float, r_out: float, y0: float, y1: float, deg_start: float, deg_end: float
) -> Part.Shape:
    """Annular sector in XZ extruded along +Y from y0 to y1.

    Angle convention: 0° = +Z (up), +90° = +X (right-hand rotation around +Y).
    """
    a0 = math.radians(deg_start)
    a1 = math.radians(deg_end)
    am = 0.5 * (a0 + a1)

    def pt(r: float, a: float) -> Vector:
        return Vector(r * math.sin(a), y0, r * math.cos(a))

    p_in0, p_inm, p_in1 = pt(r_in, a0), pt(r_in, am), pt(r_in, a1)
    p_out0, p_outm, p_out1 = pt(r_out, a0), pt(r_out, am), pt(r_out, a1)

    wire = Part.Wire([
        Part.LineSegment(p_in0, p_out0).toShape(),
        Part.Arc(p_out0, p_outm, p_out1).toShape(),
        Part.LineSegment(p_out1, p_in1).toShape(),
        Part.Arc(p_in1, p_inm, p_in0).toShape(),
    ])
    return Part.Face(wire).extrude(Vector(0, y1 - y0, 0))


def make_tapered_arm_xy(
    length: float, r_root: float, r_tip: float, z0: float, z1: float
) -> Part.Shape:
    """Smooth convex hull of circle (0,0,r_root) and (length,0,r_tip) extruded z0..z1."""
    sin_phi = max(-0.99, min(0.99, (r_root - r_tip) / length))
    cos_phi = math.sqrt(1.0 - sin_phi * sin_phi)

    p1 = Vector(r_root * sin_phi, r_root * cos_phi, z0)
    p2 = Vector(length + r_tip * sin_phi, r_tip * cos_phi, z0)
    p3 = Vector(length + r_tip * sin_phi, -r_tip * cos_phi, z0)
    p4 = Vector(r_root * sin_phi, -r_root * cos_phi, z0)

    mid_tip = Vector(length + r_tip, 0.0, z0)
    mid_root = Vector(-r_root, 0.0, z0)

    wire = Part.Wire([
        Part.LineSegment(p1, p2).toShape(),
        Part.Arc(p2, mid_tip, p3).toShape(),
        Part.LineSegment(p3, p4).toShape(),
        Part.Arc(p4, mid_root, p1).toShape(),
    ])
    return Part.Face(wire).extrude(Vector(0, 0, z1 - z0))


def frame_matrix(origin: Vector, x_dir: Vector, y_dir: Vector, z_dir: Vector) -> Matrix:
    """Build rigid 4x4 transform mapping canonical local (X,Y,Z) to world basis."""
    m = Matrix()
    m.A11, m.A21, m.A31 = x_dir.x, x_dir.y, x_dir.z
    m.A12, m.A22, m.A32 = y_dir.x, y_dir.y, y_dir.z
    m.A13, m.A23, m.A33 = z_dir.x, z_dir.y, z_dir.z
    m.A14, m.A24, m.A34 = origin.x, origin.y, origin.z
    return m


def rotate_z_shape(shape: Part.Shape, deg: float) -> Part.Shape:
    if abs(deg) < 1e-9:
        return shape.copy()
    m = Matrix()
    m.rotateZ(math.radians(deg))
    return shape.transformed(m)


# ===========================================================================
# Reference hardware models (MG90S + LilyGO T-Display-S3 AMOLED)
# ===========================================================================

def build_mg90s_canonical() -> Tuple[Part.Shape, Part.Shape]:
    """Build MG90S servo body and horn separately in canonical local frame.

    Canonical local frame:
        Origin (0, 0, 0) = center of output shaft at top of main gearhead boss.
        +Z_local         = output shaft axis.
        +X_local         = short end of body & default horn arm direction.
        -X_local         = long end of body.
    Returns (body_solid, horn_solid).
    """
    s = P.MG90S
    # Rectangular case: length L centered at x = -shaft_offset_from_center
    cx = -s.shaft_offset_from_center
    z_bot = -s.total_height
    z_rect_top = z_bot + s.rect_height

    body = Part.makeBox(
        s.body_len,
        s.body_width,
        s.rect_height,
        Vector(cx - 0.5 * s.body_len, -0.5 * s.body_width, z_bot),
    )

    # Mounting flange (tabs)
    z_flange_bot = z_bot + s.flange_z_from_bottom
    flange = Part.makeBox(
        s.flange_span,
        s.body_width,
        s.flange_thick,
        Vector(cx - 0.5 * s.flange_span, -0.5 * s.body_width, z_flange_bot),
    )
    # Mounting holes in flange
    for sign in (-1.0, 1.0):
        hx = cx + sign * 0.5 * s.hole_spacing
        hole = Part.makeCylinder(
            0.5 * s.hole_dia,
            s.flange_thick + 1.0,
            Vector(hx, 0.0, z_flange_bot - 0.5),
            Vector(0, 0, 1),
        )
        flange = flange.cut(hole)

    # Main gearhead boss (Ø11.8 mm) up to z = 0
    boss_h = -z_rect_top + 0.5
    main_boss = Part.makeCylinder(
        0.5 * s.gear_boss_dia,
        boss_h,
        Vector(0.0, 0.0, z_rect_top - 0.5),
        Vector(0, 0, 1),
    )

    # Secondary gear boss (Ø5.0 mm)
    sec_h = -z_rect_top - s.sec_boss_drop + 0.5
    sec_boss = Part.makeCylinder(
        0.5 * s.sec_boss_dia,
        sec_h,
        Vector(s.sec_boss_offset, 0.0, z_rect_top - 0.5),
        Vector(0, 0, 1),
    )

    # Splined metal output shaft (Ø4.8 mm, z = 0..+4.0)
    shaft = Part.makeCylinder(
        0.5 * s.shaft_dia,
        s.shaft_ext + 0.5,
        Vector(0.0, 0.0, -0.5),
        Vector(0, 0, 1),
    )

    body_full = body.fuse([flange, main_boss, sec_boss, shaft]).removeSplitter()

    # Horn (hub + tapered single arm pointing +X_local)
    z_hub_bot = s.shaft_ext - s.horn_hub_height  # +0.5
    z_arm_bot = s.shaft_ext - s.horn_arm_thick   # +2.0
    hub = Part.makeCylinder(
        0.5 * s.horn_hub_dia,
        s.horn_hub_height,
        Vector(0.0, 0.0, z_hub_bot),
        Vector(0, 0, 1),
    )
    arm = make_tapered_arm_xy(
        s.horn_arm_len,
        0.5 * s.horn_arm_root_w,
        0.5 * s.horn_arm_tip_w,
        z_arm_bot,
        s.shaft_ext,
    )
    horn = hub.fuse(arm).removeSplitter()

    return body_full, horn


def make_mg90s_horn_pocket_canonical(clearance: float = P.CLEARANCE_HORN) -> Part.Shape:
    """Recessed pocket cutter matching the canonical MG90S horn + shaft with clearance.

    Default clearance = P.CLEARANCE_HORN (0.20 mm, verified on physical Bambu print).
    Open all the way from the z_local = 0.0 entry face to z_top so a physical horn
    drops straight into the pocket with no overhanging roof.
    """
    s = P.MG90S
    z_entry = 0.0  # Open right from the entry face above gearhead
    z_top = s.shaft_ext + clearance
    hub = Part.makeCylinder(
        0.5 * s.horn_hub_dia + clearance,
        z_top - z_entry,
        Vector(0.0, 0.0, z_entry),
        Vector(0, 0, 1),
    )
    arm = make_tapered_arm_xy(
        s.horn_arm_len,
        0.5 * s.horn_arm_root_w + clearance,
        0.5 * s.horn_arm_tip_w + clearance,
        z_entry,
        z_top,
    )
    return hub.fuse(arm).removeSplitter()


def make_mg90s_body_cavity_canonical(
    clearance: float = P.CLEARANCE_POCKET, open_top_z: float = 0.6
) -> Part.Shape:
    """Cavity cutter matching the canonical MG90S body + flange + gearhead bosses."""
    s = P.MG90S
    cx = -s.shaft_offset_from_center
    z_bot = -s.total_height - clearance
    z_flange_bot = -s.total_height + s.flange_z_from_bottom - clearance

    # Main rectangular body cavity extending up to open_top_z
    body_cav = Part.makeBox(
        s.body_len + 2.0 * clearance,
        s.body_width + 2.0 * clearance,
        open_top_z - z_bot,
        Vector(
            cx - 0.5 * s.body_len - clearance,
            -0.5 * s.body_width - clearance,
            z_bot,
        ),
    )

    # Mounting flange recess extending up to open_top_z (top-loaded servo insertion)
    flange_cav = Part.makeBox(
        s.flange_span + 2.0 * clearance,
        s.body_width + 2.0 * clearance,
        open_top_z - z_flange_bot,
        Vector(
            cx - 0.5 * s.flange_span - clearance,
            -0.5 * s.body_width - clearance,
            z_flange_bot,
        ),
    )

    # Main gearhead boss clearance
    boss_cav = Part.makeCylinder(
        0.5 * s.gear_boss_dia + clearance,
        open_top_z - (-s.total_height + s.rect_height - 1.0),
        Vector(0.0, 0.0, -s.total_height + s.rect_height - 1.0),
        Vector(0, 0, 1),
    )

    return body_cav.fuse([flange_cav, boss_cav]).removeSplitter()


def make_mg90s_side_wire_channel_canonical(
    clearance: float = P.CLEARANCE_POCKET,
    archway_ext: float = 14.0,
    archway_w: float = 10.5,
    archway_h: float = 14.0,
    drop_slot_w: float = 6.4,
    drop_slot_ext: float = 4.0,
    open_top_z: float = 2.0,
) -> Part.Shape:
    """Top-down servo drop-in wire channel + 100%-flush JR-connector archway on -X_local.

    1. Lower Flush JR-Connector Archway: archway_w (10.5 mm) x archway_h (14.0 mm),
       starting strictly coplanar with the servo pocket floor (-total_height - clearance,
       ZERO rim/step!) and extending archway_ext past the -X_local body wall so an intact
       7.8 x 2.6 mm 3-pin JR servo connector slides straight out.
    2. Full-Height Vertical Side-Wire Drop-In Slot: drop_slot_w (6.4 mm) wide, extending
       drop_slot_ext (4.0 mm) past the -X_local body cavity (to x_local = -21.15 mm,
       clearing the ~2.5 mm rubber grommet) all the way up to open_top_z while leaving
       two solid 3.35 mm side ledges supporting the -X mounting ear.
    """
    s = P.MG90S
    x_body_neg = -s.shaft_offset_from_center - 0.5 * s.body_len - clearance  # -17.15 mm
    z_floor = -s.total_height - clearance                                     # -25.25 mm

    archway = Part.makeBox(
        archway_ext + 2.0,
        archway_w,
        archway_h,
        Vector(x_body_neg - archway_ext, -0.5 * archway_w, z_floor),
    )
    drop_slot = Part.makeBox(
        drop_slot_ext + 2.0,
        drop_slot_w,
        open_top_z - z_floor,
        Vector(x_body_neg - drop_slot_ext, -0.5 * drop_slot_w, z_floor),
    )
    return archway.fuse(drop_slot).removeSplitter()


def make_mg90s_wire_exit_canonical(
    ext_len: float = 4.5, width: float = 10.0, height: float = 10.5,
    clearance: float = P.CLEARANCE_POCKET,
) -> Part.Shape:
    """Flush wire + JR-connector exit relief on the -X_local end for side-loaded bending joints."""
    s = P.MG90S
    x_body_neg = -s.shaft_offset_from_center - 0.5 * s.body_len - clearance  # -17.15 mm
    z_bot = -s.total_height - clearance                                       # -25.25 mm
    return Part.makeBox(
        ext_len + 2.0,
        width,
        height,
        Vector(x_body_neg - ext_len, -0.5 * width, z_bot),
    )


def make_mg90s_inverted_cavity_canonical(clearance: float = P.CLEARANCE_POCKET) -> Part.Shape:
    """Top-loading cavity cutter (open on -Z_local = UP when servo is inverted)
    matching canonical MG90S body + flange + gearhead bosses with clearance."""
    s = P.MG90S
    cx = -s.shaft_offset_from_center
    z_open_top = -s.total_height - 2.0  # Open above servo case bottom (facing UP when inverted)
    z_rect_bot = -s.total_height + s.rect_height + clearance  # -5.7 + 0.35 = -5.35
    z_flange_stop = -s.total_height + s.flange_z_from_bottom + s.flange_thick + clearance  # -6.5 + 0.35 = -6.15

    # Rectangular case cavity (from open top down to gearhead shoulder)
    body_cav = Part.makeBox(
        s.body_len + 2.0 * clearance,
        s.body_width + 2.0 * clearance,
        z_rect_bot - z_open_top,
        Vector(
            cx - 0.5 * s.body_len - clearance,
            -0.5 * s.body_width - clearance,
            z_open_top,
        ),
    )

    # Mounting flange recess (from open top down to flange seat face)
    flange_cav = Part.makeBox(
        s.flange_span + 2.0 * clearance,
        s.body_width + 2.0 * clearance,
        z_flange_stop - z_open_top,
        Vector(
            cx - 0.5 * s.flange_span - clearance,
            -0.5 * s.body_width - clearance,
            z_open_top,
        ),
    )

    # Main gearhead boss + secondary gear boss bores extending through bottom (+Z_local)
    main_boss_cav = Part.makeCylinder(
        0.5 * s.gear_boss_dia + clearance,
        1.0 - (z_rect_bot - 1.0),
        Vector(0.0, 0.0, z_rect_bot - 1.0),
        Vector(0, 0, 1),
    )
    sec_boss_cav = Part.makeCylinder(
        0.5 * s.sec_boss_dia + clearance,
        1.0 - (z_rect_bot - 1.0),
        Vector(s.sec_boss_offset, 0.0, z_rect_bot - 1.0),
        Vector(0, 0, 1),
    )

    return body_cav.fuse([flange_cav, main_boss_cav, sec_boss_cav]).removeSplitter()


def build_lilygo_refs() -> Tuple[Part.Shape, Part.Shape]:
    """Build LilyGO T-Display-S3 AMOLED PCB reference and AMOLED glass/screen reference.

    Placed in head world coordinates at neutral pose (HEAD_LANDSCAPE = True):
        Centered at X = 0, Z = HEAD.display_center_z.
        Front glass sits just behind head_shell front inner wall (-Y side).
    """
    lg = P.LILYGO
    h = P.HEAD
    zc = h.display_center_z
    y_inner_wall = -0.5 * h.shell_depth + h.shell_wall  # -28 + 3 = -25.0

    if P.HEAD_LANDSCAPE:
        pcb_w, pcb_h = lg.pcb_len, lg.pcb_height
        glass_w, glass_h = lg.glass_len, lg.glass_height
        act_w, act_h = lg.active_len, lg.active_height
    else:
        pcb_w, pcb_h = lg.pcb_height, lg.pcb_len
        glass_w, glass_h = lg.glass_height, lg.glass_len
        act_w, act_h = lg.active_height, lg.active_len

    # Glass sits 0.35 mm behind inner front wall so zero overlap with head_shell
    y_glass_front = y_inner_wall + 0.35
    y_glass_back = y_glass_front + lg.glass_thick

    glass = Part.makeBox(
        glass_w,
        lg.glass_thick,
        glass_h,
        Vector(-0.5 * glass_w, y_glass_front, zc - 0.5 * glass_h),
    )
    # Proud active AMOLED area protrudes forward into the 46 x 21.5 mm viewing window
    active = Part.makeBox(
        act_w,
        lg.active_proud_thick,
        act_h,
        Vector(
            -0.5 * act_w,
            y_glass_front - lg.active_proud_thick,
            zc - 0.5 * act_h,
        ),
    )
    amoled_glass_ref = glass.fuse(active).removeSplitter()

    # PCB + rear components stack sits directly behind glass (0.1 mm separation)
    y_pcb_front = y_glass_back + 0.10
    pcb_body = Part.makeBox(
        pcb_w,
        lg.pcb_thick,
        pcb_h,
        Vector(-0.5 * pcb_w, y_pcb_front, zc - 0.5 * pcb_h),
    )
    # USB-C receptacle on -X narrow end
    usbc = Part.makeBox(
        lg.usbc_protrusion + 1.0,
        lg.usbc_width,
        lg.usbc_height,
        Vector(
            -0.5 * pcb_w - lg.usbc_protrusion,
            y_pcb_front + 0.5 * lg.pcb_thick - 0.5 * lg.usbc_width,
            zc - 0.5 * lg.usbc_height,
        ),
    )
    lilygo_pcb_ref = pcb_body.fuse(usbc).removeSplitter()

    return lilygo_pcb_ref, amoled_glass_ref


# ===========================================================================
# Reusable Bending Joint Architecture (Joints 2, 3, 4)
# ===========================================================================

def _bending_servo_matrix(z_joint: float, rot_z_deg: float) -> Matrix:
    """World matrix for canonical MG90S mounted in a bending joint at (0,0,z_joint)."""
    b = P.BEND
    # Canonical bending joint (rot_z = 0):
    #   Z_local = +Y (shaft axis)
    #   X_local = +Z (horn points UP; long body hangs DOWN)
    #   Y_local = +X (right-handed: +Z x +X = +Y)
    m_local = frame_matrix(
        Vector(0.0, b.servo_gear_y, z_joint),
        Vector(0.0, 0.0, 1.0),
        Vector(1.0, 0.0, 0.0),
        Vector(0.0, 1.0, 0.0),
    )
    if abs(rot_z_deg) < 1e-9:
        return m_local
    m_rot = Matrix()
    m_rot.rotateZ(math.radians(rot_z_deg))
    return m_rot.multiply(m_local)


def build_bending_housing_local(z_bottom_rel: float) -> Part.Shape:
    """Stationary lower half of a bending joint in canonical joint frame (pivot = 0,0,0).

    Includes:
      - Concentric R = 15.0 mm upper arch centered on pivot
      - Side cheeks & rear opposing wall (y = -17.8..+13.4)
      - Recessed MG90S servo pocket + M2 mounting pilot holes
      - Coaxial opposing pivot pin anchor bore (Ø6.3 mm)
      - Mechanical ±30° stop lug at top dead center
      - Internal Ø8.0 mm vertical cable passage alongside servo
    """
    b = P.BEND
    y_len = b.housing_y_max - b.housing_y_min

    # Outer housing body: cylinder R = housing_arc_r at (0, y, 0) + lower box down to z_bottom_rel
    arch_cyl = Part.makeCylinder(
        b.housing_arc_r,
        y_len,
        Vector(0.0, b.housing_y_min, 0.0),
        Vector(0, 1, 0),
    )
    lower_box = Part.makeBox(
        2.0 * b.housing_arc_r,
        y_len,
        -z_bottom_rel,
        Vector(-b.housing_arc_r, b.housing_y_min, z_bottom_rel),
    )
    housing = arch_cyl.fuse(lower_box).removeSplitter()

    # Mechanical ±30° stationary stop lug on top arch (centered at 0° = +Z)
    stop_lug = make_arc_sector_y(
        b.stop_r_inner,
        b.stop_r_outer,
        b.stop_y_min,
        b.stop_y_max,
        -b.stop_lug_half_deg,
        b.stop_lug_half_deg,
    )
    housing = housing.fuse(stop_lug).removeSplitter()

    # Cut MG90S servo pocket + flush widened downward JR-connector exit & horizontal chase into spine conduit
    m_srv = _bending_servo_matrix(0.0, 0.0)
    cav = make_mg90s_body_cavity_canonical(P.CLEARANCE_POCKET, open_top_z=1.0).transformed(m_srv)
    # Downward wire exit extends 4.15 mm below servo body cavity (-17.15 -> -21.3), keeping >= 2.4 mm above lower arch
    wire_exit = make_mg90s_wire_exit_canonical(ext_len=4.15, width=10.0, height=10.5).transformed(m_srv)
    # Horizontal internal wire bay connecting bottom of servo pocket straight into Ø8.5 spine conduit
    wire_bay = Part.makeBox(
        abs(b.cable_tunnel_x) + 5.0,
        10.0,
        5.5,
        Vector(b.cable_tunnel_x, -11.5, -21.3),
    )
    housing = housing.cut(cav).cut(wire_exit).cut(wire_bay)

    # M2 mounting screw pilot holes behind servo flange (Ø1.8 mm)
    s = P.MG90S
    cx = -s.shaft_offset_from_center
    for sign in (-1.0, 1.0):
        hz = cx + sign * 0.5 * s.hole_spacing
        pilot = Part.makeCylinder(
            0.9,
            10.0,
            Vector(0.0, b.servo_gear_y - s.total_height + s.flange_z_from_bottom - 9.0, hz),
            Vector(0, 1, 0),
        )
        housing = housing.cut(pilot)

    # Coaxial opposing pivot pin anchor bore (Ø6.3 mm -> 0.15 mm radial clearance around Ø6.0 pin)
    pin_bore = Part.makeCylinder(
        0.5 * b.pivot_pin_dia + P.CLEARANCE_TIGHT,
        abs(b.housing_y_min) - 14.5 + 0.5,
        Vector(0.0, b.housing_y_min - 0.5, 0.0),
        Vector(0, 1, 0),
    )
    housing = housing.cut(pin_bore)

    # Internal vertical Ø8.5 mm cable passage running cleanly through housing
    cable_cyl = Part.makeCylinder(
        0.5 * b.cable_tunnel_dia,
        b.housing_arc_r - z_bottom_rel + 4.0,
        Vector(b.cable_tunnel_x, b.cable_tunnel_y, z_bottom_rel - 2.0),
        Vector(0, 0, 1),
    )
    housing = housing.cut(cable_cyl)

    return housing.removeSplitter()


def build_bending_yoke_local(z_top_rel: float) -> Part.Shape:
    """Moving double-sided clevis/yoke of a bending joint in canonical joint frame (pivot = 0,0,0).

    Includes:
      - Opposing (-Y) yoke arm with Ø6.5 mm pivot bore and flush Ø9.6 mm head counterbore
      - Driven (+Y) yoke arm with exact recessed MG90S horn pocket & Ø3.2 mm screw access hole
      - Concentric R = 15.8 mm arch bridge straddling lower housing with 0.8 mm clearance
      - Arcuate ±30° mechanical stop slot inside bridge
      - Internal Ø8.5 mm vertical cable entry port through bridge
    """
    b = P.BEND

    # -Y (opposing pivot) clevis arm
    neg_thick = b.yoke_arm_neg_y_in - b.yoke_arm_neg_y_out
    neg_ear = Part.makeCylinder(
        b.yoke_ear_r,
        neg_thick,
        Vector(0.0, b.yoke_arm_neg_y_out, 0.0),
        Vector(0, 1, 0),
    )
    neg_stem = Part.makeBox(
        2.0 * b.yoke_ear_r,
        neg_thick,
        z_top_rel,
        Vector(-b.yoke_ear_r, b.yoke_arm_neg_y_out, 0.0),
    )
    neg_arm = neg_ear.fuse(neg_stem).removeSplitter()

    # +Y (driven horn) clevis arm
    pos_thick = b.yoke_arm_pos_y_out - b.yoke_arm_pos_y_in
    pos_ear = Part.makeCylinder(
        b.yoke_ear_r,
        pos_thick,
        Vector(0.0, b.yoke_arm_pos_y_in, 0.0),
        Vector(0, 1, 0),
    )
    pos_stem = Part.makeBox(
        2.0 * b.yoke_ear_r,
        pos_thick,
        z_top_rel,
        Vector(-b.yoke_ear_r, b.yoke_arm_pos_y_in, 0.0),
    )
    pos_arm = pos_ear.fuse(pos_stem).removeSplitter()

    # Upper bridge connecting both arms above R = yoke_arch_r
    bridge_y_min = b.yoke_arm_neg_y_out
    bridge_y_max = b.yoke_arm_pos_y_out
    bridge_box = Part.makeBox(
        2.0 * b.yoke_ear_r,
        bridge_y_max - bridge_y_min,
        z_top_rel - 8.0,
        Vector(-b.yoke_ear_r, bridge_y_min, 8.0),
    )
    # Subtract concentric arch cylinder (R = yoke_arch_r) between the two yoke arms
    arch_cut = Part.makeCylinder(
        b.yoke_arch_r,
        b.yoke_arm_pos_y_in - b.yoke_arm_neg_y_in,
        Vector(0.0, b.yoke_arm_neg_y_in, 0.0),
        Vector(0, 1, 0),
    )
    bridge = bridge_box.cut(arch_cut)

    yoke = neg_arm.fuse([pos_arm, bridge]).removeSplitter()

    # Subtract coaxial pivot bore (Ø6.5 mm -> 0.25 mm radial clearance around Ø6.0 pin)
    pivot_bore = Part.makeCylinder(
        0.5 * b.pivot_pin_dia + P.CLEARANCE_FIT,
        neg_thick + 2.0,
        Vector(0.0, b.yoke_arm_neg_y_out - 1.0, 0.0),
        Vector(0, 1, 0),
    )
    # Flush counterbore for pivot pin head (Ø9.6 mm, depth 1.4 mm from outer face)
    cbore = Part.makeCylinder(
        0.5 * b.pivot_pin_head_dia + 0.30,
        1.5,
        Vector(0.0, b.yoke_arm_neg_y_out - 0.1, 0.0),
        Vector(0, 1, 0),
    )
    yoke = yoke.cut(pivot_bore).cut(cbore)

    # Subtract recessed MG90S horn pocket on +Y yoke arm (0.20 mm zero-backlash fit)
    m_srv = _bending_servo_matrix(0.0, 0.0)
    horn_pocket = make_mg90s_horn_pocket_canonical(P.CLEARANCE_HORN).transformed(m_srv)
    # Screwdriver access bore through +Y outer wall (Ø3.2 mm)
    screw_access = Part.makeCylinder(
        1.6,
        pos_thick + 2.0,
        Vector(0.0, b.yoke_arm_pos_y_in - 1.0, 0.0),
        Vector(0, 1, 0),
    )
    yoke = yoke.cut(horn_pocket).cut(screw_access)

    # Subtract arcuate ±30° mechanical stop slot inside yoke bridge
    slot_half = b.stop_angle_deg + b.stop_lug_half_deg  # ±37° -> 30° travel each way
    stop_slot = make_arc_sector_y(
        b.yoke_arch_r - 1.0,
        b.stop_slot_r_outer,
        b.stop_y_min - 0.5,
        b.stop_y_max + 0.5,
        -slot_half,
        slot_half,
    )
    yoke = yoke.cut(stop_slot)

    # Subtract internal vertical cable passage through bridge
    cable_cyl = Part.makeCylinder(
        0.5 * b.cable_tunnel_dia + 0.25,
        z_top_rel - b.yoke_arch_r + 6.0,
        Vector(b.cable_tunnel_x, b.cable_tunnel_y, b.yoke_arch_r - 3.0),
        Vector(0, 0, 1),
    )
    yoke = yoke.cut(cable_cyl)

    return yoke.removeSplitter()


def build_pivot_pin(z_joint: float, rot_z_deg: float) -> Part.Shape:
    """Coaxial opposing mechanical pivot pin (Ø6.0 mm shaft + Ø9.0 mm flush head)."""
    b = P.BEND
    shaft_len = b.pivot_pin_y_in - b.pivot_pin_y_out
    shaft = Part.makeCylinder(
        0.5 * b.pivot_pin_dia,
        shaft_len,
        Vector(0.0, b.pivot_pin_y_out, 0.0),
        Vector(0, 1, 0),
    )
    head = Part.makeCylinder(
        0.5 * b.pivot_pin_head_dia,
        b.pivot_pin_head_thick,
        Vector(0.0, b.pivot_pin_y_out, 0.0),
        Vector(0, 1, 0),
    )
    # Small decorative tool slot on outer face of pin head
    slot = Part.makeBox(
        5.0,
        0.7,
        1.2,
        Vector(-2.5, b.pivot_pin_y_out - 0.1, -0.6),
    )
    pin = shaft.fuse(head).cut(slot).removeSplitter()
    pin = rotate_z_shape(pin, rot_z_deg)
    pin.translate(Vector(0.0, 0.0, z_joint))
    return pin


def build_organic_neck_fairing(
    z_low: float,
    z_high: float,
    r_mid: float,
    r_ends: float,
    z_joint_low: float,
    rot_low_deg: float,
    z_joint_high: Optional[float] = None,
    rot_high_deg: float = 0.0,
) -> Part.Shape:
    """Smooth sculpted barrel/capsule neck fairing between two joints, with clean
    cylindrical articulation reliefs around both adjacent joints so moving yokes
    have generous clearance at all ±30° angles."""
    b = P.BEND
    z_mid = 0.5 * (z_low + z_high)
    # Build smooth 3-section lofted organic collar
    w0 = Part.Wire([Part.Circle(Vector(0, 0, z_low), Vector(0, 0, 1), r_ends).toShape()])
    w1 = Part.Wire([Part.Circle(Vector(0, 0, z_mid), Vector(0, 0, 1), r_mid).toShape()])
    w2 = Part.Wire([Part.Circle(Vector(0, 0, z_high), Vector(0, 0, 1), r_ends).toShape()])
    fairing = Part.makeLoft([w0, w1, w2], True, False)

    # Cut clean clearance arch at bottom for lower joint housing (R = yoke_arch_r)
    arch_low = Part.makeCylinder(
        b.yoke_arch_r,
        2.0 * r_mid + 4.0,
        Vector(0.0, -(r_mid + 2.0), z_joint_low),
        Vector(0, 1, 0),
    )
    arch_low = rotate_z_shape(arch_low, rot_low_deg)
    fairing = fairing.cut(arch_low)

    # If there is an upper bending joint, relieve outer cheeks around upper yoke ears
    if z_joint_high is not None:
        # Leave central housing core intact, relieve outer yoke arm swing zones
        for y_sign in (-1.0, 1.0):
            if y_sign < 0:
                y0, y1 = -(r_mid + 4.0), b.housing_y_min - 0.1
            else:
                y0, y1 = b.housing_y_max + 0.1, r_mid + 4.0
            ear_relief = Part.makeCylinder(
                b.yoke_ear_r + 1.8,
                y1 - y0,
                Vector(0.0, y0, z_joint_high),
                Vector(0, 1, 0),
            )
            ear_relief = rotate_z_shape(ear_relief, rot_high_deg)
            fairing = fairing.cut(ear_relief)

    return fairing.removeSplitter()


# ===========================================================================
# Base Assembly (Link 0: base_lower, Link 1: base_turntable)
# ===========================================================================

def _servo1_matrix() -> Matrix:
    """World matrix for Servo 1 (Base Yaw, shaft coaxial with +Z, horn pointing -Y)."""
    # Z_local = +Z, X_local = -Y, Y_local = +X (right-handed: (-Y) x (+X) = +Z)
    return frame_matrix(
        Vector(0.0, 0.0, P.KIN.z_j1),
        Vector(0.0, -1.0, 0.0),
        Vector(1.0, 0.0, 0.0),
        Vector(0.0, 0.0, 1.0),
    )


def build_base_lower() -> Part.Shape:
    """Wide, low-profile Ø120 x 32.5 mm self-stabilizing puck base with top-accessible
    annular electronics bay, rear USB-C 5V breakout notch, Servo 1 mount with rear 3-wire
    lead exit, concentric annular thrust bearing track, and ±45° mechanical stop lugs."""
    bp = P.BASE
    s = P.MG90S
    r_bot = 0.5 * bp.outer_dia_bottom
    r_top = 0.5 * bp.outer_dia_top

    # Outer sculpted low-profile beveled puck shell (Ø120 -> Ø112, Z = 0..32.5 mm)
    outer = Part.makeCone(r_bot, r_top, bp.height, Vector(0, 0, 0), Vector(0, 0, 1))
    outer = safe_fillet(outer, 2.5, [e for e in outer.Edges if e.BoundBox.ZMax > bp.height - 0.5])
    outer = safe_fillet(outer, 1.5, [e for e in outer.Edges if e.BoundBox.ZMax < 0.5])

    # Top recessed turntable bay down to bearing_shelf_z (R = shroud_r_inner = 45.0)
    top_recess = Part.makeCylinder(
        bp.shroud_r_inner,
        bp.height - bp.bearing_shelf_z + 2.0,
        Vector(0, 0, bp.bearing_shelf_z),
        Vector(0, 0, 1),
    )
    base = outer.cut(top_recess)

    # Raised concentric thrust bearing raceway (R = 30.0..39.5, Z = 28.5..29.0)
    race_out = Part.makeCylinder(
        39.5, bp.bearing_race_z - bp.bearing_shelf_z + 0.5, Vector(0, 0, bp.bearing_shelf_z - 0.5)
    )
    race_in = Part.makeCylinder(
        30.0, bp.bearing_race_z - bp.bearing_shelf_z + 1.5, Vector(0, 0, bp.bearing_shelf_z - 1.0)
    )
    raceway = race_out.cut(race_in)
    base = base.fuse(raceway).removeSplitter()

    # Wide open annular electronics bay (R = 53.0 mm, Z = floor_thick..25.5) for USB-C 5V
    # breakout, 1000 uF capacitor, and harness splicing — accessible whenever turntable lifts off
    s1_shelf_z = P.KIN.z_j1 - s.total_height + s.flange_z_from_bottom - 0.2  # 21.4 mm
    bay_r = r_top - bp.wall_thick + 0.5  # 53.0 mm (keeps >= 3.5 mm outer wall)
    inner_bay = Part.makeCylinder(
        bay_r,
        bp.bearing_shelf_z - 3.0 - bp.floor_thick,
        Vector(0, 0, bp.floor_thick),
        Vector(0, 0, 1),
    )
    # Keep a sturdy central mounting cradle pillar around Servo 1 (rear extended to +26.2 for -22.8 clamp M2 boss)
    servo1_pillar = Part.makeBox(
        19.0,
        39.7,
        bp.bearing_shelf_z - bp.floor_thick,
        Vector(-9.5, -13.5, bp.floor_thick),
    )
    base = base.cut(inner_bay.cut(servo1_pillar))

    # Open central well inside bearing ring (R = bearing_r_inner = 26.0) down to s1_shelf_z
    # plus open front/side service cutouts into the wide annular electronics bay below
    center_well = Part.makeCylinder(
        bp.bearing_r_inner,
        bp.bearing_shelf_z - s1_shelf_z + 1.0,
        Vector(0, 0, s1_shelf_z),
        Vector(0, 0, 1),
    )
    # Service opening around pillar outside Servo 1 footprint connecting top well straight to bay
    bay_access = Part.makeCylinder(
        bp.bearing_r_inner,
        bp.bearing_shelf_z - bp.floor_thick + 1.0,
        Vector(0, 0, bp.floor_thick),
        Vector(0, 0, 1),
    ).cut(servo1_pillar)
    base = base.cut(center_well).cut(bay_access)

    # Servo 1 pocket + 100%-flush 10.5x14 mm JR-connector archway + full-height 6.4 mm side-wire drop-in slot
    m1 = _servo1_matrix()
    s1_cav = make_mg90s_body_cavity_canonical(P.CLEARANCE_POCKET, open_top_z=2.0).transformed(m1)
    s1_wire = make_mg90s_side_wire_channel_canonical(
        P.CLEARANCE_POCKET, archway_ext=14.0, open_top_z=2.0
    ).transformed(m1)
    base = base.cut(s1_cav).cut(s1_wire)

    # +X_local native M2 pilot hole (y = -8.35) + -X_local clamp M2 pilot hole behind wire slot (y = +22.8)
    cx = -s.shaft_offset_from_center
    hy_pos_ear = -(cx + 0.5 * s.hole_spacing)  # -8.35 mm
    pilot_front = Part.makeCylinder(0.9, 10.0, Vector(0.0, hy_pos_ear, s1_shelf_z - 9.5), Vector(0, 0, 1))
    # Rear clamp pilot sits cleanly in the 4.65 mm bridge above the flush JR archway (Z = 16.8..21.4)
    pilot_rear = Part.makeCylinder(0.9, 5.0, Vector(0.0, 22.8, s1_shelf_z - 4.5), Vector(0, 0, 1))
    base = base.cut(pilot_front).cut(pilot_rear)

    # Arcuate cable pass-through slot in upper deck (R = 14.5..23.5, ±50° around -Y)
    cable_arc = make_arc_sector_z(14.5, 23.5, bp.floor_thick + 1.0, bp.bearing_shelf_z + 1.0, -50.0, 50.0)
    base = base.cut(cable_arc)

    # Rear (+Y) USB-C 5V breakout / power cable exit notch (14 x 10 mm)
    rear_notch = Part.makeBox(
        bp.rear_cable_notch_w,
        18.0,
        bp.rear_cable_notch_h,
        Vector(-0.5 * bp.rear_cable_notch_w, r_bot - 15.0, bp.floor_thick),
    )
    base = base.cut(rear_notch)

    # ±45° mechanical stop lugs inside outer bearing track (R = 41.2..44.6, Z = 28.5..32.2)
    stop_start = bp.stop_angle_deg + bp.stop_tab_half_deg  # 51°
    lug_pos = make_arc_sector_z(
        41.2, 44.6, bp.bearing_shelf_z - 0.5, bp.height - 0.3, stop_start, stop_start + 14.0
    )
    lug_neg = make_arc_sector_z(
        41.2, 44.6, bp.bearing_shelf_z - 0.5, bp.height - 0.3, -(stop_start + 14.0), -stop_start
    )
    base = base.fuse([lug_pos, lug_neg]).removeSplitter()

    return base


def build_base_turntable() -> Part.Shape:
    """Supported rotating turntable deck (Link 1) + integrated Joint 2 lower housing."""
    bp = P.BASE
    b = P.BEND
    z_j2 = P.KIN.z_j2

    # Main turntable disc riding over bearing track (Z = 29.4..34.5, R = 40.8)
    disc = Part.makeCylinder(
        bp.turntable_r,
        bp.turntable_top_z - bp.turntable_bottom_z,
        Vector(0, 0, bp.turntable_bottom_z),
        Vector(0, 0, 1),
    )
    # Outer dust-shield lip overhanging base_lower shroud (Z = 32.9..35.0, R = 47.0 -> 0.4 mm gap above 32.5)
    lip_z0 = bp.height + 0.4
    lip = Part.makeCylinder(
        bp.turntable_lip_r,
        2.1,
        Vector(0, 0, lip_z0),
        Vector(0, 0, 1),
    )
    lip = safe_fillet(lip, 0.8, [e for e in lip.Edges if e.BoundBox.ZMin > lip_z0 + 1.5])

    # Rotating stop tab protruding into bearing annulus at -Y (0° ± 6°, R = 41.4..44.3)
    stop_tab = make_arc_sector_z(
        41.4, 44.3, bp.turntable_bottom_z + 0.2, bp.turntable_top_z + 0.1,
        -bp.stop_tab_half_deg, bp.stop_tab_half_deg
    )

    # Smooth organic tapered collar rising from turntable deck to lower neck waist
    collar = Part.makeCone(34.0, 21.5, 8.5, Vector(0, 0, bp.turntable_top_z + 0.3), Vector(0, 0, 1))

    turntable = disc.fuse([lip, stop_tab, collar]).removeSplitter()

    # Integrate Joint 2 stationary bending housing (rot_z = 0°, pivot at z_j2 = 56.0)
    j2_housing = build_bending_housing_local(z_bottom_rel=(bp.turntable_top_z - 0.5) - z_j2)
    j2_housing.translate(Vector(0, 0, z_j2))
    turntable = turntable.fuse(j2_housing).removeSplitter()

    # Cut clean yoke-ear articulation reliefs on outer collar (|y| > housing walls)
    for y0, y1 in [(-48.0, b.housing_y_min - 0.1), (b.housing_y_max + 0.1, 48.0)]:
        ear_relief = Part.makeCylinder(
            b.yoke_ear_r + 1.8,
            y1 - y0,
            Vector(0.0, y0, z_j2),
            Vector(0, 1, 0),
        )
        turntable = turntable.cut(ear_relief)

    # Cut Servo 1 recessed horn pocket on underside of turntable (0.20 mm zero-backlash fit)
    m1 = _servo1_matrix()
    s1_pocket = make_mg90s_horn_pocket_canonical(P.CLEARANCE_HORN).transformed(m1)
    turntable = turntable.cut(s1_pocket)

    # Continuous Ø8.5 mm cable drop port + internal chase from base_lower slot into J2 conduit
    cab_r = 0.5 * b.cable_tunnel_dia  # 4.25 mm
    drop_y = -19.0
    cable_drop = Part.makeCylinder(
        cab_r,
        14.0,
        Vector(0.0, drop_y, bp.turntable_bottom_z - 1.0),
        Vector(0, 0, 1),
    )
    j2_cable_link = Part.makeCylinder(
        cab_r,
        12.0,
        Vector(b.cable_tunnel_x, b.cable_tunnel_y, bp.turntable_bottom_z + 2.0),
        Vector(0, 0, 1),
    )
    dx, dy = 0.0 - b.cable_tunnel_x, drop_y - b.cable_tunnel_y
    chase = make_tapered_arm_xy(math.hypot(dx, dy), cab_r, cab_r, bp.turntable_top_z - 2.0, bp.turntable_top_z + 3.0)
    m_ch = Matrix()
    m_ch.rotateZ(math.atan2(dy, dx))
    m_ch.move(Vector(b.cable_tunnel_x, b.cable_tunnel_y, 0.0))
    chase = chase.transformed(m_ch)

    turntable = turntable.cut(cable_drop).cut(j2_cable_link).cut(chase)

    # Re-cut Servo 2 cavity, widened downward JR-connector exit, and wire bay cleanly so collar never intrudes
    m2 = _bending_servo_matrix(z_j2, 0.0)
    s2_cav = make_mg90s_body_cavity_canonical(P.CLEARANCE_POCKET, open_top_z=1.0).transformed(m2)
    s2_wire = make_mg90s_wire_exit_canonical(ext_len=4.15, width=10.0, height=10.5).transformed(m2)
    s2_bay = Part.makeBox(abs(b.cable_tunnel_x) + 5.0, 10.0, 5.5, Vector(b.cable_tunnel_x, -11.5, z_j2 - 21.3))
    turntable = turntable.cut(s2_cav).cut(s2_wire).cut(s2_bay)

    return turntable.removeSplitter()


# ===========================================================================
# Neck Segments (Link 2, Link 3, Link 4)
# ===========================================================================

def build_neck_lower_lateral() -> Part.Shape:
    """Link 2: Joint 2 yoke (rot 0°) + organic fairing + Joint 3 pitch housing (rot -90°)."""
    z_j2 = P.KIN.z_j2
    z_j3 = P.KIN.z_j3
    b = P.BEND
    span = z_j3 - z_j2  # 39.5 mm

    # Joint 2 moving yoke (pivot at z_j2, rot 0°)
    yoke = build_bending_yoke_local(z_top_rel=21.0)
    yoke.translate(Vector(0, 0, z_j2))

    # Joint 3 stationary housing (pivot at z_j3, rotated -90° around Z -> pitch axis +X)
    housing = build_bending_housing_local(z_bottom_rel=-(span - b.yoke_arch_r - 1.5))
    housing = rotate_z_shape(housing, -90.0)
    housing.translate(Vector(0, 0, z_j3))

    # Organic sculpted outer fairing wrapping the mid-section between J2 and J3
    fairing = build_organic_neck_fairing(
        z_low=z_j2 + 15.0,
        z_high=z_j3 - 15.0,
        r_mid=b.neck_fairing_r,
        r_ends=18.5,
        z_joint_low=z_j2,
        rot_low_deg=0.0,
        z_joint_high=z_j3,
        rot_high_deg=-90.0,
    )

    seg = yoke.fuse([housing, fairing]).removeSplitter()

    # Re-cut Joint 2 clearance arch, stop slot, horn pocket, and Joint 3 servo cavity
    # so fairing fusion never intrudes into any functional pocket or clearance zone
    arch_j2 = Part.makeCylinder(
        b.yoke_arch_r,
        b.yoke_arm_pos_y_in - b.yoke_arm_neg_y_in,
        Vector(0.0, b.yoke_arm_neg_y_in, z_j2),
        Vector(0, 1, 0),
    )
    slot_half = b.stop_angle_deg + b.stop_lug_half_deg
    stop_slot_j2 = make_arc_sector_y(
        b.yoke_arch_r - 1.0,
        b.stop_slot_r_outer,
        b.stop_y_min - 0.5,
        b.stop_y_max + 0.5,
        -slot_half,
        slot_half,
    )
    stop_slot_j2.translate(Vector(0, 0, z_j2))

    m2 = _bending_servo_matrix(z_j2, 0.0)
    j2_horn_cav = make_mg90s_horn_pocket_canonical(P.CLEARANCE_HORN).transformed(m2)

    m3 = _bending_servo_matrix(z_j3, -90.0)
    s3_cav = make_mg90s_body_cavity_canonical(P.CLEARANCE_POCKET, open_top_z=1.0).transformed(m3)
    s3_wire = make_mg90s_wire_exit_canonical(ext_len=4.15, width=10.0, height=10.5).transformed(m3)
    s3_bay = rotate_z_shape(
        Part.makeBox(abs(b.cable_tunnel_x) + 5.0, 10.0, 5.5, Vector(b.cable_tunnel_x, -11.5, -21.3)),
        -90.0,
    )
    s3_bay.translate(Vector(0, 0, z_j3))

    # Continuous Ø8.5 mm internal cable transition: J2 tunnel (-8.65,-2.5) -> diagonal bridge -> J3 tunnel (-2.5,+8.65)
    cab_r = 0.5 * b.cable_tunnel_dia
    p0x, p0y = b.cable_tunnel_x, b.cable_tunnel_y
    p1x, p1y = b.cable_tunnel_y, -b.cable_tunnel_x  # -90° around Z
    j2_cab = Part.makeCylinder(cab_r + 0.2, 16.0, Vector(p0x, p0y, z_j2 + 12.0), Vector(0, 0, 1))
    j3_cab = Part.makeCylinder(cab_r, 30.0, Vector(p1x, p1y, z_j2 + 18.0), Vector(0, 0, 1))
    dx, dy = p1x - p0x, p1y - p0y
    j2_j3_chase = make_tapered_arm_xy(math.hypot(dx, dy), cab_r, cab_r, z_j2 + 18.0, z_j2 + 22.8)
    m_ch = Matrix()
    m_ch.rotateZ(math.atan2(dy, dx))
    m_ch.move(Vector(p0x, p0y, 0.0))
    j2_j3_chase = j2_j3_chase.transformed(m_ch)

    seg = seg.cut(arch_j2).cut(stop_slot_j2).cut(j2_horn_cav)
    seg = seg.cut(s3_cav).cut(s3_wire).cut(s3_bay).cut(j2_cab).cut(j3_cab).cut(j2_j3_chase)
    return seg.removeSplitter()


def build_neck_mid_pitch() -> Part.Shape:
    """Link 3: Joint 3 pitch yoke (rot -90°) + organic fairing + Joint 4 lateral housing (rot 0°)."""
    z_j3 = P.KIN.z_j3
    z_j4 = P.KIN.z_j4
    b = P.BEND
    span = z_j4 - z_j3  # 39.5 mm

    # Joint 3 moving yoke (pivot at z_j3, rotated -90° around Z)
    yoke = build_bending_yoke_local(z_top_rel=21.0)
    yoke = rotate_z_shape(yoke, -90.0)
    yoke.translate(Vector(0, 0, z_j3))

    # Joint 4 stationary housing (pivot at z_j4, rot 0°)
    housing = build_bending_housing_local(z_bottom_rel=-(span - b.yoke_arch_r - 1.5))
    housing.translate(Vector(0, 0, z_j4))

    # Organic sculpted outer fairing wrapping the mid-section between J3 and J4
    fairing = build_organic_neck_fairing(
        z_low=z_j3 + 15.0,
        z_high=z_j4 - 15.0,
        r_mid=b.neck_fairing_r - 0.5,  # Subtle organic taper going up the neck
        r_ends=18.2,
        z_joint_low=z_j3,
        rot_low_deg=-90.0,
        z_joint_high=z_j4,
        rot_high_deg=0.0,
    )

    seg = yoke.fuse([housing, fairing]).removeSplitter()

    # Re-cut J3 clearance arch, stop slot, horn pocket, and J4 servo cavity
    arch_j3 = Part.makeCylinder(
        b.yoke_arch_r,
        b.yoke_arm_pos_y_in - b.yoke_arm_neg_y_in,
        Vector(0.0, b.yoke_arm_neg_y_in, 0.0),
        Vector(0, 1, 0),
    )
    arch_j3 = rotate_z_shape(arch_j3, -90.0)
    arch_j3.translate(Vector(0, 0, z_j3))

    slot_half = b.stop_angle_deg + b.stop_lug_half_deg
    stop_slot_j3 = make_arc_sector_y(
        b.yoke_arch_r - 1.0,
        b.stop_slot_r_outer,
        b.stop_y_min - 0.5,
        b.stop_y_max + 0.5,
        -slot_half,
        slot_half,
    )
    stop_slot_j3 = rotate_z_shape(stop_slot_j3, -90.0)
    stop_slot_j3.translate(Vector(0, 0, z_j3))

    m3 = _bending_servo_matrix(z_j3, -90.0)
    j3_horn_cav = make_mg90s_horn_pocket_canonical(P.CLEARANCE_HORN).transformed(m3)

    m4 = _bending_servo_matrix(z_j4, 0.0)
    s4_cav = make_mg90s_body_cavity_canonical(P.CLEARANCE_POCKET, open_top_z=1.0).transformed(m4)
    s4_wire = make_mg90s_wire_exit_canonical(ext_len=4.15, width=10.0, height=10.5).transformed(m4)
    s4_bay = Part.makeBox(abs(b.cable_tunnel_x) + 5.0, 10.0, 5.5, Vector(b.cable_tunnel_x, -11.5, z_j4 - 21.3))

    # Continuous Ø8.5 mm internal cable transition: J3 tunnel (-2.5,+8.65) -> diagonal bridge -> J4 tunnel (-8.65,-2.5)
    cab_r = 0.5 * b.cable_tunnel_dia
    p0x, p0y = b.cable_tunnel_y, -b.cable_tunnel_x
    p1x, p1y = b.cable_tunnel_x, b.cable_tunnel_y
    j3_cab = Part.makeCylinder(cab_r + 0.2, 16.0, Vector(p0x, p0y, z_j3 + 12.0), Vector(0, 0, 1))
    j4_cab = Part.makeCylinder(cab_r, 30.0, Vector(p1x, p1y, z_j3 + 18.0), Vector(0, 0, 1))
    dx, dy = p1x - p0x, p1y - p0y
    j3_j4_chase = make_tapered_arm_xy(math.hypot(dx, dy), cab_r, cab_r, z_j3 + 18.0, z_j3 + 22.8)
    m_ch = Matrix()
    m_ch.rotateZ(math.atan2(dy, dx))
    m_ch.move(Vector(p0x, p0y, 0.0))
    j3_j4_chase = j3_j4_chase.transformed(m_ch)

    seg = seg.cut(arch_j3).cut(stop_slot_j3).cut(j3_horn_cav)
    seg = seg.cut(s4_cav).cut(s4_wire).cut(s4_bay).cut(j3_cab).cut(j4_cab).cut(j3_j4_chase)
    return seg.removeSplitter()


def _servo5_matrix() -> Matrix:
    """World matrix for inverted Servo 5 mounted inside the head behind head_cradle.

    Output shaft points DOWN (-Z) coaxial with the vertical spine (0, 0, Z).
    Body length lies along X (width only 12.2 mm along Y, clearing head_cradle at Y=-10.1).
    Horn arm points -X at neutral 0°.
    """
    # Z_local = -Z, X_local = -X, Y_local = +Y (right-handed: (-X) x (+Y) = -Z)
    return frame_matrix(
        Vector(0.0, 0.0, P.KIN.z_j5),
        Vector(-1.0, 0.0, 0.0),
        Vector(0.0, 1.0, 0.0),
        Vector(0.0, 0.0, -1.0),
    )


def build_neck_upper_lateral() -> Part.Shape:
    """Link 4: Joint 4 yoke (rot 0°) + compact head yaw bearing collar with recessed
    Servo 5 horn pocket (shaft enters from above) + ±55° stop lugs + cable passage."""
    z_j4 = P.KIN.z_j4
    b = P.BEND
    h = P.HEAD

    # Joint 4 moving yoke (pivot at z_j4, rot 0°)
    yoke = build_bending_yoke_local(z_top_rel=h.bearing_shelf_z - z_j4 + 0.5)
    yoke.translate(Vector(0, 0, z_j4))

    # Compact organic upper neck collar flaring cleanly from J4 bridge to outer stop shelf (Z = 161.5)
    w0 = Part.Wire([Part.Circle(Vector(0, 0, z_j4 + 15.0), Vector(0, 0, 1), 21.0).toShape()])
    w1 = Part.Wire([Part.Circle(Vector(0, 0, h.bearing_shelf_z), Vector(0, 0, 1), h.collar_outer_r).toShape()])
    collar_base = Part.makeLoft([w0, w1], True, False)

    # Central thrust bearing hub rising from bearing_shelf_z (161.5) to neck_hub_top_z (165.0)
    # Houses the recessed Servo 5 horn pocket while providing a wide annular bearing deck
    center_hub = Part.makeCylinder(
        h.neck_hub_r,
        h.neck_hub_top_z - (h.bearing_shelf_z - 1.0),
        Vector(0, 0, h.bearing_shelf_z - 1.0),
        Vector(0, 0, 1),
    )

    # ±55° Head Yaw stationary mechanical stop lugs on outer shelf (R = 21.2..24.5, Z = 161.5..165.0)
    stop_start = h.stop_angle_deg + h.stop_tab_half_deg  # 61°
    lug_pos = make_arc_sector_z(
        21.2, 24.5, h.bearing_shelf_z - 0.5, h.neck_hub_top_z, stop_start, stop_start + 14.0
    )
    lug_neg = make_arc_sector_z(
        21.2, 24.5, h.bearing_shelf_z - 0.5, h.neck_hub_top_z, -(stop_start + 14.0), -stop_start
    )

    seg = yoke.fuse([collar_base, center_hub, lug_pos, lug_neg]).removeSplitter()

    # Re-cut Joint 4 clearance arch, stop slot, and horn pocket
    arch_j4 = Part.makeCylinder(
        b.yoke_arch_r,
        b.yoke_arm_pos_y_in - b.yoke_arm_neg_y_in,
        Vector(0.0, b.yoke_arm_neg_y_in, z_j4),
        Vector(0, 1, 0),
    )
    slot_half = b.stop_angle_deg + b.stop_lug_half_deg
    stop_slot_j4 = make_arc_sector_y(
        b.yoke_arch_r - 1.0,
        b.stop_slot_r_outer,
        b.stop_y_min - 0.5,
        b.stop_y_max + 0.5,
        -slot_half,
        slot_half,
    )
    stop_slot_j4.translate(Vector(0, 0, z_j4))

    m4 = _bending_servo_matrix(z_j4, 0.0)
    j4_horn_cav = make_mg90s_horn_pocket_canonical(P.CLEARANCE_HORN).transformed(m4)

    # Cut inverted Servo 5 recessed horn pocket entering from top of center_hub (0.20 mm zero-backlash fit)
    m5 = _servo5_matrix()
    s5_horn_pocket = make_mg90s_horn_pocket_canonical(P.CLEARANCE_HORN).transformed(m5)

    # Internal Ø8.5 mm cable passage rising from J4 bridge up through +Y rear side (clear of -X horn pocket)
    cab_r = 0.5 * b.cable_tunnel_dia
    j4_cab_in = Part.makeCylinder(cab_r + 0.2, 16.0, Vector(b.cable_tunnel_x, b.cable_tunnel_y, z_j4 + 12.0), Vector(0, 0, 1))
    j5_cab_out = Part.makeCylinder(cab_r, h.neck_hub_top_z - (z_j4 + 15.0) + 2.0, Vector(0.0, 14.0, z_j4 + 15.0), Vector(0, 0, 1))
    # Smooth internal diagonal chase connecting J4 tunnel (-8.65,-2.5) to rear exit (0,+14) cleanly below J5 horn floor
    dx, dy = 0.0 - b.cable_tunnel_x, 14.0 - b.cable_tunnel_y
    chase = make_tapered_arm_xy(math.hypot(dx, dy), 3.8, 3.8, z_j4 + 17.8, z_j4 + 21.4)
    m_ch = Matrix()
    m_ch.rotateZ(math.atan2(dy, dx))
    m_ch.move(Vector(b.cable_tunnel_x, b.cable_tunnel_y, 0.0))
    chase = chase.transformed(m_ch)

    seg = seg.cut(arch_j4).cut(stop_slot_j4).cut(j4_horn_cav).cut(s5_horn_pocket)
    seg = seg.cut(j4_cab_in).cut(j5_cab_out).cut(chase)
    return seg.removeSplitter()


# ===========================================================================
# Head Assembly (Link 5: head_yaw_mount, head_shell, head_cradle, head_back_cover)
# ===========================================================================

def build_head_yaw_mount() -> Part.Shape:
    """Supported head yaw turntable ring + downward ±55° stop tab + interior bolting flange
    + integrated inverted Servo 5 mounting cradle rising inside head_shell behind head_cradle."""
    h = P.HEAD
    s = P.MG90S
    cl = P.CLEARANCE_POCKET

    # Outer collar rim riding 0.5 mm above neck_upper_lateral's top deck (Z = 165.5..166.5, R = 25.0)
    outer_rim = Part.makeCylinder(
        h.collar_outer_r - 0.2,
        h.yaw_mount_skirt_top_z - h.yaw_mount_bottom_z,
        Vector(0, 0, h.yaw_mount_bottom_z),
        Vector(0, 0, 1),
    )

    # Downward rotating ±55° stop tab at -Y (0° ± 6°, R = 21.4..24.3, Z = 162.0..165.6)
    stop_tab = make_arc_sector_z(
        21.4, 24.3, h.bearing_shelf_z + 0.5, h.yaw_mount_bottom_z + 0.2,
        -h.stop_tab_half_deg, h.stop_tab_half_deg
    )

    # Neck-through cylindrical shaft passing through head_shell's R = 19.0 mm bottom socket
    neck_shaft = Part.makeCylinder(
        h.yaw_mount_neck_r,
        h.yaw_mount_flange_z0 - h.yaw_mount_bottom_z + 0.5,
        Vector(0, 0, h.yaw_mount_bottom_z),
        Vector(0, 0, 1),
    )

    # Interior bolting flange seated 0.3 mm above head_shell's inner floor (Z = 170.3..172.0, R = 24.0)
    bolting_flange = Part.makeCylinder(
        h.yaw_mount_flange_r,
        h.yaw_mount_flange_z1 - h.yaw_mount_flange_z0,
        Vector(0, 0, h.yaw_mount_flange_z0),
        Vector(0, 0, 1),
    )

    # Inverted Servo 5 mounting cradle rising inside head behind head_cradle (Y = ±8.95 mm -> 1.15 mm gap!)
    # TowerPro flange spans x = -10.85..+21.65, y = ±6.20; outer walls add 2.4 mm around clearance cavity
    flange_x_neg = s.shaft_offset_from_center - 0.5 * s.flange_span  # -10.85
    flange_x_pos = s.shaft_offset_from_center + 0.5 * s.flange_span  # +21.65
    cradle_x_min = flange_x_neg - cl - 2.45   # -13.65
    cradle_x_max = flange_x_pos + cl + 2.45   # +24.45
    cradle_half_y = 0.5 * s.body_width + cl + 2.4  # 8.95 mm (clears head_cradle at Y = -10.10 by 1.15 mm)
    # Start cradle walls at yaw_mount_skirt_top_z so the flange seat deck (Z = 166.5..170.15) is rock-solid
    servo_cradle = Part.makeBox(
        cradle_x_max - cradle_x_min,
        2.0 * cradle_half_y,
        h.servo5_cradle_top_z - h.yaw_mount_skirt_top_z,
        Vector(cradle_x_min, -cradle_half_y, h.yaw_mount_skirt_top_z),
    )

    mount = outer_rim.fuse([stop_tab, neck_shaft, bolting_flange, servo_cradle]).removeSplitter()

    # Cut top-loading inverted Servo 5 cavity + widened 10.5 mm +X open wire/JR-connector exit notch into head cavity
    m5 = _servo5_matrix()
    s5_cav = make_mg90s_inverted_cavity_canonical(cl).transformed(m5)
    s5_wire = Part.makeBox(
        12.0,
        10.5,
        14.0,
        Vector(16.0, -5.25, h.servo5_cradle_top_z - 8.5),
    )
    mount = mount.cut(s5_cav).cut(s5_wire)

    # 2 x M2 mounting screw pilot holes threading downward into cradle deck below Servo 5 flange
    cx = -s.shaft_offset_from_center
    for sign in (-1.0, 1.0):
        # X_local maps to -X -> hx = -(cx ± hole_spacing/2) -> +19.15 and -8.35
        hx = -(cx + sign * 0.5 * s.hole_spacing)
        pilot = Part.makeCylinder(
            0.9,
            6.5,
            Vector(hx, 0.0, h.yaw_mount_bottom_z + 0.5),
            Vector(0, 0, 1),
        )
        mount = mount.cut(pilot)

    # Arcuate rear (+Y = 180°) wire passage slot behind Servo 5 cradle (R = 10.8..16.8, ±50° around +Y)
    cable_slot = make_arc_sector_z(
        10.8, 16.8, h.yaw_mount_bottom_z - 0.5, h.yaw_mount_flange_z1 + 1.0, 130.0, 230.0
    )
    mount = mount.cut(cable_slot)

    # 4 x M2.5 mounting bolt pilot holes on R = 20.6 mm at ±45°, ±135° matching head_shell bottom floor
    for deg in (45.0, 135.0, 225.0, 315.0):
        rad = math.radians(deg)
        bh = Part.makeCylinder(
            1.15,
            3.5,
            Vector(20.6 * math.cos(rad), 20.6 * math.sin(rad), h.yaw_mount_flange_z0 - 0.5),
            Vector(0, 0, 1),
        )
        mount = mount.cut(bh)

    return mount.removeSplitter()


def build_head_shell() -> Part.Shape:
    """Friendly rounded creature head shell with recessed front visor bezel,
    AMOLED viewing window, bottom neck socket, USB-C access slot, internal cradle bosses,
    and rear service opening for head_back_cover."""
    h = P.HEAD
    zc_shell = h.shell_bottom_z + 0.5 * h.shell_height
    zc_disp = h.display_center_z

    # Outer smooth rounded capsule/visor box
    outer = make_capsule_shell_box(
        h.shell_width, h.shell_depth, h.shell_height, h.shell_side_fillet_r, h.shell_edge_fillet_r
    )
    outer.translate(Vector(0, 0, zc_shell))

    # Inner hollow cavity (uniform wall = 3.0 mm)
    inner = make_capsule_shell_box(
        h.shell_width - 2.0 * h.shell_wall,
        h.shell_depth - 2.0 * h.shell_wall,
        h.shell_height - 2.0 * h.shell_wall,
        h.shell_side_fillet_r - h.shell_wall,
        max(2.0, h.shell_edge_fillet_r - h.shell_wall),
    )
    inner.translate(Vector(0, 0, zc_shell))
    shell = outer.cut(inner)

    # Bottom circular neck-through socket (R = yaw_mount_neck_r + 0.3 = 18.5 mm)
    # plus clean pass-through slot for the inverted Servo 5 cradle (X: -14.0..+24.8, Y: ±9.3)
    # Bolt holes at R = 20.6, ±45°/±135° sit at |X|=|Y|=14.57 mm — cleanly in solid flat floor!
    neck_socket = Part.makeCylinder(
        h.yaw_mount_neck_r + 0.30,
        h.shell_wall + 2.0,
        Vector(0, 0, h.shell_bottom_z - 1.0),
        Vector(0, 0, 1),
    )
    cradle_pass = Part.makeBox(
        38.8,
        18.6,
        h.shell_wall + 2.0,
        Vector(-14.0, -9.3, h.shell_bottom_z - 1.0),
    )
    shell = shell.cut(neck_socket).cut(cradle_pass)

    # 4 x M2.5 mounting bolt clearance holes through bottom floor on R = 20.6 mm at ±45°, ±135°
    for deg in (45.0, 135.0, 225.0, 315.0):
        rad = math.radians(deg)
        ph = Part.makeCylinder(
            1.4,
            h.shell_wall + 2.0,
            Vector(20.6 * math.cos(rad), 20.6 * math.sin(rad), h.shell_bottom_z - 1.0),
            Vector(0, 0, 1),
        )
        shell = shell.cut(ph)

    # Front (-Y) recessed friendly visor bezel
    y_front = -0.5 * h.shell_depth  # -28.0
    visor_cut = make_rounded_rect_prism(
        h.visor_recess_w, h.visor_recess_h, h.visor_recess_depth + 2.0, h.visor_recess_r, axis="Y"
    )
    visor_cut.translate(Vector(0.0, y_front - 2.0, zc_disp))
    shell = shell.cut(visor_cut)

    # Front AMOLED viewing window cut through front wall
    win_cut = make_rounded_rect_prism(
        h.window_w, h.window_h, h.shell_wall + 6.0, h.window_r, axis="Y"
    )
    win_cut.translate(Vector(0.0, y_front - 1.0, zc_disp))
    shell = shell.cut(win_cut)

    # Rear (+Y) service access opening + recessed step lip for head_back_cover
    y_back = 0.5 * h.shell_depth  # +28.0
    # Outer cover recess (depth = back_cover_thick + 0.2 = 2.8 mm from y_back inward)
    back_recess = make_rounded_rect_prism(
        h.back_opening_w + 4.4,
        h.back_opening_h + 4.4,
        h.back_cover_thick + 1.5,
        h.back_opening_r + 1.5,
        axis="Y",
    )
    back_recess.translate(Vector(0.0, y_back - h.back_cover_thick - 0.1, zc_shell))

    # Inner through-opening (leaves a 2.2 mm wide retention lip around perimeter)
    back_through = make_rounded_rect_prism(
        h.back_opening_w,
        h.back_opening_h,
        h.shell_wall + 6.0,
        h.back_opening_r,
        axis="Y",
    )
    back_through.translate(Vector(0.0, y_back - h.shell_wall - 3.0, zc_shell))
    shell = shell.cut(back_recess).cut(back_through)

    # Rear cover M2 fastener bosses inside shell corners
    boss_dx = 0.5 * h.back_opening_w - 2.0
    boss_dz = 0.5 * h.back_opening_h - 2.0
    for sx in (-1.0, 1.0):
        for sz in (-1.0, 1.0):
            bx = sx * boss_dx
            bz = zc_shell + sz * boss_dz
            boss = Part.makeCylinder(
                2.8, 5.0, Vector(bx, y_back - h.back_cover_thick - 5.1, bz), Vector(0, 1, 0)
            )
            hole = Part.makeCylinder(
                0.9, 6.0, Vector(bx, y_back - h.back_cover_thick - 5.5, bz), Vector(0, 1, 0)
            )
            shell = shell.fuse(boss).cut(hole)

    # Internal cradle mounting bosses anchored cleanly to flat inner side walls (x = ±37.0)
    # Positioned at y = -16.8..-13.0 so they clear cradle side rails (|x| <= 32.95) and
    # sit 0.3 mm in front of cradle mounting ears (y = -12.7..-10.1)
    y_inner_front = y_front + h.shell_wall  # -25.0
    x_inner_wall = 0.5 * h.shell_width - h.shell_wall  # 37.0
    for sx in (-1.0, 1.0):
        bx0 = 33.2 if sx > 0 else -(x_inner_wall + 0.5)
        bw = (x_inner_wall + 0.5) - 33.2
        boss_block = Part.makeBox(
            bw,
            3.8,
            21.0,
            Vector(bx0, -16.8, zc_disp - 10.5),
        )
        shell = shell.fuse(boss_block)
        for sz in (-1.0, 1.0):
            sh = Part.makeCylinder(
                0.9, 5.0, Vector(sx * 34.8, -17.5, zc_disp + sz * 7.0), Vector(0, 1, 0)
            )
            shell = shell.cut(sh)

    # USB-C access slot on -X side wall aligned with LilyGO USB-C port
    y_pcb_mid = y_inner_front + 0.35 + P.LILYGO.glass_thick + 0.10 + 0.5 * P.LILYGO.pcb_thick
    usbc_cut = make_rounded_rect_prism(
        h.usbc_slot_d, h.usbc_slot_h, h.shell_wall + 10.0, 2.5, axis="X"
    )
    usbc_cut.translate(Vector(-0.5 * h.shell_width - 3.0, y_pcb_mid, zc_disp))
    shell = shell.cut(usbc_cut)

    return shell.removeSplitter()


def build_head_cradle() -> Part.Shape:
    """Removable protective LilyGO T-Display-S3 AMOLED mounting sled with side
    retention rails, USB-C relief cutout, rear wire routing slot, and mounting ears."""
    h = P.HEAD
    lg = P.LILYGO
    zc = h.display_center_z
    cl = P.CLEARANCE_POCKET

    y_inner_wall = -0.5 * h.shell_depth + h.shell_wall  # -25.0
    y_pcb_front = y_inner_wall + 0.35 + lg.glass_thick + 0.10  # -23.05
    y_pcb_back = y_pcb_front + lg.pcb_thick  # -13.05

    pcb_w = lg.pcb_len if P.HEAD_LANDSCAPE else lg.pcb_height
    pcb_h = lg.pcb_height if P.HEAD_LANDSCAPE else lg.pcb_len

    wall = 2.6
    y_rail_front = y_pcb_front - 0.2
    y_back_in = y_pcb_back + cl
    y_back_out = y_back_in + wall

    x_in = 0.5 * pcb_w + cl
    z_in = 0.5 * pcb_h + cl
    x_out = x_in + wall
    z_out = z_in + wall

    # Outer rectangular sled body wrapping top, bottom, sides, and rear of LilyGO PCB
    outer = Part.makeBox(
        2.0 * x_out,
        y_back_out - y_rail_front,
        2.0 * z_out,
        Vector(-x_out, y_rail_front, zc - z_out),
    )
    # Subtract PCB cavity (open toward -Y front so PCB slides in cleanly)
    pcb_cav = Part.makeBox(
        2.0 * x_in,
        y_back_in - (y_rail_front - 1.0),
        2.0 * z_in,
        Vector(-x_in, y_rail_front - 1.0, zc - z_in),
    )
    cradle = outer.cut(pcb_cav)

    # Rear wire routing slot through back plate (22 x 12 mm rounded)
    wire_slot = make_rounded_rect_prism(22.0, 12.0, wall + 4.0, 3.0, axis="Y")
    wire_slot.translate(Vector(0.0, y_back_in - 1.0, zc))
    cradle = cradle.cut(wire_slot)

    # Side USB-C relief cutout on -X end wall
    y_pcb_mid = y_pcb_front + 0.5 * lg.pcb_thick
    usbc_relief = Part.makeBox(
        wall + 4.0,
        lg.usbc_width + 3.0,
        lg.usbc_height + 4.0,
        Vector(
            -x_out - 2.0,
            y_pcb_mid - 0.5 * (lg.usbc_width + 3.0),
            zc - 0.5 * (lg.usbc_height + 4.0),
        ),
    )
    cradle = cradle.cut(usbc_relief)

    # Left & right mounting ears flush with cradle rear plate (y = y_back_in..y_back_out = -12.7..-10.1)
    # Sitting 0.3 mm behind head_shell side-wall bosses (y = -16.8..-13.0) and clear of inner walls (±37.0)
    ear_thick = y_back_out - y_back_in
    for sx in (-1.0, 1.0):
        x0 = x_out - 0.5 if sx > 0 else -36.4
        ear_w = 36.4 - (x_out - 0.5)
        ear = Part.makeBox(
            ear_w,
            ear_thick,
            21.0,
            Vector(x0, y_back_in, zc - 10.5),
        )
        # M2 mounting clearance holes aligned with shell side-wall bosses (x = ±34.8, z = zc ± 7.0)
        for sz in (-1.0, 1.0):
            mh = Part.makeCylinder(
                1.15, ear_thick + 2.0, Vector(sx * 34.8, y_back_in - 1.0, zc + sz * 7.0), Vector(0, 1, 0)
            )
            ear = ear.cut(mh)
        cradle = cradle.fuse(ear)

    return cradle.removeSplitter()


def build_head_back_cover() -> Part.Shape:
    """Removable rounded rear service cover plate seating cleanly inside head_shell."""
    h = P.HEAD
    zc_shell = h.shell_bottom_z + 0.5 * h.shell_height
    y_back = 0.5 * h.shell_depth  # +28.0
    cl = 0.30  # Perimeter clearance inside rear recess

    cover = make_rounded_rect_prism(
        h.back_opening_w + 4.4 - 2.0 * cl,
        h.back_opening_h + 4.4 - 2.0 * cl,
        h.back_cover_thick - 0.1,
        h.back_opening_r + 1.5 - cl,
        axis="Y",
    )
    cover.translate(Vector(0.0, y_back - h.back_cover_thick + 0.1, zc_shell))

    # 4 x M2 countersunk clearance holes aligned with head_shell rear bosses
    boss_dx = 0.5 * h.back_opening_w - 2.0
    boss_dz = 0.5 * h.back_opening_h - 2.0
    for sx in (-1.0, 1.0):
        for sz in (-1.0, 1.0):
            bx = sx * boss_dx
            bz = zc_shell + sz * boss_dz
            hole = Part.makeCylinder(
                1.15, h.back_cover_thick + 2.0, Vector(bx, y_back - h.back_cover_thick - 1.0, bz), Vector(0, 1, 0)
            )
            cover = cover.cut(hole)

    return cover.removeSplitter()


# ===========================================================================
# Forward Kinematics & Full Assembly Builder
# ===========================================================================

def compute_link_matrices(pose_deg: Sequence[float]) -> List[Matrix]:
    """Compute cumulative 4x4 world transform matrices [M0, M1, M2, M3, M4, M5]
    for joint angles pose_deg = [yaw_base, lat_low, pitch, lat_up, yaw_head]."""
    if len(pose_deg) != 5:
        raise ValueError(f"Expected 5 joint angles, got {len(pose_deg)}")

    joints = P.KIN.joints()
    placements: List[Placement] = [Placement()]  # Link 0 = desk fixed
    for idx, j in enumerate(joints):
        angle = float(pose_deg[idx])
        pivot = Vector(*j["pivot"])
        axis = Vector(*j["axis"])
        pl_j = Placement(Vector(0, 0, 0), Rotation(axis, angle), pivot)
        placements.append(placements[-1].multiply(pl_j))

    return [pl.toMatrix() for pl in placements]


def build_neutral_shapes() -> Dict:
    """Build all structural and reference shapes at neutral pose [0, 0, 0, 0, 0]."""
    mg_body, mg_horn = build_mg90s_canonical()

    servo_mats = {
        1: _servo1_matrix(),
        2: _bending_servo_matrix(P.KIN.z_j2, 0.0),
        3: _bending_servo_matrix(P.KIN.z_j3, -90.0),
        4: _bending_servo_matrix(P.KIN.z_j4, 0.0),
        5: _servo5_matrix(),
    }

    servo_bodies: Dict[str, Part.Shape] = {}
    servo_horns: Dict[str, Part.Shape] = {}
    for k, m in servo_mats.items():
        servo_bodies[f"servo_{k}_ref"] = mg_body.transformed(m)
        servo_horns[f"servo_{k}_ref"] = mg_horn.transformed(m)

    lilygo_pcb_ref, amoled_glass_ref = build_lilygo_refs()

    pin_2 = build_pivot_pin(P.KIN.z_j2, 0.0)
    pin_3 = build_pivot_pin(P.KIN.z_j3, -90.0)
    pin_4 = build_pivot_pin(P.KIN.z_j4, 0.0)

    structural = {
        "base_lower": build_base_lower(),
        "base_turntable": build_base_turntable(),
        "neck_lower_lateral": build_neck_lower_lateral(),
        "neck_mid_pitch": build_neck_mid_pitch(),
        "neck_upper_lateral": build_neck_upper_lateral(),
        "head_yaw_mount": build_head_yaw_mount(),
        "head_shell": build_head_shell(),
        "head_cradle": build_head_cradle(),
        "head_back_cover": build_head_back_cover(),
    }

    pivot_pins_individual = {
        "pivot_pin_2": pin_2,
        "pivot_pin_3": pin_3,
        "pivot_pin_4": pin_4,
    }

    link_map = {
        "base_lower": 0,
        "base_turntable": 1,
        "pivot_pin_2": 1,
        "neck_lower_lateral": 2,
        "pivot_pin_3": 2,
        "neck_mid_pitch": 3,
        "pivot_pin_4": 3,
        "neck_upper_lateral": 4,
        "head_yaw_mount": 5,
        "head_shell": 5,
        "head_cradle": 5,
        "head_back_cover": 5,
        "servo_5_ref": 5,
        "lilygo_pcb_ref": 5,
        "amoled_glass_ref": 5,
    }

    groups = {
        "01_Base": ["base_lower", "base_turntable"],
        "02_Neck": ["neck_lower_lateral", "neck_mid_pitch", "neck_upper_lateral", "pivot_pins"],
        "03_Head": ["head_yaw_mount", "head_shell", "head_cradle", "head_back_cover"],
        "04_Hardware_Ref": [
            "servo_1_ref",
            "servo_2_ref",
            "servo_3_ref",
            "servo_4_ref",
            "servo_5_ref",
            "lilygo_pcb_ref",
            "amoled_glass_ref",
        ],
    }

    return {
        "structural": structural,
        "pivot_pins_individual": pivot_pins_individual,
        "servo_bodies": servo_bodies,
        "servo_horns": servo_horns,
        "lilygo_pcb_ref": lilygo_pcb_ref,
        "amoled_glass_ref": amoled_glass_ref,
        "link_map": link_map,
        "groups": groups,
    }


def pose_assembly(neutral: Dict, pose_deg: Optional[Sequence[float]] = None) -> Dict:
    """Transform a pre-built neutral assembly to any 5-DOF pose without rebuilding B-reps."""
    angles = list(pose_deg) if pose_deg is not None else list(P.DEFAULT_POSE_DEG)
    mats = compute_link_matrices(angles)
    lmap = neutral["link_map"]

    parts: Dict[str, Part.Shape] = {}
    for name, shp in neutral["structural"].items():
        parts[name] = shp.transformed(mats[lmap[name]])

    pins_posed: Dict[str, Part.Shape] = {}
    for pname, pshp in neutral["pivot_pins_individual"].items():
        pins_posed[pname] = pshp.transformed(mats[lmap[pname]])
    parts["pivot_pins"] = Part.makeCompound(list(pins_posed.values()))

    servo_bodies_posed: Dict[str, Part.Shape] = {}
    servo_horns_posed: Dict[str, Part.Shape] = {}
    for k in range(1, 6):
        sname = f"servo_{k}_ref"
        if k == 5:
            # Inverted Servo 5 body is mounted inside the head (Link 5);
            # its horn locks into neck_upper_lateral (Link 4)
            b_posed = neutral["servo_bodies"][sname].transformed(mats[5])
            h_posed = neutral["servo_horns"][sname].transformed(mats[4])
        else:
            # Servos 1-4: body fixed to Link k-1, horn rotates with Link k
            b_posed = neutral["servo_bodies"][sname].transformed(mats[k - 1])
            h_posed = neutral["servo_horns"][sname].transformed(mats[k])
        servo_bodies_posed[sname] = b_posed
        servo_horns_posed[sname] = h_posed
        parts[sname] = Part.makeCompound([b_posed, h_posed])

    parts["lilygo_pcb_ref"] = neutral["lilygo_pcb_ref"].transformed(mats[5])
    parts["amoled_glass_ref"] = neutral["amoled_glass_ref"].transformed(mats[5])

    return {
        "pose_deg": angles,
        "parts": parts,
        "pivot_pins_individual": pins_posed,
        "servo_bodies": servo_bodies_posed,
        "servo_horns": servo_horns_posed,
        "link_map": lmap,
        "groups": neutral["groups"],
    }


def build_assembly(pose_deg: Optional[Sequence[float]] = None) -> Dict:
    """Convenience wrapper: build neutral shapes and apply optional pose."""
    neutral = build_neutral_shapes()
    return pose_assembly(neutral, pose_deg)


# ===========================================================================
# Print-Ready .3mf Writer & Build Plate Packer (Bambu Studio compatible)
# ===========================================================================

def shape_to_mesh(shp: Part.Shape) -> Mesh.Mesh:
    """High-resolution tessellation matching TIM STL export quality."""
    return MeshPart.meshFromShape(
        Shape=shp,
        LinearDeflection=P.STL_LINEAR_DEFLECTION,
        AngularDeflection=P.STL_ANGULAR_DEFLECTION,
        Relative=False,
    )


def orient_mesh_on_z0(
    mesh: Mesh.Mesh,
    rotations: Sequence[Tuple[Vector, float]] = (),
    center_xy: bool = True,
) -> Mesh.Mesh:
    """Return a transformed copy of mesh oriented for flat FDM printing resting on Z = 0."""
    m_copy = mesh.copy()
    if rotations:
        mat = Matrix()
        for axis, deg in rotations:
            pl = Placement(Vector(0, 0, 0), Rotation(axis, deg))
            mat = pl.toMatrix().multiply(mat)
        m_copy.transform(mat)
    bb = m_copy.BoundBox
    dx = -0.5 * (bb.XMin + bb.XMax) if center_xy else 0.0
    dy = -0.5 * (bb.YMin + bb.YMax) if center_xy else 0.0
    dz = -bb.ZMin
    if abs(dx) > 1e-9 or abs(dy) > 1e-9 or abs(dz) > 1e-9:
        tmat = Matrix()
        tmat.move(Vector(dx, dy, dz))
        m_copy.transform(tmat)
    return m_copy


def pack_meshes_on_plate(
    named_meshes: List[Tuple[str, Mesh.Mesh]],
    max_x: float = 220.0,
    max_y: float = 220.0,
    gap: float = 8.5,
) -> Tuple[List[Tuple[str, Mesh.Mesh]], Tuple[float, float]]:
    """MaxRects (Best-Short-Side-Fit, with optional 90° Z rotation) 2D plate packer.

    Packs named Z=0 meshes into max_x x max_y with >= gap mm spacing between all parts.
    Returns (packed_named_meshes, (plate_w, plate_d)), centered around (0, 0) on Z = 0.
    """
    # Sort descending by bounding area (then max dimension)
    items = sorted(
        named_meshes,
        key=lambda kv: (
            kv[1].BoundBox.XLength * kv[1].BoundBox.YLength,
            max(kv[1].BoundBox.XLength, kv[1].BoundBox.YLength),
        ),
        reverse=True,
    )

    # Free rectangles represented as (x, y, w, h) in [0, max_x + gap] x [0, max_y + gap]
    # Each part claims (w + gap, d + gap) so every pair has >= gap clearance
    free_rects: List[Tuple[float, float, float, float]] = [(0.0, 0.0, max_x + gap, max_y + gap)]
    placed: List[Tuple[str, Mesh.Mesh]] = []

    for name, m in items:
        bb = m.BoundBox
        w0, d0 = bb.XLength, bb.YLength
        best_score = None
        best_choice = None  # (rx, ry, pw, pd, rotated)

        for rx, ry, rw, rh in free_rects:
            for rotated, (pw, pd) in ((False, (w0, d0)), (True, (d0, w0))):
                req_w, req_h = pw + gap, pd + gap
                if req_w <= rw + 1e-6 and req_h <= rh + 1e-6:
                    short_side = min(rw - req_w, rh - req_h)
                    long_side = max(rw - req_w, rh - req_h)
                    # Prefer tighter fit and compact footprint near origin
                    score = (max(rx + pw, ry + pd), short_side, long_side)
                    if best_score is None or score < best_score:
                        best_score = score
                        best_choice = (rx, ry, pw, pd, rotated)

        if best_choice is None:
            raise RuntimeError(
                f"Part '{name}' ({w0:.1f}x{d0:.1f} mm) does not fit inside {max_x:.0f}x{max_y:.0f} mm plate"
            )

        px, py, pw, pd, rotated = best_choice
        mc = m.copy()
        if rotated:
            rmat = Placement(Vector(0, 0, 0), Rotation(Vector(0, 0, 1), 90.0)).toMatrix()
            mc.transform(rmat)
        mbb = mc.BoundBox
        tmat = Matrix()
        tmat.move(Vector(px - mbb.XMin, py - mbb.YMin, -mbb.ZMin))
        mc.transform(tmat)
        placed.append((name, mc))

        # Split overlapping free rectangles (MaxRects rule)
        used = (px, py, pw + gap, pd + gap)
        ux0, uy0, uw, uh = used
        ux1, uy1 = ux0 + uw, uy0 + uh
        new_free: List[Tuple[float, float, float, float]] = []
        for fx, fy, fw, fh in free_rects:
            fx1, fy1 = fx + fw, fy + fh
            if ux0 >= fx1 - 1e-6 or ux1 <= fx + 1e-6 or uy0 >= fy1 - 1e-6 or uy1 <= fy + 1e-6:
                new_free.append((fx, fy, fw, fh))
                continue
            if ux0 > fx + 1e-6:
                new_free.append((fx, fy, ux0 - fx, fh))
            if ux1 < fx1 - 1e-6:
                new_free.append((ux1, fy, fx1 - ux1, fh))
            if uy0 > fy + 1e-6:
                new_free.append((fx, fy, fw, uy0 - fy))
            if uy1 < fy1 - 1e-6:
                new_free.append((fx, uy1, fw, fy1 - uy1))

        # Prune redundant rectangles completely contained in another free rect
        pruned: List[Tuple[float, float, float, float]] = []
        for i, a in enumerate(new_free):
            ax0, ay0, aw, ah = a
            ax1, ay1 = ax0 + aw, ay0 + ah
            contained = False
            for j, b in enumerate(new_free):
                if i == j:
                    continue
                bx0, by0, bw, bh = b
                if bx0 <= ax0 + 1e-6 and by0 <= ay0 + 1e-6 and bx0 + bw >= ax1 - 1e-6 and by0 + bh >= ay1 - 1e-6:
                    contained = True
                    break
            if not contained:
                pruned.append(a)
        free_rects = pruned

    # Compute overall plate footprint and shift center to (0, 0) on Z = 0
    xmin = min(m.BoundBox.XMin for _, m in placed)
    xmax = max(m.BoundBox.XMax for _, m in placed)
    ymin = min(m.BoundBox.YMin for _, m in placed)
    ymax = max(m.BoundBox.YMax for _, m in placed)
    cx = 0.5 * (xmin + xmax)
    cy = 0.5 * (ymin + ymax)

    centered: List[Tuple[str, Mesh.Mesh]] = []
    for name, mc in placed:
        tmat = Matrix()
        tmat.move(Vector(-cx, -cy, 0.0))
        mc.transform(tmat)
        centered.append((name, mc))

    # Strict non-overlap & plate-bounds verification across all pairs
    plate_w, plate_d = xmax - xmin, ymax - ymin
    if plate_w > max_x + 0.1 or plate_d > max_y + 0.1:
        raise RuntimeError(f"Packed plate {plate_w:.1f}x{plate_d:.1f} mm exceeds {max_x:.0f}x{max_y:.0f} mm")
    for i in range(len(centered)):
        ni, mi = centered[i]
        bi = mi.BoundBox
        for j in range(i + 1, len(centered)):
            nj, mj = centered[j]
            bj = mj.BoundBox
            ov_x = min(bi.XMax, bj.XMax) - max(bi.XMin, bj.XMin)
            ov_y = min(bi.YMax, bj.YMax) - max(bi.YMin, bj.YMin)
            if ov_x > -(gap - 0.5) and ov_y > -(gap - 0.5):
                raise RuntimeError(f"Plate clearance violation between '{ni}' and '{nj}'!")

    return centered, (plate_w, plate_d)


def write_multi_object_3mf(
    named_meshes: Sequence[Tuple[str, Mesh.Mesh]],
    filepath: str,
    title: str = "TIM 3D Model",
) -> None:
    """Write a spec-compliant multi-object 3MF archive (millimeters) with named objects.

    Opens cleanly in Bambu Studio / OrcaSlicer / PrusaSlicer with individually selectable parts.
    """
    content_types_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">\n'
        '  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml" />\n'
        '  <Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml" />\n'
        '</Types>\n'
    )
    rels_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n'
        '  <Relationship Target="/3D/3dmodel.model" Id="rel0" '
        'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel" />\n'
        '</Relationships>\n'
    )

    lines: List[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<model unit="millimeter" xml:lang="en-US" '
        'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">',
        f'  <metadata name="Title">{xml_escape(title)}</metadata>',
        '  <metadata name="Application">TIM Parametric FreeCAD Builder</metadata>',
        '  <resources>',
    ]
    build_items: List[str] = []

    for idx, (name, mesh) in enumerate(named_meshes, start=1):
        points, facets = mesh.Topology
        if not points or not facets:
            raise ValueError(f"Empty mesh for 3MF object '{name}'")
        lines.append(f'    <object id="{idx}" name="{xml_escape(name)}" type="model">')
        lines.append('      <mesh>')
        lines.append('        <vertices>')
        for pt in points:
            lines.append(f'          <vertex x="{pt.x:.5f}" y="{pt.y:.5f}" z="{pt.z:.5f}" />')
        lines.append('        </vertices>')
        lines.append('        <triangles>')
        for f in facets:
            lines.append(f'          <triangle v1="{f[0]}" v2="{f[1]}" v3="{f[2]}" />')
        lines.append('        </triangles>')
        lines.append('      </mesh>')
        lines.append('    </object>')
        build_items.append(f'    <item objectid="{idx}" />')

    lines.append('  </resources>')
    lines.append('  <build>')
    lines.extend(build_items)
    lines.append('  </build>')
    lines.append('</model>\n')

    model_xml = "\n".join(lines)
    os.makedirs(os.path.dirname(os.path.abspath(filepath)), exist_ok=True)
    with zipfile.ZipFile(filepath, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types_xml.encode("utf-8"))
        zf.writestr("_rels/.rels", rels_xml.encode("utf-8"))
        zf.writestr("3D/3dmodel.model", model_xml.encode("utf-8"))


# Print-bed orientations mapping each printable part onto its widest flat face at Z = 0
PRINT_ORIENTATIONS: Dict[str, List[Tuple[Vector, float]]] = {
    "base_lower": [],                                     # Upright on desk base
    "base_turntable": [],                                 # Flat on turntable underside
    "neck_lower_lateral": [(Vector(1, 0, 0), -90.0)],     # Flat on +Y yoke arm outer face
    "neck_mid_pitch": [(Vector(0, 1, 0), 90.0)],          # Flat on +X yoke arm outer face
    "neck_upper_lateral": [(Vector(1, 0, 0), 180.0)],     # Inverted on wide Ø50 mm flat top collar
    "head_yaw_mount": [],                                 # Flat on lower collar bearing rim
    "head_shell": [],                                     # Flat on bottom face (crisp front visor)
    "head_cradle": [(Vector(1, 0, 0), -90.0)],            # Flat on rear plate (zero supports)
    "head_back_cover": [(Vector(1, 0, 0), -90.0)],        # Flat on outer face (zero supports)
    "pivot_pin_2": [(Vector(1, 0, 0), 90.0)],             # Upright on flat Ø9 mm head
    "pivot_pin_3": [(Vector(0, 1, 0), -90.0)],            # Upright on flat Ø9 mm head
    "pivot_pin_4": [(Vector(1, 0, 0), 90.0)],             # Upright on flat Ø9 mm head
}


# ===========================================================================
# Exporters (.FCStd, .step, high-res .stl, print-ready .3mf, metadata.json)
# ===========================================================================

def export_all(assembly: Dict, out_dir: str) -> Dict:
    """Export FCStd document, STEP assembly, per-part STLs, print-ready 3MFs, and metadata.json."""
    os.makedirs(out_dir, exist_ok=True)
    stl_dir = os.path.join(out_dir, "stl")
    threemf_dir = os.path.join(out_dir, "3mf")
    os.makedirs(stl_dir, exist_ok=True)
    os.makedirs(threemf_dir, exist_ok=True)

    parts = assembly["parts"]
    groups = assembly["groups"]

    # 1. FreeCAD Document (.FCStd) organized into logical groups
    doc = App.newDocument("TIM_Assembly")
    feature_objs = []
    for grp_name, part_names in groups.items():
        grp = doc.addObject("App::DocumentObjectGroup", grp_name)
        for pname in part_names:
            feat = doc.addObject("Part::Feature", pname)
            feat.Shape = parts[pname]
            grp.addObject(feat)
            feature_objs.append(feat)
    doc.recompute()

    fcstd_path = os.path.join(out_dir, "tim_assembly.FCStd")
    if os.path.exists(fcstd_path):
        os.remove(fcstd_path)
    doc.saveAs(fcstd_path)

    # 2. Full STEP export
    step_path = os.path.join(out_dir, "tim_assembly.step")
    Part.export(feature_objs, step_path)

    # 3. High-resolution STL export per part + capture exact vertex-accurate mesh bboxes
    stl_paths: Dict[str, str] = {}
    mesh_cache: Dict[str, Mesh.Mesh] = {}
    mesh_bboxes: Dict[str, App.BoundBox] = {}
    export_map = dict(parts)
    for pname, shp in export_map.items():
        stl_path = os.path.join(stl_dir, f"{pname}.stl")
        mesh = shape_to_mesh(shp)
        mesh.write(stl_path)
        stl_paths[pname] = stl_path
        mesh_cache[pname] = mesh
        mesh_bboxes[pname] = mesh.BoundBox

    # 4. Print-ready .3mf exports (oriented flat on Z = 0, printable structural parts only)
    threemf_paths: Dict[str, str] = {}
    plate_items: List[Tuple[str, Mesh.Mesh]] = []

    printable_housings = [
        "base_lower",
        "base_turntable",
        "neck_lower_lateral",
        "neck_mid_pitch",
        "neck_upper_lateral",
        "head_yaw_mount",
        "head_shell",
        "head_cradle",
        "head_back_cover",
    ]
    for pname in printable_housings:
        oriented = orient_mesh_on_z0(mesh_cache[pname], PRINT_ORIENTATIONS[pname], center_xy=True)
        out_3mf = os.path.join(threemf_dir, f"{pname}.3mf")
        write_multi_object_3mf([(pname, oriented)], out_3mf, title=f"TIM — {pname}")
        threemf_paths[pname] = out_3mf
        plate_items.append((pname, oriented))

    # 3 individual coaxial pivot pins standing upright on their flat Ø9 mm heads at Z = 0
    pins_for_file: List[Tuple[str, Mesh.Mesh]] = []
    for idx, pin_name in enumerate(["pivot_pin_2", "pivot_pin_3", "pivot_pin_4"]):
        pin_mesh = shape_to_mesh(assembly["pivot_pins_individual"][pin_name])
        oriented_pin = orient_mesh_on_z0(pin_mesh, PRINT_ORIENTATIONS[pin_name], center_xy=True)
        plate_items.append((pin_name, oriented_pin))
        # Lay out side-by-side at 14 mm spacing for standalone pivot_pins.3mf
        spaced = oriented_pin.copy()
        tmat = Matrix()
        tmat.move(Vector((idx - 1) * 14.0, 0.0, 0.0))
        spaced.transform(tmat)
        pins_for_file.append((pin_name, spaced))

    pins_3mf = os.path.join(threemf_dir, "pivot_pins.3mf")
    write_multi_object_3mf(pins_for_file, pins_3mf, title="TIM — Coaxial Pivot Pins (x3)")
    threemf_paths["pivot_pins"] = pins_3mf

    # Combined multi-object Bambu build plate (12 named objects inside 256x256 mm plate, >= 7 mm gap)
    packed_plate, (plate_w, plate_d) = pack_meshes_on_plate(plate_items, max_x=248.0, max_y=248.0, gap=7.0)
    plate_3mf = os.path.join(threemf_dir, "tim_all_parts_plate.3mf")
    write_multi_object_3mf(packed_plate, plate_3mf, title="TIM — All Printable Structural Parts Plate")
    threemf_paths["tim_all_parts_plate"] = plate_3mf

    # 5. Metadata JSON for Blender rendering, camera framing, & exploded views
    part_meta = {}
    xmin = ymin = zmin = float("inf")
    xmax = ymax = zmax = float("-inf")

    for pname, shp in parts.items():
        bb = mesh_bboxes[pname]
        xmin, ymin, zmin = min(xmin, bb.XMin), min(ymin, bb.YMin), min(zmin, bb.ZMin)
        xmax, ymax, zmax = max(xmax, bb.XMax), max(ymax, bb.YMax), max(zmax, bb.ZMax)
        part_meta[pname] = {
            "group": next((g for g, plist in groups.items() if pname in plist), "other"),
            "link_index": assembly["link_map"].get(pname, -1),
            "volume_mm3": round(float(shp.Volume), 3),
            "valid": bool(shp.isValid()),
            "bbox": {
                "xmin": round(float(bb.XMin), 3),
                "xmax": round(float(bb.XMax), 3),
                "ymin": round(float(bb.YMin), 3),
                "ymax": round(float(bb.YMax), 3),
                "zmin": round(float(bb.ZMin), 3),
                "zmax": round(float(bb.ZMax), 3),
            },
            "exploded_offset": [
                0.0,
                P.EXPLODED_Y_OFFSETS.get(pname, 0.0),
                P.EXPLODED_Z_OFFSETS.get(pname, 0.0),
            ],
            "stl": f"stl/{pname}.stl",
            "3mf": f"3mf/{pname}.3mf" if pname in threemf_paths else None,
        }

    metadata = {
        "project": "TIM — Articulated Desktop AI Companion",
        "units": "mm",
        "coordinate_system": {"up": "+Z", "forward": "-Y", "robot_left": "+X"},
        "pose_deg": assembly["pose_deg"],
        "overall_bbox": {
            "xmin": round(float(xmin), 3),
            "xmax": round(float(xmax), 3),
            "ymin": round(float(ymin), 3),
            "ymax": round(float(ymax), 3),
            "zmin": round(float(zmin), 3),
            "zmax": round(float(zmax), 3),
            "size_x": round(float(xmax - xmin), 3),
            "size_y": round(float(ymax - ymin), 3),
            "size_z": round(float(zmax - zmin), 3),
        },
        "base_diameter_mm": P.BASE.outer_dia_bottom,
        "head_landscape": P.HEAD_LANDSCAPE,
        "head_center": [0.0, 0.0, P.HEAD.shell_bottom_z + 0.5 * P.HEAD.shell_height],
        "display_center": [0.0, -0.5 * P.HEAD.shell_depth, P.HEAD.display_center_z],
        "print_plate": {
            "file": "3mf/tim_all_parts_plate.3mf",
            "objects": [name for name, _ in packed_plate],
            "footprint_mm": [round(float(plate_w), 2), round(float(plate_d), 2)],
        },
        "joints": P.KIN.joints(),
        "parts": part_meta,
    }

    meta_path = os.path.join(out_dir, "metadata.json")
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)

    App.closeDocument(doc.Name)
    return {
        "fcstd": fcstd_path,
        "step": step_path,
        "metadata": meta_path,
        "stls": stl_paths,
        "3mfs": threemf_paths,
        "plate_footprint": (plate_w, plate_d),
        "summary": metadata,
    }


def main() -> None:
    out_dir = os.path.join(_THIS_DIR, "out")
    print("[TIM CAD] Building parametric assembly at neutral pose...")
    assembly = build_assembly(P.DEFAULT_POSE_DEG)
    result = export_all(assembly, out_dir)
    meta = result["summary"]
    bb = meta["overall_bbox"]
    pw, pd = result["plate_footprint"]
    print(f"[TIM CAD] Exported FCStd    : {result['fcstd']}")
    print(f"[TIM CAD] Exported STEP     : {result['step']}")
    print(f"[TIM CAD] Exported Metadata : {result['metadata']}")
    print(f"[TIM CAD] Exported STLs     : {len(result['stls'])} files in {os.path.join(out_dir, 'stl')}")
    print(f"[TIM CAD] Exported 3MFs     : {len(result['3mfs'])} files in {os.path.join(out_dir, '3mf')}")
    print(f"[TIM CAD] All-Parts Plate   : {pw:.1f} x {pd:.1f} mm (12 objects, Z = 0)")
    print(
        f"[TIM CAD] Overall Size      : X={bb['size_x']:.2f} mm, "
        f"Y={bb['size_y']:.2f} mm, Z={bb['size_z']:.2f} mm (Zmin={bb['zmin']:.2f}, Zmax={bb['zmax']:.2f})"
    )


def _invoked_as_script() -> bool:
    if __name__ == "__main__":
        return True
    target = os.path.abspath(__file__)
    return any(os.path.abspath(arg) == target for arg in sys.argv[1:])


if _invoked_as_script():
    try:
        main()
    except Exception as exc:
        print(f"[TIM CAD] ERROR: {exc}", file=sys.stderr)
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
