"""Parametric mechanical specifications for TIM — Articulated Desktop AI Companion.

Coordinate system (Right-Handed, millimeters):
    Origin (0, 0, 0) : Center of bottom face of base resting on desk (Z = 0)
    +Z               : Up along TIM's vertical spine
    -Y               : Forward (direction AMOLED face looks at neutral pose)
    +X               : Robot's Left (viewer's right when facing TIM's -Y front)

Joint axes at neutral pose [0, 0, 0, 0, 0]:
    Joint 1 (Base Yaw)           : +Z axis, ±45° mechanical stops
    Joint 2 (Lower Neck Lateral) : +Y axis, ±30° mechanical stops
    Joint 3 (Neck Pitch)         : +X axis, ±30° mechanical stops
    Joint 4 (Upper Neck Lateral) : +Y axis, ±30° mechanical stops
    Joint 5 (Head Yaw)           : +Z axis, ±55° mechanical stops

NOTE: Dimensions marked UNVERIFIED_NOMINAL are sourced from vendor datasheets
and should be confirmed with calipers on physical hardware before final printing.
"""

from dataclasses import dataclass
from typing import Dict, List, Tuple


# ---------------------------------------------------------------------------
# Manufacturing clearances & structural rules (FDM 0.4 mm nozzle)
# ---------------------------------------------------------------------------
CLEARANCE_FIT: float = 0.25       # Standard sliding / bearing radial clearance (Ø6.50 running bore)
CLEARANCE_TIGHT: float = 0.15     # Snug / press-anchor radial clearance (Ø6.30 verified on Bambu print)
CLEARANCE_MOVING: float = 0.50    # Axial / radial gap between adjacent moving links
CLEARANCE_POCKET: float = 0.35    # MG90S body & PCB pocket clearance (1-dot verified on Bambu print)
CLEARANCE_HORN: float = 0.20      # MG90S horn pocket clearance (1-dot zero-backlash verified on Bambu print)
WALL: float = 2.4                 # Nominal structural FDM wall thickness (>= 2.0 mm)

# Display mounting orientation
HEAD_LANDSCAPE: bool = True

# Default neutral kinematic pose [yaw_base, lat_low, pitch, lat_up, yaw_head] (deg)
DEFAULT_POSE_DEG: List[float] = [0.0, 0.0, 0.0, 0.0, 0.0]

# High-resolution tessellation settings for Blender STL export
STL_LINEAR_DEFLECTION: float = 0.10
STL_ANGULAR_DEFLECTION: float = 0.20


@dataclass(frozen=True)
class MG90SParams:
    """TowerPro MG90S Micro Servo blueprint envelope.

    Blueprint correspondence:
        A = flange_span          = 32.5 mm
        B = body_len             = 22.8 mm
        C = total_height + shaft = 24.9 + 3.5 = 28.4 mm
        D = body_width           = 12.4 mm
        E = hole_spacing         = 27.5 mm (NOTE: TowerPro table lists 32.1 mm which
            reflects outer open-slot tip span and would fall off a 32.5 mm flange;
            standard MG90S M2 mounting hole centers are 27.5 mm — verify on fit test!)
        F = flange_z_from_bottom = 18.5 mm
    """

    body_len: float = 22.8            # Blueprint B: along X_local
    body_width: float = 12.4          # Blueprint D: along Y_local
    rect_height: float = 22.3         # Bottom to top of rect case (gearhead boss = 2.6 mm)
    total_height: float = 24.9        # Bottom to top of main gearhead boss (C - shaft_ext)
    flange_z_from_bottom: float = 18.5  # Blueprint F: bottom of mounting ears (18.5..21.0)
    flange_thick: float = 2.5
    flange_span: float = 32.5         # Blueprint A: tip-to-tip of mounting ears
    hole_spacing: float = 27.5        # Standard M2 centers (see Blueprint E note above)
    hole_dia: float = 2.0
    shaft_offset_from_center: float = 5.4  # +X_local from body center
    gear_boss_dia: float = 11.8       # Primary gearhead boss
    sec_boss_dia: float = 5.0         # Secondary gear boss
    sec_boss_offset: float = -6.0     # From shaft center along X_local
    sec_boss_drop: float = 0.8        # Step below main gearhead top
    shaft_dia: float = 4.8            # Splined metal output shaft
    shaft_ext: float = 3.5            # Height above gearhead top (total C = 28.4 mm)
    horn_hub_dia: float = 7.0
    horn_hub_height: float = 3.0      # Sits at z_local = +0.5..+3.5 above gearhead
    horn_arm_len: float = 16.0        # Shaft center to arm tip center
    horn_arm_thick: float = 2.0       # Sits at z_local = +1.5..+3.5 above gearhead
    horn_arm_root_w: float = 5.6
    horn_arm_tip_w: float = 3.6


@dataclass(frozen=True)
class LilyGoParams:
    """LilyGO T-Display-S3 AMOLED 1.91\" (RM67162) envelope (UNVERIFIED_NOMINAL)."""

    # Max envelope covering both V1.0 (~60 mm) and V2.0 (~55 mm) revisions
    pcb_len: float = 60.0             # UNVERIFIED_NOMINAL: landscape X
    pcb_height: float = 25.5          # UNVERIFIED_NOMINAL: landscape Z
    pcb_thick: float = 10.0           # UNVERIFIED_NOMINAL: PCB + components stack (Y)
    glass_len: float = 51.32          # UNVERIFIED_NOMINAL
    glass_height: float = 22.4        # UNVERIFIED_NOMINAL
    glass_thick: float = 1.5          # UNVERIFIED_NOMINAL
    active_len: float = 44.22         # UNVERIFIED_NOMINAL
    active_height: float = 19.8       # UNVERIFIED_NOMINAL
    active_proud_thick: float = 0.25  # Slightly proud shader surface in front of glass
    usbc_width: float = 9.0           # UNVERIFIED_NOMINAL: USB-C receptacle width
    usbc_height: float = 3.5          # UNVERIFIED_NOMINAL: USB-C receptacle height
    usbc_protrusion: float = 1.8      # UNVERIFIED_NOMINAL: protrudes on -X end


@dataclass(frozen=True)
class BaseParams:
    """Wide, low-profile self-stabilizing puck base + supported thrust turntable (Joint 1).

    Ø120 mm bottom diameter (+40% tipping lever arm over Ø86 mm) keeps TIM stable
    across full ±25° leans and bows with zero extra ballast weights, while opening
    a generous annular electronics bay accessible from above when turntable lifts off.
    """

    outer_dia_bottom: float = 120.0
    outer_dia_top: float = 112.0
    height: float = 32.5              # Low-profile sculpted outer shroud rim height
    floor_thick: float = 2.6          # Solid desk-contact base floor
    wall_thick: float = 3.5           # Outer base wall thickness
    servo1_bottom_z: float = 3.1      # 0.5 mm above base floor -> z_j1 = 3.1 + 24.9 = 28.0 mm
    # Servo 1 gearhead top sits at 28.0; flange at Z = 21.6..24.1; horn at Z = 29.5..31.5
    bearing_shelf_z: float = 28.5     # Concentric thrust bearing deck in base_lower
    bearing_race_z: float = 29.0      # Raised raceway top (0.5 mm step)
    bearing_r_inner: float = 26.0
    bearing_r_outer: float = 40.5
    shroud_r_inner: float = 45.0      # Recessed turntable bay inside sculpted Ø112 top rim
    turntable_bottom_z: float = 29.4  # 0.4 mm axial clearance above bearing_race_z
    turntable_top_z: float = 34.5     # Top deck of base_turntable
    turntable_r: float = 40.8         # Main skirt radius inside shroud
    turntable_lip_r: float = 47.0     # Dust-shield overhang above 32.5 mm shroud rim
    stop_angle_deg: float = 45.0      # ±45° mechanical stops
    stop_tab_half_deg: float = 6.0    # Angular half-width of rotating stop tab
    rear_cable_notch_w: float = 14.0  # Rear (+Y) USB-C 5V breakout / power cable notch width
    rear_cable_notch_h: float = 10.0  # Rear (+Y) cable notch height


@dataclass(frozen=True)
class BendingJointParams:
    """Reusable supported single-axis bending joint parameters (Joints 2, 3, 4).

    Canonical local joint frame:
        Pivot center = (0, 0, 0)
        Rotation axis = +Y  (driven servo horn on +Y, opposing pivot pin on -Y)
        Bending plane = XZ  (up = +Z, swing = ±X)
    Rotated -90° around Z for Pitch Joint 3 (rotation axis becomes +X).
    """

    servo_gear_y: float = 14.0        # Gearhead top face along +Y
    # Derived servo Y bounds: bottom = -14.5, flange = +5.0..+7.5, horn = +16.0..+18.0
    housing_y_min: float = -17.8      # Opposing wall outer face (-Y)
    housing_y_max: float = 13.4       # Servo-side housing face (clears yoke at +14.6)
    housing_arc_r: float = 15.0       # Concentric top semicircle radius around pivot
    yoke_arch_r: float = 15.8         # Concentric yoke bridge inner radius (0.8 mm gap)
    yoke_arm_neg_y_in: float = -18.4  # 0.6 mm axial gap from housing_y_min
    yoke_arm_neg_y_out: float = -22.4 # 4.0 mm thick opposing yoke arm
    yoke_arm_pos_y_in: float = 14.6   # 0.6 mm axial gap from gearhead top
    yoke_arm_pos_y_out: float = 22.0  # 7.4 mm thick horn-side arm (3.6 mm behind horn)
    yoke_ear_r: float = 13.0          # Circular ear radius around pivot
    neck_fairing_r: float = 22.5      # Organic rounded outer neck fairing radius (Ø45 mm)
    # Opposing coaxial mechanical pivot pin
    pivot_pin_dia: float = 6.0        # Structural pin shaft diameter
    pivot_pin_head_dia: float = 9.0   # Flush counterbored retaining head
    pivot_pin_head_thick: float = 1.1
    pivot_pin_y_in: float = -15.2     # Anchored 2.6 mm into lower housing wall
    pivot_pin_y_out: float = -22.3    # Flush inside yoke outer face (-22.4)
    # Mechanical stops (±30° travel)
    stop_angle_deg: float = 30.0
    stop_lug_half_deg: float = 7.0    # Stationary stop tooth angular half-width
    stop_r_inner: float = 14.2
    stop_r_outer: float = 17.8
    stop_slot_r_outer: float = 18.4   # 0.6 mm radial clearance over stop tooth
    stop_y_min: float = -13.0
    stop_y_max: float = -8.0
    # Internal cable passage (widened to Ø8.5 mm for 2x22AWG power + signal harness + slack)
    cable_tunnel_dia: float = 8.5
    cable_tunnel_x: float = -8.65     # Keeps >= 2.1 mm solid wall inside R=15.0 housing arc
    cable_tunnel_y: float = -2.5


@dataclass(frozen=True)
class HeadParams:
    """Head yaw collar (Joint 5, inverted Servo 5 inside head) + head shell + LilyGO cradle."""

    # Joint 5 (Head Yaw) — Inverted TowerPro MG90S inside head behind head_cradle
    # Output shaft points DOWN (-Z) at Z_J5 = 162.6; horn sits at Z = 159.1..161.1 inside neck_upper_lateral
    # Servo 5 flange sits at Z = 166.5..169.0; top of Servo 5 case sits at Z = 187.5 inside head cavity
    collar_outer_r: float = 25.2      # Upper neck collar outer radius (houses ±55° stop shelf)
    neck_hub_r: float = 20.5          # Central hub housing recessed Servo 5 horn pocket (wall >= 2.35 mm)
    neck_hub_top_z: float = 162.0     # Flat annular thrust bearing deck on neck_upper_lateral
    bearing_shelf_z: float = 158.5    # Outer stop-lug shelf Z on neck_upper_lateral
    stop_angle_deg: float = 55.0      # ±55° head yaw mechanical stops
    stop_tab_half_deg: float = 6.0
    yaw_mount_bottom_z: float = 162.5 # 0.5 mm axial clearance over neck_hub_top_z
    yaw_mount_skirt_top_z: float = 163.5  # Outer collar rim top (0.5 mm reveal below head_shell)
    yaw_mount_neck_r: float = 18.2    # Passes cleanly through head_shell R=18.5 bottom socket
    yaw_mount_flange_z0: float = 167.4  # Interior bolting flange (0.4 mm above head_shell inner floor 167.0)
    yaw_mount_flange_z1: float = 169.4  # 2.0 mm thick interior bolting ring
    yaw_mount_flange_r: float = 22.8  # Clears head_shell inner bottom fillet (Y = ±23.5 at Z=167.4)
    servo5_cradle_top_z: float = 182.0  # Side retention walls rising around inverted Servo 5 inside head
    # Head shell exterior (friendly rounded capsule/visor)
    shell_width: float = 80.0         # X: ±40.0 (fits cradle rails cleanly inside rounded corners)
    shell_depth: float = 56.0         # Y: ±28.0
    shell_height: float = 48.0        # Z: 164.0..212.0 -> total robot height = 212.0 mm
    shell_bottom_z: float = 164.0     # Crisp 0.5 mm reveal above yaw collar rim
    shell_wall: float = 3.0
    shell_side_fillet_r: float = 11.0 # Smooth rounded front/side corners
    shell_edge_fillet_r: float = 6.0  # Smooth top/bottom perimeter fillet (flat bottom ±22 mm)
    # Front visor & AMOLED window
    display_center_z: float = 188.5   # Aesthetically centered on front visor face
    visor_recess_w: float = 60.0
    visor_recess_h: float = 28.0
    visor_recess_depth: float = 2.0
    visor_recess_r: float = 5.0
    window_w: float = 46.0            # Exposes full 44.22 x 19.8 mm active AMOLED
    window_h: float = 21.5
    window_r: float = 2.0
    # Rear removable cover
    back_opening_w: float = 56.0
    back_opening_h: float = 30.0
    back_opening_r: float = 6.0
    back_cover_thick: float = 2.6
    # USB-C port access slot on -X side
    usbc_slot_h: float = 7.5
    usbc_slot_d: float = 12.0


@dataclass(frozen=True)
class KinematicParams:
    """Exact spine joint Z heights and axes at neutral pose."""

    z_j1: float = 28.0                # Joint 1 (Base Yaw) shaft reference Z (low-profile base)
    z_j2: float = 56.0                # Joint 2 (Lower Neck Lateral, axis +Y)
    z_j3: float = 95.5                # Joint 3 (Neck Pitch, axis +X, +39.5 mm)
    z_j4: float = 135.0               # Joint 4 (Upper Neck Lateral, axis +Y, +39.5 mm)
    z_j5: float = 162.6               # Joint 5 (Head Yaw, axis +Z; inverted Servo 5 gearhead Z)

    def joints(self) -> List[Dict]:
        return [
            {
                "index": 1,
                "name": "base_yaw",
                "pivot": [0.0, 0.0, self.z_j1],
                "axis": [0.0, 0.0, 1.0],
                "limits_deg": [-BASE.stop_angle_deg, BASE.stop_angle_deg],
            },
            {
                "index": 2,
                "name": "lower_neck_lateral",
                "pivot": [0.0, 0.0, self.z_j2],
                "axis": [0.0, 1.0, 0.0],
                "limits_deg": [-BEND.stop_angle_deg, BEND.stop_angle_deg],
            },
            {
                "index": 3,
                "name": "neck_pitch",
                "pivot": [0.0, 0.0, self.z_j3],
                "axis": [1.0, 0.0, 0.0],
                "limits_deg": [-BEND.stop_angle_deg, BEND.stop_angle_deg],
            },
            {
                "index": 4,
                "name": "upper_neck_lateral",
                "pivot": [0.0, 0.0, self.z_j4],
                "axis": [0.0, 1.0, 0.0],
                "limits_deg": [-BEND.stop_angle_deg, BEND.stop_angle_deg],
            },
            {
                "index": 5,
                "name": "head_yaw",
                "pivot": [0.0, 0.0, self.z_j5],
                "axis": [0.0, 0.0, 1.0],
                "limits_deg": [-HEAD.stop_angle_deg, HEAD.stop_angle_deg],
            },
        ]


# Singleton parameter instances
MG90S = MG90SParams()
LILYGO = LilyGoParams()
BASE = BaseParams()
BEND = BendingJointParams()
HEAD = HeadParams()
KIN = KinematicParams()

# Exploded-view Z offsets (mm) for Blender exploded diagram rendering
EXPLODED_Z_OFFSETS: Dict[str, float] = {
    "base_lower": 0.0,
    "servo_1_ref": 18.0,
    "base_turntable": 42.0,
    "servo_2_ref": 62.0,
    "pivot_pin_2": 62.0,
    "neck_lower_lateral": 88.0,
    "servo_3_ref": 108.0,
    "pivot_pin_3": 108.0,
    "neck_mid_pitch": 134.0,
    "servo_4_ref": 154.0,
    "pivot_pin_4": 154.0,
    "neck_upper_lateral": 180.0,
    "head_yaw_mount": 212.0,
    "servo_5_ref": 244.0,
    "head_shell": 272.0,
    "head_cradle": 272.0,
    "lilygo_pcb_ref": 272.0,
    "amoled_glass_ref": 272.0,
    "head_back_cover": 272.0,
    "pivot_pins": 108.0,
}

# Optional extra exploded Y offsets (mm) so head internals fan out cleanly rearward
EXPLODED_Y_OFFSETS: Dict[str, float] = {
    "amoled_glass_ref": -24.0,
    "head_shell": 0.0,
    "servo_5_ref": 0.0,
    "lilygo_pcb_ref": 26.0,
    "head_cradle": 50.0,
    "head_back_cover": 76.0,
}

# Expected total height check bounds
TARGET_HEIGHT_MIN: float = 200.0
TARGET_HEIGHT_MAX: float = 250.0
