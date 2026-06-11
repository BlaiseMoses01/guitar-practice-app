const SAMPLE_RATE = 48000;

/**
 * Synthesize exactly one bar of click track as 16-bit/48kHz mono WAV.
 * The bar length is sample-exact (round(beats * 60/bpm * rate)), so looping
 * the file restarts at a sample boundary — gapless and drift-free.
 * Beat 1 is accented (higher pitch, louder).
 */
export function generateClickWav(bpm: number, beatsPerBar: number): Buffer {
  const beatLen = 60 / bpm;
  const total = Math.round(beatsPerBar * beatLen * SAMPLE_RATE);
  const samples = new Float64Array(total);

  for (let beat = 0; beat < beatsPerBar; beat++) {
    const start = Math.round(beat * beatLen * SAMPLE_RATE);
    const freq = beat === 0 ? 1900 : 1300;
    const gain = beat === 0 ? 0.9 : 0.45;
    const clickLen = Math.min(Math.round(0.03 * SAMPLE_RATE), total - start);
    for (let i = 0; i < clickLen; i++) {
      const t = i / SAMPLE_RATE;
      samples[start + i] += gain * Math.exp(-t / 0.008) * Math.sin(2 * Math.PI * freq * t);
    }
  }

  const data = Buffer.alloc(total * 2);
  for (let i = 0; i < total; i++) {
    const v = Math.max(-32768, Math.min(32767, Math.round(samples[i] * 32767)));
    data.writeInt16LE(v, i * 2);
  }

  const header = Buffer.alloc(44);
  header.write('RIFF', 0);
  header.writeUInt32LE(36 + data.length, 4);
  header.write('WAVE', 8);
  header.write('fmt ', 12);
  header.writeUInt32LE(16, 16); // PCM chunk size
  header.writeUInt16LE(1, 20); // PCM format
  header.writeUInt16LE(1, 22); // mono
  header.writeUInt32LE(SAMPLE_RATE, 24);
  header.writeUInt32LE(SAMPLE_RATE * 2, 28); // byte rate
  header.writeUInt16LE(2, 32); // block align
  header.writeUInt16LE(16, 34); // bits per sample
  header.write('data', 36);
  header.writeUInt32LE(data.length, 40);

  return Buffer.concat([header, data]);
}
