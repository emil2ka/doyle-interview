// Microphone RMS level meter for real-time lip-sync (~20 Hz while speaking).
// Automatically disabled on iOS where concurrent getUserMedia can disrupt Web Speech API.

import { isIOSDevice } from './stt.js';

export class MicLevelMeter {
  constructor({ onLevel } = {}) {
    this.onLevel = onLevel || (() => {});
    this.ctx = null;
    this.stream = null;
    this.analyser = null;
    this.data = null;
    this.running = false;
    this.smoothed = 0;
    this.noiseFloor = 0.012;
    this._timer = null;
    this._lastTs = 0;
    this.disabledForIOS = isIOSDevice();
  }

  async init() {
    if (this.disabledForIOS || this.analyser) return !this.disabledForIOS;
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) return false;

    try {
      this.stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
        video: false,
      });
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      this.ctx = new AudioCtx();
      const source = this.ctx.createMediaStreamSource(this.stream);
      this.analyser = this.ctx.createAnalyser();
      this.analyser.fftSize = 512;
      source.connect(this.analyser);
      this.data = new Float32Array(this.analyser.fftSize);
      return true;
    } catch {
      return false;
    }
  }

  async start() {
    if (this.disabledForIOS) return;
    if (!this.analyser) {
      const ok = await this.init();
      if (!ok) return;
    }
    if (this.ctx && this.ctx.state === 'suspended') {
      try { await this.ctx.resume(); } catch {}
    }
    this.running = true;
    this._lastTs = performance.now();
    clearInterval(this._timer);
    // ~20 times per second (every 50 ms)
    this._timer = setInterval(() => this._sample(), 50);
  }

  stop() {
    this.running = false;
    clearInterval(this._timer);
    this._timer = null;
    this.smoothed = 0;
    this.onLevel(0);
  }

  _sample() {
    if (!this.running || !this.analyser || !this.data) return;
    this.analyser.getFloatTimeDomainData(this.data);
    let sumSq = 0;
    for (let i = 0; i < this.data.length; i++) {
      const s = this.data[i];
      sumSq += s * s;
    }
    const rms = Math.sqrt(sumSq / this.data.length);

    // Slowly track quiet background floor when low
    if (rms < this.noiseFloor * 1.4) {
      this.noiseFloor = this.noiseFloor * 0.96 + rms * 0.04;
    }
    const floor = Math.max(0.008, this.noiseFloor * 1.25);
    const normalized = Math.max(0, Math.min(1, (rms - floor) / 0.16));

    const now = performance.now();
    const dt = Math.max(1, now - this._lastTs);
    this._lastTs = now;

    // Attack 40 ms, release 120 ms
    const tau = normalized > this.smoothed ? 40 : 120;
    const alpha = 1 - Math.exp(-dt / tau);
    this.smoothed = this.smoothed + (normalized - this.smoothed) * alpha;

    const clamped = Math.round(Math.max(0, Math.min(1, this.smoothed)) * 1000) / 1000;
    this.onLevel(clamped);
  }

  destroy() {
    this.stop();
    if (this.stream) {
      for (const track of this.stream.getTracks()) track.stop();
      this.stream = null;
    }
    if (this.ctx) {
      try { this.ctx.close(); } catch {}
      this.ctx = null;
    }
    this.analyser = null;
  }
}
