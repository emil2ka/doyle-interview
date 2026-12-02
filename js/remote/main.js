// Stage Camera Remote controller (remote.html).
// Clean 1-tap background camera switcher (1 = Interviewer, 2 = Conan Doyle, 0 = Wide)
// + private pocket script reference (never pushes clutter onto the projector background).

import { ROLES } from '../config.js';
import { SCRIPT, getLineByNumber } from '../script.js';
import { RemoteClient } from '../net.js';

class CameraRemoteApp {
  constructor() {
    const params = new URLSearchParams(window.location.search);
    this.roomCode = (params.get('room') || '').replace(/\D/g, '').slice(0, 4);
    this.activeCam = 'WIDE'; // '1' | '2' | 'WIDE'
    this.lineNum = 1;
    this.client = null;
    this.wakeLock = null;

    this._bindDom();
    this._initConnectScreen();
    this._initRemoteControls();
    this._initKeyboard();
    this._setupWakeLock();
  }

  _bindDom() {
    this.connectView = document.getElementById('connect-view');
    this.mainView = document.getElementById('main-view');
    this.roomInput = document.getElementById('room-input');
    this.connectBtn = document.getElementById('connect-btn');
    this.connectErrorEl = document.getElementById('connect-error');

    this.connDot = document.getElementById('conn-dot');
    this.connText = document.getElementById('conn-text');
    this.menuBtn = document.getElementById('menu-btn');
    this.menuSheet = document.getElementById('menu-sheet');
    this.menuBackdrop = document.getElementById('menu-backdrop');
    this.menuBeginBtn = document.getElementById('menu-begin');
    this.menuWideBtn = document.getElementById('menu-wide');
    this.menuEndBtn = document.getElementById('menu-end');
    this.menuDisconnectBtn = document.getElementById('menu-disconnect');

    this.cam1Btn = document.getElementById('cam-1');
    this.cam2Btn = document.getElementById('cam-2');
    this.camWideBtn = document.getElementById('cam-wide');
    this.introBtn = document.getElementById('btn-intro');
    this.endBtn = document.getElementById('btn-end');

    this.cueMetaEl = document.getElementById('cue-meta');
    this.cueEnEl = document.getElementById('cue-en');
    this.cueRuEl = document.getElementById('cue-ru');
    this.cueFollowBtn = document.getElementById('cue-follow-cam');
    this.prevBtn = document.getElementById('prev-line');
    this.nextBtn = document.getElementById('next-line');
  }

  _initConnectScreen() {
    if (this.roomCode) {
      this.roomInput.value = this.roomCode;
    }

    const doConnect = () => {
      const code = this.roomInput.value.replace(/\D/g, '').slice(0, 4);
      if (code.length !== 4) {
        this.connectErrorEl.textContent = 'Enter the 4-digit room code shown on the screen.';
        this.roomInput.focus();
        return;
      }
      this.connectErrorEl.textContent = '';
      this.roomCode = code;
      this._enterMainView();
    };

    this.connectBtn.addEventListener('click', doConnect);
    this.roomInput.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') doConnect();
    });
  }

  _enterMainView() {
    this.connectView.hidden = true;
    this.mainView.hidden = false;
    this._syncCamUI();
    this._renderCue();

    if (this.client) this.client.destroy();
    this.client = new RemoteClient(this.roomCode, {
      onMessage: (msg) => this._onScreenMessage(msg),
      onStatus: (status) => this._onConnStatus(status),
    });
    this.client.connect('CAM');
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
    if (msg.cam) {
      this.activeCam = msg.cam;
      this._syncCamUI();
    }
  }

  _syncCamUI() {
    this.cam1Btn.classList.toggle('is-active', this.activeCam === '1');
    this.cam2Btn.classList.toggle('is-active', this.activeCam === '2');
    this.camWideBtn.classList.toggle('is-active', this.activeCam === 'WIDE');
  }

  _selectCam(shot) {
    this.activeCam = shot;
    this._syncCamUI();
    navigator.vibrate?.(18);
    this.client?.send({ t: 'cam', shot });
  }

  _renderCue() {
    const entry = getLineByNumber(this.lineNum) || SCRIPT[0];
    if (!entry) return;
    const speaker = ROLES[entry.role]?.shortName || entry.role;
    this.cueMetaEl.textContent = `Line ${entry.n} / ${SCRIPT.length} · ${speaker}`;
    this.cueEnEl.textContent = entry.text;
    this.cueRuEl.textContent = entry.ru || '';
    this.cueFollowBtn.textContent = entry.role === 'I' ? 'Cam 1' : 'Cam 2';
  }

  _initRemoteControls() {
    this.cam1Btn.addEventListener('click', () => this._selectCam('1'));
    this.cam2Btn.addEventListener('click', () => this._selectCam('2'));
    this.camWideBtn.addEventListener('click', () => this._selectCam('WIDE'));

    this.introBtn.addEventListener('click', () => {
      navigator.vibrate?.(18);
      this.client?.send({ t: 'start' });
    });

    this.endBtn.addEventListener('click', () => {
      navigator.vibrate?.(25);
      this.client?.send({ t: 'end' });
    });

    this.prevBtn.addEventListener('click', () => {
      this.lineNum = Math.max(1, this.lineNum - 1);
      this._renderCue();
    });

    this.nextBtn.addEventListener('click', () => {
      this.lineNum = Math.min(SCRIPT.length, this.lineNum + 1);
      this._renderCue();
    });

    this.cueFollowBtn.addEventListener('click', () => {
      const entry = getLineByNumber(this.lineNum);
      if (!entry) return;
      this._selectCam(entry.role === 'I' ? '1' : '2');
    });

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

    this.menuWideBtn.addEventListener('click', () => {
      this._selectCam('WIDE');
      toggleMenu(false);
    });

    this.menuEndBtn.addEventListener('click', () => {
      this.client?.send({ t: 'end' });
      toggleMenu(false);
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

  _initKeyboard() {
    window.addEventListener('keydown', (e) => {
      if (this.mainView.hidden || e.metaKey || e.ctrlKey || e.altKey) return;
      if (e.key === '1') this._selectCam('1');
      else if (e.key === '2') this._selectCam('2');
      else if (e.key === '0' || e.key === ' ' || e.key.toLowerCase() === 'w') {
        if (e.key === ' ') e.preventDefault();
        this._selectCam('WIDE');
      } else if (e.key === 'ArrowRight') {
        this.lineNum = Math.min(SCRIPT.length, this.lineNum + 1);
        this._renderCue();
      } else if (e.key === 'ArrowLeft') {
        this.lineNum = Math.max(1, this.lineNum - 1);
        this._renderCue();
      }
    });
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
  window.__doyleRemote = new CameraRemoteApp();
});
