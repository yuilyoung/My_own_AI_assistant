import test from 'node:test';
import assert from 'node:assert/strict';

let Processor;
globalThis.AudioWorkletProcessor = class {
  constructor() {
    this.messages = [];
    this.port = {postMessage: (message, transfer = []) => {
      this.messages.push(structuredClone(message, {transfer}));
    }};
  }
};
globalThis.registerProcessor = (name, ctor) => {
  assert.equal(name, 'local-vad-capture');
  Processor = ctor;
};
await import('../vad-capture-worklet.mjs');

function make(rate = 16000) {
  globalThis.sampleRate = rate;
  return new Processor();
}
function feed(processor, data, stereo = false) {
  let running = true;
  for (let offset = 0; offset < data.length && running; offset += 128) {
    const chunk = data.subarray(offset, offset + 128);
    const output = new Float32Array(chunk.length).fill(1);
    running = processor.process([stereo ? [chunk, chunk] : [chunk]], [[output]]);
    assert.ok(output.every(value => value === 0));
  }
  return running;
}
for (const rate of [16000, 44100, 48000]) {
  test(`one utterance and onset signal at ${rate} Hz`, () => {
    const processor = make(rate);
    const signal = new Float32Array(rate);
    signal.fill(0.125, rate * 0.3, rate * 0.5);
    assert.equal(feed(processor, signal, true), false);
    assert.deepEqual(processor.messages, [
      {type: 'speech-start', sampleOffset: rate * 0.38},
      {type: 'utterance', reason: 'silence', sampleOffset: rate * 0.75,
        pcm: signal.slice(rate * 0.18, rate * 0.75)},
    ]);
    assert.equal(processor.capture.recording, null);
    assert.equal(feed(processor, signal), false);
    assert.equal(processor.messages.length, 2);
  });
}
test('cancellation discards pre-roll and partial speech', () => {
  const processor = make();
  assert.equal(feed(processor, new Float32Array(3200).fill(0.125)), true);
  processor.port.onmessage({data: 'cancel'});
  assert.equal(feed(processor, new Float32Array(8000)), false);
  assert.deepEqual(processor.messages, [{type: 'speech-start', sampleOffset: 1280}]);
  assert.equal(processor.capture.recording, null);
  assert.equal(processor.capture.history.length, 0);
});
test('no-speech wait ends without publishing microphone PCM', () => {
  const processor = make();
  assert.equal(feed(processor, new Float32Array(160000)), false);
  assert.deepEqual(processor.messages, [{type: 'no-speech'}]);
  assert.equal(processor.capture.history.length, 0);
});
test('onset at wait boundary keeps remaining samples and completes', () => {
  const processor = make();
  const data = new Float32Array(160000 + 16000);
  data.fill(0.125, 160000 - 1280, 160000 + 1600);
  assert.equal(feed(processor, data), false);
  assert.equal(processor.messages[0].sampleOffset, 160000);
  assert.equal(processor.messages[1].sampleOffset, 165600);
  assert.deepEqual(processor.messages[1].pcm, data.slice(156800, 165600));
});
test('invalid PCM terminates with a generic error and no audio', () => {
  const processor = make();
  assert.equal(feed(processor, new Float32Array([NaN])), false);
  assert.deepEqual(processor.messages, [{type: 'capture-error'}]);
  assert.equal(processor.capture.history.length, 0);
});
