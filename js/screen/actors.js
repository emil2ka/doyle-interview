// Character animation & procedural life engine for Sir Arthur Conan Doyle & The Interviewer.
// Combines Blender NLA clips (AnimationMixer with 0.45s crossfades) with drift-free procedural:
// - random blinking (2-6s, 120ms, occasional double blink)
// - smooth head & eye gaze tracking (facing partner cleanly, or camera during intro reveal!)
// - calm organic conversational lip/jaw cadence when active as a live presentation backdrop
//   (plus optional volume / text viseme lip-sync if mic or script subtitles are triggered)
// - subtle 0.25 Hz chest breathing

import * as THREE from 'three';

const TALK_CLIPS = ['idle_talk_1', 'idle_talk_2', 'idle_talk_3'];

function wordToVisemes(word) {
  const clean = (word || '').toLowerCase().replace(/[^a-z]/g, '');
  if (!clean) return [];
  const visemes = [];
  for (let i = 0; i < clean.length; i++) {
    const ch = clean[i];
    if ('mbp'.includes(ch)) {
      visemes.push({ jaw: 0.05, wide: 0.0, round: 0.0, close: 0.85, dur: 0.075 });
    } else if ('ou'.includes(ch)) {
      visemes.push({ jaw: 0.48, wide: 0.0, round: 0.72, close: 0.0, dur: 0.095 });
    } else if ('aei'.includes(ch)) {
      visemes.push({ jaw: 0.56, wide: 0.56, round: 0.0, close: 0.0, dur: 0.095 });
    }
  }
  if (!visemes.length) {
    visemes.push({ jaw: 0.42, wide: 0.30, round: 0.0, close: 0.0, dur: 0.09 });
  }
  return visemes.slice(0, 7);
}

export class ActorController {
  constructor(role, gltf, { position, rotationY, partnerWorldPos, cameraWorldPos }) {
    this.role = role; // 'D' | 'I'
    this.root = gltf.scene;
    this.root.position.copy(position);
    this.root.rotation.y = rotationY;
    this.partnerWorldPos = partnerWorldPos.clone();
    this.defaultCameraPos = cameraWorldPos.clone();

    this.morphMeshes = [];
    this.bones = {};

    this.root.traverse((obj) => {
      if (obj.isMesh) {
        obj.castShadow = true;
        obj.receiveShadow = true;
        if (obj.morphTargetDictionary && obj.morphTargetInfluences) {
          this.morphMeshes.push(obj);
        }
        const mats = Array.isArray(obj.material) ? obj.material : [obj.material];
        for (const m of mats) {
          if (!m) continue;
          if (m.name.includes('Mustache') || m.name.includes('Hair_GLTF') || m.name.includes('HairCards') || m.name.includes('Brow')) {
            m.transparent = true;
            m.alphaTest = 0.28;
            m.depthWrite = true;
            m.side = THREE.DoubleSide;
          }
        }
      }
      if (obj.isBone) {
        this.bones[obj.name] = obj;
      }
    });

    // AnimationMixer + named Actions from Blender NLA tracks
    this.mixer = new THREE.AnimationMixer(this.root);
    this.actions = {};
    this.animatedBoneNames = new Set();
    for (const clip of gltf.animations || []) {
      for (const tr of clip.tracks || []) {
        const dotIdx = tr.name.indexOf('.');
        if (dotIdx > 0) this.animatedBoneNames.add(tr.name.slice(0, dotIdx));
      }
      const act = this.mixer.clipAction(clip);
      if (clip.name === 'nod' || clip.name === 'laugh' || clip.name === 'lean_forward') {
        act.setLoop(THREE.LoopOnce, 1);
        act.clampWhenFinished = false;
      } else {
        act.setLoop(THREE.LoopRepeat, Infinity);
      }
      this.actions[clip.name] = act;
    }

    this.currentAction = null;
    this.currentClipName = null;
    this.oneShotTimer = 0;

    // Evaluate frame 0 of idle_listen immediately so seated base quaternions are captured accurately!
    this.playClip('idle_listen', 0.0);
    this.mixer.update(0.0);

    // Store exact seated base pose quaternions for gaze bones so procedural gaze NEVER drifts/accumulates!
    this.baseQuats = {};
    this._appliedGaze = {};
    for (const bn of ['head', 'neck01', 'eye.L', 'eye.R']) {
      if (this.bones[bn]) {
        this.baseQuats[bn] = this.bones[bn].quaternion.clone();
        this._appliedGaze[bn] = new THREE.Quaternion();
      }
    }

    // State
    this.isSpeaking = false;
    this.voiceLevel = 0;
    this.lastLevelTs = 0;
    this.visemeQueue = [];
    this.visemeElapsed = 0;
    this.lastSpokenWordCount = 0;

    this.morphState = {
      jawOpen: 0,
      mouthWide: 0,
      mouthRound: 0,
      mouthClose: 0,
      blinkL: 0,
      blinkR: 0,
      smile: role === 'D' ? 0.16 : 0.12,
      browUp: 0,
    };

    // Blink scheduler (2-6s random, 120ms duration, occasional double blink)
    this.blinkTimer = 1.5 + Math.random() * 3.0;
    this.blinkPhase = 0;
    this.blinking = false;
    this.pendingDoubleBlink = false;

    // Gaze & procedural head offset
    this.gazeMode = 'partner'; // 'partner' | 'camera'
    this.headYaw = 0;
    this.headPitch = 0;
    this.glanceTimer = 3.0 + Math.random() * 3.0;
    this.glanceOffsetYaw = 0;
    this.glanceOffsetPitch = 0;

    this.nodTimer = 4.2 + Math.random() * 4.0;
    this.talkSwapTimer = 3.8;
    this.time = Math.random() * 10.0;

    this._tmpEuler = new THREE.Euler(0, 0, 0, 'YXZ');
    this._tmpQuat = new THREE.Quaternion();
    this._invQuat = new THREE.Quaternion();
  }

  getEyeWorldPosition(out = new THREE.Vector3()) {
    this.root.updateMatrixWorld(true);
    const l = this.bones['eye.L'];
    const r = this.bones['eye.R'];
    if (l && r) {
      const pl = new THREE.Vector3();
      const pr = new THREE.Vector3();
      l.getWorldPosition(pl);
      r.getWorldPosition(pr);
      return out.copy(pl).add(pr).multiplyScalar(0.5);
    }
    const h = this.bones['head'];
    if (h) {
      h.getWorldPosition(out);
      out.y += 0.06;
      return out;
    }
    return out.copy(this.root.position).add(new THREE.Vector3(0, 1.24, 0));
  }

  playClip(name, fadeSec = 0.45) {
    const next = this.actions[name];
    if (!next || this.currentClipName === name) return;
    next.reset();
    next.enabled = true;
    next.setEffectiveTimeScale(1);
    next.setEffectiveWeight(1);
    next.play();
    if (this.currentAction) {
      this.currentAction.crossFadeTo(next, fadeSec, true);
    }
    this.currentAction = next;
    this.currentClipName = name;
  }

  triggerOneShot(name, fadeSec = 0.35) {
    const act = this.actions[name];
    if (!act) return;
    this.playClip(name, fadeSec);
    this.oneShotTimer = Math.max(0.6, (act.getClip().duration || 1.5) - 0.3);
  }

  setSpeaking(speaking, lineNumber = 0) {
    if (this.isSpeaking === speaking) return;
    this.isSpeaking = speaking;
    if (speaking) {
      this.lastSpokenWordCount = 0;
      if (this.role === 'D' && lineNumber === 10 && this.actions['laugh']) {
        this.triggerOneShot('laugh', 0.35);
      } else if (this.role === 'D' && lineNumber === 24 && this.actions['lean_forward']) {
        this.triggerOneShot('lean_forward', 0.4);
      } else {
        const pick = TALK_CLIPS[Math.floor(Math.random() * TALK_CLIPS.length)];
        this.playClip(pick, 0.45);
      }
      this.talkSwapTimer = 3.8 + Math.random() * 2.5;
    } else {
      this.voiceLevel = 0;
      this.visemeQueue.length = 0;
      this.playClip('idle_listen', 0.5);
    }
  }

  setVoiceLevel(v) {
    this.voiceLevel = Math.max(0, Math.min(1, v));
    if (this.voiceLevel > 0.01) {
      this.lastLevelTs = performance.now();
    }
  }

  pushSpokenWord(word) {
    const items = wordToVisemes(word);
    for (const it of items) {
      if (this.visemeQueue.length < 16) {
        this.visemeQueue.push(it);
      }
    }
  }

  onTextUpdate(text) {
    const words = (text || '').trim().split(/\s+/).filter(Boolean);
    if (words.length > this.lastSpokenWordCount) {
      const added = words.slice(this.lastSpokenWordCount);
      for (const w of added) {
        this.pushSpokenWord(w);
      }
      this.lastSpokenWordCount = words.length;
    } else if (words.length < this.lastSpokenWordCount) {
      this.lastSpokenWordCount = words.length;
    }
  }

  setGazeMode(mode) {
    this.gazeMode = mode;
  }

  update(dt, partnerSpeaking = false, activeCamPos = null) {
    const clampedDt = Math.min(0.05, dt);
    this.time += clampedDt;

    // 0. Undo previous frame's additive gaze quaternion BEFORE mixer.update()
    //    so un-keyframed / glTF-optimized bones (like neck01, eye.L, eye.R) NEVER drift or spin!
    for (const bn of ['head', 'neck01', 'eye.L', 'eye.R']) {
      const bone = this.bones[bn];
      const prev = this._appliedGaze[bn];
      if (bone && prev) {
        this._invQuat.copy(prev).invert();
        bone.quaternion.multiply(this._invQuat);
        prev.identity();
      }
    }

    // 1. Update NLA AnimationMixer
    this.mixer.update(clampedDt);

    // Return from one-shot clips (nod, laugh, lean_forward) smoothly
    if (this.oneShotTimer > 0) {
      this.oneShotTimer -= clampedDt;
      if (this.oneShotTimer <= 0) {
        if (this.isSpeaking) {
          const pick = TALK_CLIPS[Math.floor(Math.random() * TALK_CLIPS.length)];
          this.playClip(pick, 0.45);
        } else {
          this.playClip('idle_listen', 0.5);
        }
      }
    }

    // Cycle conversational gestures gently while active
    if (this.isSpeaking && this.oneShotTimer <= 0) {
      this.talkSwapTimer -= clampedDt;
      if (this.talkSwapTimer <= 0) {
        const others = TALK_CLIPS.filter((c) => c !== this.currentClipName);
        const pick = others[Math.floor(Math.random() * others.length)] || TALK_CLIPS[0];
        this.playClip(pick, 0.5);
        this.talkSwapTimer = 3.8 + Math.random() * 2.6;
      }
    }

    // Occasional attentive listening nod while partner is focused
    if (!this.isSpeaking && partnerSpeaking && this.oneShotTimer <= 0 && this.gazeMode === 'partner') {
      this.nodTimer -= clampedDt;
      if (this.nodTimer <= 0) {
        this.triggerOneShot('nod', 0.35);
        this.nodTimer = 5.5 + Math.random() * 5.0;
      }
    }

    // 2. Subtle chest breathing (0.25 Hz)
    const chestBone = this.bones['spine02'];
    if (chestBone) {
      const breath = 1.0 + 0.011 * Math.sin(this.time * Math.PI * 0.5);
      chestBone.scale.set(breath, 1.0, breath);
    }

    // 3. Procedural Blinking
    this._updateBlink(clampedDt);

    // 4. Calm background conversational mouth movement (or live voice/visemes if provided)
    this._updateLipSync(clampedDt);

    // 5. Warm smile & expressive brows
    const laughBoost = this.currentClipName === 'laugh' ? 0.68 : 0.0;
    const baseSmile = (this.role === 'D' ? 0.18 : 0.14) + (this.isSpeaking ? 0.06 : 0.0) + laughBoost;
    const targetBrow = this.isSpeaking
      ? (0.12 + 0.14 * Math.max(0, Math.sin(this.time * 1.9)))
      : (partnerSpeaking ? 0.08 : 0.02);

    this.morphState.smile += (baseSmile - this.morphState.smile) * Math.min(1, clampedDt * 5);
    this.morphState.browUp += (targetBrow - this.morphState.browUp) * Math.min(1, clampedDt * 4.5);

    this._applyMorphs();

    // 6. Drift-free Procedural Head & Eye Gaze (strictly bounded!)
    this._updateGaze(clampedDt, activeCamPos || this.defaultCameraPos);
  }

  _updateBlink(dt) {
    if (!this.blinking) {
      this.blinkTimer -= dt;
      if (this.blinkTimer <= 0) {
        this.blinking = true;
        this.blinkPhase = 0;
        this.pendingDoubleBlink = Math.random() < 0.22;
      }
      this.morphState.blinkL = 0;
      this.morphState.blinkR = 0;
    } else {
      this.blinkPhase += dt / 0.12;
      if (this.blinkPhase >= 1.0) {
        this.blinking = false;
        this.morphState.blinkL = 0;
        this.morphState.blinkR = 0;
        if (this.pendingDoubleBlink) {
          this.pendingDoubleBlink = false;
          this.blinkTimer = 0.14;
        } else {
          this.blinkTimer = 2.2 + Math.random() * 3.8;
        }
      } else {
        const w = Math.sin(this.blinkPhase * Math.PI);
        this.morphState.blinkL = w;
        this.morphState.blinkR = w;
      }
    }
  }

  _updateLipSync(dt) {
    const now = performance.now();
    const hasFreshVolume = (now - this.lastLevelTs) < 420 && this.voiceLevel > 0.015;

    let tgtJaw = 0;
    let tgtWide = 0;
    let tgtRound = 0;
    let tgtClose = 0;

    if (hasFreshVolume) {
      const shimmer = 0.84 + 0.18 * Math.sin(this.time * 58.0) + 0.10 * Math.cos(this.time * 43.0);
      tgtJaw = Math.min(0.85, this.voiceLevel * 0.78 * shimmer);
      if (this.voiceLevel < 0.12) {
        tgtClose = 0.50;
      } else {
        const vowelWave = Math.sin(this.time * 9.0);
        tgtWide = Math.max(0, vowelWave) * this.voiceLevel * 0.38;
        tgtRound = Math.max(0, -vowelWave) * this.voiceLevel * 0.42;
      }
    } else if (this.visemeQueue.length > 0) {
      const cur = this.visemeQueue[0];
      this.visemeElapsed += dt;
      const pulse = Math.sin(Math.min(1, this.visemeElapsed / cur.dur) * Math.PI);
      tgtJaw = cur.jaw * pulse;
      tgtWide = cur.wide * pulse;
      tgtRound = cur.round * pulse;
      tgtClose = cur.close * pulse;
      if (this.visemeElapsed >= cur.dur) {
        this.visemeElapsed = 0;
        this.visemeQueue.shift();
      }
    } else if (this.isSpeaking) {
      // Calm, natural ambient conversational cadence for background presentation mode:
      // gentle phrases with natural brief pauses so the character looks genuinely in conversation
      // without distracting from the live speakers in the room!
      const phraseEnv = Math.max(0, Math.sin(this.time * 1.15) * 0.65 + 0.45);
      const syl = 0.5 + 0.5 * Math.sin(this.time * 11.5) * Math.cos(this.time * 4.3);
      tgtJaw = phraseEnv * (0.10 + 0.28 * syl);
      tgtWide = phraseEnv * Math.max(0, Math.sin(this.time * 5.2)) * 0.22;
      tgtRound = phraseEnv * Math.max(0, -Math.sin(this.time * 5.2)) * 0.24;
    }

    const alpha = 1 - Math.pow(1 - 0.30, dt * 60);
    this.morphState.jawOpen += (tgtJaw - this.morphState.jawOpen) * alpha;
    this.morphState.mouthWide += (tgtWide - this.morphState.mouthWide) * alpha;
    this.morphState.mouthRound += (tgtRound - this.morphState.mouthRound) * alpha;
    this.morphState.mouthClose += (tgtClose - this.morphState.mouthClose) * alpha;
  }

  _applyMorphs() {
    for (const mesh of this.morphMeshes) {
      const dict = mesh.morphTargetDictionary;
      const infl = mesh.morphTargetInfluences;
      for (const [key, val] of Object.entries(this.morphState)) {
        const idx = dict[key];
        if (idx !== undefined) {
          infl[idx] = val;
        }
      }
    }
  }

  _applyBoneGaze(boneName, yaw, pitch) {
    const bone = this.bones[boneName];
    const store = this._appliedGaze[boneName];
    if (!bone || !store) return;
    this._tmpEuler.set(pitch, yaw, 0, 'YXZ');
    this._tmpQuat.setFromEuler(this._tmpEuler);
    bone.quaternion.multiply(this._tmpQuat);
    store.copy(this._tmpQuat);
  }

  _updateGaze(dt) {
    // Occasional gentle thoughtful aside glance while speaking
    if (this.isSpeaking && this.gazeMode === 'partner') {
      this.glanceTimer -= dt;
      if (this.glanceTimer <= 0) {
        if (Math.abs(this.glanceOffsetYaw) > 0.01) {
          this.glanceOffsetYaw = 0;
          this.glanceOffsetPitch = 0;
          this.glanceTimer = 3.2 + Math.random() * 2.8;
        } else {
          this.glanceOffsetYaw = (Math.random() < 0.5 ? -1 : 1) * (0.08 + Math.random() * 0.08);
          this.glanceOffsetPitch = 0.02 + Math.random() * 0.03;
          this.glanceTimer = 1.0 + Math.random() * 0.8;
        }
      }
    } else {
      this.glanceOffsetYaw = 0;
      this.glanceOffsetPitch = 0;
    }

    // Exact glTF +Y up right-hand rule geometry:
    // - Doyle sits on LEFT (-X), chair rotated +36 deg -> Interviewer is to Doyle's LEFT -> POSITIVE (+Y) yaw!
    // - Interviewer sits on RIGHT (+X), chair rotated -36 deg -> Doyle is to Interviewer's RIGHT -> NEGATIVE (-Y) yaw!
    const partnerDirSign = this.role === 'D' ? 1 : -1;
    let tgtYaw = 0;
    let tgtPitch = 0;

    if (this.gazeMode === 'camera') {
      // Turn warmly toward the WIDE audience camera during intro reveal
      tgtYaw = -partnerDirSign * 0.24;
      tgtPitch = -0.02;
    } else {
      // Natural relaxed 3/4 conversational look toward partner across the hearth/table
      tgtYaw = partnerDirSign * 0.38 + this.glanceOffsetYaw;
      tgtPitch = -0.02 + this.glanceOffsetPitch;
    }

    const gAlpha = 1 - Math.exp(-dt * 3.8);
    this.headYaw += (tgtYaw - this.headYaw) * gAlpha;
    this.headPitch += (tgtPitch - this.headPitch) * gAlpha;

    // Split naturally across neck, head, and eyes — 100% drift-free!
    this._applyBoneGaze('neck01', this.headYaw * 0.30, this.headPitch * 0.25);
    this._applyBoneGaze('head',   this.headYaw * 0.65, this.headPitch * 0.65);
    this._applyBoneGaze('eye.L',  this.headYaw * 0.18, this.headPitch * 0.18);
    this._applyBoneGaze('eye.R',  this.headYaw * 0.18, this.headPitch * 0.18);
  }
}
