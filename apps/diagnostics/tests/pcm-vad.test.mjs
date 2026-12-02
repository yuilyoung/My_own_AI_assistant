import test from 'node:test';
import assert from 'node:assert/strict';
import {PcmVad} from '../pcm-vad.mjs';

const signal = (rate, ms, amplitude = 0) => new Float32Array(rate * ms / 1000).fill(amplitude);

for (const rate of [16000, 44100, 48000]) {
  test('VAD timestamps are independent of PCM chunk boundaries at ' + rate, () => {
    const vad = new PcmVad(rate);
    const data = new Float32Array(rate);
    data.set(signal(rate, 200, 0.1), rate / 10);
    const expected = [
      {type: 'speech-start', sampleOffset: rate * 180 / 1000},
      {type: 'speech-end', sampleOffset: rate * 550 / 1000},
    ];
    assert.deepEqual(vad.push(data), expected);
    vad.reset();
    const events = [];
    for (let offset = 0; offset < data.length; offset += 2048) {
      events.push(...vad.push(data.subarray(offset, offset + 2048)));
    }
    assert.deepEqual(events, expected);
  });
}

test('short noise bursts and pauses do not trigger transitions; hysteresis holds speech', () => {
  const rate = 16000;
  const vad = new PcmVad(rate);
  assert.deepEqual(vad.push(signal(rate, 60, 0.1)), []);
  assert.deepEqual(vad.push(signal(rate, 30)), []);
  assert.deepEqual(vad.push(signal(rate, 80, 0.1)), [{type: 'speech-start', sampleOffset: 2720}]);
  assert.deepEqual(vad.push(signal(rate, 240)), []);
  assert.deepEqual(vad.push(signal(rate, 100, 0.018)), []);
  assert.deepEqual(vad.push(signal(rate, 250)), [{type: 'speech-end', sampleOffset: 12160}]);
});

test('invalid samples fail without advancing the detector; reset clears partial state', () => {
  const vad = new PcmVad(16000);
  assert.throws(() => vad.push(new Float32Array([0.1, NaN])), TypeError);
  assert.throws(() => vad.push(new Float32Array([1.1])), TypeError);
  assert.throws(() => vad.push([0.1]), TypeError);
  assert.deepEqual(vad.push(signal(16000, 79, 0.1)), []);
  assert.deepEqual(vad.push(signal(16000, 1, 0.1)), [{type: 'speech-start', sampleOffset: 1280}]);
  vad.reset();
  assert.deepEqual(vad.push(signal(16000, 300)), []);
  assert.deepEqual(vad.push(signal(16000, 80, 0.1)), [{type: 'speech-start', sampleOffset: 6080}]);
});

test('invalid rate or thresholds are rejected', () => {
  assert.throws(() => new PcmVad(0), RangeError);
  assert.throws(() => new PcmVad(16000, {startMs: 1}), RangeError);
  assert.throws(() => new PcmVad(16000, {endRms: 0.1}), RangeError);
});
