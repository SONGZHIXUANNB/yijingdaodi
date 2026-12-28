#!/usr/bin/env python3
"""
blender_presets.py — Runs INSIDE Blender 5.x (`blender --background --python blender_presets.py -- ...`).

Renders commercial-grade, AgX filmic, transparent-RGBA (or seamless studio-ground) 3D optical sequences
designed specifically for CineFlow v2.1 continuous-take conceptual films.

Hardware-adaptive:
- Automatically detects NVIDIA OptiX / CUDA, AMD HIP, or Intel oneAPI for Cycles GPU raytracing;
  falls back cleanly to CPU + OpenImageDenoise (or EEVEE GPU raster/raytracing) on integrated graphics.
- Uses CineFlow-identical easing math so Blender camera momentum matches `engine/cineflow.js` seamlessly.

Built-in presets (zero user assets required; `monolith_stage` & `portal_corridor` also accept `--asset`):
  1. prism_refract      — Precision optical crystal prism + glowing core + ceramic rings, continuous camera push & axial twist
  2. monolith_stage     — Beveled industrial ceramic/anodized-metal monolith; optionally mounts user image/screenshot with glass coat,
                          rotating cleanly to exact 0-deg frontal lock at end for seamless HTML DOM handoff
  3. portal_corridor    — Architectural luminous optical portals along Z-axis for true 10x-100x continuous-take spatial dive
  4. kinetic_sculpture  — Staggered damped ceramic/metal/glass precision modules converging into a unified hero form
"""
import argparse
import importlib.util
import json
import math
import os
import pathlib
import sys

import bpy
from mathutils import Euler, Vector


# ── Shared CineFlow Easing Math (Matches engine/cineflow.js) ─────────────────────────────────
def clamp(v, lo=0.0, hi=1.0):
    return lo if v < lo else (hi if v > hi else v)


def lerp(a, b, u):
    return a + (b - a) * u


def curve_smooth(u):
    c = clamp(u)
    return c * c * (3.0 - 2.0 * c)


def curve_cinema_inout(u):
    c = clamp(u)
    return 4.0 * c * c * c if c < 0.5 else 1.0 - ((-2.0 * c + 2.0) ** 3) / 2.0


def curve_snap(u):
    c = clamp(u)
    if c <= 0.0:
        return 0.0
    if c >= 1.0:
        return 1.0
    return (1.0 - (2.0 ** (-10.0 * c))) / (1.0 - (2.0 ** -10.0))


def spring_val(tau, zeta=0.62, omega=18.0):
    if tau <= 0.0:
        return 0.0
    if zeta < 1.0:
        wd = omega * math.sqrt(1.0 - zeta * zeta)
        env = math.exp(-zeta * omega * tau)
        return 1.0 - env * (math.cos(wd * tau) + (zeta * omega / wd) * math.sin(wd * tau))
    return 1.0 - math.exp(-omega * tau) * (1.0 + omega * tau)


def hex_to_linear_rgba(hex_str, alpha=1.0):
    s = hex_str.strip().lstrip("#")
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    r, g, b = [int(s[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]

    def to_lin(c):
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    return (to_lin(r), to_lin(g), to_lin(b), alpha)


def load_palette(palettes_path, palette_name):
    data = json.loads(pathlib.Path(palettes_path).read_text(encoding="utf-8"))
    pal = data["palettes"].get(palette_name) or data["palettes"]["studio-ceramic"]
    return pal["color"]


# ── Hardware-Adaptive Render Engine Setup ────────────────────────────────────────────────────
def configure_hardware_and_render(scene, engine_choice, quality, width, height, fps, frames, transparent, out_pattern):
    # Detect best Cycles GPU backend automatically (future-proof for RTX OptiX/CUDA upgrades)
    gpu_backend = None
    gpu_devices = []
    cycles_addon = bpy.context.preferences.addons.get("cycles")
    if cycles_addon:
        cprefs = cycles_addon.preferences
        for backend in ("OPTIX", "CUDA", "HIP", "ONEAPI", "METAL"):
            try:
                cprefs.compute_device_type = backend
                cprefs.get_devices()
                usable = [d for d in cprefs.devices if d.type != "CPU"]
                if usable:
                    gpu_backend = backend
                    gpu_devices = usable
                    for d in cprefs.devices:
                        d.use = (d.type != "CPU")
                    break
            except Exception:
                pass
        if not gpu_backend:
            try:
                cprefs.compute_device_type = "NONE"
            except Exception:
                pass

    # Pick render engine
    if engine_choice == "auto":
        # If RTX/CUDA/HIP GPU is present, use Cycles GPU for studio/master and EEVEE for draft;
        # on integrated GPU, use EEVEE for fast multi-frame animation sequences.
        if gpu_backend and quality in ("studio", "master"):
            chosen_engine = "CYCLES"
        else:
            chosen_engine = "BLENDER_EEVEE"
    elif engine_choice.lower() == "cycles":
        chosen_engine = "CYCLES"
    else:
        chosen_engine = "BLENDER_EEVEE"

    # Guard against Blender 4.2 vs 5.x EEVEE enum name
    avail_engines = [e.identifier for e in scene.render.bl_rna.properties["engine"].enum_items]
    if chosen_engine == "BLENDER_EEVEE" and "BLENDER_EEVEE" not in avail_engines and "BLENDER_EEVEE_NEXT" in avail_engines:
        chosen_engine = "BLENDER_EEVEE_NEXT"

    scene.render.engine = chosen_engine
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.fps = fps
    scene.frame_start = 1
    scene.frame_end = frames
    scene.frame_step = 1
    scene.render.film_transparent = transparent
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA" if transparent else "RGB"
    scene.render.image_settings.compression = 15
    scene.render.filepath = out_pattern

    # Filmic AgX Color Management (true cinema highlight rolloff)
    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        try:
            scene.view_settings.view_transform = "Filmic"
        except Exception:
            pass
    scene.view_settings.exposure = 0.15

    # Motion blur (180-deg cinema shutter for studio/master)
    scene.render.use_motion_blur = (quality in ("studio", "master"))
    scene.render.motion_blur_shutter = 0.50

    if chosen_engine == "CYCLES":
        scene.cycles.device = "GPU" if gpu_backend else "CPU"
        samples_map = {"draft": 16, "studio": 48 if gpu_backend else 24, "master": 128 if gpu_backend else 48}
        scene.cycles.samples = samples_map.get(quality, 32)
        scene.cycles.use_adaptive_sampling = True
        scene.cycles.adaptive_threshold = 0.02
        scene.cycles.use_denoising = True
        if gpu_backend == "OPTIX":
            try:
                scene.cycles.denoiser = "OPTIX"
            except Exception:
                scene.cycles.denoiser = "OPENIMAGEDENOISE"
        else:
            try:
                scene.cycles.denoiser = "OPENIMAGEDENOISE"
            except Exception:
                pass
        scene.cycles.max_bounces = 8
        scene.cycles.transmission_bounces = 8
        scene.cycles.glossy_bounces = 4
    else:
        eevee_samples = {"draft": 8, "studio": 24, "master": 48}
        if hasattr(scene.eevee, "taa_render_samples"):
            scene.eevee.taa_render_samples = eevee_samples.get(quality, 16)
        if hasattr(scene.eevee, "use_raytracing"):
            scene.eevee.use_raytracing = (quality in ("studio", "master"))

    return {
        "engine": chosen_engine,
        "gpu_backend": gpu_backend or "CPU/iGPU",
        "gpu_devices": [d.name for d in gpu_devices],
        "motion_blur": bool(scene.render.use_motion_blur),
    }


# ── Clean Scene & Studio Optical Lighting Helpers ────────────────────────────────────────────
def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    world = bpy.data.worlds.new("CineFlowWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.04, 0.045, 0.055, 1.0)
    bg.inputs["Strength"].default_value = 0.45
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    return scene


def add_area_light(name, loc, rot_deg, energy, size, color=(1.0, 1.0, 1.0), shape="RECTANGLE", size_y=None):
    ldata = bpy.data.lights.new(name=name, type="AREA")
    ldata.energy = energy
    ldata.color = color[:3]
    ldata.shape = shape
    ldata.size = size
    if shape == "RECTANGLE" and size_y is not None:
        ldata.size_y = size_y
    obj = bpy.data.objects.new(name=name, object_data=ldata)
    bpy.context.collection.objects.link(obj)
    obj.location = loc
    obj.rotation_euler = tuple(math.radians(a) for a in rot_deg)
    return obj


def setup_studio_lighting(pal):
    is_dark = hex_to_linear_rgba(pal["ground"])[0] < 0.2
    accent = hex_to_linear_rgba(pal["accent"])
    accent2 = hex_to_linear_rgba(pal["accent2"])
    # Soft world fill matched to palette mood
    bg = bpy.context.scene.world.node_tree.nodes.get("Background")
    if bg:
        if is_dark:
            bg.inputs["Color"].default_value = (0.025, 0.028, 0.038, 1.0)
            bg.inputs["Strength"].default_value = 0.55
        else:
            bg.inputs["Color"].default_value = (0.55, 0.53, 0.50, 1.0)
            bg.inputs["Strength"].default_value = 0.85

    # Key light (warm studio softbox)
    add_area_light("KeySoftbox", (4.2, -4.5, 4.8), (52, 0, 42), 260 if is_dark else 340, 4.5, (1.0, 0.97, 0.93), size_y=3.2)
    # Cool architectural fill
    add_area_light("CoolFill", (-5.0, -3.2, 2.5), (68, 0, -56), 110 if is_dark else 180, 5.5, (0.86, 0.92, 1.0), size_y=4.0)
    # Crisp optical rim (palette accent tint)
    add_area_light("AccentRim", (-2.2, 4.8, 3.2), (118, 0, -24), 220, 3.2, (lerp(1.0, accent[0], 0.55), lerp(1.0, accent[1], 0.55), lerp(1.0, accent[2], 0.55)), size_y=1.4)
    # Subtle counter-rim (accent2 tint)
    add_area_light("SubRim", (3.6, 4.2, -1.5), (72, 0, 140), 95, 2.8, (lerp(1.0, accent2[0], 0.45), lerp(1.0, accent2[1], 0.45), lerp(1.0, accent2[2], 0.45)), size_y=1.6)


def make_material(name, base_color, metallic=0.0, roughness=0.25, transmission=0.0, ior=1.52,
                  emission_color=None, emission_strength=0.0, coat_weight=0.0, coat_roughness=0.05):
    mat = bpy.data.materials.new(name=name)
    if not mat.node_tree:
        mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = base_color
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if "IOR" in bsdf.inputs:
        bsdf.inputs["IOR"].default_value = ior
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = coat_weight
        bsdf.inputs["Coat Roughness"].default_value = coat_roughness
    if emission_color and emission_strength > 0:
        if "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = emission_color
            bsdf.inputs["Emission Strength"].default_value = emission_strength
        elif "Emission" in bsdf.inputs:
            bsdf.inputs["Emission"].default_value = emission_color

    is_cycles = (bpy.context.scene.render.engine == "CYCLES")
    if transmission > 0.5 and not is_cycles:
        # Clean, noise-free Fresnel optical glass for EEVEE so inner luminous cores shine clearly
        out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
        if out:
            if hasattr(mat, "surface_render_method"):
                mat.surface_render_method = "BLENDED"
            transp = nt.nodes.new("ShaderNodeBsdfTransparent")
            transp.inputs["Color"].default_value = (0.94, 0.97, 1.0, 1.0)
            lw = nt.nodes.new("ShaderNodeLayerWeight")
            lw.inputs["Blend"].default_value = 0.28
            ramp = nt.nodes.new("ShaderNodeValToRGB")
            ramp.color_ramp.elements[0].position = 0.0
            ramp.color_ramp.elements[0].color = (0.14, 0.14, 0.14, 1.0)
            ramp.color_ramp.elements[1].position = 0.88
            ramp.color_ramp.elements[1].color = (0.92, 0.92, 0.92, 1.0)
            mix = nt.nodes.new("ShaderNodeMixShader")
            nt.links.new(lw.outputs["Facing"], ramp.inputs["Fac"])
            nt.links.new(ramp.outputs["Color"], mix.inputs["Fac"])
            nt.links.new(transp.outputs["BSDF"], mix.inputs[1])
            nt.links.new(bsdf.outputs["BSDF"], mix.inputs[2])
            nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    else:
        if "Transmission Weight" in bsdf.inputs:
            bsdf.inputs["Transmission Weight"].default_value = transmission
        elif "Transmission" in bsdf.inputs:
            bsdf.inputs["Transmission"].default_value = transmission
    return mat


def make_image_screen_material(name, image_path, emit_strength=0.35):
    mat = bpy.data.materials.new(name=name)
    if not mat.node_tree:
        mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(pathlib.Path(image_path).resolve()))
    tex.extension = "CLIP"
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    if "Emission Color" in bsdf.inputs:
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emit_strength
    bsdf.inputs["Roughness"].default_value = 0.08
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.85
        bsdf.inputs["Coat Roughness"].default_value = 0.04
    return mat


def add_camera(name="CineCam", lens=50.0):
    cdata = bpy.data.cameras.new(name=name)
    cdata.lens = lens
    cdata.clip_start = 0.05
    cdata.clip_end = 250.0
    cam = bpy.data.objects.new(name=name, object_data=cdata)
    bpy.context.collection.objects.link(cam)
    bpy.context.scene.camera = cam
    return cam


def aim_camera(cam, loc, target=(0.0, 0.0, 0.0), roll_deg=0.0):
    cam.location = Vector(loc)
    direction = Vector(target) - cam.location
    rot_quat = direction.to_track_quat("-Z", "Y")
    eul = rot_quat.to_euler()
    eul.rotate_axis("Z", math.radians(roll_deg))
    cam.rotation_euler = eul


def set_keyframe_linear_or_bezier(obj, data_path, frame):
    obj.keyframe_insert(data_path=data_path, frame=frame)


# ── Preset 1: prism_refract (Pure-Text Concept Optical Crystal Prism) ────────────────────────
def build_prism_refract(scene, pal, frames, asset_path=None):
    setup_studio_lighting(pal)
    accent = hex_to_linear_rgba(pal["accent"])
    accent2 = hex_to_linear_rgba(pal["accent2"])
    ink = hex_to_linear_rgba(pal["ink"])
    surface = hex_to_linear_rgba(pal["surface"])

    mat_glass = make_material("OpticalCrystal", (0.96, 0.98, 1.0, 1.0), metallic=0.0, roughness=0.04, transmission=0.92, ior=1.54, coat_weight=1.0)
    mat_core = make_material("IncandescentCore", accent, metallic=0.2, roughness=0.15, emission_color=accent, emission_strength=6.5)
    mat_ring = make_material("BrushedTitanium", (0.76, 0.78, 0.82, 1.0), metallic=0.92, roughness=0.22, coat_weight=0.3)
    mat_ceramic = make_material("StudioCeramic", surface if surface[0] > 0.25 else (0.14, 0.15, 0.19, 1.0), metallic=0.05, roughness=0.28, coat_weight=0.55)
    mat_wire = make_material("AccentPulse", accent2, metallic=0.3, roughness=0.2, emission_color=accent2, emission_strength=3.0)

    # Outer precision beveled crystal prism (hexagonal optical block)
    bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=1.18, depth=2.3, location=(0, 0, 0))
    prism = bpy.context.active_object
    prism.name = "OpticalPrism"
    bev = prism.modifiers.new("Bevel", "BEVEL")
    bev.width = 0.08
    bev.segments = 4
    bpy.ops.object.shade_smooth()
    prism.data.materials.append(mat_glass)

    # Inner glowing precision core
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=0.42, location=(0, 0, 0))
    core = bpy.context.active_object
    core.name = "LuminousCore"
    bpy.ops.object.shade_smooth()
    core.data.materials.append(mat_core)

    # Twin counter-rotating optical gimbal rings
    bpy.ops.mesh.primitive_torus_add(major_radius=1.78, minor_radius=0.032, major_segments=96, minor_segments=24)
    ring1 = bpy.context.active_object
    ring1.name = "GimbalRingOuter"
    bpy.ops.object.shade_smooth()
    ring1.data.materials.append(mat_ring)

    bpy.ops.mesh.primitive_torus_add(major_radius=1.45, minor_radius=0.022, major_segments=96, minor_segments=20)
    ring2 = bpy.context.active_object
    ring2.name = "GimbalRingInner"
    bpy.ops.object.shade_smooth()
    ring2.data.materials.append(mat_wire)

    # Floating calibration shards (subtle spatial depth markers)
    shards = []
    for idx in range(6):
        ang = idx * (math.pi * 2.0 / 6.0)
        bpy.ops.mesh.primitive_cube_add(size=0.22, location=(math.cos(ang) * 2.25, math.sin(ang) * 2.25, (idx % 2 - 0.5) * 0.9))
        sh = bpy.context.active_object
        sh.scale = (1.6, 0.25, 0.25)
        b = sh.modifiers.new("Bevel", "BEVEL")
        b.width = 0.025
        b.segments = 3
        sh.data.materials.append(mat_ceramic)
        shards.append((sh, ang))

    cam = add_camera("CineCam", lens=55.0)
    cam.data.dof.use_dof = True
    cam.data.dof.focus_object = core
    cam.data.dof.aperture_fstop = 4.0

    # Animate continuous silky motion aligned to CineFlow easing
    for f in range(1, frames + 1):
        u = (f - 1) / max(1, frames - 1)
        e = curve_cinema_inout(u)
        # Continuous orbital push-in + gentle axial lift with generous optical margins
        angle = lerp(-0.55, 0.95, u) + 0.18 * math.sin(u * math.pi)
        dist = lerp(8.2, 5.4, e)
        cam_z = lerp(-0.45, 0.35, curve_smooth(u))
        aim_camera(cam, (math.sin(angle) * dist, -math.cos(angle) * dist, cam_z), (0.0, 0.0, 0.0), roll_deg=lerp(-4.0, 2.5, e))
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_euler", frame=f)

        prism.rotation_euler = (lerp(0.28, 0.72, u), lerp(-0.22, 0.45, e), lerp(0.0, math.pi * 1.15, e))
        prism.keyframe_insert("rotation_euler", frame=f)

        pulse = 1.0 + 0.12 * math.sin(u * math.pi * 2.0)
        core.scale = (pulse, pulse, pulse)
        core.keyframe_insert("scale", frame=f)

        ring1.rotation_euler = (math.radians(65) + u * 1.4, u * 0.9, u * 2.2)
        ring1.keyframe_insert("rotation_euler", frame=f)
        ring2.rotation_euler = (math.radians(-48) - u * 1.8, u * 1.3, -u * 2.6)
        ring2.keyframe_insert("rotation_euler", frame=f)

        for idx, (sh, ang) in enumerate(shards):
            a2 = ang + u * 1.25
            r_sh = lerp(2.65, 1.95, curve_snap(u))
            sh.location = (math.cos(a2) * r_sh, math.sin(a2) * r_sh, math.sin(a2 * 2.0 + idx) * 0.65)
            sh.rotation_euler = (0.2, 0.4, a2)
            sh.keyframe_insert("location", frame=f)
            sh.keyframe_insert("rotation_euler", frame=f)


# ── Preset 2: monolith_stage (Industrial Beveled Slab + Optional User Asset Screen) ──────────
def build_monolith_stage(scene, pal, frames, asset_path=None):
    setup_studio_lighting(pal)
    accent = hex_to_linear_rgba(pal["accent"])
    surface = hex_to_linear_rgba(pal["surface"])
    ink = hex_to_linear_rgba(pal["ink"])
    is_dark = hex_to_linear_rgba(pal["ground"])[0] < 0.2

    body_col = (0.12, 0.13, 0.16, 1.0) if is_dark else (0.88, 0.87, 0.85, 1.0)
    mat_body = make_material("AnodizedMonolith", body_col, metallic=0.82 if is_dark else 0.35, roughness=0.24, coat_weight=0.45)
    mat_trim = make_material("AccentEdge", accent, metallic=0.4, roughness=0.18, emission_color=accent, emission_strength=2.2)
    mat_glass_face = make_material("GlassFront", (0.04, 0.045, 0.055, 1.0), metallic=0.1, roughness=0.06, coat_weight=1.0)

    # Precision 16:10 industrial monolith chassis
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0))
    slab = bpy.context.active_object
    slab.name = "MonolithChassis"
    slab.scale = (3.2, 0.16, 2.0)
    bpy.ops.object.transform_apply(scale=True)
    bev = slab.modifiers.new("Bevel", "BEVEL")
    bev.width = 0.055
    bev.segments = 5
    bpy.ops.object.shade_smooth()
    slab.data.materials.append(mat_body)

    # Glowing perimeter hairline
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, -0.02, 0))
    trim = bpy.context.active_object
    trim.name = "PerimeterTrim"
    trim.scale = (3.24, 0.03, 2.04)
    bpy.ops.object.transform_apply(scale=True)
    b2 = trim.modifiers.new("Bevel", "BEVEL")
    b2.width = 0.012
    b2.segments = 2
    trim.data.materials.append(mat_trim)
    trim.parent = slab

    # Front screen plane (mounts user's photo/screenshot if supplied, otherwise subtle glass optical face)
    bpy.ops.mesh.primitive_plane_add(size=1.0, location=(0, -0.086, 0), rotation=(math.radians(90), 0, 0))
    screen = bpy.context.active_object
    screen.name = "HeroDisplayFace"
    screen.scale = (2.94, 1.76, 1.0)
    bpy.ops.object.transform_apply(scale=True)
    if asset_path and os.path.exists(asset_path):
        screen.data.materials.append(make_image_screen_material("UserAssetDisplay", asset_path, emit_strength=0.55))
    else:
        screen.data.materials.append(mat_glass_face)
    screen.parent = slab

    cam = add_camera("CineCam", lens=62.0)

    # Rotate from dramatic 48-deg 3D hero oblique -> EXACT 0-deg frontal lock at end (u >= 0.86)
    # so HTML 2D layer can hand off with ZERO geometric seam!
    for f in range(1, frames + 1):
        u = (f - 1) / max(1, frames - 1)
        lock_u = clamp(u / 0.86, 0.0, 1.0)
        e = curve_cinema_inout(lock_u)

        yaw = lerp(math.radians(-46), 0.0, e)
        pitch = lerp(math.radians(16), 0.0, e)
        slab.rotation_euler = (pitch, 0.0, yaw)
        slab.location = (0.0, 0.0, lerp(-0.28, 0.0, e))
        slab.keyframe_insert("rotation_euler", frame=f)
        slab.keyframe_insert("location", frame=f)

        cam_y = lerp(-5.8, -4.15, curve_cinema_inout(u))
        cam_x = lerp(1.15, 0.0, e)
        cam_z = lerp(0.55, 0.0, e)
        aim_camera(cam, (cam_x, cam_y, cam_z), (0.0, 0.0, 0.0), roll_deg=lerp(-3.5, 0.0, e))
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_euler", frame=f)


# ── Preset 3: portal_corridor (Infinite Architectural Optical Portals Z-Dive) ────────────────
def build_portal_corridor(scene, pal, frames, asset_path=None):
    setup_studio_lighting(pal)
    accent = hex_to_linear_rgba(pal["accent"])
    accent2 = hex_to_linear_rgba(pal["accent2"])
    surface = hex_to_linear_rgba(pal["surface"])
    is_dark = hex_to_linear_rgba(pal["ground"])[0] < 0.2

    frame_col = (0.14, 0.16, 0.21, 1.0) if is_dark else (0.91, 0.90, 0.88, 1.0)
    mat_frame = make_material("PortalFrame", frame_col, metallic=0.65 if is_dark else 0.15, roughness=0.22, coat_weight=0.5)
    mat_glow1 = make_material("PortalGlow1", accent, emission_color=accent, emission_strength=5.5)
    mat_glow2 = make_material("PortalGlow2", accent2, emission_color=accent2, emission_strength=4.5)

    # Build 9 sequential optical portals spaced along +Y axis
    portals = []
    num_portals = 9
    spacing = 2.6
    for i in range(num_portals):
        y_pos = i * spacing
        w = 3.8
        h = 2.25
        thick = 0.14
        parent = bpy.data.objects.new(f"Portal_{i}", None)
        bpy.context.collection.objects.link(parent)
        parent.location = (0, y_pos, 0)
        parent.rotation_euler = (0, math.radians((i - 4) * 3.5), 0)

        # 4 frame bars forming clean hollow rectangle
        bars = [
            ((0, 0, h * 0.5), (w + thick, thick, thick)),
            ((0, 0, -h * 0.5), (w + thick, thick, thick)),
            ((-w * 0.5, 0, 0), (thick, thick, h)),
            ((w * 0.5, 0, 0), (thick, thick, h)),
        ]
        for b_idx, (loc, sc) in enumerate(bars):
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc)
            bar = bpy.context.active_object
            bar.scale = sc
            bpy.ops.object.transform_apply(scale=True)
            bv = bar.modifiers.new("Bevel", "BEVEL")
            bv.width = 0.018
            bv.segments = 2
            bar.data.materials.append(mat_frame)
            bar.parent = parent

        # Thin inner luminous filament strip on alternating portals
        if i % 2 == 1:
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, -0.075, h * 0.5 - 0.06))
            strip = bpy.context.active_object
            strip.scale = (w * 0.85, 0.02, 0.022)
            bpy.ops.object.transform_apply(scale=True)
            strip.data.materials.append(mat_glow1 if i % 4 == 1 else mat_glow2)
            strip.parent = parent

        portals.append(parent)

    # Optional hero user image floating at the corridor climax
    if asset_path and os.path.exists(asset_path):
        bpy.ops.mesh.primitive_plane_add(size=1.0, location=(0, (num_portals - 1) * spacing + 1.8, 0), rotation=(math.radians(90), 0, 0))
        hero_pl = bpy.context.active_object
        hero_pl.scale = (3.4, 2.0, 1.0)
        bpy.ops.object.transform_apply(scale=True)
        hero_pl.data.materials.append(make_image_screen_material("CorridorHeroAsset", asset_path, emit_strength=0.7))

    cam = add_camera("CineCam", lens=36.0)
    cam.data.dof.use_dof = True
    cam.data.dof.focus_distance = 5.2
    cam.data.dof.aperture_fstop = 3.2

    # Continuous-momentum flight straight through the portals (accelerating dive, smooth landing)
    y_start = -4.2
    y_end = (num_portals - 2.6) * spacing
    for f in range(1, frames + 1):
        u = (f - 1) / max(1, frames - 1)
        # Hybrid linear + cinema curve so camera never stalls mid-flight
        travel = lerp(u, curve_cinema_inout(u), 0.55)
        cy = lerp(y_start, y_end, travel)
        cx = math.sin(u * math.pi * 1.5) * 0.22 * (1.0 - u)
        cz = math.cos(u * math.pi) * 0.12 * (1.0 - u)
        roll = math.sin(u * math.pi) * 6.5
        aim_camera(cam, (cx, cy, cz), (0.0, cy + 6.0, 0.0), roll_deg=roll)
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_euler", frame=f)


# ── Preset 4: kinetic_sculpture (Staggered Damped Ceramic/Metal Convergence) ─────────────────
def build_kinetic_sculpture(scene, pal, frames, asset_path=None):
    setup_studio_lighting(pal)
    accent = hex_to_linear_rgba(pal["accent"])
    accent2 = hex_to_linear_rgba(pal["accent2"])
    surface = hex_to_linear_rgba(pal["surface"])
    is_dark = hex_to_linear_rgba(pal["ground"])[0] < 0.2

    mat_cer = make_material("SculptCeramic", surface if not is_dark else (0.16, 0.18, 0.23, 1.0), metallic=0.08, roughness=0.24, coat_weight=0.6)
    mat_met = make_material("SculptMetal", (0.78, 0.80, 0.84, 1.0), metallic=0.94, roughness=0.18)
    mat_gls = make_material("SculptGlass", (0.95, 0.98, 1.0, 1.0), metallic=0.0, roughness=0.05, transmission=0.9, ior=1.5)
    mat_acc = make_material("SculptAccent", accent, metallic=0.25, roughness=0.2, emission_color=accent, emission_strength=3.8)
    mats = [mat_cer, mat_met, mat_gls, mat_acc]

    # 12 precision architectural blocks scattered radially -> converging with staggered spring damping
    specs = []
    for i in range(12):
        row = i // 4 - 1
        col = (i % 4) - 1.5
        target_loc = Vector((col * 0.62, ((i % 3) - 1) * 0.32, row * 0.62))
        ang = i * 0.72 + 0.4
        start_loc = Vector((math.cos(ang) * 3.8, math.sin(ang) * 2.4 - 0.6, ((i % 5) - 2) * 1.15))
        bpy.ops.mesh.primitive_cube_add(size=0.52, location=start_loc)
        obj = bpy.context.active_object
        obj.name = f"Module_{i:02d}"
        if i % 3 == 0:
            obj.scale = (1.1, 0.5, 1.1)
        elif i % 3 == 1:
            obj.scale = (0.55, 1.15, 0.95)
        else:
            obj.scale = (0.92, 0.92, 0.48)
        bpy.ops.object.transform_apply(scale=True)
        bv = obj.modifiers.new("Bevel", "BEVEL")
        bv.width = 0.04
        bv.segments = 4
        bpy.ops.object.shade_smooth()
        obj.data.materials.append(mats[i % len(mats)])
        specs.append({
            "obj": obj,
            "start": start_loc,
            "target": target_loc,
            "delay": (i % 6) * 0.045,
            "omega": 13.5 + (i % 4) * 2.4,
            "rot0": Euler((ang * 0.7, -ang * 0.5, ang), "XYZ"),
        })

    cam = add_camera("CineCam", lens=58.0)

    for f in range(1, frames + 1):
        u = (f - 1) / max(1, frames - 1)
        t_sec = u * 2.4
        for sp in specs:
            k = spring_val(t_sec - sp["delay"], zeta=0.58, omega=sp["omega"])
            obj = sp["obj"]
            obj.location = sp["start"].lerp(sp["target"], k)
            obj.rotation_euler = (
                lerp(sp["rot0"].x, 0.0, k),
                lerp(sp["rot0"].y, 0.0, k),
                lerp(sp["rot0"].z, 0.0, k),
            )
            obj.keyframe_insert("location", frame=f)
            obj.keyframe_insert("rotation_euler", frame=f)

        ang_c = lerp(-0.52, 0.18, curve_cinema_inout(u))
        dist = lerp(7.2, 5.1, curve_cinema_inout(u))
        aim_camera(cam, (math.sin(ang_c) * dist, -math.cos(ang_c) * dist, lerp(1.1, 0.22, u)), (0.0, 0.0, 0.0))
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_euler", frame=f)


# ── Preset 5: hero_3d_type (True 3D Beveled Metallic/Glass Hero Word or Number) ──────────────
def _resolve_blender_font(text_str):
    has_cjk = any("\u4e00" <= ch <= "\u9fff" for ch in text_str)
    skill_fonts = pathlib.Path(__file__).resolve().parent.parent / "fonts"
    cands = []
    if has_cjk:
        cands.extend([
            r"C:\Windows\Fonts\NotoSansSC-VF.ttf",
            r"C:\Windows\Fonts\Dengb.ttf",
            r"C:\Windows\Fonts\msyhbd.ttc",
            r"C:\Windows\Fonts\simhei.ttf",
        ])
    else:
        cands.extend([
            str(skill_fonts / "SpaceGrotesk-VF.ttf"),
            str(skill_fonts / "PlusJakartaSans-VF.ttf"),
            str(skill_fonts / "DMSerifDisplay-Regular.ttf"),
            r"C:\Windows\Fonts\arialbd.ttf",
        ])
    for p in cands:
        if os.path.exists(p):
            try:
                return bpy.data.fonts.load(p)
            except Exception:
                pass
    return None


def build_hero_3d_type(scene, pal, frames, asset_path=None, hero_text="01"):
    setup_studio_lighting(pal)
    accent = hex_to_linear_rgba(pal["accent"])
    accent2 = hex_to_linear_rgba(pal["accent2"])
    is_dark = hex_to_linear_rgba(pal["ground"])[0] < 0.2

    text_val = (hero_text or "01").strip()
    mat_metal = make_material(
        "TypeTitanium",
        (0.86, 0.88, 0.92, 1.0) if is_dark else (0.14, 0.15, 0.19, 1.0),
        metallic=0.92, roughness=0.18, coat_weight=0.65,
    )
    mat_rim = make_material("TypeAccentRing", accent, metallic=0.35, roughness=0.2, emission_color=accent, emission_strength=4.5)
    mat_glass = make_material("TypeGlassLens", (0.95, 0.98, 1.0, 1.0), metallic=0.0, roughness=0.05, transmission=0.9, ior=1.52, coat_weight=1.0)

    bpy.ops.object.text_add(location=(0, 0, 0), rotation=(math.radians(90), 0, 0))
    txt = bpy.context.active_object
    txt.name = "Hero3DType"
    txt.data.body = text_val
    txt.data.align_x = "CENTER"
    txt.data.align_y = "CENTER"
    txt.data.extrude = 0.22
    txt.data.bevel_depth = 0.032
    txt.data.bevel_resolution = 4
    txt.data.size = 1.85 if len(text_val) <= 4 else max(0.85, 6.2 / max(1, len(text_val)))
    fnt = _resolve_blender_font(text_val)
    if fnt:
        txt.data.font = fnt
    txt.data.materials.append(mat_metal)

    # Subtle optical halo bar behind 3D typography
    bpy.ops.mesh.primitive_torus_add(major_radius=2.15, minor_radius=0.024, major_segments=96, minor_segments=20, location=(0, 0.55, 0), rotation=(math.radians(90), 0, 0))
    halo = bpy.context.active_object
    halo.name = "TypeHalo"
    bpy.ops.object.shade_smooth()
    halo.data.materials.append(mat_rim)

    # Floating curved optical glass accent lens sweeping across typography
    bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=0.95, depth=0.08, location=(-0.8, -0.55, 0.15), rotation=(math.radians(90), 0, 0))
    lens = bpy.context.active_object
    lens.name = "OpticalLens"
    bpy.ops.object.shade_smooth()
    lens.data.materials.append(mat_glass)

    cam = add_camera("CineCam", lens=56.0)

    # Dramatic macro oblique flyby -> crisp centered 0-deg frontal settle for seamless 2D DOM handoff
    for f in range(1, frames + 1):
        u = (f - 1) / max(1, frames - 1)
        lock_u = clamp(u / 0.85, 0.0, 1.0)
        e = curve_cinema_inout(lock_u)

        ang = lerp(-0.62, 0.0, e)
        dist = lerp(4.2, 6.4, e)
        cz = lerp(-0.45, 0.0, e)
        aim_camera(cam, (math.sin(ang) * dist, -math.cos(ang) * dist, cz), (0.0, 0.0, 0.0), roll_deg=lerp(-4.5, 0.0, e))
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_euler", frame=f)

        lens.location = (lerp(-2.2, 2.0, curve_smooth(u)), -0.58, math.sin(u * math.pi) * 0.25)
        lens.rotation_euler = (math.radians(90), 0.0, lerp(-0.25, 0.25, u))
        lens.keyframe_insert("location", frame=f)
        lens.keyframe_insert("rotation_euler", frame=f)

        halo.rotation_euler = (math.radians(90) + math.sin(u * math.pi) * 0.18, u * 0.6, 0.0)
        halo.keyframe_insert("rotation_euler", frame=f)


# ── Preset 6: silk_ribbon (Flowing Multi-Wave Architectural Silk / Light Ribbon) ─────────────
def build_silk_ribbon(scene, pal, frames, asset_path=None, hero_text=None):
    setup_studio_lighting(pal)
    accent = hex_to_linear_rgba(pal["accent"])
    accent2 = hex_to_linear_rgba(pal["accent2"])
    surface = hex_to_linear_rgba(pal["surface"])
    is_dark = hex_to_linear_rgba(pal["ground"])[0] < 0.2

    mat_silk1 = make_material(
        "SilkPrimary",
        (0.92, 0.90, 0.86, 1.0) if not is_dark else (0.16, 0.18, 0.24, 1.0),
        metallic=0.35 if is_dark else 0.12, roughness=0.22, coat_weight=0.85, coat_roughness=0.06,
    )
    mat_silk2 = make_material(
        "SilkAccent",
        (lerp(surface[0], accent[0], 0.65), lerp(surface[1], accent[1], 0.65), lerp(surface[2], accent[2], 0.65), 1.0),
        metallic=0.55, roughness=0.20, emission_color=accent, emission_strength=0.9, coat_weight=0.8,
    )
    mat_silk3 = make_material(
        "SilkGlass",
        (0.94, 0.98, 1.0, 1.0),
        metallic=0.0, roughness=0.08, transmission=0.88, ior=1.46, coat_weight=1.0,
    )

    ribbons = []
    configs = [
        ("RibbonMain", mat_silk1, 0.0, 1.45, 0.55, 0.0),
        ("RibbonAccent", mat_silk2, 0.45, 0.82, 0.42, 1.2),
        ("RibbonVeil", mat_silk3, -0.45, 1.10, 0.48, 2.4),
    ]
    for name, mat, z_off, width, amp, phase in configs:
        bpy.ops.mesh.primitive_grid_add(x_subdivisions=48, y_subdivisions=12, size=1.0, location=(0, 0, z_off))
        ob = bpy.context.active_object
        ob.name = name
        ob.scale = (8.5, width, 1.0)
        bpy.ops.object.transform_apply(scale=True)
        sol = ob.modifiers.new("Solidify", "SOLIDIFY")
        sol.thickness = 0.025
        sub = ob.modifiers.new("Subsurf", "SUBSURF")
        sub.levels = 1
        sub.render_levels = 2
        bpy.ops.object.shade_smooth()
        ob.data.materials.append(mat)

        # Dual wave modifiers create buttery continuous traveling silk undulations
        w1 = ob.modifiers.new("WavePrimary", "WAVE")
        w1.use_x = True
        w1.use_y = False
        w1.height = amp
        w1.width = 2.4
        w1.narrowness = 1.2
        w1.speed = 0.055
        w1.time_offset = phase * 10.0

        w2 = ob.modifiers.new("WaveTwist", "WAVE")
        w2.use_x = False
        w2.use_y = True
        w2.height = amp * 0.35
        w2.width = 1.6
        w2.speed = 0.038
        w2.time_offset = phase * 16.0

        ribbons.append((ob, z_off, phase))

    cam = add_camera("CineCam", lens=48.0)
    cam.data.dof.use_dof = True
    cam.data.dof.focus_distance = 5.4
    cam.data.dof.aperture_fstop = 3.5

    for f in range(1, frames + 1):
        u = (f - 1) / max(1, frames - 1)
        e = curve_cinema_inout(u)
        cx = lerp(-1.8, 1.8, e)
        cy = lerp(-5.8, -4.4, curve_smooth(u))
        cz = lerp(1.35, -0.15, e)
        aim_camera(cam, (cx, cy, cz), (lerp(-0.4, 0.4, u), 0.0, 0.0), roll_deg=lerp(-6.0, 5.0, e))
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_euler", frame=f)
        for ob, z_off, phase in ribbons:
            ob.rotation_euler = (math.sin(u * math.pi + phase) * 0.22, math.cos(u * math.pi + phase) * 0.14, lerp(-0.18, 0.18, u))
            ob.keyframe_insert("rotation_euler", frame=f)


PRESETS = {
    "prism_refract": build_prism_refract,
    "monolith_stage": build_monolith_stage,
    "portal_corridor": build_portal_corridor,
    "kinetic_sculpture": build_kinetic_sculpture,
    "hero_3d_type": build_hero_3d_type,
    "silk_ribbon": build_silk_ribbon,
}


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = []
    ap = argparse.ArgumentParser(description="CineFlow Blender 3D Optical Preset Renderer")
    ap.add_argument("--preset", default="prism_refract")
    ap.add_argument("--custom-script", default=None, help="Optional bespoke Python scene builder defining build_scene(scene, pal, frames, asset_path)")
    ap.add_argument("--palette", default="studio-ceramic")
    ap.add_argument("--palettes-json", required=True)
    ap.add_argument("--quality", default="draft", choices=["draft", "studio", "master"])
    ap.add_argument("--engine", default="auto", choices=["auto", "eevee", "cycles"])
    ap.add_argument("--width", type=int, default=960)
    ap.add_argument("--height", type=int, default=540)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--frames", type=int, default=45)
    ap.add_argument("--transparent", action="store_true", default=False)
    ap.add_argument("--asset", default=None)
    ap.add_argument("--text", default=None, help="Hero 3D typography string for hero_3d_type preset")
    ap.add_argument("--only-frames", default=None, help="Comma-separated 1-based frame numbers for fast --lookdev mode")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--meta-out", required=True)
    return ap.parse_args(argv)


def main():
    args = parse_args()
    out_dir = pathlib.Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    pal = load_palette(args.palettes_json, args.palette)
    scene = reset_scene()

    out_pattern = str(out_dir / "####")
    hw = configure_hardware_and_render(
        scene=scene,
        engine_choice=args.engine,
        quality=args.quality,
        width=args.width,
        height=args.height,
        fps=args.fps,
        frames=args.frames,
        transparent=args.transparent,
        out_pattern=out_pattern,
    )

    if args.custom_script:
        spec = importlib.util.spec_from_file_location("custom_blender_scene", args.custom_script)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        mod.build_scene(scene, pal, args.frames, args.asset)
    else:
        if args.preset not in PRESETS:
            raise SystemExit(f"Unknown preset '{args.preset}'. Choose from: {', '.join(PRESETS)}")
        if args.preset in ("hero_3d_type", "silk_ribbon"):
            PRESETS[args.preset](scene, pal, args.frames, args.asset, hero_text=args.text or "01")
        else:
            PRESETS[args.preset](scene, pal, args.frames, args.asset)

    if args.only_frames:
        picked = sorted({max(1, min(args.frames, int(x.strip()))) for x in args.only_frames.split(",") if x.strip()})
        for fno in picked:
            scene.frame_set(fno)
            scene.render.filepath = str(out_dir / f"{fno:04d}.png")
            bpy.ops.render.render(write_still=True)
    else:
        bpy.ops.render.render(animation=True)

    frame_files = sorted([p.name for p in out_dir.glob("*.png")])
    meta = {
        "preset": args.custom_script or args.preset,
        "palette": args.palette,
        "quality": args.quality,
        "width": args.width,
        "height": args.height,
        "fps": args.fps,
        "frames": len(frame_files),
        "transparent": args.transparent,
        "asset": args.asset,
        "hardware": hw,
        "frameFiles": frame_files,
    }
    pathlib.Path(args.meta_out).write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[CINEFLOW-BLENDER] Rendered {len(frame_files)} frames via {hw['engine']} ({hw['gpu_backend']}) -> {out_dir}")


if __name__ == "__main__":
    main()
