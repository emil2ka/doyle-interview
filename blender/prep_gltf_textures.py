#!/usr/bin/env python3
"""
Pre-bake & tint glTF-ready PBR textures (1024px/2048px compact JPG/PNG) so Blender's glTF 2.0
exporter produces exact color/alpha parity in three.js without relying on unsupported shader nodes.
"""

import os
import math
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

PROJECT_DIR = "/Users/emil2ka/.gemini/antigravity/scratch/doyle-interview"
BLENDER_DIR = os.path.join(PROJECT_DIR, "blender")
PH_DIR = os.path.join(BLENDER_DIR, "ph_assets")
GEN_DIR = os.path.join(BLENDER_DIR, "generated_textures")
OUT_DIR = os.path.join(BLENDER_DIR, "gltf_textures")
os.makedirs(OUT_DIR, exist_ok=True)


def tint_image(in_path, out_path, tint_linear, val_mult=1.0, sat_mult=1.0, max_size=1024, quality=84):
    im = Image.open(in_path).convert("RGB")
    if max(im.size) > max_size:
        im = im.resize((max_size, max_size), Image.LANCZOS)
    arr = np.array(im, dtype=np.float32) / 255.0
    # sRGB -> linear
    lin = np.power(np.clip(arr, 0.0, 1.0), 2.2)
    # Saturation adjustment
    lum = 0.2126 * lin[:, :, 0:1] + 0.7152 * lin[:, :, 1:2] + 0.0722 * lin[:, :, 2:3]
    lin = lum + (lin - lum) * sat_mult
    # Value + linear tint multiply
    lin = np.clip(lin * val_mult * np.array(tint_linear, dtype=np.float32)[None, None, :], 0.0, 1.0)
    # linear -> sRGB
    srgb = np.power(lin, 1.0 / 2.2)
    Image.fromarray((srgb * 255).astype(np.uint8), mode="RGB").save(out_path, quality=quality, optimize=True)
    print("Saved", os.path.basename(out_path))


def downscale_map(in_path, out_path, max_size=1024, mode="RGB", quality=84):
    im = Image.open(in_path).convert(mode)
    if max(im.size) > max_size:
        im = im.resize((max_size, max_size), Image.LANCZOS)
    if out_path.endswith(".jpg"):
        im.save(out_path, quality=quality, optimize=True)
    else:
        im.save(out_path, optimize=True)
    print("Saved", os.path.basename(out_path))


def make_rgba_hair(out_name, val_mult=0.58, sat_mult=0.45, tint=(1.0, 1.0, 1.0), max_w=1024):
    col = Image.open(os.path.join(GEN_DIR, "hair_atlas_color.png")).convert("RGB")
    alp = Image.open(os.path.join(GEN_DIR, "hair_atlas_alpha.png")).convert("L")
    if col.size[0] > max_w:
        nh = int(col.size[1] * max_w / col.size[0])
        col = col.resize((max_w, nh), Image.LANCZOS)
        alp = alp.resize((max_w, nh), Image.LANCZOS)
    arr = np.array(col, dtype=np.float32) / 255.0
    lin = np.power(arr, 2.2)
    lum = 0.2126 * lin[:, :, 0:1] + 0.7152 * lin[:, :, 1:2] + 0.0722 * lin[:, :, 2:3]
    lin = np.clip((lum + (lin - lum) * sat_mult) * val_mult * np.array(tint, dtype=np.float32)[None, None, :], 0.0, 1.0)
    srgb = (np.power(lin, 1.0 / 2.2) * 255).astype(np.uint8)
    rgba = np.dstack([srgb, np.array(alp, dtype=np.uint8)])
    Image.fromarray(rgba, mode="RGBA").save(os.path.join(OUT_DIR, out_name), optimize=True)
    print("Saved", out_name)


def generate_pinstripe_suit_textures():
    """1024x1024 charcoal-slate 1920s British chalk-pinstripe wool suiting for the Interviewer."""
    S = 1024
    rng = np.random.default_rng(1920)
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)

    # Subtle diagonal worsted wool twill
    twill = 0.5 + 0.5 * np.sin(((xx + yy) / 3.2) * 2 * math.pi)
    noise = rng.normal(0.0, 0.025, (S, S)).astype(np.float32)

    # Base deep charcoal-slate wool
    base = np.zeros((S, S, 3), dtype=np.float32)
    base[:, :, 0] = 0.068 + 0.014 * twill + noise
    base[:, :, 1] = 0.072 + 0.014 * twill + noise
    base[:, :, 2] = 0.084 + 0.016 * twill + noise

    # Fine muted ivory-silver chalk pinstripes every 32px
    stripe_dist = np.abs((xx % 32.0) - 16.0)
    stripe_mask = np.clip(1.0 - stripe_dist / 1.8, 0.0, 1.0) ** 1.4
    # Dotted woven pinstripe feel
    dot = 0.75 + 0.25 * np.sin(yy * 1.4)
    stripe_col = np.array([0.36, 0.36, 0.38], dtype=np.float32)
    rgb = base * (1.0 - stripe_mask[:, :, None] * dot[:, :, None] * 0.65) + stripe_col[None, None, :] * (stripe_mask[:, :, None] * dot[:, :, None] * 0.65)
    srgb = np.power(np.clip(rgb, 0.0, 1.0), 1.0 / 2.2)
    Image.fromarray((srgb * 255).astype(np.uint8), mode="RGB").save(os.path.join(OUT_DIR, "interviewer_pinstripe_diff.jpg"), quality=86)

    # Subtle twill normal map
    h = 0.4 * twill + 0.25 * stripe_mask + noise * 3.0
    gx = np.roll(h, -1, axis=1) - np.roll(h, 1, axis=1)
    gy = np.roll(h, -1, axis=0) - np.roll(h, 1, axis=0)
    nx = np.clip(-gx * 1.2, -0.8, 0.8)
    ny = np.clip(gy * 1.2, -0.8, 0.8)
    nz = np.sqrt(np.maximum(0.2, 1.0 - nx * nx - ny * ny))
    norm = np.stack([nx * 0.5 + 0.5, ny * 0.5 + 0.5, nz * 0.5 + 0.5], axis=-1)
    Image.fromarray((norm * 255).astype(np.uint8), mode="RGB").save(os.path.join(OUT_DIR, "interviewer_pinstripe_nor.jpg"), quality=84)
    print("Saved interviewer_pinstripe maps")


def generate_interviewer_iris():
    """512x512 warm chestnut-hazel Pixar eye texture for the young 25yo Interviewer."""
    S = 512
    rng = np.random.default_rng(1925)
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
    dx = (xx / (S - 1.0)) - 0.5
    dy = (yy / (S - 1.0)) - 0.5
    r = np.sqrt(dx * dx + dy * dy)
    theta = np.arctan2(dy, dx)

    img = np.zeros((S, S, 3), dtype=np.float32)
    img[:, :, 0], img[:, :, 1], img[:, :, 2] = 0.86, 0.82, 0.78
    edge_warm = np.clip((r - 0.30) / 0.22, 0.0, 1.0)
    img[:, :, 1] -= edge_warm * 0.14
    img[:, :, 2] -= edge_warm * 0.16

    n_ang = 360
    ang_idx = ((theta + math.pi) / (2 * math.pi) * n_ang).astype(np.int32) % n_ang
    fib = rng.normal(0.0, 1.0, n_ang)
    fib = np.convolve(np.pad(fib, 2, mode="wrap"), [0.15, 0.22, 0.26, 0.22, 0.15], mode="valid")
    radial = fib[ang_idx]

    r_iris, r_pupil = 0.305, 0.132
    t_iris = np.clip((r - r_pupil) / (r_iris - r_pupil), 0.0, 1.0)
    col_outer = np.array([0.14, 0.08, 0.04], dtype=np.float32)
    col_mid = np.array([0.32, 0.19, 0.09], dtype=np.float32)
    col_inner = np.array([0.48, 0.32, 0.14], dtype=np.float32)

    iris_rgb = np.zeros((S, S, 3), dtype=np.float32)
    inner_w = np.exp(-((t_iris - 0.20) / 0.22) ** 2)
    outer_w = np.clip((t_iris - 0.35) / 0.55, 0.0, 1.0)
    for c in range(3):
        b = col_mid[c] * (1.0 - outer_w) + col_outer[c] * outer_w
        b = b * (1.0 - inner_w * 0.65) + col_inner[c] * (inner_w * 0.65)
        iris_rgb[:, :, c] = np.clip(b * (1.0 + 0.28 * radial), 0.01, 0.90)

    limbal = np.clip((t_iris - 0.80) / 0.20, 0.0, 1.0) ** 1.3
    iris_rgb *= (1.0 - limbal[:, :, None] * 0.82)

    imask = np.clip((r_iris + 0.012 - r) / 0.022, 0.0, 1.0)
    img = img * (1.0 - imask[:, :, None]) + iris_rgb * imask[:, :, None]
    pmask = np.clip((r_pupil + 0.006 - r) / 0.011, 0.0, 1.0)
    img = img * (1.0 - pmask[:, :, None]) + np.array([0.006, 0.006, 0.009])[None, None, :] * pmask[:, :, None]

    top_ao = np.clip((-dy - 0.04) / 0.34, 0.0, 0.50)
    img *= (1.0 - top_ao[:, :, None])
    Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8), mode="RGB").save(os.path.join(OUT_DIR, "interviewer_iris.jpg"), quality=90)
    print("Saved interviewer_iris.jpg")


def generate_study_textures():
    """Generate Victorian study wallpaper, herringbone parquet floor, Persian rug, Strand cover, & Paget engraving."""
    # 1. Dark bottle-green Victorian damask wallpaper (1024x1024)
    S = 1024
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
    u = xx / S * 8.0 * math.pi
    v = yy / S * 8.0 * math.pi
    damask = (np.sin(u) * np.sin(v)) ** 2 * 0.5 + (np.cos(u * 2) * np.cos(v * 2) * 0.5 + 0.5) * 0.5
    stripe = 0.5 + 0.5 * np.sin(u * 2.0)
    pat = np.clip(0.55 * damask + 0.45 * stripe, 0.0, 1.0)
    c0 = np.array([0.022, 0.055, 0.036], dtype=np.float32)
    c1 = np.array([0.048, 0.105, 0.068], dtype=np.float32)
    rgb = c0[None, None, :] * (1.0 - pat[:, :, None]) + c1[None, None, :] * pat[:, :, None]
    # Subtle gold damask glint
    gold_w = np.clip((pat - 0.72) / 0.28, 0.0, 1.0) * 0.28
    rgb = rgb * (1.0 - gold_w[:, :, None]) + np.array([0.24, 0.19, 0.07])[None, None, :] * gold_w[:, :, None]
    srgb = np.power(np.clip(rgb, 0, 1), 1.0 / 2.2)
    Image.fromarray((srgb * 255).astype(np.uint8)).save(os.path.join(OUT_DIR, "wallpaper_damask.jpg"), quality=85)

    # 2. Herringbone dark oak parquet floor (1024x1024)
    S = 1024
    rng = np.random.default_rng(1887)
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
    # Classic herringbone grid
    bw, bh = 64.0, 256.0
    ix = np.floor(xx / bw).astype(np.int32)
    iy = np.floor((yy + (ix % 2) * (bh * 0.5)) / bh).astype(np.int32)
    plank_id = (ix * 31 + iy * 17) % 19
    tone = 0.72 + 0.28 * (plank_id / 18.0)
    grain = 0.90 + 0.10 * np.sin(yy * 0.65 + np.sin(xx * 0.08 + plank_id) * 4.0)
    # Dark plank seam lines
    fx = (xx % bw) / bw
    fy = ((yy + (ix % 2) * (bh * 0.5)) % bh) / bh
    seam = ((fx < 0.035) | (fx > 0.965) | (fy < 0.015) | (fy > 0.985)).astype(np.float32)
    wood = np.zeros((S, S, 3), dtype=np.float32)
    wood[:, :, 0] = 0.125 * tone * grain
    wood[:, :, 1] = 0.068 * tone * grain
    wood[:, :, 2] = 0.034 * tone * grain
    wood *= (1.0 - 0.65 * seam[:, :, None])
    srgb_w = np.power(np.clip(wood, 0, 1), 1.0 / 2.2)
    Image.fromarray((srgb_w * 255).astype(np.uint8)).save(os.path.join(OUT_DIR, "parquet_floor.jpg"), quality=85)

    # 3. Ornate Burgundy & Gold Persian Rug (1024x1024)
    S = 1024
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
    nx = np.abs(xx / S - 0.5) * 2.0
    ny = np.abs(yy / S - 0.5) * 2.0
    edge = np.maximum(nx, ny)
    rug = np.zeros((S, S, 3), dtype=np.float32)
    # Deep crimson field
    rug[:, :] = np.array([0.24, 0.035, 0.035])
    # Center navy-gold medallion
    med_r = np.hypot(nx * 1.15, ny * 0.95)
    med = (med_r < 0.34).astype(np.float32)
    med_ring = ((med_r >= 0.31) & (med_r < 0.36)).astype(np.float32)
    rug = rug * (1.0 - med[:, :, None]) + np.array([0.04, 0.06, 0.14])[None, None, :] * med[:, :, None]
    rug = rug * (1.0 - med_ring[:, :, None]) + np.array([0.48, 0.34, 0.11])[None, None, :] * med_ring[:, :, None]
    # Ornate floral motif waves inside field
    motif = (np.sin(xx * 0.14) * np.cos(yy * 0.14)) ** 2
    rug += np.array([0.16, 0.11, 0.03])[None, None, :] * (motif[:, :, None] * 0.45)
    # Multi-layered Persian border (navy + antique gold + ivory guard bands)
    b1 = ((edge > 0.74) & (edge < 0.92)).astype(np.float32)
    b2 = ((edge > 0.70) & (edge <= 0.74)) | ((edge >= 0.92) & (edge < 0.96))
    b2 = b2.astype(np.float32)
    rug = rug * (1.0 - b1[:, :, None]) + (np.array([0.04, 0.055, 0.11])[None, None, :] + np.array([0.22, 0.15, 0.05])[None, None, :] * motif[:, :, None]) * b1[:, :, None]
    rug = rug * (1.0 - b2[:, :, None]) + np.array([0.46, 0.34, 0.13])[None, None, :] * b2[:, :, None]
    # Woven carpet fuzz
    fuzz = np.random.default_rng(7).normal(1.0, 0.07, (S, S, 1)).astype(np.float32)
    rug = np.power(np.clip(rug * fuzz, 0, 1), 1.0 / 2.2)
    Image.fromarray((rug * 255).astype(np.uint8)).save(os.path.join(OUT_DIR, "persian_rug.jpg"), quality=85)

    # 4. Framed 1890s Paget-style Sepia Engraving Illustration (512x640)
    im = Image.new("RGB", (512, 640), (218, 200, 166))
    dr = ImageDraw.Draw(im)
    # Victorian decorative border
    dr.rectangle([26, 26, 486, 614], outline=(62, 46, 34), width=4)
    dr.rectangle([38, 38, 474, 602], outline=(98, 76, 56), width=2)
    # Stylized misty Reichenbach / Victorian silhouette engraving lines
    for y in range(60, 560, 5):
        shade = int(170 - 60 * math.sin(y / 140.0))
        dr.line([54, y, 458, y], fill=(shade, shade - 16, shade - 34), width=1)
    # Dramatic cliff + Victorian detective silhouette in sepia ink
    dr.polygon([(54, 580), (54, 340), (190, 290), (260, 390), (220, 580)], fill=(52, 38, 28))
    dr.polygon([(310, 580), (350, 320), (458, 260), (458, 580)], fill=(44, 32, 24))
    # Waterfall mist strokes in center
    for i in range(18):
        x = 225 + i * 6
        dr.line([x, 220 + (i % 5) * 14, x + 8, 540], fill=(228, 214, 188), width=3)
    # Silhouette hat & cape figure on cliff overlook
    dr.ellipse([132, 232, 166, 262], fill=(28, 20, 16))
    dr.polygon([(118, 248), (180, 248), (150, 224)], fill=(28, 20, 16))
    dr.polygon([(130, 260), (168, 260), (182, 336), (118, 336)], fill=(28, 20, 16))
    im = im.filter(ImageFilter.GaussianBlur(radius=0.6))
    im.save(os.path.join(OUT_DIR, "paget_engraving.jpg"), quality=86)

    # 5. The Strand Magazine cover (512x640)
    st = Image.new("RGB", (512, 640), (176, 202, 214))
    ds = ImageDraw.Draw(st)
    ds.rectangle([22, 22, 490, 618], outline=(38, 52, 64), width=6)
    ds.rectangle([38, 38, 474, 148], fill=(38, 58, 76))
    # Stylized banner bars mimicking classic blue Strand Magazine cover
    ds.rectangle([72, 64, 440, 92], fill=(224, 214, 192))
    ds.rectangle([120, 108, 392, 126], fill=(196, 178, 138))
    # Street scene engraving block
    ds.rectangle([58, 180, 454, 470], fill=(92, 114, 128), outline=(38, 52, 64), width=3)
    ds.polygon([(58, 470), (220, 310), (292, 310), (454, 470)], fill=(154, 168, 174))
    ds.rectangle([80, 200, 175, 420], fill=(48, 62, 74))
    ds.rectangle([338, 210, 436, 420], fill=(48, 62, 74))
    ds.rectangle([74, 510, 438, 578], fill=(48, 62, 74))
    st.save(os.path.join(OUT_DIR, "strand_cover.jpg"), quality=85)

    # 6. Vintage Victorian Mantel Clock Dial with Roman numerals & brass hands (512x512)
    ck = Image.new("RGB", (512, 512), (234, 222, 194))
    dc = ImageDraw.Draw(ck)
    cx, cy = 256, 256
    # Subtle parchment radial darkening
    for rr in range(250, 210, -2):
        shade = int(206 + (250 - rr) * 0.7)
        dc.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=(shade, shade - 12, shade - 32), width=3)
    dc.ellipse([cx - 224, cy - 224, cx + 224, cy + 224], outline=(38, 28, 20), width=5)
    dc.ellipse([cx - 208, cy - 208, cx + 208, cy + 208], outline=(62, 46, 32), width=2)
    # 60 minute ticks + 12 bold hour marks
    for i in range(60):
        ang = math.radians(i * 6.0 - 90.0)
        is_hr = (i % 5 == 0)
        r0 = 186 if is_hr else 200
        r1 = 216
        w_t = 6 if is_hr else 2
        dc.line([cx + math.cos(ang) * r0, cy + math.sin(ang) * r0,
                 cx + math.cos(ang) * r1, cy + math.sin(ang) * r1], fill=(28, 22, 18), width=w_t)
    # Clock hands set to 9:15 PM (late rainy evening!)
    for ang_d, length, w_h in [(187.5, 118, 12), (0.0, 164, 8)]:
        ang = math.radians(ang_d)
        dc.line([cx - math.cos(ang) * 24, cy - math.sin(ang) * 24,
                 cx + math.cos(ang) * length, cy + math.sin(ang) * length], fill=(24, 18, 14), width=w_h)
    dc.ellipse([cx - 14, cy - 14, cx + 14, cy + 14], fill=(168, 126, 46), outline=(28, 20, 14), width=3)
    ck.save(os.path.join(OUT_DIR, "clock_dial.jpg"), quality=88)
    print("Saved all study procedural textures!")


if __name__ == "__main__":
    # Doyle tweed & vest (pre-tinted so glTF matches Cycles 1:1!)
    tint_image(os.path.join(GEN_DIR, "tweed_herringbone_color.png"), os.path.join(OUT_DIR, "doyle_tweed_diff.jpg"),
               tint_linear=(0.30, 0.175, 0.092), val_mult=0.58, sat_mult=1.22, max_size=1024)
    tint_image(os.path.join(GEN_DIR, "tweed_herringbone_color.png"), os.path.join(OUT_DIR, "doyle_vest_diff.jpg"),
               tint_linear=(0.92, 0.77, 0.56), val_mult=0.90, sat_mult=0.74, max_size=1024)
    downscale_map(os.path.join(GEN_DIR, "tweed_herringbone_normal.png"), os.path.join(OUT_DIR, "tweed_nor.jpg"), max_size=1024)
    downscale_map(os.path.join(GEN_DIR, "tweed_herringbone_rough.png"), os.path.join(OUT_DIR, "tweed_rough.jpg"), max_size=1024, mode="L")

    # Hair RGBA atlases (pre-tinted silver for Doyle + dark brown for Interviewer!)
    make_rgba_hair("doyle_mustache_rgba.png", val_mult=0.62, sat_mult=0.45, max_w=1024)
    make_rgba_hair("doyle_hair_rgba.png", val_mult=0.52, sat_mult=0.35, max_w=1024)
    make_rgba_hair("doyle_brow_rgba.png", val_mult=0.28, sat_mult=0.38, max_w=1024)
    make_rgba_hair("interviewer_hair_rgba.png", val_mult=0.14, sat_mult=0.55, tint=(0.65, 0.44, 0.28), max_w=1024)
    downscale_map(os.path.join(GEN_DIR, "hair_atlas_normal.png"), os.path.join(OUT_DIR, "hair_nor.jpg"), max_size=1024)

    # Doyle combed hair under-volume + eyes + tie + open book
    tint_image(os.path.join(GEN_DIR, "combed_hair_color.png"), os.path.join(OUT_DIR, "doyle_hair_vol_diff.jpg"),
               tint_linear=(0.56, 0.54, 0.52), val_mult=0.72, sat_mult=0.5, max_size=512)
    downscale_map(os.path.join(GEN_DIR, "combed_hair_normal.png"), os.path.join(OUT_DIR, "combed_hair_nor.jpg"), max_size=512)
    tint_image(os.path.join(GEN_DIR, "combed_hair_color.png"), os.path.join(OUT_DIR, "interviewer_hair_vol_diff.jpg"),
               tint_linear=(0.16, 0.10, 0.06), val_mult=0.55, sat_mult=0.6, max_size=512)

    downscale_map(os.path.join(GEN_DIR, "doyle_iris.png"), os.path.join(OUT_DIR, "doyle_iris.jpg"), max_size=512)
    tint_image(os.path.join(GEN_DIR, "tie_tartan.png"), os.path.join(OUT_DIR, "doyle_tie_diff.jpg"),
               tint_linear=(1.0, 1.0, 1.0), val_mult=0.78, sat_mult=1.25, max_size=512)
    downscale_map(os.path.join(GEN_DIR, "open_book_page.png"), os.path.join(OUT_DIR, "open_book_page.jpg"), max_size=1024)

    # Study Poly Haven pre-tinted PBR textures (compact 1024px JPGs for fast WebGL load!)
    tint_image(os.path.join(PH_DIR, "leather_red_02", "Diffuse.jpg"), os.path.join(OUT_DIR, "leather_burgundy_diff.jpg"),
               tint_linear=(0.28, 0.042, 0.036), val_mult=0.72, sat_mult=0.95, max_size=1024)
    downscale_map(os.path.join(PH_DIR, "leather_red_02", "nor_gl.jpg"), os.path.join(OUT_DIR, "leather_nor.jpg"), max_size=1024)
    downscale_map(os.path.join(PH_DIR, "leather_red_02", "Rough.jpg"), os.path.join(OUT_DIR, "leather_rough.jpg"), max_size=1024, mode="L")

    tint_image(os.path.join(PH_DIR, "american_walnut_veneer", "Diffuse.jpg"), os.path.join(OUT_DIR, "walnut_dark_diff.jpg"),
               tint_linear=(0.16, 0.082, 0.042), val_mult=0.78, sat_mult=1.05, max_size=1024)
    downscale_map(os.path.join(PH_DIR, "american_walnut_veneer", "nor_gl.jpg"), os.path.join(OUT_DIR, "walnut_nor.jpg"), max_size=1024)
    downscale_map(os.path.join(PH_DIR, "american_walnut_veneer", "Rough.jpg"), os.path.join(OUT_DIR, "walnut_rough.jpg"), max_size=1024, mode="L")

    tint_image(os.path.join(PH_DIR, "medieval_blocks_05", "Diffuse.jpg"), os.path.join(OUT_DIR, "stone_hearth_diff.jpg"),
               tint_linear=(0.38, 0.28, 0.20), val_mult=0.90, sat_mult=0.95, max_size=1024)
    downscale_map(os.path.join(PH_DIR, "medieval_blocks_05", "nor_gl.jpg"), os.path.join(OUT_DIR, "stone_nor.jpg"), max_size=1024)

    generate_pinstripe_suit_textures()
    generate_interviewer_iris()
    generate_study_textures()
    print("ALL glTF-ready PBR textures built!")
