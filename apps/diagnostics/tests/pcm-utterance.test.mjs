import test from 'node:test';
import assert from 'node:assert/strict';
import {PcmUtterance} from '../pcm-utterance.mjs';

const rate = 16000;
const signal = (ms, amplitude = 0) => new Float32Array(rate * ms / 1000).fill(amplitude);

for (const hz of [16000, 44100, 48000]) {
  test(`pre-roll and endpoint preserve speech across chunk boundaries at ${hz}`, () => {
    const data = new Float32Array(hz);
    data.fill(0.1, hz * 0.3, hz * 0.5);
    const expected = [
      {type: 'speech-start', sampleOffset: hz * 380 / 1000},
      {type: 'utterance', reason: 'silence', sampleOffset: hz * 750 / 1000,
        pcm: data.slice(hz * 180 / 1000, hz * 750 / 1000)},
    ];
    for (const chunkSize of [data.length, 127, 2048]) {
      const capture = new PcmUtterance(hz);
      const events = [];
      for (let offset = 0; offset < data.length; offset += chunkSize) {
        events.push(...capture.push(data.subarray(offset, offset + chunkSize)));
      }
      assert.deepEqual(events, expected);
      assert.deepEqual(capture.push(data), []);
    }
  });
}

test('silence and brief noise never emit an utterance', () => {
  const capture = new PcmUtterance(rate);
  assert.deepEqual(capture.push(signal(3000)), []);
  assert.deepEqual(capture.push(signal(60, 0.1)), []);
  assert.deepEqual(capture.push(signal(1000)), []);
  assert.equal(capture.history.length, 20);
});

test('long speech is bounded to 30 seconds including pre-roll', () => {
  const capture = new PcmUtterance(rate);
  capture.push(signal(500));
  const events = capture.push(signal(31000, 0.1));
  assert.equal(events.length, 2);
  assert.equal(events[1].reason, 'limit');
  assert.equal(events[1].pcm.length, rate * 30);
  assert.deepEqual(capture.push(signal(1000, 0.1)), []);
  assert.equal(capture.recording, null);
});

test('reset discards buffered speech and invalid input is atomic', () => {
  const capture = new PcmUtterance(rate);
  capture.push(signal(100, 0.1));
  capture.reset();
  assert.throws(() => capture.push(new Float32Array([0.1, NaN])), TypeError);
  assert.deepEqual(capture.push(signal(79, 0.1)), []);
  assert.deepEqual(capture.push(signal(1, 0.1)), [{type: 'speech-start', sampleOffset: 1280}]);
  const [event] = capture.push(signal(250));
  assert.equal(event.pcm.length, rate * 330 / 1000);
  assert.equal(event.reason, 'silence');
});
