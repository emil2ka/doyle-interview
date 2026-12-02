// Main controller for the projector screen (index.html).
// Stage 1-2: title overlay, QR & room code, PeerJS + MQTT networking, live subtitles,
// keyboard fallback, and hooks ready for the 3D scene/actors/cameras/intro modules.

import { CONFIG, ROLES } from '../config.js';
import { SCRIPT, getLineByNumber } from '../script.js';
import { ScreenHost, generateRoomCode } from '../net.js';
import { SubtitleController } from './subs.js';

class ScreenApp {
  constructor() {
    this.sceneState = 'title'; // 'title' | 'intro' | 'interview' | 'end'
    this.currentLine = 1;
    this.activeSpeaker = null; // 'I' | 'D' | null
    this.voiceLevel = 0;
    this.quality = CONFIG.defaultQuality;
    this.muted = false;
    this.qrManuallyHidden = false;
    this.connectedRoles = [];

    // Allow deterministic room code via URL (?room=1234) for testing
    const params = new URLSearchParams(window.location.search);
    const paramRoom = (params.get('room') || '').replace(/\D/g, '').slice(0, 4);
    this.roomCode = paramRoom.length === 4 ? paramRoom : generateRoomCode();

    // DOM elements
    this.titleScreenEl = document.getElementById('title-screen');
    this.endScreenEl = document.getElementById('end-screen');
    this.endCreditsEl = document.getElementById('end-credits');
    this.qrPanelEl = document.getElementById('qr-panel');
    this.qrCanvasEl = document.getElementById('qr-box');
    this.roomCodeEl = document.getElementById('room-code');
    this.rolePillI = document.getElementById('role-pill-I');
    this.rolePillD = document.getElementById('role-pill-D');
    this.beginPromptEl = document.getElementById('begin-prompt');
    this.stageStatusEl = document.getElementById('stage-placeholder');
    this.stageSpeakerEl = document.getElementById('stage-speaker');
    this.stageMeterBar = document.getElementById('stage-meter-bar');
    this.toastEl = document.getElementById('screen-toast');

    this.subs = new SubtitleController(document.getElementById('subtitles'));

    // Placeholder hooks for Stage 4-7 3D modules
    this.stage3D = null;

    this._initUI();
    this._initNetwork();
    this._initKeyboard();
  }

  _initUI() {
    document.getElementById('title-overline').textContent = CONFIG.title.overline;
    document.getElementById('title-main').textContent = CONFIG.title.main;
    document.getElementById('title-sub').textContent = CONFIG.title.subtitle;
    this.endCreditsEl.textContent = CONFIG.credits.students;
    this.roomCodeEl.textContent = this.roomCode;

    this._renderQR();

    this.beginPromptEl.addEventListener('click', () => {
      if (this.sceneState === 'title') this.beginInterview();
    });
  }

  _renderQR() {
    const remoteUrl = new URL('remote.html', window.location.href);
    remoteUrl.searchParams.set('room', this.roomCode);
    const urlStr = remoteUrl.toString();

    if (typeof window.qrcode === 'function') {
      try {
        const qr = window.qrcode(0, 'M');
        qr.addData(urlStr);
        qr.make();
        this.qrCanvasEl.innerHTML = qr.createSvgTag({ cellSize: 5, margin: 2, scalable: true });
        this.qrCanvasEl.title = urlStr;
        return;
      } catch {}
    }

    // Fallback text link if offline / QR library unavailable
    this.qrCanvasEl.innerHTML = `<div class="qr-fallback">remote.html?room=${this.roomCode}</div>`;
  }

  _initNetwork() {
    this.host = new ScreenHost(this.roomCode, {
      onMessage: (msg) => this._onRemoteMessage(msg),
      onClientsChange: (roles) => this._onClientsChange(roles),
      onStatus: () => {},
    });
    this.host.start();
  }

  _onClientsChange(roles) {
    this.connectedRoles = roles;
    const hasI = roles.includes('I');
    const hasD = roles.includes('D');
    this.rolePillI.classList.toggle('is-connected', hasI);
    this.rolePillD.classList.toggle('is-connected', hasD);

    // Hide QR automatically once both phones are connected (spec §1 & §6)
    if (hasI && hasD) {
      this.qrPanelEl.classList.add('is-hidden');
    } else if (!this.qrManuallyHidden) {
      this.qrPanelEl.classList.remove('is-hidden');
    }

    this._broadcastState();
  }

  _broadcastState() {
    if (!this.host) return;
    this.host.broadcast({
      t: 'state',
      scene: this.sceneState,
      line: this.currentLine,
      speaker: this.activeSpeaker,
      connectedRoles: this.connectedRoles,
    });
  }

  _onRemoteMessage(msg) {
    switch (msg.t) {
      case 'hello':
        this._broadcastState();
        break;

      case 'start':
        if (this.sceneState === 'title') {
          this.beginInterview();
        }
        break;

      case 'talk': {
        if (this.sceneState === 'title') {
          this.enterInterview();
        }
        const role = msg.role === 'D' ? 'D' : 'I';
        if (msg.on) {
          this.subs.stopTyping();
          this.setSpeaker(role);
        } else if (this.activeSpeaker === role) {
          this.setVoiceLevel(role, 0);
          this.activeSpeaker = null;
          this._updateStagePlaceholder();
          this._broadcastState();
        }
        break;
      }

      case 'text': {
        if (this.sceneState === 'title') {
          this.enterInterview();
        }
        const role = msg.role === 'D' ? 'D' : 'I';
        if (typeof msg.line === 'number' && msg.line >= 1 && msg.line <= SCRIPT.length) {
          this.currentLine = msg.line;
        }
        this.subs.update(role, msg.text || '', { final: Boolean(msg.final) });
        if (this.stage3D?.onText) {
          this.stage3D.onText(role, msg.text || '', Boolean(msg.final), this.currentLine);
        }
        this._broadcastState();
        break;
      }

      case 'lvl': {
        const role = msg.role === 'D' ? 'D' : 'I';
        const v = Math.max(0, Math.min(1, Number(msg.v) || 0));
        this.setVoiceLevel(role, v);
        break;
      }

      case 'line': {
        const n = Math.max(1, Math.min(SCRIPT.length, Number(msg.n) || 1));
        this.currentLine = n;
        this._broadcastState();
        break;
      }

      case 'end':
        this.triggerEnd();
        break;
    }
  }

  beginInterview() {
    if (this.stage3D?.playIntro) {
      this.sceneState = 'intro';
      this.titleScreenEl.classList.add('is-hidden');
      this._broadcastState();
      this.stage3D.playIntro(() => this.enterInterview());
    } else {
      // Stage 1-2 direct transition until 3D intro (Stage 7) is wired
      this.enterInterview();
    }
  }

  enterInterview() {
    this.sceneState = 'interview';
    this.titleScreenEl.classList.add('is-hidden');
    this.endScreenEl.classList.remove('is-visible');
    this.stageStatusEl.classList.add('is-active');
    this._updateStagePlaceholder();
    this._broadcastState();
  }

  triggerEnd() {
    this.sceneState = 'end';
    this.activeSpeaker = null;
    this.subs.hide();
    this.titleScreenEl.classList.add('is-hidden');
    if (this.stage3D?.playOutro) {
      this.stage3D.playOutro(() => {
        this.endScreenEl.classList.add('is-visible');
      });
    } else {
      this.stageStatusEl.classList.remove('is-active');
      this.endScreenEl.classList.add('is-visible');
    }
    this._broadcastState();
  }

  setSpeaker(role) {
    this.activeSpeaker = role;
    if (this.stage3D?.setSpeaker) {
      this.stage3D.setSpeaker(role, this.currentLine);
    }
    this._updateStagePlaceholder();
    this._broadcastState();
  }

  setVoiceLevel(role, v) {
    if (role === this.activeSpeaker || v === 0) {
      this.voiceLevel = v;
      if (this.stageMeterBar) {
        this.stageMeterBar.style.transform = `scaleX(${Math.max(0.02, v)})`;
      }
    }
    if (this.stage3D?.setVoiceLevel) {
      this.stage3D.setVoiceLevel(role, v);
    }
  }

  playScriptLine(n) {
    if (this.sceneState === 'title' || this.sceneState === 'end') {
      this.enterInterview();
    }
    const clamped = Math.max(1, Math.min(SCRIPT.length, n));
    const entry = getLineByNumber(clamped);
    if (!entry) return;

    this.currentLine = clamped;
    this.setSpeaker(entry.role);
    this.subs.typeLine(entry.role, entry.text, {
      onWord: (word) => {
        // Synthetic pulse for lip-sync preview during keyboard fallback
        this.setVoiceLevel(entry.role, 0.45 + Math.random() * 0.4);
        if (this.stage3D?.onSpokenWord) {
          this.stage3D.onSpokenWord(entry.role, word);
        }
      },
      onComplete: () => {
        this.setVoiceLevel(entry.role, 0);
        this.activeSpeaker = null;
        this._updateStagePlaceholder();
        this._broadcastState();
      },
    });
  }

  _updateStagePlaceholder() {
    if (!this.stageSpeakerEl) return;
    if (this.activeSpeaker) {
      this.stageSpeakerEl.textContent = ROLES[this.activeSpeaker].displayName;
      this.stageSpeakerEl.classList.add('is-speaking');
    } else {
      this.stageSpeakerEl.textContent = 'Wide Shot · Listening';
      this.stageSpeakerEl.classList.remove('is-speaking');
    }
  }

  _showToast(message) {
    if (!this.toastEl) return;
    this.toastEl.textContent = message;
    this.toastEl.classList.add('is-visible');
    clearTimeout(this._toastTimer);
    this._toastTimer = setTimeout(() => {
      this.toastEl.classList.remove('is-visible');
    }, 1600);
  }

  _initKeyboard() {
    let keyboardLineCursor = 0;

    window.addEventListener('keydown', (e) => {
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      const key = e.key;

      if (key === 'Enter' && this.sceneState === 'title') {
        e.preventDefault();
        this.beginInterview();
      } else if (key === '1') {
        if (this.sceneState === 'title') this.enterInterview();
        this.setSpeaker('I');
      } else if (key === '2') {
        if (this.sceneState === 'title') this.enterInterview();
        this.setSpeaker('D');
      } else if (key === 'ArrowRight') {
        e.preventDefault();
        keyboardLineCursor = Math.min(SCRIPT.length, keyboardLineCursor + 1);
        this.playScriptLine(keyboardLineCursor);
      } else if (key === 'ArrowLeft') {
        e.preventDefault();
        keyboardLineCursor = Math.max(1, keyboardLineCursor - 1);
        this.playScriptLine(keyboardLineCursor);
      } else if (key.toLowerCase() === 'w') {
        this.activeSpeaker = null;
        this._updateStagePlaceholder();
        if (this.stage3D?.setCamera) this.stage3D.setCamera('WIDE');
      } else if (key.toLowerCase() === 'e') {
        this.triggerEnd();
      } else if (key.toLowerCase() === 'h') {
        this.qrManuallyHidden = !this.qrManuallyHidden;
        this.qrPanelEl.classList.toggle('is-hidden', this.qrManuallyHidden);
      } else if (key.toLowerCase() === 'q') {
        this.quality = this.quality === 'high' ? 'low' : 'high';
        if (this.stage3D?.setQuality) this.stage3D.setQuality(this.quality);
        this._showToast(`Quality: ${this.quality.toUpperCase()}`);
      } else if (key.toLowerCase() === 'm') {
        this.muted = !this.muted;
        if (this.stage3D?.setMuted) this.stage3D.setMuted(this.muted);
        this._showToast(this.muted ? 'Ambience: Muted' : 'Ambience: On');
      } else if (key.toLowerCase() === 'f') {
        if (!document.fullscreenElement) {
          document.documentElement.requestFullscreen?.().catch(() => {});
        } else {
          document.exitFullscreen?.().catch(() => {});
        }
      }
    });
  }
}

window.addEventListener('DOMContentLoaded', () => {
  window.__doyleScreen = new ScreenApp();
});
