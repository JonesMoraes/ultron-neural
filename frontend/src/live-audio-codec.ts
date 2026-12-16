export function arrayBufferToBase64(buffer: ArrayBufferLike): string {
  const bytes = new Uint8Array(buffer) as Uint8Array & { toBase64?: () => string };
  if (typeof bytes.toBase64 === "function") return bytes.toBase64();

  // Older WebViews still need a binary string. Bound the argument count.
  const chunkSize = 8192;
  const parts: string[] = [];
  for (let i = 0; i < bytes.byteLength; i += chunkSize) {
    const slice = bytes.subarray(i, Math.min(i + chunkSize, bytes.byteLength));
    parts.push(Reflect.apply(String.fromCharCode, null, slice));
  }
  return btoa(parts.join(""));
}

export function base64ToArrayBuffer(base64: string): ArrayBuffer {
  const binary = atob(base64);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) {
    bytes[i] = binary.charCodeAt(i);
  }
  return bytes.buffer;
}

export function downsampleBuffer(buffer: Float32Array, inputRate: number, outputRate: number): Float32Array {
  if (outputRate === inputRate || buffer.length === 0) return buffer;
  const ratio = inputRate / outputRate;
  const newLength = Math.round(buffer.length / ratio);
  const result = new Float32Array(newLength);
  if (ratio > 1.05) {
    // Filtro anti-aliasing por média de janela (boxcar low-pass filter) para decimação 48kHz/44.1kHz -> 16kHz:
    // preserva a nitidez das consoantes em português (p, t, c, s, f, ch) sem dobramento de alta frequência.
    for (let i = 0; i < newLength; i += 1) {
      const start = i * ratio;
      const end = Math.min(buffer.length, (i + 1) * ratio);
      const startIdx = Math.floor(start);
      const endIdx = Math.min(buffer.length - 1, Math.ceil(end) - 1);
      if (endIdx <= startIdx) {
        result[i] = buffer[startIdx];
        continue;
      }
      let sum = 0;
      let count = 0;
      for (let j = startIdx; j <= endIdx; j += 1) {
        sum += buffer[j];
        count += 1;
      }
      result[i] = count > 0 ? sum / count : buffer[startIdx];
    }
    return result;
  }
  for (let i = 0; i < newLength; i += 1) {
    const srcIndex = i * ratio;
    const indexFloor = Math.floor(srcIndex);
    const indexCeil = Math.min(buffer.length - 1, indexFloor + 1);
    const frac = srcIndex - indexFloor;
    result[i] = buffer[indexFloor] * (1 - frac) + buffer[indexCeil] * frac;
  }
  return result;
}

export function floatTo16BitPCM(input: Float32Array, applyWebcamBoost = false): ArrayBuffer {
  const output = new ArrayBuffer(input.length * 2);
  const view = new DataView(output);
  // Ganho unitário puro (1.0x) para microfones dedicados (ex.: Fifine USB 48kHz, headsets)
  // preserva 100% da dinâmica natural das consoantes sem achatar o ataque ('pula' vs 'coloca').
  // Apenas microfones de webcam distantes recebem reforço leve (1.18x) com soft-knee limiter.
  const speechGain = applyWebcamBoost ? 1.18 : 1.0;
  for (let i = 0; i < input.length; i += 1) {
    let sample = input[i] * speechGain;
    if (sample > 0.90) {
      sample = 0.90 + 0.10 * Math.tanh((sample - 0.90) / 0.10);
    } else if (sample < -0.90) {
      sample = -0.90 + 0.10 * Math.tanh((sample + 0.90) / 0.10);
    }
    sample = Math.max(-1, Math.min(1, sample));
    view.setInt16(i * 2, sample < 0 ? sample * 0x8000 : sample * 0x7fff, true);
  }
  return output;
}
