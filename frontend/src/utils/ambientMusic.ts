/**
 * 100% Offline Web Audio API Ambient Wedding Piano & Warm Pad Synthesizer.
 *
 * Used as the zero-dependency built-in BGM on the big-screen `/slideshow`
 * projector whenever the operator hasn't uploaded a custom MP3/M4A/WAV track.
 * Plays a gentle Cmaj9 -> Am9 -> Fmaj9 -> G6 progression with soft Rhodes/piano
 * arpeggios and a warm low-pass string pad.
 */

const CHORDS: number[][] = [
  // Cmaj9: C3, G3, B3, D4, E4, G4
  [130.81, 196.0, 246.94, 293.66, 329.63, 392.0],
  // Am9: A2, E3, G3, B3, C4, E4
  [110.0, 164.81, 196.0, 246.94, 261.63, 329.63],
  // Fmaj9: F2, C3, E3, G3, A3, C4
  [87.31, 130.81, 164.81, 196.0, 220.0, 261.63],
  // G6: G2, D3, G3, B3, E4, D4
  [98.0, 146.83, 196.0, 246.94, 329.63, 293.66],
];

export class AmbientWeddingSynth {
  private ctx: AudioContext | null = null;
  private masterGain: GainNode | null = null;
  private timer: number | null = null;
  private chordIndex = 0;
  private volume = 0.45;
  private running = false;

  public start(): void {
    if (this.running) return;
    const AudioCtx =
      window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
    if (!AudioCtx) return;

    if (!this.ctx) {
      this.ctx = new AudioCtx();
      this.masterGain = this.ctx.createGain();
      this.masterGain.gain.setValueAtTime(this.volume * 0.4, this.ctx.currentTime);
      this.masterGain.connect(this.ctx.destination);
    }

    if (this.ctx.state === "suspended") {
      void this.ctx.resume();
    }

    this.running = true;
    this.playNextBar();
    this.timer = window.setInterval(() => {
      if (this.running) {
        this.playNextBar();
      }
    }, 4400);
  }

  public stop(): void {
    this.running = false;
    if (this.timer !== null) {
      window.clearInterval(this.timer);
      this.timer = null;
    }
    if (this.ctx && this.ctx.state === "running") {
      void this.ctx.suspend();
    }
  }

  public destroy(): void {
    this.stop();
    if (this.ctx) {
      void this.ctx.close();
      this.ctx = null;
      this.masterGain = null;
    }
  }

  public setVolume(vol: number): void {
    this.volume = Math.max(0, Math.min(1, vol));
    if (this.ctx && this.masterGain) {
      this.masterGain.gain.setTargetAtTime(this.volume * 0.4, this.ctx.currentTime, 0.08);
    }
  }

  public isRunning(): boolean {
    return this.running;
  }

  private playNextBar(): void {
    if (!this.ctx || !this.masterGain) return;
    const now = this.ctx.currentTime;
    const chord = CHORDS[this.chordIndex % CHORDS.length];
    this.chordIndex += 1;

    // 1. Warm sustained pad on root & fifth
    this.playPadTone(chord[0], now, 4.3, 0.22);
    this.playPadTone(chord[1], now + 0.05, 4.2, 0.16);

    // 2. Gentle romantic piano/harp arpeggio
    const arpOffsets = [0.0, 0.55, 1.1, 1.7, 2.35, 3.0];
    chord.forEach((freq, idx) => {
      const start = now + (arpOffsets[idx] ?? idx * 0.55);
      this.playPianoNote(freq * (idx >= 3 ? 2 : 1), start, 2.8, idx === 0 ? 0.16 : 0.11);
    });
  }

  private playPadTone(freq: number, startTime: number, duration: number, peakGain: number): void {
    if (!this.ctx || !this.masterGain) return;
    const osc = this.ctx.createOscillator();
    const filter = this.ctx.createBiquadFilter();
    const gain = this.ctx.createGain();

    osc.type = "triangle";
    osc.frequency.setValueAtTime(freq, startTime);

    filter.type = "lowpass";
    filter.frequency.setValueAtTime(520, startTime);

    gain.gain.setValueAtTime(0.0001, startTime);
    gain.gain.linearRampToValueAtTime(peakGain, startTime + 1.1);
    gain.gain.exponentialRampToValueAtTime(0.0001, startTime + duration);

    osc.connect(filter);
    filter.connect(gain);
    gain.connect(this.masterGain);

    osc.start(startTime);
    osc.stop(startTime + duration + 0.05);
  }

  private playPianoNote(freq: number, startTime: number, duration: number, peakGain: number): void {
    if (!this.ctx || !this.masterGain) return;
    const osc = this.ctx.createOscillator();
    const harmonic = this.ctx.createOscillator();
    const gain = this.ctx.createGain();

    osc.type = "sine";
    osc.frequency.setValueAtTime(freq, startTime);

    harmonic.type = "triangle";
    harmonic.frequency.setValueAtTime(freq * 2, startTime);

    const harmonicGain = this.ctx.createGain();
    harmonicGain.gain.setValueAtTime(0.18, startTime);

    gain.gain.setValueAtTime(0.0001, startTime);
    gain.gain.linearRampToValueAtTime(peakGain, startTime + 0.04);
    gain.gain.exponentialRampToValueAtTime(0.0001, startTime + duration);

    osc.connect(gain);
    harmonic.connect(harmonicGain);
    harmonicGain.connect(gain);
    gain.connect(this.masterGain);

    osc.start(startTime);
    harmonic.start(startTime);
    osc.stop(startTime + duration + 0.05);
    harmonic.stop(startTime + duration + 0.05);
  }
}
