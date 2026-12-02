// Main controller for the projector screen (index.html).
// Live 3D Windlesham Study backdrop controlled cleanly by:
//   1       -> smooth camera on The Interviewer (gentle background speaking gestures, zero text overlay)
//   2       -> smooth camera on Sir Arthur Conan Doyle (gentle background speaking gestures, zero text overlay)
//   0 / W / Space -> smooth Wide Shot of both characters by the crackling fireplace
//   Enter   -> 12-second cinematic Windlesham rainy intro
//   E       -> 8-second finale pull-back + violin + THE END
//   → / ←   -> optional script subtitles (Escape / Backspace hides them immediately)
//   H / Q / M / F -> hide QR / toggle High-Low quality / mute ambience / fullscreen

import { CONFIG } from '../config.js';
import { SCRIPT, getLineByNumber, getWordCount } from '../script.js';
import { ScreenHost, generateRoomCode } from '../net.js';
import { SubtitleController } from './subs.js';
import { AudioController } from './audio.js';
import { StudyScene } from './scene.js';
import { IntroOutroController } from './intro.js';

class ScreenApp {
  constructor() {
    this.sceneState = 'title'; // 'title' | 'intro' | 'interview' | 'end'
    this.currentLine = 1;
    this.keyboardLineCursor = 0;
    this.activeSpeaker = null; // 'I' | 'D' | null
    this.activeCamKey = 'WIDE'; // '1' | '2' | 'WIDE'
    this.voiceLevel = 0;
    this.quality = CONFIG.defaultQuality;
    this.muted = false;
    this.qrManuallyHidden = false;
    this.connectedRoles = [];
    this.sceneReady = false;
    this.pendingBegin = false;
    this._triggeredCueLine = 0;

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
    this.loadStatusEl = document.getElementById('load-status');
    this.loadTextEl = document.getElementById('load-text');
    this.loadBarFillEl = document.getElementById('load-bar-fill');
    this.cutFadeEl = document.getElementById('cut-fade');
    this.toastEl = document.getElementById('screen-toast');

    this.subs = new SubtitleController(document.getElementById('subtitles'));
    this.audio = new AudioController();

    this._initUI();
    this._init3D();
    this._initNetwork();
    this._initKeyboard();
  }

  _initUI() {
    document.getElementById('title-overline').textContent = CONFIG.title.overline;
    document.getElementById('title-main').textContent = CONFIG.title.main;
    document.getElementById('title-sub').textContent = CONFIG.title.subtitle;
    this.endCreditsEl.textContent = CONFIG.credits.students;
    this.roomCodeEl.textContent = this.roomCode;

    document.body.classList.toggle('is-3d-high', this.quality === 'high');
    this._renderQR();

    this.beginPromptEl.addEventListener('click', () => {
      if (this.sceneState === 'title') this.beginInterview();
    });
  }

  _init3D() {
    const canvasWrap = document.getElementById('canvas-wrap');
    this.intro = null;

    this.study = new StudyScene(canvasWrap, {
      quality: this.quality,
      onLoadProgress: (fraction) => {
        const pct = Math.max(0, Math.min(100, Math.round(fraction * 100)));
        if (this.loadTextEl) {
          this.loadTextEl.textContent =
            pct >= 100 ? 'STUDY READY' : `PREPARING WINDLESHAM STUDY… ${pct}%`;
        }
        if (this.loadBarFillEl) {
          this.loadBarFillEl.style.width = `${pct}%`;
        }
      },
      onReady: () => {
        this.sceneReady = true;
        if (this.loadStatusEl) {
          this.loadStatusEl.classList.add('is-done');
        }
        if (this.pendingBegin && this.sceneState === 'title') {
          this.pendingBegin = false;
          this.beginInterview();
        }
      },
      onCutFade: (dur, cb) => {
        if (this.intro) {
          this.intro.triggerCutFade(dur, cb);
        } else {
          cb();
        }
      },
    });

    this.intro = new IntroOutroController(this.study, this.audio);

    this.stage3D = {
      playIntro: (cb) => this.intro.playIntro(cb),
      playOutro: (cb) => this.intro.playOutro(cb),
      setSpeaker: (role, lineNum, opts = {}) => {
        if (!role) {
          this.study.setSpeaker(null);
          return;
        }
        const entry = this._guessLineForRole(role, lineNum);
        const words = entry ? getWordCount(entry.text) : 16;
        const resolvedLineNum = entry ? entry.n : lineNum;
        if (entry?.cue && opts.allowCue) this._triggeredCueLine = entry.n;
        this.study.setSpeaker(role, words, opts.allowCue ? resolvedLineNum : 0);
      },
      setVoiceLevel: (role, v) => this.study.setVoiceLevel(role, v),
      onText: (role, text, _isFinal, lineNum) => {
        this.study.onText(role, text);
        if (role === 'D' && lineNum && lineNum !== this._triggeredCueLine) {
          const entry = getLineByNumber(lineNum);
          if (entry?.cue && this.study.actors.D) {
            this._triggeredCueLine = lineNum;
            this.study.actors.D.triggerOneShot(entry.cue, 0.35);
          }
        }
      },
      onSpokenWord: (role, word) => this.study.onSpokenWord(role, word),
      setCamera: (name) => this.study.setCamera(name),
      setQuality: (q) => {
        document.body.classList.toggle('is-3d-high', q === 'high');
        this.study.setQuality(q);
      },
      setMuted: (m) => this.audio.setMuted(m),
    };
  }

  _guessLineForRole(role, lineNum) {
    const cur = getLineByNumber(lineNum);
    if (cur && cur.role === role) return cur;
    const next = getLineByNumber(lineNum + 1);
    if (next && next.role === role) return next;
    return cur || null;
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
    const hasCam = roles.includes('CAM');
    const hasI = hasCam || roles.includes('I');
    const hasD = hasCam || roles.includes('D');
    this.rolePillI.classList.toggle('is-connected', hasI);
    this.rolePillD.classList.toggle('is-connected', hasD);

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
      cam: this.activeCamKey,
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
        } else {
          this.focusCamera('WIDE');
        }
        break;

      case 'cam': {
        const shot = String(msg.shot || 'WIDE').toUpperCase();
        this.focusCamera(shot);
        break;
      }

      case 'talk': {
        if (this.sceneState !== 'interview') this.enterInterview();
        const role = msg.role === 'D' ? 'D' : 'I';
        if (msg.on) {
          this.subs.stopTyping();
          this.setSpeaker(role, { allowCue: true });
        } else if (this.activeSpeaker === role) {
          this.setVoiceLevel(role, 0);
          this.setSpeaker(null);
        }
        break;
      }

      case 'text': {
        if (this.sceneState !== 'interview') this.enterInterview();
        const role = msg.role === 'D' ? 'D' : 'I';
        if (typeof msg.line === 'number' && msg.line >= 1 && msg.line <= SCRIPT.length) {
          this.currentLine = msg.line;
          this.keyboardLineCursor = msg.line;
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
        this.keyboardLineCursor = n;
        this._broadcastState();
        break;
      }

      case 'end':
        this.triggerEnd();
        break;
    }
  }

  /**
   * Primary live-background camera switcher:
   *   '1'    -> smooth camera on The Interviewer (gentle speaking motion, zero subtitles!)
   *   '2'    -> smooth camera on Sir Arthur Conan Doyle (gentle speaking motion, zero subtitles!)
   *   'WIDE' -> smooth Wide Shot of both characters by the fireplace (zero subtitles!)
   */
  focusCamera(shotKey) {
    if (this.sceneState !== 'interview') {
      this.enterInterview();
    }
    this.subs.stopTyping();
    this.subs.hide();

    if (shotKey === '1' || shotKey === 'I') {
      this.activeCamKey = '1';
      this.activeSpeaker = 'I';
      this.study?.setSpeaker('I', 16, 0);
    } else if (shotKey === '2' || shotKey === 'D') {
      this.activeCamKey = '2';
      this.activeSpeaker = 'D';
      this.study?.setSpeaker('D', 16, 0);
    } else {
      this.activeCamKey = 'WIDE';
      this.activeSpeaker = null;
      this.study?.setCamera('WIDE');
    }
    this._broadcastState();
  }

  beginInterview() {
    if (!this.sceneReady) {
      this.pendingBegin = true;
      if (this.beginPromptEl) {
        this.beginPromptEl.textContent = 'Preparing the study…';
      }
      return;
    }
    this.audio.startAmbience();
    if (this.stage3D?.playIntro) {
      this.sceneState = 'intro';
      this.activeCamKey = 'WIDE';
      this.titleScreenEl.classList.add('is-hidden');
      this._broadcastState();
      this.stage3D.playIntro(() => this.enterInterview());
    } else {
      this.enterInterview();
    }
  }

  enterInterview() {
    this.sceneState = 'interview';
    this.titleScreenEl.classList.add('is-hidden');
    this.endScreenEl.classList.remove('is-visible');
    this.cutFadeEl?.classList.remove('is-dark');
    this.study?.setCustomUpdate(null);
    this.study?.cameraDirector.setManualOverride(false);
    this.study?.setPipeSmoke(false);
    this.audio.startAmbience();
    this._broadcastState();
  }

  triggerEnd() {
    if (this.sceneState === 'end') return;
    this.sceneState = 'end';
    this.activeSpeaker = null;
    this.activeCamKey = 'WIDE';
    this.subs.stopTyping();
    this.subs.hide();
    this.titleScreenEl.classList.add('is-hidden');
    if (this.stage3D?.playOutro) {
      this.stage3D.playOutro(() => {
        this.endScreenEl.classList.add('is-visible');
      });
    } else {
      this.endScreenEl.classList.add('is-visible');
    }
    this._broadcastState();
  }

  setSpeaker(role, opts = {}) {
    this.activeSpeaker = role;
    if (role === 'I') this.activeCamKey = '1';
    else if (role === 'D') this.activeCamKey = '2';
    if (this.stage3D?.setSpeaker) {
      this.stage3D.setSpeaker(role, this.currentLine, opts);
    }
    this._broadcastState();
  }

  setVoiceLevel(role, v) {
    if (role === this.activeSpeaker || v === 0) {
      this.voiceLevel = v;
    }
    if (this.stage3D?.setVoiceLevel) {
      this.stage3D.setVoiceLevel(role, v);
    }
  }

  playScriptLine(n) {
    if (this.sceneState !== 'interview') {
      this.enterInterview();
    }
    const clamped = Math.max(1, Math.min(SCRIPT.length, n));
    const entry = getLineByNumber(clamped);
    if (!entry) return;

    this.currentLine = clamped;
    this.keyboardLineCursor = clamped;
    this.setSpeaker(entry.role, { allowCue: true });
    this.subs.typeLine(entry.role, entry.text, {
      onWord: (word) => {
        this.setVoiceLevel(entry.role, 0.45 + Math.random() * 0.4);
        if (this.stage3D?.onSpokenWord) {
          this.stage3D.onSpokenWord(entry.role, word);
        }
      },
      onComplete: () => {
        this.setVoiceLevel(entry.role, 0);
        this.setSpeaker(null);
      },
    });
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
    window.addEventListener('keydown', (e) => {
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      const key = e.key;

      if (key === 'Enter' && this.sceneState === 'title') {
        e.preventDefault();
        this.beginInterview();
      } else if (key === '1') {
        // Button 1 -> smooth camera on Interviewer (pure background, zero subtitles!)
        this.focusCamera('1');
      } else if (key === '2') {
        // Button 2 -> smooth camera on Sir Arthur Conan Doyle (pure background, zero subtitles!)
        this.focusCamera('2');
      } else if (key === '0' || key === ' ' || key.toLowerCase() === 'w') {
        if (key === ' ') e.preventDefault();
        // Button 0 / W / Space -> smooth Wide Shot of both characters!
        this.focusCamera('WIDE');
      } else if (key === 'Escape' || key === 'Backspace') {
        this.subs.stopTyping();
        this.subs.hide();
      } else if (key === 'ArrowRight') {
        e.preventDefault();
        this.keyboardLineCursor = Math.min(SCRIPT.length, this.keyboardLineCursor + 1);
        this.playScriptLine(this.keyboardLineCursor);
      } else if (key === 'ArrowLeft') {
        e.preventDefault();
        this.keyboardLineCursor = Math.max(1, this.keyboardLineCursor - 1);
        this.playScriptLine(this.keyboardLineCursor);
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
