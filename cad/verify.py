"""Standalone mechanical & kinematic verification suite for TIM CAD assembly.

Run headless via FreeCAD 1.1.4:
    flatpak run --command=freecadcmd org.freecad.FreeCAD cad/verify.py

Checks:
  1. Solid validity: every part is non-null, isValid(), and has Volume > 0.
  2. Dimensional envelope: total height within 200-250 mm, base resting on Z = 0.
  3. Forward kinematics pose sweep across 7 representative poses.
  4. Pairwise solid intersection (common().Volume) between adjacent structural
     links, pivot pins, and head sub-parts (threshold <= 1.0 mm^3).
  5. MG90S servo enclosure & moving-yoke clearance checks across all poses.

Exits 0 on full pass, non-zero on any failure.
"""

import os
import sys
from typing import Dict, List, Tuple

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

import Part  # noqa: F401
import build_tim as BT
import params as P


COLLISION_TOL_MM3: float = 1.0

POSE_SWEEP: List[Tuple[str, List[float]]] = [
    ("neutral", [0.0, 0.0, 0.0, 0.0, 0.0]),
    ("base_yaw_+40", [40.0, 0.0, 0.0, 0.0, 0.0]),
    ("base_yaw_-40", [-40.0, 0.0, 0.0, 0.0, 0.0]),
    ("left_lean_+25_+25", [0.0, 25.0, 0.0, 25.0, 0.0]),
    ("right_lean_-25_-25", [0.0, -25.0, 0.0, -25.0, 0.0]),
    ("s_curve_+25_-25", [0.0, 25.0, 0.0, -25.0, 0.0]),
    ("forward_bow_+25", [0.0, 0.0, 25.0, 0.0, 0.0]),
    ("backward_lean_-20", [0.0, 0.0, -20.0, 0.0, 0.0]),
    ("head_yaw_+45", [0.0, 0.0, 0.0, 0.0, 45.0]),
    ("head_yaw_-45", [0.0, 0.0, 0.0, 0.0, -45.0]),
    ("expressive_5dof", [30.0, 20.0, 20.0, -20.0, 35.0]),
]

# Adjacent moving structural link pairs checked across every pose
ADJACENT_LINK_PAIRS: List[Tuple[str, str]] = [
    ("base_lower", "base_turntable"),
    ("base_turntable", "neck_lower_lateral"),
    ("neck_lower_lateral", "neck_mid_pitch"),
    ("neck_mid_pitch", "neck_upper_lateral"),
    ("neck_upper_lateral", "head_yaw_mount"),
    ("neck_upper_lateral", "head_shell"),
    ("neck_mid_pitch", "head_shell"),
]

# Coaxial pivot pin clearance checks (pin vs owning housing AND pin vs riding yoke)
PIVOT_PIN_CHECKS: List[Tuple[str, str]] = [
    ("pivot_pin_2", "base_turntable"),
    ("pivot_pin_2", "neck_lower_lateral"),
    ("pivot_pin_3", "neck_lower_lateral"),
    ("pivot_pin_3", "neck_mid_pitch"),
    ("pivot_pin_4", "neck_mid_pitch"),
    ("pivot_pin_4", "neck_upper_lateral"),
]

# Rigidly co-mounted head sub-assembly mates (checked at neutral)
HEAD_INTERNAL_PAIRS: List[Tuple[str, str]] = [
    ("head_yaw_mount", "head_shell"),
    ("head_shell", "head_cradle"),
    ("head_shell", "head_back_cover"),
    ("head_cradle", "head_back_cover"),
    ("head_cradle", "head_yaw_mount"),
    ("head_cradle", "lilygo_pcb_ref"),
    ("head_cradle", "amoled_glass_ref"),
    ("head_shell", "lilygo_pcb_ref"),
    ("head_shell", "amoled_glass_ref"),
    # Inverted Servo 5 mounted inside head behind head_cradle / LilyGO ESP32
    ("servo_5_ref", "head_shell"),
    ("servo_5_ref", "head_cradle"),
    ("servo_5_ref", "lilygo_pcb_ref"),
    ("servo_5_ref", "head_back_cover"),
]

# Servo body vs stationary housing and vs moving yoke across every pose
SERVO_ENCLOSURE_CHECKS: List[Tuple[str, str, str]] = [
    ("servo_1_ref", "base_lower", "base_turntable"),
    ("servo_2_ref", "base_turntable", "neck_lower_lateral"),
    ("servo_3_ref", "neck_lower_lateral", "neck_mid_pitch"),
    ("servo_4_ref", "neck_mid_pitch", "neck_upper_lateral"),
    # Inverted Servo 5: body housed in head_yaw_mount (Link 5), horn locked in neck_upper_lateral (Link 4)
    ("servo_5_ref", "head_yaw_mount", "neck_upper_lateral"),
]


def intersection_volume(shape_a, shape_b) -> float:
    """Fast AABB-filtered exact B-rep common() volume in mm^3."""
    ba = shape_a.BoundBox
    bb = shape_b.BoundBox
    if (
        ba.XMax < bb.XMin - 1e-4
        or bb.XMax < ba.XMin - 1e-4
        or ba.YMax < bb.YMin - 1e-4
        or bb.YMax < ba.YMin - 1e-4
        or ba.ZMax < bb.ZMin - 1e-4
        or bb.ZMax < ba.ZMin - 1e-4
    ):
        return 0.0
    common = shape_a.common(shape_b)
    if common.isNull():
        return 0.0
    return float(common.Volume)


def run_verification() -> int:
    failures: List[str] = []

    print("=" * 78)
    print("TIM CAD VERIFICATION SUITE (FreeCAD Headless)")
    print("=" * 78)

    neutral_raw = BT.build_neutral_shapes()
    neutral_asm = BT.pose_assembly(neutral_raw, P.DEFAULT_POSE_DEG)
    parts = neutral_asm["parts"]

    # ------------------------------------------------------------------
    # 1. Solid Validity & Positive Volume Check
    # ------------------------------------------------------------------
    print("\n[1/6] Solid Validity & Volume Check")
    print(f"  {'Part Name':<24} {'Valid':<7} {'Solids':<7} {'Volume (mm^3)':>14}")
    print("  " + "-" * 56)
    for name, shp in parts.items():
        non_null = not shp.isNull()
        valid = bool(shp.isValid()) if non_null else False
        vol = float(shp.Volume) if non_null else 0.0
        n_solids = len(shp.Solids) if non_null else 0
        ok = non_null and valid and vol > 0.0
        status = "OK" if ok else "FAIL"
        print(f"  {name:<24} {status:<7} {n_solids:<7} {vol:>14.2f}")
        if not ok:
            failures.append(f"Solid invalid: {name} (valid={valid}, vol={vol:.3f})")

    # ------------------------------------------------------------------
    # 2. Overall Envelope & Desk Contact Check
    # ------------------------------------------------------------------
    print("\n[2/6] Overall Bounding Box & Target Height Check")
    xmin = ymin = zmin = float("inf")
    xmax = ymax = zmax = float("-inf")
    for shp in parts.values():
        bb = shp.optimalBoundingBox() if hasattr(shp, "optimalBoundingBox") else shp.BoundBox
        xmin, ymin, zmin = min(xmin, bb.XMin), min(ymin, bb.YMin), min(zmin, bb.ZMin)
        xmax, ymax, zmax = max(xmax, bb.XMax), max(ymax, bb.YMax), max(zmax, bb.ZMax)

    total_h = zmax - zmin
    base_shp = parts["base_lower"]
    base_bb = base_shp.optimalBoundingBox() if hasattr(base_shp, "optimalBoundingBox") else base_shp.BoundBox
    base_dia = max(base_bb.XLength, base_bb.YLength)
    print(f"  X span       : [{xmin:.2f}, {xmax:.2f}] -> {xmax - xmin:.2f} mm")
    print(f"  Y span       : [{ymin:.2f}, {ymax:.2f}] -> {ymax - ymin:.2f} mm")
    print(f"  Z span       : [{zmin:.2f}, {zmax:.2f}] -> {total_h:.2f} mm (target {P.TARGET_HEIGHT_MIN:.0f}-{P.TARGET_HEIGHT_MAX:.0f} mm)")
    print(f"  Base ZMin    : {base_bb.ZMin:.4f} mm (expected ~0.0)")
    print(f"  Base Dia     : {base_dia:.2f} mm (target {P.BASE.outer_dia_bottom:.1f} mm)")

    if not (P.TARGET_HEIGHT_MIN <= total_h <= P.TARGET_HEIGHT_MAX):
        failures.append(f"Total height {total_h:.2f} mm outside target {P.TARGET_HEIGHT_MIN}-{P.TARGET_HEIGHT_MAX} mm")
    if abs(base_bb.ZMin) > 0.05:
        failures.append(f"Base does not rest on Z=0 (ZMin={base_bb.ZMin:.4f} mm)")

    # ------------------------------------------------------------------
    # 3. Rigid Head Sub-Assembly Clearance Check (Neutral)
    # ------------------------------------------------------------------
    print("\n[3/6] Head Internal Mates & Display Clearance Check (Neutral)")
    max_head_vol = 0.0
    for a, b in HEAD_INTERNAL_PAIRS:
        v = intersection_volume(parts[a], parts[b])
        max_head_vol = max(max_head_vol, v)
        flag = "OK" if v <= COLLISION_TOL_MM3 else "COLLISION"
        print(f"  {a:<20} <-> {b:<20} : {v:>8.4f} mm^3  [{flag}]")
        if v > COLLISION_TOL_MM3:
            failures.append(f"Head internal collision: {a} <-> {b} ({v:.3f} mm^3)")

    # ------------------------------------------------------------------
    # 4. Forward Kinematics Pose Sweep — Adjacent Links & Pivot Pins
    # ------------------------------------------------------------------
    print("\n[4/6] Forward Kinematics Pose Sweep — Adjacent Link & Pivot Pin Clearances")
    print(f"  {'Pose':<20} {'Max Link Overlap':>18} {'Max Pin Overlap':>18} {'Status':>10}")
    print("  " + "-" * 70)

    posed_cache: Dict[str, Dict] = {}
    for pose_name, angles in POSE_SWEEP:
        asm = BT.pose_assembly(neutral_raw, angles)
        posed_cache[pose_name] = asm
        p = asm["parts"]
        pins = asm["pivot_pins_individual"]

        max_link_v = 0.0
        for a, b in ADJACENT_LINK_PAIRS:
            v = intersection_volume(p[a], p[b])
            max_link_v = max(max_link_v, v)
            if v > COLLISION_TOL_MM3:
                failures.append(f"[{pose_name}] Link collision: {a} <-> {b} ({v:.3f} mm^3)")

        max_pin_v = 0.0
        for pin_name, link_name in PIVOT_PIN_CHECKS:
            v = intersection_volume(pins[pin_name], p[link_name])
            max_pin_v = max(max_pin_v, v)
            if v > COLLISION_TOL_MM3:
                failures.append(f"[{pose_name}] Pivot pin collision: {pin_name} <-> {link_name} ({v:.3f} mm^3)")

        ok = max_link_v <= COLLISION_TOL_MM3 and max_pin_v <= COLLISION_TOL_MM3
        print(
            f"  {pose_name:<20} {max_link_v:>14.4f} mm^3 {max_pin_v:>14.4f} mm^3 "
            f"{'PASS' if ok else 'FAIL':>10}"
        )

    # ------------------------------------------------------------------
    # 5. Servo Enclosure & Moving-Yoke Clearance Check Across All Poses
    # ------------------------------------------------------------------
    print("\n[5/6] MG90S Servo Body & Horn Clearance Check Across All Poses")
    print(
        f"  {'Servo':<14} {'Max Body-Housing':>17} {'Max Body-Yoke':>15} "
        f"{'Max Horn-Yoke':>15} {'Status':>8}"
    )
    print("  " + "-" * 74)

    for sname, housing_name, yoke_name in SERVO_ENCLOSURE_CHECKS:
        max_bh = 0.0
        max_by = 0.0
        max_hy = 0.0
        for pose_name, _ in POSE_SWEEP:
            asm = posed_cache[pose_name]
            s_body = asm["servo_bodies"][sname]
            s_horn = asm["servo_horns"][sname]
            housing = asm["parts"][housing_name]
            yoke = asm["parts"][yoke_name]

            v_bh = intersection_volume(s_body, housing)
            v_by = intersection_volume(s_body, yoke)
            v_hy = intersection_volume(s_horn, yoke)

            max_bh = max(max_bh, v_bh)
            max_by = max(max_by, v_by)
            max_hy = max(max_hy, v_hy)

            if v_bh > COLLISION_TOL_MM3:
                failures.append(f"[{pose_name}] {sname} body overlaps {housing_name} ({v_bh:.3f} mm^3)")
            if v_by > COLLISION_TOL_MM3:
                failures.append(f"[{pose_name}] {sname} body overlaps moving {yoke_name} ({v_by:.3f} mm^3)")
            if v_hy > COLLISION_TOL_MM3:
                failures.append(f"[{pose_name}] {sname} horn overlaps {yoke_name} ({v_hy:.3f} mm^3)")

        ok = max(max_bh, max_by, max_hy) <= COLLISION_TOL_MM3
        print(
            f"  {sname:<14} {max_bh:>13.4f} mm^3 {max_by:>11.4f} mm^3 "
            f"{max_hy:>11.4f} mm^3 {'PASS' if ok else 'FAIL':>8}"
        )

    # ------------------------------------------------------------------
    # 6. Cable Conduit, Servo 3-Wire Exit & Open Horn-Entry Verification
    # ------------------------------------------------------------------
    print("\n[6/6] Cable Conduit, MG90S 3-Wire Exits & Horn-Entry Openness Check")
    from FreeCAD import Vector

    b = P.BEND
    bp = P.BASE
    h = P.HEAD
    px0, py0 = b.cable_tunnel_x, b.cable_tunnel_y
    px90, py90 = b.cable_tunnel_y, -b.cable_tunnel_x

    open_probes = [
        # Base power notch -> electronics bay -> Servo 1 wire exit -> turntable conduit
        ("base_lower rear USB-C notch", parts["base_lower"], Vector(0.0, 56.0, bp.floor_thick + 5.0)),
        ("base_lower electronics bay (+Y)", parts["base_lower"], Vector(0.0, 36.0, 12.0)),
        ("base_lower Servo 1 flush JR archway", parts["base_lower"], Vector(0.0, 22.0, 2.85)),
        ("base_lower Servo 1 JR archway (+X)", parts["base_lower"], Vector(4.5, 24.0, 8.0)),
        ("base_lower Servo 1 wire drop slot", parts["base_lower"], Vector(0.0, 19.5, 20.5)),
        ("base_lower arcuate cable slot", parts["base_lower"], Vector(0.0, -19.0, 25.0)),
        ("base_turntable cable drop port", parts["base_turntable"], Vector(0.0, -19.0, bp.turntable_bottom_z + 2.0)),
        ("base_turntable Servo 2 3-wire exit", parts["base_turntable"], Vector(0.0, -6.5, P.KIN.z_j2 - 19.0)),
        ("base_turntable J2 conduit top", parts["base_turntable"], Vector(px0, py0, P.KIN.z_j2 + 8.0)),
        # Link 2: J2 conduit -> diagonal bridge -> Servo 3 wire exit -> J3 conduit
        ("neck_lower_lateral J2 conduit in", parts["neck_lower_lateral"], Vector(px0, py0, P.KIN.z_j2 + 18.0)),
        ("neck_lower_lateral J2->J3 chase", parts["neck_lower_lateral"], Vector(0.5 * (px0 + px90), 0.5 * (py0 + py90), P.KIN.z_j2 + 20.5)),
        ("neck_lower_lateral Servo 3 wire exit", parts["neck_lower_lateral"], Vector(-6.5, 0.0, P.KIN.z_j3 - 19.0)),
        ("neck_lower_lateral J3 conduit top", parts["neck_lower_lateral"], Vector(px90, py90, P.KIN.z_j3 + 8.0)),
        # Link 3: J3 conduit -> diagonal bridge -> Servo 4 wire exit -> J4 conduit
        ("neck_mid_pitch J3 conduit in", parts["neck_mid_pitch"], Vector(px90, py90, P.KIN.z_j3 + 18.0)),
        ("neck_mid_pitch J3->J4 chase", parts["neck_mid_pitch"], Vector(0.5 * (px0 + px90), 0.5 * (py0 + py90), P.KIN.z_j3 + 20.5)),
        ("neck_mid_pitch Servo 4 wire exit", parts["neck_mid_pitch"], Vector(0.0, -6.5, P.KIN.z_j4 - 19.0)),
        ("neck_mid_pitch J4 conduit top", parts["neck_mid_pitch"], Vector(px0, py0, P.KIN.z_j4 + 8.0)),
        # Link 4 -> Link 5: J4 conduit -> J5 rear port -> head_yaw_mount slot -> Servo 5 wire exit
        ("neck_upper_lateral J4 conduit in", parts["neck_upper_lateral"], Vector(px0, py0, P.KIN.z_j4 + 18.0)),
        ("neck_upper_lateral J4->J5 chase", parts["neck_upper_lateral"], Vector(0.5 * px0, 0.5 * (py0 + 14.0), P.KIN.z_j4 + 19.6)),
        ("neck_upper_lateral J5 +Y exit", parts["neck_upper_lateral"], Vector(0.0, 14.0, h.neck_hub_top_z - 1.0)),
        ("head_yaw_mount rear +Y wire slot", parts["head_yaw_mount"], Vector(0.0, 14.0, h.yaw_mount_flange_z0 + 1.0)),
        ("head_yaw_mount Servo 5 JR exit (c)", parts["head_yaw_mount"], Vector(22.0, 0.0, h.servo5_cradle_top_z - 3.0)),
        ("head_yaw_mount Servo 5 JR exit (+Y)", parts["head_yaw_mount"], Vector(22.0, 4.5, h.servo5_cradle_top_z - 3.0)),
        # All 5 joint horn pocket entries open (physical drop-in assembly check)
        ("J1 horn pocket entry (turntable)", parts["base_turntable"], Vector(0.0, -10.0, bp.turntable_bottom_z + 0.3)),
        ("J2 horn pocket entry (neck_low)", parts["neck_lower_lateral"], Vector(0.0, b.yoke_arm_pos_y_in + 0.4, P.KIN.z_j2 + 8.0)),
        ("J3 horn pocket entry (neck_mid)", parts["neck_mid_pitch"], Vector(b.yoke_arm_pos_y_in + 0.4, 0.0, P.KIN.z_j3 + 8.0)),
        ("J4 horn pocket entry (neck_up)", parts["neck_upper_lateral"], Vector(0.0, b.yoke_arm_pos_y_in + 0.4, P.KIN.z_j4 + 8.0)),
        ("J5 horn pocket entry (neck_up)", parts["neck_upper_lateral"], Vector(-10.0, 0.0, h.neck_hub_top_z - 0.3)),
    ]

    for label, shp, pt in open_probes:
        sealed = shp.isInside(pt, 1e-4, True)
        status = "OPEN" if not sealed else "SEALED!"
        print(f"  {label:<38} ({pt.x:6.1f},{pt.y:6.1f},{pt.z:6.1f}) : [{status}]")
        if sealed:
            failures.append(f"Conduit/exit sealed: {label} at ({pt.x:.1f}, {pt.y:.1f}, {pt.z:.1f})")

    # ------------------------------------------------------------------
    # Summary
    # ------------------------------------------------------------------
    print("\n" + "=" * 78)
    if not failures:
        print("RESULT: ALL VERIFICATION CHECKS PASSED (0 collisions, 100% valid solids)")
        print("=" * 78)
        return 0

    print(f"RESULT: FAILED ({len(failures)} issue(s) detected):")
    for idx, msg in enumerate(failures, 1):
        print(f"  {idx}. {msg}")
    print("=" * 78)
    return 1


def _invoked_as_script() -> bool:
    if __name__ == "__main__":
        return True
    target = os.path.abspath(__file__)
    return any(os.path.abspath(arg) == target for arg in sys.argv[1:])


if _invoked_as_script():
    rc = run_verification()
    sys.stdout.flush()
    sys.stderr.flush()
    if rc != 0:
        os._exit(rc)
    sys.exit(0)
