// Atmospheric audio manager (fireplace/rain/clock ambience, intro projector, finale violin).
// Voices are NEVER synthesized — live students speak into phones.

import { CONFIG } from '../config.js';

export class AudioController {
  constructor() {
    this.muted = false;
    this.ambience = new Audio('./assets/audio/ambience.mp3');
    this.ambience.loop = true;
    this.ambience.volume = CONFIG.ambientVolume;

    this.projector = new Audio('./assets/audio/projector.mp3');
    this.projector.volume = 0.42;

    this.outroViolin = new Audio('./assets/audio/outro_violin.mp3');
    this.outroViolin.volume = 0.36;

    this._started = false;

    // Unlock subtle hearth ambience on first user gesture (click / keydown) on start screen
    const unlock = () => {
      if (!this._started && !this.muted) {
        this.startAmbience();
      }
      window.removeEventListener('pointerdown', unlock);
      window.removeEventListener('keydown', unlock);
    };
    window.addEventListener('pointerdown', unlock);
    window.addEventListener('keydown', unlock);
  }

  startAmbience() {
    this._started = true;
    if (this.muted) return;
    this.ambience.volume = CONFIG.ambientVolume;
    this.ambience.play().catch(() => {});
  }

  playProjector() {
    if (this.muted) return;
    this.projector.currentTime = 0;
    this.projector.play().catch(() => {});
  }

  playOutroViolin() {
    if (this.muted) return;
    this.outroViolin.currentTime = 0;
    this.outroViolin.play().catch(() => {});
  }

  setMuted(muted) {
    this.muted = Boolean(muted);
    this.ambience.muted = this.muted;
    this.projector.muted = this.muted;
    this.outroViolin.muted = this.muted;
    if (!this.muted && this._started) {
      this.ambience.play().catch(() => {});
    }
  }
}
