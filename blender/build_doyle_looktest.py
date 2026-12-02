#!/usr/bin/env python3
"""
Sir Arthur Conan Doyle (age 68, 1927) — Hero Close-Up Look-Test Builder v4 (Blender 5.2 + MPFB2).
Cinema-grade Pixar / Arcane polish:
  - Exact iris-vector camera gaze (soulful centered warm steel-blue/hazel eyes with double catchlights!)
  - Rich dark tobacco-brown Savile Row herringbone tweed jacket + crisp sharp-creased notched lapels +
    warm oatmeal-camel herringbone waistcoat + snugly tucked tartan tie + folded linen pocket square
  - Refined sloped Edwardian white shirt collar revealing chin & jaw cleanly
  - Matte-velvet Pixar SSS skin with sculpted crow's feet, nasolabial smile creases, & forehead furrows
  - Sleek silver-grey combed-back thinning hair, thick bristly salt-and-pepper brows, lush unified walrus mustache
  - LightPath camera-only rainy window backdrop (stops blue spill onto dark walnut fireplace mantel!)
  - Warm flickering golden hearth flames framed cleanly on camera-left!
"""

import os
import math
import random
import bpy
import bmesh
from mathutils import Vector, Euler, Matrix

from bl_ext.blender_org.mpfb.services.humanservice import HumanService
from bl_ext.blender_org.mpfb.services.targetservice import TargetService

PROJECT_DIR = "/Users/emil2ka/.gemini/antigravity/scratch/doyle-interview"
BLENDER_DIR = os.path.join(PROJECT_DIR, "blender")
PH_DIR = os.path.join(BLENDER_DIR, "ph_assets")
GEN_TEX_DIR = os.path.join(BLENDER_DIR, "generated_textures")
HDRI_PATH = os.path.join(PROJECT_DIR, "assets", "hdri", "fireplace_1k.hdr")
RENDER_DIR = os.path.join(BLENDER_DIR, "renders")
os.makedirs(RENDER_DIR, exist_ok=True)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def set_smooth(obj, smooth=True):
    if obj.type != "MESH" or not obj.data.polygons:
        return
    obj.data.polygons.foreach_set("use_smooth", [smooth] * len(obj.data.polygons))
    obj.data.update()


def load_image(path, colorspace="sRGB"):
    img = bpy.data.images.load(path, check_existing=True)
    try:
        img.colorspace_settings.name = colorspace
    except Exception:
        pass
    return img


def get_vg_world_stats(obj, vg_name):
    vg = obj.vertex_groups.get(vg_name)
    if not vg:
        return None
    mesh = obj.data
    idx = vg.index
    mw = obj.matrix_world
    pts = []
    for v in mesh.vertices:
        for g in v.groups:
            if g.group == idx and g.weight > 0.15:
                pts.append(mw @ v.co)
                break
    if not pts:
        return None
    c = sum(pts, Vector((0, 0, 0))) / len(pts)
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return c, mn, mx


def assign_box_uv(obj, scale=2.0):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    uv_layer = bm.loops.layers.uv.verify()
    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in f.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                u, v = co.x * scale, co.y * scale
            elif ax >= ay and ax >= az:
                u, v = co.y * scale, co.z * scale
            else:
                u, v = co.x * scale, co.z * scale
            loop[uv_layer].uv = (u, v)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()


def make_pbr_material(name, tex_dir, tint=(1, 1, 1), scale=2.5, roughness_mult=1.0,
                      normal_strength=1.0, sheen=0.0, sheen_rough=0.6, sheen_tint=None,
                      metallic=0.0, coat=0.0, coat_rough=0.25, sat_mult=1.0, val_mult=1.0,
                      diff_file="Diffuse.jpg", rough_file="Rough.jpg", nor_file="nor_gl.jpg"):
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (320, 0)
    out.location = (640, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (scale, scale, scale)
    nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])

    diff_path = os.path.join(tex_dir, diff_file)
    if os.path.exists(diff_path):
        tex_d = nt.nodes.new("ShaderNodeTexImage")
        tex_d.image = load_image(diff_path, "sRGB")
        nt.links.new(mp.outputs["Vector"], tex_d.inputs["Vector"])

        hsv = nt.nodes.new("ShaderNodeHueSaturation")
        hsv.inputs["Saturation"].default_value = sat_mult
        hsv.inputs["Value"].default_value = val_mult
        nt.links.new(tex_d.outputs["Color"], hsv.inputs["Color"])

        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.inputs[0].default_value = 1.0
        mix.inputs[7].default_value = (tint[0], tint[1], tint[2], 1.0)
        nt.links.new(hsv.outputs["Color"], mix.inputs[6])

        # Subtle Ambient Occlusion crevice shading for filmic contact depth in folds & seams
        ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
        ao.samples = 8
        ao.inputs["Distance"].default_value = 0.08
        nt.links.new(mix.outputs[2], ao.inputs["Color"])
        ao_pow = nt.nodes.new("ShaderNodeMath")
        ao_pow.operation = "POWER"
        ao_pow.inputs[1].default_value = 1.35
        nt.links.new(ao.outputs["AO"], ao_pow.inputs[0])
        mix_ao = nt.nodes.new("ShaderNodeMix")
        mix_ao.data_type = "RGBA"
        mix_ao.blend_type = "MULTIPLY"
        mix_ao.inputs[0].default_value = 0.55
        nt.links.new(mix.outputs[2], mix_ao.inputs[6])
        nt.links.new(ao_pow.outputs["Value"], mix_ao.inputs[7])
        nt.links.new(mix_ao.outputs[2], bsdf.inputs["Base Color"])
    else:
        bsdf.inputs["Base Color"].default_value = (tint[0], tint[1], tint[2], 1.0)

    rough_path = os.path.join(tex_dir, rough_file)
    if os.path.exists(rough_path):
        tex_r = nt.nodes.new("ShaderNodeTexImage")
        tex_r.image = load_image(rough_path, "Non-Color")
        nt.links.new(mp.outputs["Vector"], tex_r.inputs["Vector"])
        m_r = nt.nodes.new("ShaderNodeMath")
        m_r.operation = "MULTIPLY"
        m_r.use_clamp = True
        m_r.inputs[1].default_value = roughness_mult
        nt.links.new(tex_r.outputs["Color"], m_r.inputs[0])
        nt.links.new(m_r.outputs["Value"], bsdf.inputs["Roughness"])
    else:
        bsdf.inputs["Roughness"].default_value = min(1.0, 0.5 * roughness_mult)

    nor_path = os.path.join(tex_dir, nor_file)
    if os.path.exists(nor_path):
        tex_n = nt.nodes.new("ShaderNodeTexImage")
        tex_n.image = load_image(nor_path, "Non-Color")
        nt.links.new(mp.outputs["Vector"], tex_n.inputs["Vector"])
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.inputs["Strength"].default_value = normal_strength
        nt.links.new(tex_n.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    bsdf.inputs["Metallic"].default_value = metallic
    if "Sheen Weight" in bsdf.inputs:
        bsdf.inputs["Sheen Weight"].default_value = sheen
        bsdf.inputs["Sheen Roughness"].default_value = sheen_rough
    if sheen_tint is not None and "Sheen Tint" in bsdf.inputs:
        bsdf.inputs["Sheen Tint"].default_value = (*sheen_tint, 1.0)
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = coat
        bsdf.inputs["Coat Roughness"].default_value = coat_rough
    return mat


def parent_to_bone_world(obj, rig, bone_name):
    bone = rig.data.bones[bone_name]
    obj.parent = rig
    obj.parent_type = "BONE"
    obj.parent_bone = bone_name
    obj.matrix_parent_inverse = (rig.matrix_world @ bone.matrix_local @ Matrix.Translation((0, bone.length, 0))).inverted()
    obj.matrix_world = Matrix.Identity(4)


def aim_bone_world(rig, bone_name, target_world_dir):
    bpy.context.view_layer.update()
    pb = rig.pose.bones.get(bone_name)
    if not pb:
        return
    pb.rotation_mode = "QUATERNION"
    cur_vec = (rig.matrix_world @ pb.tail) - (rig.matrix_world @ pb.head)
    if cur_vec.length < 1e-6:
        return
    delta_world = cur_vec.normalized().rotation_difference(target_world_dir.normalized()).to_matrix()
    cur_rot = (rig.matrix_world @ pb.matrix).to_3x3().normalized()
    local_delta = (cur_rot.inverted() @ delta_world @ cur_rot).to_quaternion()
    pb.rotation_quaternion = pb.rotation_quaternion @ local_delta
    bpy.context.view_layer.update()


# ---------------------------------------------------------------------------
# 1. Sir Arthur Conan Doyle (MPFB2 + Sculpt + Velvety Pixar SSS Skin)
# ---------------------------------------------------------------------------

def build_doyle_character():
    macro = TargetService.get_default_macro_info_dict()
    macro["gender"] = 1.0
    macro["age"] = 0.85
    macro["weight"] = 0.70
    macro["muscle"] = 0.62
    macro["height"] = 0.61       # ~1.88 m standing height
    macro["proportions"] = 0.52
    macro["race"] = {"caucasian": 1.0, "asian": 0.0, "african": 0.0}

    human = HumanService.create_human(
        mask_helpers=True,
        detailed_helpers=True,
        extra_vertex_groups=True,
        feet_on_ground=True,
        scale=0.1,
        macro_detail_dict=macro,
    )
    human.name = "Doyle_Body"

    face_targets = {
        "head-rectangular": 0.48,
        "head-scale-horiz-incr": 0.28,
        "head-scale-vert-decr": 0.16,
        "head-age-incr": 0.70,
        "head-fat-incr": 0.22,
        "chin-width-incr": 0.52,
        "chin-jaw-drop-incr": 0.36,
        "chin-prominent-incr": 0.30,
        "chin-bones-incr": 0.36,
        "forehead-temple-decr": 0.14,
        "forehead-scale-vert-decr": 0.20,
        "nose-scale-horiz-incr": 0.36,
        "nose-volume-incr": 0.44,
        "nose-curve-convex": 0.30,
        "nose-point-width-incr": 0.38,
        "nose-nostrils-width-incr": 0.32,
        "nose-scale-depth-incr": 0.24,
        "nose-point-down": 0.14,
        "l-eye-scale-incr": 0.36,
        "r-eye-scale-incr": 0.36,
        "l-eye-height1-incr": 0.14,
        "r-eye-height1-incr": 0.14,
        "l-eye-height2-incr": 0.16,
        "r-eye-height2-incr": 0.16,
        "l-eye-height3-incr": 0.12,
        "r-eye-height3-incr": 0.12,
        "l-eye-bag-incr": 0.48,
        "r-eye-bag-incr": 0.48,
        "l-eye-bag-height-incr": 0.28,
        "r-eye-bag-height-incr": 0.28,
        "l-eye-eyefold-down": 0.24,
        "r-eye-eyefold-down": 0.24,
        "l-eye-corner2-down": 0.10,
        "r-eye-corner2-down": 0.10,
        "eyebrows-trans-down": 0.26,
        "l-cheek-volume-incr": 0.48,
        "r-cheek-volume-incr": 0.48,
        "l-cheek-bones-incr": 0.36,
        "r-cheek-bones-incr": 0.36,
        "mouth-laugh-lines-out": 0.88,
        "mouth-angles-up": 0.42,
        "mouth-scale-horiz-incr": 0.18,
        "mouth-lowerlip-volume-incr": 0.24,
        "measure-shoulder-dist-incr": 0.36,
        "measure-frontchest-dist-incr": 0.28,
        "stomach-tone-decr": 0.34,
    }

    loaded = 0
    for tname, weight in face_targets.items():
        path = TargetService.target_full_path(tname)
        if path and os.path.exists(path):
            try:
                TargetService.load_target(human, path, weight=weight)
                loaded += 1
            except Exception as e:
                print(f"Target warn {tname}: {e}")
    print(f"Loaded {loaded}/{len(face_targets)} facial/body morph targets.")

    TargetService.bake_targets(human)
    bpy.context.view_layer.update()

    sculpt_doyle_face_details(human)
    store_rest_pos_attribute(human)

    sub = human.modifiers.new("Subsurf", "SUBSURF")
    sub.levels = 1
    sub.render_levels = 2
    set_smooth(human, True)

    rig = HumanService.add_builtin_rig(human, "default_no_toes", import_weights=True)
    rig.name = "Doyle_Rig"

    bpy.context.view_layer.update()
    landmarks = {}
    for k in [
        "joint-head", "joint-neck", "joint-l-eye", "joint-r-eye", "helper-l-eye", "helper-r-eye",
        "helper-l-eyelashes-1", "helper-r-eyelashes-1", "lips", "joint-jaw", "ears", "scalp",
        "joint-l-shoulder", "joint-r-shoulder", "joint-pelvis",
    ]:
        st = get_vg_world_stats(human, k)
        if st:
            landmarks[k] = st

    skin_mat = create_doyle_skin_material(landmarks)
    human.data.materials.clear()
    human.data.materials.append(skin_mat)

    return human, rig, landmarks


def sculpt_doyle_face_details(human):
    mesh = human.data
    body_vg = human.vertex_groups.get("body")
    if not body_vg:
        return
    body_idx = body_vg.index

    l_eye = get_vg_world_stats(human, "joint-l-eye")[0]
    r_eye = get_vg_world_stats(human, "joint-r-eye")[0]
    lips_c = get_vg_world_stats(human, "lips")[0]
    head_c = get_vg_world_stats(human, "joint-head")[0]
    eye_z = 0.5 * (l_eye.z + r_eye.z)
    eye_y = 0.5 * (l_eye.y + r_eye.y)

    nose_tip = Vector((0.0, eye_y - 0.048, eye_z - 0.042))
    for v in mesh.vertices:
        if any(g.group == body_idx and g.weight > 0.5 for g in v.groups):
            if abs(v.co.x) < 0.015 and (lips_c.z + 0.01) < v.co.z < (eye_z - 0.01):
                if v.co.y < nose_tip.y:
                    nose_tip = v.co.copy()

    for v in mesh.vertices:
        if not any(g.group == body_idx and g.weight > 0.5 for g in v.groups):
            continue
        p = v.co
        if p.z < head_c.z - 0.14:
            continue

        # 1. Warm kindly cheek apples & defined nasolabial smile crease
        for sx in (-1.0, 1.0):
            cheek_pt = Vector((sx * 0.046, eye_y - 0.012, eye_z - 0.032))
            d = (p - cheek_pt).length
            if d < 0.040:
                w = math.cos((d / 0.040) * math.pi * 0.5) ** 2
                p.y -= 0.0058 * w
                p.x += sx * 0.0030 * w

            nl_z = (p.z - (lips_c.z - 0.010)) / 0.048
            if 0.0 < nl_z < 1.0 and p.y < eye_y + 0.005:
                expected_x = sx * (0.034 - 0.014 * nl_z)
                dx_nl = abs(p.x - expected_x)
                if dx_nl < 0.008:
                    cw = (math.cos((dx_nl / 0.008) * math.pi * 0.5) ** 2) * math.sin(nl_z * math.pi)
                    p.y += 0.0026 * cw

        # 2. Expressive noble brow ridge
        for sx in (-1.0, 1.0):
            brow_pt = Vector((sx * 0.028, eye_y - 0.022, eye_z + 0.024))
            d = (p - brow_pt).length
            if d < 0.028:
                w = math.cos((d / 0.028) * math.pi * 0.5) ** 2
                p.y -= 0.0046 * w
                p.z += 0.0014 * w

        # 3. Expressive Conan Doyle nose bulb
        dn = (p - nose_tip).length
        if dn < 0.024:
            w = math.cos((dn / 0.024) * math.pi * 0.5) ** 2
            p.y -= 0.0036 * w
            p.x *= (1.0 + 0.07 * w)

        # 4. Crisp Pixar/Arcane crow's feet laugh lines
        for sx in (-1.0, 1.0):
            oc = Vector((sx * 0.049, eye_y - 0.008, eye_z - 0.003))
            rel = p - oc
            if 0.0 < rel.x * sx < 0.028 and abs(rel.z) < 0.019 and abs(rel.y) < 0.028:
                ang = math.atan2(rel.z, rel.x * sx)
                ridge = math.sin(ang * 10.5) * math.exp(-((rel.length / 0.020) ** 2))
                p.y += 0.0017 * ridge

        # 5. Expressive horizontal forehead character furrows
        if abs(p.x) < 0.052 and (eye_z + 0.030) < p.z < (eye_z + 0.066) and p.y < eye_y - 0.002:
            fw = math.cos((p.x / 0.056) * math.pi * 0.5) ** 2
            zw = math.sin((p.z - (eye_z + 0.030)) / 0.036 * math.pi)
            ripple = math.sin((p.z - eye_z) * 340.0)
            p.y += 0.0015 * ripple * fw * max(0.0, zw)

    mesh.update()


def store_rest_pos_attribute(human):
    mesh = human.data
    attr = mesh.attributes.new(name="RestPos", type="FLOAT_VECTOR", domain="POINT")
    coords = []
    for v in mesh.vertices:
        coords.extend((v.co.x, v.co.y, v.co.z))
    attr.data.foreach_set("vector", coords)


def create_doyle_skin_material(landmarks):
    mat = bpy.data.materials.new("Doyle_Skin_Pixar")
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    out.location = (900, 0)
    bsdf.location = (580, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # Soft Pixar/Arcane SSS + matte velvety tactile finish (zero oily/plastic highlights!)
    bsdf.inputs["Subsurface Weight"].default_value = 0.26
    bsdf.inputs["Subsurface Scale"].default_value = 0.0072
    bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.28, 0.14)
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.28
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.0
    if "Sheen Weight" in bsdf.inputs:
        bsdf.inputs["Sheen Weight"].default_value = 0.20
        bsdf.inputs["Sheen Roughness"].default_value = 0.68
    if "Sheen Tint" in bsdf.inputs:
        bsdf.inputs["Sheen Tint"].default_value = (0.85, 0.65, 0.50, 1.0)

    attr_rest = nt.nodes.new("ShaderNodeAttribute")
    attr_rest.attribute_name = "RestPos"

    l_eye = landmarks["joint-l-eye"][0]
    r_eye = landmarks["joint-r-eye"][0]
    lips_c = landmarks["lips"][0]
    scalp_c = landmarks["scalp"][0]
    eye_z = 0.5 * (l_eye.z + r_eye.z)
    eye_y = 0.5 * (l_eye.y + r_eye.y)

    n_macro = nt.nodes.new("ShaderNodeTexNoise")
    n_macro.inputs["Scale"].default_value = 24.0
    n_macro.inputs["Detail"].default_value = 7.0
    n_macro.inputs["Roughness"].default_value = 0.65
    nt.links.new(attr_rest.outputs["Vector"], n_macro.inputs["Vector"])

    n_micro = nt.nodes.new("ShaderNodeTexNoise")
    n_micro.inputs["Scale"].default_value = 320.0
    n_micro.inputs["Detail"].default_value = 10.0
    n_micro.inputs["Roughness"].default_value = 0.70
    nt.links.new(attr_rest.outputs["Vector"], n_micro.inputs["Vector"])

    base_mix = nt.nodes.new("ShaderNodeMix")
    base_mix.data_type = "RGBA"
    base_mix.inputs[6].default_value = (0.35, 0.18, 0.118, 1.0)
    base_mix.inputs[7].default_value = (0.24, 0.115, 0.075, 1.0)
    ramp_m = nt.nodes.new("ShaderNodeValToRGB")
    ramp_m.color_ramp.elements[0].position = 0.25
    ramp_m.color_ramp.elements[1].position = 0.75
    nt.links.new(n_macro.outputs["Fac"], ramp_m.inputs["Fac"])
    nt.links.new(ramp_m.outputs["Color"], base_mix.inputs["Factor"])

    def add_zone_tint(prev_col_socket, center_vec, radius, tint_rgba, strength):
        vm = nt.nodes.new("ShaderNodeVectorMath")
        vm.operation = "DISTANCE"
        vm.inputs[1].default_value = (center_vec.x, center_vec.y, center_vec.z)
        nt.links.new(attr_rest.outputs["Vector"], vm.inputs[0])

        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.clamp = True
        mr.interpolation_type = "SMOOTHSTEP"
        mr.inputs["From Min"].default_value = 0.0
        mr.inputs["From Max"].default_value = radius
        mr.inputs["To Min"].default_value = strength
        mr.inputs["To Max"].default_value = 0.0
        nt.links.new(vm.outputs["Value"], mr.inputs["Value"])

        mx = nt.nodes.new("ShaderNodeMix")
        mx.data_type = "RGBA"
        mx.blend_type = "MIX"
        mx.inputs[7].default_value = tint_rgba
        nt.links.new(mr.outputs["Result"], mx.inputs["Factor"])
        nt.links.new(prev_col_socket, mx.inputs[6])
        return mx.outputs[2]

    col_out = base_mix.outputs[2]
    col_out = add_zone_tint(col_out, Vector((0.046, eye_y - 0.015, eye_z - 0.036)), 0.052, (0.36, 0.082, 0.060, 1.0), 0.50)
    col_out = add_zone_tint(col_out, Vector((-0.046, eye_y - 0.015, eye_z - 0.036)), 0.052, (0.36, 0.082, 0.060, 1.0), 0.50)
    col_out = add_zone_tint(col_out, Vector((0.0, eye_y - 0.050, eye_z - 0.040)), 0.036, (0.35, 0.080, 0.058, 1.0), 0.52)
    col_out = add_zone_tint(col_out, Vector((0.095, eye_y + 0.080, eye_z - 0.014)), 0.048, (0.35, 0.088, 0.062, 1.0), 0.38)
    col_out = add_zone_tint(col_out, Vector((-0.095, eye_y + 0.080, eye_z - 0.014)), 0.048, (0.35, 0.088, 0.062, 1.0), 0.38)
    col_out = add_zone_tint(col_out, Vector((l_eye.x, l_eye.y - 0.016, l_eye.z + 0.004)), 0.028, (0.10, 0.042, 0.030, 1.0), 0.58)
    col_out = add_zone_tint(col_out, Vector((r_eye.x, r_eye.y - 0.016, r_eye.z + 0.004)), 0.028, (0.10, 0.042, 0.030, 1.0), 0.58)
    col_out = add_zone_tint(col_out, Vector((0.0, lips_c.y - 0.010, lips_c.z - 0.004)), 0.026, (0.24, 0.072, 0.062, 1.0), 0.64)
    col_out = add_zone_tint(col_out, Vector((0.0, lips_c.y - 0.005, lips_c.z - 0.040)), 0.068, (0.16, 0.110, 0.090, 1.0), 0.30)
    col_out = add_zone_tint(col_out, Vector((0.0, scalp_c.y + 0.035, scalp_c.z + 0.005)), 0.115, (0.14, 0.135, 0.130, 1.0), 0.72)
    col_out = add_zone_tint(col_out, Vector((0.080, scalp_c.y - 0.018, scalp_c.z - 0.018)), 0.062, (0.15, 0.145, 0.140, 1.0), 0.66)
    col_out = add_zone_tint(col_out, Vector((-0.080, scalp_c.y - 0.018, scalp_c.z - 0.018)), 0.062, (0.15, 0.145, 0.140, 1.0), 0.66)

    # Pixar/Arcane warm Ambient Occlusion crease painting (deepens eyelids, crow's feet, nostrils, laugh folds, fingers!)
    ao_skin = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao_skin.samples = 16
    ao_skin.inputs["Distance"].default_value = 0.036
    ao_ramp = nt.nodes.new("ShaderNodeValToRGB")
    ao_ramp.color_ramp.elements[0].position = 0.28
    ao_ramp.color_ramp.elements[0].color = (1.0, 1.0, 1.0, 1.0)  # deep crease -> full warm shadow tint
    ao_ramp.color_ramp.elements[1].position = 0.92
    ao_ramp.color_ramp.elements[1].color = (0.0, 0.0, 0.0, 1.0)  # open skin -> no shadow tint
    nt.links.new(ao_skin.outputs["AO"], ao_ramp.inputs["Fac"])

    mix_ao_s = nt.nodes.new("ShaderNodeMix")
    mix_ao_s.data_type = "RGBA"
    mix_ao_s.blend_type = "MIX"
    mix_ao_s.inputs[7].default_value = (0.13, 0.042, 0.028, 1.0)  # warm reddish-umber Pixar cavity tone
    # Scale AO tint factor to 0.68 so crevices feel organically painted & lush
    m_aof = nt.nodes.new("ShaderNodeMath")
    m_aof.operation = "MULTIPLY"
    m_aof.inputs[1].default_value = 0.68
    nt.links.new(ao_ramp.outputs["Color"], m_aof.inputs[0])
    nt.links.new(m_aof.outputs["Value"], mix_ao_s.inputs[0])
    nt.links.new(col_out, mix_ao_s.inputs[6])

    nt.links.new(mix_ao_s.outputs[2], bsdf.inputs["Base Color"])

    mr_r = nt.nodes.new("ShaderNodeMapRange")
    mr_r.inputs["From Min"].default_value = 0.25
    mr_r.inputs["From Max"].default_value = 0.75
    mr_r.inputs["To Min"].default_value = 0.46
    mr_r.inputs["To Max"].default_value = 0.62
    nt.links.new(n_macro.outputs["Fac"], mr_r.inputs["Value"])
    nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])

    bump1 = nt.nodes.new("ShaderNodeBump")
    bump1.inputs["Strength"].default_value = 0.12
    bump1.inputs["Distance"].default_value = 0.0014
    nt.links.new(n_micro.outputs["Fac"], bump1.inputs["Height"])

    n_wrinkle = nt.nodes.new("ShaderNodeTexWave")
    n_wrinkle.wave_type = "BANDS"
    n_wrinkle.bands_direction = "Z"
    n_wrinkle.inputs["Scale"].default_value = 19.0
    n_wrinkle.inputs["Distortion"].default_value = 3.8
    n_wrinkle.inputs["Detail"].default_value = 4.0
    nt.links.new(attr_rest.outputs["Vector"], n_wrinkle.inputs["Vector"])

    bump2 = nt.nodes.new("ShaderNodeBump")
    bump2.inputs["Strength"].default_value = 0.085
    bump2.inputs["Distance"].default_value = 0.0016
    nt.links.new(n_wrinkle.outputs["Fac"], bump2.inputs["Height"])
    nt.links.new(bump1.outputs["Normal"], bump2.inputs["Normal"])
    nt.links.new(bump2.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


# ---------------------------------------------------------------------------
# 2. Soulful Two-Layer Pixar Anatomical Eyes (Exact Forward Gaze Aligned!)
# ---------------------------------------------------------------------------

def build_pixar_eyes(rig, landmarks):
    iris_img = load_image(os.path.join(GEN_TEX_DIR, "doyle_iris.png"), "sRGB")

    mat_iris = bpy.data.materials.new("Doyle_Eye_Iris")
    nt = mat_iris.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = iris_img
    tex.extension = "EXTEND"
    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.inputs["Saturation"].default_value = 1.38
    hsv.inputs["Value"].default_value = 0.65
    nt.links.new(tex.outputs["Color"], hsv.inputs["Color"])
    nt.links.new(hsv.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.22
    bsdf.inputs["Subsurface Weight"].default_value = 0.08
    bsdf.inputs["Subsurface Scale"].default_value = 0.003
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    mat_cornea = bpy.data.materials.new("Doyle_Eye_Cornea")
    nt = mat_cornea.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    # VFX/Pixar Transparent + Fresnel Glossy Cornea:
    # ZERO solid-ball refraction distortion -> 100% crystal-clear iris + razor-sharp warm/cool catchlights!
    mix_sh = nt.nodes.new("ShaderNodeMixShader")
    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
    glossy = nt.nodes.new("ShaderNodeBsdfGlossy")
    glossy.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    glossy.inputs["Roughness"].default_value = 0.012
    fres = nt.nodes.new("ShaderNodeFresnel")
    fres.inputs["IOR"].default_value = 1.38
    # Clamp glossy blend cleanly (0.04 at center -> 0.45 at grazing rim) & keep shadow rays 100% transparent
    mr_f = nt.nodes.new("ShaderNodeMapRange")
    mr_f.clamp = True
    mr_f.inputs["From Min"].default_value = 0.0
    mr_f.inputs["From Max"].default_value = 1.0
    mr_f.inputs["To Min"].default_value = 0.04
    mr_f.inputs["To Max"].default_value = 0.42
    nt.links.new(fres.outputs["Fac"], mr_f.inputs["Value"])
    nt.links.new(mr_f.outputs["Result"], mix_sh.inputs["Fac"])
    nt.links.new(transp.outputs["BSDF"], mix_sh.inputs[1])
    nt.links.new(glossy.outputs["BSDF"], mix_sh.inputs[2])

    mix_shad = nt.nodes.new("ShaderNodeMixShader")
    lp = nt.nodes.new("ShaderNodeLightPath")
    nt.links.new(lp.outputs["Is Shadow Ray"], mix_shad.inputs["Fac"])
    nt.links.new(mix_sh.outputs["Shader"], mix_shad.inputs[1])
    nt.links.new(transp.outputs["BSDF"], mix_shad.inputs[2])
    nt.links.new(mix_shad.outputs["Shader"], out.inputs["Surface"])

    eye_objs = []
    for side, hname, bone_name in [
        ("L", "helper-l-eye", "eye.L"),
        ("R", "helper-r-eye", "eye.R"),
    ]:
        c_eye, mn_e, mx_e = landmarks[hname]
        r_eye = 0.5 * (mx_e.x - mn_e.x) * 0.97

        # Build eyeball with iris facing LOCAL -Y, and we will aim the eyeball DIRECTLY at camera after posing!
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=40, v_segments=28, radius=r_eye)
        uv_layer = bm.loops.layers.uv.verify()
        for v in bm.verts:
            if v.co.y < -r_eye * 0.80:
                v.co.y = -r_eye * 0.80 + (v.co.y + r_eye * 0.80) * 0.35
        for f in bm.faces:
            for loop in f.loops:
                p = loop.vert.co
                # Large, warm soulful Pixar iris (1.42 factor) dead-centered on local -Y!
                if p.y < 0.0:
                    u = 0.5 + (p.x / (r_eye * 1.42))
                    v_uv = 0.5 + (p.z / (r_eye * 1.42))
                else:
                    u, v_uv = 0.05, 0.05
                loop[uv_layer].uv = (max(0.01, min(0.99, u)), max(0.01, min(0.99, v_uv)))

        me = bpy.data.meshes.new(f"Doyle_Eyeball_{side}")
        bm.to_mesh(me)
        bm.free()
        obj_eye = bpy.data.objects.new(f"Doyle_Eyeball_{side}", me)
        bpy.context.collection.objects.link(obj_eye)
        obj_eye.data.materials.append(mat_iris)
        set_smooth(obj_eye, True)

        bm_c = bmesh.new()
        bmesh.ops.create_uvsphere(bm_c, u_segments=40, v_segments=28, radius=r_eye * 1.03)
        for v in bm_c.verts:
            if v.co.y < -r_eye * 0.72:
                radial = math.hypot(v.co.x, v.co.z) / (r_eye * 0.60)
                if radial < 1.0:
                    bulge = (math.cos(radial * math.pi * 0.5) ** 2) * r_eye * 0.15
                    v.co.y -= bulge
        me_c = bpy.data.meshes.new(f"Doyle_Cornea_{side}")
        bm_c.to_mesh(me_c)
        bm_c.free()
        obj_cornea = bpy.data.objects.new(f"Doyle_Cornea_{side}", me_c)
        bpy.context.collection.objects.link(obj_cornea)
        obj_cornea.data.materials.append(mat_cornea)
        set_smooth(obj_cornea, True)

        # Parent both to head bone first so bone rest tilt never skews the iris axis!
        for eo in (obj_eye, obj_cornea):
            bone = rig.data.bones["head"]
            eo.parent = rig
            eo.parent_type = "BONE"
            eo.parent_bone = "head"
            eo.matrix_parent_inverse = (rig.matrix_world @ bone.matrix_local @ Matrix.Translation((0, bone.length, 0))).inverted()
            eo.matrix_world = Matrix.Translation(c_eye)
        eye_objs.append((obj_eye, obj_cornea))

    return eye_objs


def aim_eyes_at_camera(eye_pairs, cam_loc):
    """Rotate each eyeball + cornea pair directly so its local -Y iris center gazes warmly into the camera lens!"""
    bpy.context.view_layer.update()
    for obj_eye, obj_cornea in eye_pairs:
        pos = obj_eye.matrix_world.translation.copy()
        # Aim 2cm BELOW camera center so iris sits dead-center & warmly framed under upper eyelid (zero startled upward look!)
        gaze_dir = (cam_loc + Vector((0.0, 0.0, -0.04)) - pos).normalized()
        # Local -Y points along gaze_dir, local +Z points up
        rot_q = gaze_dir.to_track_quat("-Y", "Z")
        target_mw = Matrix.Translation(pos) @ rot_q.to_matrix().to_4x4()
        obj_eye.matrix_world = target_mw
        obj_cornea.matrix_world = target_mw
    bpy.context.view_layer.update()


# ---------------------------------------------------------------------------
# 3. Hair Cards (Sleek Silver Hair, Bristly Brows, Unified Lush Walrus Mustache)
# ---------------------------------------------------------------------------

def create_hair_card_material(name="Doyle_HairCards_Mat", value_mult=0.52, sat_mult=0.52, rough=0.48):
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    out.location = (650, 0)
    bsdf.location = (320, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tex_c = nt.nodes.new("ShaderNodeTexImage")
    tex_c.image = load_image(os.path.join(GEN_TEX_DIR, "hair_atlas_color.png"), "sRGB")
    tex_a = nt.nodes.new("ShaderNodeTexImage")
    tex_a.image = load_image(os.path.join(GEN_TEX_DIR, "hair_atlas_alpha.png"), "Non-Color")
    tex_n = nt.nodes.new("ShaderNodeTexImage")
    tex_n.image = load_image(os.path.join(GEN_TEX_DIR, "hair_atlas_normal.png"), "Non-Color")

    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.inputs["Saturation"].default_value = sat_mult
    hsv.inputs["Value"].default_value = value_mult
    nt.links.new(tex_c.outputs["Color"], hsv.inputs["Color"])

    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.inputs["Strength"].default_value = 1.35

    nt.links.new(hsv.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex_a.outputs["Color"], bsdf.inputs["Alpha"])
    nt.links.new(tex_n.outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    bsdf.inputs["Roughness"].default_value = rough
    if "Anisotropic" in bsdf.inputs:
        bsdf.inputs["Anisotropic"].default_value = 0.62
        bsdf.inputs["Anisotropic Rotation"].default_value = 0.25
    if "Sheen Weight" in bsdf.inputs:
        bsdf.inputs["Sheen Weight"].default_value = 0.25
        bsdf.inputs["Sheen Roughness"].default_value = 0.58
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.36

    return mat


def add_ribbon_card(bm, uv_layer, points, widths, normals, strip_idx=0, flip_u=False, arch=0.18):
    u0 = strip_idx * 0.25 + 0.008
    u1 = (strip_idx + 1) * 0.25 - 0.008
    if flip_u:
        u0, u1 = u1, u0
    u_mid = 0.5 * (u0 + u1)

    n_pts = len(points)
    rows = []
    for i in range(n_pts):
        p = points[i]
        if i == 0:
            tang = (points[1] - points[0]).normalized()
        elif i == n_pts - 1:
            tang = (points[-1] - points[-2]).normalized()
        else:
            tang = (points[i + 1] - points[i - 1]).normalized()

        nrm = normals[i].normalized()
        side = tang.cross(nrm)
        if side.length < 1e-5:
            side = Vector((1, 0, 0))
        else:
            side.normalize()
        nrm = side.cross(tang).normalized()

        hw = widths[i] * 0.5
        v_left = bm.verts.new(p - side * hw)
        v_mid = bm.verts.new(p + nrm * (hw * arch))
        v_right = bm.verts.new(p + side * hw)
        rows.append((v_left, v_mid, v_right))

    for i in range(n_pts - 1):
        v0 = i / (n_pts - 1.0)
        v1 = (i + 1) / (n_pts - 1.0)
        r0 = rows[i]
        r1 = rows[i + 1]
        for col_pair, us in [((0, 1), (u0, u_mid)), ((1, 2), (u_mid, u1))]:
            a, b = col_pair
            try:
                f = bm.faces.new((r0[a], r0[b], r1[b], r1[a]))
                f.smooth = True
                f.loops[0][uv_layer].uv = (us[0], v0)
                f.loops[1][uv_layer].uv = (us[1], v0)
                f.loops[2][uv_layer].uv = (us[1], v1)
                f.loops[3][uv_layer].uv = (us[0], v1)
            except ValueError:
                pass


def build_doyle_hair_and_mustache(human, rig, landmarks):
    rng = random.Random(1927)
    mat_must = create_hair_card_material("Doyle_Mustache_Mat", value_mult=0.60, sat_mult=0.45, rough=0.48)
    mat_hair = create_hair_card_material("Doyle_ScalpHair_Mat", value_mult=0.48, sat_mult=0.32, rough=0.52)
    mat_brow = create_hair_card_material("Doyle_Eyebrow_Mat", value_mult=0.24, sat_mult=0.38, rough=0.56)

    # Smooth combed silver-grey directional hair under-volume (zero black holes on temples/crown!)
    mat_hair_vol = make_pbr_material(
        "Doyle_Hair_CombedVolume",
        GEN_TEX_DIR,
        tint=(0.56, 0.54, 0.52),
        scale=3.0,
        roughness_mult=1.08,
        normal_strength=1.25,
        sheen=0.30,
        sheen_rough=0.58,
        val_mult=0.68,
        diff_file="combed_hair_color.png",
        rough_file="nonexistent.png",
        nor_file="combed_hair_normal.png",
    )

    mat_under = bpy.data.materials.new("Doyle_Mustache_CoreMat")
    bsdf_u = mat_under.node_tree.nodes["Principled BSDF"]
    bsdf_u.inputs["Base Color"].default_value = (0.12, 0.115, 0.110, 1.0)
    bsdf_u.inputs["Roughness"].default_value = 0.85

    l_eye = landmarks["joint-l-eye"][0]
    r_eye = landmarks["joint-r-eye"][0]
    lips_c = landmarks["lips"][0]
    scalp_c, scalp_mn, scalp_mx = landmarks["scalp"]
    eye_z = 0.5 * (l_eye.z + r_eye.z)
    eye_y = 0.5 * (l_eye.y + r_eye.y)

    body_vg = human.vertex_groups["body"].index
    body_verts = [v.co.copy() for v in human.data.vertices if any(g.group == body_vg and g.weight > 0.5 for g in v.groups)]
    upper_lip_y = min(p.y for p in body_verts if abs(p.x) < 0.014 and (lips_c.z + 0.004) < p.z < (lips_c.z + 0.018))
    must_root_y = upper_lip_y - 0.002

    # A. SIGNATURE GIANT WALRUS MUSTACHE (Rich unified philtrum + lush cascading walrus sweep!)
    bm_bed = bmesh.new()
    for side in (-1.0, 1.0):
        n_seg = 12
        rings = []
        for i in range(n_seg):
            t = i / (n_seg - 1.0)
            x = side * (0.0005 + t * 0.048)
            y = must_root_y + 0.025 * (t ** 1.65) - 0.006 * math.sin(t * math.pi)
            z = (lips_c.z + 0.007) - 0.017 * (t ** 1.1) + 0.004 * (max(0.0, t - 0.72) ** 1.5) * 6.0
            rx = 0.0095 * (1.0 - 0.55 * (t ** 1.4))
            rz = 0.0105 * (1.0 - 0.52 * (t ** 1.4))
            ring = [bm_bed.verts.new(Vector((x, y + math.cos(a) * rx * 0.75, z + math.sin(a) * rz))) for a in [k * 2 * math.pi / 10.0 for k in range(10)]]
            rings.append(ring)
        for i in range(n_seg - 1):
            for k in range(10):
                kn = (k + 1) % 10
                bm_bed.faces.new((rings[i][k], rings[i][kn], rings[i + 1][kn], rings[i + 1][k])).smooth = True
    me_bed = bpy.data.meshes.new("Doyle_Mustache_Core")
    bm_bed.to_mesh(me_bed)
    bm_bed.free()
    obj_bed = bpy.data.objects.new("Doyle_Mustache_Core", me_bed)
    bpy.context.collection.objects.link(obj_bed)
    obj_bed.data.materials.append(mat_under)
    set_smooth(obj_bed, True)
    parent_to_bone_world(obj_bed, rig, "head")

    bm_must = bmesh.new()
    uv_m = bm_must.loops.layers.uv.verify()
    for side in (-1.0, 1.0):
        tiers = [
            (36, 0, -0.002,  0.000, 0.86, 1.10, 0.005, 0.025),
            (40, 0, -0.007,  0.003, 1.02, 1.16, 0.010, 0.028),
            (30, 1, -0.012,  0.005, 1.12, 1.02, 0.017, 0.023),
            (20, 1, -0.015,  0.007, 1.08, 0.74, 0.023, 0.016),
        ]
        for count, strip_idx, y_off, z_off, l_sc, w_sc, curl_up, droop in tiers:
            for k in range(count):
                u = (k + rng.uniform(0.05, 0.95)) / count
                rx = side * (-0.003 + u * 0.044)
                ry = must_root_y + 0.022 * (u ** 1.55) + y_off + rng.uniform(-0.002, 0.002)
                rz = (lips_c.z + 0.012) - 0.009 * (u ** 1.15) + z_off + rng.uniform(-0.0025, 0.0025)
                length = (0.032 + 0.028 * math.sin(min(1.0, u * 1.15 + 0.15) * math.pi * 0.78)) * l_sc * rng.uniform(0.86, 1.15)
                base_w = (0.013 + 0.0055 * (1.0 - 0.4 * u)) * w_sc * rng.uniform(0.85, 1.15)

                pts, wds, nrms = [], [], []
                for s in range(8):
                    t = s / 7.0
                    out_x = side * (length * (0.74 * t + 0.26 * (t ** 1.35)))
                    down_z = -droop * (1.25 - 0.52 * u) * math.sin(t * math.pi * 0.76)
                    tip_curl_z = curl_up * (0.26 + 0.92 * u) * (t ** 2.7)
                    cheek_y = (0.015 + 0.026 * u) * (t ** 1.45) - 0.009 * math.sin(t * math.pi * 0.85) + 0.006 * (t ** 2.5)
                    pt = Vector((rx + out_x, ry + cheek_y, rz + down_z + tip_curl_z))
                    nrm = Vector((side * (0.25 + 0.45 * t), -0.92, 0.22 - 0.15 * t)).normalized()
                    w_here = base_w * (0.72 + 0.35 * math.sin(t * math.pi * 0.65)) * (1.0 - 0.45 * (t ** 2.2))
                    pts.append(pt)
                    wds.append(w_here)
                    nrms.append(nrm)
                add_ribbon_card(bm_must, uv_m, pts, wds, nrms, strip_idx=strip_idx, flip_u=(side < 0), arch=0.28)

    me_must = bpy.data.meshes.new("Doyle_Mustache_Cards")
    bm_must.to_mesh(me_must)
    bm_must.free()
    obj_must = bpy.data.objects.new("Doyle_Mustache_Cards", me_must)
    bpy.context.collection.objects.link(obj_must)
    obj_must.data.materials.append(mat_must)
    set_smooth(obj_must, True)
    parent_to_bone_world(obj_must, rig, "head")

    # B. SLEEK COMBED-BACK THINNING SILVER HAIR (Distinguished 1927 Edwardian silhouette!)
    scalp_vg = human.vertex_groups["scalp"].index
    scalp_pts = [v.co.copy() for v in human.data.vertices if any(g.group == scalp_vg and g.weight > 0.35 for g in v.groups)]
    skull_center = Vector((0.0, scalp_c.y, scalp_c.z - 0.032))

    def project_to_skull(dir_vec, offset=0.002):
        best_p = None
        best_dot = -2.0
        d_n = dir_vec.normalized()
        for sp in scalp_pts:
            v = sp - skull_center
            vl = v.length
            if vl < 1e-4:
                continue
            dot = (v / vl).dot(d_n)
            if dot > best_dot:
                best_dot = dot
                best_p = sp
        if best_p is None:
            return skull_center + d_n * 0.105
        out_n = (best_p - skull_center).normalized()
        return best_p + out_n * offset

    bm_hair = bmesh.new()
    uv_h = bm_hair.loops.layers.uv.verify()

    # Smooth sculpted combed-back silver hair under-shell (eliminates dark holes between cards!)
    bm_hvol = bmesh.new()
    uv_hv = bm_hvol.loops.layers.uv.verify()
    nv_u, nv_v = 28, 16
    hv_grid = []
    for iv in range(nv_v):
        fv = iv / (nv_v - 1.0)  # 0 = receding hairline edge -> 1 = rear nape
        row = []
        for iu in range(nv_u):
            fu = iu / (nv_u - 1.0)  # 0 = right temple -> 0.5 = crown -> 1 = left temple
            ang_side = (fu - 0.5) * math.pi * 1.18  # wraps over top from -R temple to +L temple
            # Smoothly curve from front hairline backward over dome to rear nape
            pitch = -0.32 + fv * 1.88  # -0.32 (forehead hairline) -> +1.56 (rear nape)
            # Subtle M-recession at temples on front edge
            recede = 0.14 * math.exp(-((abs(fu - 0.5) - 0.28) / 0.14) ** 2) * (1.0 - fv)
            pitch += recede
            dx = math.sin(ang_side) * math.cos(pitch * 0.45)
            dy = math.sin(pitch)
            dz = math.cos(ang_side) * math.cos(pitch * 0.55) + 0.15
            # Smoothly feather thickness to 0 right at the front hairline edge so ZERO step!
            thick = 0.0055 * math.sin(min(1.0, fv * 2.4) * math.pi * 0.5) * math.sin(fu * math.pi) ** 0.35
            # Thinner on very top crown for authentic 68yo thinning
            crown_thin = 1.0 - 0.45 * math.exp(-((fu - 0.5) / 0.18) ** 2) * math.exp(-((fv - 0.38) / 0.24) ** 2)
            pt = project_to_skull(Vector((dx, dy, dz)), offset=thick * crown_thin - 0.0008 * (1.0 - min(1.0, fv * 3.0)))
            row.append(bm_hvol.verts.new(pt))
        hv_grid.append(row)
    for iv in range(nv_v - 1):
        for iu in range(nv_u - 1):
            f = bm_hvol.faces.new((hv_grid[iv][iu], hv_grid[iv][iu + 1], hv_grid[iv + 1][iu + 1], hv_grid[iv + 1][iu]))
            f.smooth = True
            u0, u1 = iu / (nv_u - 1.0), (iu + 1) / (nv_u - 1.0)
            v0, v1 = iv / (nv_v - 1.0), (iv + 1) / (nv_v - 1.0)
            f.loops[0][uv_hv].uv = (u0 * 2.5, v0 * 2.0)
            f.loops[1][uv_hv].uv = (u1 * 2.5, v0 * 2.0)
            f.loops[2][uv_hv].uv = (u1 * 2.5, v1 * 2.0)
            f.loops[3][uv_hv].uv = (u0 * 2.5, v1 * 2.0)
    me_hv = bpy.data.meshes.new("Doyle_Hair_CombedVolume")
    bm_hvol.to_mesh(me_hv)
    bm_hvol.free()
    obj_hv = bpy.data.objects.new("Doyle_Hair_CombedVolume", me_hv)
    bpy.context.collection.objects.link(obj_hv)
    obj_hv.data.materials.append(mat_hair_vol)
    obj_hv.modifiers.new("Subsurf", "SUBSURF").render_levels = 2
    set_smooth(obj_hv, True)
    parent_to_bone_world(obj_hv, rig, "head")

    for side in (-1.0, 1.0):
        for layer_i, (off_r, n_cards, w_sc) in enumerate([(0.001, 60, 1.10), (0.0045, 50, 0.92), (0.008, 34, 0.74)]):
            for k in range(n_cards):
                t_az = k / max(1, n_cards - 1)
                elev = rng.uniform(-0.16, 0.68)
                ang_start = -0.60 + t_az * 2.00
                dir0 = Vector((
                    side * math.cos(ang_start) * math.cos(elev),
                    math.sin(ang_start) * math.cos(elev),
                    math.sin(elev) + 0.14,
                ))
                p0 = project_to_skull(dir0, offset=off_r)
                if p0.z < eye_z - 0.018 and p0.y < eye_y + 0.052:
                    continue

                card_w = rng.uniform(0.018, 0.028) * w_sc
                pts, wds, nrms = [], [], []
                for s in range(8):
                    st = s / 7.0
                    ang_s = ang_start + st * (0.68 + 0.07 * rng.uniform(-1, 1))
                    elev_s = elev - st * (0.14 + 0.06 * math.sin(st * math.pi))
                    d_s = Vector((
                        side * math.cos(ang_s) * math.cos(elev_s),
                        math.sin(ang_s) * math.cos(elev_s),
                        math.sin(elev_s) + 0.14,
                    ))
                    lift = off_r + 0.004 * math.sin(st * math.pi * 0.8) + 0.0015 * layer_i
                    pt = project_to_skull(d_s, offset=lift)
                    nrm = (pt - skull_center).normalized()
                    pts.append(pt)
                    wds.append(card_w * (0.88 + 0.20 * math.sin(st * math.pi)) * (1.0 - 0.35 * (st ** 2)))
                    nrms.append(nrm)
                add_ribbon_card(bm_hair, uv_h, pts, wds, nrms, strip_idx=2 if layer_i < 2 else 1, flip_u=(side < 0), arch=0.14)

    for layer_t, (off_t, n_top, w_sc) in enumerate([(0.002, 56, 1.02), (0.0055, 38, 0.80)]):
        for k in range(n_top):
            u = (k + rng.uniform(0.05, 0.95)) / n_top
            x0 = -0.068 + u * 0.136
            recede = 0.010 * (1.0 - math.exp(-((abs(x0) - 0.044) / 0.020) ** 2))
            y0 = eye_y - 0.012 + 0.020 * ((x0 / 0.068) ** 2) + recede + rng.uniform(-0.004, 0.012)
            z0 = scalp_mx.z - 0.048 - 0.026 * ((x0 / 0.068) ** 2)

            if abs(x0) < 0.024 and layer_t == 1 and rng.random() < 0.28:
                continue

            pts, wds, nrms = [], [], []
            card_w = rng.uniform(0.017, 0.025) * w_sc
            sweep_x = -0.038 if x0 > -0.022 else -0.014
            for s in range(8):
                st = s / 7.0
                dx = x0 + sweep_x * (st ** 1.1)
                dy = (y0 - skull_center.y) + st * 0.138
                dz = (z0 - skull_center.z) + 0.026 * math.sin(st * math.pi * 0.72) - 0.018 * (st ** 1.8)
                d_s = Vector((dx, dy, dz))
                lift = off_t + 0.006 * math.sin(st * math.pi * 0.75)
                pt = project_to_skull(d_s, offset=lift)
                nrm = (pt - skull_center).normalized()
                pts.append(pt)
                wds.append(card_w * (1.0 - 0.38 * (st ** 2)))
                nrms.append(nrm)
            add_ribbon_card(bm_hair, uv_h, pts, wds, nrms, strip_idx=2 if layer_t == 0 else 1, flip_u=(k % 2 == 0), arch=0.14)

    for side in (-1.0, 1.0):
        # Sleek dense temple-sweep transition cards (closes any temple gap cleanly!)
        for k in range(18):
            frac = k / 17.0
            elev = 0.08 + frac * 0.52
            ang_start = -0.78 + frac * 0.16
            dir0 = Vector((
                side * math.cos(ang_start) * math.cos(elev),
                math.sin(ang_start) * math.cos(elev),
                math.sin(elev) + 0.14,
            ))
            pts, wds, nrms = [], [], []
            cw = 0.020
            for s in range(7):
                st = s / 6.0
                ang_s = ang_start + st * 0.82
                elev_s = elev - st * 0.10
                d_s = Vector((
                    side * math.cos(ang_s) * math.cos(elev_s),
                    math.sin(ang_s) * math.cos(elev_s),
                    math.sin(elev_s) + 0.14,
                ))
                pt = project_to_skull(d_s, offset=0.002 + 0.004 * math.sin(st * math.pi))
                pts.append(pt)
                wds.append(cw * (1.0 - 0.3 * (st ** 2)))
                nrms.append((pt - skull_center).normalized())
            add_ribbon_card(bm_hair, uv_h, pts, wds, nrms, strip_idx=2, flip_u=(side < 0), arch=0.14)

        for k in range(8):
            frac = k / 7.0
            dir0 = Vector((side * 0.92, -0.18 + frac * 0.14, 0.06 - frac * 0.10))
            p_top = project_to_skull(dir0, offset=0.002)
            pts = [
                p_top + Vector((0, 0, 0.004)),
                p_top + Vector((side * 0.001, 0.002, -0.012)),
                p_top + Vector((side * 0.001, 0.003, -0.026)),
                p_top + Vector((0, 0.004, -0.038)),
            ]
            wds = [0.011, 0.012, 0.009, 0.005]
            nrms = [Vector((side, -0.25, 0.0)).normalized()] * 4
            add_ribbon_card(bm_hair, uv_h, pts, wds, nrms, strip_idx=3, flip_u=(side < 0), arch=0.14)

    me_hair = bpy.data.meshes.new("Doyle_Hair_Cards")
    bm_hair.to_mesh(me_hair)
    bm_hair.free()
    obj_hair = bpy.data.objects.new("Doyle_Hair_Cards", me_hair)
    bpy.context.collection.objects.link(obj_hair)
    obj_hair.data.materials.append(mat_hair)
    set_smooth(obj_hair, True)
    parent_to_bone_world(obj_hair, rig, "head")

    # C. EXPRESSIVE FULL BRISTLY SALT-AND-PEPPER EYEBROWS (Dense layered hairs hugging brow bone!)
    bm_brow = bmesh.new()
    uv_b = bm_brow.loops.layers.uv.verify()
    for side in (1.0, -1.0):
        for layer_b in range(4):
            n_b = 42
            for k in range(n_b):
                t = k / (n_b - 1.0)
                bx = side * (0.011 + t * 0.045)
                bz = eye_z + 0.018 + 0.006 * math.sin(t * math.pi * 0.82) - 0.0045 * (t ** 2) + (layer_b - 1.5) * 0.0013
                near_y = min(
                    (p.y for p in body_verts if abs(p.x - bx) < 0.005 and abs(p.z - bz) < 0.005),
                    default=eye_y - 0.020,
                )
                by = near_y - (0.0004 + layer_b * 0.0008)
                blen = (0.011 + 0.0045 * math.sin(t * math.pi)) * rng.uniform(0.82, 1.18)
                bw = (0.0065 - 0.0022 * t) * rng.uniform(0.80, 1.15)
                dir_b = Vector((side * (0.78 + 0.20 * t), 0.36 * t, 0.26 - 0.54 * t)).normalized()
                pts = [
                    Vector((bx, by, bz)),
                    Vector((bx, by, bz)) + dir_b * (blen * 0.38) + Vector((0, -0.0008, 0.0004)),
                    Vector((bx, by, bz)) + dir_b * (blen * 0.74) + Vector((0, 0.0002, 0.0)),
                    Vector((bx, by, bz)) + dir_b * blen + Vector((0, 0.0018, -0.0008)),
                ]
                nrms = [Vector((side * 0.25 * t, -0.95, 0.16)).normalized()] * 4
                wds = [bw * 0.85, bw, bw * 0.78, bw * 0.35]
                add_ribbon_card(bm_brow, uv_b, pts, wds, nrms, strip_idx=1 if layer_b == 3 else 3, flip_u=(side < 0), arch=0.14)

    me_brow = bpy.data.meshes.new("Doyle_Eyebrows")
    bm_brow.to_mesh(me_brow)
    bm_brow.free()
    obj_brow = bpy.data.objects.new("Doyle_Eyebrows", me_brow)
    bpy.context.collection.objects.link(obj_brow)
    obj_brow.data.materials.append(mat_brow)
    set_smooth(obj_brow, True)
    parent_to_bone_world(obj_brow, rig, "head")

    # Crisp dark eyelash rim
    mat_lash = bpy.data.materials.new("Doyle_Lash_Mat")
    bsdf_l = mat_lash.node_tree.nodes["Principled BSDF"]
    bsdf_l.inputs["Base Color"].default_value = (0.020, 0.016, 0.014, 1.0)
    bsdf_l.inputs["Roughness"].default_value = 0.52

    bm_lash = bmesh.new()
    for side, vg_name in [(1.0, "helper-l-eyelashes-1"), (-1.0, "helper-r-eyelashes-1")]:
        vg = human.vertex_groups.get(vg_name)
        if not vg:
            continue
        pts_raw = [v.co.copy() for v in human.data.vertices if any(g.group == vg.index and g.weight > 0.2 for g in v.groups)]
        if len(pts_raw) < 4:
            continue
        z_mid = sum(p.z for p in pts_raw) / len(pts_raw)
        up_pts = sorted([p for p in pts_raw if p.z >= z_mid - 0.001], key=lambda p: p.x * side)
        prev_pair = None
        for i, p in enumerate(up_pts):
            t = i / max(1, len(up_pts) - 1)
            lash_len = 0.0040 * math.sin(t * math.pi) + 0.0012
            v0 = bm_lash.verts.new(p + Vector((0, 0.0010, 0.0008)))
            v1 = bm_lash.verts.new(p + Vector((side * 0.0005, -lash_len, -0.0008)))
            if prev_pair:
                try:
                    bm_lash.faces.new((prev_pair[0], v0, v1, prev_pair[1])).smooth = True
                except ValueError:
                    pass
            prev_pair = (v0, v1)

    me_lash = bpy.data.meshes.new("Doyle_Eyelashes")
    bm_lash.to_mesh(me_lash)
    bm_lash.free()
    obj_lash = bpy.data.objects.new("Doyle_Eyelashes", me_lash)
    bpy.context.collection.objects.link(obj_lash)
    obj_lash.data.materials.append(mat_lash)
    set_smooth(obj_lash, True)
    parent_to_bone_world(obj_lash, rig, "head")

    return [obj_bed, obj_must, obj_hair, obj_brow, obj_lash]


# ---------------------------------------------------------------------------
# 4. Seated Armchair Pose
# ---------------------------------------------------------------------------

def pose_doyle_seated(rig):
    rig.location = Vector((0.0, 0.08, -0.46))

    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="POSE")

    def rot(bone_name, rx=0.0, ry=0.0, rz=0.0):
        pb = rig.pose.bones.get(bone_name)
        if not pb:
            return
        pb.rotation_mode = "XYZ"
        pb.rotation_euler = Euler((math.radians(rx), math.radians(ry), math.radians(rz)), "XYZ")

    rot("spine05", rx=-6.0, ry=0.0, rz=0.0)
    rot("spine04", rx=-4.5, ry=0.0, rz=0.0)
    rot("spine03", rx=-4.0, ry=0.0, rz=0.0)
    rot("spine02", rx=-3.0, ry=-3.0, rz=0.0)
    rot("spine01", rx=3.5, ry=-3.5, rz=0.0)

    rot("neck01", rx=4.5, ry=-4.0, rz=1.5)
    rot("neck02", rx=3.0, ry=-3.5, rz=1.0)
    rot("head", rx=5.0, ry=-7.5, rz=2.0)

    bpy.context.view_layer.update()

    # Right arm (-X, fire side): holding curved briar pipe comfortably at chest/armrest height
    aim_bone_world(rig, "upperarm01.R", Vector((-0.36, -0.34, -0.87)))
    aim_bone_world(rig, "lowerarm01.R", Vector((-0.24, -0.78,  0.58)))
    rot("wrist.R", rx=-14.0, ry=28.0, rz=-10.0)
    for f_idx, curl in [(1, 24), (2, 52), (3, 58), (4, 62), (5, 64)]:
        rot(f"finger{f_idx}-1.R", rx=curl * 0.55)
        rot(f"finger{f_idx}-2.R", rx=curl * 0.80)
        rot(f"finger{f_idx}-3.R", rx=curl * 0.65)

    # Left arm (+X, window side): relaxed down & forward along left burgundy armrest
    aim_bone_world(rig, "upperarm01.L", Vector((0.36, -0.20, -0.91)))
    aim_bone_world(rig, "lowerarm01.L", Vector((0.06, -0.97, -0.22)))
    for f_idx, curl in [(1, 14), (2, 26), (3, 30), (4, 34), (5, 36)]:
        rot(f"finger{f_idx}-1.L", rx=curl * 0.45)
        rot(f"finger{f_idx}-2.L", rx=curl * 0.55)
        rot(f"finger{f_idx}-3.L", rx=curl * 0.45)

    # Seated legs
    aim_bone_world(rig, "upperleg01.L", Vector((0.18, -0.98, 0.04)))
    aim_bone_world(rig, "upperleg01.R", Vector((-0.18, -0.98, 0.04)))
    aim_bone_world(rig, "lowerleg01.L", Vector((0.04, -0.15, -0.98)))
    aim_bone_world(rig, "lowerleg01.R", Vector((-0.04, -0.15, -0.98)))

    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()


# ---------------------------------------------------------------------------
# 5. Savile Row 1927 Three-Piece Herringbone Tweed Suit + Briar Pipe
# ---------------------------------------------------------------------------

def extract_garment_shell(clean_mesh, world_mat, name, predicate, inflate=0.008, smooth_iters=5,
                          solidify_thick=0.004, subsurf_lvl=2, uv_scale=2.0):
    bm_src = bmesh.new()
    bm_src.from_mesh(clean_mesh)
    bm_src.transform(world_mat)
    bm_src.verts.ensure_lookup_table()
    bm_src.normal_update()

    bm = bmesh.new()
    vmap = {}
    for f in bm_src.faces:
        c = f.calc_center_median()
        if not predicate(c, f.normal):
            continue
        fverts = []
        for v in f.verts:
            if v.index not in vmap:
                vmap[v.index] = bm.verts.new(v.co + v.normal * inflate)
            fverts.append(vmap[v.index])
        try:
            nf = bm.faces.new(fverts)
            nf.smooth = True
        except ValueError:
            pass
    bm_src.free()

    if len(bm.faces) == 0:
        bm.free()
        return None

    for _ in range(smooth_iters):
        bmesh.ops.smooth_vert(bm, verts=bm.verts[:], factor=0.38, use_axis_x=True, use_axis_y=True, use_axis_z=True)

    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(obj)
    set_smooth(obj, True)
    assign_box_uv(obj, scale=uv_scale)

    if solidify_thick > 0:
        sol = obj.modifiers.new("Solidify", "SOLIDIFY")
        sol.thickness = solidify_thick
        sol.offset = 1.0
        sol.use_rim = True
    if subsurf_lvl > 0:
        sub = obj.modifiers.new("Subsurf", "SUBSURF")
        sub.levels = 1
        sub.render_levels = subsurf_lvl

    return obj


def build_doyle_wardrobe_and_pipe(human, rig):
    sub_mod = human.modifiers.get("Subsurf")
    prev_vp = sub_mod.show_viewport if sub_mod else False
    if sub_mod:
        sub_mod.show_viewport = False
    bpy.context.view_layer.update()

    dg = bpy.context.evaluated_depsgraph_get()
    eval_obj = human.evaluated_get(dg)
    eval_mesh = eval_obj.to_mesh()
    mw = human.matrix_world

    body_vg_idx = human.vertex_groups["body"].index
    body_v_indices = {
        v.index for v in eval_mesh.vertices
        if any(g.group == body_vg_idx and g.weight > 0.5 for g in v.groups)
    }

    bm_clean = bmesh.new()
    bm_clean.from_mesh(eval_mesh)
    bm_clean.verts.ensure_lookup_table()
    to_del = [v for v in bm_clean.verts if v.index not in body_v_indices]
    bmesh.ops.delete(bm_clean, geom=to_del, context="VERTS")
    clean_mesh = bpy.data.meshes.new("_Doyle_PosedBody_Tmp")
    bm_clean.to_mesh(clean_mesh)
    bm_clean.free()
    eval_obj.to_mesh_clear()

    if sub_mod:
        sub_mod.show_viewport = prev_vp
    bpy.context.view_layer.update()

    def bone_world(bname, at_tail=False):
        pb = rig.pose.bones[bname]
        return rig.matrix_world @ (pb.tail if at_tail else pb.head)

    neck_base = bone_world("neck01")
    neck_mid = (bone_world("neck01") + bone_world("head")) * 0.5
    neck_top = bone_world("head")
    chest_c = bone_world("spine02")
    pelvis_c = bone_world("spine05")
    sh_l = bone_world("upperarm01.L")
    sh_r = bone_world("upperarm01.R")
    elbow_r = bone_world("lowerarm01.R")
    elbow_l = bone_world("lowerarm01.L")
    wrist_l = bone_world("wrist.L")
    wrist_r = bone_world("wrist.R")
    hand_r_tip = bone_world("finger2-2.R")

    # --- RICH CONTRASTING 1927 SAVILE ROW MATERIALS ---
    # 1. Deep Tobacco-Umber Herringbone Tweed Jacket (rich dark contrast against warm oatmeal vest!)
    mat_tweed = make_pbr_material(
        "Doyle_Tweed_Jacket",
        GEN_TEX_DIR,
        tint=(0.30, 0.175, 0.092),
        scale=3.2,
        roughness_mult=1.06,
        normal_strength=2.35,
        sheen=0.28,
        sheen_rough=0.70,
        sheen_tint=(0.32, 0.18, 0.08),
        sat_mult=1.22,
        val_mult=0.58,
        diff_file="tweed_herringbone_color.png",
        rough_file="tweed_herringbone_rough.png",
        nor_file="tweed_herringbone_normal.png",
    )
    # 2. Warm Camel-Oatmeal Herringbone Waistcoat (clear period tone separation!)
    mat_vest = make_pbr_material(
        "Doyle_Waistcoat_Tweed",
        GEN_TEX_DIR,
        tint=(0.92, 0.77, 0.56),
        scale=3.6,
        roughness_mult=1.05,
        normal_strength=1.75,
        sheen=0.25,
        sheen_rough=0.70,
        sheen_tint=(0.60, 0.46, 0.28),
        sat_mult=0.74,
        val_mult=0.90,
        diff_file="tweed_herringbone_color.png",
        rough_file="tweed_herringbone_rough.png",
        nor_file="tweed_herringbone_normal.png",
    )
    # 3. Crisp starched warm-ivory Edwardian cotton shirt
    mat_shirt = bpy.data.materials.new("Doyle_Shirt_White")
    bsdf_s = mat_shirt.node_tree.nodes["Principled BSDF"]
    bsdf_s.inputs["Base Color"].default_value = (0.72, 0.68, 0.60, 1.0)
    bsdf_s.inputs["Roughness"].default_value = 0.66
    if "Sheen Weight" in bsdf_s.inputs:
        bsdf_s.inputs["Sheen Weight"].default_value = 0.22

    # 4. Dark British forest-green & navy silk tartan tie
    mat_tie = bpy.data.materials.new("Doyle_Silk_Tie")
    nt_t = mat_tie.node_tree
    bsdf_t = nt_t.nodes["Principled BSDF"]
    tc_t = nt_t.nodes.new("ShaderNodeTexCoord")
    mp_t = nt_t.nodes.new("ShaderNodeMapping")
    mp_t.inputs["Scale"].default_value = (2.4, 2.4, 2.4)
    tex_tie = nt_t.nodes.new("ShaderNodeTexImage")
    tex_tie.image = load_image(os.path.join(GEN_TEX_DIR, "tie_tartan.png"), "sRGB")
    hsv_tie = nt_t.nodes.new("ShaderNodeHueSaturation")
    hsv_tie.inputs["Saturation"].default_value = 1.25
    hsv_tie.inputs["Value"].default_value = 0.78
    nt_t.links.new(tc_t.outputs["UV"], mp_t.inputs["Vector"])
    nt_t.links.new(mp_t.outputs["Vector"], tex_tie.inputs["Vector"])
    nt_t.links.new(tex_tie.outputs["Color"], hsv_tie.inputs["Color"])
    nt_t.links.new(hsv_tie.outputs["Color"], bsdf_t.inputs["Base Color"])
    bsdf_t.inputs["Roughness"].default_value = 0.34
    if "Sheen Weight" in bsdf_t.inputs:
        bsdf_t.inputs["Sheen Weight"].default_value = 0.35
    if "Sheen Tint" in bsdf_t.inputs:
        bsdf_t.inputs["Sheen Tint"].default_value = (0.16, 0.32, 0.24, 1.0)

    # 5. Burnished antique gold
    mat_gold = bpy.data.materials.new("Doyle_Gold_Antique")
    bsdf_g = mat_gold.node_tree.nodes["Principled BSDF"]
    bsdf_g.inputs["Base Color"].default_value = (0.85, 0.62, 0.19, 1.0)
    bsdf_g.inputs["Metallic"].default_value = 0.96
    bsdf_g.inputs["Roughness"].default_value = 0.22

    # 6. Dark tortoise-horn suit buttons
    mat_button = bpy.data.materials.new("Doyle_Horn_Button")
    bsdf_btn = mat_button.node_tree.nodes["Principled BSDF"]
    bsdf_btn.inputs["Base Color"].default_value = (0.04, 0.022, 0.012, 1.0)
    bsdf_btn.inputs["Roughness"].default_value = 0.30

    clean_world_pts = [mw @ v.co for v in clean_mesh.vertices]
    chest_pts = [p for p in clean_world_pts if abs(p.x) < 0.06 and abs(p.z - chest_c.z) < 0.06]
    chest_front_y = min((p.y for p in chest_pts), default=chest_c.y - 0.14)

    dir_r_arm = (wrist_r - elbow_r).normalized()
    dir_l_arm = (wrist_l - elbow_l).normalized()
    torso_half_x = max(abs(sh_l.x), abs(sh_r.x)) * 0.94

    def is_on_hand(c, margin=0.0):
        if (c - wrist_r).dot(dir_r_arm) > -margin and (c - wrist_r).length < 0.24:
            return True
        if (c - wrist_l).dot(dir_l_arm) > -margin and (c - wrist_l).length < 0.24:
            return True
        return False

    # === 1. CRISP WHITE EDWARDIAN SHIRT (narrow chest V cleanly inside vest + clean cuffs ONLY at wrists!) ===
    def pred_shirt(c, n):
        in_chest = (abs(c.x - neck_mid.x) < 0.072 and neck_base.z - 0.18 < c.z < neck_base.z + 0.006 and c.y < chest_c.y)
        proj_r = (c - wrist_r).dot(dir_r_arm)
        in_cuff_r = (-0.058 < proj_r < -0.002 and (c - wrist_r).length < 0.095)
        proj_l = (c - wrist_l).dot(dir_l_arm)
        in_cuff_l = (-0.058 < proj_l < -0.002 and (c - wrist_l).length < 0.095)
        return in_chest or in_cuff_r or in_cuff_l

    obj_shirt = extract_garment_shell(
        clean_mesh, mw, "Doyle_Shirt", pred_shirt,
        inflate=0.0025, smooth_iters=4, solidify_thick=0.0018, subsurf_lvl=1, uv_scale=2.0,
    )
    if obj_shirt:
        obj_shirt.data.materials.append(mat_shirt)

    # Measure snug neck radius
    neck_ring_pts = [p for p in clean_world_pts if abs(p.z - neck_mid.z) < 0.016 and abs(p.x - neck_mid.x) < 0.088]
    neck_cx = sum(p.x for p in neck_ring_pts) / max(1, len(neck_ring_pts))
    neck_cy = sum(p.y for p in neck_ring_pts) / max(1, len(neck_ring_pts))
    neck_rx = min(0.063, max((abs(p.x - neck_cx) for p in neck_ring_pts), default=0.056) + 0.004)
    neck_ry = min(0.066, max((abs(p.y - neck_cy) for p in neck_ring_pts), default=0.058) + 0.004)

    # Sculpted Tailored Fold-Down Edwardian Collar (sloping natural points, zero vertical cylinder wall!)
    bm_col = bmesh.new()
    n_ang = 52
    rings_col = []
    col_base_z = neck_base.z - 0.018
    profile = [
        (-0.016, 1.05),
        ( 0.006, 1.00),
        ( 0.022, 1.01),
        ( 0.020, 1.08),
        (-0.004, 1.24),
        (-0.032, 1.38),  # gracefully sloped pointed collar wings laying against shirt front!
    ]
    for z_off, r_sc in profile:
        ring = []
        for k in range(n_ang):
            t = k / (n_ang - 1.0)
            # Collar opens wider at the lower pointed tips into a crisp V spread around the tie knot!
            spread_deg = 8.0 if z_off > 0.005 else (20.0 if z_off > -0.015 else 34.0)
            ang = math.radians(-(180.0 - spread_deg) + t * (360.0 - 2.0 * spread_deg))
            front_w = max(0.0, -math.cos(ang)) ** 1.4
            z_dip = -0.022 * front_w if z_off < 0.005 else -0.012 * front_w
            pt = Vector((
                neck_cx + math.sin(ang) * neck_rx * r_sc,
                neck_cy + math.cos(ang) * neck_ry * r_sc,
                col_base_z + z_off + z_dip,
            ))
            ring.append(bm_col.verts.new(pt))
        rings_col.append(ring)
    for r_i in range(len(rings_col) - 1):
        for k in range(n_ang - 1):
            bm_col.faces.new((rings_col[r_i][k], rings_col[r_i][k + 1], rings_col[r_i + 1][k + 1], rings_col[r_i + 1][k])).smooth = True
    me_col = bpy.data.meshes.new("Doyle_Shirt_Collar")
    bm_col.to_mesh(me_col)
    bm_col.free()
    obj_col = bpy.data.objects.new("Doyle_Shirt_Collar", me_col)
    bpy.context.collection.objects.link(obj_col)
    obj_col.data.materials.append(mat_shirt)
    set_smooth(obj_col, True)
    obj_col.modifiers.new("Solidify", "SOLIDIFY").thickness = 0.0022
    obj_col.modifiers.new("Subsurf", "SUBSURF").render_levels = 2

    # === 2. DARK FOREST/NAVY SILK TARTAN TIE (Tucked cleanly BEHIND waistcoat V-edge!) ===
    v_neck_bottom_z = neck_base.z - 0.175
    tie_top = Vector((neck_cx, neck_cy - neck_ry * 1.12, col_base_z - 0.006))

    bm_knot = bmesh.new()
    bmesh.ops.create_cube(bm_knot, size=1.0)
    for v in bm_knot.verts:
        w = 0.0165 if v.co.z > 0 else 0.009
        d = 0.011 if v.co.z > 0 else 0.0085
        h = 0.017
        v.co = Vector((v.co.x * w * 2, v.co.y * d * 2, v.co.z * h * 2))
    me_knot = bpy.data.meshes.new("Doyle_Tie_Knot")
    bm_knot.to_mesh(me_knot)
    bm_knot.free()
    obj_knot = bpy.data.objects.new("Doyle_Tie_Knot", me_knot)
    bpy.context.collection.objects.link(obj_knot)
    obj_knot.location = tie_top
    obj_knot.rotation_euler = Euler((math.radians(16), 0, math.radians(-4)), "XYZ")
    obj_knot.data.materials.append(mat_tie)
    assign_box_uv(obj_knot, scale=10.0)
    sub_k = obj_knot.modifiers.new("Subsurf", "SUBSURF")
    sub_k.levels = 2
    sub_k.render_levels = 3
    set_smooth(obj_knot, True)

    # Tie blade tucks cleanly INSIDE the waistcoat V-neck well above the top horn button!
    tie_len = max(0.11, (tie_top.z - 0.008) - (v_neck_bottom_z + 0.004))
    bm_tie = bmesh.new()
    uv_t = bm_tie.loops.layers.uv.verify()
    tie_rows = []
    for i in range(12):
        t = i / 11.0
        z_t = (tie_top.z - 0.008) - t * tie_len
        row_pts = [p for p in clean_world_pts if abs(p.x - neck_cx) < 0.036 and abs(p.z - z_t) < 0.025]
        y_base = min((p.y for p in row_pts), default=chest_front_y)
        y_surf = y_base - 0.0075 + 0.011 * (t ** 2.0)
        hw = (0.014 + t * 0.019) * (1.0 - 0.35 * max(0.0, (t - 0.78) / 0.22))
        dimple = 0.003 * (1.0 - t)
        tie_rows.append((
            bm_tie.verts.new(Vector((neck_cx - hw, y_surf + 0.002, z_t))),
            bm_tie.verts.new(Vector((neck_cx, y_surf - 0.0035 + dimple, z_t))),
            bm_tie.verts.new(Vector((neck_cx + hw, y_surf + 0.002, z_t))),
        ))
    for i in range(len(tie_rows) - 1):
        v0, v1 = i / 11.0, (i + 1) / 11.0
        for (a, b), (ua, ub) in [((0, 1), (0.2, 0.5)), ((1, 2), (0.5, 0.8))]:
            f = bm_tie.faces.new((tie_rows[i][a], tie_rows[i][b], tie_rows[i + 1][b], tie_rows[i + 1][a]))
            f.smooth = True
            f.loops[0][uv_t].uv = (ua, v0 * 1.8)
            f.loops[1][uv_t].uv = (ub, v0 * 1.8)
            f.loops[2][uv_t].uv = (ub, v1 * 1.8)
            f.loops[3][uv_t].uv = (ua, v1 * 1.8)
    me_tie = bpy.data.meshes.new("Doyle_Tie_Blade")
    bm_tie.to_mesh(me_tie)
    bm_tie.free()
    obj_tie = bpy.data.objects.new("Doyle_Tie_Blade", me_tie)
    bpy.context.collection.objects.link(obj_tie)
    obj_tie.data.materials.append(mat_tie)
    obj_tie.modifiers.new("Solidify", "SOLIDIFY").thickness = 0.0022
    obj_tie.modifiers.new("Subsurf", "SUBSURF").render_levels = 2
    set_smooth(obj_tie, True)

    # === 3. WARM OATMEAL-CAMEL HERRINGBONE WAISTCOAT + 5 HORN BUTTONS + GOLD WATCH CHAIN ===
    def pred_vest(c, n):
        if c.z > neck_base.z - 0.002 or c.z < pelvis_c.z - 0.04:
            return False
        if abs(c.x) > torso_half_x:
            return False
        if c.y < chest_c.y and c.z > v_neck_bottom_z:
            frac = (c.z - v_neck_bottom_z) / max(0.01, (neck_base.z - 0.002 - v_neck_bottom_z))
            v_half_w = 0.006 + frac * 0.068
            if abs(c.x - neck_cx) < v_half_w:
                return False
        return True

    obj_vest = extract_garment_shell(
        clean_mesh, mw, "Doyle_Waistcoat", pred_vest,
        inflate=0.0115, smooth_iters=5, solidify_thick=0.004, subsurf_lvl=2, uv_scale=2.0,
    )
    if obj_vest:
        obj_vest.data.materials.append(mat_vest)

    btn_positions = []
    for bi in range(5):
        bz = v_neck_bottom_z - 0.016 - bi * 0.056
        row_pts = [p for p in clean_world_pts if abs(p.x - neck_cx) < 0.036 and abs(p.z - bz) < 0.022]
        if not row_pts:
            continue
        by = min(p.y for p in row_pts) - 0.017
        bpos = Vector((neck_cx, by, bz))
        btn_positions.append(bpos)
        bpy.ops.mesh.primitive_cylinder_add(vertices=20, radius=0.0072, depth=0.004, location=bpos, rotation=(math.radians(82), 0, 0))
        btn = bpy.context.active_object
        btn.data.materials.append(mat_button)
        set_smooth(btn, True)

    if len(btn_positions) >= 3:
        anchor_c = btn_positions[1] + Vector((0.0, -0.005, -0.010))
        bm_chain = bmesh.new()
        for side, span_x, sag in [(-1.0, 0.110, 0.062), (1.0, 0.104, 0.050)]:
            n_links = 28
            for li in range(n_links):
                t = li / (n_links - 1.0)
                lx = anchor_c.x + side * span_x * t
                lz = anchor_c.z - 0.030 * t - sag * math.sin(t * math.pi)
                near = [p for p in clean_world_pts if abs(p.x - lx) < 0.036 and abs(p.z - lz) < 0.030]
                ly = min((p.y for p in near), default=anchor_c.y) - 0.020
                pos = Vector((lx, ly, lz))

                t_next = min(1.0, (li + 1) / (n_links - 1.0))
                nx_p = anchor_c.x + side * span_x * t_next
                nz_p = anchor_c.z - 0.030 * t_next - sag * math.sin(t_next * math.pi)
                tang = Vector((nx_p - lx, 0.0, nz_p - lz)).normalized()
                up = Vector((0, -1, 0))
                side_v = tang.cross(up).normalized()
                up = side_v.cross(tang).normalized()
                twist = (math.pi * 0.45) if (li % 2 == 1) else 0.0
                R_maj, R_min = 0.0040, 0.0014
                ring_v = []
                for mj in range(8):
                    a = (mj / 8.0) * 2 * math.pi
                    ca, sa = math.cos(a), math.sin(a)
                    dir_r = tang * (ca * 1.35) + (side_v * math.cos(twist) + up * math.sin(twist)) * (sa * 0.85)
                    norm_r = (-side_v * math.sin(twist) + up * math.cos(twist))
                    center_r = pos + dir_r * R_maj
                    sub_r = []
                    for mn in range(6):
                        b = (mn / 6.0) * 2 * math.pi
                        pt = center_r + (dir_r.normalized() * math.cos(b) + norm_r * math.sin(b)) * R_min
                        sub_r.append(bm_chain.verts.new(pt))
                    ring_v.append(sub_r)
                for mj in range(8):
                    mjn = (mj + 1) % 8
                    for mn in range(6):
                        mnn = (mn + 1) % 6
                        bm_chain.faces.new((ring_v[mj][mn], ring_v[mjn][mn], ring_v[mjn][mnn], ring_v[mj][mnn])).smooth = True

        fob_pos = anchor_c + Vector((0.004, -0.007, -0.028))
        bmesh.ops.create_icosphere(bm_chain, subdivisions=2, radius=0.0072, matrix=Matrix.Translation(fob_pos) @ Matrix.Diagonal((0.8, 0.6, 1.35, 1.0)))
        me_chain = bpy.data.meshes.new("Doyle_Watch_Chain")
        bm_chain.to_mesh(me_chain)
        bm_chain.free()
        obj_chain = bpy.data.objects.new("Doyle_Watch_Chain", me_chain)
        bpy.context.collection.objects.link(obj_chain)
        obj_chain.data.materials.append(mat_gold)
        set_smooth(obj_chain, True)

    # === 4. DEEP TOBACCO-BROWN SAVILE ROW HERRINGBONE TWEED JACKET + CRISP NOTCHED LAPELS ===
    jacket_open_top_z = neck_base.z

    def pred_jacket(c, n):
        max_z = neck_base.z + (0.018 if c.y >= chest_c.y - 0.02 else 0.006)
        if c.z > max_z or c.z < pelvis_c.z - 0.14:
            return False
        if is_on_hand(c, margin=0.024):
            return False
        if c.y < chest_c.y + 0.02:
            dz = max(0.0, jacket_open_top_z - c.z)
            open_half_w = 0.062 + 0.058 * math.sin(min(1.0, dz / 0.38) * math.pi * 0.55)
            if abs(c.x - neck_cx) < open_half_w:
                return False
        return True

    obj_jacket = extract_garment_shell(
        clean_mesh, mw, "Doyle_Tweed_Jacket", pred_jacket,
        inflate=0.016, smooth_iters=5, solidify_thick=0.005, subsurf_lvl=2, uv_scale=2.0,
    )
    if obj_jacket:
        obj_jacket.data.materials.append(mat_tweed)

    # Crisp Tailored Savile Row Notched Lapels (sharp bevel, NO Subsurf sausage rounding!)
    bm_lap = bmesh.new()
    for side in (-1.0, 1.0):
        # Two distinct tailored sections: upper collar stand + crisp angular notched lower lapel!
        lapel_ctrl = [
            # (t, x_in, z, y_ex, width)
            (0.00, side * 0.012, neck_base.z + 0.006,  0.066, 0.030),
            (0.16, side * 0.062, neck_base.z + 0.002,  0.016, 0.036),
            (0.32, side * 0.075, neck_base.z - 0.030, -0.022, 0.044),  # upper collar tip
            (0.38, side * 0.080, neck_base.z - 0.046, -0.026, 0.020),  # crisp V-notch indent!
            (0.42, side * 0.085, neck_base.z - 0.056, -0.028, 0.018),  # notch gorge inner
            (0.49, side * 0.094, neck_base.z - 0.082, -0.031, 0.064),  # crisp tailored lapel peak!
            (0.64, side * 0.106, neck_base.z - 0.145, -0.030, 0.058),
            (0.80, side * 0.114, neck_base.z - 0.225, -0.028, 0.044),
            (0.92, side * 0.116, neck_base.z - 0.295, -0.026, 0.024),
            (1.00, side * 0.114, neck_base.z - 0.355, -0.025, 0.008),
        ]
        rows_l = []
        for t, xi, zi, y_ex, lw in lapel_ctrl:
            if t < 0.20:
                p_in = Vector((neck_cx + xi, neck_cy + y_ex, zi))
                p_out = p_in + Vector((side * lw * 0.45, 0.015, -lw * 0.85))
            else:
                near = [p for p in clean_world_pts if abs(p.x - (neck_cx + xi)) < 0.038 and abs(p.z - zi) < 0.030]
                y_s = min((p.y for p in near), default=chest_front_y) - 0.020
                p_in = Vector((neck_cx + xi, y_s, zi))
                p_out = Vector((neck_cx + xi + side * lw, y_s + 0.016 * (lw / 0.06), zi + 0.004))
            p_mid = (p_in + p_out) * 0.5 + Vector((0.0, -0.004, 0.001))
            rows_l.append((bm_lap.verts.new(p_in), bm_lap.verts.new(p_mid), bm_lap.verts.new(p_out)))

        for i in range(len(rows_l) - 1):
            for a, b in [(0, 1), (1, 2)]:
                bm_lap.faces.new((rows_l[i][a], rows_l[i][b], rows_l[i + 1][b], rows_l[i + 1][a])).smooth = True

    me_lap = bpy.data.meshes.new("Doyle_Jacket_Lapels")
    bm_lap.to_mesh(me_lap)
    bm_lap.free()
    obj_lap = bpy.data.objects.new("Doyle_Jacket_Lapels", me_lap)
    bpy.context.collection.objects.link(obj_lap)
    obj_lap.data.materials.append(mat_tweed)
    assign_box_uv(obj_lap, scale=2.0)
    sol_l = obj_lap.modifiers.new("Solidify", "SOLIDIFY")
    sol_l.thickness = 0.0038
    bev_l = obj_lap.modifiers.new("Bevel", "BEVEL")
    bev_l.width = 0.0018
    bev_l.segments = 2
    set_smooth(obj_lap, True)

    # Flush welted breast pocket & neatly tucked ivory pocket square on left chest (+X)
    pk_z = chest_c.z + 0.145
    pk_x = neck_cx + 0.132
    pk_near = [p for p in clean_world_pts if abs(p.x - pk_x) < 0.032 and abs(p.z - pk_z) < 0.028]
    pk_y = min((p.y for p in pk_near), default=chest_front_y) - 0.0175
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(pk_x, pk_y, pk_z - 0.004))
    welt = bpy.context.active_object
    welt.scale = (0.062, 0.005, 0.010)
    welt.rotation_euler = Euler((math.radians(-10), math.radians(-8), math.radians(-18)), "XYZ")
    welt.data.materials.append(mat_tweed)
    assign_box_uv(welt, scale=2.0)

    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(pk_x, pk_y + 0.002, pk_z + 0.003))
    psq = bpy.context.active_object
    psq.scale = (0.050, 0.0022, 0.0065)
    psq.rotation_euler = Euler((math.radians(-10), math.radians(-8), math.radians(-18)), "XYZ")
    psq.data.materials.append(mat_shirt)
    set_smooth(psq, True)

    # === 5. MATCHING HERRINGBONE TWEED TROUSERS ===
    def pred_trousers(c, n):
        return c.z < pelvis_c.z + 0.06 and c.z > 0.08

    obj_trousers = extract_garment_shell(
        clean_mesh, mw, "Doyle_Trousers", pred_trousers,
        inflate=0.015, smooth_iters=5, solidify_thick=0.0045, subsurf_lvl=1, uv_scale=2.0,
    )
    if obj_trousers:
        obj_trousers.data.materials.append(mat_tweed)

    bpy.data.meshes.remove(clean_mesh)

    # === 6. CURVED BRIAR SMOKING PIPE + ETHEREAL FEATHERED SMOKE CURL ===
    pipe_anchor = (wrist_r * 0.25 + hand_r_tip * 0.75) + Vector((-0.008, -0.018, 0.022))
    build_smoking_pipe(pipe_anchor, mat_gold)

    return {
        "wrist_l": wrist_l,
        "wrist_r": wrist_r,
        "elbow_l": elbow_l,
        "elbow_r": elbow_r,
        "pelvis_c": pelvis_c,
        "chest_c": chest_c,
        "neck_top": neck_top,
        "pipe_anchor": pipe_anchor,
    }


def build_smoking_pipe(anchor_pos, mat_gold):
    mat_briar = make_pbr_material(
        "Pipe_Briar_Wood",
        os.path.join(PH_DIR, "american_walnut_veneer"),
        tint=(0.24, 0.085, 0.032),
        scale=6.0,
        roughness_mult=0.38,
        normal_strength=0.45,
        coat=0.80,
        coat_rough=0.12,
    )
    mat_stem = bpy.data.materials.new("Pipe_Vulcanite_Stem")
    bsdf_st = mat_stem.node_tree.nodes["Principled BSDF"]
    bsdf_st.inputs["Base Color"].default_value = (0.014, 0.014, 0.017, 1.0)
    bsdf_st.inputs["Roughness"].default_value = 0.14
    if "Coat Weight" in bsdf_st.inputs:
        bsdf_st.inputs["Coat Weight"].default_value = 0.85

    mat_ember = bpy.data.materials.new("Pipe_Ember")
    bsdf_e = mat_ember.node_tree.nodes["Principled BSDF"]
    bsdf_e.inputs["Base Color"].default_value = (0.04, 0.015, 0.008, 1.0)
    bsdf_e.inputs["Emission Color"].default_value = (1.0, 0.24, 0.03, 1.0)
    bsdf_e.inputs["Emission Strength"].default_value = 4.2

    pipe_root = bpy.data.objects.new("Doyle_Pipe_Root", None)
    bpy.context.collection.objects.link(pipe_root)
    pipe_root.location = anchor_pos
    pipe_root.rotation_euler = Euler((math.radians(-4), math.radians(10), math.radians(-16)), "XYZ")

    bm_bowl = bmesh.new()
    profile = [
        (0.000, -0.024), (0.015, -0.023), (0.023, -0.012), (0.0235, 0.012),
        (0.0215, 0.030), (0.0150, 0.030), (0.0135, 0.012), (0.000,  0.010),
    ]
    n_seg = 28
    rings = []
    for rad, z in profile:
        if rad == 0.0:
            rings.append([bm_bowl.verts.new(Vector((0, 0, z)))])
        else:
            rings.append([bm_bowl.verts.new(Vector((math.cos(a) * rad, math.sin(a) * rad, z))) for a in [i * 2 * math.pi / n_seg for i in range(n_seg)]])
    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        if len(r0) == 1:
            for k in range(n_seg):
                bm_bowl.faces.new((r0[0], r1[(k + 1) % n_seg], r1[k])).smooth = True
        elif len(r1) == 1:
            for k in range(n_seg):
                bm_bowl.faces.new((r0[k], r0[(k + 1) % n_seg], r1[0])).smooth = True
        else:
            for k in range(n_seg):
                kn = (k + 1) % n_seg
                bm_bowl.faces.new((r0[k], r0[kn], r1[kn], r1[k])).smooth = True

    me_bowl = bpy.data.meshes.new("Pipe_Bowl")
    bm_bowl.to_mesh(me_bowl)
    bm_bowl.free()
    obj_bowl = bpy.data.objects.new("Pipe_Bowl", me_bowl)
    bpy.context.collection.objects.link(obj_bowl)
    obj_bowl.parent = pipe_root
    obj_bowl.data.materials.append(mat_briar)
    assign_box_uv(obj_bowl, scale=12.0)
    set_smooth(obj_bowl, True)

    bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=10, radius=0.0135, location=(0, 0, 0.022))
    obj_emb = bpy.context.active_object
    obj_emb.scale = (1.0, 1.0, 0.25)
    obj_emb.parent = pipe_root
    obj_emb.data.materials.append(mat_ember)
    set_smooth(obj_emb, True)

    curve_data = bpy.data.curves.new("Pipe_Stem_Curve", type="CURVE")
    curve_data.dimensions = "3D"
    curve_data.bevel_depth = 0.0064
    curve_data.bevel_resolution = 8
    sp = curve_data.splines.new("BEZIER")
    pts_s = [Vector((0.016, 0.0, -0.012)), Vector((0.055, 0.0, -0.004)), Vector((0.100, 0.0, 0.024)), Vector((0.155, 0.0, 0.052))]
    sp.bezier_points.add(len(pts_s) - 1)
    for i, (pt, rad) in enumerate(zip(pts_s, [1.45, 1.08, 0.72, 0.45])):
        bp = sp.bezier_points[i]
        bp.co = pt
        bp.radius = rad
        bp.handle_left_type = "AUTO"
        bp.handle_right_type = "AUTO"
    obj_stem = bpy.data.objects.new("Pipe_Stem", curve_data)
    bpy.context.collection.objects.link(obj_stem)
    obj_stem.parent = pipe_root
    obj_stem.data.materials.append(mat_stem)

    bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.0088, depth=0.007, location=(0.046, 0.0, -0.006), rotation=(0, math.radians(78), 0))
    band = bpy.context.active_object
    band.parent = pipe_root
    band.data.materials.append(mat_gold)
    set_smooth(band, True)

    # Ethereal UV-feathered wisps of rising pipe smoke
    mat_smoke = bpy.data.materials.new("Pipe_Smoke_Gossamer")
    nt = mat_smoke.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    mix_sh = nt.nodes.new("ShaderNodeMixShader")
    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
    emit_sm = nt.nodes.new("ShaderNodeEmission")
    emit_sm.inputs["Color"].default_value = (0.82, 0.80, 0.84, 1.0)
    emit_sm.inputs["Strength"].default_value = 0.85

    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["UV"], sep.inputs["Vector"])

    ramp_u = nt.nodes.new("ShaderNodeValToRGB")
    ramp_u.color_ramp.interpolation = "B_SPLINE"
    ramp_u.color_ramp.elements[0].position = 0.08
    ramp_u.color_ramp.elements[0].color = (0, 0, 0, 1)
    el_uc = ramp_u.color_ramp.elements.new(0.50)
    el_uc.color = (1, 1, 1, 1)
    ramp_u.color_ramp.elements[-1].position = 0.92
    ramp_u.color_ramp.elements[-1].color = (0, 0, 0, 1)
    nt.links.new(sep.outputs["X"], ramp_u.inputs["Fac"])

    ramp_v = nt.nodes.new("ShaderNodeValToRGB")
    ramp_v.color_ramp.interpolation = "B_SPLINE"
    ramp_v.color_ramp.elements[0].position = 0.02
    ramp_v.color_ramp.elements[0].color = (0, 0, 0, 1)
    el_vc = ramp_v.color_ramp.elements.new(0.24)
    el_vc.color = (1, 1, 1, 1)
    ramp_v.color_ramp.elements[-1].position = 0.96
    ramp_v.color_ramp.elements[-1].color = (0, 0, 0, 1)
    nt.links.new(sep.outputs["Y"], ramp_v.inputs["Fac"])

    mp_sm = nt.nodes.new("ShaderNodeMapping")
    mp_sm.inputs["Scale"].default_value = (4.5, 1.8, 1.0)
    nt.links.new(tc.outputs["UV"], mp_sm.inputs["Vector"])
    n_sm = nt.nodes.new("ShaderNodeTexNoise")
    n_sm.inputs["Scale"].default_value = 3.2
    n_sm.inputs["Detail"].default_value = 5.0
    n_sm.inputs["Distortion"].default_value = 1.6
    nt.links.new(mp_sm.outputs["Vector"], n_sm.inputs["Vector"])

    ramp_n = nt.nodes.new("ShaderNodeValToRGB")
    ramp_n.color_ramp.elements[0].position = 0.34
    ramp_n.color_ramp.elements[0].color = (0, 0, 0, 1)
    ramp_n.color_ramp.elements[1].position = 0.74
    ramp_n.color_ramp.elements[1].color = (1, 1, 1, 1)
    nt.links.new(n_sm.outputs["Fac"], ramp_n.inputs["Fac"])

    m_uv = nt.nodes.new("ShaderNodeMath")
    m_uv.operation = "MULTIPLY"
    nt.links.new(ramp_u.outputs["Color"], m_uv.inputs[0])
    nt.links.new(ramp_v.outputs["Color"], m_uv.inputs[1])
    m_n = nt.nodes.new("ShaderNodeMath")
    m_n.operation = "MULTIPLY"
    nt.links.new(m_uv.outputs["Value"], m_n.inputs[0])
    nt.links.new(ramp_n.outputs["Color"], m_n.inputs[1])
    m_op = nt.nodes.new("ShaderNodeMath")
    m_op.operation = "MULTIPLY"
    m_op.inputs[1].default_value = 0.28
    nt.links.new(m_n.outputs["Value"], m_op.inputs[0])

    nt.links.new(m_op.outputs["Value"], mix_sh.inputs["Fac"])
    nt.links.new(transp.outputs["BSDF"], mix_sh.inputs[1])
    nt.links.new(emit_sm.outputs["Emission"], mix_sh.inputs[2])
    nt.links.new(mix_sh.outputs["Shader"], out.inputs["Surface"])

    bm_sm = bmesh.new()
    uv_sm = bm_sm.loops.layers.uv.verify()
    for rot_w, phase_w, w_mult in [(0.0, 0.0, 1.0), (0.8, 1.8, 0.85)]:
        sm_rows = []
        for i in range(22):
            t = i / 21.0
            z = 0.032 + t * 0.28
            x = 0.016 * math.sin(t * 6.5 + phase_w) * (t ** 0.8)
            y = 0.010 * math.cos(t * 5.0 + phase_w) * (t ** 0.8)
            hw = (0.010 + t * 0.036) * w_mult
            dx = math.cos(rot_w) * hw
            dy = math.sin(rot_w) * hw
            sm_rows.append((bm_sm.verts.new(Vector((x - dx, y - dy, z))), bm_sm.verts.new(Vector((x + dx, y + dy, z)))))
        for i in range(21):
            v0, v1 = i / 21.0, (i + 1) / 21.0
            f = bm_sm.faces.new((sm_rows[i][0], sm_rows[i][1], sm_rows[i + 1][1], sm_rows[i + 1][0]))
            f.smooth = True
            f.loops[0][uv_sm].uv = (0.0, v0)
            f.loops[1][uv_sm].uv = (1.0, v0)
            f.loops[2][uv_sm].uv = (1.0, v1)
            f.loops[3][uv_sm].uv = (0.0, v1)
    me_sm = bpy.data.meshes.new("Pipe_Smoke")
    bm_sm.to_mesh(me_sm)
    bm_sm.free()
    obj_sm = bpy.data.objects.new("Pipe_Smoke", me_sm)
    bpy.context.collection.objects.link(obj_sm)
    obj_sm.parent = pipe_root
    obj_sm.data.materials.append(mat_smoke)
    set_smooth(obj_sm, True)


# ---------------------------------------------------------------------------
# 6. Seamless Tufted Burgundy Leather Chesterfield Wingback Armchair
# ---------------------------------------------------------------------------

def build_chesterfield_armchair(pose_info):
    mat_leather = make_pbr_material(
        "Chair_Burgundy_Leather",
        os.path.join(PH_DIR, "leather_red_02"),
        tint=(0.24, 0.034, 0.028),
        scale=1.6,
        roughness_mult=0.78,
        normal_strength=1.35,
        coat=0.26,
        coat_rough=0.30,
        sat_mult=0.95,
        val_mult=0.68,
    )
    mat_walnut = make_pbr_material(
        "Chair_Dark_Walnut",
        os.path.join(PH_DIR, "american_walnut_veneer"),
        tint=(0.20, 0.10, 0.055),
        scale=1.5,
        roughness_mult=0.80,
        normal_strength=0.65,
        coat=0.06,
        coat_rough=0.38,
    )
    mat_brass = bpy.data.materials.new("Chair_Antique_Brass")
    bsdf_b = mat_brass.node_tree.nodes["Principled BSDF"]
    bsdf_b.inputs["Base Color"].default_value = (0.72, 0.52, 0.18, 1.0)
    bsdf_b.inputs["Metallic"].default_value = 0.94
    bsdf_b.inputs["Roughness"].default_value = 0.28

    root = bpy.data.objects.new("Chesterfield_Armchair", None)
    bpy.context.collection.objects.link(root)

    pelvis = pose_info["pelvis_c"]
    chair_y = pelvis.y + 0.22
    seat_z = pelvis.z - 0.10

    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, chair_y - 0.24, seat_z - 0.06))
    seat = bpy.context.active_object
    seat.scale = (0.72, 0.72, 0.16)
    bpy.ops.object.transform_apply(scale=True)
    bev = seat.modifiers.new("Bevel", "BEVEL")
    bev.width = 0.055
    bev.segments = 4
    seat.modifiers.new("Subsurf", "SUBSURF").render_levels = 2
    seat.data.materials.append(mat_leather)
    assign_box_uv(seat, scale=1.8)
    set_smooth(seat, True)
    seat.parent = root

    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, chair_y - 0.20, seat_z - 0.20))
    apron = bpy.context.active_object
    apron.scale = (0.78, 0.74, 0.16)
    bpy.ops.object.transform_apply(scale=True)
    apron.data.materials.append(mat_leather)
    assign_box_uv(apron, scale=1.8)
    apron.parent = root

    for sx in (-0.34, 0.34):
        for sy in (chair_y - 0.52, chair_y + 0.12):
            bpy.ops.mesh.primitive_cylinder_add(vertices=18, radius=0.032, depth=max(0.18, seat_z - 0.22), location=(sx, sy, (seat_z - 0.22) * 0.5))
            leg = bpy.context.active_object
            leg.data.materials.append(mat_walnut)
            set_smooth(leg, True)
            leg.parent = root

    bm_shell = bmesh.new()
    nu, nv = 48, 34
    back_z0 = seat_z - 0.04
    back_h = 0.88
    back_y0 = chair_y + 0.10

    tuft_centers = [
        (0.32, 0.25), (0.50, 0.25), (0.68, 0.25),
        (0.41, 0.46), (0.59, 0.46),
        (0.32, 0.67), (0.50, 0.67), (0.68, 0.67),
        (0.41, 0.84), (0.59, 0.84),
    ]

    def wingback_point(u, v, is_outer=False):
        s = (u - 0.5) * 2.0
        abs_s = abs(s)
        sgn = -1.0 if s < 0 else 1.0
        flare = 0.42 + 0.13 * math.sin(min(1.0, v * 1.15) * math.pi * 0.78)
        crest_dip = 0.065 * math.cos(s * math.pi * 0.5) + 0.028 * (abs_s ** 2.5) * math.sin(v * math.pi)
        wing_drop = 0.10 * max(0.0, (abs_s - 0.72) / 0.28) ** 1.5
        z = back_z0 + v * (back_h + crest_dip - wing_drop)

        if abs_s <= 0.62:
            t_c = abs_s / 0.62
            x = sgn * t_c * (flare * 0.86)
            y_base = back_y0 + v * 0.13 - 0.045 * (1.0 - t_c * t_c)
        else:
            t_w = (abs_s - 0.62) / 0.38
            ang_w = t_w * math.pi * 0.52
            x = sgn * (flare * 0.86 + math.sin(ang_w) * (flare * 0.26))
            wing_depth = 0.22 + 0.18 * math.sin(min(1.0, v * 1.12) * math.pi * 0.82)
            y_base = (back_y0 + v * 0.13) - (1.0 - math.cos(ang_w)) * wing_depth

        dimple = 0.0
        if not is_outer and abs_s < 0.75:
            puff = -0.036 * math.sin(v * math.pi) ** 0.6 * math.cos((abs_s / 0.75) * math.pi * 0.5)
            for cu, cv in tuft_centers:
                d = math.hypot((u - cu) * 1.35, (v - cv) * 1.05)
                if d < 0.125:
                    dimple += 0.042 * (math.cos((d / 0.125) * math.pi * 0.5) ** 2.4)
            y_base += puff + dimple

        if is_outer:
            rad_dir = Vector((sgn * (0.28 + 0.65 * abs_s), 0.90 - 0.50 * max(0.0, abs_s - 0.62), 0.0)).normalized()
            return Vector((x, y_base, z)) + rad_dir * 0.095
        return Vector((x, y_base, z))

    grid_in, grid_out = [], []
    for iv in range(nv):
        v = iv / (nv - 1.0)
        r_in, r_out = [], []
        for iu in range(nu):
            u = iu / (nu - 1.0)
            r_in.append(bm_shell.verts.new(wingback_point(u, v, is_outer=False)))
            r_out.append(bm_shell.verts.new(wingback_point(u, v, is_outer=True)))
        grid_in.append(r_in)
        grid_out.append(r_out)

    for iv in range(nv - 1):
        for iu in range(nu - 1):
            bm_shell.faces.new((grid_in[iv][iu], grid_in[iv][iu + 1], grid_in[iv + 1][iu + 1], grid_in[iv + 1][iu])).smooth = True
            bm_shell.faces.new((grid_out[iv][iu + 1], grid_out[iv][iu], grid_out[iv + 1][iu], grid_out[iv + 1][iu + 1])).smooth = True
    for iu in range(nu - 1):
        bm_shell.faces.new((grid_in[-1][iu], grid_in[-1][iu + 1], grid_out[-1][iu + 1], grid_out[-1][iu])).smooth = True
        bm_shell.faces.new((grid_out[0][iu], grid_out[0][iu + 1], grid_in[0][iu + 1], grid_in[0][iu])).smooth = True
    for iv in range(nv - 1):
        bm_shell.faces.new((grid_out[iv][0], grid_in[iv][0], grid_in[iv + 1][0], grid_out[iv + 1][0])).smooth = True
        bm_shell.faces.new((grid_in[iv][-1], grid_out[iv][-1], grid_out[iv + 1][-1], grid_in[iv + 1][-1])).smooth = True

    me_shell = bpy.data.meshes.new("Chair_Wingback_Shell")
    bm_shell.to_mesh(me_shell)
    bm_shell.free()
    obj_shell = bpy.data.objects.new("Chair_Wingback_Shell", me_shell)
    bpy.context.collection.objects.link(obj_shell)
    obj_shell.data.materials.append(mat_leather)
    assign_box_uv(obj_shell, scale=1.8)
    obj_shell.modifiers.new("Subsurf", "SUBSURF").render_levels = 2
    set_smooth(obj_shell, True)
    obj_shell.parent = root

    for idx_t, (cu, cv) in enumerate(tuft_centers):
        p_t = wingback_point(cu, cv, is_outer=False)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=14, ring_count=10, radius=0.0135, location=p_t + Vector((0, -0.004, 0)))
        btn = bpy.context.active_object
        btn.scale = (1.0, 0.50, 1.0)
        btn.data.materials.append(mat_leather)
        set_smooth(btn, True)
        btn.parent = root

    bm_studs = bmesh.new()
    for side, u_edge in [(-1.0, 0.0), (1.0, 1.0)]:
        for iv in range(3, nv - 2, 2):
            v = iv / (nv - 1.0)
            p_in = wingback_point(u_edge, v, is_outer=False)
            p_out = wingback_point(u_edge, v, is_outer=True)
            p_stud = p_in * 0.62 + p_out * 0.38 + Vector((0, -0.008, 0))
            bmesh.ops.create_uvsphere(bm_studs, u_segments=10, v_segments=8, radius=0.0055, matrix=Matrix.Translation(p_stud))

        arm_z = seat_z + 0.27
        arm_x = side * 0.43
        bpy.ops.mesh.primitive_cylinder_add(vertices=28, radius=0.095, depth=0.66, location=(arm_x, chair_y - 0.16, arm_z), rotation=(math.radians(90), 0, 0))
        arm_roll = bpy.context.active_object
        arm_roll.data.materials.append(mat_leather)
        assign_box_uv(arm_roll, scale=1.8)
        bev_a = arm_roll.modifiers.new("Bevel", "BEVEL")
        bev_a.width = 0.025
        bev_a.segments = 3
        arm_roll.modifiers.new("Subsurf", "SUBSURF").render_levels = 2
        set_smooth(arm_roll, True)
        arm_roll.parent = root

        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(arm_x, chair_y - 0.17, arm_z - 0.22))
        arm_side = bpy.context.active_object
        arm_side.scale = (0.14, 0.62, 0.38)
        bpy.ops.object.transform_apply(scale=True)
        arm_side.data.materials.append(mat_leather)
        assign_box_uv(arm_side, scale=1.8)
        arm_side.parent = root

        for k in range(10):
            a = math.radians(-45 + k * 25)
            sx_p = arm_x + math.cos(a) * 0.072 * side
            sz_p = arm_z + math.sin(a) * 0.072
            sy_p = chair_y - 0.495
            bmesh.ops.create_uvsphere(bm_studs, u_segments=10, v_segments=8, radius=0.0055, matrix=Matrix.Translation(Vector((sx_p, sy_p, sz_p))))

    me_studs = bpy.data.meshes.new("Chair_Brass_Studs")
    bm_studs.to_mesh(me_studs)
    bm_studs.free()
    obj_studs = bpy.data.objects.new("Chair_Brass_Studs", me_studs)
    bpy.context.collection.objects.link(obj_studs)
    obj_studs.data.materials.append(mat_brass)
    set_smooth(obj_studs, True)
    obj_studs.parent = root

    return root


# ---------------------------------------------------------------------------
# 7. Windlesham 1927 Hero Study Backdrop (Camera-Only Window Sky -> Zero Blue Spill on Mantel!)
# ---------------------------------------------------------------------------

def append_polyhaven_books():
    loaded_books = []
    for mod_id in ("book_encyclopedia_set_01", "decorative_book_set_01"):
        bpath = os.path.join(PH_DIR, mod_id, f"{mod_id}.blend")
        if not os.path.exists(bpath):
            continue
        with bpy.data.libraries.load(bpath, link=False) as (data_from, data_to):
            data_to.objects = [n for n in data_from.objects if "book" in n.lower() or "encyc" in n.lower() or "cata" in n.lower()][:24]
        for obj in data_to.objects:
            if obj and obj.type == "MESH":
                bpy.context.collection.objects.link(obj)
                obj.location = (10.0, 10.0, -5.0)
                loaded_books.append(obj)
    return loaded_books


def build_looktest_study_backdrop():
    # Deep warm espresso walnut (matte-satin, warm mahogany stain!)
    mat_walnut = make_pbr_material(
        "Study_Dark_Walnut",
        os.path.join(PH_DIR, "american_walnut_veneer"),
        tint=(0.11, 0.052, 0.025),
        scale=1.2,
        roughness_mult=0.92,
        normal_strength=0.95,
        coat=0.02,
        coat_rough=0.45,
        val_mult=0.68,
    )
    mat_stone = make_pbr_material(
        "Study_Fireplace_Stone",
        os.path.join(PH_DIR, "medieval_blocks_05"),
        tint=(0.30, 0.21, 0.14),
        scale=1.2,
        roughness_mult=1.10,
        normal_strength=1.50,
    )
    mat_wall = bpy.data.materials.new("Study_Green_Wallpaper")
    bsdf_w = mat_wall.node_tree.nodes["Principled BSDF"]
    bsdf_w.inputs["Base Color"].default_value = (0.015, 0.038, 0.025, 1.0)
    bsdf_w.inputs["Roughness"].default_value = 0.88

    mat_brass = bpy.data.materials.new("Study_Brass")
    bsdf_br = mat_brass.node_tree.nodes["Principled BSDF"]
    bsdf_br.inputs["Base Color"].default_value = (0.76, 0.56, 0.20, 1.0)
    bsdf_br.inputs["Metallic"].default_value = 0.94
    bsdf_br.inputs["Roughness"].default_value = 0.26

    # Floor & Walls
    bpy.ops.mesh.primitive_plane_add(size=8.0, location=(0.0, 0.5, 0.0))
    bpy.context.active_object.data.materials.append(mat_walnut)

    bpy.ops.mesh.primitive_plane_add(size=7.0, location=(0.0, 2.25, 1.8), rotation=(math.radians(90), 0, 0))
    bpy.context.active_object.data.materials.append(mat_wall)

    bpy.ops.mesh.primitive_plane_add(size=6.0, location=(-1.85, 0.4, 1.8), rotation=(math.radians(90), 0, math.radians(90)))
    bpy.context.active_object.data.materials.append(mat_walnut)

    # 1. CARVED DARK MAHOGANY/WALNUT & STONE FIREPLACE WITH WARM GOLDEN FLAMES IN LEFT FRAME!
    fp_root = bpy.data.objects.new("Study_Fireplace", None)
    bpy.context.collection.objects.link(fp_root)
    fp_root.location = (-1.00, 0.48, 0.0)
    fp_root.rotation_euler = Euler((0, 0, math.radians(-45)), "XYZ")

    def fp_box(name, loc, scale, mat, bevel_w=0.008):
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc)
        o = bpy.context.active_object
        o.name = name
        o.scale = scale
        bpy.ops.object.transform_apply(scale=True)
        o.data.materials.append(mat)
        assign_box_uv(o, scale=1.2)
        if bevel_w > 0:
            bv = o.modifiers.new("Bevel", "BEVEL")
            bv.width = bevel_w
            bv.segments = 2
        o.parent = fp_root
        return o

    fp_box("FP_HearthBase", (0.04, 0.0, 0.22), (0.62, 1.32, 0.44), mat_stone, bevel_w=0.012)
    fp_box("FP_BackStone", (-0.28, 0.0, 0.85), (0.18, 1.05, 1.15), mat_stone)
    fp_box("FP_SideStone_L", (0.02, -0.46, 0.82), (0.55, 0.20, 1.10), mat_stone)
    fp_box("FP_SideStone_R", (0.02,  0.46, 0.82), (0.55, 0.20, 1.10), mat_stone)
    fp_box("FP_TopStone", (0.02, 0.0, 1.30), (0.55, 1.12, 0.18), mat_stone)
    fp_box("FP_Pilaster_L", (0.28, -0.60, 0.78), (0.14, 0.16, 1.56), mat_walnut, bevel_w=0.014)
    fp_box("FP_Pilaster_R", (0.28,  0.60, 0.78), (0.14, 0.16, 1.56), mat_walnut, bevel_w=0.014)
    fp_box("FP_Frieze", (0.28, 0.0, 1.44), (0.16, 1.42, 0.22), mat_walnut, bevel_w=0.012)
    fp_box("FP_Molding", (0.31, 0.0, 1.54), (0.22, 1.48, 0.055), mat_walnut, bevel_w=0.010)
    fp_box("FP_MantelShelf", (0.35, 0.0, 1.60), (0.34, 1.60, 0.068), mat_walnut, bevel_w=0.012)

    mat_char = bpy.data.materials.new("FP_Charred_Wood")
    bsdf_ch = mat_char.node_tree.nodes["Principled BSDF"]
    bsdf_ch.inputs["Base Color"].default_value = (0.025, 0.015, 0.010, 1.0)
    bsdf_ch.inputs["Roughness"].default_value = 0.92
    bsdf_ch.inputs["Emission Color"].default_value = (1.0, 0.24, 0.02, 1.0)
    bsdf_ch.inputs["Emission Strength"].default_value = 0.85

    mat_embers = bpy.data.materials.new("FP_Glowing_Embers")
    nt_e = mat_embers.node_tree
    bsdf_em = nt_e.nodes["Principled BSDF"]
    bsdf_em.inputs["Base Color"].default_value = (0.04, 0.01, 0.005, 1.0)
    n_em = nt_e.nodes.new("ShaderNodeTexNoise")
    n_em.inputs["Scale"].default_value = 18.0
    ramp_e = nt_e.nodes.new("ShaderNodeValToRGB")
    ramp_e.color_ramp.elements[0].position = 0.30
    ramp_e.color_ramp.elements[0].color = (0.05, 0.005, 0.0, 1.0)
    ramp_e.color_ramp.elements[1].position = 0.70
    ramp_e.color_ramp.elements[1].color = (1.0, 0.26, 0.02, 1.0)
    nt_e.links.new(n_em.outputs["Fac"], ramp_e.inputs["Fac"])
    nt_e.links.new(ramp_e.outputs["Color"], bsdf_em.inputs["Emission Color"])
    bsdf_em.inputs["Emission Strength"].default_value = 12.0

    bpy.ops.mesh.primitive_uv_sphere_add(segments=18, ring_count=12, radius=0.28, location=(0.02, 0.0, 0.48))
    emb = bpy.context.active_object
    emb.scale = (0.75, 1.15, 0.32)
    emb.data.materials.append(mat_embers)
    set_smooth(emb, True)
    emb.parent = fp_root

    for loc_l, rot_l in [
        ((0.02, -0.06, 0.56), (math.radians(82), math.radians(12), math.radians(15))),
        ((0.06,  0.07, 0.58), (math.radians(-76), math.radians(-10), math.radians(-22))),
        ((-0.02, 0.02, 0.65), (math.radians(78), math.radians(24), math.radians(38))),
    ]:
        bpy.ops.mesh.primitive_cylinder_add(vertices=14, radius=0.052, depth=0.46, location=loc_l, rotation=rot_l)
        lg = bpy.context.active_object
        lg.data.materials.append(mat_char)
        set_smooth(lg, True)
        lg.parent = fp_root

    # Soft golden-amber feathered flames (rich amber-orange gradient — never blown-out flat white!)
    mat_flame = bpy.data.materials.new("FP_Flame_Mat")
    nt_f = mat_flame.node_tree
    nt_f.nodes.clear()
    out_f = nt_f.nodes.new("ShaderNodeOutputMaterial")
    add_sh = nt_f.nodes.new("ShaderNodeAddShader")
    transp_f = nt_f.nodes.new("ShaderNodeBsdfTransparent")
    emit_f = nt_f.nodes.new("ShaderNodeEmission")
    tc_f = nt_f.nodes.new("ShaderNodeTexCoord")
    sep_f = nt_f.nodes.new("ShaderNodeSeparateXYZ")
    nt_f.links.new(tc_f.outputs["UV"], sep_f.inputs["Vector"])

    ramp_fc = nt_f.nodes.new("ShaderNodeValToRGB")
    ramp_fc.color_ramp.elements[0].position = 0.08
    ramp_fc.color_ramp.elements[0].color = (1.0, 0.68, 0.16, 1.0)
    el_mid = ramp_fc.color_ramp.elements.new(0.45)
    el_mid.color = (1.0, 0.22, 0.02, 1.0)
    ramp_fc.color_ramp.elements[-1].position = 0.90
    ramp_fc.color_ramp.elements[-1].color = (0.0, 0.0, 0.0, 1.0)
    nt_f.links.new(sep_f.outputs["Y"], ramp_fc.inputs["Fac"])

    ramp_fu = nt_f.nodes.new("ShaderNodeValToRGB")
    ramp_fu.color_ramp.interpolation = "B_SPLINE"
    ramp_fu.color_ramp.elements[0].position = 0.05
    ramp_fu.color_ramp.elements[0].color = (0, 0, 0, 1)
    el_fuc = ramp_fu.color_ramp.elements.new(0.50)
    el_fuc.color = (1, 1, 1, 1)
    ramp_fu.color_ramp.elements[-1].position = 0.95
    ramp_fu.color_ramp.elements[-1].color = (0, 0, 0, 1)
    nt_f.links.new(sep_f.outputs["X"], ramp_fu.inputs["Fac"])

    n_fl = nt_f.nodes.new("ShaderNodeTexNoise")
    n_fl.inputs["Scale"].default_value = 5.0
    n_fl.inputs["Detail"].default_value = 5.0
    nt_f.links.new(tc_f.outputs["Generated"], n_fl.inputs["Vector"])

    m_f1 = nt_f.nodes.new("ShaderNodeMath")
    m_f1.operation = "MULTIPLY"
    nt_f.links.new(n_fl.outputs["Fac"], m_f1.inputs[0])
    nt_f.links.new(ramp_fu.outputs["Color"], m_f1.inputs[1])

    m_fl = nt_f.nodes.new("ShaderNodeMath")
    m_fl.operation = "MULTIPLY"
    m_fl.inputs[1].default_value = 9.5
    nt_f.links.new(m_f1.outputs["Value"], m_fl.inputs[0])

    nt_f.links.new(ramp_fc.outputs["Color"], emit_f.inputs["Color"])
    nt_f.links.new(m_fl.outputs["Value"], emit_f.inputs["Strength"])
    nt_f.links.new(transp_f.outputs["BSDF"], add_sh.inputs[0])
    nt_f.links.new(emit_f.outputs["Emission"], add_sh.inputs[1])
    nt_f.links.new(add_sh.outputs["Shader"], out_f.inputs["Surface"])

    rng_f = random.Random(77)
    for fi in range(8):
        bm_fl = bmesh.new()
        uv_fl = bm_fl.loops.layers.uv.verify()
        fx = rng_f.uniform(-0.04, 0.12)
        fy = rng_f.uniform(-0.20, 0.20)
        fh = rng_f.uniform(0.38, 0.62)
        fw = rng_f.uniform(0.08, 0.15)
        rows = []
        for s in range(9):
            t = s / 8.0
            z = 0.54 + t * fh
            w_cur = fw * math.sin(t * math.pi) ** 0.72 * (1.0 - 0.55 * t)
            sway = 0.045 * math.sin(t * 4.5 + fi)
            rows.append((
                bm_fl.verts.new(Vector((fx + sway * 0.4, fy - w_cur + sway, z))),
                bm_fl.verts.new(Vector((fx + sway * 0.4, fy + w_cur + sway, z))),
            ))
        for s in range(8):
            v0, v1 = s / 8.0, (s + 1) / 8.0
            f = bm_fl.faces.new((rows[s][0], rows[s][1], rows[s + 1][1], rows[s + 1][0]))
            f.smooth = True
            f.loops[0][uv_fl].uv = (0.0, v0)
            f.loops[1][uv_fl].uv = (1.0, v0)
            f.loops[2][uv_fl].uv = (1.0, v1)
            f.loops[3][uv_fl].uv = (0.0, v1)
        me_fl = bpy.data.meshes.new(f"FP_Flame_{fi}")
        bm_fl.to_mesh(me_fl)
        bm_fl.free()
        o_fl = bpy.data.objects.new(f"FP_Flame_{fi}", me_fl)
        bpy.context.collection.objects.link(o_fl)
        o_fl.data.materials.append(mat_flame)
        o_fl.parent = fp_root

    # 2. FLOOR-TO-CEILING WALNUT BOOKCASE + CC0 POLY HAVEN BOOKS + GREEN BANKER'S LAMP
    bc_y = 2.02
    for sx in (-1.35, -0.55, 0.25, 0.90):
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(sx, bc_y, 1.40))
        v_p = bpy.context.active_object
        v_p.scale = (0.045, 0.34, 2.80)
        bpy.ops.object.transform_apply(scale=True)
        v_p.data.materials.append(mat_walnut)
        assign_box_uv(v_p, scale=1.2)

    book_protos = append_polyhaven_books()
    rng_b = random.Random(1891)
    spine_mats = []
    for idx_c, col_rgb in enumerate([
        (0.16, 0.025, 0.025), (0.025, 0.10, 0.045), (0.025, 0.045, 0.12),
        (0.20, 0.12, 0.035), (0.10, 0.045, 0.025), (0.14, 0.075, 0.035),
    ]):
        m = bpy.data.materials.new(f"Book_Leather_{idx_c}")
        b = m.node_tree.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value = (*col_rgb, 1.0)
        b.inputs["Roughness"].default_value = 0.58
        spine_mats.append(m)

    for sz in (0.45, 0.85, 1.25, 1.65, 2.05):
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(-0.22, bc_y, sz))
        sh = bpy.context.active_object
        sh.scale = (2.30, 0.34, 0.036)
        bpy.ops.object.transform_apply(scale=True)
        sh.data.materials.append(mat_walnut)
        assign_box_uv(sh, scale=1.2)

        x_cur = -1.28
        while x_cur < 0.82:
            if abs(x_cur - (-0.55)) < 0.05 or abs(x_cur - 0.25) < 0.05:
                x_cur += 0.08
                continue
            if book_protos and rng_b.random() < 0.35:
                proto = rng_b.choice(book_protos)
                inst = proto.copy()
                bpy.context.collection.objects.link(inst)
                sc = rng_b.uniform(0.85, 1.15)
                inst.scale = (sc, sc, sc)
                inst.location = (x_cur + 0.03, bc_y - 0.02, sz + 0.02)
                inst.rotation_euler = Euler((0, 0, rng_b.uniform(-0.15, 0.15)), "XYZ")
                x_cur += rng_b.uniform(0.055, 0.095)
            else:
                bw_book = rng_b.uniform(0.024, 0.052)
                bh_book = rng_b.uniform(0.20, 0.31)
                bd_book = rng_b.uniform(0.17, 0.23)
                lean = rng_b.uniform(-0.07, 0.07) if rng_b.random() < 0.2 else 0.0
                bpy.ops.mesh.primitive_cube_add(
                    size=1.0,
                    location=(x_cur + bw_book * 0.5, bc_y - 0.03 + rng_b.uniform(-0.02, 0.02), sz + 0.018 + bh_book * 0.5),
                    rotation=(0, lean, 0),
                )
                bk = bpy.context.active_object
                bk.scale = (bw_book, bd_book, bh_book)
                bpy.ops.object.transform_apply(scale=True)
                bk.data.materials.append(rng_b.choice(spine_mats))
                x_cur += bw_book + 0.004

    # Glowing Emerald-Green Banker's Lamp positioned cleanly visible between fireplace & Doyle!
    lamp_x, lamp_y, lamp_z = -0.58, 1.50, 0.96
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(lamp_x - 0.05, lamp_y, lamp_z - 0.03))
    desk = bpy.context.active_object
    desk.scale = (0.85, 0.55, 0.05)
    bpy.ops.object.transform_apply(scale=True)
    desk.data.materials.append(mat_walnut)

    bpy.ops.mesh.primitive_cylinder_add(vertices=20, radius=0.075, depth=0.025, location=(lamp_x, lamp_y, lamp_z + 0.01))
    bpy.context.active_object.data.materials.append(mat_brass)
    bpy.ops.mesh.primitive_cylinder_add(vertices=14, radius=0.012, depth=0.30, location=(lamp_x, lamp_y, lamp_z + 0.16))
    bpy.context.active_object.data.materials.append(mat_brass)

    mat_emerald = bpy.data.materials.new("Lamp_Emerald_Glass")
    bsdf_eg = mat_emerald.node_tree.nodes["Principled BSDF"]
    bsdf_eg.inputs["Base Color"].default_value = (0.03, 0.30, 0.11, 1.0)
    bsdf_eg.inputs["Roughness"].default_value = 0.16
    bsdf_eg.inputs["Emission Color"].default_value = (0.10, 0.65, 0.24, 1.0)
    bsdf_eg.inputs["Emission Strength"].default_value = 5.5

    bpy.ops.mesh.primitive_cylinder_add(vertices=20, radius=0.072, depth=0.22, location=(lamp_x, lamp_y, lamp_z + 0.32), rotation=(0, math.radians(90), math.radians(15)))
    shade = bpy.context.active_object
    shade.scale = (0.65, 1.0, 1.0)
    shade.data.materials.append(mat_emerald)
    set_smooth(shade, True)

    bpy.ops.object.light_add(type="POINT", location=(lamp_x, lamp_y - 0.02, lamp_z + 0.25))
    l_lamp = bpy.context.active_object
    l_lamp.data.energy = 14.0
    l_lamp.data.color = (1.0, 0.78, 0.38)
    l_lamp.data.shadow_soft_size = 0.06

    # 3. RAINY MULLIONED EDWARDIAN WINDOW (Camera-Ray ONLY Emission -> Zero Blue Spill on Mantel!)
    win_x, win_y = 1.24, 1.64
    mat_night = bpy.data.materials.new("Window_Rainy_Night")
    nt_n = mat_night.node_tree
    nt_n.nodes.clear()
    out_n = nt_n.nodes.new("ShaderNodeOutputMaterial")
    mix_cam = nt_n.nodes.new("ShaderNodeMixShader")
    lp_n = nt_n.nodes.new("ShaderNodeLightPath")
    holdout_dark = nt_n.nodes.new("ShaderNodeBsdfDiffuse")
    holdout_dark.inputs["Color"].default_value = (0.0, 0.0, 0.0, 1.0)
    emit_n = nt_n.nodes.new("ShaderNodeEmission")

    tc_n = nt_n.nodes.new("ShaderNodeTexCoord")
    sep_n = nt_n.nodes.new("ShaderNodeSeparateXYZ")
    nt_n.links.new(tc_n.outputs["Generated"], sep_n.inputs["Vector"])
    ramp_sky = nt_n.nodes.new("ShaderNodeValToRGB")
    ramp_sky.color_ramp.elements[0].position = 0.08
    ramp_sky.color_ramp.elements[0].color = (0.018, 0.048, 0.105, 1.0)
    ramp_sky.color_ramp.elements[1].position = 0.88
    ramp_sky.color_ramp.elements[1].color = (0.075, 0.165, 0.295, 1.0)
    nt_n.links.new(sep_n.outputs["Y"], ramp_sky.inputs["Fac"])

    mp_r = nt_n.nodes.new("ShaderNodeMapping")
    mp_r.inputs["Rotation"].default_value = (0, 0, math.radians(-10))
    mp_r.inputs["Scale"].default_value = (44.0, 3.2, 1.0)
    nt_n.links.new(tc_n.outputs["Generated"], mp_r.inputs["Vector"])
    n_rain = nt_n.nodes.new("ShaderNodeTexNoise")
    n_rain.inputs["Scale"].default_value = 3.2
    n_rain.inputs["Detail"].default_value = 4.0
    nt_n.links.new(mp_r.outputs["Vector"], n_rain.inputs["Vector"])
    mix_r = nt_n.nodes.new("ShaderNodeMix")
    mix_r.data_type = "RGBA"
    mix_r.blend_type = "ADD"
    mix_r.inputs[7].default_value = (0.18, 0.30, 0.48, 1.0)
    nt_n.links.new(ramp_sky.outputs["Color"], mix_r.inputs[6])
    nt_n.links.new(n_rain.outputs["Fac"], mix_r.inputs["Factor"])
    nt_n.links.new(mix_r.outputs[2], emit_n.inputs["Color"])
    emit_n.inputs["Strength"].default_value = 1.65

    # Only illuminate camera rays directly -> crisp blue window bokeh with ZERO unwanted spill across room!
    nt_n.links.new(lp_n.outputs["Is Camera Ray"], mix_cam.inputs["Fac"])
    nt_n.links.new(holdout_dark.outputs["BSDF"], mix_cam.inputs[1])
    nt_n.links.new(emit_n.outputs["Emission"], mix_cam.inputs[2])
    nt_n.links.new(mix_cam.outputs["Shader"], out_n.inputs["Surface"])

    bpy.ops.mesh.primitive_plane_add(size=1.0, location=(win_x, win_y + 0.08, 1.55), rotation=(math.radians(90), 0, math.radians(-30)))
    sky_p = bpy.context.active_object
    sky_p.scale = (1.60, 2.25, 1.0)
    sky_p.data.materials.append(mat_night)

    win_root = bpy.data.objects.new("Study_Window_Frame", None)
    bpy.context.collection.objects.link(win_root)
    win_root.location = (win_x, win_y, 1.55)
    win_root.rotation_euler = Euler((0, 0, math.radians(-30)), "XYZ")

    for mx in (-0.65, -0.22, 0.21, 0.64):
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(mx, -0.02, 0.0))
        bar = bpy.context.active_object
        bar.scale = (0.036 if abs(mx) < 0.5 else 0.08, 0.06, 2.18)
        bpy.ops.object.transform_apply(scale=True)
        bar.data.materials.append(mat_walnut)
        bar.parent = win_root
    for mz in (-0.85, -0.32, 0.22, 0.76):
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, -0.02, mz))
        bar = bpy.context.active_object
        bar.scale = (1.35, 0.06, 0.034 if abs(mz) < 0.7 else 0.08)
        bpy.ops.object.transform_apply(scale=True)
        bar.data.materials.append(mat_walnut)
        bar.parent = win_root


# ---------------------------------------------------------------------------
# 8. Chiaroscuro Cinema Lighting, 54mm Portrait Camera, Cycles Metal GPU
# ---------------------------------------------------------------------------

def setup_lighting_camera_and_render(rig, eye_pairs, cam_loc, render_path, samples=224):
    scene = bpy.context.scene

    world = bpy.data.worlds.new("Windlesham_World")
    scene.world = world
    nt = world.node_tree
    nt.nodes.clear()
    w_out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 0.025
    if os.path.exists(HDRI_PATH):
        env = nt.nodes.new("ShaderNodeTexEnvironment")
        env.image = load_image(HDRI_PATH, "Linear Rec.709")
        nt.links.new(env.outputs["Color"], bg.inputs["Color"])
    else:
        bg.inputs["Color"].default_value = (0.01, 0.015, 0.025, 1.0)
    nt.links.new(bg.outputs["Background"], w_out.inputs["Surface"])

    eye_mid = (eye_pairs[0][0].matrix_world.translation + eye_pairs[1][0].matrix_world.translation) * 0.5
    head_w = rig.matrix_world @ rig.pose.bones["head"].head

    def add_area_light(name, loc, target, energy, color, size_x, size_y, spread_deg=60):
        bpy.ops.object.light_add(type="AREA", location=loc)
        l = bpy.context.active_object
        l.name = name
        l.data.shape = "RECTANGLE"
        l.data.size = size_x
        l.data.size_y = size_y
        l.data.energy = energy
        l.data.color = color
        if hasattr(l.data, "spread"):
            l.data.spread = math.radians(spread_deg)
        l.rotation_euler = (target - Vector(loc)).normalized().to_track_quat("-Z", "Y").to_euler()
        return l

    # 1. REMBRANDT SIDE-KEY WARM FIRELIGHT (Camera-Left, 2400K golden-amber -> rich 3D facial chiaroscuro!)
    add_area_light(
        "Key_Firelight_Warm",
        loc=(-1.38, -0.22, 0.94),
        target=eye_mid + Vector((0.02, 0.0, -0.10)),
        energy=68.0,
        color=(1.0, 0.45, 0.13),
        size_x=0.56,
        size_y=0.68,
        spread_deg=72,
    )

    # 2. HEARTH FIREBOX POINT GLOW + WARM MANTEL UPLIGHT (gives carved walnut mantel rich warm mahogany tone!)
    bpy.ops.object.light_add(type="POINT", location=(-0.86, 0.42, 0.72))
    p_fire = bpy.context.active_object
    p_fire.name = "Hearth_Point_Glow"
    p_fire.data.energy = 46.0
    p_fire.data.color = (1.0, 0.35, 0.06)
    p_fire.data.shadow_soft_size = 0.16

    bpy.ops.object.light_add(type="POINT", location=(-0.82, 0.24, 1.32))
    p_mantel = bpy.context.active_object
    p_mantel.name = "Mantel_Warm_Uplight"
    p_mantel.data.energy = 12.0
    p_mantel.data.color = (1.0, 0.42, 0.09)
    p_mantel.data.shadow_soft_size = 0.20

    # 3. TIGHT COOL MOONLIT BACK-RIM LIGHT (ONLY kisses Doyle's right hair/ear/chair — ZERO spill onto left mantel or front cheek!)
    add_area_light(
        "Rim_Moonlight_Cool",
        loc=(1.42, 0.94, 1.48),
        target=eye_mid + Vector((0.12, 0.08, -0.06)),
        energy=32.0,
        color=(0.24, 0.52, 1.0),
        size_x=0.58,
        size_y=1.00,
        spread_deg=34,
    )

    # 4. SUBTLE WARM EYE-CATCHLIGHT & GENTLE FILL
    add_area_light(
        "Fill_EyeCatch_Soft",
        loc=(-0.44, -1.62, 1.44),
        target=eye_mid,
        energy=3.0,
        color=(1.0, 0.76, 0.54),
        size_x=0.20,
        size_y=0.20,
        spread_deg=70,
    )

    # 5. TINY COOL EYE-CATCHLIGHT (strictly small tight catchlight, minimal cheek wash!)
    add_area_light(
        "Fill_CoolCatch_Tiny",
        loc=(0.86, -1.18, 1.48),
        target=eye_mid,
        energy=1.0,
        color=(0.45, 0.72, 1.0),
        size_x=0.14,
        size_y=0.18,
        spread_deg=45,
    )

    # 6. NARROW TOP-REAR COOL HAIR KICKER (aimed strictly at Doyle's head — zero spill onto left mantel!)
    add_area_light(
        "Kicker_SilverHair",
        loc=(0.64, 1.04, 1.98),
        target=head_w + Vector((0.08, 0.0, 0.06)),
        energy=11.0,
        color=(0.42, 0.64, 1.0),
        size_x=0.38,
        size_y=0.38,
        spread_deg=38,
    )

    # HERO CLOSE-UP CAMERA (60mm cinema lens, f/2.5 DoF locked razor-sharp on eyes!)
    cam_target = Vector((-0.12, eye_mid.y + 0.04, eye_mid.z - 0.13))

    cam_data = bpy.data.cameras.new("Hero_Camera")
    cam_data.lens = 60.0
    cam_data.sensor_width = 36.0
    cam_data.dof.use_dof = True
    cam_data.dof.focus_distance = (eye_mid - cam_loc).length
    cam_data.dof.aperture_fstop = 2.5
    cam_data.dof.aperture_blades = 7

    cam_obj = bpy.data.objects.new("Hero_Camera", cam_data)
    bpy.context.collection.objects.link(cam_obj)
    cam_obj.location = cam_loc
    cam_obj.rotation_euler = (cam_target - cam_loc).normalized().to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam_obj

    # Cycles Metal GPU + AgX Medium High Contrast
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "METAL"
    prefs.get_devices()
    for d in prefs.devices:
        d.use = (d.type == "METAL")
    scene.cycles.device = "GPU"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.010
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 6
    scene.cycles.transparent_max_bounces = 18
    scene.cycles.sample_clamp_indirect = 8.0

    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = render_path

    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass
    scene.view_settings.exposure = -0.05

    blend_path = os.path.join(BLENDER_DIR, "doyle_looktest.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    print(f"Saved {blend_path}. Rendering v4 ({samples} samples, Metal GPU)...")
    bpy.ops.render.render(write_still=True)
    print(f"Render complete: {render_path}")


def main():
    clear_scene()
    human, rig, landmarks = build_doyle_character()
    eye_pairs = build_pixar_eyes(rig, landmarks)
    build_doyle_hair_and_mustache(human, rig, landmarks)
    cam_loc = Vector((-0.36, -2.02, 1.23))
    pose_doyle_seated(rig)
    aim_eyes_at_camera(eye_pairs, cam_loc)
    pose_info = build_doyle_wardrobe_and_pipe(human, rig)
    build_chesterfield_armchair(pose_info)
    build_looktest_study_backdrop()
    out_png = os.path.join(RENDER_DIR, "doyle_looktest_v6_raw.png")
    setup_lighting_camera_and_render(rig, eye_pairs, cam_loc, out_png, samples=256)


if __name__ == "__main__":
    main()
