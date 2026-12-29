import test from 'node:test';
import assert from 'node:assert/strict';
import {VadMicrophoneRecorder} from '../vad-recorder.mjs';
import {VoiceInput} from '../voice-input.mjs';

function fixture() {
  const events = [];
  const track = new EventTarget();
  track.readyState = 'live';
  track.stop = () => events.push('track-stop');
  const stream = {getTracks: () => [track], getAudioTracks: () => [track]};
  let node;
  class Context {
    sampleRate = 16000;
    destination = {};
    audioWorklet = {addModule: async url => {
      assert.ok(url.pathname.endsWith('/vad-capture-worklet.mjs'));
    }};
    async resume() {}
    async close() { events.push('context-close'); }
    createMediaStreamSource() { return {connect() {}, disconnect() { events.push('source-disconnect'); }}; }
  }
  class Worklet extends EventTarget {
    constructor(context, name) {
      super();
      assert.equal(name, 'local-vad-capture');
      this.port = {postMessage: msg => events.push(msg), onmessage: null};
      node = this;
    }
    connect() {}
    disconnect() { events.push('node-disconnect'); }
  }
  const deps = {mediaDevices: {getUserMedia: async constraints => {
    assert.equal(constraints.audio.echoCancellation, true);
    assert.equal(constraints.video, false);
    return stream;
  }}, AudioContext: Context, AudioWorkletNode: Worklet};
  const recorder = new VadMicrophoneRecorder(deps);
  const publish = data => node.port.onmessage?.({data});
  const onset = () => publish({type: 'speech-start', sampleOffset: 1280});
  const complete = () => publish({type: 'utterance', reason: 'silence', sampleOffset: 8000, pcm: new Float32Array(8000).fill(0.125)});
  return {events, track, recorder, deps, publish, onset, complete, get node() { return node; }};
}

test('explicit opt-in capture closes physical resources before returning PCM16 WAV', async () => {
  const f = fixture();
  let complete = 0;
  await f.recorder.start(() => {
    assert.ok(f.events.includes('track-stop'));
    complete++;
  });
  const late = f.node.port.onmessage;
  f.onset();
  f.complete();
  late({data: {type: 'no-speech'}});
  const wav = await f.recorder.finish();
  assert.equal(complete, 1);
  assert.equal(wav.byteLength, 44 + 8000 * 2);
  assert.equal(new DataView(wav).getUint32(24, true), 16000);
  assert.equal(f.events.filter(event => event === 'track-stop').length, 1);
  assert.equal(f.recorder.capture, null);
  assert.ok(!f.events.includes('finish'));
});

test('no speech and invalid PCM fail without an utterance', async () => {
  for (const data of [{type: 'no-speech'}, {type: 'utterance', reason: 'silence', pcm: new Float32Array([NaN])}]) {
    const f = fixture();
    let failures = 0;
    await f.recorder.start(() => assert.fail('must not complete'), () => failures++);
    if (data.type === 'utterance') f.onset();
    f.publish(data);
    assert.equal(failures, 1);
    assert.equal(f.recorder.capture, null);
    assert.ok(f.events.includes('track-stop'));
  }
});

test('stale worklet messages cannot complete a new capture', async () => {
  const f = fixture();
  await f.recorder.start(() => assert.fail('old capture completed'));
  const old = f.node.port.onmessage;
  f.onset();
  f.recorder.cancel();
  let completed = 0;
  await f.recorder.start(() => completed++);
  old({data: {type: 'utterance', reason: 'silence', pcm: new Float32Array(8000)}});
  assert.equal(completed, 0);
  f.onset();
  f.complete();
  await f.recorder.finish();
  assert.equal(completed, 1);
});

test('cancel while permission is pending stops a late stream', async () => {
  const f = fixture();
  let resolve;
  f.deps.mediaDevices.getUserMedia = () => new Promise(done => { resolve = done; });
  const pending = f.recorder.start();
  f.recorder.cancel();
  resolve({getTracks: () => [f.track]});
  await assert.rejects(pending, {name: 'AbortError'});
  assert.equal(f.recorder.capture, null);
  assert.deepEqual(f.events, ['track-stop']);
});

test('track ended or processor error releases resources', async () => {
  for (const type of ['ended', 'processorerror']) {
    const f = fixture();
    let failures = 0;
    await f.recorder.start(() => assert.fail('must not complete'), () => failures++);
    (type === 'ended' ? f.track : f.node).dispatchEvent(new Event(type));
    assert.equal(failures, 1);
    assert.equal(f.recorder.capture, null);
    assert.ok(f.events.includes('context-close'));
  }
});

test('VoiceInput submits a session-scoped WAV after VAD ends, only returning transcript', async () => {
  const f = fixture();
  const calls = [];
  let transcript;
  const voice = new VoiceInput({
    recorder: f.recorder,
    request: async (path, options = {}) => {
      calls.push([path, options.method ?? 'GET']);
      if (options.method === 'POST') {
        assert.equal(options.headers['Content-Type'], 'audio/wav');
        assert.ok(options.body instanceof ArrayBuffer);
        assert.ok(f.events.includes('track-stop'));
        return {id: 'job'};
      }
      if (options.method === 'DELETE') return null;
      return {status: 'completed', text: '안녕하세요'};
    },
    onResult: value => { transcript = value; },
    onError: error => assert.fail(error),
  });
  await voice.start('assistant-session');
  f.onset();
  assert.deepEqual(calls, []);
  f.complete();
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(transcript, '안녕하세요');
  assert.equal(voice.kind, 'idle');
  assert.deepEqual(calls, [
    ['/sessions/assistant-session/transcriptions', 'POST'],
    ['/sessions/assistant-session/transcriptions/job', 'GET'],
    ['/sessions/assistant-session/transcriptions/job', 'DELETE'],
  ]);
});

test('speech onset is forwarded once to the current session without releasing its microphone', async t => {
  const f = fixture();
  t.after(() => f.recorder.cancel());
  const onsets = [];
  const voice = new VoiceInput({
    recorder: f.recorder,
    request: async () => assert.fail('no STT before completion'),
    onSpeechStart: sid => {
      assert.ok(!f.events.includes('track-stop'));
      onsets.push(sid);
    },
    onError: error => assert.fail(error),
  });
  await voice.start('assistant-session');
  const old = f.node.port.onmessage;
  f.onset();
  assert.deepEqual(onsets, ['assistant-session']);
  assert.equal(voice.kind, 'recording');
  voice.cancel();
  await voice.start('companion-session');
  old({data: {type: 'speech-start'}});
  assert.deepEqual(onsets, ['assistant-session']);
  // A fresh capture must not receive the previous session's event.
  f.events.length = 0;
  f.onset();
  assert.deepEqual(onsets, ['assistant-session', 'companion-session']);
  voice.cancel();
});

test('speech onset callback failure releases the capture rather than leaving the microphone open', async t => {
  const f = fixture();
  t.after(() => f.recorder.cancel());
  const errors = [];
  await f.recorder.start(() => assert.fail('must not complete'), error => errors.push(error),
    () => { throw new Error('callback failed'); });
  f.onset();
  assert.equal(errors.length, 1);
  assert.ok(f.events.includes('track-stop'));
  assert.equal(f.recorder.capture, null);
});
