import {MicrophoneRecorder} from './recorder.mjs';

const aborted = () => new DOMException('Recording cancelled', 'AbortError');

// Explicitly armed, one-shot capture. Reuse the manual recorder's generation,
// cleanup and 16 kHz WAV conversion, but never request a manual finish message.
export class VadMicrophoneRecorder extends MicrophoneRecorder {
  cancel() {
    try { this.capture?.node?.port.postMessage('cancel'); } catch {}
    super.cancel();
  }

  async start(onComplete = () => {}, onFailure = () => {}, onSpeechStart = () => {}) {
    this.cancel();
    const generation = this.generation;
    const capture = {chunks: [], frames: 0, done: false};
    this.capture = capture;
    const current = () => this.generation === generation && this.capture === capture && !capture.released;
    const fail = message => {
      if (!current()) return;
      this.cancel();
      onFailure(new Error(message));
    };
    const watchdog = (ms, message) => {
      clearTimeout(capture.timer);
      capture.timer = setTimeout(() => fail(message), ms);
    };
    try {
      const media = this.deps.mediaDevices ?? globalThis.navigator?.mediaDevices;
      if (!media?.getUserMedia) throw new Error('마이크를 사용할 수 없습니다. localhost 또는 HTTPS를 사용하세요.');
      const stream = await media.getUserMedia({audio: {channelCount: 1, echoCancellation: true, noiseSuppression: true}, video: false});
      if (!current()) { stream.getTracks().forEach(track => track.stop()); throw aborted(); }
      capture.stream = stream;
      capture.tracks = stream.getAudioTracks?.() ?? stream.getTracks();
      if (!capture.tracks.length || capture.tracks.some(track => track.readyState === 'ended')) {
        throw new Error('사용 가능한 마이크 트랙이 없습니다.');
      }
      capture.onEnded = () => fail('마이크 연결이 중단되었습니다.');
      for (const track of capture.tracks) track.addEventListener?.('ended', capture.onEnded);
      const Context = this.deps.AudioContext ?? globalThis.AudioContext;
      capture.context = new Context();
      capture.rate = capture.context.sampleRate;
      await capture.context.resume();
      if (!current()) throw aborted();
      await capture.context.audioWorklet.addModule(new URL('./vad-capture-worklet.mjs', import.meta.url));
      if (!current()) throw aborted();
      const Worklet = this.deps.AudioWorkletNode ?? globalThis.AudioWorkletNode;
      capture.node = new Worklet(capture.context, 'local-vad-capture', {numberOfInputs: 1, numberOfOutputs: 1, outputChannelCount: [1]});
      capture.onProcessorError = () => fail('자동 음성 감지 처리기가 중단되었습니다.');
      capture.node.addEventListener?.('processorerror', capture.onProcessorError);
      capture.node.port.onmessage = ({data}) => {
        if (!current()) return;
        if (data?.type === 'speech-start' && !capture.started) {
          capture.started = true;
          watchdog(32_000, '발화 종료 감지 시간이 초과되었습니다.');
          try { onSpeechStart(); } catch { fail('발화 시작 처리에 실패했습니다.'); }
          return;
        }
        if (data?.type === 'utterance' && capture.started &&
            ['silence', 'limit'].includes(data.reason) &&
            data.pcm instanceof Float32Array &&
            data.pcm.length >= Math.ceil(capture.rate / 10) &&
            data.pcm.length <= capture.rate * 30 &&
            data.pcm.every(value => Number.isFinite(value) && Math.abs(value) <= 1)) {
          capture.chunks = [data.pcm];
          capture.frames = data.pcm.length;
          capture.done = true;
          this.release(capture); // Stop physical capture before handing WAV to STT.
          onComplete();
          return;
        }
        fail(data?.type === 'no-speech' ? '음성이 감지되지 않았습니다. 다시 시도하세요.' : '자동 음성 감지 데이터 오류입니다.');
      };
      capture.source = capture.context.createMediaStreamSource(stream);
      capture.source.connect(capture.node);
      capture.node.connect(capture.context.destination);
      watchdog(12_000, '마이크 입력 대기 시간이 초과되었습니다.');
    } catch (error) {
      this.release(capture);
      if (this.capture === capture) this.capture = null;
      throw error;
    }
  }

  async finish() {
    if (!this.capture?.done) throw new Error('자동 발화 감지가 끝나지 않았습니다.');
    return super.finish();
  }
}
