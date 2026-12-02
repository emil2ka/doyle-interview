// Subtitle engine for the projector screen.
// Displays speaker name in gold small caps (Cinzel) + Cormorant Garamond 600 text,
// max 2 visible lines (rolling up smoothly for long replies), interim words at 60% opacity,
// newly revealed words with fade + 4px lift, and auto fade-out 3s after speech finishes.

import { ROLES } from '../config.js';

export class SubtitleController {
  constructor(rootEl) {
    this.rootEl = rootEl;
    this.speakerEl = rootEl.querySelector('.sub-speaker');
    this.viewportEl = rootEl.querySelector('.sub-viewport');
    this.trackEl = rootEl.querySelector('.sub-track');

    this.currentRole = null;
    this.currentWords = [];
    this.renderedCount = 0;
    this.isFinal = false;
    this._hideTimer = null;
    this._typeTimer = null;
  }

  /**
   * Show or update live subtitles.
   * @param {'I'|'D'} role
   * @param {string} text
   * @param {{ final?: boolean, holdMs?: number }} opts
   */
  update(role, text, { final = false, holdMs = 3000 } = {}) {
    clearTimeout(this._hideTimer);
    const trimmed = (text || '').trim();
    if (!trimmed) {
      if (final) this.scheduleHide(1200);
      return;
    }

    const roleInfo = ROLES[role] || ROLES.I;
    if (this.currentRole !== role) {
      this.currentRole = role;
      this.speakerEl.textContent = roleInfo.name;
      this.trackEl.innerHTML = '';
      this.currentWords = [];
      this.renderedCount = 0;
      this.trackEl.style.transform = 'translateY(0px)';
    }

    const words = trimmed.split(/\s+/);
    const isPrefixExtension =
      words.length >= this.currentWords.length &&
      this.currentWords.every((w, i) => w === words[i]);

    if (!isPrefixExtension) {
      // Text revised (interim correction or new utterance): rebuild spans cleanly
      this.trackEl.innerHTML = '';
      this.renderedCount = 0;
      for (let i = 0; i < words.length; i++) {
        this._appendWordSpan(words[i], final, i >= this.currentWords.length);
      }
      this.renderedCount = words.length;
    } else {
      // Append only newly revealed words with fade + 4px rise
      for (let i = this.renderedCount; i < words.length; i++) {
        this._appendWordSpan(words[i], final, true);
      }
      this.renderedCount = words.length;
    }

    // Update interim vs final opacity across all spans
    const spans = this.trackEl.children;
    for (let i = 0; i < spans.length; i++) {
      spans[i].classList.toggle('is-interim', !final);
      spans[i].classList.toggle('is-final', final);
    }

    this.currentWords = words;
    this.isFinal = final;
    this.rootEl.classList.add('is-visible');

    // Roll up if content exceeds 2 lines
    requestAnimationFrame(() => this._updateRollingScroll());

    if (final) {
      this.scheduleHide(holdMs);
    }
  }

  /**
   * Keyboard fallback mode: progressively reveal a full script line word-by-word
   * and trigger syllable callback for procedural lip-sync.
   */
  typeLine(role, fullText, { onWord, onComplete } = {}) {
    this.stopTyping();
    const words = fullText.trim().split(/\s+/).filter(Boolean);
    if (!words.length) return;

    this.currentRole = null; // Force fresh subtitle block for the new line
    let idx = 0;

    const step = () => {
      idx++;
      const partial = words.slice(0, idx).join(' ');
      const isLast = idx >= words.length;
      this.update(role, partial, { final: isLast, holdMs: 3200 });
      if (onWord) onWord(words[idx - 1], idx, words.length);

      if (isLast) {
        this._typeTimer = null;
        if (onComplete) onComplete();
        return;
      }

      // Natural speech pacing: longer words & punctuation pause slightly longer
      const w = words[idx - 1];
      let delay = Math.max(150, Math.min(340, 110 + w.length * 24));
      if (/[.!?…]$/.test(w)) delay += 280;
      else if (/[,;:]$/.test(w)) delay += 140;

      this._typeTimer = setTimeout(step, delay);
    };

    step();
  }

  stopTyping() {
    if (this._typeTimer) {
      clearTimeout(this._typeTimer);
      this._typeTimer = null;
    }
  }

  scheduleHide(delayMs = 3000) {
    clearTimeout(this._hideTimer);
    this._hideTimer = setTimeout(() => {
      this.hide();
    }, delayMs);
  }

  hide() {
    clearTimeout(this._hideTimer);
    this.stopTyping();
    this.rootEl.classList.remove('is-visible');
    this.currentRole = null;
    this.currentWords = [];
    this.renderedCount = 0;
  }

  _appendWordSpan(word, isFinal, animateIn) {
    const span = document.createElement('span');
    span.className = `sub-word ${isFinal ? 'is-final' : 'is-interim'}`;
    span.textContent = word + ' ';
    if (animateIn) {
      span.classList.add('is-entering');
      requestAnimationFrame(() => {
        requestAnimationFrame(() => {
          span.classList.remove('is-entering');
        });
      });
    }
    this.trackEl.appendChild(span);
  }

  _updateRollingScroll() {
    const viewH = this.viewportEl.clientHeight;
    const trackH = this.trackEl.scrollHeight;
    if (trackH > viewH + 2) {
      const shift = trackH - viewH;
      this.trackEl.style.transform = `translateY(-${shift}px)`;
    } else {
      this.trackEl.style.transform = 'translateY(0px)';
    }
  }
}
