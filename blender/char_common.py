#!/usr/bin/env python3
"""
Shared character production utilities for Blender 5.2 + MPFB2 -> glTF 2.0 (three.js):
- Bake procedural Pixar SSS + AO skin shader to clean 2D UV JPG texture
- Create all 8 anatomical facial shape keys (jawOpen, mouthWide, mouthRound, mouthClose,
  blinkL, blinkR, smile, browUp) synced across head, mustache, eyebrows, and eyelashes
- Exact inverse-LBS garment skinning from seated tailored pose onto the MPFB2 armature
- Clean NLA animation clip builder for three.js AnimationMixer
- glTF-native Principled BSDF material helper (100% parity between Blender and three.js)
"""

import os
import math
import bpy
import bmesh
from mathutils import Vector, Euler, Matrix, Quaternion
from mathutils.kdtree import KDTree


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


def make_gltf_pbr_mat(name, base_color=(0.5, 0.5, 0.5), diff_path=None, nor_path=None,
                      rough_path=None, roughness=0.65, metallic=0.0, normal_strength=1.0,
                      uv_scale=1.0, alpha_mode="OPAQUE", double_sided=False, sheen=0.0):
    """Build a 100% glTF 2.0-compliant Principled BSDF material (direct Image Texture -> BSDF)."""
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (300, 0)
    out.location = (600, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    mp = None
    if abs(uv_scale - 1.0) > 1e-3:
        tc = nt.nodes.new("ShaderNodeTexCoord")
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.inputs["Scale"].default_value = (uv_scale, uv_scale, uv_scale)
        nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])

    if diff_path and os.path.exists(diff_path):
        tex_d = nt.nodes.new("ShaderNodeTexImage")
        tex_d.image = load_image(diff_path, "sRGB")
        if mp:
            nt.links.new(mp.outputs["Vector"], tex_d.inputs["Vector"])
        nt.links.new(tex_d.outputs["Color"], bsdf.inputs["Base Color"])
        if alpha_mode != "OPAQUE":
            nt.links.new(tex_d.outputs["Alpha"], bsdf.inputs["Alpha"])
    else:
        bsdf.inputs["Base Color"].default_value = (*base_color, 1.0)

    if rough_path and os.path.exists(rough_path):
        tex_r = nt.nodes.new("ShaderNodeTexImage")
        tex_r.image = load_image(rough_path, "Non-Color")
        if mp:
            nt.links.new(mp.outputs["Vector"], tex_r.inputs["Vector"])
        nt.links.new(tex_r.outputs["Color"], bsdf.inputs["Roughness"])
    else:
        bsdf.inputs["Roughness"].default_value = roughness

    if nor_path and os.path.exists(nor_path):
        tex_n = nt.nodes.new("ShaderNodeTexImage")
        tex_n.image = load_image(nor_path, "Non-Color")
        if mp:
            nt.links.new(mp.outputs["Vector"], tex_n.inputs["Vector"])
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.inputs["Strength"].default_value = normal_strength
        nt.links.new(tex_n.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    bsdf.inputs["Metallic"].default_value = metallic
    # Never export KHR_materials_sheen (Blender 5.2 emits white sheenColorFactor [1,1,1] that washes out dark suits/velvet in three.js!)
    if "Sheen Weight" in bsdf.inputs:
        bsdf.inputs["Sheen Weight"].default_value = 0.0

    mat.use_backface_culling = not double_sided
    if hasattr(mat, "blend_method"):
        try:
            mat.blend_method = "BLEND" if alpha_mode == "BLEND" else ("CLIP" if alpha_mode == "CLIP" else "OPAQUE")
        except Exception:
            pass
    return mat


def bake_skin_to_image(human_obj, out_jpg_path, size=1024):
    """
    Bake the procedural Pixar skin + AO shader on human_obj onto its existing clean MPFB UV map
    using Cycles Metal GPU (DIFFUSE COLOR pass only), save JPG, and assign glTF-native skin material.
    """
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "METAL"
    prefs.get_devices()
    for d in prefs.devices:
        d.use = (d.type == "METAL")
    scene.cycles.device = "GPU"
    scene.cycles.samples = 16
    scene.cycles.use_denoising = False

    # Create bake target image & add unconnected active Image Texture node inside human's skin material
    img = bpy.data.images.new(name=f"{human_obj.name}_BakedSkin", width=size, height=size, alpha=False)
    mat = human_obj.data.materials[0]
    nt = mat.node_tree
    bake_node = nt.nodes.new("ShaderNodeTexImage")
    bake_node.image = img
    for n in nt.nodes:
        n.select = False
    bake_node.select = True
    nt.nodes.active = bake_node

    # Disable modifiers that alter UVs/topology temporarily, keep Mask helper active
    arm_mod = next((m for m in human_obj.modifiers if m.type == "ARMATURE"), None)
    sub_mod = next((m for m in human_obj.modifiers if m.type == "SUBSURF"), None)
    if arm_mod:
        arm_mod.show_viewport = False
        arm_mod.show_render = False
    if sub_mod:
        sub_mod.show_viewport = False
        sub_mod.show_render = False

    bpy.ops.object.select_all(action="DESELECT")
    human_obj.select_set(True)
    bpy.context.view_layer.objects.active = human_obj

    scene.render.bake.use_pass_direct = False
    scene.render.bake.use_pass_indirect = False
    scene.render.bake.use_pass_color = True
    scene.render.bake.margin = 8
    bpy.ops.object.bake(type="DIFFUSE")

    img.filepath_raw = out_jpg_path
    img.file_format = "JPEG"
    scene.render.image_settings.file_format = "JPEG"
    scene.render.image_settings.quality = 88
    img.save_render(out_jpg_path)
    print(f"Baked Pixar skin texture -> {out_jpg_path}")

    if arm_mod:
        arm_mod.show_viewport = True
        arm_mod.show_render = True

    # Swap to clean glTF-native PBR skin material using the baked JPG!
    gltf_skin = make_gltf_pbr_mat(
        f"{human_obj.name}_Skin_GLTF",
        diff_path=out_jpg_path,
        roughness=0.52,
        metallic=0.0,
        sheen=0.18,
    )
    human_obj.data.materials.clear()
    human_obj.data.materials.append(gltf_skin)
    return gltf_skin


def create_facial_shape_keys(human_obj, landmarks, mustache_objs=(), brow_obj=None, lash_obj=None):
    """
    Create all 8 required animation shape keys on human_obj in rest pose:
      jawOpen, mouthWide, mouthRound, mouthClose, blinkL, blinkR, smile, browUp
    Plus matching synced shape keys on mustache, eyebrow, and eyelash meshes so lip-sync,
    blinking, smiling, and brow raises move every facial attachment seamlessly!
    """
    l_eye = landmarks["joint-l-eye"][0]
    r_eye = landmarks["joint-r-eye"][0]
    lips_c, lips_mn, lips_mx = landmarks["lips"]
    head_c = landmarks["joint-head"][0]
    eye_z = 0.5 * (l_eye.z + r_eye.z)
    eye_y = 0.5 * (l_eye.y + r_eye.y)

    # Ensure Basis key exists
    def ensure_basis(obj):
        if not obj or obj.type != "MESH":
            return None
        if not obj.data.shape_keys:
            obj.shape_key_add(name="Basis", from_mix=False)
        return obj.data.shape_keys

    ensure_basis(human_obj)
    for mo in mustache_objs:
        ensure_basis(mo)
    ensure_basis(brow_obj)
    ensure_basis(lash_obj)

    mesh = human_obj.data
    body_vg = human_obj.vertex_groups.get("body")
    body_idx = body_vg.index if body_vg else -1
    lip_vg = human_obj.vertex_groups.get("lips")
    lip_idx = lip_vg.index if lip_vg else -1

    # Compute exact mouth slit Z and jaw hinge pivot
    lip_verts = [v.co for v in mesh.vertices if any(g.group == lip_idx and g.weight > 0.25 for g in v.groups)]
    mouth_z = sum(p.z for p in lip_verts) / max(1, len(lip_verts)) if lip_verts else lips_c.z
    mouth_y = min((p.y for p in lip_verts), default=lips_c.y)
    jaw_hinge = Vector((0.0, head_c.y - 0.015, mouth_z + 0.052))

    # Measure eyelid slit Z for left & right eyes
    def eyelid_mid_z(vg_name, fallback_z):
        vg = human_obj.vertex_groups.get(vg_name)
        if not vg:
            return fallback_z
        pts = [v.co for v in mesh.vertices if any(g.group == vg.index and g.weight > 0.2 for g in v.groups)]
        return (sum(p.z for p in pts) / len(pts)) if pts else fallback_z

    l_lid_z = eyelid_mid_z("helper-l-eyelashes-1", l_eye.z - 0.002)
    r_lid_z = eyelid_mid_z("helper-r-eyelashes-1", r_eye.z - 0.002)

    key_names = ["jawOpen", "mouthWide", "mouthRound", "mouthClose", "blinkL", "blinkR", "smile", "browUp"]
    body_keys = {k: human_obj.shape_key_add(name=k, from_mix=False) for k in key_names}

    # --- Sculpt each facial shape key cleanly on human_obj ---
    rot_jaw = Matrix.Rotation(math.radians(-16.0), 3, "X")  # opens jaw downward (+Z -> -Y -> -Z)

    for vi, v in enumerate(mesh.vertices):
        p = v.co.copy()
        if p.z < head_c.z - 0.16:
            continue

        # 1. jawOpen: smooth lower-jaw rotation around hinge + slight upper-lip lift so mouth clearly opens under mustache!
        if p.y < head_c.y + 0.03 and p.z < mouth_z + 0.025:
            # Below mouth line -> full jaw weight; above mouth line -> fades smoothly to 0
            if p.z <= mouth_z + 0.0015:
                # Taper sideways toward cheeks/ears and slightly down toward neck
                wx = max(0.0, 1.0 - max(0.0, (abs(p.x) - 0.032) / 0.048) ** 1.6)
                wz_low = max(0.0, min(1.0, (p.z - (head_c.z - 0.14)) / 0.055))
                w_jaw = wx * wz_low
                # Stronger right on lower lip & chin
                if abs(p.x) < 0.034 and abs(p.z - (mouth_z - 0.008)) < 0.015 and p.y < mouth_y + 0.025:
                    w_jaw = max(w_jaw, 0.96)
                dp = (rot_jaw @ (p - jaw_hinge)) + jaw_hinge - p
                # Slight downward/inward lower-lip opening boost
                body_keys["jawOpen"].data[vi].co = p + dp * w_jaw
            elif abs(p.x) < 0.036 and p.y < mouth_y + 0.024:
                # Subtle upper-lip lift (+3mm) so open mouth clearly shows beneath walrus mustache!
                wu = max(0.0, 1.0 - (p.z - mouth_z) / 0.024) * max(0.0, 1.0 - abs(p.x) / 0.036)
                body_keys["jawOpen"].data[vi].co = p + Vector((0.0, -0.002 * wu, 0.004 * wu))

        # 2. mouthWide: stretch mouth corners outward & slightly back (E / I)
        d_m = Vector(((p.x) / 0.052, (p.y - mouth_y) / 0.035, (p.z - mouth_z) / 0.026)).length
        if d_m < 1.0:
            w = (math.cos(d_m * math.pi * 0.5) ** 2)
            sgn = 1.0 if p.x >= 0 else -1.0
            corner_w = min(1.0, abs(p.x) / 0.026)
            body_keys["mouthWide"].data[vi].co = p + Vector((sgn * 0.0075 * w * corner_w, 0.004 * w * corner_w, 0.0015 * w * corner_w))

        # 3. mouthRound: purse lips forward into O/U + slight open oval
        if d_m < 1.0:
            w = (math.cos(d_m * math.pi * 0.5) ** 2)
            sgn = 1.0 if p.x >= 0 else -1.0
            corner_w = min(1.0, abs(p.x) / 0.025)
            z_open = -0.0055 * w if p.z < mouth_z else 0.0035 * w
            body_keys["mouthRound"].data[vi].co = p + Vector((-sgn * 0.007 * w * corner_w, -0.0085 * w, z_open))

        # 4. mouthClose: press upper & lower lips gently together (M / B / P)
        d_lip = Vector((p.x / 0.038, (p.y - mouth_y) / 0.028, (p.z - mouth_z) / 0.018)).length
        if d_lip < 1.0:
            w = (math.cos(d_lip * math.pi * 0.5) ** 2)
            dz_close = (mouth_z - p.z) * 0.55 * w
            body_keys["mouthClose"].data[vi].co = p + Vector((0.0, 0.0035 * w, dz_close))

        # 5 & 6. blinkL / blinkR: smoothly lower upper eyelid down over eyeball to meet lower lid!
        for kname, ec, lid_z in [("blinkL", l_eye, l_lid_z), ("blinkR", r_eye, r_lid_z)]:
            if p.y < ec.y + 0.006 and p.z > lid_z - 0.003:
                dx_e = (p.x - ec.x) / 0.024
                dz_e = (p.z - (lid_z + 0.006)) / 0.017
                de = math.hypot(dx_e, dz_e)
                if de < 1.0:
                    w = (math.cos(de * math.pi * 0.5) ** 1.6)
                    # Upper lid drops ~10.5mm and hugs eyeball forward curve (-1.8mm Y)
                    body_keys[kname].data[vi].co = p + Vector((0.0, -0.0018 * w, -0.0108 * w))

        # 7. smile: warm kindly smile (corners up/out, cheeks gently puffed, slight lower-lid crinkle!)
        d_sm = Vector((p.x / 0.068, (p.y - mouth_y) / 0.048, (p.z - (mouth_z + 0.010)) / 0.048)).length
        if d_sm < 1.0:
            w = (math.cos(d_sm * math.pi * 0.5) ** 2)
            sgn = 1.0 if p.x >= 0 else -1.0
            cx = min(1.0, abs(p.x) / 0.024)
            body_keys["smile"].data[vi].co = p + Vector((sgn * 0.0048 * w * cx, 0.0035 * w * cx - 0.0025 * w, 0.0065 * w * cx))

        # 8. browUp: raise brows & forehead expressively
        if p.y < eye_y + 0.015 and p.z > eye_z + 0.008:
            db = Vector((p.x / 0.068, (p.y - (eye_y - 0.018)) / 0.045, (p.z - (eye_z + 0.026)) / 0.032)).length
            if db < 1.0:
                w = (math.cos(db * math.pi * 0.5) ** 2)
                body_keys["browUp"].data[vi].co = p + Vector((0.0, -0.0012 * w, 0.0065 * w))

    # --- Sync matching morphs onto Mustache (follows jawOpen, mouthWide, mouthRound, smile!) ---
    for mo in mustache_objs:
        if not mo or mo.type != "MESH":
            continue
        m_keys = {k: mo.shape_key_add(name=k, from_mix=False) for k in ("jawOpen", "mouthWide", "mouthRound", "mouthClose", "smile")}
        for vi, v in enumerate(mo.data.vertices):
            p = v.co.copy()
            sgn = 1.0 if p.x >= 0 else -1.0
            out_w = min(1.0, abs(p.x) / 0.045)
            # jawOpen: gently lifts & parts mustache slightly up/outward so speaking mouth & lower lip are clearly seen!
            m_keys["jawOpen"].data[vi].co = p + Vector((sgn * 0.0035 * out_w, -0.0030, 0.0048 * (1.0 - 0.35 * out_w)))
            # mouthWide: sweeps mustache subtly wider
            m_keys["mouthWide"].data[vi].co = p + Vector((sgn * 0.0065 * out_w, 0.0025 * out_w, 0.0012))
            # mouthRound: pulls mustache forward & narrower
            m_keys["mouthRound"].data[vi].co = p + Vector((-sgn * 0.0055 * out_w, -0.0070, 0.0018))
            # mouthClose: settles mustache slightly down
            m_keys["mouthClose"].data[vi].co = p + Vector((0.0, 0.0015, -0.0018))
            # smile: lifts outer curled mustache tips cheerfully!
            m_keys["smile"].data[vi].co = p + Vector((sgn * 0.004 * out_w, 0.002 * out_w, 0.0055 * out_w + 0.0015))

    # --- Sync browUp onto Eyebrows ---
    if brow_obj and brow_obj.type == "MESH":
        bk = brow_obj.shape_key_add(name="browUp", from_mix=False)
        for vi, v in enumerate(brow_obj.data.vertices):
            p = v.co.copy()
            # Arch middle-inner brow upward smoothly
            w = max(0.35, 1.0 - max(0.0, (abs(p.x) - 0.032) / 0.030))
            bk.data[vi].co = p + Vector((0.0, -0.001 * w, 0.0062 * w))

    # --- Sync blinkL & blinkR onto Eyelashes ---
    if lash_obj and lash_obj.type == "MESH":
        lk_l = lash_obj.shape_key_add(name="blinkL", from_mix=False)
        lk_r = lash_obj.shape_key_add(name="blinkR", from_mix=False)
        for vi, v in enumerate(lash_obj.data.vertices):
            p = v.co.copy()
            if p.x > 0:
                lk_l.data[vi].co = p + Vector((0.0, -0.0015, -0.0102))
            else:
                lk_r.data[vi].co = p + Vector((0.0, -0.0015, -0.0102))

    print(f"Created 8 synced facial shape keys on {human_obj.name} + attachments.")


def add_oral_interior(rig, landmarks):
    """Add a warm dark oral cavity + subtle ivory upper teeth inside the mouth so jawOpen looks natural."""
    lips_c = landmarks["lips"][0]
    mat_mouth = make_gltf_pbr_mat("Oral_Cavity_Dark", base_color=(0.045, 0.012, 0.012), roughness=0.75)
    mat_teeth = make_gltf_pbr_mat("Oral_Teeth_Ivory", base_color=(0.76, 0.72, 0.64), roughness=0.28)

    # Dark inner mouth backdrop behind lips (prevents seeing through back of neck when talking!)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=14, ring_count=10, radius=0.026, location=(0.0, lips_c.y + 0.022, lips_c.z - 0.002))
    cav = bpy.context.active_object
    cav.name = f"{rig.name}_OralCavity"
    cav.scale = (1.18, 0.95, 0.85)
    bpy.ops.object.transform_apply(scale=True)
    cav.data.materials.append(mat_mouth)
    set_smooth(cav, True)

    # Subtle curved upper teeth arch slightly recessed behind upper lip
    bpy.ops.mesh.primitive_cylinder_add(vertices=18, radius=0.021, depth=0.0085, location=(0.0, lips_c.y + 0.018, lips_c.z + 0.0035))
    teeth = bpy.context.active_object
    teeth.name = f"{rig.name}_UpperTeeth"
    teeth.scale = (1.05, 0.78, 1.0)
    bpy.ops.object.transform_apply(scale=True)
    teeth.data.materials.append(mat_teeth)
    set_smooth(teeth, True)

    for obj in (cav, teeth):
        bone = rig.data.bones["head"]
        obj.parent = rig
        obj.parent_type = "BONE"
        obj.parent_bone = "head"
        obj.matrix_parent_inverse = (rig.matrix_world @ bone.matrix_local @ Matrix.Translation((0, bone.length, 0))).inverted()
    return [cav, teeth]


def bind_garments_from_seated_pose(garment_objs, human_obj, rig):
    """
    Exact inverse-LBS skinning:
    1. Evaluates posed human_obj (without Subsurf) and builds KDTree of posed body vertices.
    2. Transfers normalized bone weights (top 4 bones per vertex) onto every garment vertex.
    3. Computes exact per-vertex LBS matrix M_lbs in the current seated pose and transforms
       each garment vertex by M_lbs^-1 into rest pose!
    4. Parents each garment to rig with an Armature modifier -> ZERO double-transform and
       smooth organic suit/arm/torso deformation across every seated animation clip!
    """
    sub_mod = next((m for m in human_obj.modifiers if m.type == "SUBSURF"), None)
    prev_vp = sub_mod.show_viewport if sub_mod else False
    if sub_mod:
        sub_mod.show_viewport = False
    bpy.context.view_layer.update()

    dg = bpy.context.evaluated_depsgraph_get()
    eval_obj = human_obj.evaluated_get(dg)
    eval_mesh = eval_obj.to_mesh()
    mw_h = human_obj.matrix_world

    # Collect valid bone names from rig
    bone_names = set(rig.data.bones.keys())
    vg_idx_to_bone = {vg.index: vg.name for vg in human_obj.vertex_groups if vg.name in bone_names}
    body_vg_idx = human_obj.vertex_groups["body"].index

    # Precompute each bone's world-space LBS skinning transform M_b:
    # A vertex in rig-local rest space p_rest maps to rig-local posed space via:
    #   p_posed_rig = sum_b w_b * (pb.matrix @ rest_bone.matrix_local^-1) @ p_rest
    bone_skin_mats = {}
    for bname in bone_names:
        pb = rig.pose.bones[bname]
        rb = rig.data.bones[bname]
        bone_skin_mats[bname] = pb.matrix @ rb.matrix_local.inverted()

    # Build KDTree of posed body vertices (in rig-local space!)
    rig_mw_inv = rig.matrix_world.inverted()
    body_pts = []
    body_weights = []
    for v in eval_mesh.vertices:
        is_body = any(g.group == body_vg_idx and g.weight > 0.5 for g in v.groups)
        if not is_body:
            continue
        wlist = [(vg_idx_to_bone[g.group], g.weight) for g in v.groups if g.group in vg_idx_to_bone and g.weight > 0.01]
        if not wlist:
            continue
        wlist.sort(key=lambda x: -x[1])
        wlist = wlist[:4]
        tot_w = sum(w for _, w in wlist)
        wlist = [(bn, w / tot_w) for bn, w in wlist]
        p_rig = rig_mw_inv @ (mw_h @ v.co)
        body_pts.append(p_rig)
        body_weights.append(wlist)

    eval_obj.to_mesh_clear()
    if sub_mod:
        sub_mod.show_viewport = prev_vp

    kd = KDTree(len(body_pts))
    for i, pt in enumerate(body_pts):
        kd.insert(pt, i)
    kd.balance()

    for obj in garment_objs:
        if not obj or obj.type != "MESH":
            continue
        # Apply constructive modifiers cleanly; skip SUBSURF on already-dense clothing (>800 polys) to stay <=60k tris!
        for mod in list(obj.modifiers):
            if mod.type == "SUBSURF":
                if len(obj.data.polygons) > 500:
                    obj.modifiers.remove(mod)
                else:
                    mod.levels = 1
                    mod.render_levels = 1
            elif mod.type == "SOLIDIFY" and obj.name.endswith(("Trousers", "Shirt", "Tweed_Jacket", "Waistcoat", "Suit_Jacket")):
                # Full garment shells use double-sided PBR in glTF (saves ~18k hidden inner triangles!)
                obj.modifiers.remove(mod)
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        for mod in list(obj.modifiers):
            if mod.type != "ARMATURE":
                try:
                    bpy.ops.object.modifier_apply(modifier=mod.name)
                except Exception:
                    pass

        obj.vertex_groups.clear()
        vg_cache = {}
        mesh = obj.data
        mw_g = obj.matrix_world

        # Collars, lapels, ties, vest buttons, and pocket watch chains sit cleanly on the upper chest
        # (spine01) — rigid chest skinning prevents ANY tearing/twisting when neck or shoulders move!
        is_chest_rigid = any(tok in obj.name for tok in ("Collar", "Lapel", "Tie", "Button", "Watch_Chain", "Cylinder"))
        chest_bone = "spine01" if "spine01" in bone_skin_mats else None

        for vi, v in enumerate(mesh.vertices):
            p_world = mw_g @ v.co
            p_rig_posed = rig_mw_inv @ p_world

            if is_chest_rigid and chest_bone:
                top4 = [(chest_bone, 1.0)]
            else:
                # Smooth blend of 3 nearest body vertices' weights (excluding head/neck on jacket/vest shells!)
                nearest = kd.find_n(p_rig_posed, 3)
                accum = {}
                for _, idx_b, dist in nearest:
                    inv_d = 1.0 / (dist + 0.004)
                    for bn, bw in body_weights[idx_b]:
                        if bn in ("head", "neck02", "neck01") and any(t in obj.name for t in ("Jacket", "Waistcoat", "Shirt")):
                            bn = "spine01" if "spine01" in bone_skin_mats else bn
                        accum[bn] = accum.get(bn, 0.0) + bw * inv_d
                top4 = sorted(accum.items(), key=lambda x: -x[1])[:4]
                tot = sum(w for _, w in top4) or 1.0
                top4 = [(bn, w / tot) for bn, w in top4]

            # Build exact blended LBS matrix M_lbs
            m_lbs = Matrix(((0.0, 0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 0.0)))
            for bn, w in top4:
                m_lbs = m_lbs + bone_skin_mats[bn] * w
                if bn not in vg_cache:
                    vg_cache[bn] = obj.vertex_groups.new(name=bn)
                vg_cache[bn].add([vi], w, "REPLACE")

            # Transform vertex cleanly back to rig-local rest space!
            try:
                p_rest = m_lbs.inverted() @ p_rig_posed
            except ValueError:
                p_rest = p_rig_posed
            v.co = p_rest

        mesh.update()
        # Reset object transform to identity under rig parent + add Armature modifier!
        obj.parent = rig
        obj.parent_type = "OBJECT"
        obj.matrix_parent_inverse = Matrix.Identity(4)
        obj.matrix_basis = Matrix.Identity(4)
        arm = obj.modifiers.new("Armature", "ARMATURE")
        arm.object = rig

    bpy.context.view_layer.update()
    print(f"Bound {len(garment_objs)} tailored garments via exact inverse-LBS to {rig.name}.")


def prune_covered_body_faces(human_obj, keep_fn):
    """
    Delete helper geometry AND hidden body faces covered by the tailored suit/trousers
    (keeps visible head, neck, ears, hands, wrists) so triangle counts stay <= 50k AND zero
    skin ever pokes through animated clothing! Works cleanly with shape keys intact.
    """
    body_vg = human_obj.vertex_groups.get("body")
    body_idx = body_vg.index if body_vg else -1
    body_verts = {
        v.index for v in human_obj.data.vertices
        if body_idx < 0 or any(g.group == body_idx and g.weight > 0.5 for g in v.groups)
    }
    bpy.ops.object.select_all(action="DESELECT")
    human_obj.select_set(True)
    bpy.context.view_layer.objects.active = human_obj
    bpy.ops.object.mode_set(mode="EDIT")
    bm = bmesh.from_edit_mesh(human_obj.data)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    to_del = []
    for f in bm.faces:
        if any(v.index not in body_verts for v in f.verts):
            to_del.append(f)
            continue
        c = f.calc_center_median()
        if not keep_fn(c):
            to_del.append(f)
    bmesh.ops.delete(bm, geom=to_del, context="FACES")
    bmesh.update_edit_mesh(human_obj.data)
    bpy.ops.object.mode_set(mode="OBJECT")
    print(f"Pruned covered/helper faces on {human_obj.name}: {len(human_obj.data.polygons)} polys remaining.")


def snapshot_pose(rig, bone_names):
    snap = {}
    for bn in bone_names:
        pb = rig.pose.bones.get(bn)
        if not pb:
            continue
        pb.rotation_mode = "QUATERNION"
        snap[bn] = pb.rotation_quaternion.copy()
    return snap


def build_nla_clips(rig, base_snap, clip_defs, fps=30):
    """
    Create named Actions and push each onto its own NLA Track on rig so glTF exports
    every clip cleanly for three.js AnimationMixer.
    clip_defs: list of (clip_name, n_frames, keyframe_fn(t_norm) -> dict[bone_name -> Euler_deg])
    """
    bpy.context.scene.render.fps = fps
    if not rig.animation_data:
        rig.animation_data_create()

    # Clear existing NLA tracks
    for tr in list(rig.animation_data.nla_tracks):
        rig.animation_data.nla_tracks.remove(tr)

    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="POSE")

    for clip_name, n_frames, delta_fn in clip_defs:
        action = bpy.data.actions.new(name=clip_name)
        rig.animation_data.action = action
        # Sample smoothly every 6 frames (+ final frame matching frame 1 for seamless loops)
        sample_frames = list(range(1, n_frames, 6)) + [n_frames]
        for fr in sample_frames:
            t_norm = (fr - 1) / max(1, (n_frames - 1))
            deltas = delta_fn(t_norm)
            for bn, base_q in base_snap.items():
                pb = rig.pose.bones.get(bn)
                if not pb:
                    continue
                pb.rotation_mode = "QUATERNION"
                if bn in deltas:
                    rx, ry, rz = deltas[bn]
                    dq = Euler((math.radians(rx), math.radians(ry), math.radians(rz)), "XYZ").to_quaternion()
                    pb.rotation_quaternion = base_q @ dq
                else:
                    pb.rotation_quaternion = base_q
                pb.keyframe_insert(data_path="rotation_quaternion", frame=fr)

        # Restore exact base pose after keying
        for bn, base_q in base_snap.items():
            pb = rig.pose.bones.get(bn)
            if pb:
                pb.rotation_quaternion = base_q

        track = rig.animation_data.nla_tracks.new()
        track.name = clip_name
        strip = track.strips.new(clip_name, 1, action)
        strip.name = clip_name
        rig.animation_data.action = None

    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()
    print(f"Baked {len(clip_defs)} NLA animation clips onto {rig.name}: {[c[0] for c in clip_defs]}")
