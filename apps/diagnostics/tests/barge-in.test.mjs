import test from 'node:test';
import assert from 'node:assert/strict';

test('diagnostics Barge-in waits for speech, keeps recording, and deletes interrupted turns', async t => {
  const saved = new Map();
  function install(name, value) {
    saved.set(name, Object.getOwnPropertyDescriptor(globalThis, name));
    Object.defineProperty(globalThis, name, {value, configurable: true, writable: true});
  }
  t.after(async () => {
    $('stop').onclick?.();
    resolveLate?.();
    await new Promise(resolve => setImmediate(resolve));
    for (const [name, descriptor] of saved) {
      if (descriptor) Object.defineProperty(globalThis, name, descriptor);
      else delete globalThis[name];
    }
  });
  const elements = new Map();
  function element() {
    return {
      value: '', disabled: false, textContent: '', style: {}, children: [],
      setAttribute() {}, querySelector() { return null; }, focus() {},
      append(...items) { this.children.push(...items); },
      replaceChildren(...items) { this.children = items; },
    };
  }
  const $ = id => {
    if (!elements.has(id)) elements.set(id, element());
    return elements.get(id);
  };
  const events = [], calls = [];
  let worklet, source, resolveLate, nextTurn = 0;
  const track = new EventTarget();
  track.readyState = 'live';
  track.stop = () => events.push('mic-stop');
  class Context {
    sampleRate = 16000;
    currentTime = 0;
    destination = {};
    audioWorklet = {addModule: async () => {}};
    async resume() {}
    async close() {}
    async decodeAudioData() { return {}; }
    createMediaStreamSource() { return {connect() {}, disconnect() {}}; }
    createBufferSource() {
      source = {connect() {}, disconnect() {}, start() { events.push('play'); }, stop() { events.push('audio-stop'); }};
      return source;
    }
    createAnalyser() {
      return {fftSize: 512, connect() {}, disconnect() {}, getFloatTimeDomainData: a => a.fill(0.1)};
    }
  }
  class Worklet extends EventTarget {
    port = {postMessage() {}, onmessage: null};
    constructor() { super(); worklet = this; }
    connect() {}
    disconnect() {}
  }
  install('document', {getElementById: $, createElement: element});
  install('location', {hash: ''});
  install('sessionStorage', {getItem: () => '', setItem() {}});
  install('addEventListener', () => {});
  install('navigator', {mediaDevices: {getUserMedia: async () => ({getTracks: () => [track], getAudioTracks: () => [track]})}});
  install('AudioContext', Context);
  install('AudioWorkletNode', Worklet);
  install('requestAnimationFrame', () => 1);
  install('cancelAnimationFrame', () => {});
  const json = data => ({ok: true, status: 200, json: async () => data});
  install('fetch', async (path, options = {}) => {
    const method = options.method ?? 'GET';
    calls.push([path, method]);
    assert.equal(options.headers.Authorization, 'Bearer test-token');
    if (path === '/api/status') return json({stt_enabled: true, profile: 'local'});
    if (path === '/api/sessions' && method === 'POST') return json({id: 'assistant-session'});
    if (path.endsWith('/memories') || path.endsWith('/notes')) return json([]);
    if (method === 'DELETE') return {ok: true, status: 204};
    if (path.endsWith('/turns') && method === 'POST') {
      nextTurn++;
      if (nextTurn === 2) return new Promise(resolve => { resolveLate = () => resolve(json({id: 'late'})); });
      return json({id: 'old'});
    }
    if (path.endsWith('/turns/old')) return json({status: 'completed', segments: [{text: '답변', audio_id: 'audio'}]});
    if (path.endsWith('/audio/audio')) return {ok: true, arrayBuffer: async () => new ArrayBuffer(4)};
    if (path.endsWith('/transcriptions') && method === 'POST') {
      assert.ok(events.includes('mic-stop'));
      return json({id: 'stt'});
    }
    if (path.endsWith('/transcriptions/stt')) return json({status: 'completed', text: '새 질문'});
    assert.fail('unexpected request: ' + method + ' ' + path);
  });
  const event = {preventDefault() {}};
  const tick = () => new Promise(resolve => setImmediate(resolve));
  async function until(predicate) {
    for (let i = 0; i < 100 && !predicate(); i++) await tick();
    assert.ok(predicate(), 'condition did not become true');
  }
  const onset = () => worklet.port.onmessage({data: {type: 'speech-start'}});
  const finish = () => worklet.port.onmessage({data: {
    type: 'utterance', reason: 'silence', pcm: new Float32Array(8000).fill(0.125),
  }});
  await import('../app.mjs');
  $('token').value = 'test-token';
  await $('pairing').onsubmit(event);
  $('message').value = '첫 질문';
  const first = $('chat').onsubmit(event);
  await until(() => events.includes('play'));
  await $('auto-microphone').onclick();
  assert.ok(source);
  assert.ok(!events.includes('audio-stop'));
  assert.equal($('send').disabled, true);
  onset();
  assert.ok(events.includes('audio-stop'));
  assert.ok(!events.includes('mic-stop'));
  assert.ok(calls.some(([path, method]) => path.endsWith('/turns/old') && method === 'DELETE'));
  assert.equal($('stop').disabled, false);
  await first;
  finish();
  await until(() => $('message').value === '새 질문');
  assert.equal(nextTurn, 1, 'transcript requires manual send');
  assert.equal($('send').disabled, false);
  assert.equal($('level').style.width, '0%');

  // A cancelled POST must remain readable so that the late server turn is deleted.
  const second = $('chat').onsubmit(event);
  await until(() => typeof resolveLate === 'function');
  await $('auto-microphone').onclick();
  onset();
  resolveLate();
  await second;
  assert.ok(calls.some(([path, method]) => path.endsWith('/turns/late') && method === 'DELETE'));
  finish();
  await until(() => $('message').value === '새 질문');
  assert.equal(nextTurn, 2);
  $('stop').onclick();
});
