#!/usr/bin/env python3
"""
Production 1920s Journalist Interviewer (age 25) -> assets/interviewer.glb & blender/interviewer.blend
- Slender, attentive young MPFB2 character (~178cm) leaning slightly forward
- Baked 1024x1024 Pixar SSS+AO youthful warm skin texture
- 8 synced facial shape keys: jawOpen, mouthWide, mouthRound, mouthClose, blinkL, blinkR, smile, browUp
- Separate eye.L / eye.R bones with warm chestnut-hazel Pixar irises
- 1920s sleek pomade side-parted dark-brown hair (smooth volume + feathered alpha cards) + brows + lashes
- Dark charcoal chalk-pinstripe three-piece suit, crisp white collar & cuffs, burgundy silk tie, dark Oxford shoes
- Leather journalist notepad in left hand + wooden pencil in right hand (animated jotting during idle_listen!)
- 5 seated NLA clips: idle_listen, idle_talk_1, idle_talk_2, idle_talk_3, nod (strictly <= 55k tris!)
"""

import os
import sys
import math
import random
import bpy
import bmesh
from mathutils import Vector, Euler, Matrix

from bl_ext.blender_org.mpfb.services.humanservice import HumanService
from bl_ext.blender_org.mpfb.services.targetservice import TargetService

BLENDER_DIR = "/Users/emil2ka/.gemini/antigravity/scratch/doyle-interview/blender"
if BLENDER_DIR not in sys.path:
    sys.path.insert(0, BLENDER_DIR)

import build_doyle_looktest as lt
import char_common as cc

PROJECT_DIR = "/Users/emil2ka/.gemini/antigravity/scratch/doyle-interview"
GLTF_TEX = os.path.join(BLENDER_DIR, "gltf_textures")
OUT_GLB = os.path.join(PROJECT_DIR, "assets", "interviewer.glb")
OUT_BLEND = os.path.join(BLENDER_DIR, "interviewer.blend")


def build_interviewer_character():
    macro = TargetService.get_default_macro_info_dict()
    macro["gender"] = 0.96
    macro["age"] = 0.34          # ~25 years old
    macro["weight"] = 0.38       # slender
    macro["muscle"] = 0.44
    macro["height"] = 0.54       # ~1.78m standing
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
    human.name = "Interviewer_Body"

    face_targets = {
        "head-oval": 0.45,
        "head-scale-vert-decr": 0.08,
        "chin-width-decr": 0.14,
        "chin-prominent-incr": 0.14,
        "nose-scale-horiz-decr": 0.12,
        "nose-curve-concave": 0.10,
        # Warm, bright, open Pixar eyes
        "l-eye-scale-incr": 0.32,
        "r-eye-scale-incr": 0.32,
        "l-eye-height1-incr": 0.18,
        "r-eye-height1-incr": 0.18,
        "l-eye-height2-incr": 0.22,
        "r-eye-height2-incr": 0.22,
        # Friendly open attentive slight smile
        "mouth-angles-up": 0.30,
        "l-cheek-bones-incr": 0.18,
        "r-cheek-bones-incr": 0.18,
    }
    for tname, weight in face_targets.items():
        path = TargetService.target_full_path(tname)
        if path and os.path.exists(path):
            try:
                TargetService.load_target(human, path, weight=weight)
            except Exception:
                pass

    TargetService.bake_targets(human)
    bpy.context.view_layer.update()

    # Store RestPos attribute for procedural Pixar skin baking
    lt.store_rest_pos_attribute(human)
    cc.set_smooth(human, True)

    rig = HumanService.add_builtin_rig(human, "default_no_toes", import_weights=True)
    rig.name = "Interviewer_Rig"

    bpy.context.view_layer.update()
    landmarks = {}
    for k in [
        "joint-head", "joint-neck", "joint-l-eye", "joint-r-eye", "helper-l-eye", "helper-r-eye",
        "helper-l-eyelashes-1", "helper-r-eyelashes-1", "lips", "joint-jaw", "ears", "scalp",
        "joint-l-shoulder", "joint-r-shoulder", "joint-pelvis",
    ]:
        st = cc.get_vg_world_stats(human, k)
        if st:
            landmarks[k] = st

    # Build youthful warm Pixar skin shader & bake to 1024x1024 JPG!
    skin_mat = create_young_skin_material(landmarks)
    human.data.materials.clear()
    human.data.materials.append(skin_mat)
    skin_jpg = os.path.join(GLTF_TEX, "interviewer_skin_baked.jpg")
    cc.bake_skin_to_image(human, skin_jpg, size=1024)

    return human, rig, landmarks


def create_young_skin_material(landmarks):
    """Youthful warm Pixar SSS+AO skin shader (for baking to 2D texture)."""
    mat = bpy.data.materials.new("Interviewer_Skin_Bake")
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    attr_rest = nt.nodes.new("ShaderNodeAttribute")
    attr_rest.attribute_name = "RestPos"

    l_eye = landmarks["joint-l-eye"][0]
    r_eye = landmarks["joint-r-eye"][0]
    lips_c = landmarks["lips"][0]
    scalp_c = landmarks["scalp"][0]
    eye_z = 0.5 * (l_eye.z + r_eye.z)
    eye_y = 0.5 * (l_eye.y + r_eye.y)

    n_macro = nt.nodes.new("ShaderNodeTexNoise")
    n_macro.inputs["Scale"].default_value = 20.0
    n_macro.inputs["Detail"].default_value = 5.0
    nt.links.new(attr_rest.outputs["Vector"], n_macro.inputs["Vector"])

    base_mix = nt.nodes.new("ShaderNodeMix")
    base_mix.data_type = "RGBA"
    base_mix.inputs[6].default_value = (0.44, 0.24, 0.16, 1.0)
    base_mix.inputs[7].default_value = (0.34, 0.18, 0.12, 1.0)
    nt.links.new(n_macro.outputs["Fac"], base_mix.inputs["Factor"])

    def add_zone(prev_col, cvec, rad, rgba, strength):
        vm = nt.nodes.new("ShaderNodeVectorMath")
        vm.operation = "DISTANCE"
        vm.inputs[1].default_value = (cvec.x, cvec.y, cvec.z)
        nt.links.new(attr_rest.outputs["Vector"], vm.inputs[0])
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.clamp = True
        mr.interpolation_type = "SMOOTHSTEP"
        mr.inputs["From Max"].default_value = rad
        mr.inputs["To Min"].default_value = strength
        mr.inputs["To Max"].default_value = 0.0
        nt.links.new(vm.outputs["Value"], mr.inputs["Value"])
        mx = nt.nodes.new("ShaderNodeMix")
        mx.data_type = "RGBA"
        mx.inputs[7].default_value = rgba
        nt.links.new(mr.outputs["Result"], mx.inputs["Factor"])
        nt.links.new(prev_col, mx.inputs[6])
        return mx.outputs[2]

    col = base_mix.outputs[2]
    # Soft youthful cheek blush & warm nose
    col = add_zone(col, Vector((0.042, eye_y - 0.015, eye_z - 0.032)), 0.048, (0.44, 0.13, 0.10, 1.0), 0.36)
    col = add_zone(col, Vector((-0.042, eye_y - 0.015, eye_z - 0.032)), 0.048, (0.44, 0.13, 0.10, 1.0), 0.36)
    col = add_zone(col, Vector((0.0, eye_y - 0.044, eye_z - 0.035)), 0.030, (0.42, 0.13, 0.10, 1.0), 0.32)
    # Soft eye socket depth & warm natural lips
    col = add_zone(col, Vector((l_eye.x, l_eye.y - 0.014, l_eye.z + 0.004)), 0.024, (0.16, 0.075, 0.055, 1.0), 0.42)
    col = add_zone(col, Vector((r_eye.x, r_eye.y - 0.014, r_eye.z + 0.004)), 0.024, (0.16, 0.075, 0.055, 1.0), 0.42)
    col = add_zone(col, Vector((0.0, lips_c.y - 0.010, lips_c.z - 0.002)), 0.024, (0.34, 0.11, 0.095, 1.0), 0.58)
    # Dark brown hairline undertone
    col = add_zone(col, Vector((0.0, scalp_c.y + 0.022, scalp_c.z + 0.012)), 0.118, (0.06, 0.038, 0.025, 1.0), 0.85)

    # Warm AO crease tint
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 12
    ao.inputs["Distance"].default_value = 0.032
    ar = nt.nodes.new("ShaderNodeValToRGB")
    ar.color_ramp.elements[0].position = 0.25
    ar.color_ramp.elements[0].color = (1, 1, 1, 1)
    ar.color_ramp.elements[1].position = 0.92
    ar.color_ramp.elements[1].color = (0, 0, 0, 1)
    nt.links.new(ao.outputs["AO"], ar.inputs["Fac"])
    mf = nt.nodes.new("ShaderNodeMath")
    mf.operation = "MULTIPLY"
    mf.inputs[1].default_value = 0.55
    nt.links.new(ar.outputs["Color"], mf.inputs[0])
    mx_ao = nt.nodes.new("ShaderNodeMix")
    mx_ao.data_type = "RGBA"
    mx_ao.inputs[7].default_value = (0.16, 0.055, 0.038, 1.0)
    nt.links.new(mf.outputs["Value"], mx_ao.inputs[0])
    nt.links.new(col, mx_ao.inputs[6])
    nt.links.new(mx_ao.outputs[2], bsdf.inputs["Base Color"])
    return mat


def build_interviewer_eyes(rig, landmarks):
    mat_iris = cc.make_gltf_pbr_mat(
        "Interviewer_Eye_GLTF",
        diff_path=os.path.join(GLTF_TEX, "interviewer_iris.jpg"),
        roughness=0.14,
    )
    eyes = []
    for side, hname, bone_name in [("L", "helper-l-eye", "eye.L"), ("R", "helper-r-eye", "eye.R")]:
        c_eye, mn_e, mx_e = landmarks[hname]
        r_eye = 0.5 * (mx_e.x - mn_e.x) * 0.98
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=26, v_segments=18, radius=r_eye)
        uv_layer = bm.loops.layers.uv.verify()
        for f in bm.faces:
            for loop in f.loops:
                p = loop.vert.co
                if p.y < 0.0:
                    u = 0.5 + (p.x / (r_eye * 1.44))
                    v_uv = 0.5 + (p.z / (r_eye * 1.44))
                else:
                    u, v_uv = 0.05, 0.05
                loop[uv_layer].uv = (max(0.01, min(0.99, u)), max(0.01, min(0.99, v_uv)))
        me = bpy.data.meshes.new(f"Interviewer_Eyeball_{side}")
        bm.to_mesh(me)
        bm.free()
        eo = bpy.data.objects.new(f"Interviewer_Eyeball_{side}", me)
        bpy.context.collection.objects.link(eo)
        eo.data.materials.append(mat_iris)
        cc.set_smooth(eo, True)

        bone = rig.data.bones[bone_name]
        eo.parent = rig
        eo.parent_type = "BONE"
        eo.parent_bone = bone_name
        eo.matrix_parent_inverse = (rig.matrix_world @ bone.matrix_local @ Matrix.Translation((0, bone.length, 0))).inverted()
        eo.matrix_world = Matrix.Translation(c_eye)
        eyes.append(eo)
    return eyes


def build_interviewer_hair_and_brows(human, rig, landmarks):
    """1920s sleek side-parted pomade chestnut-brown hair + clean brows + lashes."""
    rng = random.Random(1925)
    mat_hair_vol = cc.make_gltf_pbr_mat(
        "Interviewer_HairVol_GLTF",
        diff_path=os.path.join(GLTF_TEX, "interviewer_hair_vol_diff.jpg"),
        nor_path=os.path.join(GLTF_TEX, "combed_hair_nor.jpg"),
        roughness=0.34,  # 1920s pomade / brilliantine sheen!
        normal_strength=1.15,
        uv_scale=2.8,
        double_sided=True,
    )
    mat_hair_cards = cc.make_gltf_pbr_mat(
        "Interviewer_HairCards_GLTF",
        diff_path=os.path.join(GLTF_TEX, "interviewer_hair_rgba.png"),
        nor_path=os.path.join(GLTF_TEX, "hair_nor.jpg"),
        roughness=0.36,
        normal_strength=1.0,
        alpha_mode="BLEND",
        double_sided=True,
    )
    mat_lash = cc.make_gltf_pbr_mat("Interviewer_Lash_GLTF", base_color=(0.02, 0.015, 0.012), roughness=0.52)

    l_eye = landmarks["joint-l-eye"][0]
    r_eye = landmarks["joint-r-eye"][0]
    scalp_c, scalp_mn, scalp_mx = landmarks["scalp"]
    eye_z = 0.5 * (l_eye.z + r_eye.z)
    eye_y = 0.5 * (l_eye.y + r_eye.y)

    scalp_vg = human.vertex_groups["scalp"].index
    scalp_pts = [v.co.copy() for v in human.data.vertices if any(g.group == scalp_vg and g.weight > 0.35 for g in v.groups)]
    body_vg = human.vertex_groups["body"].index
    body_verts = [v.co.copy() for v in human.data.vertices if any(g.group == body_vg and g.weight > 0.5 for g in v.groups)]
    skull_center = Vector((0.0, scalp_c.y, scalp_c.z - 0.030))

    def project_to_skull(dir_vec, offset=0.004):
        best_p, best_dot = None, -2.0
        d_n = dir_vec.normalized()
        for sp in scalp_pts:
            v = sp - skull_center
            vl = v.length
            if vl < 1e-4:
                continue
            dot = (v / vl).dot(d_n)
            if dot > best_dot:
                best_dot, best_p = dot, sp
        if best_p is None:
            return skull_center + d_n * 0.102
        return best_p + (best_p - skull_center).normalized() * offset

    # 1. Sleek sculpted 1920s pomade hair volume (full youthful hairline + classic side-parted wave!)
    bm_vol = bmesh.new()
    uv_v = bm_vol.loops.layers.uv.verify()
    nu, nv = 28, 16
    grid = []
    for iv in range(nv):
        fv = iv / (nv - 1.0)
        row = []
        for iu in range(nu):
            fu = iu / (nu - 1.0)
            ang_side = (fu - 0.5) * math.pi * 1.18
            # Full youthful low forehead hairline with subtle sleek side part (never reveals skull!)
            pitch = -0.54 + fv * 2.12
            part_groove = -0.0012 * math.exp(-((fu - 0.72) / 0.055) ** 2) * (1.0 - fv * 0.6)
            wave_loft = 0.012 * math.exp(-((fu - 0.42) / 0.28) ** 2) * math.sin(min(1.0, fv * 2.0) * math.pi * 0.65)
            dx = math.sin(ang_side) * math.cos(pitch * 0.45)
            dy = math.sin(pitch)
            dz = math.cos(ang_side) * math.cos(pitch * 0.55) + 0.15
            thick = (0.013 + wave_loft + part_groove) * (0.55 + 0.45 * math.sin(min(1.0, fv * 2.8) * math.pi * 0.5)) * (0.50 + 0.50 * (math.sin(fu * math.pi) ** 0.30))
            pt = project_to_skull(Vector((dx, dy, dz)), offset=max(0.010, thick))
            row.append(bm_vol.verts.new(pt))
        grid.append(row)
    for iv in range(nv - 1):
        for iu in range(nu - 1):
            f = bm_vol.faces.new((grid[iv][iu], grid[iv][iu + 1], grid[iv + 1][iu + 1], grid[iv + 1][iu]))
            f.smooth = True
            u0, u1 = iu / (nu - 1.0), (iu + 1) / (nu - 1.0)
            v0, v1 = iv / (nv - 1.0), (iv + 1) / (nv - 1.0)
            f.loops[0][uv_v].uv = (u0 * 2.6, v0 * 2.2)
            f.loops[1][uv_v].uv = (u1 * 2.6, v0 * 2.2)
            f.loops[2][uv_v].uv = (u1 * 2.6, v1 * 2.2)
            f.loops[3][uv_v].uv = (u0 * 2.6, v1 * 2.2)
    bmesh.ops.recalc_face_normals(bm_vol, faces=bm_vol.faces)

    me_vol = bpy.data.meshes.new("Interviewer_Hair_Volume")
    bm_vol.to_mesh(me_vol)
    bm_vol.free()
    obj_vol = bpy.data.objects.new("Interviewer_Hair_Volume", me_vol)
    bpy.context.collection.objects.link(obj_vol)
    obj_vol.data.materials.append(mat_hair_vol)
    cc.set_smooth(obj_vol, True)
    lt.parent_to_bone_world(obj_vol, rig, "head")

    # 2. Feathered 1920s side-parted pomade forelock & temple hair cards (~90 clean cards)
    bm_hc = bmesh.new()
    uv_hc = bm_hc.loops.layers.uv.verify()
    for k in range(44):
        u = (k + rng.uniform(0.08, 0.92)) / 44.0
        x0 = -0.068 + u * 0.136
        y0 = eye_y - 0.022 + 0.020 * ((x0 / 0.068) ** 2)
        z0 = scalp_mx.z - 0.056 - 0.026 * ((x0 / 0.068) ** 2)
        sweep_x = -0.045 if x0 < 0.036 else 0.024  # crisp 1920s left side part!
        pts, wds, nrms = [], [], []
        cw = rng.uniform(0.018, 0.026)
        for s in range(6):
            st = s / 5.0
            d_s = Vector((
                x0 + sweep_x * (st ** 1.1),
                (y0 - skull_center.y) + st * 0.145,
                (z0 - skull_center.z) + 0.030 * math.sin(st * math.pi * 0.7) - 0.018 * (st ** 1.7),
            ))
            pt = project_to_skull(d_s, offset=0.008 + 0.009 * math.sin(st * math.pi * 0.7))
            pts.append(pt)
            wds.append(cw * (1.0 - 0.35 * (st ** 2)))
            nrms.append((pt - skull_center).normalized())
        lt.add_ribbon_card(bm_hc, uv_hc, pts, wds, nrms, strip_idx=2, flip_u=(x0 < 0), arch=0.14)

    for side in (-1.0, 1.0):
        for k in range(22):
            frac = k / 21.0
            elev = -0.08 + frac * 0.56
            ang0 = -0.72 + rng.uniform(-0.08, 0.25)
            pts, wds, nrms = [], [], []
            cw = 0.022
            for s in range(6):
                st = s / 5.0
                ang_s = ang0 + st * 0.85
                elev_s = elev - st * 0.12
                d_s = Vector((side * math.cos(ang_s) * math.cos(elev_s), math.sin(ang_s) * math.cos(elev_s), math.sin(elev_s) + 0.14))
                pt = project_to_skull(d_s, offset=0.006 + 0.005 * math.sin(st * math.pi))
                pts.append(pt)
                wds.append(cw * (1.0 - 0.3 * (st ** 2)))
                nrms.append((pt - skull_center).normalized())
            lt.add_ribbon_card(bm_hc, uv_hc, pts, wds, nrms, strip_idx=2, flip_u=(side < 0), arch=0.14)

    me_hc = bpy.data.meshes.new("Interviewer_Hair_Cards")
    bm_hc.to_mesh(me_hc)
    bm_hc.free()
    obj_hc = bpy.data.objects.new("Interviewer_Hair_Cards", me_hc)
    bpy.context.collection.objects.link(obj_hc)
    obj_hc.data.materials.append(mat_hair_cards)
    cc.set_smooth(obj_hc, True)
    lt.parent_to_bone_world(obj_hc, rig, "head")

    # 3. Neat youthful dark-brown eyebrows
    bm_br = bmesh.new()
    uv_br = bm_br.loops.layers.uv.verify()
    for side in (1.0, -1.0):
        for layer_b in range(2):
            for k in range(22):
                t = k / 21.0
                bx = side * (0.011 + t * 0.042)
                bz = eye_z + 0.018 + 0.005 * math.sin(t * math.pi * 0.85) - 0.003 * (t ** 2) + (layer_b - 0.5) * 0.0012
                near_y = min((p.y for p in body_verts if abs(p.x - bx) < 0.005 and abs(p.z - bz) < 0.005), default=eye_y - 0.018)
                by = near_y - (0.0005 + layer_b * 0.0008)
                blen = 0.009 + 0.003 * math.sin(t * math.pi)
                bw = 0.005 - 0.0018 * t
                dir_b = Vector((side * (0.80 + 0.18 * t), 0.34 * t, 0.24 - 0.48 * t)).normalized()
                pts = [Vector((bx, by, bz)) + dir_b * (blen * s / 3.0) for s in range(4)]
                nrms = [Vector((side * 0.25 * t, -0.95, 0.16)).normalized()] * 4
                lt.add_ribbon_card(bm_br, uv_br, pts, [bw * 0.8, bw, bw * 0.75, bw * 0.3], nrms, strip_idx=3, flip_u=(side < 0), arch=0.12)

    me_br = bpy.data.meshes.new("Interviewer_Eyebrows")
    bm_br.to_mesh(me_br)
    bm_br.free()
    obj_br = bpy.data.objects.new("Interviewer_Eyebrows", me_br)
    bpy.context.collection.objects.link(obj_br)
    obj_br.data.materials.append(mat_hair_cards)
    cc.set_smooth(obj_br, True)
    lt.parent_to_bone_world(obj_br, rig, "head")

    # 4. Crisp upper eyelash rims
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
        prev = None
        for i, p in enumerate(up_pts):
            t = i / max(1, len(up_pts) - 1)
            ll = 0.0036 * math.sin(t * math.pi) + 0.0008
            v0 = bm_lash.verts.new(p + Vector((0, 0.0008, 0.0006)))
            v1 = bm_lash.verts.new(p + Vector((side * 0.0004, -ll, -0.0006)))
            if prev:
                try:
                    bm_lash.faces.new((prev[0], v0, v1, prev[1])).smooth = True
                except ValueError:
                    pass
            prev = (v0, v1)
    me_lash = bpy.data.meshes.new("Interviewer_Eyelashes")
    bm_lash.to_mesh(me_lash)
    bm_lash.free()
    obj_lash = bpy.data.objects.new("Interviewer_Eyelashes", me_lash)
    bpy.context.collection.objects.link(obj_lash)
    obj_lash.data.materials.append(mat_lash)
    cc.set_smooth(obj_lash, True)
    lt.parent_to_bone_world(obj_lash, rig, "head")

    return obj_br, obj_lash


def pose_interviewer_seated(rig):
    """Attentive journalist seated pose: seated cleanly atop cushion matching Doyle's eye height!"""
    rig.location = Vector((0.0, -0.02, -0.29))

    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="POSE")

    def rot(bn, rx=0.0, ry=0.0, rz=0.0):
        pb = rig.pose.bones.get(bn)
        if pb:
            pb.rotation_mode = "XYZ"
            pb.rotation_euler = Euler((math.radians(rx), math.radians(ry), math.radians(rz)), "XYZ")

    # Attentive forward journalist posture (leaning subtly toward Doyle!)
    rot("spine05", rx=4.0)
    rot("spine04", rx=3.5)
    rot("spine03", rx=3.0)
    rot("spine02", rx=2.5)
    rot("spine01", rx=1.5)
    rot("neck01", rx=-4.5)
    rot("head", rx=-3.0)
    bpy.context.view_layer.update()

    # Left arm (+X): forearm forward-inward holding open journalist notepad over lap
    lt.aim_bone_world(rig, "upperarm01.L", Vector((0.26, -0.38, -0.89)))
    lt.aim_bone_world(rig, "lowerarm01.L", Vector((-0.34, -0.92, 0.18)))
    rot("wrist.L", rx=12.0, ry=-28.0, rz=14.0)
    for fi, curl in [(1, 18), (2, 34), (3, 38), (4, 42), (5, 44)]:
        rot(f"finger{fi}-1.L", rx=curl * 0.5)
        rot(f"finger{fi}-2.L", rx=curl * 0.65)

    # Right arm (-X): poised with wooden pencil near the notepad!
    lt.aim_bone_world(rig, "upperarm01.R", Vector((-0.26, -0.36, -0.89)))
    lt.aim_bone_world(rig, "lowerarm01.R", Vector((0.36, -0.90, 0.24)))
    rot("wrist.R", rx=-10.0, ry=24.0, rz=-12.0)
    for fi, curl in [(1, 28), (2, 54), (3, 58), (4, 62), (5, 64)]:
        rot(f"finger{fi}-1.R", rx=curl * 0.55)
        rot(f"finger{fi}-2.R", rx=curl * 0.75)

    # Seated legs
    lt.aim_bone_world(rig, "upperleg01.L", Vector((0.14, -0.98, 0.04)))
    lt.aim_bone_world(rig, "upperleg01.R", Vector((-0.14, -0.98, 0.04)))
    lt.aim_bone_world(rig, "lowerleg01.L", Vector((0.03, -0.14, -0.98)))
    lt.aim_bone_world(rig, "lowerleg01.R", Vector((-0.03, -0.14, -0.98)))

    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()


def build_interviewer_wardrobe_and_props(human, rig):
    """Dark charcoal chalk-pinstripe 3-piece suit, burgundy tie, Oxford shoes, journalist notepad & pencil!"""
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    eval_obj = human.evaluated_get(dg)
    eval_mesh = eval_obj.to_mesh()
    mw = human.matrix_world

    body_vg_idx = human.vertex_groups["body"].index
    body_v_indices = {v.index for v in eval_mesh.vertices if any(g.group == body_vg_idx and g.weight > 0.5 for g in v.groups)}
    bm_clean = bmesh.new()
    bm_clean.from_mesh(eval_mesh)
    bm_clean.verts.ensure_lookup_table()
    bmesh.ops.delete(bm_clean, geom=[v for v in bm_clean.verts if v.index not in body_v_indices], context="VERTS")
    clean_mesh = bpy.data.meshes.new("_Int_PosedBody_Tmp")
    bm_clean.to_mesh(clean_mesh)
    bm_clean.free()
    eval_obj.to_mesh_clear()

    def bw(bn, tail=False):
        pb = rig.pose.bones[bn]
        return rig.matrix_world @ (pb.tail if tail else pb.head)

    neck_base = bw("neck01")
    neck_mid = (bw("neck01") + bw("head")) * 0.5
    chest_c = bw("spine02")
    pelvis_c = bw("spine05")
    sh_l, sh_r = bw("upperarm01.L"), bw("upperarm01.R")
    elbow_r, elbow_l = bw("lowerarm01.R"), bw("lowerarm01.L")
    wrist_r, wrist_l = bw("wrist.R"), bw("wrist.L")
    hand_l_tip = bw("finger2-2.L")
    hand_r_tip = bw("finger2-2.R")

    # Materials (100% glTF-native PBR!)
    mat_suit = cc.make_gltf_pbr_mat(
        "Interviewer_Pinstripe_GLTF",
        diff_path=os.path.join(GLTF_TEX, "interviewer_pinstripe_diff.jpg"),
        nor_path=os.path.join(GLTF_TEX, "interviewer_pinstripe_nor.jpg"),
        roughness=0.80,
        normal_strength=1.1,
        uv_scale=2.2,
        sheen=0.22,
        double_sided=True,
    )
    mat_vest = cc.make_gltf_pbr_mat(
        "Interviewer_Vest_GLTF",
        diff_path=os.path.join(GLTF_TEX, "interviewer_pinstripe_diff.jpg"),
        nor_path=os.path.join(GLTF_TEX, "interviewer_pinstripe_nor.jpg"),
        roughness=0.82,
        normal_strength=1.0,
        uv_scale=2.6,
        double_sided=True,
    )
    mat_shirt = cc.make_gltf_pbr_mat("Interviewer_Shirt_GLTF", base_color=(0.82, 0.80, 0.76), roughness=0.62)
    mat_tie = cc.make_gltf_pbr_mat("Interviewer_Tie_Burgundy", base_color=(0.24, 0.032, 0.045), roughness=0.34, sheen=0.30)
    mat_btn = cc.make_gltf_pbr_mat("Interviewer_Btn_GLTF", base_color=(0.03, 0.03, 0.035), roughness=0.30)
    mat_shoe = cc.make_gltf_pbr_mat("Interviewer_Shoe_GLTF", base_color=(0.028, 0.024, 0.022), roughness=0.24)
    mat_pad_cov = cc.make_gltf_pbr_mat("Notepad_Leather", base_color=(0.14, 0.075, 0.04), roughness=0.65)
    mat_pad_pg = cc.make_gltf_pbr_mat("Notepad_Paper", diff_path=os.path.join(GLTF_TEX, "open_book_page.jpg"), roughness=0.84)
    mat_pencil = cc.make_gltf_pbr_mat("Pencil_Cedar", base_color=(0.56, 0.36, 0.10), roughness=0.45)
    mat_graphite = cc.make_gltf_pbr_mat("Pencil_Tip", base_color=(0.05, 0.05, 0.06), roughness=0.35)

    clean_pts = [mw @ v.co for v in clean_mesh.vertices]
    chest_front_y = min((p.y for p in clean_pts if abs(p.x) < 0.05 and abs(p.z - chest_c.z) < 0.05), default=chest_c.y - 0.12)
    dir_r = (wrist_r - elbow_r).normalized()
    dir_l = (wrist_l - elbow_l).normalized()
    torso_hx = max(abs(sh_l.x), abs(sh_r.x)) * 0.94

    def is_on_hand(c, margin=0.0):
        if (c - wrist_r).dot(dir_r) > -margin and (c - wrist_r).length < 0.22:
            return True
        if (c - wrist_l).dot(dir_l) > -margin and (c - wrist_l).length < 0.22:
            return True
        return False

    garments = []

    # 1. White Shirt chest V + cuffs
    obj_shirt = lt.extract_garment_shell(
        clean_mesh, mw, "Interviewer_Shirt",
        lambda c, n: (
            (abs(c.x - neck_mid.x) < 0.068 and neck_base.z - 0.17 < c.z < neck_base.z + 0.006 and c.y < chest_c.y)
            or (-0.055 < (c - wrist_r).dot(dir_r) < -0.002 and (c - wrist_r).length < 0.088)
            or (-0.055 < (c - wrist_l).dot(dir_l) < -0.002 and (c - wrist_l).length < 0.088)
        ),
        inflate=0.003, smooth_iters=4, solidify_thick=0.0, subsurf_lvl=0, uv_scale=2.0,
    )
    if obj_shirt:
        obj_shirt.data.materials.append(mat_shirt)
        garments.append(obj_shirt)

    # Snug 1920s white shirt collar
    n_pts = [p for p in clean_pts if abs(p.z - neck_mid.z) < 0.016 and abs(p.x - neck_mid.x) < 0.080]
    neck_cx = sum(p.x for p in n_pts) / max(1, len(n_pts))
    neck_cy = sum(p.y for p in n_pts) / max(1, len(n_pts))
    neck_rx = min(0.052, max((abs(p.x - neck_cx) for p in n_pts), default=0.048) + 0.001)
    neck_ry = min(0.054, max((abs(p.y - neck_cy) for p in n_pts), default=0.050) + 0.001)
    col_base_z = neck_base.z - 0.014

    bm_col = bmesh.new()
    rings_col = []
    for z_off, r_sc in [(-0.016, 0.88), (0.002, 0.88), (0.012, 0.92), (0.010, 0.99), (-0.006, 1.10), (-0.028, 1.20)]:
        ring = []
        spread_deg = 8.0 if z_off > 0.004 else (20.0 if z_off > -0.014 else 32.0)
        for k in range(36):
            t = k / 35.0
            ang = math.radians(-(180.0 - spread_deg) + t * (360.0 - 2.0 * spread_deg))
            fw = max(0.0, -math.cos(ang)) ** 1.4
            zd = -0.020 * fw if z_off < 0.004 else -0.010 * fw
            ring.append(bm_col.verts.new(Vector((neck_cx + math.sin(ang) * neck_rx * r_sc, neck_cy + math.cos(ang) * neck_ry * r_sc, col_base_z + z_off + zd))))
        rings_col.append(ring)
    for ri in range(len(rings_col) - 1):
        for k in range(35):
            bm_col.faces.new((rings_col[ri][k], rings_col[ri][k + 1], rings_col[ri + 1][k + 1], rings_col[ri + 1][k])).smooth = True
    me_col = bpy.data.meshes.new("Interviewer_Collar")
    bm_col.to_mesh(me_col)
    bm_col.free()
    obj_col = bpy.data.objects.new("Interviewer_Collar", me_col)
    bpy.context.collection.objects.link(obj_col)
    obj_col.data.materials.append(mat_shirt)
    obj_col.modifiers.new("Solidify", "SOLIDIFY").thickness = 0.002
    cc.set_smooth(obj_col, True)
    garments.append(obj_col)

    # 2. Deep Burgundy Silk Tie
    v_neck_z = neck_base.z - 0.165
    tie_top = Vector((neck_cx, neck_cy - neck_ry * 1.12, col_base_z - 0.005))
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=tie_top)
    knot = bpy.context.active_object
    knot.name = "Interviewer_Tie_Knot"
    knot.scale = (0.026, 0.018, 0.030)
    bpy.ops.object.transform_apply(scale=True)
    knot.modifiers.new("Subsurf", "SUBSURF").levels = 1
    knot.data.materials.append(mat_tie)
    cc.set_smooth(knot, True)
    garments.append(knot)

    tie_len = max(0.10, (tie_top.z - 0.008) - (v_neck_z + 0.004))
    bm_tie = bmesh.new()
    t_rows = []
    for i in range(10):
        t = i / 9.0
        zt = (tie_top.z - 0.008) - t * tie_len
        rpts = [p for p in clean_pts if abs(p.x - neck_cx) < 0.032 and abs(p.z - zt) < 0.025]
        ys = min((p.y for p in rpts), default=chest_front_y) - 0.0065 + 0.010 * (t ** 2)
        hw = (0.012 + t * 0.016) * (1.0 - 0.35 * max(0.0, (t - 0.78) / 0.22))
        t_rows.append((bm_tie.verts.new(Vector((neck_cx - hw, ys + 0.002, zt))), bm_tie.verts.new(Vector((neck_cx, ys - 0.002, zt))), bm_tie.verts.new(Vector((neck_cx + hw, ys + 0.002, zt)))))
    for i in range(9):
        for a, b in [(0, 1), (1, 2)]:
            bm_tie.faces.new((t_rows[i][a], t_rows[i][b], t_rows[i + 1][b], t_rows[i + 1][a])).smooth = True
    me_tie = bpy.data.meshes.new("Interviewer_Tie_Blade")
    bm_tie.to_mesh(me_tie)
    bm_tie.free()
    obj_tie = bpy.data.objects.new("Interviewer_Tie_Blade", me_tie)
    bpy.context.collection.objects.link(obj_tie)
    obj_tie.data.materials.append(mat_tie)
    obj_tie.modifiers.new("Solidify", "SOLIDIFY").thickness = 0.002
    cc.set_smooth(obj_tie, True)
    garments.append(obj_tie)

    # 3. Matching Pinstripe Waistcoat + Buttons
    def pred_vest(c, n):
        if c.z > neck_base.z - 0.002 or c.z < pelvis_c.z - 0.04:
            return False
        if abs(c.x) > torso_hx:
            return False
        if c.y < chest_c.y and c.z > v_neck_z:
            frac = (c.z - v_neck_z) / max(0.01, (neck_base.z - 0.002 - v_neck_z))
            if abs(c.x - neck_cx) < (0.006 + frac * 0.062):
                return False
        return True

    obj_vest = lt.extract_garment_shell(clean_mesh, mw, "Interviewer_Waistcoat", pred_vest, inflate=0.010, smooth_iters=5, solidify_thick=0.0, subsurf_lvl=0, uv_scale=2.2)
    if obj_vest:
        obj_vest.data.materials.append(mat_vest)
        garments.append(obj_vest)

    for bi in range(4):
        bz = v_neck_z - 0.016 - bi * 0.052
        rpts = [p for p in clean_pts if abs(p.x - neck_cx) < 0.032 and abs(p.z - bz) < 0.022]
        if not rpts:
            continue
        by = min(p.y for p in rpts) - 0.014
        bpy.ops.mesh.primitive_cylinder_add(vertices=14, radius=0.0065, depth=0.0035, location=(neck_cx, by, bz), rotation=(math.radians(82), 0, 0))
        btn = bpy.context.active_object
        btn.data.materials.append(mat_btn)
        cc.set_smooth(btn, True)
        garments.append(btn)

    # 4. Charcoal Chalk-Pinstripe 1920s Suit Jacket + Crisp Notched Lapels
    def pred_jacket(c, n):
        max_z = neck_base.z + (0.014 if c.y >= chest_c.y - 0.02 else 0.002)
        if c.z > max_z or c.z < pelvis_c.z - 0.13:
            return False
        # Stop jacket sleeves cleanly 2.8cm BEFORE wrists so bare hands & white cuffs are 100% crisp!
        if is_on_hand(c, margin=0.032):
            return False
        if (c - wrist_r).length < 0.065 or (c - wrist_l).length < 0.065:
            return False
        if (c - hand_r_tip).length < 0.145 or (c - hand_l_tip).length < 0.145:
            return False
        if c.y < chest_c.y + 0.02:
            dz = max(0.0, neck_base.z - c.z)
            if abs(c.x - neck_cx) < (0.058 + 0.052 * math.sin(min(1.0, dz / 0.36) * math.pi * 0.55)):
                return False
        return True

    obj_jacket = lt.extract_garment_shell(clean_mesh, mw, "Interviewer_Suit_Jacket", pred_jacket, inflate=0.0145, smooth_iters=5, solidify_thick=0.0, subsurf_lvl=0, uv_scale=2.2)
    if obj_jacket:
        obj_jacket.data.materials.append(mat_suit)
        garments.append(obj_jacket)

    # Crisp Tailored Notched Lapels
    bm_lap = bmesh.new()
    for side in (-1.0, 1.0):
        lap_ctrl = [
            (0.00, side * 0.010, neck_base.z + 0.004,  0.060, 0.026),
            (0.16, side * 0.056, neck_base.z + 0.000,  0.014, 0.032),
            (0.32, side * 0.068, neck_base.z - 0.028, -0.020, 0.038),
            (0.38, side * 0.072, neck_base.z - 0.044, -0.024, 0.018),
            (0.49, side * 0.084, neck_base.z - 0.076, -0.028, 0.056),
            (0.75, side * 0.098, neck_base.z - 0.195, -0.026, 0.042),
            (1.00, side * 0.100, neck_base.z - 0.320, -0.022, 0.010),
        ]
        rows_l = []
        for t, xi, zi, yex, lw in lap_ctrl:
            if t < 0.20:
                p_in = Vector((neck_cx + xi, neck_cy + yex, zi))
                p_out = p_in + Vector((side * lw * 0.45, 0.014, -lw * 0.85))
            else:
                near = [p for p in clean_pts if abs(p.x - (neck_cx + xi)) < 0.035 and abs(p.z - zi) < 0.028]
                ys = min((p.y for p in near), default=chest_front_y) - 0.018
                p_in = Vector((neck_cx + xi, ys, zi))
                p_out = Vector((neck_cx + xi + side * lw, ys + 0.014 * (lw / 0.05), zi + 0.004))
            p_mid = (p_in + p_out) * 0.5 + Vector((0, -0.0035, 0.001))
            rows_l.append((bm_lap.verts.new(p_in), bm_lap.verts.new(p_mid), bm_lap.verts.new(p_out)))
        for i in range(len(rows_l) - 1):
            for a, b in [(0, 1), (1, 2)]:
                bm_lap.faces.new((rows_l[i][a], rows_l[i][b], rows_l[i + 1][b], rows_l[i + 1][a])).smooth = True
    me_lap = bpy.data.meshes.new("Interviewer_Lapels")
    bm_lap.to_mesh(me_lap)
    bm_lap.free()
    obj_lap = bpy.data.objects.new("Interviewer_Lapels", me_lap)
    bpy.context.collection.objects.link(obj_lap)
    obj_lap.data.materials.append(mat_suit)
    cc.assign_box_uv(obj_lap, scale=2.2)
    obj_lap.modifiers.new("Solidify", "SOLIDIFY").thickness = 0.0035
    cc.set_smooth(obj_lap, True)
    garments.append(obj_lap)

    # 5. Matching Pinstripe Trousers + Dark Oxford Shoes
    obj_tr = lt.extract_garment_shell(clean_mesh, mw, "Interviewer_Trousers", lambda c, n: c.z < pelvis_c.z + 0.06 and c.z > 0.08, inflate=0.014, smooth_iters=5, solidify_thick=0.0, subsurf_lvl=0, uv_scale=2.2)
    if obj_tr:
        obj_tr.data.materials.append(mat_suit)
        garments.append(obj_tr)

    for side in ("L", "R"):
        pb = rig.pose.bones[f"foot.{side}"]
        h = rig.matrix_world @ pb.head
        t = rig.matrix_world @ pb.tail
        mid = h * 0.45 + t * 0.55
        fwd = (t - h)
        fwd.z = 0.0
        fwd = fwd.normalized() if fwd.length > 1e-4 else Vector((0, -1, 0))
        yaw = math.atan2(-fwd.x, -fwd.y)
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        for v in bm.verts:
            is_f = v.co.y < 0
            v.co = Vector((v.co.x * (0.040 if is_f else 0.044) * 2, v.co.y * 0.135 * 2, (v.co.z + 0.5) * (0.034 if is_f else 0.052)))
        me = bpy.data.meshes.new(f"Interviewer_Shoe_{side}")
        bm.to_mesh(me)
        bm.free()
        so = bpy.data.objects.new(f"Interviewer_Shoe_{side}", me)
        bpy.context.collection.objects.link(so)
        so.location = Vector((mid.x, mid.y - 0.012, max(0.0, mid.z - 0.044)))
        so.rotation_euler = Euler((0, 0, yaw), "XYZ")
        so.data.materials.append(mat_shoe)
        so.modifiers.new("Subsurf", "SUBSURF").levels = 1
        cc.set_smooth(so, True)
        garments.append(so)

    bpy.data.meshes.remove(clean_mesh)

    # 6. JOURNALIST NOTEPAD (Left Hand, resting cleanly atop palm with ZERO finger clipping!)
    pad_pos = (wrist_l * 0.25 + hand_l_tip * 0.75) + Vector((-0.028, -0.032, 0.064))
    pad_root = bpy.data.objects.new("Interviewer_Notepad_Root", None)
    bpy.context.collection.objects.link(pad_root)
    pad_root.location = pad_pos
    pad_root.rotation_euler = Euler((math.radians(22), math.radians(-10), math.radians(16)), "XYZ")

    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, -0.005))
    cov = bpy.context.active_object
    cov.name = "Notepad_Cover"
    cov.scale = (0.14, 0.19, 0.008)
    bpy.ops.object.transform_apply(scale=True)
    cov.data.materials.append(mat_pad_cov)
    cov.parent = pad_root

    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0.003))
    pg = bpy.context.active_object
    pg.name = "Notepad_Pages"
    pg.scale = (0.132, 0.180, 0.010)
    bpy.ops.object.transform_apply(scale=True)
    pg.data.materials.append(mat_pad_pg)
    cc.assign_box_uv(pg, scale=5.0)
    pg.parent = pad_root

    pb_wl = rig.pose.bones["wrist.L"]
    rb_wl = rig.data.bones["wrist.L"]
    pad_mw = pad_root.matrix_world.copy()
    pad_root.parent = rig
    pad_root.parent_type = "BONE"
    pad_root.parent_bone = "wrist.L"
    pad_root.matrix_parent_inverse = (rig.matrix_world @ pb_wl.matrix @ Matrix.Translation((0, rb_wl.length, 0))).inverted()
    pad_root.matrix_world = pad_mw

    # 7. WOODEN PENCIL (Right Hand, parented to wrist.R!)
    pen_pos = (wrist_r * 0.30 + hand_r_tip * 0.70) + Vector((0.022, -0.016, 0.014))
    pen_root = bpy.data.objects.new("Interviewer_Pencil_Root", None)
    bpy.context.collection.objects.link(pen_root)
    pen_root.location = pen_pos
    pen_root.rotation_euler = Euler((math.radians(52), math.radians(-38), math.radians(15)), "XYZ")

    bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.0038, depth=0.145, location=(0, 0, 0))
    shaft = bpy.context.active_object
    shaft.name = "Pencil_Shaft"
    shaft.data.materials.append(mat_pencil)
    shaft.parent = pen_root

    bpy.ops.mesh.primitive_cone_add(vertices=8, radius1=0.0038, radius2=0.0005, depth=0.022, location=(0, 0, -0.083), rotation=(math.radians(180), 0, 0))
    tip = bpy.context.active_object
    tip.name = "Pencil_Lead"
    tip.data.materials.append(mat_graphite)
    tip.parent = pen_root

    pb_wr = rig.pose.bones["wrist.R"]
    rb_wr = rig.data.bones["wrist.R"]
    pen_mw = pen_root.matrix_world.copy()
    pen_root.parent = rig
    pen_root.parent_type = "BONE"
    pen_root.parent_bone = "wrist.R"
    pen_root.matrix_parent_inverse = (rig.matrix_world @ pb_wr.matrix @ Matrix.Translation((0, rb_wr.length, 0))).inverted()
    pen_root.matrix_world = pen_mw

    return garments


def main():
    lt.clear_scene()
    human, rig, landmarks = build_interviewer_character()
    build_interviewer_eyes(rig, landmarks)
    cc.add_oral_interior(rig, landmarks)
    obj_brow, obj_lash = build_interviewer_hair_and_brows(human, rig, landmarks)

    # 8 synced facial shape keys BEFORE posing
    cc.create_facial_shape_keys(human, landmarks, mustache_objs=(), brow_obj=obj_brow, lash_obj=obj_lash)

    # Pose seated leaning slightly forward with notepad & pencil
    pose_interviewer_seated(rig)

    # Build 1920s pinstripe three-piece suit + shoes + notepad + pencil
    garments = build_interviewer_wardrobe_and_props(human, rig)

    # Bind tailored garments via exact inverse-LBS to Interviewer_Rig
    cc.bind_garments_from_seated_pose(garments, human, rig)

    # Prune covered body faces & helper geometry
    neck_z_rest = landmarks["joint-neck"][0].z
    cc.prune_covered_body_faces(human, lambda c: (c.z > neck_z_rest - 0.05) or (abs(c.x) > 0.40 and c.z > 0.68))
    mask_mod = next((m for m in human.modifiers if m.type == "MASK"), None)
    if mask_mod:
        human.modifiers.remove(mask_mod)

    # Bake 5 Seated NLA Animation Clips (including pencil jotting on notepad during idle_listen!)
    anim_bones = [
        "spine05", "spine04", "spine03", "spine02", "spine01",
        "neck01", "neck02", "head",
        "clavicle.L", "upperarm01.L", "lowerarm01.L", "wrist.L",
        "clavicle.R", "upperarm01.R", "lowerarm01.R", "wrist.R",
        "upperleg01.L", "lowerleg01.L", "upperleg01.R", "lowerleg01.R",
    ]
    base_snap = cc.snapshot_pose(rig, anim_bones)

    def s2pi(t):
        return math.sin(t * 2.0 * math.pi)

    def c2pi(t):
        return math.cos(t * 2.0 * math.pi)

    def jot_envelope(t):
        # Smoothly jots a brief note in the middle of the 4.4s idle_listen loop!
        if 0.28 < t < 0.72:
            u = (t - 0.28) / 0.44
            return math.sin(u * math.pi) ** 1.2
        return 0.0

    clip_defs = [
        # 1. idle_listen (4.4s loop): attentive listening + occasional writing in notepad with pencil!
        ("idle_listen", 132, lambda t: {
            "spine02": (1.2 * s2pi(t), 0.6 * s2pi(t), 0.0),
            "head": (5.5 * jot_envelope(t) + 1.0 * s2pi(t), 1.5 * s2pi(t), 0.8 * c2pi(t)),
            "lowerarm01.R": (4.0 * jot_envelope(t), -3.0 * jot_envelope(t), 2.5 * math.sin(t * 24 * math.pi) * jot_envelope(t)),
            "wrist.R": (5.0 * math.sin(t * 28 * math.pi) * jot_envelope(t), 0.0, 4.0 * math.cos(t * 22 * math.pi) * jot_envelope(t)),
            "lowerarm01.L": (-2.0 * jot_envelope(t), 0.0, 0.0),
        }),
        # 2. idle_talk_1 (3.4s loop): animated question gesture with pencil hand
        ("idle_talk_1", 102, lambda t: {
            "spine03": (2.2 * s2pi(t), -1.2 * s2pi(t), 0.0),
            "head": (2.5 * math.sin(t * 4 * math.pi), 2.8 * s2pi(t), 1.4 * c2pi(t)),
            "upperarm01.R": (-6.0 * s2pi(t), -3.0 * s2pi(t), 0.0),
            "lowerarm01.R": (-12.0 * math.sin(t * 2 * math.pi + 0.3), -4.0 * s2pi(t), 5.0 * s2pi(t)),
            "wrist.R": (8.0 * math.sin(t * 4 * math.pi), 0.0, 0.0),
        }),
        # 3. idle_talk_2 (3.6s loop): glances briefly at notes then looks up inquiringly
        ("idle_talk_2", 108, lambda t: {
            "spine02": (2.0 * math.sin(t * 2 * math.pi), 1.5 * s2pi(t), 0.0),
            "head": (6.5 * max(0.0, math.sin(t * 2 * math.pi)) - 2.0, -2.5 * s2pi(t), -1.5 * s2pi(t)),
            "lowerarm01.L": (-6.0 * max(0.0, math.sin(t * 2 * math.pi)), 0.0, 0.0),
            "lowerarm01.R": (-7.0 * math.sin(t * 4 * math.pi), 3.0 * s2pi(t), 0.0),
        }),
        # 4. idle_talk_3 (3.6s loop): warm engaging lean & dual-hand conversation
        ("idle_talk_3", 108, lambda t: {
            "spine03": (2.8 * s2pi(t), 0.0, 0.0),
            "spine01": (1.8 * math.sin(t * 4 * math.pi), -1.8 * s2pi(t), 0.0),
            "head": (2.2 * math.sin(t * 4 * math.pi), 2.2 * s2pi(t), 1.2 * c2pi(t)),
            "lowerarm01.R": (-9.0 * s2pi(t), -3.5 * s2pi(t), 3.0 * s2pi(t)),
            "lowerarm01.L": (-5.0 * math.sin(t * 2 * math.pi + 0.8), 2.5 * s2pi(t), 0.0),
        }),
        # 5. nod (1.3s): crisp attentive journalist nod
        ("nod", 39, lambda t: {
            "neck01": (6.0 * (math.sin(t * math.pi) ** 1.4), 0.0, 0.0),
            "head": (9.5 * (math.sin(t * math.pi) ** 1.4), 0.0, -1.0 * math.sin(t * math.pi)),
            "spine01": (2.0 * math.sin(t * math.pi), 0.0, 0.0),
        }),
    ]
    cc.build_nla_clips(rig, base_snap, clip_defs, fps=30)

    tot_tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in bpy.data.objects if o.type == "MESH")
    print(f"=== TOTAL INTERVIEWER GLB TRIANGLES: {tot_tris} ===")

    bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
    bpy.ops.export_scene.gltf(
        filepath=OUT_GLB,
        export_format="GLB",
        use_selection=False,
        export_yup=True,
        export_apply=False,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
        export_image_format="AUTO",
        export_image_quality=84,
        export_skins=True,
        export_all_influences=False,
        export_morph=True,
        export_morph_normal=True,
        export_animations=True,
        export_animation_mode="NLA_TRACKS",
        export_nla_strips=True,
        export_optimize_animation_size=True,
        export_def_bones=False,
    )
    sz_mb = os.path.getsize(OUT_GLB) / (1024 * 1024)
    print(f"Exported {OUT_GLB} ({sz_mb:.2f} MB)!")


if __name__ == "__main__":
    main()
