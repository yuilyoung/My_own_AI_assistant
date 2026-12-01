import {PcmVad} from './pcm-vad.mjs';

// One explicitly armed utterance, with 200 ms pre-roll (including the 80 ms
// onset confirmation) and the existing 30 s WAV capture limit. No I/O.
// Consumers must stop the microphone on completion or cancellation.
export class PcmUtterance {
  constructor(sampleRate) {
    this.vad = new PcmVad(sampleRate);
    this.frame = new Float32Array(this.vad.frameSize);
    this.reset();
  }

  reset() {
    this.vad.reset();
    this.frame.fill(0);
    this.used = 0;
    this.history = [];
    this.recording = null;
    this.done = false;
  }

  push(chunk) {
    if (this.done) return [];
    if (!(chunk instanceof Float32Array) || !chunk.every(value => Number.isFinite(value) && Math.abs(value) <= 1)) {
      throw new TypeError('Invalid PCM samples');
    }
    const events = [];
    for (let offset = 0; offset < chunk.length && !this.done;) {
      const count = Math.min(this.frame.length - this.used, chunk.length - offset);
      this.frame.set(chunk.subarray(offset, offset + count), this.used);
      this.used += count;
      offset += count;
      if (this.used < this.frame.length) continue;
      this.used = 0;
      const [transition] = this.vad.push(this.frame);
      const copy = this.frame.slice();
      if (!this.recording) {
        this.history.push(copy);
        if (this.history.length > 20) this.history.shift();
        if (transition?.type === 'speech-start') {
          this.recording = this.history;
          this.history = [];
          events.push(transition);
        }
      } else {
        this.recording.push(copy);
      }
      if (this.recording && (transition?.type === 'speech-end' || this.recording.length === 3000)) {
        const pcm = new Float32Array(this.recording.length * this.frame.length);
        this.recording.forEach((part, index) => pcm.set(part, index * this.frame.length));
        const reason = transition?.type === 'speech-end' ? 'silence' : 'limit';
        const sampleOffset = this.vad.samples;
        this.reset();
        this.done = true;
        events.push({type: 'utterance', reason, sampleOffset, pcm});
      }
    }
    return events;
  }
}
