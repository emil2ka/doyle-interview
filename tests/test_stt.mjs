// Comprehensive verification tests for script data & Web Speech alignment engine.
import assert from 'node:assert/strict';
import { SCRIPT, getNextLineForRole, getPrevLineForRole } from '../js/script.js';
import { alignSpokenToScript, levenshtein } from '../js/remote/stt.js';

assert.equal(SCRIPT.length, 26, 'Expected 26 interview lines');
assert.equal(SCRIPT.filter((l) => l.role === 'I').length, 13, 'Expected 13 Interviewer lines');
assert.equal(SCRIPT.filter((l) => l.role === 'D').length, 13, 'Expected 13 Doyle lines');

// Check animation cue metadata
assert.equal(SCRIPT.find((l) => l.n === 10).cue, 'laugh');
assert.equal(SCRIPT.find((l) => l.n === 24).cue, 'lean_forward');

// Role navigation helpers
assert.equal(getNextLineForRole('I', 1).n, 3);
assert.equal(getPrevLineForRole('D', 6).n, 4);
assert.equal(getPrevLineForRole('I', 1), null);
assert.equal(getNextLineForRole('D', 26), null);

// Levenshtein sanity
assert.equal(levenshtein('sherlock', 'sherlok'), 1);
assert.equal(levenshtein('crowborough', 'croboro'), 4);

// Verify all 26 lines match themselves cleanly at 100% completion
for (const entry of SCRIPT) {
  const spoken = entry.text.toLowerCase().replace(/[^a-z0-9\s']/g, ' ');
  const res = alignSpokenToScript(spoken, entry.text, { isFinal: true });
  assert.equal(res.matched, true, `Line ${entry.n} failed self-alignment`);
  assert.equal(res.completed, true, `Line ${entry.n} failed completion`);
  assert.equal(res.text, entry.text, `Line ${entry.n} output text mismatch`);
}

// Verify realistic noisy STT across lines 1-4 + numbers + years + off-script
const noisyCases = [
  {
    line: 1,
    spoken: 'good evning sir arther thank you for inviting me to your home here in croboro',
    expectMatched: true,
    expectCompleted: true,
  },
  {
    line: 3,
    spoken: 'sir arthur this year you published the last collection of sherlock holmes stories after 40 years how does it feel to say goodbye',
    expectMatched: true,
    expectCompleted: true,
  },
  {
    line: 4,
    spoken: 'honestly a little sad and a little relieved holmes has lived with me since eighteen eighty six he has been a good friend and sometimes a rather difficult guest',
    expectMatched: true,
    expectCompleted: true,
  },
  {
    line: 12,
    spoken: 'not at all several publishers rejected it in the end i sold it for just 25 pounds the real success came in eighteen ninety one when i started writing short stories for the strand magazine',
    expectMatched: true,
    expectCompleted: true,
  },
  {
    line: 18,
    spoken: 'terribly more than 20000 people cancelled their subscriptions to the strand i received angry letters one lady even began her letter with the words you brute',
    expectMatched: true,
    expectCompleted: true,
  },
  {
    line: 1,
    spoken: 'hello everyone can you see the screen properly',
    expectMatched: false,
    expectCompleted: false,
  },
];

for (const tc of noisyCases) {
  const target = SCRIPT.find((l) => l.n === tc.line).text;
  const res = alignSpokenToScript(tc.spoken, target, { isFinal: true });
  assert.equal(res.matched, tc.expectMatched, `Noisy case line ${tc.line} matched mismatch`);
  assert.equal(res.completed, tc.expectCompleted, `Noisy case line ${tc.line} completed mismatch`);
  if (tc.expectMatched && tc.expectCompleted) {
    assert.equal(res.text, target);
  }
}

console.log('ALL 26-LINE & NOISY STT ALIGNMENT TESTS PASSED!');
