// Cinema camera director for Windlesham Study live background:
// - WIDE (key 0 / W / Space): establishing shot showing both characters, hearth fire, table & rainy window
// - OTS_I (key 1): clean medium portrait of The Interviewer by the bookshelves & rainy window
// - OTS_D (key 2): clean medium portrait of Sir Arthur Conan Doyle with pipe & warm fireplace behind
// - CU_I / CU_D: tighter portrait shots (optional)
// - Smooth 1.15s cinema curved dolly arc (easeInOutCubic), gentle slow push-in, subtle camera breathing,
//   and strictly staying inside the study room (Z <= 3.5) with 180-degree continuity!

import * as THREE from 'three';

function easeInOutCubic(t) {
  return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
}

const SHOTS = {
  WIDE: {
    // Cleanly INSIDE the study room (front wall is at Z=+3.95), generously framing both armchairs, fireplace, table & window!
    pos: new THREE.Vector3(0.0, 1.42, 2.92),
    target: new THREE.Vector3(0.0, 1.05, -0.52),
    fov: 46,
  },
  OTS_I: {
    // Button 1: Clean 3/4 portrait of The Interviewer (zero foreground obstruction, bookshelves + rainy window behind!)
    pos: new THREE.Vector3(-0.46, 1.44, 1.38),
    target: new THREE.Vector3(0.96, 1.24, -0.44),
    fov: 28,
  },
  OTS_D: {
    // Button 2: Clean 3/4 portrait of Sir Arthur Conan Doyle (pipe + tweed + glowing stone fireplace & mantel behind!)
    pos: new THREE.Vector3(0.54, 1.42, 1.38),
    target: new THREE.Vector3(-0.96, 1.22, -0.44),
    fov: 28,
  },
  CU_D: {
    // Tighter close-up on Sir Arthur Conan Doyle
    pos: new THREE.Vector3(0.28, 1.32, 1.04),
    target: new THREE.Vector3(-0.98, 1.24, -0.44),
    fov: 23,
  },
  CU_I: {
    // Tighter close-up on The Interviewer
    pos: new THREE.Vector3(-0.28, 1.30, 1.04),
    target: new THREE.Vector3(0.98, 1.22, -0.44),
    fov: 23,
  },
  DETAIL_MIC: {
    pos: new THREE.Vector3(0.32, 0.94, 0.92),
    target: new THREE.Vector3(0.0, 0.78, 0.16),
    fov: 26,
  },
  DETAIL_MAG: {
    pos: new THREE.Vector3(-0.54, 0.92, 0.88),
    target: new THREE.Vector3(-0.28, 0.60, 0.18),
    fov: 25,
  },
};

export class CameraDirector {
  constructor(camera, { onCutFade } = {}) {
    this.camera = camera;
    this.onCutFade = onCutFade || (() => {});

    this.manualOverride = false;
    this.activeShotName = 'WIDE';
    this.curPos = SHOTS.WIDE.pos.clone();
    this.curTarget = SHOTS.WIDE.target.clone();
    this.curFov = SHOTS.WIDE.fov;

    this.transitioning = false;
    this.transElapsed = 0;
    this.transDuration = 1.15;
    this.fromPos = this.curPos.clone();
    this.fromTarget = this.curTarget.clone();
    this.fromFov = this.curFov;
    this.toPos = this.curPos.clone();
    this.toTarget = this.curTarget.clone();
    this.toFov = this.curFov;
    this.arcOffset = new THREE.Vector3();

    this.isSpeaking = false;
    this.speakHoldTime = 0;
    this.time = 0;

    this._applyImmediate(this.curPos, this.curTarget, this.curFov);
  }

  getShot(name) {
    return SHOTS[name] || SHOTS.WIDE;
  }

  setManualOverride(active) {
    this.manualOverride = active;
  }

  snapToShot(name) {
    const s = this.getShot(name);
    this.activeShotName = name;
    this.transitioning = false;
    this.curPos.copy(s.pos);
    this.curTarget.copy(s.target);
    this.curFov = s.fov;
    this.speakHoldTime = 0;
    this._applyImmediate(this.curPos, this.curTarget, this.curFov);
  }

  /**
   * Smooth curved cinema dolly transition (1.15s easeInOutCubic) between any shots.
   */
  goToShot(name, { duration = 1.15 } = {}) {
    const targetShot = this.getShot(name);
    if (this.activeShotName === name && !this.transitioning) return;

    this.activeShotName = name;
    this.speakHoldTime = 0;
    this.transitioning = true;
    this.transElapsed = 0;
    this.transDuration = duration;
    this.fromPos.copy(this.curPos);
    this.fromTarget.copy(this.curTarget);
    this.fromFov = this.curFov;
    this.toPos.copy(targetShot.pos);
    this.toTarget.copy(targetShot.target);
    this.toFov = targetShot.fov;

    const dist = this.fromPos.distanceTo(this.toPos);
    this.arcOffset.set(0, 0.03, Math.min(0.32, dist * 0.16));
  }

  onSpeakerChange(role, wordCount = 15, { forceMedium = true } = {}) {
    if (!role) {
      this.isSpeaking = false;
      return;
    }
    this.isSpeaking = true;

    const useCloseUp = !forceMedium && wordCount > 25;
    if (role === 'D') {
      this.goToShot(useCloseUp ? 'CU_D' : 'OTS_D');
    } else {
      this.goToShot(useCloseUp ? 'CU_I' : 'OTS_I');
    }
  }

  update(dt, eyeTargetOverride = null) {
    const clampedDt = Math.min(0.05, dt);
    this.time += clampedDt;
    if (this.manualOverride) return;

    if (this.transitioning) {
      this.transElapsed += clampedDt;
      const rawT = Math.min(1, this.transElapsed / this.transDuration);
      const t = easeInOutCubic(rawT);

      this.curPos.lerpVectors(this.fromPos, this.toPos, t);
      this.curPos.addScaledVector(this.arcOffset, Math.sin(t * Math.PI));
      this.curTarget.lerpVectors(this.fromTarget, this.toTarget, t);
      this.curFov = THREE.MathUtils.lerp(this.fromFov, this.toFov, t);

      if (rawT >= 1) {
        this.transitioning = false;
      }
    } else {
      if (eyeTargetOverride && (this.activeShotName === 'CU_D' || this.activeShotName === 'CU_I')) {
        this.curTarget.lerp(eyeTargetOverride, Math.min(1, clampedDt * 2.2));
      }
      if (this.isSpeaking) {
        this.speakHoldTime += clampedDt;
      }
    }

    // Gentle +2.5% slow breathing push-in over 12 seconds while focused on a speaker
    const pushFactor = this.isSpeaking ? Math.min(0.025, (this.speakHoldTime / 12.0) * 0.025) : 0;
    const renderPos = this.curPos.clone().lerp(this.curTarget, pushFactor);

    // Subtle organic cinema handheld sway
    renderPos.x += Math.sin(this.time * 0.50) * 0.007 + Math.cos(this.time * 0.24) * 0.004;
    renderPos.y += Math.cos(this.time * 0.38) * 0.006;

    this._applyImmediate(renderPos, this.curTarget, this.curFov);
  }

  _applyImmediate(pos, target, fov) {
    this.camera.position.copy(pos);
    this.camera.lookAt(target);
    if (Math.abs(this.camera.fov - fov) > 0.01) {
      this.camera.fov = fov;
      this.camera.updateProjectionMatrix();
    }
  }
}
