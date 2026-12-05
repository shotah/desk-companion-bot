"""Fast print-ready FDM fit-test plate builder for TIM hardware verification.

Run headless via FreeCAD 1.1.4:
    flatpak run --command=freecadcmd org.freecad.FreeCAD cad/build_fit_test.py

Builds 5 zero-support calibration coupons using TIM's exact parametric builders
(params.py & build_tim.py) and exports a multi-object Bambu Studio .3mf plate:
  1. fit_mg90s_pocket_block  — Dual MG90S drop-in pockets (+0.35 & +0.20 mm) + height gauge
  2. fit_mg90s_horn_gauge    — Triple recessed MG90S horn pockets (+0.20 / +0.35 / +0.50 mm)
  3. fit_pivot_pin_gauge     — Triple Ø6.0 mm pivot bores (Ø6.30 / Ø6.50 / Ø6.70 mm) + counterbores
  4. fit_pivot_pin_sample    — Exact copy of TIM's Ø6.0 mm coaxial pivot pin (upright on Ø9 mm head)
  5. fit_lilygo_rail_slice   — 14 mm vertical U-channel slice of TIM's head_cradle (25.5 x 10.0 mm PCB)

Outputs:
  - cad/out/3mf/tim_fit_test.3mf
  - cad/out/tim_fit_test.FCStd
  - cad/out/stl/fit_test/<part_name>.stl
  - cad/out/fit_test_metadata.json
"""

import json
import os
import sys
from typing import Dict, List, Tuple

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

import FreeCAD as App
import Part
from FreeCAD import Matrix, Placement, Rotation, Vector

import build_tim as BT
import params as P


def _cut_dimple_row(
    shape: Part.Shape,
    count: int,
    cx: float,
    cy: float,
    z_top: float,
    spacing: float = 3.2,
    dia: float = 2.0,
    depth: float = 0.9,
    along: str = "X",
) -> Part.Shape:
    """Cut 1..N tactile circular dot markers on a horizontal top face at z_top."""
    for i in range(count):
        offset = (i - 0.5 * (count - 1)) * spacing
        dx = offset if along == "X" else 0.0
        dy = offset if along == "Y" else 0.0
        dot = Part.makeCylinder(
            0.5 * dia, depth + 0.5, Vector(cx + dx, cy + dy, z_top - depth), Vector(0, 0, 1)
        )
        shape = shape.cut(dot)
    return shape


def _cut_top_down_mg90s_pocket(
    block: Part.Shape,
    py: float,
    cl: float,
    x_shift: float,
    z_pocket_floor: float,
    deck_z: float,
    dots: int = 0,
) -> Part.Shape:
    """Cut a top-down MG90S drop-in pocket with 100%-flush 10.5x14 mm JR-connector archway,
    full-height 6.4x4.0 mm vertical side-wire drop-in slot, and +X/-X M2 clamp pilot holes."""
    s = P.MG90S
    # Place canonical pocket so its floor (-total_height - cl) sits at EXACTLY z_pocket_floor (ZERO rim!)
    z_gear = z_pocket_floor + s.total_height + cl
    cav = BT.make_mg90s_body_cavity_canonical(clearance=cl, open_top_z=6.0)
    cav.translate(Vector(x_shift, py, z_gear))

    wire_ch = BT.make_mg90s_side_wire_channel_canonical(
        clearance=cl,
        archway_ext=18.0,
        archway_w=10.5,
        archway_h=14.0,
        drop_slot_w=6.4,
        drop_slot_ext=4.0,
        open_top_z=6.0,
    )
    wire_ch.translate(Vector(x_shift, py, z_gear))
    block = block.cut(cav).cut(wire_ch)

    # +X_local native ear M2 pilot hole (cx + 0.5*hole_spacing = +8.35 -> x_shift + 8.35)
    hx_pos = x_shift + (-s.shaft_offset_from_center + 0.5 * s.hole_spacing)
    pilot_pos = Part.makeCylinder(
        0.9, 11.0, Vector(hx_pos, py, deck_z - 10.5), Vector(0, 0, 1)
    )
    # -X_local clamp M2 pilot hole right behind the -21.15 mm wire drop-in slot (x_local = -22.8 mm)
    # Sits cleanly in the 4.85 mm solid bridge above the 14 mm flush JR archway (Z = 17.0..21.85)
    hx_neg = x_shift - 22.8
    pilot_neg = Part.makeCylinder(
        0.9, 5.0, Vector(hx_neg, py, deck_z - 4.6), Vector(0, 0, 1)
    )
    block = block.cut(pilot_pos).cut(pilot_neg)

    if dots > 0:
        block = _cut_dimple_row(
            block, dots, cx=x_shift + 17.5, cy=py, z_top=deck_z, spacing=3.6, dia=2.2, depth=0.9, along="Y"
        )
    return block


def build_fit_mg90s_pocket_block() -> Part.Shape:
    """Dual MG90S drop-in pocket block (+0.35 mm TIM nominal & +0.20 mm snug) with
    100%-flush 10.5x14 mm JR-connector archways, full-height 6.4 mm side-wire drop-in slots,
    M2 clamp pilot holes, and integrated TowerPro height reference gauge."""
    s = P.MG90S
    z_pocket_floor = 3.0
    deck_z = z_pocket_floor + P.CLEARANCE_POCKET + s.flange_z_from_bottom  # 21.85 mm
    block_x = 50.0  # X: -25..+25; servo shifted +3.5 mm -> -22.8 clamp hole sits at X=-19.3 (4.8 mm wall!)
    block_y = 40.0
    x_shift = 3.5

    block = Part.makeBox(
        block_x, block_y, deck_z, Vector(-0.5 * block_x, -0.5 * block_y, 0.0)
    )

    # Integrated TowerPro height reference step gauge on +X edge (X = +25..+29, Y = -18..+18)
    steps = [
        (-18.0, -6.0, s.flange_z_from_bottom),          # 18.5 mm
        (-6.0, 6.0, s.total_height),                    # 24.9 mm
        (6.0, 18.0, s.total_height + s.shaft_ext),      # 28.4 mm
    ]
    for y0, y1, h_step in steps:
        step = Part.makeBox(4.0, y1 - y0, h_step, Vector(0.5 * block_x, y0, 0.0))
        block = block.fuse(step)
    block = block.removeSplitter()

    # Pocket A (Y = -9.0, +0.35 mm TIM nominal, 1 dot) & Pocket B (Y = +9.0, +0.20 mm snug, 2 dots)
    block = _cut_top_down_mg90s_pocket(block, -9.0, P.CLEARANCE_POCKET, x_shift, z_pocket_floor, deck_z, dots=1)
    block = _cut_top_down_mg90s_pocket(block, +9.0, 0.20, x_shift, z_pocket_floor, deck_z, dots=2)
    return block


def build_fit_servo_pocket_retest() -> Part.Shape:
    """Compact standalone single +0.35 mm MG90S drop-in pocket retest coupon (~8 min print).

    Tests the exact 100%-flush 10.5x14 mm JR-connector archway + full-height 6.4x4.0 mm
    side-wire drop-in slot + -22.8 mm clamp screw without reprinting the full 5-part plate.
    """
    s = P.MG90S
    z_pocket_floor = 3.0
    deck_z = z_pocket_floor + P.CLEARANCE_POCKET + s.flange_z_from_bottom  # 21.85 mm
    block_x = 50.0
    block_y = 21.0
    x_shift = 3.5

    block = Part.makeBox(
        block_x, block_y, deck_z, Vector(-0.5 * block_x, -0.5 * block_y, 0.0)
    )
    return _cut_top_down_mg90s_pocket(block, 0.0, P.CLEARANCE_POCKET, x_shift, z_pocket_floor, deck_z, dots=1)


def build_fit_mg90s_horn_gauge() -> Part.Shape:
    """Compact flat bar with 3 recessed MG90S horn pockets (+0.20, +0.35, +0.50 mm)
    and Ø3.2 mm center screw access through-holes."""
    bar_x = 68.0
    bar_y = 28.0
    bar_h = 7.0
    bar = BT.make_rounded_rect_prism(bar_x, bar_y, bar_h, 2.0, axis="Z")

    # 3 pockets spaced 21 mm apart along X; horn hub at Y = -7.0, arm pointing +Y to +9.0
    specs = [
        (-21.0, 0.20, 1),               # 1 dot = +0.20 mm
        (0.0, P.CLEARANCE_POCKET, 2),   # 2 dots = +0.35 mm (TIM nominal)
        (+21.0, 0.50, 3),               # 3 dots = +0.50 mm
    ]
    for px, cl, dots in specs:
        # Map canonical horn pocket (Z_local = pocket depth, X_local = arm direction):
        #   Z_local -> -Z (cuts downward from top face Z = bar_h)
        #   X_local -> +Y (arm points +Y)
        #   Y_local -> +X (right-handed: (+Y) x (+X) = -Z)
        m = BT.frame_matrix(
            Vector(px, -7.0, bar_h + 0.05),
            Vector(0.0, 1.0, 0.0),
            Vector(1.0, 0.0, 0.0),
            Vector(0.0, 0.0, -1.0),
        )
        pocket = BT.make_mg90s_horn_pocket_canonical(clearance=cl).transformed(m)
        bar = bar.cut(pocket)

        # Through Ø3.2 mm center horn screw access hole
        screw = Part.makeCylinder(1.6, bar_h + 2.0, Vector(px, -7.0, -1.0), Vector(0, 0, 1))
        bar = bar.cut(screw)

        # Tactile dot markers near +Y edge of bar above each pocket
        bar = _cut_dimple_row(
            bar, dots, cx=px, cy=12.0, z_top=bar_h, spacing=3.0, dia=2.0, depth=0.9, along="X"
        )

    return bar


def build_fit_pivot_pin_gauge() -> Part.Shape:
    """Compact flat bar with 3 coaxial Ø6.0 mm pivot bores (Ø6.30 / Ø6.50 / Ø6.70 mm)
    and flush Ø9.6 mm counterbores matching TIM's yoke arms."""
    bar_x = 48.0
    bar_y = 18.0
    bar_h = 10.0
    bar = BT.make_rounded_rect_prism(bar_x, bar_y, bar_h, 2.0, axis="Z")

    b = P.BEND
    specs = [
        (-15.0, b.pivot_pin_dia + 2.0 * 0.15, 1),  # Ø6.30 mm (+0.15 anchor fit, 1 dot)
        (0.0, b.pivot_pin_dia + 2.0 * 0.25, 2),    # Ø6.50 mm (+0.25 TIM running fit, 2 dots)
        (+15.0, b.pivot_pin_dia + 2.0 * 0.35, 3),  # Ø6.70 mm (+0.35 loose fit, 3 dots)
    ]
    cbore_r = 0.5 * b.pivot_pin_head_dia + 0.30  # Ø9.6 mm

    for px, bore_dia, dots in specs:
        bore = Part.makeCylinder(0.5 * bore_dia, bar_h + 2.0, Vector(px, -1.0, -1.0), Vector(0, 0, 1))
        cbore = Part.makeCylinder(cbore_r, 2.0, Vector(px, -1.0, bar_h - 1.4), Vector(0, 0, 1))
        bar = bar.cut(bore).cut(cbore)

        bar = _cut_dimple_row(
            bar, dots, cx=px, cy=6.5, z_top=bar_h, spacing=2.8, dia=1.8, depth=0.9, along="X"
        )

    return bar.removeSplitter()


def build_fit_pivot_pin_sample() -> Part.Shape:
    """Exact copy of TIM's Ø6.0 mm coaxial pivot pin standing upright on its Ø9.0 mm head at Z = 0."""
    pin = BT.build_pivot_pin(0.0, 0.0)
    # Rotate +90° around X so flat -Y head rests on Z = 0 and shaft stands straight up (+Z)
    pl = Placement(Vector(0, 0, 0), Rotation(Vector(1, 0, 0), 90.0))
    pin = pin.transformed(pl.toMatrix())
    bb = pin.BoundBox
    pin.translate(Vector(-0.5 * (bb.XMin + bb.XMax), -0.5 * (bb.YMin + bb.YMax), -bb.ZMin))
    return pin


def build_fit_lilygo_rail_slice() -> Part.Shape:
    """14 mm tall vertical U-channel cross-section slice of TIM's head_cradle
    for slip-fitting the LilyGO T-Display-S3 AMOLED height (25.5 mm) & thickness (10.0 mm)."""
    lg = P.LILYGO
    cl = P.CLEARANCE_POCKET
    wall = 2.6
    slice_h = 14.0

    # Inner U-slot matches head_cradle: width = pcb_height + 2*cl, depth = pcb_thick + cl + 0.2
    in_w = lg.pcb_height + 2.0 * cl       # 26.20 mm
    in_d = lg.pcb_thick + cl + 0.20       # 10.55 mm
    out_w = in_w + 2.0 * wall             # 31.40 mm
    out_d = in_d + wall                   # 13.15 mm

    outer = Part.makeBox(out_w, out_d, slice_h, Vector(-0.5 * out_w, -0.5 * out_d, 0.0))
    # Open on +Y side so LilyGO PCB slides cleanly into the U-channel
    slot = Part.makeBox(
        in_w, in_d + 2.0, slice_h + 2.0, Vector(-0.5 * in_w, -0.5 * out_d + wall, -1.0)
    )
    return outer.cut(slot).removeSplitter()


def build_and_export_fit_test() -> int:
    out_dir = os.path.join(_THIS_DIR, "out")
    stl_dir = os.path.join(out_dir, "stl", "fit_test")
    threemf_dir = os.path.join(out_dir, "3mf")
    os.makedirs(stl_dir, exist_ok=True)
    os.makedirs(threemf_dir, exist_ok=True)

    raw_shapes: Dict[str, Part.Shape] = {
        "fit_mg90s_pocket_block": build_fit_mg90s_pocket_block(),
        "fit_mg90s_horn_gauge": build_fit_mg90s_horn_gauge(),
        "fit_pivot_pin_gauge": build_fit_pivot_pin_gauge(),
        "fit_pivot_pin_sample": build_fit_pivot_pin_sample(),
        "fit_lilygo_rail_slice": build_fit_lilygo_rail_slice(),
    }

    # Validate every B-rep solid before tessellation & packing
    print("=" * 72)
    print("TIM FIT-TEST PLATE BUILDER & VALIDATION")
    print("=" * 72)
    raw_meshes: List[Tuple[str, object]] = []
    for name, shp in raw_shapes.items():
        if shp.isNull() or not shp.isValid() or shp.Volume <= 0.0 or len(shp.Solids) != 1:
            print(
                f"[FAIL] {name}: valid={shp.isValid()}, solids={len(shp.Solids)}, vol={shp.Volume:.2f}"
            )
            return 1
        m = BT.orient_mesh_on_z0(BT.shape_to_mesh(shp), rotations=(), center_xy=True)
        raw_meshes.append((name, m))

    # Verify all 3 horn pockets, flush JR archways (ZERO rim!), and full-height wire drop-in slots are OPEN
    horn_bar = raw_shapes["fit_mg90s_horn_gauge"]
    for px in (-21.0, 0.0, 21.0):
        for py in (-7.0, 3.0):
            if horn_bar.isInside(Vector(px, py, 6.8), 1e-4, True):
                print(f"[FAIL] fit_mg90s_horn_gauge pocket sealed at ({px}, {py}, 6.8)!")
                return 1

    pocket_blk = raw_shapes["fit_mg90s_pocket_block"]
    retest_shp = build_fit_servo_pocket_retest()
    if retest_shp.isNull() or not retest_shp.isValid() or retest_shp.Volume <= 0.0 or len(retest_shp.Solids) != 1:
        print(f"[FAIL] fit_servo_pocket_retest invalid: valid={retest_shp.isValid()}, solids={len(retest_shp.Solids)}")
        return 1

    z_floor = 3.0
    deck_z = z_floor + P.CLEARANCE_POCKET + P.MG90S.flange_z_from_bottom  # 21.85 mm
    for label, shp, y_centers in [
        ("fit_mg90s_pocket_block", pocket_blk, (-9.0, 9.0)),
        ("fit_servo_pocket_retest", retest_shp, (0.0,)),
    ]:
        for yc in y_centers:
            # 1. Flush 10.5x14 mm JR-connector archway: must be 100% OPEN at z_floor + 0.1 mm straight out -X wall
            for px in (-12.0, -16.0, -20.0, -24.8):
                for dy in (-4.8, 0.0, 4.8):
                    pt = Vector(px, yc + dy, z_floor + 0.1)
                    if shp.isInside(pt, 1e-4, True):
                        print(f"[FAIL] {label} JR archway rim/blockage at ({pt.x:.1f}, {pt.y:.1f}, {pt.z:.2f})!")
                        return 1
            # 2. Full-height 6.4x4.0 mm vertical side-wire drop-in slot: OPEN from floor all the way to top deck
            for pz in (z_floor + 0.1, 10.0, 17.5, deck_z - 0.1):
                for dy in (-2.8, 0.0, 2.8):
                    pt = Vector(-15.8, yc + dy, pz)
                    if shp.isInside(pt, 1e-4, True):
                        print(f"[FAIL] {label} vertical wire drop-in slot blocked at ({pt.x:.1f}, {pt.y:.1f}, {pt.z:.2f})!")
                        return 1

    # Pack onto a compact zero-support plate (~130 x 75 mm target, >= 8 mm gap)
    packed_meshes, (plate_w, plate_d) = BT.pack_meshes_on_plate(
        raw_meshes, max_x=140.0, max_y=90.0, gap=8.5
    )

    # Apply the exact same XY plate placements to the B-rep shapes for FCStd & B-rep overlap check
    packed_shapes: Dict[str, Part.Shape] = {}
    part_meta: Dict[str, Dict] = {}
    total_vol_mm3 = 0.0

    for name, pm in packed_meshes:
        shp = raw_shapes[name].copy()
        sbb = shp.BoundBox
        mbb = pm.BoundBox
        # Match 90° Z rotation if the MaxRects plate packer rotated this coupon
        if abs(sbb.XLength - sbb.YLength) > 0.5 and abs(mbb.XLength - sbb.YLength) < abs(mbb.XLength - sbb.XLength):
            rmat = Placement(Vector(0, 0, 0), Rotation(Vector(0, 0, 1), 90.0)).toMatrix()
            shp = shp.transformed(rmat)
            sbb = shp.BoundBox
        # Shift B-rep solid to match packed mesh center & Z = 0
        shp.translate(
            Vector(
                0.5 * (mbb.XMin + mbb.XMax) - 0.5 * (sbb.XMin + sbb.XMax),
                0.5 * (mbb.YMin + mbb.YMax) - 0.5 * (sbb.YMin + sbb.YMax),
                -sbb.ZMin,
            )
        )
        if abs(mbb.ZMin) > 0.02:
            print(f"[FAIL] {name}: ZMin={mbb.ZMin:.4f} mm (expected 0.0)")
            return 1
        packed_shapes[name] = shp

        # Export individual STL
        stl_path = os.path.join(stl_dir, f"{name}.stl")
        pm.write(stl_path)

        vol = float(shp.Volume)
        total_vol_mm3 += vol
        part_meta[name] = {
            "valid": bool(shp.isValid()),
            "solids": len(shp.Solids),
            "volume_mm3": round(vol, 2),
            "size_mm": [
                round(float(mbb.XLength), 2),
                round(float(mbb.YLength), 2),
                round(float(mbb.ZLength), 2),
            ],
            "bbox": {
                "xmin": round(float(mbb.XMin), 3),
                "xmax": round(float(mbb.XMax), 3),
                "ymin": round(float(mbb.YMin), 3),
                "ymax": round(float(mbb.YMax), 3),
                "zmin": round(float(mbb.ZMin), 3),
                "zmax": round(float(mbb.ZMax), 3),
            },
            "stl": f"stl/fit_test/{name}.stl",
        }
        print(
            f"  {name:<26} OK  solids=1  vol={vol:>8.1f} mm^3  "
            f"size={mbb.XLength:5.1f} x {mbb.YLength:5.1f} x {mbb.ZLength:4.1f} mm  ZMin={mbb.ZMin:.3f}"
        )

    # Pairwise B-rep intersection check across all 5 packed coupons
    names = list(packed_shapes.keys())
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            c = packed_shapes[names[i]].common(packed_shapes[names[j]])
            if not c.isNull() and c.Volume > 1e-6:
                print(f"[FAIL] Coupon overlap: {names[i]} <-> {names[j]} ({c.Volume:.4f} mm^3)")
                return 1

    # Export multi-object 3MF plate for Bambu Studio
    threemf_path = os.path.join(threemf_dir, "tim_fit_test.3mf")
    BT.write_multi_object_3mf(packed_meshes, threemf_path, title="TIM — Hardware Fit Test Plate")

    # Export standalone ~8-minute single-pocket retest coupon (.3mf + .stl)
    retest_mesh = BT.orient_mesh_on_z0(BT.shape_to_mesh(retest_shp), rotations=(), center_xy=True)
    retest_bb = retest_mesh.BoundBox
    retest_stl = os.path.join(stl_dir, "fit_servo_pocket_retest.stl")
    retest_mesh.write(retest_stl)
    retest_3mf = os.path.join(threemf_dir, "tim_servo_pocket_retest.3mf")
    BT.write_multi_object_3mf(
        [("fit_servo_pocket_retest", retest_mesh)],
        retest_3mf,
        title="TIM — Standalone MG90S Wire Drop-In Pocket Retest (+0.35 mm)",
    )
    retest_vol = float(retest_shp.Volume)
    retest_pla_g = (retest_vol / 1000.0) * 1.24 * 0.45

    # Export FreeCAD .FCStd document
    doc = App.newDocument("TIM_Fit_Test")
    for name, shp in packed_shapes.items():
        feat = doc.addObject("Part::Feature", name)
        feat.Shape = shp
    doc.recompute()
    fcstd_path = os.path.join(out_dir, "tim_fit_test.FCStd")
    if os.path.exists(fcstd_path):
        os.remove(fcstd_path)
    doc.saveAs(fcstd_path)
    App.closeDocument(doc.Name)

    # Estimate PLA mass (1.24 g/cm^3 at ~45% effective print density including walls/infill)
    est_pla_grams = (total_vol_mm3 / 1000.0) * 1.24 * 0.45

    metadata = {
        "project": "TIM — Hardware Fit Test Plate",
        "units": "mm",
        "plate_3mf": "3mf/tim_fit_test.3mf",
        "retest_3mf": "3mf/tim_servo_pocket_retest.3mf",
        "fcstd": "tim_fit_test.FCStd",
        "plate_footprint_mm": [round(float(plate_w), 2), round(float(plate_d), 2)],
        "total_solid_volume_mm3": round(total_vol_mm3, 2),
        "estimated_pla_grams_45pct_eff": round(est_pla_grams, 1),
        "standalone_retest": {
            "name": "fit_servo_pocket_retest",
            "3mf": "3mf/tim_servo_pocket_retest.3mf",
            "stl": "stl/fit_test/fit_servo_pocket_retest.stl",
            "volume_mm3": round(retest_vol, 2),
            "estimated_pla_grams": round(retest_pla_g, 1),
            "size_mm": [
                round(float(retest_bb.XLength), 2),
                round(float(retest_bb.YLength), 2),
                round(float(retest_bb.ZLength), 2),
            ],
            "bbox": {
                "xmin": round(float(retest_bb.XMin), 3),
                "xmax": round(float(retest_bb.XMax), 3),
                "ymin": round(float(retest_bb.YMin), 3),
                "ymax": round(float(retest_bb.YMax), 3),
                "zmin": round(float(retest_bb.ZMin), 3),
                "zmax": round(float(retest_bb.ZMax), 3),
            },
        },
        "dot_legend": {
            "fit_mg90s_pocket_block": {
                "1_dot": "+0.35 mm clearance (TIM nominal) — 100%-flush 10.5x14 mm JR archway + full-height 6.4 mm drop-in wire slot",
                "2_dots": "+0.20 mm clearance (snug comparison) — 100%-flush 10.5x14 mm JR archway + full-height 6.4 mm drop-in wire slot",
                "height_steps_mm": [18.5, 24.9, 28.4],
            },
            "fit_servo_pocket_retest": "Standalone +0.35 mm MG90S drop-in pocket retest (~8 min print, 100%-flush JR archway + full-height side-wire slot)",
            "fit_mg90s_horn_gauge": {
                "1_dot": "+0.20 mm horn pocket clearance (TIM nominal — verified on Bambu print)",
                "2_dots": "+0.35 mm horn pocket clearance",
                "3_dots": "+0.50 mm horn pocket clearance",
            },
            "fit_pivot_pin_gauge": {
                "1_dot": "Ø6.30 mm (+0.15 mm anchor fit — verified on Bambu print)",
                "2_dots": "Ø6.50 mm (+0.25 mm TIM running fit)",
                "3_dots": "Ø6.70 mm (+0.35 mm loose fit)",
            },
            "fit_pivot_pin_sample": "Exact Ø6.0 mm TIM coaxial pivot pin (Ø9.0 mm head on Z = 0)",
            "fit_lilygo_rail_slice": "14 mm U-channel slice of head_cradle (25.5 x 10.0 mm PCB + 0.35 mm clearance)",
        },
        "parts": part_meta,
    }

    meta_path = os.path.join(out_dir, "fit_test_metadata.json")
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)

    print("-" * 72)
    print(f"  Plate Footprint : {plate_w:.1f} x {plate_d:.1f} mm (0 overlaps, all ZMin = 0.000)")
    print(f"  Total Volume    : {total_vol_mm3 / 1000.0:.2f} cm^3 (~{est_pla_grams:.1f} g PLA @ ~15-20% infill)")
    print(
        f"  Retest Coupon   : {retest_bb.XLength:.1f} x {retest_bb.YLength:.1f} x {retest_bb.ZLength:.1f} mm "
        f"({retest_vol / 1000.0:.2f} cm^3, ~{retest_pla_g:.1f} g PLA)"
    )
    print(f"  Exported 3MF    : {threemf_path}")
    print(f"  Exported Retest : {retest_3mf}")
    print(f"  Exported FCStd  : {fcstd_path}")
    print(f"  Exported Meta   : {meta_path}")
    print("RESULT: FIT-TEST PLATE & RETEST COUPON PASSED ALL CHECKS")
    print("=" * 72)
    return 0


def _invoked_as_script() -> bool:
    if __name__ == "__main__":
        return True
    target = os.path.abspath(__file__)
    return any(os.path.abspath(arg) == target for arg in sys.argv[1:])


if _invoked_as_script():
    rc = build_and_export_fit_test()
    sys.stdout.flush()
    sys.stderr.flush()
    if rc != 0:
        os._exit(rc)
    sys.exit(0)
