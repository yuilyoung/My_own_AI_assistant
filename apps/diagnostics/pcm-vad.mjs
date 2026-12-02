// Local energy-based endpoint detector. No microphone, timers, network or PCM retention.
// Fixed 10 ms analysis frames make decisions independent of incoming chunk boundaries.
export class PcmVad {
  constructor(sampleRate, {startRms = 0.025, endRms = 0.012, startMs = 80, endMs = 250} = {}) {
    if (!Number.isInteger(sampleRate) || sampleRate < 8000 || sampleRate > 192000 || sampleRate % 100 !== 0 ||
        !Number.isFinite(startRms) || !Number.isFinite(endRms) || endRms <= 0 || startRms <= endRms || startRms > 1 ||
        !Number.isInteger(startMs) || startMs < 10 || startMs > 30000 || startMs % 10 !== 0 ||
        !Number.isInteger(endMs) || endMs < 10 || endMs > 30000 || endMs % 10 !== 0) {
      throw new RangeError('Invalid VAD configuration');
    }
    this.frameSize = sampleRate / 100;
    this.startRms = startRms;
    this.endRms = endRms;
    this.startFrames = startMs / 10;
    this.endFrames = endMs / 10;
    this.reset();
  }

  reset() {
    this.speaking = false;
    this.run = 0;
    this.samples = 0;
    this.used = 0;
    this.energy = 0;
  }

  // sampleOffset is the detection point, not an estimate of the actual utterance boundary.
  push(chunk) {
    if (!(chunk instanceof Float32Array) || !chunk.every(value => Number.isFinite(value) && Math.abs(value) <= 1)) {
      throw new TypeError('Invalid PCM samples');
    }
    const events = [];
    for (const value of chunk) {
      this.energy += value * value;
      this.samples++;
      if (++this.used !== this.frameSize) continue;
      const rms = Math.sqrt(this.energy / this.frameSize);
      this.used = 0;
      this.energy = 0;
      const candidate = this.speaking ? rms <= this.endRms : rms >= this.startRms;
      this.run = candidate ? this.run + 1 : 0;
      const required = this.speaking ? this.endFrames : this.startFrames;
      if (this.run >= required) {
        this.speaking = !this.speaking;
        this.run = 0;
        events.push({type: this.speaking ? 'speech-start' : 'speech-end', sampleOffset: this.samples});
      }
    }
    return events;
  }
}
