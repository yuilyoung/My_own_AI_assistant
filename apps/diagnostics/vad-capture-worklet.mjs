import {PcmUtterance} from './pcm-utterance.mjs';

// Opt-in, one-shot AudioWorklet. The owner must stop tracks and close its
// context on terminal events, cancellation, or a wall-clock timeout.
// Unlike manual capture, no PCM is posted until a complete utterance exists.
class VadCaptureProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this.capture = new PcmUtterance(sampleRate);
    this.waited = 0;
    this.started = false;
    this.closed = false;
    this.port.onmessage = event => {
      if (event.data === 'cancel') this.close();
    };
  }

  close() {
    this.closed = true;
    this.capture.reset();
  }

  process(inputs, outputs) {
    // Never monitor the microphone through the speaker, even on error.
    for (const output of outputs) for (const channel of output) channel.fill(0);
    if (this.closed) return false;
    const channels = inputs[0];
    if (!channels?.length || !channels[0].length) return true;
    try {
      let pcm = channels[0];
      if (channels.length > 1) {
        pcm = new Float32Array(pcm.length);
        for (let i = 0; i < pcm.length; i++) {
          for (const channel of channels) pcm[i] += channel[i] / channels.length;
        }
      }
      // Cap pre-speech waiting at 10 seconds of input samples. A suspended
      // context or absent input still requires the owner's wall-clock timer.
      const first = this.started ? pcm : pcm.subarray(0, sampleRate * 10 - this.waited);
      if (!this.started) this.waited += first.length;
      const publish = chunk => {
        for (const event of this.capture.push(chunk)) {
          if (event.type === 'speech-start') {
            this.started = true;
            this.port.postMessage(event);
          } else {
            this.close();
            this.port.postMessage(event, [event.pcm.buffer]);
          }
        }
      };
      publish(first);
      if (!this.closed && this.started && first.length < pcm.length) publish(pcm.subarray(first.length));
      if (!this.started && this.waited >= sampleRate * 10) {
        this.close();
        this.port.postMessage({type: 'no-speech'});
      }
    } catch {
      this.close();
      this.port.postMessage({type: 'capture-error'});
    }
    return !this.closed;
  }
}
registerProcessor('local-vad-capture', VadCaptureProcessor);
