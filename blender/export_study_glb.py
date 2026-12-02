#!/usr/bin/env python3
"""
Windlesham Study (Crowborough, Sussex · 1927) + Simplified Exterior Manor Facade -> assets/study.glb
Includes every environment requirement & Sherlock Holmes reference from spec §§5.5 & 6:
  - 6.4m x 5.4m x 3.6m Edwardian study: herringbone oak parquet, crimson Persian rug, dark walnut
    wainscoting, bottle-green damask wallpaper, ceiling beams & molding
  - Hero stone & dark walnut fireplace centered on far wall (+Y) with logs, embers, mantel clock,
    brass candlesticks, classical neutral bust, framed photo, and gilded 1890s Paget engraving above
  - Two tufted burgundy leather Chesterfield wingback armchairs with brass nailhead studs facing at ~36 deg
  - Low center table with 1920s brass carbon microphone, magnifying glass, open antique book, & felt fedora
  - Floor-to-ceiling bookcases with ~220 varied vintage books + The Strand Magazine stack
  - Writing desk with glowing emerald-green banker's lamp, manuscripts, inkwell & quill, 1920s typewriter
  - Background settee with open velvet violin case & violin; coat stand with iconic deerstalker cap
  - Tall rainy mullioned window on right wall (+X) with velvet drapes + Windlesham exterior brick/timber
    facade, glowing neighbor windows, & dark autumn tree silhouettes for the 12-second intro fly-through!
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

import char_common as cc

PROJECT_DIR = "/Users/emil2ka/.gemini/antigravity/scratch/doyle-interview"
GLTF_TEX = os.path.join(BLENDER_DIR, "gltf_textures")
OUT_GLB = os.path.join(PROJECT_DIR, "assets", "study.glb")
OUT_BLEND = os.path.join(BLENDER_DIR, "study.blend")


def box(name, loc, scale, mat, rot=(0, 0, 0), parent=None, uv_scale=1.5, bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc, rotation=rot)
    o = bpy.context.active_object
    o.name = name
    o.scale = scale
    bpy.ops.object.transform_apply(scale=True)
    o.data.materials.append(mat)
    cc.assign_box_uv(o, scale=uv_scale)
    if bevel > 0:
        bv = o.modifiers.new("Bevel", "BEVEL")
        bv.width = bevel
        bv.segments = 2
        bpy.ops.object.modifier_apply(modifier=bv.name)
    if parent:
        o.parent = parent
    return o


def cyl(name, loc, radius, depth, mat, verts=20, rot=(0, 0, 0), parent=None):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=radius, depth=depth, location=loc, rotation=rot)
    o = bpy.context.active_object
    o.name = name
    o.data.materials.append(mat)
    cc.set_smooth(o, True)
    if parent:
        o.parent = parent
    return o


def build_chesterfield_chair(name, loc, rot_z_deg, mat_leather, mat_walnut, mat_brass):
    """Compact high-craft sculpted tufted burgundy Chesterfield wingback armchair (~3.5k tris)."""
    root = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(root)
    root.location = loc
    root.rotation_euler = Euler((0, 0, math.radians(rot_z_deg)), "XYZ")

    chair_y = 0.28
    seat_z = 0.45

    # Seat cushion + apron + legs
    seat = box(f"{name}_Seat", (0.0, chair_y - 0.24, seat_z - 0.06), (0.72, 0.72, 0.16), mat_leather, parent=root, uv_scale=1.6, bevel=0.045)
    cc.set_smooth(seat, True)
    box(f"{name}_Apron", (0.0, chair_y - 0.20, seat_z - 0.20), (0.76, 0.72, 0.15), mat_leather, parent=root, uv_scale=1.6)
    for sx in (-0.33, 0.33):
        for sy in (chair_y - 0.50, chair_y + 0.10):
            cyl(f"{name}_Leg", (sx, sy, 0.12), 0.028, 0.24, mat_walnut, verts=12, parent=root)

    # One-piece continuous diamond-tufted wingback shell
    bm = bmesh.new()
    nu, nv = 26, 18
    back_z0 = seat_z - 0.04
    back_h = 0.86
    back_y0 = chair_y + 0.09
    tufts = [
        (0.32, 0.26), (0.50, 0.26), (0.68, 0.26),
        (0.41, 0.47), (0.59, 0.47),
        (0.32, 0.68), (0.50, 0.68), (0.68, 0.68),
        (0.41, 0.85), (0.59, 0.85),
    ]

    def wp(u, v, outer=False):
        s = (u - 0.5) * 2.0
        abs_s = abs(s)
        sgn = -1.0 if s < 0 else 1.0
        flare = 0.42 + 0.12 * math.sin(min(1.0, v * 1.15) * math.pi * 0.78)
        crest = 0.062 * math.cos(s * math.pi * 0.5) + 0.024 * (abs_s ** 2.5) * math.sin(v * math.pi)
        wdrop = 0.09 * max(0.0, (abs_s - 0.72) / 0.28) ** 1.5
        z = back_z0 + v * (back_h + crest - wdrop)
        if abs_s <= 0.62:
            tc = abs_s / 0.62
            x = sgn * tc * (flare * 0.86)
            yb = back_y0 + v * 0.13 - 0.042 * (1.0 - tc * tc)
        else:
            tw = (abs_s - 0.62) / 0.38
            aw = tw * math.pi * 0.52
            x = sgn * (flare * 0.86 + math.sin(aw) * (flare * 0.25))
            wd = 0.20 + 0.17 * math.sin(min(1.0, v * 1.12) * math.pi * 0.82)
            yb = (back_y0 + v * 0.13) - (1.0 - math.cos(aw)) * wd

        if not outer and abs_s < 0.75:
            puff = -0.032 * (math.sin(v * math.pi) ** 0.6) * math.cos((abs_s / 0.75) * math.pi * 0.5)
            dimp = 0.0
            for cu, cv in tufts:
                d = math.hypot((u - cu) * 1.35, (v - cv) * 1.05)
                if d < 0.125:
                    dimp += 0.038 * (math.cos((d / 0.125) * math.pi * 0.5) ** 2.2)
            yb += puff + dimp

        if outer:
            rd = Vector((sgn * (0.28 + 0.65 * abs_s), 0.90 - 0.50 * max(0.0, abs_s - 0.62), 0.0)).normalized()
            return Vector((x, yb, z)) + rd * 0.09
        return Vector((x, yb, z))

    g_in, g_out = [], []
    for iv in range(nv):
        v = iv / (nv - 1.0)
        ri, ro = [], []
        for iu in range(nu):
            u = iu / (nu - 1.0)
            ri.append(bm.verts.new(wp(u, v, False)))
            ro.append(bm.verts.new(wp(u, v, True)))
        g_in.append(ri)
        g_out.append(ro)
    for iv in range(nv - 1):
        for iu in range(nu - 1):
            bm.faces.new((g_in[iv][iu], g_in[iv][iu + 1], g_in[iv + 1][iu + 1], g_in[iv + 1][iu])).smooth = True
            bm.faces.new((g_out[iv][iu + 1], g_out[iv][iu], g_out[iv + 1][iu], g_out[iv + 1][iu + 1])).smooth = True
    for iu in range(nu - 1):
        bm.faces.new((g_in[-1][iu], g_in[-1][iu + 1], g_out[-1][iu + 1], g_out[-1][iu])).smooth = True
        bm.faces.new((g_out[0][iu], g_out[0][iu + 1], g_in[0][iu + 1], g_in[0][iu])).smooth = True
    for iv in range(nv - 1):
        bm.faces.new((g_out[iv][0], g_in[iv][0], g_in[iv + 1][0], g_out[iv + 1][0])).smooth = True
        bm.faces.new((g_in[iv][-1], g_out[iv][-1], g_out[iv + 1][-1], g_in[iv + 1][-1])).smooth = True

    me = bpy.data.meshes.new(f"{name}_Shell")
    bm.to_mesh(me)
    bm.free()
    sh = bpy.data.objects.new(f"{name}_Shell", me)
    bpy.context.collection.objects.link(sh)
    sh.data.materials.append(mat_leather)
    cc.assign_box_uv(sh, scale=1.6)
    cc.set_smooth(sh, True)
    sh.parent = root

    # Combined tuft buttons + rolled arms + brass nailhead studs
    bm_btn = bmesh.new()
    for cu, cv in tufts:
        p = wp(cu, cv, False) + Vector((0, -0.005, 0))
        bmesh.ops.create_icosphere(bm_btn, subdivisions=1, radius=0.013, matrix=Matrix.Translation(p) @ Matrix.Diagonal((1, 0.55, 1, 1)))
    me_b = bpy.data.meshes.new(f"{name}_Buttons")
    bm_btn.to_mesh(me_b)
    bm_btn.free()
    ob_b = bpy.data.objects.new(f"{name}_Buttons", me_b)
    bpy.context.collection.objects.link(ob_b)
    ob_b.data.materials.append(mat_leather)
    cc.set_smooth(ob_b, True)
    ob_b.parent = root

    bm_st = bmesh.new()
    for side, ue in [(-1.0, 0.0), (1.0, 1.0)]:
        for iv in range(2, nv - 1, 2):
            v = iv / (nv - 1.0)
            ps = wp(ue, v, False) * 0.62 + wp(ue, v, True) * 0.38 + Vector((0, -0.007, 0))
            bmesh.ops.create_icosphere(bm_st, subdivisions=1, radius=0.0055, matrix=Matrix.Translation(ps))
        az = seat_z + 0.25
        ax = side * 0.42
        ar = cyl(f"{name}_ArmRoll", (ax, chair_y - 0.16, az), 0.092, 0.65, mat_leather, verts=18, rot=(math.radians(90), 0, 0), parent=root)
        cc.assign_box_uv(ar, scale=1.6)
        box(f"{name}_ArmSide", (ax, chair_y - 0.17, az - 0.20), (0.14, 0.60, 0.36), mat_leather, parent=root, uv_scale=1.6)
        for k in range(8):
            a = math.radians(-45 + k * 28)
            bmesh.ops.create_icosphere(bm_st, subdivisions=1, radius=0.0055, matrix=Matrix.Translation(Vector((ax + math.cos(a) * 0.070 * side, chair_y - 0.49, az + math.sin(a) * 0.070))))
    me_st = bpy.data.meshes.new(f"{name}_Studs")
    bm_st.to_mesh(me_st)
    bm_st.free()
    ob_st = bpy.data.objects.new(f"{name}_Studs", me_st)
    bpy.context.collection.objects.link(ob_st)
    ob_st.data.materials.append(mat_brass)
    cc.set_smooth(ob_st, True)
    ob_st.parent = root
    return root


def build_center_table_and_props(mat_walnut, mat_brass, mat_glass, mat_page, mat_felt):
    """Low center walnut table with 1920s carbon microphone, magnifying glass, open book & felt fedora!"""
    tbl = bpy.data.objects.new("Center_Table_Group", None)
    bpy.context.collection.objects.link(tbl)
    tbl.location = (0.0, -0.18, 0.0)

    th = 0.56
    top = box("Table_Top", (0.0, 0.0, th), (0.96, 0.56, 0.036), mat_walnut, parent=tbl, uv_scale=1.4, bevel=0.008)
    cc.set_smooth(top, True)
    box("Table_Apron", (0.0, 0.0, th - 0.055), (0.86, 0.46, 0.075), mat_walnut, parent=tbl, uv_scale=1.4)
    for sx in (-0.41, 0.41):
        for sy in (-0.21, 0.21):
            cyl("Table_Leg", (sx, sy, (th - 0.02) * 0.5), 0.022, th - 0.02, mat_walnut, verts=12, parent=tbl)

    # 1. 1920s CARBON STUDIO MICROPHONE (center of table, catching warm firelight!)
    mic = bpy.data.objects.new("Prop_CarbonMic", None)
    bpy.context.collection.objects.link(mic)
    mic.parent = tbl
    mic.location = (0.0, -0.02, th + 0.018)

    mat_dark_metal = cc.make_gltf_pbr_mat("Mic_DarkMetal", base_color=(0.08, 0.075, 0.07), roughness=0.35, metallic=0.88)
    cyl("Mic_Base", (0, 0, 0.012), 0.068, 0.024, mat_dark_metal, verts=20, parent=mic)
    cyl("Mic_BaseRing", (0, 0, 0.026), 0.052, 0.010, mat_brass, verts=20, parent=mic)
    cyl("Mic_Stem", (0, 0, 0.095), 0.009, 0.145, mat_brass, verts=14, parent=mic)

    # Outer brass suspension ring (torus built cleanly in bmesh)
    bm_r = bmesh.new()
    R_maj, R_min = 0.068, 0.0055
    n_maj, n_min = 28, 10
    rings = []
    for i in range(n_maj):
        a = i * 2 * math.pi / n_maj
        ca, sa = math.cos(a), math.sin(a)
        c_p = Vector((ca * R_maj, 0.0, 0.235 + sa * R_maj))
        rad_v = Vector((ca, 0.0, sa))
        ring = [bm_r.verts.new(c_p + (rad_v * math.cos(b) + Vector((0, 1, 0)) * math.sin(b)) * R_min) for b in [j * 2 * math.pi / n_min for j in range(n_min)]]
        rings.append(ring)
    for i in range(n_maj):
        inext = (i + 1) % n_maj
        for j in range(n_min):
            jn = (j + 1) % n_min
            bm_r.faces.new((rings[i][j], rings[inext][j], rings[inext][jn], rings[i][jn])).smooth = True
    me_r = bpy.data.meshes.new("Mic_Ring")
    bm_r.to_mesh(me_r)
    bm_r.free()
    o_r = bpy.data.objects.new("Mic_Ring", me_r)
    bpy.context.collection.objects.link(o_r)
    o_r.data.materials.append(mat_brass)
    o_r.parent = mic

    # Suspended central carbon capsule + 4 tiny tension springs
    cyl("Mic_Capsule", (0, 0, 0.235), 0.036, 0.028, mat_brass, verts=22, rot=(math.radians(90), 0, 0), parent=mic)
    cyl("Mic_Grille", (0, 0, 0.235), 0.030, 0.032, mat_dark_metal, verts=20, rot=(math.radians(90), 0, 0), parent=mic)
    for ang_d in (45, 135, 225, 315):
        a = math.radians(ang_d)
        sp_loc = (math.cos(a) * 0.050, 0.0, 0.235 + math.sin(a) * 0.050)
        cyl("Mic_Spring", sp_loc, 0.0022, 0.034, mat_brass, verts=6, rot=(0, a + math.radians(90), 0), parent=mic)

    # 2. HOLMES MAGNIFYING GLASS (near Doyle's side of table, -X!)
    mag = bpy.data.objects.new("Prop_MagnifyingGlass", None)
    bpy.context.collection.objects.link(mag)
    mag.parent = tbl
    mag.location = (-0.30, -0.09, th + 0.025)
    mag.rotation_euler = Euler((0, 0, math.radians(-32)), "XYZ")
    cyl("Mag_Handle", (-0.095, 0, 0), 0.011, 0.125, mat_walnut, verts=14, rot=(0, math.radians(90), 0), parent=mag)
    cyl("Mag_Ferrule", (-0.032, 0, 0), 0.012, 0.014, mat_brass, verts=14, rot=(0, math.radians(90), 0), parent=mag)
    cyl("Mag_Rim", (0.022, 0, 0), 0.048, 0.012, mat_brass, verts=24, parent=mag)
    cyl("Mag_Lens", (0.022, 0, 0), 0.043, 0.005, mat_glass, verts=24, parent=mag)

    # 3. OPEN ANTIQUE BOOK (beside Doyle!)
    bm_bk = bmesh.new()
    uv_bk = bm_bk.loops.layers.uv.verify()
    rows = []
    for i in range(9):
        u = i / 8.0
        xp = (u - 0.5) * 0.26
        arch = 0.016 * math.sin(abs(u - 0.5) * 2.0 * math.pi * 0.85)
        rows.append((bm_bk.verts.new(Vector((xp, -0.09, arch))), bm_bk.verts.new(Vector((xp, 0.09, arch)))))
    for i in range(8):
        u0, u1 = i / 8.0, (i + 1) / 8.0
        f = bm_bk.faces.new((rows[i][0], rows[i + 1][0], rows[i + 1][1], rows[i][1]))
        f.smooth = True
        f.loops[0][uv_bk].uv = (u0, 0.0)
        f.loops[1][uv_bk].uv = (u1, 0.0)
        f.loops[2][uv_bk].uv = (u1, 1.0)
        f.loops[3][uv_bk].uv = (u0, 1.0)
    me_bk = bpy.data.meshes.new("Prop_OpenBook")
    bm_bk.to_mesh(me_bk)
    bm_bk.free()
    o_bk = bpy.data.objects.new("Prop_OpenBook", me_bk)
    bpy.context.collection.objects.link(o_bk)
    o_bk.parent = tbl
    o_bk.location = (-0.27, 0.11, th + 0.024)
    o_bk.rotation_euler = Euler((0, 0, math.radians(18)), "XYZ")
    o_bk.data.materials.append(mat_page)
    sol = o_bk.modifiers.new("Sol", "SOLIDIFY")
    sol.thickness = 0.012
    bpy.context.view_layer.objects.active = o_bk
    bpy.ops.object.modifier_apply(modifier=sol.name)

    # 4. INTERVIEWER'S 1920s GREY FELT FEDORA HAT (right side of center table, +X!)
    fed = bpy.data.objects.new("Prop_Fedora", None)
    bpy.context.collection.objects.link(fed)
    fed.parent = tbl
    fed.location = (0.30, 0.04, th + 0.022)
    fed.rotation_euler = Euler((0, 0, math.radians(-24)), "XYZ")

    mat_ribbon = cc.make_gltf_pbr_mat("Fedora_Ribbon", base_color=(0.04, 0.035, 0.04), roughness=0.45)
    # Curved fedora brim
    bm_br = bmesh.new()
    n_s = 28
    in_r, out_r = [], []
    for i in range(n_s):
        a = i * 2 * math.pi / n_s
        ca, sa = math.cos(a), math.sin(a)
        # Snap brim slightly down in front (-Y), curved up at back (+Y)
        z_br = 0.008 + 0.014 * sa
        in_r.append(bm_br.verts.new(Vector((ca * 0.095, sa * 0.112, 0.006))))
        out_r.append(bm_br.verts.new(Vector((ca * 0.155, sa * 0.175, z_br))))
    for i in range(n_s):
        inext = (i + 1) % n_s
        bm_br.faces.new((in_r[i], out_r[i], out_r[inext], in_r[inext])).smooth = True
    me_br = bpy.data.meshes.new("Fedora_Brim")
    bm_br.to_mesh(me_br)
    bm_br.free()
    o_br = bpy.data.objects.new("Fedora_Brim", me_br)
    bpy.context.collection.objects.link(o_br)
    o_br.parent = fed
    o_br.data.materials.append(mat_felt)
    sol_f = o_br.modifiers.new("Sol", "SOLIDIFY")
    sol_f.thickness = 0.004
    bpy.context.view_layer.objects.active = o_br
    bpy.ops.object.modifier_apply(modifier=sol_f.name)

    # Pinched teardrop fedora crown
    bm_cr = bmesh.new()
    bmesh.ops.create_uvsphere(bm_cr, u_segments=24, v_segments=14, radius=1.0)
    for v in bm_cr.verts:
        if v.co.z < 0:
            v.co.z = 0.0
        # Classic center crease & front pinch
        crease = -0.022 * math.exp(-((v.co.x / 0.35) ** 2)) if v.co.z > 0.6 else 0.0
        pinch = 1.0 - 0.18 * max(0.0, -v.co.y) * max(0.0, v.co.z - 0.25)
        v.co = Vector((v.co.x * 0.098 * pinch, v.co.y * 0.116, v.co.z * 0.120 + crease))
    me_cr = bpy.data.meshes.new("Fedora_Crown")
    bm_cr.to_mesh(me_cr)
    bm_cr.free()
    o_cr = bpy.data.objects.new("Fedora_Crown", me_cr)
    bpy.context.collection.objects.link(o_cr)
    o_cr.parent = fed
    o_cr.data.materials.append(mat_felt)
    cc.set_smooth(o_cr, True)

    rib = cyl("Fedora_Band", (0, 0, 0.022), 0.100, 0.028, mat_ribbon, verts=24, parent=fed)
    rib.scale = (1.0, 1.16, 1.0)


def build_writing_desk_and_holmes_props(mat_walnut, mat_brass, mat_emerald, mat_page, mat_strand):
    """Left wall writing desk with banker's lamp, manuscripts, quill/inkwell, 1920s typewriter, violin & deerstalker!"""
    # 1. EDWARDIAN WRITING DESK (-X = -2.45, Y = -0.35)
    desk = bpy.data.objects.new("Writing_Desk_Group", None)
    bpy.context.collection.objects.link(desk)
    desk.location = (-2.42, -0.25, 0.0)
    desk.rotation_euler = Euler((0, 0, math.radians(-90)), "XYZ")

    dh = 0.76
    box("Desk_Top", (0, 0, dh), (1.42, 0.72, 0.045), mat_walnut, parent=desk, uv_scale=1.2, bevel=0.008)
    box("Desk_Pedestal_L", (-0.48, 0, dh * 0.5 - 0.02), (0.36, 0.64, dh - 0.04), mat_walnut, parent=desk, uv_scale=1.2)
    box("Desk_Pedestal_R", ( 0.48, 0, dh * 0.5 - 0.02), (0.36, 0.64, dh - 0.04), mat_walnut, parent=desk, uv_scale=1.2)
    box("Desk_Modesty", (0, 0.24, dh * 0.5), (0.72, 0.04, dh - 0.12), mat_walnut, parent=desk, uv_scale=1.2)

    # Glowing Emerald-Green Glass Banker's Lamp
    lp = bpy.data.objects.new("Prop_BankersLamp", None)
    bpy.context.collection.objects.link(lp)
    lp.parent = desk
    lp.location = (0.42, 0.14, dh + 0.022)
    cyl("Lamp_Base", (0, 0, 0.014), 0.085, 0.028, mat_brass, verts=20, parent=lp)
    cyl("Lamp_Stem", (0, 0, 0.18), 0.012, 0.34, mat_brass, verts=12, parent=lp)
    sh = cyl("Lamp_Shade", (0, -0.02, 0.36), 0.072, 0.24, mat_emerald, verts=18, rot=(0, math.radians(90), math.radians(12)), parent=lp)
    sh.scale = (0.65, 1.0, 1.0)

    # 1920s Vintage Typewriter (center of desk)
    tw = bpy.data.objects.new("Prop_Typewriter", None)
    bpy.context.collection.objects.link(tw)
    tw.parent = desk
    tw.location = (-0.06, 0.02, dh + 0.022)
    tw.rotation_euler = Euler((0, 0, math.radians(-10)), "XYZ")
    mat_iron = cc.make_gltf_pbr_mat("Typewriter_BlackIron", base_color=(0.03, 0.03, 0.035), roughness=0.30, metallic=0.75)
    mat_keys = cc.make_gltf_pbr_mat("Typewriter_IvoryKeys", base_color=(0.82, 0.78, 0.70), roughness=0.40)
    box("TW_Body", (0, 0.03, 0.065), (0.30, 0.26, 0.13), mat_iron, parent=tw, bevel=0.012)
    box("TW_Keybed", (0, -0.10, 0.032), (0.28, 0.14, 0.055), mat_iron, rot=(math.radians(18), 0, 0), parent=tw, bevel=0.008)
    cyl("TW_Roller", (0, 0.06, 0.155), 0.028, 0.36, mat_iron, verts=18, rot=(0, math.radians(90), 0), parent=tw)
    cyl("TW_Knob_L", (-0.20, 0.06, 0.155), 0.022, 0.024, mat_brass, verts=14, rot=(0, math.radians(90), 0), parent=tw)
    cyl("TW_Knob_R", ( 0.20, 0.06, 0.155), 0.022, 0.024, mat_brass, verts=14, rot=(0, math.radians(90), 0), parent=tw)
    # Paper sheet sticking out of typewriter roller!
    box("TW_Paper", (0, 0.075, 0.245), (0.20, 0.002, 0.22), mat_page, rot=(math.radians(-14), 0, 0), parent=tw, uv_scale=3.0)
    # 3 neat rows of round keys merged into 1 lightweight mesh
    bm_k = bmesh.new()
    for row_i in range(3):
        for col_i in range(9):
            kx = -0.105 + col_i * 0.026
            ky = -0.145 + row_i * 0.026
            kz = 0.048 + row_i * 0.012
            bmesh.ops.create_cone(bm_k, cap_ends=True, segments=8, radius1=0.0085, radius2=0.0085, depth=0.006, matrix=Matrix.Translation(Vector((kx, ky, kz))))
    me_k = bpy.data.meshes.new("TW_Keys")
    bm_k.to_mesh(me_k)
    bm_k.free()
    ok = bpy.data.objects.new("TW_Keys", me_k)
    bpy.context.collection.objects.link(ok)
    ok.parent = tw
    ok.data.materials.append(mat_keys)

    # Stack of manuscripts + inkwell + white feather quill pen
    box("Desk_Manuscripts", (-0.44, -0.05, dh + 0.042), (0.22, 0.28, 0.036), mat_page, rot=(0, 0, math.radians(8)), parent=desk, uv_scale=2.5)
    cyl("Desk_Inkwell", (-0.36, 0.16, dh + 0.042), 0.026, 0.042, mat_iron, verts=14, parent=desk)
    # Feathered white quill standing in inkwell
    mat_quill = cc.make_gltf_pbr_mat("Quill_Feather", base_color=(0.88, 0.85, 0.78), roughness=0.65)
    q = cyl("Desk_Quill", (-0.33, 0.16, dh + 0.14), 0.010, 0.22, mat_quill, verts=8, rot=(0, math.radians(24), math.radians(15)), parent=desk)
    q.scale = (0.35, 1.0, 1.0)

    # Stack of 'The Strand Magazine' issues right on the corner of the desk!
    for si in range(4):
        box(f"Strand_Mag_{si}", (0.45, -0.16, dh + 0.030 + si * 0.012), (0.19, 0.25, 0.010), mat_strand, rot=(0, 0, math.radians(-8 + si * 5)), parent=desk, uv_scale=3.8)

    # 2. BACKGROUND SETTEE WITH OPEN VELVET VIOLIN CASE & VIOLIN (Holmes Easter egg!)
    settee = bpy.data.objects.new("Holmes_Violin_Settee", None)
    bpy.context.collection.objects.link(settee)
    settee.location = (-2.38, 1.55, 0.0)
    settee.rotation_euler = Euler((0, 0, math.radians(-58)), "XYZ")
    mat_velvet = cc.make_gltf_pbr_mat("Case_CrimsonVelvet", base_color=(0.30, 0.025, 0.032), roughness=0.88, sheen=0.45)
    mat_case = cc.make_gltf_pbr_mat("Case_BlackLeather", base_color=(0.035, 0.028, 0.024), roughness=0.48)
    mat_violin = cc.make_gltf_pbr_mat("Violin_AmberVarnish", base_color=(0.36, 0.11, 0.025), roughness=0.18)

    box("Settee_Seat", (0, 0, 0.42), (1.15, 0.52, 0.12), mat_velvet, parent=settee, bevel=0.025)
    box("Settee_Back", (0, 0.22, 0.66), (1.15, 0.10, 0.44), mat_walnut, parent=settee, bevel=0.015)
    for sx in (-0.50, 0.50):
        for sy in (-0.20, 0.20):
            cyl("Settee_Leg", (sx, sy, 0.19), 0.024, 0.38, mat_walnut, verts=10, parent=settee)

    # Open violin case + varnished violin + bow!
    vc = bpy.data.objects.new("Prop_Violin", None)
    bpy.context.collection.objects.link(vc)
    vc.parent = settee
    vc.location = (0.04, -0.02, 0.50)
    vc.rotation_euler = Euler((0, 0, math.radians(10)), "XYZ")
    box("ViolinCase_Bottom", (0, 0, 0.035), (0.76, 0.26, 0.07), mat_case, parent=vc, bevel=0.012)
    box("ViolinCase_Velvet", (0, 0, 0.068), (0.72, 0.22, 0.014), mat_velvet, parent=vc)
    box("ViolinCase_Lid", (0, 0.16, 0.16), (0.76, 0.26, 0.04), mat_case, rot=(math.radians(-78), 0, 0), parent=vc, bevel=0.010)
    # Classical violin figure-8 body + neck + scroll + bow
    v_low = cyl("Violin_LowerBout", (-0.16, 0, 0.095), 0.095, 0.042, mat_violin, verts=20, parent=vc)
    v_low.scale = (1.12, 0.92, 1.0)
    v_up = cyl("Violin_UpperBout", (-0.01, 0, 0.095), 0.078, 0.042, mat_violin, verts=20, parent=vc)
    v_up.scale = (1.05, 0.86, 1.0)
    box("Violin_Neck", (0.16, 0, 0.100), (0.24, 0.026, 0.020), mat_case, parent=vc)
    cyl("Violin_Bow", (0.02, -0.08, 0.088), 0.004, 0.68, mat_walnut, verts=8, rot=(0, math.radians(90), math.radians(4)), parent=vc)

    # 3. WOODEN COAT STAND WITH HOLMES DEERSTALKER CAP (Rear-Left Corner!)
    cs = bpy.data.objects.new("Prop_Deerstalker_Stand", None)
    bpy.context.collection.objects.link(cs)
    cs.location = (-2.82, 2.34, 0.0)
    cyl("CoatStand_Pole", (0, 0, 0.88), 0.022, 1.76, mat_walnut, verts=12, parent=cs)
    cyl("CoatStand_Base", (0, 0, 0.03), 0.21, 0.06, mat_walnut, verts=16, parent=cs)
    for ang_d in (0, 90, 180, 270):
        a = math.radians(ang_d)
        cyl("CoatStand_Hook", (math.cos(a) * 0.065, math.sin(a) * 0.065, 1.62), 0.006, 0.11, mat_brass, verts=8, rot=(math.sin(a) * 0.75, -math.cos(a) * 0.75, 0), parent=cs)

    # Iconic Tweed Deerstalker Hat (sculpted half-dome crown + curved front & back peaks!) perched atop the stand!
    mat_ds = cc.make_gltf_pbr_mat("Deerstalker_Tweed", diff_path=os.path.join(GLTF_TEX, "doyle_tweed_diff.jpg"), roughness=0.88, uv_scale=4.0)
    hat_root = bpy.data.objects.new("Prop_Deerstalker_Root", None)
    bpy.context.collection.objects.link(hat_root)
    hat_root.parent = cs
    hat_root.location = (0.02, -0.02, 1.76)
    hat_root.rotation_euler = Euler((math.radians(10), math.radians(-12), math.radians(-28)), "XYZ")

    bm_ds = bmesh.new()
    bmesh.ops.create_uvsphere(bm_ds, u_segments=18, v_segments=12, radius=0.105)
    for v in bm_ds.verts:
        if v.co.z < -0.015:
            v.co.z = -0.015
        v.co = Vector((v.co.x * 0.92, v.co.y * 1.12, v.co.z * 0.95))
    me_ds = bpy.data.meshes.new("Prop_Deerstalker")
    bm_ds.to_mesh(me_ds)
    bm_ds.free()
    ds = bpy.data.objects.new("Prop_Deerstalker", me_ds)
    bpy.context.collection.objects.link(ds)
    ds.data.materials.append(mat_ds)
    cc.assign_box_uv(ds, scale=4.0)
    cc.set_smooth(ds, True)
    ds.parent = hat_root
    # Front & rear curved deerstalker peaks
    for sy in (-0.115, 0.115):
        b_bill = cyl("DS_Bill", (0.0, sy, -0.014), 0.068, 0.007, mat_ds, verts=16, rot=(math.radians(14 if sy < 0 else -14), 0, 0), parent=hat_root)
        b_bill.scale = (0.95, 0.72, 1.0)


def build_fireplace_and_bookcases(mat_walnut, mat_stone, mat_brass, mat_paget):
    """Centered far-wall (+Y = 2.55) carved fireplace + mantel props + flanking floor-to-ceiling bookcases!"""
    fp = bpy.data.objects.new("Study_Fireplace", None)
    bpy.context.collection.objects.link(fp)
    fp.location = (0.0, 2.42, 0.0)

    # Stone hearth & firebox facing -Y (directly between both armchairs!)
    box("FP_HearthSlab", (0.0, -0.26, 0.04), (1.92, 0.72, 0.08), mat_stone, parent=fp, uv_scale=1.1, bevel=0.010)
    box("FP_BackStone", (0.0, 0.24, 0.62), (1.16, 0.18, 1.16), mat_stone, parent=fp, uv_scale=1.1)
    box("FP_SideStone_L", (-0.54, -0.04, 0.60), (0.24, 0.56, 1.12), mat_stone, parent=fp, uv_scale=1.1)
    box("FP_SideStone_R", ( 0.54, -0.04, 0.60), (0.24, 0.56, 1.12), mat_stone, parent=fp, uv_scale=1.1)
    box("FP_TopStone", (0.0, -0.04, 1.10), (1.32, 0.56, 0.22), mat_stone, parent=fp, uv_scale=1.1)

    # Carved dark walnut mantel surround & chimney breast
    box("FP_Pilaster_L", (-0.74, -0.28, 0.72), (0.20, 0.18, 1.44), mat_walnut, parent=fp, uv_scale=1.1, bevel=0.012)
    box("FP_Pilaster_R", ( 0.74, -0.28, 0.72), (0.20, 0.18, 1.44), mat_walnut, parent=fp, uv_scale=1.1, bevel=0.012)
    box("FP_Frieze", (0.0, -0.28, 1.32), (1.72, 0.20, 0.24), mat_walnut, parent=fp, uv_scale=1.1, bevel=0.012)
    box("FP_MantelShelf", (0.0, -0.34, 1.48), (1.94, 0.34, 0.075), mat_walnut, parent=fp, uv_scale=1.1, bevel=0.012)
    box("FP_ChimneyBreast", (0.0, 0.04, 2.55), (1.68, 0.44, 2.10), mat_walnut, parent=fp, uv_scale=0.8)

    # Charred fire logs & glowing ember mound (three.js adds animated shader flame + sparks right above!)
    mat_char = cc.make_gltf_pbr_mat("FP_CharredLog", base_color=(0.03, 0.018, 0.012), roughness=0.92)
    mat_emb = bpy.data.materials.new("FP_Embers_Emissive")
    bsdf_e = mat_emb.node_tree.nodes["Principled BSDF"]
    bsdf_e.inputs["Base Color"].default_value = (0.08, 0.015, 0.005, 1.0)
    bsdf_e.inputs["Emission Color"].default_value = (1.0, 0.26, 0.02, 1.0)
    bsdf_e.inputs["Emission Strength"].default_value = 4.5

    bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=10, radius=0.30, location=(0.0, -0.02, 0.14))
    emb = bpy.context.active_object
    emb.name = "Fireplace_Embers"
    emb.scale = (1.25, 0.72, 0.32)
    bpy.ops.object.transform_apply(scale=True)
    emb.data.materials.append(mat_emb)
    cc.set_smooth(emb, True)
    emb.parent = fp

    for loc_l, rot_l in [
        ((-0.08, -0.02, 0.23), (math.radians(15), math.radians(82), math.radians(14))),
        (( 0.09, -0.04, 0.25), (math.radians(-12), math.radians(-78), math.radians(-18))),
        (( 0.00,  0.02, 0.32), (math.radians(22), math.radians(74), math.radians(32))),
    ]:
        cyl("FP_Log", loc_l, 0.052, 0.52, mat_char, verts=12, rot=rot_l, parent=fp)

    # Mantelpiece props: Clock (with Roman dial!), Candlesticks, Classical Bronze Urn/Vase, Framed Photo!
    # 1. Mantel Clock (center) with antique dial texture
    box("Mantel_Clock_Body", (0.0, -0.32, 1.66), (0.32, 0.14, 0.28), mat_walnut, parent=fp, bevel=0.014)
    mat_dial = cc.make_gltf_pbr_mat("Clock_Dial", diff_path=os.path.join(GLTF_TEX, "clock_dial.jpg"), roughness=0.38)
    bpy.ops.mesh.primitive_circle_add(vertices=28, radius=0.086, fill_type="NGON", location=(0.0, -0.398, 1.68), rotation=(math.radians(90), 0, 0))
    dial = bpy.context.active_object
    dial.name = "Mantel_Clock_Dial"
    bm_d = bmesh.new()
    bm_d.from_mesh(dial.data)
    uv_d = bm_d.loops.layers.uv.verify()
    for f in bm_d.faces:
        for lp in f.loops:
            p = lp.vert.co
            lp[uv_d].uv = (0.5 + p.x / 0.172, 0.5 + p.y / 0.172)
    bm_d.to_mesh(dial.data)
    bm_d.free()
    dial.data.materials.append(mat_dial)
    dial.parent = fp
    cyl("Mantel_Clock_Bezel", (0.0, -0.390, 1.68), 0.094, 0.014, mat_brass, verts=28, rot=(math.radians(90), 0, 0), parent=fp)

    # 2. Pair of Brass Candlesticks with warm ivory candles
    mat_wax = cc.make_gltf_pbr_mat("Candle_Wax", base_color=(0.88, 0.83, 0.72), roughness=0.55)
    for sx in (-0.42, 0.42):
        cyl("Candlestick_Base", (sx, -0.32, 1.54), 0.052, 0.03, mat_brass, verts=16, parent=fp)
        cyl("Candlestick_Stem", (sx, -0.32, 1.64), 0.012, 0.18, mat_brass, verts=12, parent=fp)
        cyl("Candle_Taper", (sx, -0.32, 1.79), 0.013, 0.15, mat_wax, verts=12, parent=fp)

    # 3. Classical Turned Victorian Urn / Bronze Trophy Vase (left side of mantel - elegant lathe silhouette!)
    mat_bronze = cc.make_gltf_pbr_mat("Mantel_AntiqueBronze", base_color=(0.16, 0.12, 0.075), roughness=0.38, metallic=0.72)
    bm_u = bmesh.new()
    profile = [
        (0.056, 0.000), (0.058, 0.016), (0.034, 0.032), (0.022, 0.068),
        (0.066, 0.118), (0.076, 0.165), (0.062, 0.215), (0.036, 0.252),
        (0.044, 0.276), (0.056, 0.292), (0.046, 0.296), (0.032, 0.270),
    ]
    n_seg = 22
    u_rings = []
    for rad, z_p in profile:
        ring = []
        for k in range(n_seg):
            a = k * 2.0 * math.pi / n_seg
            ring.append(bm_u.verts.new(Vector((math.cos(a) * rad, math.sin(a) * rad, z_p))))
        u_rings.append(ring)
    for ri in range(len(u_rings) - 1):
        for k in range(n_seg):
            kn = (k + 1) % n_seg
            bm_u.faces.new((u_rings[ri][k], u_rings[ri][kn], u_rings[ri + 1][kn], u_rings[ri + 1][k])).smooth = True
    me_u = bpy.data.meshes.new("Mantel_ClassicalUrn")
    bm_u.to_mesh(me_u)
    bm_u.free()
    ob_u = bpy.data.objects.new("Mantel_ClassicalUrn", me_u)
    bpy.context.collection.objects.link(ob_u)
    ob_u.location = (-0.72, -0.32, 1.52)
    ob_u.data.materials.append(mat_bronze)
    ob_u.parent = fp

    # 4. Framed Photograph (right side of mantel)
    box("Mantel_PhotoFrame", (0.72, -0.32, 1.63), (0.17, 0.02, 0.22), mat_brass, rot=(math.radians(-12), 0, math.radians(-18)), parent=fp)

    # 5. Gilded Framed 1890s Paget Engraving above fireplace!
    box("Paget_GiltFrame", (0.0, -0.20, 2.48), (0.86, 0.045, 1.04), mat_brass, parent=fp, bevel=0.012)
    bpy.ops.mesh.primitive_plane_add(size=1.0, location=(0.0, -0.228, 2.48), rotation=(math.radians(90), 0, 0))
    art = bpy.context.active_object
    art.name = "Paget_Engraving_Art"
    art.scale = (0.74, 0.92, 1.0)
    bpy.ops.object.transform_apply(scale=True)
    art.data.materials.append(mat_paget)
    art.parent = fp

    # FLOOR-TO-CEILING BOOKCASES flanking BOTH sides of the fireplace!
    rng = random.Random(1891)
    book_colors = [
        (0.24, 0.035, 0.035), (0.035, 0.14, 0.065), (0.035, 0.06, 0.16),
        (0.28, 0.18, 0.045), (0.14, 0.065, 0.035), (0.20, 0.10, 0.048),
        (0.11, 0.11, 0.12), (0.30, 0.09, 0.04),
    ]
    book_mats = [cc.make_gltf_pbr_mat(f"BookSpine_{i}", base_color=c, roughness=0.62) for i, c in enumerate(book_colors)]

    # Merge books per color material into 8 batched meshes (super fast 8 draw calls for 240 books!)
    bm_books = [bmesh.new() for _ in book_mats]

    for side_x0, side_x1 in [(-2.95, -1.02), (1.02, 2.95)]:
        bc_y = 2.42
        w_bc = side_x1 - side_x0
        cx_bc = 0.5 * (side_x0 + side_x1)
        # Uprights
        for ux in (side_x0, cx_bc, side_x1):
            box("BC_Post", (ux, bc_y, 1.65), (0.05, 0.36, 3.30), mat_walnut, uv_scale=1.0)
        box("BC_Crown", (cx_bc, bc_y - 0.03, 3.32), (w_bc + 0.12, 0.42, 0.10), mat_walnut, uv_scale=1.0)

        for sz in (0.36, 0.78, 1.20, 1.62, 2.04, 2.46, 2.88):
            box("BC_Shelf", (cx_bc, bc_y, sz), (w_bc, 0.34, 0.036), mat_walnut, uv_scale=1.0)
            x_cur = side_x0 + 0.05
            while x_cur < side_x1 - 0.06:
                if abs(x_cur - cx_bc) < 0.05:
                    x_cur += 0.07
                    continue
                bw = rng.uniform(0.025, 0.054)
                bh = rng.uniform(0.21, 0.33)
                bd = rng.uniform(0.18, 0.25)
                lean = rng.uniform(-0.08, 0.08) if rng.random() < 0.15 else 0.0
                mi = rng.randrange(len(book_mats))
                loc_b = Vector((x_cur + bw * 0.5, bc_y - 0.03 + rng.uniform(-0.02, 0.02), sz + 0.018 + bh * 0.5))
                m_t = Matrix.Translation(loc_b) @ Euler((0, lean, 0), "XYZ").to_matrix().to_4x4() @ Matrix.Diagonal((bw, bd, bh, 1.0))
                bmesh.ops.create_cube(bm_books[mi], size=1.0, matrix=m_t)
                x_cur += bw + 0.004

    for i, bm in enumerate(bm_books):
        me = bpy.data.meshes.new(f"Books_Batch_{i}")
        bm.to_mesh(me)
        bm.free()
        ob = bpy.data.objects.new(f"Books_Batch_{i}", me)
        bpy.context.collection.objects.link(ob)
        ob.data.materials.append(book_mats[i])


def build_rainy_window_and_windlesham_exterior(mat_walnut, mat_stone):
    """
    Right wall (+X = 3.10) tall mullioned rainy window + deep burgundy velvet drapes
    AND simplified Windlesham 1927 exterior brick/timber manor facade + garden trees for the 12s intro!
    """
    # Deep burgundy velvet curtains framing the window inside the study
    mat_curtain = cc.make_gltf_pbr_mat("Study_VelvetCurtain", base_color=(0.18, 0.022, 0.028), roughness=0.88, sheen=0.45)
    mat_brick = cc.make_gltf_pbr_mat("Windlesham_Brick", diff_path=os.path.join(GLTF_TEX, "stone_hearth_diff.jpg"), nor_path=os.path.join(GLTF_TEX, "stone_nor.jpg"), roughness=0.90, uv_scale=1.2)
    mat_roof = cc.make_gltf_pbr_mat("Windlesham_SlateRoof", base_color=(0.04, 0.045, 0.055), roughness=0.78)
    mat_tree = cc.make_gltf_pbr_mat("Sussex_NightTree", base_color=(0.02, 0.025, 0.022), roughness=0.95)
    mat_ground = cc.make_gltf_pbr_mat("Sussex_NightLawn", base_color=(0.022, 0.032, 0.022), roughness=0.96)
    mat_glow_win = bpy.data.materials.new("Windlesham_WarmWindow")
    bw = mat_glow_win.node_tree.nodes["Principled BSDF"]
    bw.inputs["Base Color"].default_value = (0.95, 0.65, 0.25, 1.0)
    bw.inputs["Emission Color"].default_value = (1.0, 0.62, 0.22, 1.0)
    bw.inputs["Emission Strength"].default_value = 2.6

    # Window opening in right wall at X = +3.10, Y = -0.85 .. +1.25 (width 2.10m), Z = 0.65 .. 3.05 (height 2.40m)
    wx = 3.10
    win_c_y = 0.20
    win_c_z = 1.85

    # Right interior wall segments surrounding the open window aperture (extends to Y=-3.90 for generous camera space!)
    mat_wall = cc.make_gltf_pbr_mat("Study_Wallpaper_R", diff_path=os.path.join(GLTF_TEX, "wallpaper_damask.jpg"), roughness=0.86, uv_scale=1.2)
    box("Wall_R_Bottom", (wx, -0.58, 0.325), (0.24, 6.75, 0.65), mat_walnut, uv_scale=1.0)
    box("Wall_R_Top", (wx, -0.58, 3.35), (0.24, 6.75, 0.60), mat_wall, uv_scale=1.0)
    box("Wall_R_Front", (wx, -2.38, 1.85), (0.24, 3.06, 2.40), mat_wall, uv_scale=1.0)
    box("Wall_R_Back", (wx, 2.00, 1.85), (0.24, 1.50, 2.40), mat_wall, uv_scale=1.0)

    # Dark walnut window casing & mullions (keeping center pane wide enough for smooth camera fly-through!)
    box("Win_Sill", (wx - 0.04, win_c_y, 0.66), (0.34, 2.26, 0.07), mat_walnut, uv_scale=1.2, bevel=0.008)
    box("Win_Header", (wx - 0.04, win_c_y, 3.04), (0.34, 2.26, 0.08), mat_walnut, uv_scale=1.2)
    for my in (-0.82, -0.15, 0.55, 1.22):
        box("Win_Mullion_V", (wx, my, win_c_z), (0.06, 0.045 if abs(my - 0.2) < 0.8 else 0.08, 2.38), mat_walnut)
    for mz in (1.28, 1.92, 2.52):
        box("Win_Mullion_H", (wx, win_c_y, mz), (0.06, 2.08, 0.042), mat_walnut)

    # Named glass plane for three.js live animated raindrops-on-glass shader!
    mat_glass = bpy.data.materials.new("Window_RainGlass_Mat")
    bg = mat_glass.node_tree.nodes["Principled BSDF"]
    bg.inputs["Base Color"].default_value = (0.35, 0.50, 0.68, 1.0)
    bg.inputs["Roughness"].default_value = 0.08
    bg.inputs["Alpha"].default_value = 0.16
    if hasattr(mat_glass, "blend_method"):
        mat_glass.blend_method = "BLEND"

    # Build Window_RainGlass with EXPLICIT upright UV (u = horizontal Y, v = vertical +Z up!)
    bm_g = bmesh.new()
    v0 = bm_g.verts.new(Vector((0.0, -1.03, -1.18)))
    v1 = bm_g.verts.new(Vector((0.0,  1.03, -1.18)))
    v2 = bm_g.verts.new(Vector((0.0,  1.03,  1.18)))
    v3 = bm_g.verts.new(Vector((0.0, -1.03,  1.18)))
    fg = bm_g.faces.new((v0, v1, v2, v3))
    uv_g = bm_g.loops.layers.uv.verify()
    uvs = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    for lp, uv_pt in zip(fg.loops, uvs):
        lp[uv_g].uv = uv_pt
    me_g = bpy.data.meshes.new("Window_RainGlass")
    bm_g.to_mesh(me_g)
    bm_g.free()
    gp = bpy.data.objects.new("Window_RainGlass", me_g)
    bpy.context.collection.objects.link(gp)
    gp.location = (wx + 0.01, win_c_y, win_c_z)
    gp.data.materials.append(mat_glass)

    # Velvet curtains flanking window
    for cy_c in (-1.04, 1.44):
        cyl("Curtain_Drape", (wx - 0.18, cy_c, 1.82), 0.14, 2.86, mat_curtain, verts=14)
    cyl("Curtain_Rod", (wx - 0.18, win_c_y, 3.24), 0.018, 2.75, mat_walnut, verts=10, rot=(math.radians(90), 0, 0))

    # === WINDLESHAM MANOR EXTERIOR FACADE (for 12-second rainy night intro fly-through!) ===
    ext = bpy.data.objects.new("Windlesham_Exterior", None)
    bpy.context.collection.objects.link(ext)

    # Exterior ground garden & misty driveway extending out toward +X = 14m
    box("Ext_Ground", (9.2, 0.2, -0.25), (12.5, 22.0, 0.20), mat_ground, parent=ext)

    # Manor facade wall surrounding our open study window (brick + Tudor dark timber trim!)
    # Left & right exterior house wings extending beyond the study room
    box("Ext_Facade_North", (3.24, 4.60, 2.6), (0.28, 4.40, 5.6), mat_brick, parent=ext, uv_scale=0.6)
    box("Ext_Facade_South", (3.24, -4.40, 2.6), (0.28, 4.60, 5.6), mat_brick, parent=ext, uv_scale=0.6)
    box("Ext_Facade_Upper", (3.24, 0.20, 4.55), (0.28, 5.40, 2.1), mat_brick, parent=ext, uv_scale=0.6)
    # Pitched dark slate gable roof silhouette over Windlesham manor
    box("Ext_Roof_Slope", (2.6, 0.20, 5.95), (4.6, 15.2, 0.28), mat_roof, rot=(0, math.radians(32), 0), parent=ext)
    # Stone chimney stack silhouette against night sky
    box("Ext_Chimney", (0.2, 2.6, 6.8), (1.1, 1.4, 3.2), mat_brick, parent=ext)
    # Half-timbered dark oak trim beams on exterior facade
    for ty in (-5.5, -2.6, -1.1, 1.5, 3.0, 5.8):
        box("Ext_Beam_V", (3.39, ty, 2.6), (0.08, 0.16, 5.4), mat_walnut, parent=ext)
    for tz in (0.55, 3.25, 5.20):
        box("Ext_Beam_H", (3.39, 0.20, tz), (0.08, 13.8, 0.16), mat_walnut, parent=ext)

    # Warm glowing neighbor manor windows (ground & upper floor) for atmospheric nocturnal house silhouette!
    for wy_g, wz_g in [(-3.6, 1.85), (3.8, 1.85), (-3.6, 4.25), (0.2, 4.30), (3.8, 4.25)]:
        box("Ext_WarmWin", (3.38, wy_g, wz_g), (0.06, 1.25, 1.35), mat_glow_win, parent=ext)
        box("Ext_WinFrame_V", (3.42, wy_g, wz_g), (0.05, 0.06, 1.38), mat_walnut, parent=ext)
        box("Ext_WinFrame_H", (3.42, wy_g, wz_g), (0.05, 1.28, 0.06), mat_walnut, parent=ext)

    # Dark Sussex autumn tree silhouettes framing the rainy exterior intro shot!
    rng_t = random.Random(1927)
    for tx, ty, th_t in [(7.2, -4.2, 5.5), (8.4, 4.8, 6.2), (10.8, -5.8, 7.0), (11.2, 5.4, 6.8), (6.2, 5.6, 4.8)]:
        cyl("Ext_TreeTrunk", (tx, ty, th_t * 0.35), 0.18, th_t * 0.72, mat_tree, verts=8, parent=ext)
        for ci in range(3):
            bpy.ops.mesh.primitive_ico_sphere_add(
                subdivisions=2,
                radius=rng_t.uniform(1.1, 1.7),
                location=(tx + rng_t.uniform(-0.6, 0.6), ty + rng_t.uniform(-0.6, 0.6), th_t * 0.72 + ci * 0.45),
            )
            cr = bpy.context.active_object
            cr.data.materials.append(mat_tree)
            cr.parent = ext


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)

    # Shared glTF-native PBR materials
    mat_walnut = cc.make_gltf_pbr_mat(
        "Study_Walnut_GLTF",
        diff_path=os.path.join(GLTF_TEX, "walnut_dark_diff.jpg"),
        nor_path=os.path.join(GLTF_TEX, "walnut_nor.jpg"),
        roughness=0.58,
        normal_strength=0.75,
        uv_scale=1.0,
    )
    mat_leather = cc.make_gltf_pbr_mat(
        "Study_BurgundyLeather_GLTF",
        diff_path=os.path.join(GLTF_TEX, "leather_burgundy_diff.jpg"),
        nor_path=os.path.join(GLTF_TEX, "leather_nor.jpg"),
        roughness=0.46,
        normal_strength=1.15,
        uv_scale=1.2,
    )
    mat_stone = cc.make_gltf_pbr_mat(
        "Study_Stone_GLTF",
        diff_path=os.path.join(GLTF_TEX, "stone_hearth_diff.jpg"),
        nor_path=os.path.join(GLTF_TEX, "stone_nor.jpg"),
        roughness=0.92,
        normal_strength=1.35,
        uv_scale=1.0,
    )
    mat_parquet = cc.make_gltf_pbr_mat(
        "Study_Parquet_GLTF",
        diff_path=os.path.join(GLTF_TEX, "parquet_floor.jpg"),
        roughness=0.44,
        uv_scale=2.2,
    )
    mat_rug = cc.make_gltf_pbr_mat(
        "Study_PersianRug_GLTF",
        diff_path=os.path.join(GLTF_TEX, "persian_rug.jpg"),
        roughness=0.92,
        sheen=0.30,
    )
    mat_wallpaper = cc.make_gltf_pbr_mat(
        "Study_DamaskWall_GLTF",
        diff_path=os.path.join(GLTF_TEX, "wallpaper_damask.jpg"),
        roughness=0.84,
        uv_scale=1.8,
    )
    mat_brass = cc.make_gltf_pbr_mat("Study_Brass_GLTF", base_color=(0.78, 0.58, 0.22), roughness=0.26, metallic=0.94)
    mat_page = cc.make_gltf_pbr_mat("Study_BookPage_GLTF", diff_path=os.path.join(GLTF_TEX, "open_book_page.jpg"), roughness=0.84)
    mat_paget = cc.make_gltf_pbr_mat("Study_PagetArt_GLTF", diff_path=os.path.join(GLTF_TEX, "paget_engraving.jpg"), roughness=0.72)
    mat_strand = cc.make_gltf_pbr_mat("Study_Strand_GLTF", diff_path=os.path.join(GLTF_TEX, "strand_cover.jpg"), roughness=0.72)
    mat_felt = cc.make_gltf_pbr_mat("Study_FedoraFelt_GLTF", base_color=(0.24, 0.24, 0.26), roughness=0.90, sheen=0.35)
    mat_lens = cc.make_gltf_pbr_mat("Study_MagGlass_GLTF", base_color=(0.76, 0.86, 0.88), roughness=0.06, metallic=0.12)

    mat_emerald = bpy.data.materials.new("Study_EmeraldLamp_Emissive")
    be = mat_emerald.node_tree.nodes["Principled BSDF"]
    be.inputs["Base Color"].default_value = (0.04, 0.34, 0.14, 1.0)
    be.inputs["Roughness"].default_value = 0.18
    be.inputs["Emission Color"].default_value = (0.10, 0.65, 0.24, 1.0)
    be.inputs["Emission Strength"].default_value = 3.2

    # 1. Room Shell: Parquet Floor, Persian Rug, Wainscoting, Damask Walls, Coffered Ceiling!
    # Extended cleanly to Y = -3.90 (three.js Z = +3.90) so WIDE & Outro cameras NEVER clip the rear wall!
    bpy.ops.mesh.primitive_plane_add(size=1.0, location=(0.0, -0.60, 0.0))
    fl = bpy.context.active_object
    fl.name = "Study_Floor"
    fl.scale = (6.4, 6.7, 1.0)
    bpy.ops.object.transform_apply(scale=True)
    fl.data.materials.append(mat_parquet)

    bpy.ops.mesh.primitive_plane_add(size=1.0, location=(0.0, 0.15, 0.008))
    rg = bpy.context.active_object
    rg.name = "Study_PersianRug"
    rg.scale = (3.7, 2.9, 1.0)
    bpy.ops.object.transform_apply(scale=True)
    rg.data.materials.append(mat_rug)

    # Back Wall (+Y = 2.72), Left Wall (-X = -3.18), Front/Audience Wall (-Y = -3.95), Ceiling (+Z = 3.62)
    box("Wall_Back", (0.0, 2.72, 1.80), (6.40, 0.16, 3.60), mat_wallpaper, uv_scale=0.6)
    box("Wall_Left", (-3.18, -0.60, 1.80), (0.16, 6.75, 3.60), mat_wallpaper, uv_scale=0.6)
    box("Wall_Front", (0.0, -3.95, 1.80), (6.40, 0.16, 3.60), mat_wallpaper, uv_scale=0.6)
    box("Study_Ceiling", (0.0, -0.60, 3.62), (6.50, 6.85, 0.14), mat_walnut, uv_scale=0.5)

    # Dark Walnut Wainscoting (lower 1.10m) & Coffered Ceiling Beams
    box("Wainscot_Back", (0.0, 2.62, 0.55), (6.24, 0.05, 1.10), mat_walnut, uv_scale=0.8)
    box("Wainscot_Left", (-3.08, -0.60, 0.55), (0.05, 6.65, 1.10), mat_walnut, uv_scale=0.8)
    box("Wainscot_Front", (0.0, -3.85, 0.55), (6.24, 0.05, 1.10), mat_walnut, uv_scale=0.8)
    for bx in (-1.6, 0.0, 1.6):
        box("Ceiling_Beam", (bx, -0.60, 3.50), (0.18, 6.65, 0.18), mat_walnut, uv_scale=0.8)

    # 2. Hero Fireplace, Mantel Props, Paget Engraving, & Floor-to-Ceiling Bookcases
    build_fireplace_and_bookcases(mat_walnut, mat_stone, mat_brass, mat_paget)

    # 3. Two Tufted Burgundy Leather Chesterfield Wingback Armchairs facing ~36 deg toward camera & each other!
    #    - Doyle's Chair on Left (-X = -1.02, +Y = 0.42), rotated +36 deg (faces right-forward toward Interviewer & camera!)
    #    - Interviewer's Chair on Right (+X = +1.02, +Y = 0.42), rotated -36 deg (faces left-forward toward Doyle & camera!)
    build_chesterfield_chair("Chair_Doyle", (-1.02, 0.42, 0.0), 36.0, mat_leather, mat_walnut, mat_brass)
    build_chesterfield_chair("Chair_Interviewer", (1.02, 0.42, 0.0), -36.0, mat_leather, mat_walnut, mat_brass)

    # 4. Low Center Table + 1920s Carbon Microphone + Magnifying Glass + Open Book + Fedora Hat
    build_center_table_and_props(mat_walnut, mat_brass, mat_lens, mat_page, mat_felt)

    # 5. Writing Desk + Banker's Lamp + Typewriter + Strand Magazines + Violin in Case + Deerstalker Cap
    build_writing_desk_and_holmes_props(mat_walnut, mat_brass, mat_emerald, mat_page, mat_strand)

    # 6. Rainy Mullioned Window + Windlesham Exterior Facade for the 12-Second Intro Fly-Through!
    build_rainy_window_and_windlesham_exterior(mat_walnut, mat_stone)

    tot_tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in bpy.data.objects if o.type == "MESH")
    print(f"=== TOTAL STUDY GLB TRIANGLES: {tot_tris} ===")

    bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
    bpy.ops.export_scene.gltf(
        filepath=OUT_GLB,
        export_format="GLB",
        use_selection=False,
        export_yup=True,
        export_apply=True,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
        export_image_format="JPEG",
        export_image_quality=82,
        export_animations=False,
    )
    sz_mb = os.path.getsize(OUT_GLB) / (1024 * 1024)
    print(f"Exported {OUT_GLB} ({sz_mb:.2f} MB)!")


if __name__ == "__main__":
    main()
