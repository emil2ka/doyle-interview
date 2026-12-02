// Controller for the phone remote (remote.html).
// Handles room pairing, role selection (two-phone or single-phone mode),
// push-to-talk Web Speech API + script alignment + karaoke teleprompter + mic level + Wake Lock.

import { CONFIG, ROLES } from '../config.js';
import {
  SCRIPT,
  getLineByNumber,
  getLinesForRole,
  getNextLineForRole,
  getPrevLineForRole,
} from '../script.js';
import { RemoteClient } from '../net.js';
import {
  SpeechController,
  alignSpokenToScript,
  isSpeechRecognitionSupported,
  isIOSDevice,
} from './stt.js';
import { MicLevelMeter } from './level.js';

class RemoteApp {
  constructor() {
    const params = new URLSearchParams(window.location.search);
    this.roomCode = (params.get('room') || '').replace(/\D/g, '').slice(0, 4);
    this.role = null; // 'I' | 'D'
    this.singlePhoneMode = false;
    this.lang = CONFIG.defaultLang;
    this.isHolding = false;
    this.sceneState = 'title';

    // Per-role line pointer so single-phone mode preserves each speaker's position cleanly
    this.roleLine = { I: 1, D: 2 };
    this.matchedDisplayCount = 0;

    this.client = null;
    this.wakeLock = null;

    this._bindDom();
    this._initAudioAndSpeech();
    this._initConnectScreen();
    this._initMainControls();
    this._setupWakeLock();
  }

  _bindDom() {
    this.connectView = document.getElementById('connect-view');
    this.mainView = document.getElementById('main-view');
    this.roomInput = document.getElementById('room-input');
    this.roleCardI = document.getElementById('pick-I');
    this.roleCardD = document.getElementById('pick-D');
    this.singleModeCheck = document.getElementById('single-phone-toggle');
    this.connectErrorEl = document.getElementById('connect-error');

    this.connDot = document.getElementById('conn-dot');
    this.connText = document.getElementById('conn-text');
    this.roleBadge = document.getElementById('role-badge');
    this.menuBtn = document.getElementById('menu-btn');
    this.menuSheet = document.getElementById('menu-sheet');
    this.menuBackdrop = document.getElementById('menu-backdrop');
    this.menuBeginBtn = document.getElementById('menu-begin');
    this.menuEndBtn = document.getElementById('menu-end');
    this.menuLangBtn = document.getElementById('menu-lang');
    this.menuSingleBtn = document.getElementById('menu-single');
    this.menuDisconnectBtn = document.getElementById('menu-disconnect');

    this.lineNumEl = document.getElementById('line-num');
    this.promptCurrentEl = document.getElementById('prompt-current');
    this.promptRuEl = document.getElementById('prompt-ru');
    this.promptNextEl = document.getElementById('prompt-next');
    this.sttHintEl = document.getElementById('stt-hint');

    this.roleSwitchBar = document.getElementById('role-switch-bar');
    this.switchI = document.getElementById('switch-I');
    this.switchD = document.getElementById('switch-D');

    this.pttBtn = document.getElementById('ptt-btn');
    this.pttRing = document.getElementById('ptt-ring');
    this.pttLabel = document.getElementById('ptt-label');
    this.liveHeardEl = document.getElementById('live-heard');
    this.prevBtn = document.getElementById('prev-line');
    this.nextBtn = document.getElementById('next-line');
  }

  _initAudioAndSpeech() {
    this.mic = new MicLevelMeter({
      onLevel: (v) => {
        this._setPulseLevel(v);
        if (this.isHolding && this.client && this.role) {
          this.client.send({ t: 'lvl', role: this.role, v });
        }
      },
    });

    this.stt = new SpeechController({
      lang: this.lang,
      onResult: ({ rawText, isFinal }) => this._handleSttResult(rawText, isFinal),
      onFinalDone: (finalRaw) => this._handleSttFinished(finalRaw),
      onError: (err) => this._handleSttError(err),
    });

    if (!isSpeechRecognitionSupported()) {
      const tip = isIOSDevice()
        ? 'Speech recognition unavailable. On iPhone, enable Settings → General → Keyboard → Enable Dictation, then reload.'
        : 'Web Speech API is not supported in this browser. Use Chrome on Android or Safari on iPhone.';
      this.sttHintEl.textContent = tip;
      this.sttHintEl.hidden = false;
    }
  }

  _initConnectScreen() {
    if (this.roomCode) {
      this.roomInput.value = this.roomCode;
    }

    const pickRole = (role) => {
      const code = this.roomInput.value.replace(/\D/g, '').slice(0, 4);
      if (code.length !== 4) {
        this.connectErrorEl.textContent = 'Enter the 4-digit room code shown on the screen.';
        this.roomInput.focus();
        return;
      }
      this.connectErrorEl.textContent = '';
      this.roomCode = code;
      this.singlePhoneMode = Boolean(this.singleModeCheck.checked);
      this.role = role;
      this._enterMainView();
    };

    this.roleCardI.addEventListener('click', () => pickRole('I'));
    this.roleCardD.addEventListener('click', () => pickRole('D'));
  }

  _enterMainView() {
    this.connectView.hidden = true;
    this.mainView.hidden = false;
    this._syncRoleUI();
    this._renderTeleprompter();

    if (this.client) this.client.destroy();
    this.client = new RemoteClient(this.roomCode, {
      onMessage: (msg) => this._onScreenMessage(msg),
      onStatus: (status) => this._onConnStatus(status),
    });
    this.client.connect(this.role);
  }

  _syncRoleUI() {
    this.roleBadge.textContent = ROLES[this.role].shortName;
    this.roleSwitchBar.hidden = !this.singlePhoneMode;
    this.switchI.classList.toggle('is-active', this.role === 'I');
    this.switchD.classList.toggle('is-active', this.role === 'D');
    this.menuSingleBtn.textContent = `Single-phone mode: ${this.singlePhoneMode ? 'ON' : 'OFF'}`;
    this.menuLangBtn.textContent = `Speech language: ${this.lang}`;
  }

  _onConnStatus({ connected, mode }) {
    this.connDot.classList.toggle('is-online', connected);
    if (connected) {
      this.connText.textContent = mode === 'mqtt' ? `Room ${this.roomCode} · MQTT` : `Room ${this.roomCode}`;
    } else if (mode === 'reconnecting') {
      this.connText.textContent = 'Reconnecting…';
    } else {
      this.connText.textContent = 'Connecting…';
    }
  }

  _onScreenMessage(msg) {
    if (!msg || msg.t !== 'state') return;
    this.sceneState = msg.scene || this.sceneState;

    // Keep teleprompter aligned with screen if screen jumped manually
    if (typeof msg.line === 'number') {
      const entry = getLineByNumber(msg.line);
      if (entry && entry.role === this.role && !this.isHolding) {
        this.roleLine[this.role] = entry.n;
        this.matchedDisplayCount = 0;
        this._renderTeleprompter();
      }
    }
  }

  _getCurrentScriptEntry() {
    const n = this.roleLine[this.role];
    return getLineByNumber(n) || getLinesForRole(this.role)[0];
  }

  _renderTeleprompter() {
    const current = this._getCurrentScriptEntry();
    if (!current) return;

    this.lineNumEl.textContent = `Line ${current.n} / ${SCRIPT.length}`;

    // Render karaoke-highlighted words
    const tokens = current.text.trim().split(/\s+/);
    this.promptCurrentEl.innerHTML = '';
    tokens.forEach((tok, idx) => {
      const span = document.createElement('span');
      span.textContent = tok + ' ';
      if (idx < this.matchedDisplayCount) {
        span.className = 'w-done';
      }
      this.promptCurrentEl.appendChild(span);
    });

    this.promptRuEl.textContent = current.ru || '';

    const next = getNextLineForRole(this.role, current.n);
    if (next) {
      this.promptNextEl.textContent = `Next (${next.n}): ${next.text}`;
      this.promptNextEl.hidden = false;
    } else {
      this.promptNextEl.textContent = 'Final line for your role.';
      this.promptNextEl.hidden = false;
    }
  }

  _initMainControls() {
    // Push-to-talk pointer events (handles touch & mouse cleanly without 300ms delay)
    const onPressStart = (e) => {
      e.preventDefault();
      if (this.isHolding) return;
      this.isHolding = true;
      this.matchedDisplayCount = 0;
      this.liveHeardEl.textContent = 'Listening…';
      this.pttBtn.classList.add('is-active');
      this.pttLabel.textContent = 'Speaking…';
      navigator.vibrate?.(20);

      if (this.client) {
        this.client.send({ t: 'talk', role: this.role, on: true });
      }
      this.mic.start();
      this.stt.startHold();
    };

    const onPressEnd = (e) => {
      if (e) e.preventDefault();
      if (!this.isHolding) return;
      this.isHolding = false;
      this.pttBtn.classList.remove('is-active');
      this.pttLabel.textContent = 'Hold to speak';
      this._setPulseLevel(0);
      navigator.vibrate?.(20);

      this.mic.stop();
      this.stt.stopHold();
      if (this.client) {
        this.client.send({ t: 'lvl', role: this.role, v: 0 });
      }
    };

    this.pttBtn.addEventListener('pointerdown', onPressStart);
    this.pttBtn.addEventListener('pointerup', onPressEnd);
    this.pttBtn.addEventListener('pointercancel', onPressEnd);
    this.pttBtn.addEventListener('contextmenu', (e) => e.preventDefault());

    // Manual teleprompter arrows
    this.prevBtn.addEventListener('click', () => this._stepLine(-1));
    this.nextBtn.addEventListener('click', () => this._stepLine(1));

    // Single-phone role switcher (also switches camera on screen)
    const switchRole = (newRole) => {
      if (this.isHolding) onPressEnd();
      this.role = newRole;
      this.matchedDisplayCount = 0;
      this._syncRoleUI();
      this._renderTeleprompter();
      if (this.client) {
        this.client.send({ t: 'hello', role: this.role });
        this.client.send({ t: 'talk', role: this.role, on: true });
        setTimeout(() => {
          if (!this.isHolding && this.client) {
            this.client.send({ t: 'talk', role: this.role, on: false });
          }
        }, 120);
      }
    };

    this.switchI.addEventListener('click', () => switchRole('I'));
    this.switchD.addEventListener('click', () => switchRole('D'));

    // Overflow menu ⋯
    const toggleMenu = (open) => {
      this.menuSheet.hidden = !open;
      this.menuBackdrop.hidden = !open;
    };

    this.menuBtn.addEventListener('click', () => toggleMenu(this.menuSheet.hidden));
    this.menuBackdrop.addEventListener('click', () => toggleMenu(false));

    this.menuBeginBtn.addEventListener('click', () => {
      this.client?.send({ t: 'start' });
      toggleMenu(false);
    });

    this.menuEndBtn.addEventListener('click', () => {
      this.client?.send({ t: 'end' });
      toggleMenu(false);
    });

    this.menuLangBtn.addEventListener('click', () => {
      this.lang = this.lang === 'en-GB' ? 'en-US' : 'en-GB';
      this.stt.setLang(this.lang);
      this._syncRoleUI();
    });

    this.menuSingleBtn.addEventListener('click', () => {
      this.singlePhoneMode = !this.singlePhoneMode;
      this._syncRoleUI();
    });

    this.menuDisconnectBtn.addEventListener('click', () => {
      toggleMenu(false);
      if (this.client) {
        this.client.destroy();
        this.client = null;
      }
      this.mainView.hidden = true;
      this.connectView.hidden = false;
    });
  }

  _stepLine(delta) {
    const cur = this._getCurrentScriptEntry();
    if (!cur) return;
    const target = delta > 0
      ? getNextLineForRole(this.role, cur.n)
      : getPrevLineForRole(this.role, cur.n);
    if (!target) return;

    this.roleLine[this.role] = target.n;
    this.matchedDisplayCount = 0;
    this._renderTeleprompter();
    this.client?.send({ t: 'line', n: target.n });
  }

  _handleSttResult(rawText, isFinal) {
    const entry = this._getCurrentScriptEntry();
    if (!entry) return;

    this.liveHeardEl.textContent = rawText;
    const aligned = alignSpokenToScript(rawText, entry.text, { isFinal });

    if (aligned.matched && aligned.displayWordCount > this.matchedDisplayCount) {
      this.matchedDisplayCount = aligned.displayWordCount;
      this._renderTeleprompter();
    }

    if (aligned.text && this.client) {
      this.client.send({
        t: 'text',
        role: this.role,
        text: aligned.text,
        final: isFinal,
        line: entry.n,
      });
    }
  }

  _handleSttFinished(finalRaw) {
    const entry = this._getCurrentScriptEntry();
    if (entry && finalRaw) {
      const aligned = alignSpokenToScript(finalRaw, entry.text, { isFinal: true });
      this.liveHeardEl.textContent = finalRaw;

      if (aligned.text && this.client) {
        this.client.send({
          t: 'text',
          role: this.role,
          text: aligned.text,
          final: true,
          line: entry.n,
        });
      }

      // Advance pointer when >= 80% of script line was spoken
      if (aligned.matched && aligned.completed) {
        const next = getNextLineForRole(this.role, entry.n);
        if (next) {
          this.roleLine[this.role] = next.n;
        }
        this.matchedDisplayCount = 0;
        this._renderTeleprompter();
      }
    }

    if (this.client) {
      this.client.send({ t: 'talk', role: this.role, on: false });
    }
  }

  _handleSttError(code) {
    if (code === 'not-allowed' || code === 'service-not-allowed') {
      this.sttHintEl.textContent = 'Microphone permission denied. Allow microphone access in browser settings.';
      this.sttHintEl.hidden = false;
    } else if (code === 'unsupported') {
      this.sttHintEl.hidden = false;
    }
  }

  _setPulseLevel(v) {
    const scale = 1 + v * 0.24;
    this.pttRing.style.transform = `scale(${scale.toFixed(3)})`;
    this.pttRing.style.opacity = String(0.18 + v * 0.65);
  }

  async _setupWakeLock() {
    const acquire = async () => {
      if (!('wakeLock' in navigator) || document.visibilityState !== 'visible') return;
      try {
        this.wakeLock = await navigator.wakeLock.request('screen');
      } catch {}
    };
    document.addEventListener('visibilitychange', () => {
      if (document.visibilityState === 'visible') acquire();
    });
    window.addEventListener('pointerdown', acquire, { once: true });
  }
}

window.addEventListener('DOMContentLoaded', () => {
  window.__doyleRemote = new RemoteApp();
});
