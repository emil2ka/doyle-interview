#!/usr/bin/env python3
"""
Generate high-resolution procedural textures for Sir Arthur Conan Doyle:
- 2048x1024 hair card strand atlas (color, alpha, normal) for walrus mustache, combed hair, eyebrows
- 1024x1024 Pixar-grade painterly iris & sclera eye texture
- 1024x1024 Edwardian dark forest/navy silk tartan tie texture
- 1024x1024 vintage open book page texture
"""

import os
import math
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

OUT_DIR = "/Users/emil2ka/.gemini/antigravity/scratch/doyle-interview/blender/generated_textures"
os.makedirs(OUT_DIR, exist_ok=True)


def generate_hair_atlas():
    """
    2048x1024 atlas with 4 vertical hair clump strips (each 512px wide, root at v=0/bottom or top):
    In Blender UV convention: V=0 is bottom (root), V=1 is top (tip).
    PIL y=0 is top (V=1, tip), y=H-1 is bottom (V=0, root).
      Strip 0 (x 0..512):    Dense walrus mustache core clump (thick, lush, gentle curve)
      Strip 1 (x 512..1024): Curled mustache outer highlight clump (wispy curled tips)
      Strip 2 (x 1024..1536): Combed-back thinning silver hair clump (long smooth waves)
      Strip 3 (x 1536..2048): Bushy silver-grey eyebrow clump (short dense angled hairs)
    """
    W, H = 2048, 1024
    rng = np.random.default_rng(1927)

    # Accumulate height/density, weighted RGB, and strand tangent angle
    alpha_acc = np.zeros((H, W), dtype=np.float32)
    color_acc = np.zeros((H, W, 3), dtype=np.float32)
    weight_acc = np.zeros((H, W), dtype=np.float32)
    height_acc = np.zeros((H, W), dtype=np.float32)
    nx_acc = np.zeros((H, W), dtype=np.float32)

    strip_configs = [
        # (x_start, n_strands, width_min, width_max, taper_start, spread, wave, tone_bias, root_dark)
        (0,    560, 2.2, 5.2, 0.58, 0.44, 18.0, 0.00, 0.48),  # Mustache core
        (512,  420, 1.8, 4.4, 0.45, 0.42, 26.0, 0.08, 0.55),  # Mustache outer wisps
        (1024, 520, 1.8, 4.0, 0.50, 0.44, 14.0, -0.04, 0.42), # Scalp hair combed back
        (1536, 380, 2.0, 4.8, 0.48, 0.40, 10.0, -0.08, 0.38), # Eyebrows
    ]

    ys = np.arange(H, dtype=np.float32)
    # t = 0 at root (y = H - 1), t = 1 at tip (y = 0)
    t_all = 1.0 - (ys / (H - 1.0))

    for strip_idx, (x0, n_strands, wmin, wmax, taper_start, spread, wave_amp, tone_bias, root_dark) in enumerate(strip_configs):
        cx_strip = x0 + 256.0
        for s in range(n_strands):
            # Position within strip (gaussian-ish fuller in center, feathered on sides)
            u_rel = np.clip(rng.normal(0.0, spread * 0.48), -0.45, 0.45)
            # Clump slightly toward tip for natural tapered locks
            clump_pull = rng.uniform(0.18, 0.48) if strip_idx != 3 else rng.uniform(0.05, 0.25)

            # Strand start (near root) and end (near tip)
            t_start = rng.uniform(0.0, 0.14)
            t_end = rng.uniform(0.68, 0.99) if strip_idx != 1 else rng.uniform(0.55, 0.99)
            if abs(u_rel) > 0.30:
                t_end *= rng.uniform(0.75, 0.95)

            width = rng.uniform(wmin, wmax)
            freq = rng.uniform(0.8, 2.2) * math.pi
            phase = rng.uniform(0, 2 * math.pi)
            amp = rng.uniform(0.3, 1.0) * wave_amp

            # Salt-and-pepper silver-grey palette (warm silver, cool grey, occasional darker charcoal strand)
            p_tone = rng.random()
            if p_tone < 0.16:
                # Darker steel-grey salt-and-pepper strand
                base_col = np.array([0.32, 0.31, 0.30], dtype=np.float32) + rng.uniform(-0.04, 0.04, 3)
            elif p_tone < 0.72:
                # Classic warm silver-grey
                base_col = np.array([0.66, 0.64, 0.60], dtype=np.float32) + rng.uniform(-0.06, 0.06, 3)
            else:
                # Bright ivory-silver highlight strand
                base_col = np.array([0.84, 0.82, 0.78], dtype=np.float32) + rng.uniform(-0.04, 0.04, 3)
            base_col = np.clip(base_col + tone_bias, 0.15, 0.96)

            # Compute active y range
            mask_t = (t_all >= t_start) & (t_all <= t_end)
            y_idx = np.nonzero(mask_t)[0]
            if len(y_idx) == 0:
                continue

            tl = (t_all[y_idx] - t_start) / max(1e-4, (t_end - t_start))
            # Center X of this strand along its length
            x_center = (
                cx_strip
                + u_rel * 512.0 * (1.0 - clump_pull * (tl ** 1.4))
                + amp * np.sin(tl * freq + phase) * (tl ** 0.7)
            )
            # Local strand width tapers smoothly at root and sharply at tip
            root_fade = np.clip(tl / 0.12, 0.0, 1.0)
            tip_fade = np.clip((1.0 - tl) / (1.0 - taper_start + 1e-4), 0.0, 1.0) ** 0.85
            r_local = np.maximum(0.85, width * (0.45 + 0.55 * root_fade) * (0.25 + 0.75 * tip_fade))
            op_local = root_fade * (tip_fade ** 0.75) * rng.uniform(0.65, 1.0)

            # Root-to-tip shading (darker roots for lush depth, warm silver tips)
            shade_t = root_dark + (1.0 - root_dark) * (tl ** 0.65)
            # Subtle warm tobacco/ivory hint near mustache tips
            tip_warm = np.array([1.03, 1.00, 0.94], dtype=np.float32) if strip_idx in (0, 1) else np.array([1.0, 1.0, 1.0], dtype=np.float32)

            # Paint horizontal profile across [-ceil(r)..+ceil(r)]
            max_r = int(math.ceil(width + 1.5))
            offsets = np.arange(-max_r, max_r + 1, dtype=np.float32)
            # Vectorized scatter over offsets
            for dx in offsets:
                xi = np.rint(x_center + dx).astype(np.int32)
                valid = (xi >= x0 + 2) & (xi < x0 + 510)
                if not np.any(valid):
                    continue
                yv = y_idx[valid]
                xv = xi[valid]
                dist = np.abs(dx - (np.rint(x_center[valid] + dx) - (x_center[valid] + dx)))
                # Actually simpler exact signed distance from x_center:
                sdist = (xv.astype(np.float32) - x_center[valid]) / r_local[valid]
                inside = np.abs(sdist) < 1.0
                if not np.any(inside):
                    continue
                yv = yv[inside]
                xv = xv[inside]
                sd = sdist[inside]
                cyl_h = np.sqrt(np.maximum(0.0, 1.0 - sd * sd))
                w_pix = op_local[valid][inside] * (cyl_h ** 0.65)

                # Depth layering: higher strands overwrite/blend cleanly
                depth_boost = 0.5 + 0.5 * (s / n_strands)
                w_col = w_pix * depth_boost

                st = shade_t[valid][inside]
                # Cross-section cylindrical shading
                cyl_shade = 0.78 + 0.28 * cyl_h
                col_pix = (base_col[None, :] * st[:, None] * cyl_shade[:, None] * tip_warm[None, :])

                alpha_acc[yv, xv] = np.minimum(1.0, alpha_acc[yv, xv] + w_pix * 0.85)
                color_acc[yv, xv] += col_pix * w_col[:, None]
                weight_acc[yv, xv] += w_col
                height_acc[yv, xv] = np.maximum(height_acc[yv, xv], cyl_h * depth_boost)
                nx_acc[yv, xv] += (-sd) * w_col

    # Resolve color (fill empty pixels with blurred neighbor color so mipmaps never get black fringes!)
    valid_mask = weight_acc > 1e-4
    rgb = np.zeros((H, W, 3), dtype=np.float32)
    rgb[valid_mask] = color_acc[valid_mask] / weight_acc[valid_mask, None]
    # Background dilation color (average silver-grey so alpha edges never darken!)
    rgb[~valid_mask] = np.array([0.55, 0.53, 0.50], dtype=np.float32)
    rgb = np.clip(rgb, 0.0, 1.0)

    # Normal map from strand cross-section (nx_acc) + subtle vertical variation
    nx = np.zeros((H, W), dtype=np.float32)
    nx[valid_mask] = np.clip(nx_acc[valid_mask] / np.maximum(1e-4, weight_acc[valid_mask]), -0.9, 0.9) * 0.72
    ny = np.zeros((H, W), dtype=np.float32)
    nz = np.sqrt(np.maximum(0.05, 1.0 - nx * nx - ny * ny))
    norm_img = np.stack([nx * 0.5 + 0.5, ny * 0.5 + 0.5, nz * 0.5 + 0.5], axis=-1)

    alpha_u8 = (np.clip(alpha_acc, 0.0, 1.0) * 255).astype(np.uint8)
    rgb_u8 = (rgb * 255).astype(np.uint8)
    norm_u8 = (np.clip(norm_img, 0.0, 1.0) * 255).astype(np.uint8)

    # Soften alpha by 0.6px for silky anti-aliased strands
    alpha_pil = Image.fromarray(alpha_u8, mode="L").filter(ImageFilter.GaussianBlur(radius=0.55))
    rgb_pil = Image.fromarray(rgb_u8, mode="RGB")
    norm_pil = Image.fromarray(norm_u8, mode="RGB").filter(ImageFilter.GaussianBlur(radius=0.5))

    rgb_pil.save(os.path.join(OUT_DIR, "hair_atlas_color.png"))
    alpha_pil.save(os.path.join(OUT_DIR, "hair_atlas_alpha.png"))
    norm_pil.save(os.path.join(OUT_DIR, "hair_atlas_normal.png"))
    print("Saved hair atlas textures to", OUT_DIR)


def generate_iris_texture():
    """
    1024x1024 spherical UV eye texture (equirectangular-ish or polar mapped onto front of eye).
    We map polar coordinates directly on the front hemisphere of the eyeball:
    U, V in [0, 1] where center (0.5, 0.5) is the center of the pupil,
    r = 0..0.24 is iris, r = 0..0.095 is pupil, r > 0.24 is warm organic sclera.
    """
    S = 1024
    rng = np.random.default_rng(42)
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
    dx = (xx / (S - 1.0)) - 0.5
    dy = (yy / (S - 1.0)) - 0.5
    r = np.sqrt(dx * dx + dy * dy)
    theta = np.arctan2(dy, dx)

    # Warm organic sclera base
    img = np.zeros((S, S, 3), dtype=np.float32)
    img[:, :, 0] = 0.90
    img[:, :, 1] = 0.87
    img[:, :, 2] = 0.83

    # Subtle vascular warmth toward outer sclera edge
    edge_warm = np.clip((r - 0.26) / 0.24, 0.0, 1.0)
    img[:, :, 0] -= edge_warm * 0.04
    img[:, :, 1] -= edge_warm * 0.14
    img[:, :, 2] -= edge_warm * 0.16

    # Iris radial fibrous noise (high angular frequency)
    n_angles = 512
    ang_idx = ((theta + math.pi) / (2 * math.pi) * n_angles).astype(np.int32) % n_angles
    fiber1 = rng.normal(0.0, 1.0, n_angles)
    # Smooth slightly across angles
    kernel = np.array([0.15, 0.22, 0.26, 0.22, 0.15])
    fiber1 = np.convolve(np.concatenate([fiber1[-2:], fiber1, fiber1[:2]]), kernel, mode='valid')
    fiber2 = rng.normal(0.0, 1.0, n_angles * 2)
    ang_idx2 = ((theta + math.pi) / (2 * math.pi) * (n_angles * 2)).astype(np.int32) % (n_angles * 2)

    radial_pattern = 0.55 * fiber1[ang_idx] + 0.45 * fiber2[ang_idx2]
    # Add wavy concentric iris rings
    concentric = np.sin(r * 130.0 + radial_pattern * 2.4) * 0.5 + 0.5

    r_iris = 0.225
    r_pupil = 0.088

    # Normalized iris radius t in [0, 1]
    t_iris = np.clip((r - r_pupil) / (r_iris - r_pupil), 0.0, 1.0)

    # Warm kindly Conan Doyle eyes: rich steel-blue / grey-hazel outer, warm amber-hazel inner collarette
    col_outer = np.array([0.21, 0.30, 0.36], dtype=np.float32)
    col_mid = np.array([0.33, 0.43, 0.45], dtype=np.float32)
    col_inner = np.array([0.46, 0.38, 0.24], dtype=np.float32)  # warm golden-hazel ring near pupil
    col_limbal = np.array([0.08, 0.12, 0.16], dtype=np.float32) # dark crisp limbal ring

    iris_rgb = np.zeros((S, S, 3), dtype=np.float32)
    # Blend inner -> mid -> outer
    inner_w = np.exp(-((t_iris - 0.16) / 0.20) ** 2)
    outer_w = np.clip((t_iris - 0.35) / 0.55, 0.0, 1.0)
    for c in range(3):
        base = col_mid[c] * (1.0 - outer_w) + col_outer[c] * outer_w
        base = base * (1.0 - inner_w * 0.72) + col_inner[c] * (inner_w * 0.72)
        # Modulate with radial iris fibers
        mod = 1.0 + 0.28 * radial_pattern * (0.4 + 0.6 * concentric)
        iris_rgb[:, :, c] = np.clip(base * mod, 0.02, 0.95)

    # Limbal ring (dark rim at outer edge of iris)
    limbal_w = np.clip((t_iris - 0.80) / 0.20, 0.0, 1.0) ** 1.3
    iris_rgb = iris_rgb * (1.0 - limbal_w[:, :, None] * 0.78) + col_limbal[None, None, :] * (limbal_w[:, :, None] * 0.78)

    # Slight soft shadow at top of iris (from upper eyelid overhang — adds instant Pixar depth!)
    top_shadow = np.clip((-dy / r_iris - 0.15) * 0.65, 0.0, 0.42)
    iris_rgb *= (1.0 - top_shadow[:, :, None])

    # Composite iris into sclera with soft limbal transition
    iris_mask = np.clip((r_iris + 0.010 - r) / 0.018, 0.0, 1.0)
    img = img * (1.0 - iris_mask[:, :, None]) + iris_rgb * iris_mask[:, :, None]

    # Deep black pupil with razor-soft edge
    pupil_mask = np.clip((r_pupil + 0.005 - r) / 0.009, 0.0, 1.0)
    img = img * (1.0 - pupil_mask[:, :, None]) + np.array([0.012, 0.012, 0.015])[None, None, :] * pupil_mask[:, :, None]

    out = Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8), mode="RGB")
    out.save(os.path.join(OUT_DIR, "doyle_iris.png"))
    print("Saved doyle_iris.png")


def generate_tie_texture():
    """1024x1024 rich dark British forest-green & navy silk diagonal tartan tie."""
    S = 1024
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
    # Rotate 45 deg for classic bias-cut silk necktie weave
    u = (xx + yy) / 1.4142
    v = (xx - yy) / 1.4142

    # Base deep midnight navy
    col = np.zeros((S, S, 3), dtype=np.float32)
    col[:, :] = np.array([0.045, 0.068, 0.105])

    # Forest green tartan plaid bands
    band_u = (np.sin(u * 2 * math.pi / 128.0) > 0.15).astype(np.float32)
    band_v = (np.sin(v * 2 * math.pi / 128.0) > 0.15).astype(np.float32)
    green = np.array([0.055, 0.155, 0.105])
    plaid = np.clip(0.55 * band_u + 0.55 * band_v, 0.0, 1.0)
    col = col * (1.0 - plaid[:, :, None] * 0.72) + green[None, None, :] * (plaid[:, :, None] * 0.72)

    # Subtle muted antique gold pinstripe accents
    thin_u = (np.abs(np.sin(u * math.pi / 128.0)) > 0.992).astype(np.float32)
    thin_v = (np.abs(np.sin(v * math.pi / 128.0)) > 0.992).astype(np.float32)
    gold = np.array([0.48, 0.37, 0.16])
    pin = np.maximum(thin_u, thin_v) * 0.65
    col = col * (1.0 - pin[:, :, None]) + gold[None, None, :] * pin[:, :, None]

    # Fine diagonal silk twill rib texture
    twill = 0.90 + 0.18 * np.sin((xx * 0.9 + yy * 0.9) * 1.4)
    col = np.clip(col * twill[:, :, None], 0.0, 1.0)

    Image.fromarray((col * 255).astype(np.uint8), mode="RGB").save(
        os.path.join(OUT_DIR, "tie_tartan.png")
    )
    print("Saved tie_tartan.png")


def generate_open_book_texture():
    """1024x1024 aged parchment double-page spread for the open Sherlock Holmes book."""
    W, H = 1024, 1024
    img = Image.new("RGB", (W, H), (226, 211, 178))
    draw = ImageDraw.Draw(img)

    # Subtle center gutter shadow
    arr = np.array(img, dtype=np.float32)
    xx = np.arange(W, dtype=np.float32)
    gutter = np.exp(-((xx - W / 2.0) / 42.0) ** 2)
    edge = np.exp(-((np.minimum(xx, W - 1 - xx)) / 36.0) ** 2)
    arr *= (1.0 - 0.32 * gutter[None, :, None] - 0.12 * edge[None, :, None])
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    draw = ImageDraw.Draw(img)

    ink = (52, 42, 34)
    # Draw stylized vintage book lines on left and right pages
    for page_x0 in (76, 566):
        page_w = 382
        # Header line
        draw.rectangle([page_x0 + 60, 88, page_x0 + page_w - 60, 96], fill=(80, 64, 52))
        draw.line([page_x0, 114, page_x0 + page_w, 114], fill=(120, 100, 82), width=2)
        y = 148
        for line_i in range(34):
            lw = page_w if (line_i % 7 != 6) else int(page_w * 0.62)
            x_off = 22 if (line_i % 7 == 0) else 0
            # Broken word-like dashes for authentic printed-page silhouette
            x = page_x0 + x_off
            while x < page_x0 + lw - 14:
                seg = 18 + ((line_i * 37 + x * 13) % 44)
                x2 = min(page_x0 + lw, x + seg)
                draw.rectangle([x, y, x2, y + 6], fill=ink)
                x = x2 + 9
            y += 22

    img = img.filter(ImageFilter.GaussianBlur(radius=0.4))
    img.save(os.path.join(OUT_DIR, "open_book_page.png"))
    print("Saved open_book_page.png")


def generate_herringbone_tweed():
    """2048x2048 Edwardian tobacco herringbone tweed weave (color, normal, roughness)."""
    S = 2048
    rng = np.random.default_rng(1927)
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)

    col_w = S / 32.0
    col_idx = np.floor(xx / col_w).astype(np.int32)
    x_in_col = xx - col_idx * col_w
    direction = np.where((col_idx % 2) == 0, 1.0, -1.0)

    diag = yy + direction * x_in_col * 1.15
    twill_wave = np.sin((diag / 11.0) * (2 * math.pi))
    warp = np.sin((xx / 3.4) * 2 * math.pi)
    weft = np.sin((yy / 3.4) * 2 * math.pi)

    fuzz_lo = rng.normal(0.0, 1.0, (256, 256)).astype(np.float32)
    fuzz_lo = np.array(
        Image.fromarray(((fuzz_lo * 0.2 + 0.5).clip(0, 1) * 255).astype(np.uint8)).resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0 - 0.5
    fuzz_hi = rng.normal(0.0, 0.08, (S, S)).astype(np.float32)

    height = 0.52 * twill_wave + 0.24 * warp * (twill_wave > 0) + 0.24 * weft * (twill_wave <= 0) + 0.35 * fuzz_lo + fuzz_hi

    col_dark = np.array([0.16, 0.10, 0.062], dtype=np.float32)
    col_light = np.array([0.46, 0.31, 0.19], dtype=np.float32)
    t_weave = np.clip(0.5 + 0.42 * twill_wave + 0.14 * warp + 0.32 * fuzz_lo + fuzz_hi, 0.0, 1.0)
    rgb = col_dark[None, None, :] * (1.0 - t_weave[:, :, None]) + col_light[None, None, :] * t_weave[:, :, None]

    fleck_mask = rng.random((S // 4, S // 4))
    fleck_up = np.array(
        Image.fromarray((fleck_mask * 255).astype(np.uint8)).resize((S, S), Image.NEAREST),
        dtype=np.float32,
    ) / 255.0
    amber_f = (fleck_up > 0.985).astype(np.float32)
    cream_f = ((fleck_up > 0.974) & (fleck_up <= 0.985)).astype(np.float32)
    dark_f = (fleck_up < 0.018).astype(np.float32)
    rgb = rgb * (1.0 - amber_f[:, :, None] * 0.55) + np.array([0.58, 0.34, 0.12])[None, None, :] * (amber_f[:, :, None] * 0.55)
    rgb = rgb * (1.0 - cream_f[:, :, None] * 0.42) + np.array([0.62, 0.54, 0.40])[None, None, :] * (cream_f[:, :, None] * 0.42)
    rgb = rgb * (1.0 - dark_f[:, :, None] * 0.50) + np.array([0.06, 0.04, 0.03])[None, None, :] * (dark_f[:, :, None] * 0.50)

    rgb_srgb = np.clip(rgb, 0.0, 1.0) ** (1.0 / 2.2)

    gx = np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)
    gy = np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)
    nx = np.clip(-gx * 1.6, -0.95, 0.95)
    ny = np.clip(gy * 1.6, -0.95, 0.95)
    nz = np.sqrt(np.maximum(0.08, 1.0 - nx * nx - ny * ny))
    norm = np.stack([nx * 0.5 + 0.5, ny * 0.5 + 0.5, nz * 0.5 + 0.5], axis=-1)
    rough = np.clip(0.86 - 0.08 * t_weave + 0.06 * fuzz_lo, 0.74, 0.96)

    Image.fromarray((rgb_srgb * 255).astype(np.uint8), mode="RGB").save(os.path.join(OUT_DIR, "tweed_herringbone_color.png"))
    Image.fromarray((norm * 255).astype(np.uint8), mode="RGB").save(os.path.join(OUT_DIR, "tweed_herringbone_normal.png"))
    Image.fromarray((rough * 255).astype(np.uint8), mode="L").save(os.path.join(OUT_DIR, "tweed_herringbone_rough.png"))
    print("Saved tweed_herringbone maps")


if __name__ == "__main__":
    generate_hair_atlas()
    generate_iris_texture()
    generate_tie_texture()
    generate_open_book_texture()
    generate_herringbone_tweed()
    print("All procedural textures generated.")
