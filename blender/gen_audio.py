#!/usr/bin/env python3
"""
Generate warm, organic CC0-clean atmospheric audio assets for the Windlesham study (§10):
- assets/audio/ambience.mp3    (16.0s seamless loop: crackling fire + window rain + soft mantel clock)
- assets/audio/projector.mp3   (2.8s vintage film projector switch click & rhythmic shutter whirr)
- assets/audio/outro_violin.mp3 (7.5s warm melancholic Victorian solo violin farewell phrase)
"""

import os
import math
import subprocess
import numpy as np
import wave

OUT_DIR = "/Users/emil2ka/.gemini/antigravity/scratch/doyle-interview/assets/audio"
os.makedirs(OUT_DIR, exist_ok=True)
SR = 44100


def save_mp3(name, stereo_f32):
    wav_path = os.path.join(OUT_DIR, f"_{name}.wav")
    mp3_path = os.path.join(OUT_DIR, f"{name}.mp3")
    clipped = np.clip(stereo_f32, -0.98, 0.98)
    pcm = (clipped * 32767.0).astype(np.int16)
    with wave.open(wav_path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", wav_path, "-b:a", "112k", mp3_path],
        check=True,
    )
    os.remove(wav_path)
    print(f"Generated {mp3_path} ({os.path.getsize(mp3_path)/1024:.1f} KB)")


def biquad_lowpass(x, cutoff_hz):
    """Simple smooth 1-pole / 2-pole lowpass via FFT (exact circular for seamless loops!)."""
    n = len(x)
    freqs = np.fft.rfftfreq(n, 1.0 / SR)
    X = np.fft.rfft(x)
    H = 1.0 / (1.0 + (freqs / cutoff_hz) ** 2)
    return np.fft.irfft(X * H, n=n).astype(np.float32)


def biquad_bandpass(x, f_lo, f_hi):
    n = len(x)
    freqs = np.fft.rfftfreq(n, 1.0 / SR)
    X = np.fft.rfft(x)
    H = ((freqs / f_lo) ** 2 / (1.0 + (freqs / f_lo) ** 2)) * (1.0 / (1.0 + (freqs / f_hi) ** 2))
    return np.fft.irfft(X * H, n=n).astype(np.float32)


def generate_ambience():
    dur = 16.0
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float32) / SR
    rng = np.random.default_rng(1927)

    # 1. Warm hearth fire rumble (low-passed noise with slow breathing flame swells)
    w_fire = rng.normal(0.0, 1.0, n).astype(np.float32)
    rumble = biquad_lowpass(w_fire, 140.0) * (1.0 + 0.35 * np.sin(2 * math.pi * 0.25 * t) + 0.2 * np.sin(2 * math.pi * 0.625 * t))
    rumble = rumble / (np.max(np.abs(rumble)) + 1e-6) * 0.28

    # Crisp woody fireplace crackles & ember pops (wrapped seamlessly!)
    crackle_L = np.zeros(n, dtype=np.float32)
    crackle_R = np.zeros(n, dtype=np.float32)
    for _ in range(145):
        pos = int(rng.integers(0, n))
        amp = float(rng.uniform(0.06, 0.38) ** 1.4)
        decay_ms = float(rng.uniform(2.5, 16.0))
        plen = int(SR * decay_ms / 1000.0)
        pt = np.arange(plen, dtype=np.float32) / SR
        pop = rng.normal(0.0, 1.0, plen).astype(np.float32) * np.exp(-pt / (decay_ms / 3800.0))
        # High-frequency snap + woody resonance
        pop *= (0.65 + 0.35 * np.sin(2 * math.pi * rng.uniform(1400, 4200) * pt))
        pan = float(rng.uniform(0.15, 0.55))  # Fireplace sits warm left-center
        idx = (pos + np.arange(plen)) % n
        crackle_L[idx] += pop * amp * (1.0 - pan * 0.4)
        crackle_R[idx] += pop * amp * (0.6 + pan * 0.4)
    crackle_L = biquad_bandpass(crackle_L, 650.0, 7200.0)
    crackle_R = biquad_bandpass(crackle_R, 650.0, 7200.0)

    # 2. Gentle autumn rain against right-side study window (soft pink-ish filtered stereo hiss)
    rain_L = biquad_bandpass(rng.normal(0.0, 1.0, n).astype(np.float32), 500.0, 3200.0)
    rain_R = biquad_bandpass(rng.normal(0.0, 1.0, n).astype(np.float32), 500.0, 3200.0)
    swell = 0.80 + 0.20 * np.sin(2 * math.pi * (1.0 / 16.0) * t + 0.7) + 0.10 * np.sin(2 * math.pi * (3.0 / 16.0) * t)
    rain_L = rain_L / (np.max(np.abs(rain_L)) + 1e-6) * 0.14 * swell
    rain_R = rain_R / (np.max(np.abs(rain_R)) + 1e-6) * 0.22 * swell  # stronger toward right window

    # 3. Subtle distant antique mantel clock tick-tock (16 beats = 1.0s period, seamless wrap!)
    clock = np.zeros(n, dtype=np.float32)
    for sec in range(16):
        pos = int(sec * SR)
        clen = int(SR * 0.045)
        ct = np.arange(clen, dtype=np.float32) / SR
        f0 = 1650.0 if (sec % 2 == 0) else 1320.0  # crisp tick vs slightly deeper tock
        tick = (
            np.sin(2 * math.pi * f0 * ct) * 0.65
            + np.sin(2 * math.pi * (f0 * 2.15) * ct) * 0.35
        ) * np.exp(-ct / 0.0055)
        clock[pos:pos + clen] += tick * 0.075

    L = rumble + crackle_L + rain_L + clock * 0.85
    R = rumble * 0.92 + crackle_R + rain_R + clock * 0.85
    stereo = np.stack([L, R], axis=-1)
    stereo = stereo / (np.max(np.abs(stereo)) + 1e-6) * 0.78
    save_mp3("ambience", stereo)


def generate_projector():
    dur = 2.8
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float32) / SR
    rng = np.random.default_rng(1927)

    sig = np.zeros(n, dtype=np.float32)
    # 1. Mechanical brass switch click at t=0.06s
    c0 = int(0.06 * SR)
    cl = int(0.035 * SR)
    ct = np.arange(cl, dtype=np.float32) / SR
    click = (rng.normal(0, 1, cl) * 0.6 + np.sin(2 * math.pi * 1100 * ct) * 0.8) * np.exp(-ct / 0.004)
    sig[c0:c0 + cl] += click * 0.85

    # 2. Motor spin-up hum + rhythmic 18fps vintage shutter clatter!
    ramp = np.clip((t - 0.12) / 0.55, 0.0, 1.0) ** 0.7
    fade_out = np.clip((dur - t) / 0.35, 0.0, 1.0)
    # Integrated phase for accelerating shutter rate (8 Hz -> 18 Hz)
    rate = 8.0 + 10.0 * ramp
    phase = np.cumsum(rate / SR) * 2.0 * math.pi
    clatter_pulse = np.maximum(0.0, np.sin(phase)) ** 12
    mech_noise = biquad_bandpass(rng.normal(0, 1, n).astype(np.float32), 400.0, 4800.0)
    motor_hum = np.sin(2 * math.pi * (65.0 + 48.0 * ramp) * t) * 0.18 + np.sin(2 * math.pi * (130.0 + 96.0 * ramp) * t) * 0.10
    sig += (clatter_pulse * (0.45 + 0.55 * np.abs(mech_noise)) * 0.95 + motor_hum + mech_noise * 0.14) * ramp * fade_out

    sig = sig / (np.max(np.abs(sig)) + 1e-6) * 0.72
    stereo = np.stack([sig, sig * 0.96], axis=-1)
    save_mp3("projector", stereo)


def synth_violin_note(freq, dur_s, amp=0.5):
    """Warm expressive solo violin note using harmonic bowed spectrum + vibrato + body formants."""
    n = int(SR * dur_s)
    t = np.arange(n, dtype=np.float32) / SR
    # Expressive vibrato swells in gently after bow attack
    vib_env = np.clip((t - 0.16) / 0.35, 0.0, 1.0)
    vib = 1.0 + 0.0085 * vib_env * np.sin(2 * math.pi * 5.4 * t)
    phase = np.cumsum(freq * vib / SR) * 2.0 * math.pi

    # Violin harmonic spectrum (rich woody partials shaped by Stradivarius-inspired body formants)
    y = np.zeros(n, dtype=np.float32)
    harmonics = [1.0, 0.72, 0.58, 0.40, 0.28, 0.19, 0.12, 0.07, 0.04, 0.025]
    for k, h_amp in enumerate(harmonics, start=1):
        fk = freq * k
        if fk > 9500:
            break
        # Simple violin body resonance boosts around 290Hz, 530Hz, 2300Hz
        formant = (
            0.55
            + 0.75 * math.exp(-((fk - 520.0) / 260.0) ** 2)
            + 0.55 * math.exp(-((fk - 2200.0) / 700.0) ** 2)
            + 0.35 * math.exp(-((fk - 290.0) / 110.0) ** 2)
        )
        y += np.sin(phase * k) * h_amp * formant

    # Gentle bow rosin airiness
    rng = np.random.default_rng(int(freq))
    rosin = biquad_bandpass(rng.normal(0, 1, n).astype(np.float32), 1800.0, 5200.0) * 0.035

    # Smooth legato bow envelope
    atk = np.clip(t / 0.14, 0.0, 1.0) ** 1.3
    rel = np.clip((dur_s - t) / 0.28, 0.0, 1.0) ** 1.4
    env = atk * rel
    return (y + rosin) * env * amp


def generate_outro_violin():
    """7.5s warm nostalgic Holmesian solo violin farewell in D minor (A4-F4-G4-E4-D4-A3-D4)."""
    dur = 7.6
    n = int(SR * dur)
    mix = np.zeros(n, dtype=np.float32)

    # (start_s, dur_s, freq_hz, amp)
    melody = [
        (0.15, 1.25, 440.00, 0.42),  # A4
        (1.25, 0.85, 349.23, 0.38),  # F4
        (2.00, 1.15, 392.00, 0.40),  # G4
        (3.05, 1.05, 329.63, 0.36),  # E4
        (4.00, 1.10, 293.66, 0.38),  # D4
        (5.00, 0.75, 220.00, 0.32),  # A3
        (5.65, 1.85, 293.66, 0.40),  # D4 (warm resolving final sustain!)
    ]
    for st, d, f, a in melody:
        note = synth_violin_note(f, d, a)
        i0 = int(st * SR)
        i1 = min(n, i0 + len(note))
        mix[i0:i1] += note[:i1 - i0]

    # Warm wooden study room reverb tail (multi-tap early reflections + soft decay)
    L = mix.copy()
    R = mix.copy()
    for delay_ms, gain_l, gain_r in [
        (23, 0.24, 0.18), (47, 0.18, 0.24), (83, 0.16, 0.14),
        (131, 0.12, 0.15), (197, 0.09, 0.08), (281, 0.06, 0.07), (389, 0.04, 0.04),
    ]:
        d_samp = int(SR * delay_ms / 1000.0)
        L[d_samp:] += mix[:-d_samp] * gain_l
        R[d_samp:] += mix[:-d_samp] * gain_r

    L = biquad_lowpass(L, 4800.0)
    R = biquad_lowpass(R, 4800.0)
    # Smooth master fade-out at end
    t = np.arange(n, dtype=np.float32) / SR
    fade = np.clip((dur - t) / 0.85, 0.0, 1.0)
    L *= fade
    R *= fade
    peak = max(np.max(np.abs(L)), np.max(np.abs(R))) + 1e-6
    stereo = np.stack([L / peak * 0.72, R / peak * 0.72], axis=-1)
    save_mp3("outro_violin", stereo)


if __name__ == "__main__":
    generate_ambience()
    generate_projector()
    generate_outro_violin()
    print("All audio assets generated!")
