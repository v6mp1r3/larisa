/**
 * Converts a browser-recorded audio Blob (WebM/Opus, MP4, Ogg, etc.) into a
 * 16 kHz, 16-bit, mono PCM WAV Blob using the browser's built-in Web Audio API.
 *
 * This lets the FastAPI backend ingest browser microphone recordings directly
 * without needing ffmpeg installed on the host machine.
 */

const TARGET_SAMPLE_RATE = 16000;

function encodePcm16Wav(samples: Float32Array, sampleRate: number): ArrayBuffer {
  const numChannels = 1;
  const bitsPerSample = 16;
  const blockAlign = (numChannels * bitsPerSample) / 8;
  const byteRate = sampleRate * blockAlign;
  const dataSize = samples.length * 2;
  const buffer = new ArrayBuffer(44 + dataSize);
  const view = new DataView(buffer);

  const writeString = (offset: number, str: string) => {
    for (let i = 0; i < str.length; i += 1) {
      view.setUint8(offset + i, str.charCodeAt(i));
    }
  };

  writeString(0, 'RIFF');
  view.setUint32(4, 36 + dataSize, true);
  writeString(8, 'WAVE');
  writeString(12, 'fmt ');
  view.setUint32(16, 16, true); // PCM chunk size
  view.setUint16(20, 1, true); // PCM format
  view.setUint16(22, numChannels, true);
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, byteRate, true);
  view.setUint16(32, blockAlign, true);
  view.setUint16(34, bitsPerSample, true);
  writeString(36, 'data');
  view.setUint32(40, dataSize, true);

  let offset = 44;
  for (let i = 0; i < samples.length; i += 1) {
    const clamped = Math.max(-1, Math.min(1, samples[i]));
    view.setInt16(offset, clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff, true);
    offset += 2;
  }

  return buffer;
}

export async function convertBlobTo16kMonoWav(blob: Blob): Promise<Blob> {
  if (blob.type === 'audio/wav') {
    return blob;
  }
  const AudioCtx = window.AudioContext;
  const OfflineCtx = window.OfflineAudioContext;
  if (!AudioCtx || !OfflineCtx) {
    return blob;
  }

  const audioCtx = new AudioCtx();
  try {
    const rawBuffer = await blob.arrayBuffer();
    const decoded = await audioCtx.decodeAudioData(rawBuffer.slice(0));
    const targetLength = Math.max(1, Math.ceil(decoded.duration * TARGET_SAMPLE_RATE));
    const offline = new OfflineCtx(1, targetLength, TARGET_SAMPLE_RATE);

    const source = offline.createBufferSource();
    source.buffer = decoded;
    source.connect(offline.destination);
    source.start(0);

    const rendered = await offline.startRendering();
    const monoSamples = rendered.getChannelData(0);
    const wavBytes = encodePcm16Wav(monoSamples, TARGET_SAMPLE_RATE);
    return new Blob([wavBytes], { type: 'audio/wav' });
  } catch {
    // Fall back to original blob if browser decoding fails (backend uses ffmpeg if available)
    return blob;
  } finally {
    await audioCtx.close().catch(() => {});
  }
}
