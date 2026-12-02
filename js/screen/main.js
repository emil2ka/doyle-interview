// Pure 3D Presentation Backdrop Controller (index.html).
// Zero phone/network/QR dependencies — 100% self-contained keyboard backdrop:
//   Enter         -> 12-second cinematic Windlesham rainy intro into the study
//   1             -> smooth camera on The Interviewer (gentle speaking gestures)
//   2             -> smooth camera on Sir Arthur Conan Doyle (gentle speaking gestures)
//   0 / W / Space -> smooth Wide Shot of both characters by the fireplace
//   E             -> 8-second finale pull-back + solo violin + THE END
//   M             -> mute / unmute subtle fireplace & rain ambience
//   Q             -> toggle High / Low graphics quality
//   F             -> toggle fullscreen

import { CONFIG } from '../config.js';
import { AudioController } from './audio.js';
import { StudyScene } from './scene.js';
import { IntroOutroController } from './intro.js';

class ScreenApp {
  constructor() {
    this.sceneState = 'title'; // 'title' | 'intro' | 'interview' | 'end'
    this.activeSpeaker = null; // 'I' | 'D' | null
    this.quality = CONFIG.defaultQuality;
    this.muted = false;
    this.sceneReady = false;
    this.pendingBegin = false;

    this.titleScreenEl = document.getElementById('title-screen');
    this.endScreenEl = document.getElementById('end-screen');
    this.endCreditsEl = document.getElementById('end-credits');
    this.beginPromptEl = document.getElementById('begin-prompt');
    this.loadStatusEl = document.getElementById('load-status');
    this.loadTextEl = document.getElementById('load-text');
    this.loadBarFillEl = document.getElementById('load-bar-fill');
    this.cutFadeEl = document.getElementById('cut-fade');
    this.toastEl = document.getElementById('screen-toast');

    this.audio = new AudioController();

    this._initUI();
    this._init3D();
    this._initKeyboard();
  }

  _initUI() {
    document.getElementById('title-overline').textContent = CONFIG.title.overline;
    document.getElementById('title-main').textContent = CONFIG.title.main;
    document.getElementById('title-sub').textContent = CONFIG.title.subtitle;
    this.endCreditsEl.textContent = CONFIG.credits.students;

    document.body.classList.toggle('is-3d-high', this.quality === 'high');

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
  }

  focusCamera(shotKey) {
    if (this.sceneState !== 'interview') {
      this.enterInterview();
    }

    if (shotKey === '1') {
      this.activeSpeaker = 'I';
      this.study.setSpeaker('I', 16, 0);
    } else if (shotKey === '2') {
      this.activeSpeaker = 'D';
      this.study.setSpeaker('D', 16, 0);
    } else {
      this.activeSpeaker = null;
      this.study.setCamera('WIDE');
    }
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
    this.sceneState = 'intro';
    this.titleScreenEl.classList.add('is-hidden');
    this.intro.playIntro(() => this.enterInterview());
  }

  enterInterview() {
    this.sceneState = 'interview';
    this.titleScreenEl.classList.add('is-hidden');
    this.endScreenEl.classList.remove('is-visible');
    this.cutFadeEl?.classList.remove('is-dark');
    this.study.setCustomUpdate(null);
    this.study.cameraDirector.setManualOverride(false);
    this.study.setPipeSmoke(false);
    this.audio.startAmbience();
  }

  triggerEnd() {
    if (this.sceneState === 'end') return;
    this.sceneState = 'end';
    this.activeSpeaker = null;
    this.titleScreenEl.classList.add('is-hidden');
    this.intro.playOutro(() => {
      this.endScreenEl.classList.add('is-visible');
    });
  }

  _showToast(message) {
    if (!this.toastEl) return;
    this.toastEl.textContent = message;
    this.toastEl.classList.add('is-visible');
    clearTimeout(this._toastTimer);
    this._toastTimer = setTimeout(() => {
      this.toastEl.classList.remove('is-visible');
    }, 1500);
  }

  _initKeyboard() {
    window.addEventListener('keydown', (e) => {
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      const key = e.key;

      if (key === 'Enter' && this.sceneState === 'title') {
        e.preventDefault();
        this.beginInterview();
      } else if (key === '1') {
        this.focusCamera('1');
      } else if (key === '2') {
        this.focusCamera('2');
      } else if (key === '0' || key === ' ' || key.toLowerCase() === 'w') {
        if (key === ' ') e.preventDefault();
        this.focusCamera('WIDE');
      } else if (key.toLowerCase() === 'e') {
        this.triggerEnd();
      } else if (key.toLowerCase() === 'q') {
        this.quality = this.quality === 'high' ? 'low' : 'high';
        document.body.classList.toggle('is-3d-high', this.quality === 'high');
        this.study.setQuality(this.quality);
        this._showToast(`Quality: ${this.quality.toUpperCase()}`);
      } else if (key.toLowerCase() === 'm') {
        this.muted = !this.muted;
        this.audio.setMuted(this.muted);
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
