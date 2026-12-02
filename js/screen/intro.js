// 12-second cinematic intro sequence and 8-second finale (§6):
// Intro timeline:
//   0.0 - 2.5s: 16mm projector startup audio + vintage sepia film-leader countdown ("3... 2... 1")
//   2.5 - 3.0s: Warm film-burn flash transition into color
//   3.0 - 6.5s: Exterior shot of Windlesham manor in the rain -> glides toward glowing study window + location card
//   6.5 - 9.5s: Flies through the raindrop-streaked glass into the warm study, past bookshelves to WIDE
//   9.5 - 12.0s: Both characters turn toward camera & nod; golden name tags appear for 2s then vanish!
//
// Finale timeline (~8s):
//   Slowly dollies back from WIDE toward window; characters turn warmly toward each other;
//   Doyle puffs his pipe (wispy smoke); solo violin farewell; fade to black -> vintage THE END frame!

import * as THREE from 'three';
import { CONFIG } from '../config.js';

function easeInOutQuad(t) {
  return t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
}

export class IntroOutroController {
  constructor(studyScene, audio) {
    this.study = studyScene;
    this.audio = audio;

    this.leaderCanvas = document.getElementById('film-leader');
    this.leaderCtx = this.leaderCanvas?.getContext('2d') || null;
    this.flashEl = document.getElementById('film-flash');
    this.locationCardEl = document.getElementById('location-card');
    this.nameCardsEl = document.getElementById('name-cards');
    this.cutFadeEl = document.getElementById('cut-fade');

    if (this.locationCardEl) {
      this.locationCardEl.textContent = CONFIG.title.locationCard;
    }

    // Smooth CatmullRom camera flight path: exterior rainy manor -> through study window -> WIDE!
    this.introPosCurve = new THREE.CatmullRomCurve3([
      new THREE.Vector3(10.4, 2.35, 0.95),  // t=0.0 (3.0s): wide rainy exterior of Windlesham manor
      new THREE.Vector3(6.6,  2.05, 0.45),  // t=0.33 (5.2s): approaching glowing warm window
      new THREE.Vector3(3.15, 1.88, -0.15), // t=0.58 (6.8s): passing RIGHT THROUGH the raindrop windowpane!
      new THREE.Vector3(1.55, 1.66, 0.72),  // t=0.78 (8.1s): gliding inside past bookshelves & velvet drapes
      new THREE.Vector3(0.0,  1.42, 2.92),  // t=1.00 (9.5s): settling squarely into WIDE inside the room!
    ]);

    this.introLookCurve = new THREE.CatmullRomCurve3([
      new THREE.Vector3(3.10, 2.00, -0.15), // looking at warm Windlesham study window
      new THREE.Vector3(2.40, 1.82, -0.25),
      new THREE.Vector3(0.20, 1.38, -0.95), // sweeping toward hearth & bookshelves
      new THREE.Vector3(0.0,  1.16, -0.78),
      new THREE.Vector3(0.0,  1.05, -0.52), // exact WIDE look target
    ]);
  }

  triggerCutFade(durationSec = 0.25, onMidpoint = () => {}) {
    if (!this.cutFadeEl) {
      onMidpoint();
      return;
    }
    const halfMs = Math.round(durationSec * 500);
    this.cutFadeEl.style.transition = `opacity ${halfMs}ms ease`;
    this.cutFadeEl.classList.add('is-dark');
    setTimeout(() => {
      onMidpoint();
      this.cutFadeEl.classList.remove('is-dark');
    }, halfMs);
  }

  playIntro(onComplete) {
    const camDir = this.study.cameraDirector;
    const cam = this.study.camera;
    camDir.setManualOverride(true);

    this.audio.startAmbience();
    this.audio.playProjector();

    if (this.leaderCanvas) {
      this.leaderCanvas.width = Math.min(1280, window.innerWidth);
      this.leaderCanvas.height = Math.min(720, window.innerHeight);
      this.leaderCanvas.classList.add('is-active');
    }

    let elapsed = 0;
    let flashed = false;
    let nodded = false;
    let namesShown = false;

    // Position camera at exterior start immediately behind the countdown canvas
    cam.position.copy(this.introPosCurve.getPoint(0));
    cam.fov = 44;
    cam.updateProjectionMatrix();
    cam.lookAt(this.introLookCurve.getPoint(0));

    this.study.setCustomUpdate((dt) => {
      elapsed += dt;

      // 0.0 - 2.5s: Vintage sepia film-leader countdown "3 ... 2 ... 1"
      if (elapsed < 2.5) {
        this._drawFilmLeader(elapsed);
        return;
      }

      // 2.5 - 3.0s: Film-burn flash transition into full-color 3D exterior!
      if (!flashed) {
        flashed = true;
        this.leaderCanvas?.classList.remove('is-active');
        this.flashEl?.classList.add('is-flashing');
        setTimeout(() => this.flashEl?.classList.remove('is-flashing'), 520);
      }

      // 3.0 - 9.5s: Exterior manor flight -> through rainy window -> inside study to WIDE
      if (elapsed <= 9.5) {
        const u = Math.max(0, Math.min(1, (elapsed - 2.8) / 6.7));
        const eased = easeInOutQuad(u);
        const pos = this.introPosCurve.getPoint(eased);
        const look = this.introLookCurve.getPoint(eased);
        cam.position.copy(pos);
        cam.lookAt(look);
        cam.fov = THREE.MathUtils.lerp(44, 46, eased);
        cam.updateProjectionMatrix();

        // Show Windlesham location card during 3.2 - 6.3s exterior glide
        if (this.locationCardEl) {
          this.locationCardEl.classList.toggle('is-visible', elapsed >= 3.2 && elapsed <= 6.3);
        }
        return;
      }

      // 9.5 - 12.0s: WIDE settle + both characters look into camera & nod + 2s name tags!
      this.locationCardEl?.classList.remove('is-visible');
      camDir.snapToShot('WIDE');

      if (!nodded) {
        nodded = true;
        this.study.actors.D?.setGazeMode('camera');
        this.study.actors.I?.setGazeMode('camera');
        setTimeout(() => {
          this.study.actors.D?.triggerOneShot('nod', 0.35);
          this.study.actors.I?.triggerOneShot('nod', 0.35);
        }, 250);
      }

      if (!namesShown && elapsed >= 9.7) {
        namesShown = true;
        this.nameCardsEl?.classList.add('is-visible');
      }

      if (elapsed >= 11.8) {
        this.nameCardsEl?.classList.remove('is-visible');
      }

      if (elapsed >= 12.0) {
        this.study.actors.D?.setGazeMode('partner');
        this.study.actors.I?.setGazeMode('partner');
        this.study.setCustomUpdate(null);
        camDir.setManualOverride(false);
        camDir.snapToShot('WIDE');
        if (onComplete) onComplete();
      }
    });
  }

  playOutro(onComplete) {
    const camDir = this.study.cameraDirector;
    const cam = this.study.camera;
    camDir.setManualOverride(true);

    // Characters look warmly toward each other; Doyle puffs his pipe!
    this.study.actors.D?.setSpeaking(false);
    this.study.actors.I?.setSpeaking(false);
    this.study.actors.D?.setGazeMode('partner');
    this.study.actors.I?.setGazeMode('partner');
    this.study.setPipeSmoke(true);
    this.audio.playOutroViolin();

    const startPos = cam.position.clone();
    const startTarget = camDir.curTarget.clone();
    const startFov = cam.fov;

    // Pull back slowly from current view through WIDE cleanly inside the room toward window & hearth glow!
    const midPos = new THREE.Vector3(0.22, 1.48, 2.65);
    const endPos = new THREE.Vector3(1.35, 1.66, 3.28);
    const endTarget = new THREE.Vector3(-0.15, 1.02, -0.90);
    const outCurve = new THREE.CatmullRomCurve3([startPos, midPos, endPos]);

    let elapsed = 0;
    const totalDur = 7.6;

    this.study.setCustomUpdate((dt) => {
      elapsed += dt;
      const t = Math.min(1, elapsed / totalDur);
      const e = easeInOutQuad(t);
      cam.position.copy(outCurve.getPoint(e));
      const curTgt = startTarget.clone().lerp(endTarget, e);
      cam.lookAt(curTgt);
      cam.fov = THREE.MathUtils.lerp(startFov, 42, e);
      cam.updateProjectionMatrix();

      // Begin soft cinema fade to black at 5.2s
      if (elapsed >= 5.2 && this.cutFadeEl) {
        this.cutFadeEl.style.transition = 'opacity 2.2s ease';
        this.cutFadeEl.classList.add('is-dark');
      }

      if (elapsed >= totalDur) {
        this.study.setCustomUpdate(null);
        if (onComplete) onComplete();
      }
    });
  }

  _drawFilmLeader(elapsed) {
    const ctx = this.leaderCtx;
    if (!ctx) return;
    const w = this.leaderCanvas.width;
    const h = this.leaderCanvas.height;
    const cx = w * 0.5;
    const cy = h * 0.5;
    const r = Math.min(w, h) * 0.34;

    // Sepia projector flicker background
    const flick = 0.88 + Math.random() * 0.16;
    ctx.fillStyle = `rgb(${Math.round(52 * flick)}, ${Math.round(41 * flick)}, ${Math.round(28 * flick)})`;
    ctx.fillRect(0, 0, w, h);

    // Subtle radial vignette
    const grad = ctx.createRadialGradient(cx, cy, r * 0.25, cx, cy, Math.max(w, h) * 0.65);
    grad.addColorStop(0, 'rgba(210, 178, 128, 0.22)');
    grad.addColorStop(1, 'rgba(12, 9, 6, 0.85)');
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, w, h);

    // Determine countdown numeral ("3", "2", "1") across 2.5 seconds
    const stepDur = 2.5 / 3.0;
    const idx = Math.min(2, Math.floor(elapsed / stepDur));
    const num = String(3 - idx);
    const localT = (elapsed - idx * stepDur) / stepDur;

    // Sweeping academy radar sector
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(cx, cy);
    ctx.arc(cx, cy, r * 1.15, -Math.PI / 2, -Math.PI / 2 + localT * Math.PI * 2);
    ctx.closePath();
    ctx.fillStyle = 'rgba(22, 16, 10, 0.36)';
    ctx.fill();
    ctx.restore();

    // Concentric target rings & crosshairs
    ctx.strokeStyle = 'rgba(232, 206, 158, 0.72)';
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.arc(cx, cy, r, 0, Math.PI * 2);
    ctx.stroke();

    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.arc(cx, cy, r * 0.82, 0, Math.PI * 2);
    ctx.stroke();

    ctx.beginPath();
    ctx.moveTo(cx - r * 1.35, cy);
    ctx.lineTo(cx + r * 1.35, cy);
    ctx.moveTo(cx, cy - r * 1.35);
    ctx.lineTo(cx, cy + r * 1.35);
    ctx.stroke();

    // Sweeping hand line
    const handAng = -Math.PI / 2 + localT * Math.PI * 2;
    ctx.strokeStyle = 'rgba(245, 224, 180, 0.9)';
    ctx.lineWidth = 2.5;
    ctx.beginPath();
    ctx.moveTo(cx, cy);
    ctx.lineTo(cx + Math.cos(handAng) * r * 1.15, cy + Math.sin(handAng) * r * 1.15);
    ctx.stroke();

    // Big serif countdown numeral with subtle gate weave jitter
    const jx = (Math.random() - 0.5) * 3;
    const jy = (Math.random() - 0.5) * 3;
    ctx.fillStyle = 'rgba(244, 224, 184, 0.92)';
    ctx.font = `600 ${Math.round(r * 1.05)}px Cinzel, Georgia, serif`;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(num, cx + jx, cy + jy + 4);

    // Vintage vertical scratches & film dust specks
    ctx.strokeStyle = 'rgba(240, 220, 180, 0.22)';
    ctx.lineWidth = 1;
    for (let i = 0; i < 4; i++) {
      const sx = Math.random() * w;
      ctx.beginPath();
      ctx.moveTo(sx, 0);
      ctx.lineTo(sx + (Math.random() - 0.5) * 4, h);
      ctx.stroke();
    }
    ctx.fillStyle = 'rgba(18, 12, 8, 0.45)';
    for (let i = 0; i < 18; i++) {
      ctx.fillRect(Math.random() * w, Math.random() * h, 2 + Math.random() * 4, 1 + Math.random() * 2);
    }
  }
}
