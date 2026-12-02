#!/usr/bin/env python3
"""
Production Sir Arthur Conan Doyle (age 68, 1927) -> assets/doyle.glb & blender/doyle.blend
- Sculpted MPFB2 character + baked 1024x1024 Pixar SSS+AO skin texture
- 8 synced facial shape keys: jawOpen, mouthWide, mouthRound, mouthClose, blinkL, blinkR, smile, browUp
- Separate eye.L / eye.R bones with steel-blue/hazel Pixar irises + glossy catchlight corneas
- Lush layered alpha hair cards: giant curled silver walrus mustache (moves with jawOpen/smile/visemes!),
  thinning combed-back silver hair, bushy salt-and-pepper brows, dark eyelashes
- Tailored 1927 tobacco-brown herringbone tweed three-piece suit, camel waistcoat, white Edwardian
  collar & cuffs, tartan silk tie, gleaming gold Albert pocket-watch chain & fob, dark leather Oxford
  shoes, curved briar smoking pipe (parented to right wrist)
- 7 seated NLA animation clips: idle_listen, idle_talk_1, idle_talk_2, idle_talk_3, nod, laugh, lean_forward
"""

import os
import sys
import math
import random
import bpy
import bmesh
from mathutils import Vector, Euler, Matrix

BLENDER_DIR = "/Users/emil2ka/.gemini/antigravity/scratch/doyle-interview/blender"
if BLENDER_DIR not in sys.path:
    sys.path.insert(0, BLENDER_DIR)

import build_doyle_looktest as lt
import char_common as cc

PROJECT_DIR = "/Users/emil2ka/.gemini/antigravity/scratch/doyle-interview"
GLTF_TEX = os.path.join(BLENDER_DIR, "gltf_textures")
OUT_GLB = os.path.join(PROJECT_DIR, "assets", "doyle.glb")
OUT_BLEND = os.path.join(BLENDER_DIR, "doyle.blend")


def add_oxford_shoes(rig, mat_shoe):
    """Build sculpted dark polished Edwardian leather Oxford shoes on Doyle's posed feet."""
    shoes = []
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
            # Sleek rounded Oxford toe tapering forward (-Y), wider at heel (+Y)
            is_front = v.co.y < 0
            w = 0.044 if is_front else 0.048
            h_s = 0.036 if is_front else 0.056
            v.co = Vector((v.co.x * w * 2, v.co.y * 0.145 * 2, (v.co.z + 0.5) * h_s))
        me = bpy.data.meshes.new(f"Doyle_Shoe_{side}")
        bm.to_mesh(me)
        bm.free()
        obj = bpy.data.objects.new(f"Doyle_Shoe_{side}", me)
        bpy.context.collection.objects.link(obj)
        obj.location = Vector((mid.x, mid.y - 0.015, max(0.0, mid.z - 0.048)))
        obj.rotation_euler = Euler((0.0, 0.0, yaw), "XYZ")
        obj.data.materials.append(mat_shoe)
        sub = obj.modifiers.new("Subsurf", "SUBSURF")
        sub.levels = 2
        sub.render_levels = 2
        cc.set_smooth(obj, True)
        shoes.append(obj)
    return shoes


def build_doyle_gltf_eyes(rig, landmarks):
    """Build glTF-compatible Pixar eyes parented directly to eye.L and eye.R bones for procedural gaze."""
    mat_iris = cc.make_gltf_pbr_mat(
        "Doyle_Eye_Iris_GLTF",
        diff_path=os.path.join(GLTF_TEX, "doyle_iris.jpg"),
        roughness=0.14,  # glossy wet sclera & iris gives bright real-time catchlights in three.js!
        metallic=0.0,
    )
    eye_objs = []
    for side, hname, bone_name in [("L", "helper-l-eye", "eye.L"), ("R", "helper-r-eye", "eye.R")]:
        c_eye, mn_e, mx_e = landmarks[hname]
        r_eye = 0.5 * (mx_e.x - mn_e.x) * 0.98

        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=28, v_segments=20, radius=r_eye)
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

        me = bpy.data.meshes.new(f"Doyle_Eyeball_{side}")
        bm.to_mesh(me)
        bm.free()
        obj_eye = bpy.data.objects.new(f"Doyle_Eyeball_{side}", me)
        bpy.context.collection.objects.link(obj_eye)
        obj_eye.data.materials.append(mat_iris)
        cc.set_smooth(obj_eye, True)

        # Parent to eye.L / eye.R bone so three.js gaze solver rotates eye bones directly!
        bone = rig.data.bones[bone_name]
        obj_eye.parent = rig
        obj_eye.parent_type = "BONE"
        obj_eye.parent_bone = bone_name
        obj_eye.matrix_parent_inverse = (rig.matrix_world @ bone.matrix_local @ Matrix.Translation((0, bone.length, 0))).inverted()
        obj_eye.matrix_world = Matrix.Translation(c_eye)
        eye_objs.append(obj_eye)

    return eye_objs


def swap_doyle_materials_to_gltf():
    """Replace Blender-only procedural shaders on hair, clothing, and props with crisp glTF-native PBR materials."""
    mat_tweed = cc.make_gltf_pbr_mat(
        "Doyle_Tweed_GLTF",
        diff_path=os.path.join(GLTF_TEX, "doyle_tweed_diff.jpg"),
        nor_path=os.path.join(GLTF_TEX, "tweed_nor.jpg"),
        roughness=0.88,
        normal_strength=1.8,
        uv_scale=3.0,
        sheen=0.25,
        double_sided=True,
    )
    mat_vest = cc.make_gltf_pbr_mat(
        "Doyle_Vest_GLTF",
        diff_path=os.path.join(GLTF_TEX, "doyle_vest_diff.jpg"),
        nor_path=os.path.join(GLTF_TEX, "tweed_nor.jpg"),
        roughness=0.86,
        normal_strength=1.4,
        uv_scale=3.4,
        sheen=0.22,
        double_sided=True,
    )
    mat_shirt = cc.make_gltf_pbr_mat("Doyle_Shirt_GLTF", base_color=(0.76, 0.72, 0.65), roughness=0.68)
    mat_tie = cc.make_gltf_pbr_mat(
        "Doyle_Tie_GLTF",
        diff_path=os.path.join(GLTF_TEX, "doyle_tie_diff.jpg"),
        roughness=0.38,
        uv_scale=2.2,
    )
    mat_gold = cc.make_gltf_pbr_mat("Doyle_Gold_GLTF", base_color=(0.86, 0.65, 0.22), roughness=0.24, metallic=0.95)
    mat_btn = cc.make_gltf_pbr_mat("Doyle_Button_GLTF", base_color=(0.045, 0.025, 0.015), roughness=0.32)
    mat_must = cc.make_gltf_pbr_mat(
        "Doyle_Mustache_GLTF",
        diff_path=os.path.join(GLTF_TEX, "doyle_mustache_rgba.png"),
        nor_path=os.path.join(GLTF_TEX, "hair_nor.jpg"),
        roughness=0.52,
        normal_strength=1.1,
        alpha_mode="BLEND",
        double_sided=True,
    )
    mat_hair = cc.make_gltf_pbr_mat(
        "Doyle_Hair_GLTF",
        diff_path=os.path.join(GLTF_TEX, "doyle_hair_rgba.png"),
        nor_path=os.path.join(GLTF_TEX, "hair_nor.jpg"),
        roughness=0.54,
        normal_strength=1.0,
        alpha_mode="BLEND",
        double_sided=True,
    )
    mat_hair_vol = cc.make_gltf_pbr_mat(
        "Doyle_HairVol_GLTF",
        diff_path=os.path.join(GLTF_TEX, "doyle_hair_vol_diff.jpg"),
        nor_path=os.path.join(GLTF_TEX, "combed_hair_nor.jpg"),
        roughness=0.58,
        normal_strength=1.1,
        uv_scale=2.5,
    )
    mat_brow = cc.make_gltf_pbr_mat(
        "Doyle_Brow_GLTF",
        diff_path=os.path.join(GLTF_TEX, "doyle_brow_rgba.png"),
        nor_path=os.path.join(GLTF_TEX, "hair_nor.jpg"),
        roughness=0.56,
        normal_strength=1.0,
        alpha_mode="BLEND",
        double_sided=True,
    )
    mat_must_core = cc.make_gltf_pbr_mat("Doyle_MustCore_GLTF", base_color=(0.14, 0.135, 0.13), roughness=0.82)
    mat_lash = cc.make_gltf_pbr_mat("Doyle_Lash_GLTF", base_color=(0.025, 0.020, 0.018), roughness=0.55)
    mat_briar = cc.make_gltf_pbr_mat(
        "Pipe_Briar_GLTF",
        diff_path=os.path.join(GLTF_TEX, "walnut_dark_diff.jpg"),
        roughness=0.26,
        uv_scale=4.0,
    )
    mat_stem = cc.make_gltf_pbr_mat("Pipe_Stem_GLTF", base_color=(0.02, 0.02, 0.024), roughness=0.18)

    mapping = {
        "Doyle_Tweed_Jacket": mat_tweed,
        "Doyle_Jacket_Lapels": mat_tweed,
        "Doyle_Trousers": mat_tweed,
        "Doyle_Waistcoat": mat_vest,
        "Doyle_Shirt": mat_shirt,
        "Doyle_Shirt_Collar": mat_shirt,
        "Doyle_Tie_Knot": mat_tie,
        "Doyle_Tie_Blade": mat_tie,
        "Doyle_Watch_Chain": mat_gold,
        "Doyle_Mustache_Cards": mat_must,
        "Doyle_Mustache_Core": mat_must_core,
        "Doyle_Hair_Cards": mat_hair,
        "Doyle_Hair_CombedVolume": mat_hair_vol,
        "Doyle_Eyebrows": mat_brow,
        "Doyle_Eyelashes": mat_lash,
        "Pipe_Bowl": mat_briar,
        "Pipe_Stem": mat_stem,
    }
    for obj in bpy.data.objects:
        if obj.type != "MESH":
            continue
        if obj.name in mapping:
            obj.data.materials.clear()
            obj.data.materials.append(mapping[obj.name])
        elif obj.data.materials:
            m0 = obj.data.materials[0].name
            if "Tweed_Jacket" in m0:
                obj.data.materials[0] = mat_tweed
            elif "Shirt_White" in m0:
                obj.data.materials[0] = mat_shirt
            elif "Horn_Button" in m0:
                obj.data.materials[0] = mat_btn
            elif "Gold_Antique" in m0:
                obj.data.materials[0] = mat_gold


def main():
    lt.clear_scene()
    # 1. Build sculpted Doyle & rig (in A-pose rest)
    human, rig, landmarks = lt.build_doyle_character()

    # 2. Bake procedural Pixar SSS+AO skin shader onto clean 1024x1024 UV JPG texture!
    skin_jpg = os.path.join(GLTF_TEX, "doyle_skin_baked.jpg")
    cc.bake_skin_to_image(human, skin_jpg, size=1024)

    # Remove render-heavy Subsurf on Doyle_Body (MPFB basemesh + smooth normals is super clean at ~6k head/hands!)
    sub_body = human.modifiers.get("Subsurf")
    if sub_body:
        human.modifiers.remove(sub_body)

    # 3. Build glTF eyes (parented to eye.L / eye.R), oral cavity/teeth, and hair/mustache/brows/lashes!
    build_doyle_gltf_eyes(rig, landmarks)
    cc.add_oral_interior(rig, landmarks)
    hair_objs = lt.build_doyle_hair_and_mustache(human, rig, landmarks)

    # Find mustache, brow, lash objects for synced facial shape keys
    must_cards = bpy.data.objects.get("Doyle_Mustache_Cards")
    must_core = bpy.data.objects.get("Doyle_Mustache_Core")
    brows_obj = bpy.data.objects.get("Doyle_Eyebrows")
    lash_obj = bpy.data.objects.get("Doyle_Eyelashes")

    # Apply Subsurf level 1 on combed hair volume cleanly
    hvol = bpy.data.objects.get("Doyle_Hair_CombedVolume")
    if hvol:
        for m in list(hvol.modifiers):
            if m.type == "SUBSURF":
                m.levels = 1
                m.render_levels = 1

    # 4. Create all 8 synced facial shape keys BEFORE posing (axis-aligned exact symmetry!)
    cc.create_facial_shape_keys(
        human, landmarks,
        mustache_objs=[o for o in (must_cards, must_core) if o],
        brow_obj=brows_obj,
        lash_obj=lash_obj,
    )

    # 5. Pose Doyle into his dignified seated Chesterfield armchair posture
    lt.pose_doyle_seated(rig)
    # Neutralize head turn slightly in base seated pose (three.js procedural gaze turns head toward Interviewer/Camera!)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="POSE")
    for bn, rx, ry, rz in [("neck01", 3.5, 0.0, 0.0), ("neck02", 2.0, 0.0, 0.0), ("head", 3.0, 0.0, 0.0)]:
        pb = rig.pose.bones.get(bn)
        if pb:
            pb.rotation_mode = "XYZ"
            pb.rotation_euler = Euler((math.radians(rx), math.radians(ry), math.radians(rz)), "XYZ")
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()

    # 6. Build tailored 3-piece herringbone tweed suit, tie, gold watch chain, briar pipe, and dark leather Oxford shoes!
    pose_info = lt.build_doyle_wardrobe_and_pipe(human, rig)
    mat_shoe = cc.make_gltf_pbr_mat("Doyle_Leather_Shoe", base_color=(0.045, 0.022, 0.014), roughness=0.28)
    shoe_objs = add_oxford_shoes(rig, mat_shoe)

    # Convert pipe stem curve to mesh & parent entire pipe cleanly to wrist.R bone so it animates with gestures!
    pipe_stem = bpy.data.objects.get("Pipe_Stem")
    if pipe_stem and pipe_stem.type == "CURVE":
        bpy.ops.object.select_all(action="DESELECT")
        pipe_stem.select_set(True)
        bpy.context.view_layer.objects.active = pipe_stem
        bpy.ops.object.convert(target="MESH")
    # Remove flat pipe smoke ribbon from character GLB (three.js renders live rising 3D smoke particles on outro!)
    pipe_smoke = bpy.data.objects.get("Pipe_Smoke")
    if pipe_smoke:
        bpy.data.objects.remove(pipe_smoke, do_unlink=True)

    pipe_root = bpy.data.objects.get("Doyle_Pipe_Root")
    if pipe_root:
        pipe_mw = pipe_root.matrix_world.copy()
        bone = rig.data.bones["wrist.R"]
        pb = rig.pose.bones["wrist.R"]
        pipe_root.parent = rig
        pipe_root.parent_type = "BONE"
        pipe_root.parent_bone = "wrist.R"
        # Compute parent inverse in CURRENT posed wrist.R world frame so pipe stays locked in hand!
        wrist_world_posed = rig.matrix_world @ pb.matrix @ Matrix.Translation((0, bone.length, 0))
        pipe_root.matrix_parent_inverse = wrist_world_posed.inverted()
        pipe_root.matrix_world = pipe_mw

    # 7. Collect all garment meshes and bind them via exact inverse-LBS to Doyle_Rig!
    garment_names_exclude = {
        "Doyle_Body", "Doyle_Rig", "Doyle_Eyeball_L", "Doyle_Eyeball_R",
        "Doyle_Mustache_Cards", "Doyle_Mustache_Core", "Doyle_Hair_Cards",
        "Doyle_Hair_CombedVolume", "Doyle_Eyebrows", "Doyle_Eyelashes",
        "Doyle_Pipe_Root", "Pipe_Bowl", "Pipe_Stem",
    }
    garment_objs = [
        o for o in bpy.data.objects
        if o.type == "MESH"
        and o.name not in garment_names_exclude
        and not o.name.startswith("Doyle_Rig_")
        and o.parent != pipe_root
    ]

    # Swap all materials to crisp glTF-native PBR before skinning/export
    swap_doyle_materials_to_gltf()

    # Keep total Doyle triangle count strictly <= 58k (budget <= 60k!)
    for dec_name, ratio in [
        ("Doyle_Watch_Chain", 0.45),
        ("Doyle_Trousers", 0.50),
        ("Doyle_Tweed_Jacket", 0.64),
        ("Doyle_Waistcoat", 0.60),
        ("Doyle_Shirt_Collar", 0.55),
        ("Doyle_Shoe_L", 0.50),
        ("Doyle_Shoe_R", 0.50),
        ("Doyle_Hair_CombedVolume", 0.55),
    ]:
        do = bpy.data.objects.get(dec_name)
        if do and do.type == "MESH":
            dm = do.modifiers.new("Decimate", "DECIMATE")
            dm.ratio = ratio

    cc.bind_garments_from_seated_pose(garment_objs, human, rig)

    # 8. Prune covered body faces on Doyle_Body (keep head/neck z > neck_base-0.06, and hands beyond elbows!)
    # Measure rest-space landmarks on human.data
    neck_z_rest = landmarks["joint-neck"][0].z
    l_sh_rest = landmarks["joint-l-shoulder"][0]
    def keep_visible_skin(c_rest):
        # Keep head, face, ears, neck
        if c_rest.z > neck_z_rest - 0.05:
            return True
        # Keep hands & wrists (in A-pose, wrists are |x| > 0.44m!)
        if abs(c_rest.x) > 0.42 and c_rest.z > 0.72:
            return True
        return False
    cc.prune_covered_body_faces(human, keep_visible_skin)

    # Remove helper/mask modifiers so glTF doesn't export hidden helper verts
    mask_mod = next((m for m in human.modifiers if m.type == "MASK"), None)
    if mask_mod:
        human.modifiers.remove(mask_mod)

    # 9. Bake all 7 Seated NLA Animation Clips onto Doyle_Rig!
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

    clip_defs = [
        # 1. idle_listen (4.0s loop): gentle breathing sway + subtle relaxed pipe hand shift
        ("idle_listen", 120, lambda t: {
            "spine02": (1.2 * s2pi(t), 0.8 * s2pi(t), 0.0),
            "spine01": (0.8 * s2pi(t), -0.5 * s2pi(t), 0.0),
            "head": (1.0 * math.sin(t * 2 * math.pi + 0.6), 1.5 * s2pi(t), 0.6 * c2pi(t)),
            "lowerarm01.R": (2.2 * s2pi(t), 1.2 * s2pi(t), 0.0),
            "wrist.R": (2.5 * math.sin(t * 4 * math.pi), 0.0, 1.5 * s2pi(t)),
            "lowerarm01.L": (0.8 * s2pi(t), 0.0, 0.0),
        }),
        # 2. idle_talk_1 (3.6s loop): warm storytelling gesture with pipe hand
        ("idle_talk_1", 108, lambda t: {
            "spine03": (2.2 * s2pi(t), 1.5 * s2pi(t), 0.0),
            "spine01": (1.6 * s2pi(t), 1.8 * math.sin(t * 2 * math.pi + 0.4), 0.0),
            "head": (2.4 * math.sin(t * 4 * math.pi), 2.5 * s2pi(t), 1.5 * c2pi(t)),
            "upperarm01.R": (-5.5 * math.sin(t * 2 * math.pi), 3.0 * s2pi(t), -2.5 * s2pi(t)),
            "lowerarm01.R": (-9.0 * math.sin(t * 2 * math.pi + 0.3), -4.0 * s2pi(t), 3.5 * s2pi(t)),
            "wrist.R": (6.0 * math.sin(t * 4 * math.pi), 4.0 * s2pi(t), 0.0),
            "lowerarm01.L": (-3.0 * math.sin(t * 2 * math.pi + 1.0), 0.0, 0.0),
        }),
        # 3. idle_talk_2 (3.6s loop): open left hand emphasizing a point + warm head cadence
        ("idle_talk_2", 108, lambda t: {
            "spine02": (2.0 * s2pi(t), -1.8 * s2pi(t), 0.0),
            "head": (2.0 * math.sin(t * 4 * math.pi + 0.5), -2.8 * s2pi(t), -1.8 * s2pi(t)),
            "upperarm01.L": (-5.0 * math.sin(t * 2 * math.pi), -2.5 * s2pi(t), 3.0 * s2pi(t)),
            "lowerarm01.L": (-11.0 * math.sin(t * 2 * math.pi + 0.2), 4.5 * s2pi(t), -4.0 * s2pi(t)),
            "wrist.L": (-6.0 * math.sin(t * 4 * math.pi), -4.0 * s2pi(t), 0.0),
            "lowerarm01.R": (2.5 * s2pi(t), 0.0, 0.0),
        }),
        # 4. idle_talk_3 (4.0s loop): reflective twin-hand literary cadence
        ("idle_talk_3", 120, lambda t: {
            "spine03": (2.8 * math.sin(t * 2 * math.pi), 0.0, 0.0),
            "spine01": (1.5 * math.sin(t * 4 * math.pi), 2.0 * s2pi(t), 0.0),
            "head": (2.8 * math.sin(t * 2 * math.pi + 0.8), 2.2 * math.sin(t * 4 * math.pi), 1.4 * s2pi(t)),
            "upperarm01.R": (-3.8 * s2pi(t), 2.0 * s2pi(t), 0.0),
            "lowerarm01.R": (-6.5 * math.sin(t * 4 * math.pi), -3.0 * s2pi(t), 2.0 * s2pi(t)),
            "upperarm01.L": (-3.5 * math.sin(t * 2 * math.pi + 1.2), 0.0, 2.0 * s2pi(t)),
            "lowerarm01.L": (-6.0 * math.sin(t * 2 * math.pi + 1.2), 3.0 * s2pi(t), 0.0),
        }),
        # 5. nod (1.4s): warm attentive listening nod
        ("nod", 42, lambda t: {
            "neck01": (5.5 * math.sin(t * math.pi) ** 1.4, 0.0, 0.0),
            "head": (8.5 * math.sin(t * math.pi) ** 1.4, 0.0, 1.0 * math.sin(t * math.pi)),
            "spine01": (1.8 * math.sin(t * math.pi), 0.0, 0.0),
        }),
        # 6. laugh (2.2s, triggered on Line 10 "Quite true!"): hearty Edwardian chuckle!
        ("laugh", 66, lambda t: {
            "spine03": (-4.0 * math.sin(t * math.pi) + 2.2 * math.sin(t * 8 * math.pi) * math.sin(t * math.pi), 0.0, 0.0),
            "spine01": (-3.0 * math.sin(t * math.pi) + 1.8 * math.sin(t * 8 * math.pi) * math.sin(t * math.pi), 0.0, 0.0),
            "clavicle.L": (0.0, 0.0, 4.5 * math.sin(t * 8 * math.pi) * math.sin(t * math.pi)),
            "clavicle.R": (0.0, 0.0, -4.5 * math.sin(t * 8 * math.pi) * math.sin(t * math.pi)),
            "head": (-7.5 * math.sin(t * math.pi) + 2.5 * math.sin(t * 8 * math.pi) * math.sin(t * math.pi), 2.0 * math.sin(t * math.pi), 2.5 * math.sin(t * math.pi)),
            "lowerarm01.R": (-7.0 * math.sin(t * math.pi), 0.0, 0.0),
        }),
        # 7. lean_forward (2.6s, triggered on Line 24 "Observe."): leaning intently forward!
        ("lean_forward", 78, lambda t: {
            "spine05": (5.0 * math.sin(t * math.pi) ** 0.7, 0.0, 0.0),
            "spine04": (4.5 * math.sin(t * math.pi) ** 0.7, 0.0, 0.0),
            "spine03": (4.0 * math.sin(t * math.pi) ** 0.7, 0.0, 0.0),
            "spine01": (3.0 * math.sin(t * math.pi) ** 0.7, 0.0, 0.0),
            "neck01": (-4.5 * math.sin(t * math.pi) ** 0.7, 0.0, 0.0),
            "head": (-4.0 * math.sin(t * math.pi) ** 0.7, 0.0, 0.0),
            "upperarm01.R": (-7.0 * math.sin(t * math.pi) ** 0.7, 0.0, -3.0 * math.sin(t * math.pi)),
            "lowerarm01.R": (-10.0 * math.sin(t * math.pi) ** 0.7, -4.0 * math.sin(t * math.pi), 0.0),
        }),
    ]
    cc.build_nla_clips(rig, base_snap, clip_defs, fps=30)

    # Count total triangles to verify <= 60k budget!
    tot_tris = 0
    for o in bpy.data.objects:
        if o.type == "MESH":
            tris = sum(len(p.vertices) - 2 for p in o.data.polygons)
            tot_tris += tris
            print(f"  Mesh {o.name:28s}: {tris:6d} tris, shape_keys={len(o.data.shape_keys.key_blocks) if o.data.shape_keys else 0}")
    print(f"=== TOTAL DOYLE GLB TRIANGLES: {tot_tris} ===")

    bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
    print(f"Saved {OUT_BLEND}")

    # Export clean compact glTF 2.0 binary (.glb) with NLA animations, shape keys, normals & tangents!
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
