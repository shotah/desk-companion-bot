"""TIM — Articulated Desktop AI Companion: Blender 5.3 Studio Render Pipeline.

Imports FreeCAD-exported STLs described by ``cad/out/metadata.json``, builds a
seamless cyclorama studio with 3-point lighting, assigns realistic industrial
design materials (plus a procedural glowing AMOLED companion-eye shader), and
renders three presentation views with Cycles CPU:

1. ``renders/tim_hero_3q.png``       — Neutral assembled hero 3/4 view.
2. ``renders/tim_xray_cutaway.png``  — Translucent architectural X-ray housing
                                       exposing all 5 MG90S servos, steel pivot
                                       pins, teal cradle, LilyGO PCB & AMOLED.
3. ``renders/tim_exploded.png``      — Full vertical + rear exploded assembly.

Finally resets TIM to neutral assembled pose with opaque materials, selects
``Cam_Hero``, and saves ``blender/tim_studio.blend``.

Run headless via:
    flatpak run org.blender.Blender --background --python blender/render_tim.py
"""

from __future__ import annotations

import json
import math
import os
import time
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

# ---------------------------------------------------------------------------
# Paths & Constants
# ---------------------------------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parent.parent
CAD_OUT_DIR = REPO_ROOT / "cad" / "out"
METADATA_PATH = CAD_OUT_DIR / "metadata.json"
FIT_TEST_METADATA_PATH = CAD_OUT_DIR / "fit_test_metadata.json"
DEFAULT_FACE_GIF = REPO_ROOT / "firmware" / "data" / "gifs" / "male_dark" / "neutral.gif"
BLENDER_DIR = REPO_ROOT / "blender"
RENDERS_DIR = REPO_ROOT / "renders"
BLEND_SAVE_PATH = BLENDER_DIR / "tim_studio.blend"

MM_TO_M = 0.001
EXPLODE_SCALE = 1.0  # 1.0x gives clean vertical separation without overlap

# Outer housing parts that switch to translucent X-ray ghost in Render 2
XRAY_HOUSING_PARTS = {
    "base_lower",
    "base_turntable",
    "neck_lower_lateral",
    "neck_mid_pitch",
    "neck_upper_lateral",
    "head_yaw_mount",
    "head_shell",
    "head_back_cover",
}

# Material assignment per CAD part name
PART_MATERIAL_MAP = {
    "base_lower": "Mat_PLA_CeramicWhite",
    "head_shell": "Mat_PLA_CeramicWhite",
    "head_back_cover": "Mat_PLA_CeramicWhite",
    "base_turntable": "Mat_PLA_SlateGraphite",
    "neck_mid_pitch": "Mat_PLA_SlateGraphite",
    "head_yaw_mount": "Mat_PLA_SlateGraphite",
    "neck_lower_lateral": "Mat_PLA_TitaniumGray",
    "neck_upper_lateral": "Mat_PLA_TitaniumGray",
    "head_cradle": "Mat_PLA_EngineeringTeal",
    "pivot_pins": "Mat_BrushedStainless",
    "servo_1_ref": "Mat_Servo_MagentaSmoke",
    "servo_2_ref": "Mat_Servo_MagentaSmoke",
    "servo_3_ref": "Mat_Servo_MagentaSmoke",
    "servo_4_ref": "Mat_Servo_MagentaSmoke",
    "servo_5_ref": "Mat_Servo_MagentaSmoke",
    "lilygo_pcb_ref": "Mat_PCB_DarkGreen",
    "amoled_glass_ref": "Mat_AMOLED_Glass",
}

# Material assignment per Fit Test Plate coupon
FIT_TEST_MATERIAL_MAP = {
    "fit_mg90s_pocket_block": "Mat_PLA_CeramicWhite",
    "fit_mg90s_horn_gauge": "Mat_PLA_SlateGraphite",
    "fit_pivot_pin_gauge": "Mat_PLA_TitaniumGray",
    "fit_pivot_pin_sample": "Mat_BrushedStainless",
    "fit_lilygo_rail_slice": "Mat_PLA_EngineeringTeal",
}


# ---------------------------------------------------------------------------
# Color & Node Helpers
# ---------------------------------------------------------------------------
def srgb_channel_to_linear(c: float) -> float:
    if c <= 0.04045:
        return c / 12.92
    return ((c + 0.055) / 1.055) ** 2.4


def srgb_to_linear(r: float, g: float, b: float, a: float = 1.0) -> tuple[float, float, float, float]:
    """Convert perceptual sRGB 0..1 color to Blender linear RGBA."""
    return (
        srgb_channel_to_linear(r),
        srgb_channel_to_linear(g),
        srgb_channel_to_linear(b),
        a,
    )


def hex_to_linear(hex_str: str, a: float = 1.0) -> tuple[float, float, float, float]:
    h = hex_str.lstrip("#")
    r = int(h[0:2], 16) / 255.0
    g = int(h[2:4], 16) / 255.0
    b = int(h[4:6], 16) / 255.0
    return srgb_to_linear(r, g, b, a)


def new_material(name: str) -> tuple[bpy.types.Material, bpy.types.NodeTree]:
    mat = bpy.data.materials.new(name=name)
    if mat.node_tree is None:
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    return mat, nt


def make_principled_material(
    name: str,
    base_color_linear: tuple[float, float, float, float],
    roughness: float = 0.4,
    metallic: float = 0.0,
    coat_weight: float = 0.0,
    coat_roughness: float = 0.08,
    specular_ior_level: float = 0.5,
) -> bpy.types.Material:
    mat, nt = new_material(name)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (300, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (0, 0)
    bsdf.inputs["Base Color"].default_value = base_color_linear
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Specular IOR Level"].default_value = specular_ior_level
    bsdf.inputs["Coat Weight"].default_value = coat_weight
    bsdf.inputs["Coat Roughness"].default_value = coat_roughness
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def make_xray_ghost_material(name: str = "Mat_XRay_Ghost") -> bpy.types.Material:
    """Architectural translucent ghost shader with crisp Fresnel edge contours.

    Uses Geometry->Backfacing attenuation so nested CAD shell walls never turn
    milky, keeping front-facing faces clean (~0.18-0.22 perceived ghost opacity)
    while grazing silhouette edges draw crisp cool slate-blue contours. Shadow
    rays pass freely so all 5 servos, pivot pins, cradle, and PCB stay brightly lit.
    """
    mat, nt = new_material(name)

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (980, 0)

    # Pure clean transparent pass-through
    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
    transp.location = (180, 180)
    transp.inputs["Color"].default_value = (0.97, 0.99, 1.0, 1.0)

    # Cool dark-slate architectural glass surface (no milky diffuse washout)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (180, -140)
    bsdf.inputs["Base Color"].default_value = srgb_to_linear(0.18, 0.30, 0.44)
    bsdf.inputs["Roughness"].default_value = 0.14
    bsdf.inputs["Metallic"].default_value = 0.10
    bsdf.inputs["Specular IOR Level"].default_value = 0.70
    bsdf.inputs["Coat Weight"].default_value = 0.40
    bsdf.inputs["Coat Roughness"].default_value = 0.06

    # Fresnel / Layer Weight drives crisp silhouette rim opacity
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.location = (-520, 80)
    lw.inputs["Blend"].default_value = 0.30

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.location = (-300, 80)
    ramp.color_ramp.interpolation = "EASE"
    # Facing center stays crystal clear; grazing silhouette rims snap crisp
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.06, 0.06, 0.06, 1.0)
    e_mid = ramp.color_ramp.elements.new(0.58)
    e_mid.color = (0.18, 0.18, 0.18, 1.0)
    ramp.color_ramp.elements[1].position = 0.90
    ramp.color_ramp.elements[1].color = (0.78, 0.78, 0.78, 1.0)

    # Suppress backfacing inner wall buildup so internal servos read with 100% clarity
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-520, -160)

    bf_factor = nt.nodes.new("ShaderNodeMapRange")
    bf_factor.location = (-300, -160)
    bf_factor.inputs["From Min"].default_value = 0.0
    bf_factor.inputs["From Max"].default_value = 1.0
    bf_factor.inputs["To Min"].default_value = 1.0   # Front faces: full rim profile
    bf_factor.inputs["To Max"].default_value = 0.18  # Back faces: ultra-subtle hint

    fac_mul = nt.nodes.new("ShaderNodeMath")
    fac_mul.operation = "MULTIPLY"
    fac_mul.location = (-60, 40)

    mix_camera = nt.nodes.new("ShaderNodeMixShader")
    mix_camera.location = (460, 40)

    # Shadow rays pass freely through the ghost shell so interior hardware is fully lit
    light_path = nt.nodes.new("ShaderNodeLightPath")
    light_path.location = (180, 360)

    transp_shadow = nt.nodes.new("ShaderNodeBsdfTransparent")
    transp_shadow.location = (460, 280)
    transp_shadow.inputs["Color"].default_value = (0.96, 0.97, 0.98, 1.0)

    mix_shadow = nt.nodes.new("ShaderNodeMixShader")
    mix_shadow.location = (720, 80)

    nt.links.new(lw.outputs["Facing"], ramp.inputs["Fac"])
    nt.links.new(geom.outputs["Backfacing"], bf_factor.inputs["Value"])
    nt.links.new(ramp.outputs["Color"], fac_mul.inputs[0])
    nt.links.new(bf_factor.outputs["Result"], fac_mul.inputs[1])

    nt.links.new(fac_mul.outputs["Value"], mix_camera.inputs["Fac"])
    nt.links.new(transp.outputs["BSDF"], mix_camera.inputs[1])
    nt.links.new(bsdf.outputs["BSDF"], mix_camera.inputs[2])

    nt.links.new(light_path.outputs["Is Shadow Ray"], mix_shadow.inputs["Fac"])
    nt.links.new(mix_camera.outputs["Shader"], mix_shadow.inputs[1])
    nt.links.new(transp_shadow.outputs["BSDF"], mix_shadow.inputs[2])
    nt.links.new(mix_shadow.outputs["Shader"], out.inputs["Surface"])
    return mat


def resolve_face_gif_path() -> Path:
    """Resolve TIM's AMOLED eye GIF path from TIM_FACE_GIF env var or default."""
    env_override = os.environ.get("TIM_FACE_GIF", "").strip()
    if env_override:
        p = Path(env_override)
        if not p.is_absolute():
            p = (REPO_ROOT / p).resolve()
        if not p.exists():
            raise FileNotFoundError(f"TIM_FACE_GIF not found: {p}")
        return p
    if not DEFAULT_FACE_GIF.exists():
        raise FileNotFoundError(f"Default firmware eye GIF not found: {DEFAULT_FACE_GIF}")
    return DEFAULT_FACE_GIF


def make_amoled_eyes_material(
    face_gif_path: Path,
    name: str = "Mat_AMOLED_Eyes",
) -> bpy.types.Material:
    """AMOLED display shader using TIM's real firmware eye GIF texture.

    Loads the native 536x240 firmware GIF (frame 1, wide-open eyes) into a
    ShaderNodeTexImage driving Principled BSDF Emission (strength ~2.4) over a
    deep AR-coated glossy OLED black (#010204) surface so black pixels remain
    pitch black while cyan irises, highlights, and eyebrows stay crisp and vivid.
    """
    mat, nt = new_material(name)

    img = bpy.data.images.load(str(face_gif_path), check_existing=True)
    img.colorspace_settings.name = "sRGB"

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    tex_coord.location = (-520, 40)

    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.location = (-260, 40)
    tex.image = img
    tex.extension = "CLIP"
    tex.interpolation = "Linear"
    tex.image_user.frame_duration = 1
    tex.image_user.frame_start = 1
    tex.image_user.frame_offset = 0
    tex.image_user.use_auto_refresh = True

    # Deep glossy AR-coated OLED black + vivid emissive firmware eye texture
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (80, 40)
    bsdf.inputs["Base Color"].default_value = hex_to_linear("#010204")
    bsdf.inputs["Roughness"].default_value = 0.03
    bsdf.inputs["Specular IOR Level"].default_value = 0.20
    bsdf.inputs["Coat Weight"].default_value = 0.25
    bsdf.inputs["Coat Roughness"].default_value = 0.02
    bsdf.inputs["Emission Strength"].default_value = 2.4

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (380, 40)

    nt.links.new(tex_coord.outputs["UV"], tex.inputs["Vector"])
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def create_materials() -> dict[str, bpy.types.Material]:
    mats: dict[str, bpy.types.Material] = {}

    # Satin warm ceramic-white / pearl PLA
    mats["Mat_PLA_CeramicWhite"] = make_principled_material(
        "Mat_PLA_CeramicWhite",
        base_color_linear=srgb_to_linear(0.89, 0.87, 0.83),
        roughness=0.32,
        coat_weight=0.15,
        coat_roughness=0.12,
        specular_ior_level=0.50,
    )

    # Matte cool slate-graphite PLA
    mats["Mat_PLA_SlateGraphite"] = make_principled_material(
        "Mat_PLA_SlateGraphite",
        base_color_linear=srgb_to_linear(0.20, 0.23, 0.28),
        roughness=0.42,
        coat_weight=0.04,
        specular_ior_level=0.42,
    )

    # Soft warm titanium-gray PLA
    mats["Mat_PLA_TitaniumGray"] = make_principled_material(
        "Mat_PLA_TitaniumGray",
        base_color_linear=srgb_to_linear(0.54, 0.57, 0.61),
        roughness=0.38,
        coat_weight=0.06,
        specular_ior_level=0.46,
    )

    # Satin engineering teal PLA (removable LilyGO cradle sled)
    mats["Mat_PLA_EngineeringTeal"] = make_principled_material(
        "Mat_PLA_EngineeringTeal",
        base_color_linear=srgb_to_linear(0.11, 0.46, 0.54),
        roughness=0.36,
        coat_weight=0.10,
        specular_ior_level=0.48,
    )

    # Brushed stainless steel pivot pins
    mats["Mat_BrushedStainless"] = make_principled_material(
        "Mat_BrushedStainless",
        base_color_linear=srgb_to_linear(0.80, 0.82, 0.86),
        roughness=0.20,
        metallic=0.95,
        specular_ior_level=0.60,
    )

    # MG90S Servos: rich magenta/berry-tinted dark smoke polycarbonate
    mats["Mat_Servo_MagentaSmoke"] = make_principled_material(
        "Mat_Servo_MagentaSmoke",
        base_color_linear=srgb_to_linear(0.55, 0.06, 0.30),
        roughness=0.24,
        metallic=0.06,
        coat_weight=0.40,
        coat_roughness=0.08,
        specular_ior_level=0.55,
    )

    # LilyGO PCB: matte dark slate-green solder mask
    mats["Mat_PCB_DarkGreen"] = make_principled_material(
        "Mat_PCB_DarkGreen",
        base_color_linear=srgb_to_linear(0.05, 0.16, 0.09),
        roughness=0.45,
        coat_weight=0.10,
        coat_roughness=0.18,
        specular_ior_level=0.42,
    )

    # Glossy anti-reflective deep black AMOLED glass backing
    mats["Mat_AMOLED_Glass"] = make_principled_material(
        "Mat_AMOLED_Glass",
        base_color_linear=srgb_to_linear(0.008, 0.010, 0.015),
        roughness=0.03,
        coat_weight=0.25,
        coat_roughness=0.02,
        specular_ior_level=0.22,
    )

    # Architectural ghost X-ray housing
    mats["Mat_XRay_Ghost"] = make_xray_ghost_material("Mat_XRay_Ghost")

    # Studio cyclorama backdrop: soft matte light-neutral studio gray
    mats["Mat_Studio_Cyclorama"] = make_principled_material(
        "Mat_Studio_Cyclorama",
        base_color_linear=hex_to_linear("#D6DBE3"),
        roughness=0.88,
        specular_ior_level=0.10,
    )

    return mats


# ---------------------------------------------------------------------------
# Scene & Collection Helpers
# ---------------------------------------------------------------------------
def get_or_create_collection(name: str) -> bpy.types.Collection:
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(col)
    return col


def move_object_to_collection(obj: bpy.types.Object, target_col: bpy.types.Collection) -> None:
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    target_col.objects.link(obj)


def apply_smooth_with_sharp_edges(obj: bpy.types.Object, angle_deg: float = 35.0) -> None:
    """Apply smooth shading while preserving crisp CAD creases via Edge Split."""
    mesh = obj.data
    if isinstance(mesh, bpy.types.Mesh):
        mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
        mesh.update()
    mod = obj.modifiers.new(name="EdgeSplit", type="EDGE_SPLIT")
    mod.use_edge_angle = True
    mod.split_angle = math.radians(angle_deg)
    mod.use_edge_sharp = True


def assign_material(obj: bpy.types.Object, mat: bpy.types.Material) -> None:
    if obj.data.materials:
        obj.data.materials[0] = mat
    else:
        obj.data.materials.append(mat)


def point_object_at(obj: bpy.types.Object, target: Vector) -> None:
    direction = target - obj.location
    rot_quat = direction.to_track_quat("-Z", "Y")
    obj.rotation_euler = rot_quat.to_euler()


# ---------------------------------------------------------------------------
# Geometry Builders
# ---------------------------------------------------------------------------
def import_tim_parts(
    metadata: dict,
    materials: dict[str, bpy.types.Material],
) -> dict[str, bpy.types.Object]:
    """Import all 17 FreeCAD STLs scaled mm -> m and organize into collections."""
    for col_name in ("01_Base", "02_Neck", "03_Head", "04_Hardware_Ref", "05_Studio"):
        get_or_create_collection(col_name)

    parts_objs: dict[str, bpy.types.Object] = {}
    for part_name, info in metadata["parts"].items():
        stl_path = CAD_OUT_DIR / info["stl"]
        if not stl_path.exists():
            raise FileNotFoundError(f"Missing STL: {stl_path}")

        bpy.ops.wm.stl_import(filepath=str(stl_path), global_scale=MM_TO_M)
        obj = bpy.context.active_object
        obj.name = part_name
        obj.data.name = f"{part_name}_mesh"

        # Bake the 0.001 mm->m scale into mesh vertices so locations/modifiers work in meters
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)

        apply_smooth_with_sharp_edges(obj, angle_deg=35.0)

        col = get_or_create_collection(info["group"])
        move_object_to_collection(obj, col)

        mat_name = PART_MATERIAL_MAP[part_name]
        assign_material(obj, materials[mat_name])

        parts_objs[part_name] = obj

    return parts_objs


def create_amoled_face_plane(
    metadata: dict,
    glass_obj: bpy.types.Object,
) -> bpy.types.Object:
    """Create flush emissive AMOLED eye display plane parented to amoled_glass_ref."""
    glass_bbox = metadata["parts"]["amoled_glass_ref"]["bbox"]
    z_center = 0.5 * (glass_bbox["zmin"] + glass_bbox["zmax"]) * MM_TO_M
    x_center = 0.5 * (glass_bbox["xmin"] + glass_bbox["xmax"]) * MM_TO_M
    # Place 0.15 mm proud of amoled_glass_ref front face (still ~2.95 mm inside head bezel)
    y_front = (glass_bbox["ymin"] - 0.15) * MM_TO_M

    # Exact LilyGO 1.91" AMOLED active area (44.22 x 19.8 mm = 2.233:1 matching 536x240 GIF)
    width = 44.22 * MM_TO_M
    height = 19.80 * MM_TO_M
    hw = 0.5 * width
    hh = 0.5 * height

    mesh = bpy.data.meshes.new("amoled_eyes_plane_mesh")
    bm = bmesh.new()
    # Explicit upright, un-mirrored UVs when viewed from -Y looking toward +Y:
    # (-X, bottom) -> (0,0), (+X, bottom) -> (1,0), (+X, top) -> (1,1), (-X, top) -> (0,1)
    v0 = bm.verts.new((x_center - hw, y_front, z_center - hh))
    v1 = bm.verts.new((x_center + hw, y_front, z_center - hh))
    v2 = bm.verts.new((x_center + hw, y_front, z_center + hh))
    v3 = bm.verts.new((x_center - hw, y_front, z_center + hh))
    face = bm.faces.new((v0, v1, v2, v3))  # Normal points cleanly along -Y (forward)

    uv_layer = bm.loops.layers.uv.new("UVMap")
    uvs = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    for loop, uv in zip(face.loops, uvs):
        loop[uv_layer].uv = uv

    bm.to_mesh(mesh)
    bm.free()

    plane_obj = bpy.data.objects.new("amoled_eyes_display", mesh)
    col = get_or_create_collection("04_Hardware_Ref")
    col.objects.link(plane_obj)

    face_gif_path = resolve_face_gif_path()
    print(f"[TIM Render] Loaded AMOLED eye GIF: {face_gif_path}")
    eyes_mat = make_amoled_eyes_material(face_gif_path=face_gif_path, name="Mat_AMOLED_Eyes")
    assign_material(plane_obj, eyes_mat)

    # Parent to amoled_glass_ref so exploded offsets move both together automatically
    plane_obj.parent = glass_obj
    return plane_obj


def create_studio_cyclorama(studio_col: bpy.types.Collection, mat: bpy.types.Material) -> bpy.types.Object:
    """Create a seamless 360-degree studio cyclorama bowl (floor + cove + wall).

    Radially symmetric around the Z axis so no backdrop edge can ever appear
    from any camera angle (Hero, 65-deg X-Ray, or pulled-back Exploded).
    """
    r_floor = 1.60      # Flat floor radius around TIM (well past all cameras)
    cove_radius = 0.90  # Smooth quarter-circle studio sweep
    z_top = 4.20        # Tall cylindrical studio wall
    cove_steps = 24
    radial_steps = 72

    # Profile in (radius, z) starting from center disk out to cove and up wall
    profile_rz: list[tuple[float, float]] = [(0.0, 0.0), (r_floor, 0.0)]
    for i in range(1, cove_steps + 1):
        theta = (math.pi * 0.5) * (i / cove_steps)
        r = r_floor + cove_radius * math.sin(theta)
        z = cove_radius * (1.0 - math.cos(theta))
        profile_rz.append((r, z))
    profile_rz.append((r_floor + cove_radius, z_top))

    mesh = bpy.data.meshes.new("Studio_Cyclorama_mesh")
    bm = bmesh.new()

    center_vert = bm.verts.new((0.0, 0.0, 0.0))
    rings: list[list[bmesh.types.BMVert]] = []
    for r, z in profile_rz[1:]:
        ring = []
        for s in range(radial_steps):
            ang = (2.0 * math.pi) * (s / radial_steps)
            ring.append(bm.verts.new((r * math.cos(ang), r * math.sin(ang), z)))
        rings.append(ring)

    # Center floor fan (normals pointing +Z)
    first_ring = rings[0]
    for s in range(radial_steps):
        s_next = (s + 1) % radial_steps
        bm.faces.new((center_vert, first_ring[s], first_ring[s_next]))

    # Quad strips along cove and up wall (normals pointing inward / upward)
    for idx in range(len(rings) - 1):
        r0 = rings[idx]
        r1 = rings[idx + 1]
        for s in range(radial_steps):
            s_next = (s + 1) % radial_steps
            bm.faces.new((r0[s], r1[s], r1[s_next], r0[s_next]))

    bm.to_mesh(mesh)
    bm.free()

    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    mesh.update()

    cyc_obj = bpy.data.objects.new("Studio_Cyclorama", mesh)
    studio_col.objects.link(cyc_obj)
    assign_material(cyc_obj, mat)
    return cyc_obj


def create_area_light(
    name: str,
    studio_col: bpy.types.Collection,
    location: tuple[float, float, float],
    target: tuple[float, float, float],
    energy: float,
    color_rgb: tuple[float, float, float],
    size: float,
    size_y: float | None = None,
) -> bpy.types.Object:
    light_data = bpy.data.lights.new(name=f"{name}_data", type="AREA")
    light_data.energy = energy
    light_data.color = color_rgb
    if size_y is not None:
        light_data.shape = "RECTANGLE"
        light_data.size = size
        light_data.size_y = size_y
    else:
        light_data.shape = "SQUARE"
        light_data.size = size

    light_obj = bpy.data.objects.new(name=name, object_data=light_data)
    studio_col.objects.link(light_obj)
    light_obj.location = Vector(location)
    light_obj.visible_camera = False
    point_object_at(light_obj, Vector(target))
    return light_obj


def setup_studio_lighting(studio_col: bpy.types.Collection) -> None:
    """3-point softbox studio lighting + subtle neutral studio ambient world."""
    # Warm-white Key Light (front-left) — balanced studio exposure so ceramic white pops
    create_area_light(
        name="Light_Key",
        studio_col=studio_col,
        location=(-0.45, -0.55, 0.62),
        target=(0.0, 0.0, 0.16),
        energy=13.5,
        color_rgb=(1.0, 0.96, 0.91),
        size=0.50,
        size_y=0.60,
    )

    # Cool soft Fill Light (front-right)
    create_area_light(
        name="Light_Fill",
        studio_col=studio_col,
        location=(0.55, -0.35, 0.36),
        target=(0.0, 0.0, 0.16),
        energy=4.5,
        color_rgb=(0.88, 0.94, 1.0),
        size=0.65,
        size_y=0.65,
    )

    # Crisp Rim / Hair Light (back-top)
    create_area_light(
        name="Light_Rim",
        studio_col=studio_col,
        location=(0.15, 0.55, 0.72),
        target=(0.0, 0.0, 0.18),
        energy=14.0,
        color_rgb=(0.95, 0.98, 1.0),
        size=0.55,
        size_y=0.38,
    )

    # Subtle neutral studio world so crevices stay readable without washing out form
    world = bpy.data.worlds.new("World_Studio")
    bpy.context.scene.world = world
    if world.node_tree is None:
        world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.location = (0, 0)
    bg.inputs["Color"].default_value = srgb_to_linear(0.84, 0.86, 0.90)
    bg.inputs["Strength"].default_value = 0.25
    out = nt.nodes.new("ShaderNodeOutputWorld")
    out.location = (240, 0)
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])


def create_camera(
    name: str,
    studio_col: bpy.types.Collection,
    location: tuple[float, float, float],
    target: tuple[float, float, float],
    lens_mm: float = 60.0,
) -> bpy.types.Object:
    cam_data = bpy.data.cameras.new(name=f"{name}_data")
    cam_data.lens = lens_mm
    cam_data.sensor_width = 36.0
    cam_data.clip_start = 0.01
    cam_data.clip_end = 50.0

    cam_obj = bpy.data.objects.new(name=name, object_data=cam_data)
    studio_col.objects.link(cam_obj)
    cam_obj.location = Vector(location)
    point_object_at(cam_obj, Vector(target))
    return cam_obj


def configure_render_engine(scene: bpy.types.Scene) -> None:
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 56
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.02
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 8
    scene.cycles.transparent_max_bounces = 12

    scene.render.resolution_x = 1280
    scene.render.resolution_y = 960
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"

    # AgX filmic tone mapping with balanced medium-high contrast for crisp industrial design
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = -0.18


# ---------------------------------------------------------------------------
# Render Pipeline
# ---------------------------------------------------------------------------
def set_xray_mode(
    parts_objs: dict[str, bpy.types.Object],
    materials: dict[str, bpy.types.Material],
    enabled: bool,
) -> None:
    ghost_mat = materials["Mat_XRay_Ghost"]
    for part_name in XRAY_HOUSING_PARTS:
        obj = parts_objs[part_name]
        if enabled:
            assign_material(obj, ghost_mat)
        else:
            assign_material(obj, materials[PART_MATERIAL_MAP[part_name]])


def set_exploded_pose(
    parts_objs: dict[str, bpy.types.Object],
    metadata: dict,
    scale: float,
) -> None:
    """Move all parts to ``scale * exploded_offset`` (in meters); 0.0 resets to assembled."""
    for part_name, info in metadata["parts"].items():
        obj = parts_objs[part_name]
        dx, dy, dz = info["exploded_offset"]
        obj.location = Vector((dx * MM_TO_M * scale, dy * MM_TO_M * scale, dz * MM_TO_M * scale))


def render_view(scene: bpy.types.Scene, camera: bpy.types.Object, output_path: Path) -> float:
    scene.camera = camera
    scene.render.filepath = str(output_path)
    t0 = time.perf_counter()
    bpy.ops.render.render(write_still=True)
    elapsed = time.perf_counter() - t0
    print(f"[TIM Render] Saved {output_path.name} in {elapsed:.2f}s")
    return elapsed


def render_fit_test_plate(
    scene: bpy.types.Scene,
    studio_col: bpy.types.Collection,
    materials: dict[str, bpy.types.Material],
    tim_objs: list[bpy.types.Object],
) -> float | None:
    """Render the 5-coupon hardware Fit Test Plate if metadata exists."""
    if not FIT_TEST_METADATA_PATH.exists():
        return None

    with open(FIT_TEST_METADATA_PATH, "r", encoding="utf-8") as f:
        fit_meta = json.load(f)

    # Hide TIM assembly while rendering the standalone tabletop fit-test plate
    for obj in tim_objs:
        obj.hide_render = True

    fit_col = get_or_create_collection("06_Fit_Test")
    fit_objs: list[bpy.types.Object] = []

    for part_name, info in fit_meta["parts"].items():
        stl_path = CAD_OUT_DIR / info["stl"]
        if not stl_path.exists():
            raise FileNotFoundError(f"Missing Fit Test STL: {stl_path}")

        bpy.ops.wm.stl_import(filepath=str(stl_path), global_scale=MM_TO_M)
        obj = bpy.context.active_object
        obj.name = part_name
        obj.data.name = f"{part_name}_mesh"

        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)

        apply_smooth_with_sharp_edges(obj, angle_deg=35.0)
        move_object_to_collection(obj, fit_col)

        mat_name = FIT_TEST_MATERIAL_MAP.get(part_name, "Mat_PLA_TitaniumGray")
        assign_material(obj, materials[mat_name])
        fit_objs.append(obj)

    # Compute exact plate center from metadata bboxes
    xs = [v for info in fit_meta["parts"].values() for v in (info["bbox"]["xmin"], info["bbox"]["xmax"])]
    ys = [v for info in fit_meta["parts"].values() for v in (info["bbox"]["ymin"], info["bbox"]["ymax"])]
    cx = 0.5 * (min(xs) + max(xs)) * MM_TO_M
    cy = 0.5 * (min(ys) + max(ys)) * MM_TO_M

    # Elevated ~50-deg tabletop 3/4 view from front-right so pockets, cable slots,
    # dot markers, 18.5/24.9/28.4 mm height steps, 3-slot horn gauge, pivot bores +
    # upright sample pin, and the full teal LilyGO rail clip behind the block are unobstructed
    cam_fit = create_camera(
        name="Cam_FitTest",
        studio_col=studio_col,
        location=(cx + 0.082, cy - 0.148, 0.208),
        target=(cx, cy + 0.004, 0.008),
        lens_mm=60.0,
    )

    elapsed = render_view(scene, cam_fit, RENDERS_DIR / "tim_fit_test.png")
    return elapsed


def main() -> None:
    os.makedirs(RENDERS_DIR, exist_ok=True)
    os.makedirs(BLENDER_DIR, exist_ok=True)

    with open(METADATA_PATH, "r", encoding="utf-8") as f:
        metadata = json.load(f)

    # 1. Clean startup scene
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    configure_render_engine(scene)

    # 2. Create materials & import all 17 STLs
    materials = create_materials()
    parts_objs = import_tim_parts(metadata, materials)

    # 3. Create expressive AMOLED eye plane parented to amoled_glass_ref
    eyes_plane = create_amoled_face_plane(metadata, parts_objs["amoled_glass_ref"])

    # 4. Studio cyclorama & 3-point lighting
    studio_col = get_or_create_collection("05_Studio")
    create_studio_cyclorama(studio_col, materials["Mat_Studio_Cyclorama"])
    setup_studio_lighting(studio_col)

    # 5. Saved studio cameras (adapted to metadata overall_bbox & exploded stack)
    overall_zmax = metadata["overall_bbox"]["zmax"] * MM_TO_M
    z_mid = 0.5 * overall_zmax

    # Compute exploded Z span dynamically from metadata so framing stays balanced
    exp_zmax = max(
        (info["bbox"]["zmax"] + info["exploded_offset"][2] * EXPLODE_SCALE) * MM_TO_M
        for info in metadata["parts"].values()
    )
    exp_z_mid = 0.5 * exp_zmax

    # Hero 3/4: front-left-slightly-above, 60mm lens, TIM fills ~78% of frame height
    cam_hero = create_camera(
        name="Cam_Hero",
        studio_col=studio_col,
        location=(-0.285, -0.530, z_mid + 0.110),
        target=(0.0, 0.0, z_mid),
        lens_mm=60.0,
    )

    # X-Ray cutaway: 65-deg side-front 3/4 from robot-left (+X, -Y), 60mm lens —
    # keeps glowing AMOLED eyes clearly visible while cleanly exposing inverted
    # Servo 5 tucked inside the head right behind the teal cradle & LilyGO PCB
    cam_xray = create_camera(
        name="Cam_XRay",
        studio_col=studio_col,
        location=(0.550, -0.255, z_mid + 0.075),
        target=(0.0, 0.0, z_mid),
        lens_mm=60.0,
    )

    # Exploded assembly: pulled back & slightly elevated so full vertical + rear stack fits
    cam_exploded = create_camera(
        name="Cam_Exploded",
        studio_col=studio_col,
        location=(-0.870, -0.930, exp_z_mid + 0.122),
        target=(0.0, 0.015, exp_z_mid - 0.005),
        lens_mm=55.0,
    )

    # 6. Render 1 — Hero 3/4 assembled
    set_xray_mode(parts_objs, materials, enabled=False)
    set_exploded_pose(parts_objs, metadata, scale=0.0)
    t_hero = render_view(scene, cam_hero, RENDERS_DIR / "tim_hero_3q.png")

    # 7. Render 2 — Engineering X-Ray cutaway
    set_xray_mode(parts_objs, materials, enabled=True)
    set_exploded_pose(parts_objs, metadata, scale=0.0)
    t_xray = render_view(scene, cam_xray, RENDERS_DIR / "tim_xray_cutaway.png")

    # 8. Render 3 — Exploded assembly
    set_xray_mode(parts_objs, materials, enabled=False)
    set_exploded_pose(parts_objs, metadata, scale=EXPLODE_SCALE)
    t_exploded = render_view(scene, cam_exploded, RENDERS_DIR / "tim_exploded.png")

    # 9. Reset to neutral assembled pose, opaque materials, Cam_Hero active, and save .blend
    #    (saved BEFORE fit-test pass so tim_studio.blend stays cleanly the TIM assembly only)
    set_xray_mode(parts_objs, materials, enabled=False)
    set_exploded_pose(parts_objs, metadata, scale=0.0)
    scene.camera = cam_hero

    # Keep relative texture path so tim_studio.blend stays portable across checkouts
    for img in bpy.data.images:
        if img.filepath:
            try:
                img.filepath = bpy.path.relpath(img.filepath, start=str(BLENDER_DIR))
            except ValueError:
                pass
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND_SAVE_PATH))
    print(f"[TIM Render] Saved studio blend file: {BLEND_SAVE_PATH}")

    # 10. Optional Render 4 — 5-coupon Fit Test Plate tabletop view
    #     Only re-render if missing, stale relative to fit_test_metadata.json, or forced
    fit_out = RENDERS_DIR / "tim_fit_test.png"
    force_fit = os.environ.get("TIM_RENDER_FIT_TEST", "").strip() == "1"
    skip_fit = os.environ.get("TIM_SKIP_FIT_TEST", "").strip() == "1"
    fit_stale = (
        FIT_TEST_METADATA_PATH.exists()
        and (
            not fit_out.exists()
            or FIT_TEST_METADATA_PATH.stat().st_mtime > fit_out.stat().st_mtime
        )
    )
    t_fit = None
    if not skip_fit and (force_fit or fit_stale):
        tim_render_objs = list(parts_objs.values()) + [eyes_plane]
        t_fit = render_fit_test_plate(scene, studio_col, materials, tim_render_objs)

    summary = (
        f"[TIM Render] Total render times — Hero: {t_hero:.2f}s | "
        f"X-Ray: {t_xray:.2f}s | Exploded: {t_exploded:.2f}s"
    )
    if t_fit is not None:
        summary += f" | FitTest: {t_fit:.2f}s"
    print(summary)


if __name__ == "__main__":
    main()
