// Speech-to-Text (Web Speech API) + greedy script-alignment engine.
// Aligns spoken interim/final words against the expected script line using Levenshtein distance
// so subtitles stay clean, punctuated, and error-free while tracking spoken progress.

const NUMBER_MAP = {
  '25': ['twenty', 'five'],
  '40': ['forty'],
  '20000': ['twenty', 'thousand'],
  '20,000': ['twenty', 'thousand'],
  '1886': ['1886'],
  '1887': ['1887'],
  '1891': ['1891'],
  '1893': ['1893'],
  '1903': ['1903'],
  '1927': ['1927'],
};

const YEAR_READOUTS = {
  '1886': [['eighteen', 'eighty', 'six']],
  '1887': [['eighteen', 'eighty', 'seven']],
  '1891': [['eighteen', 'ninety', 'one']],
  '1893': [['eighteen', 'ninety', 'three']],
  '1903': [['nineteen', 'oh', 'three'], ['nineteen', 'zero', 'three'], ['nineteen', 'hundred', 'three']],
  '1927': [['nineteen', 'twenty', 'seven']],
};

export function normalizeWord(word) {
  return word
    .toLowerCase()
    .replace(/[’']/g, "'")
    .replace(/[^a-z0-9']/g, '')
    .replace(/^'+|'+$/g, '');
}

export function tokenizeForAlign(text) {
  // Split hyphenated compounds ("twenty-five") into separate tokens for alignment
  const rawTokens = text
    .replace(/[—–…]/g, ' ')
    .replace(/(\d),(\d)/g, '$1$2')
    .replace(/-/g, ' ')
    .split(/\s+/)
    .filter(Boolean);

  const result = [];
  for (const tok of rawTokens) {
    const clean = normalizeWord(tok);
    if (!clean) continue;
    if (NUMBER_MAP[clean]) {
      result.push(...NUMBER_MAP[clean]);
    } else {
      result.push(clean);
    }
  }
  return result;
}

/**
 * Split a script line into display tokens (preserving original punctuation and whitespace)
 * and map each alignment word index back to the display token index.
 */
export function buildScriptTokenMap(scriptText) {
  const displayTokens = scriptText.trim().split(/\s+/).filter(Boolean);
  const alignWords = [];
  const alignToDisplayIdx = [];

  displayTokens.forEach((tok, idx) => {
    const subParts = tok
      .replace(/[—–…]/g, ' ')
      .replace(/-/g, ' ')
      .split(/\s+/)
      .filter(Boolean);

    for (const part of subParts) {
      const norm = normalizeWord(part);
      if (!norm) continue;
      if (NUMBER_MAP[norm]) {
        for (const w of NUMBER_MAP[norm]) {
          alignWords.push(w);
          alignToDisplayIdx.push(idx);
        }
      } else {
        alignWords.push(norm);
        alignToDisplayIdx.push(idx);
      }
    }
  });

  return { displayTokens, alignWords, alignToDisplayIdx };
}

export function levenshtein(a, b) {
  if (a === b) return 0;
  const al = a.length;
  const bl = b.length;
  if (al === 0) return bl;
  if (bl === 0) return al;

  let prev = new Array(bl + 1);
  let curr = new Array(bl + 1);
  for (let j = 0; j <= bl; j++) prev[j] = j;

  for (let i = 1; i <= al; i++) {
    curr[0] = i;
    const ca = a.charCodeAt(i - 1);
    for (let j = 1; j <= bl; j++) {
      const cost = ca === b.charCodeAt(j - 1) ? 0 : 1;
      curr[j] = Math.min(
        prev[j] + 1,
        curr[j - 1] + 1,
        prev[j - 1] + cost
      );
    }
    [prev, curr] = [curr, prev];
  }
  return prev[bl];
}

export function wordsMatch(spokenWord, scriptWord) {
  if (!spokenWord || !scriptWord) return false;
  if (spokenWord === scriptWord) return true;
  // Strip apostrophes to tolerate "it's" vs "its" or "weren't" vs "werent"
  const sa = spokenWord.replace(/'/g, '');
  const sb = scriptWord.replace(/'/g, '');
  if (sa === sb) return true;
  const maxLen = Math.max(sa.length, sb.length);
  if (maxLen <= 2) return sa === sb;
  const dist = levenshtein(sa, sb);
  return dist <= maxLen / 3;
}

/**
 * Align spoken text against expected script line.
 * Returns:
 *   - matched: boolean (true if >= 50% of spoken words align with the script)
 *   - text: clean script prefix (if matched) or formatted raw speech (if off-script)
 *   - displayWordCount: how many display tokens in the script line have been reached
 *   - coverage: ratio of script line covered (0..1)
 *   - completed: boolean (true if coverage >= 0.8)
 */
export function alignSpokenToScript(spokenText, scriptText, { isFinal = false } = {}) {
  const trimmed = (spokenText || '').trim();
  if (!trimmed) {
    return {
      matched: false,
      text: '',
      displayWordCount: 0,
      coverage: 0,
      completed: false,
    };
  }

  const spokenWords = tokenizeForAlign(trimmed);
  if (!spokenWords.length) {
    return {
      matched: false,
      text: '',
      displayWordCount: 0,
      coverage: 0,
      completed: false,
    };
  }

  const { displayTokens, alignWords, alignToDisplayIdx } = buildScriptTokenMap(scriptText);
  if (!alignWords.length) {
    return {
      matched: false,
      text: formatRawSpeech(trimmed, isFinal),
      displayWordCount: 0,
      coverage: 0,
      completed: false,
    };
  }

  // Greedy alignment with lookahead window so skipped/misheard words don't break matching
  let scriptIdx = 0;
  let matchedSpoken = 0;
  let lastMatchedScriptIdx = -1;
  const lookahead = 5;

  for (let s = 0; s < spokenWords.length; s++) {
    const sw = spokenWords[s];
    const maxJ = Math.min(alignWords.length - 1, scriptIdx + lookahead);
    let found = -1;

    for (let j = scriptIdx; j <= maxJ; j++) {
      const target = alignWords[j];
      if (wordsMatch(sw, target)) {
        found = j;
        break;
      }
      // Handle spoken years like "eighteen eighty six" matching "1886"
      if (YEAR_READOUTS[target]) {
        for (const seq of YEAR_READOUTS[target]) {
          if (wordsMatch(sw, seq[0])) {
            let allOk = true;
            for (let k = 1; k < seq.length; k++) {
              if (s + k >= spokenWords.length || !wordsMatch(spokenWords[s + k], seq[k])) {
                allOk = false;
                break;
              }
            }
            if (allOk) {
              found = j;
              matchedSpoken += seq.length - 1;
              s += seq.length - 1;
              break;
            }
          }
        }
        if (found !== -1) break;
      }
    }

    if (found !== -1) {
      matchedSpoken++;
      lastMatchedScriptIdx = found;
      scriptIdx = found + 1;
    }
  }

  const matchRatio = matchedSpoken / spokenWords.length;
  const coverage = lastMatchedScriptIdx >= 0
    ? (lastMatchedScriptIdx + 1) / alignWords.length
    : 0;

  if (matchRatio >= 0.5 && lastMatchedScriptIdx >= 0) {
    const reachedDisplayIdx = alignToDisplayIdx[lastMatchedScriptIdx];
    const completed = coverage >= 0.8;
    // When final & completed (>= 80% of line spoken), show the complete polished line
    const sliceEnd = (isFinal && completed) ? displayTokens.length : (reachedDisplayIdx + 1);
    const outText = displayTokens.slice(0, sliceEnd).join(' ');
    return {
      matched: true,
      text: outText,
      displayWordCount: sliceEnd,
      coverage,
      completed,
    };
  }

  return {
    matched: false,
    text: formatRawSpeech(trimmed, isFinal),
    displayWordCount: 0,
    coverage: 0,
    completed: false,
  };
}

export function formatRawSpeech(raw, addPeriod = false) {
  const clean = raw.trim().replace(/\s+/g, ' ');
  if (!clean) return '';
  let out = clean.charAt(0).toUpperCase() + clean.slice(1);
  if (addPeriod && !/[.!?…]$/.test(out)) {
    out += '.';
  }
  return out;
}

export function isSpeechRecognitionSupported() {
  return Boolean(window.SpeechRecognition || window.webkitSpeechRecognition);
}

export function isIOSDevice() {
  const ua = navigator.userAgent || '';
  return /iP(hone|ad|od)/i.test(ua) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
}

/**
 * Push-to-talk Web Speech API controller with iOS auto-restart and graceful finalization.
 */
export class SpeechController {
  constructor({ lang = 'en-GB', onResult, onFinalDone, onError } = {}) {
    this.lang = lang;
    this.onResult = onResult || (() => {});
    this.onFinalDone = onFinalDone || (() => {});
    this.onError = onError || (() => {});

    this.recognition = null;
    this.holding = false;
    this.accumulatedFinal = '';
    this.lastInterim = '';
    this._stopTimer = null;
    this._stopping = false;
  }

  setLang(lang) {
    this.lang = lang;
  }

  startHold() {
    if (!isSpeechRecognitionSupported()) {
      this.onError('unsupported');
      return false;
    }
    clearTimeout(this._stopTimer);
    this.holding = true;
    this._stopping = false;
    this.accumulatedFinal = '';
    this.lastInterim = '';
    this._spawnRecognition();
    return true;
  }

  stopHold() {
    this.holding = false;
    if (!this.recognition) {
      this._finishFinal();
      return;
    }
    this._stopping = true;
    try {
      this.recognition.stop();
    } catch {
      this._finishFinal();
      return;
    }
    // Wait up to 1.5s for the final STT result before concluding
    clearTimeout(this._stopTimer);
    this._stopTimer = setTimeout(() => {
      if (this._stopping) {
        this._stopping = false;
        this._cleanupRecognition();
        this._finishFinal();
      }
    }, 1500);
  }

  _spawnRecognition() {
    this._cleanupRecognition();
    const Ctor = window.SpeechRecognition || window.webkitSpeechRecognition;
    const rec = new Ctor();
    rec.lang = this.lang;
    rec.interimResults = true;
    rec.continuous = true;
    rec.maxAlternatives = 1;
    this.recognition = rec;

    let sessionFinal = '';

    rec.onresult = (event) => {
      let interim = '';
      let newFinals = '';

      for (let i = event.resultIndex; i < event.results.length; i++) {
        const res = event.results[i];
        const transcript = res[0]?.transcript || '';
        if (res.isFinal) {
          newFinals += (newFinals ? ' ' : '') + transcript.trim();
        } else {
          interim += (interim ? ' ' : '') + transcript.trim();
        }
      }

      if (newFinals) {
        sessionFinal = (sessionFinal ? sessionFinal + ' ' : '') + newFinals;
      }
      this.lastInterim = interim;

      const combined = [this.accumulatedFinal, sessionFinal, interim]
        .filter(Boolean)
        .join(' ')
        .trim();

      const isFinalNow = Boolean(newFinals) && !interim && !this.holding;
      if (combined) {
        this.onResult({ rawText: combined, isFinal: isFinalNow });
      }
    };

    rec.onerror = (event) => {
      const code = event?.error || 'unknown';
      if (code === 'no-speech' || code === 'aborted') {
        return;
      }
      this.onError(code);
    };

    rec.onend = () => {
      if (sessionFinal) {
        this.accumulatedFinal = [this.accumulatedFinal, sessionFinal].filter(Boolean).join(' ').trim();
        sessionFinal = '';
      }
      if (this.holding) {
        // iOS Safari stops SpeechRecognition on short pauses; auto-restart while holding!
        setTimeout(() => {
          if (this.holding) {
            this._spawnRecognition();
          }
        }, 60);
      } else if (this._stopping) {
        clearTimeout(this._stopTimer);
        this._stopping = false;
        this._cleanupRecognition();
        this._finishFinal();
      }
    };

    try {
      rec.start();
    } catch {
      this.onError('start-failed');
    }
  }

  _cleanupRecognition() {
    if (!this.recognition) return;
    try {
      this.recognition.onresult = null;
      this.recognition.onerror = null;
      this.recognition.onend = null;
      this.recognition.abort();
    } catch {}
    this.recognition = null;
  }

  _finishFinal() {
    const finalRaw = [this.accumulatedFinal, this.lastInterim].filter(Boolean).join(' ').trim();
    this.accumulatedFinal = '';
    this.lastInterim = '';
    this.onFinalDone(finalRaw);
  }
}
