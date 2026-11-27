/** Samples the supplied artwork into actual orb vertices, never a flat image overlay. */
export function sampleBust(pixels: Uint8ClampedArray, width: number, height: number, count: number, persona: 'elo'|'maya' = 'elo') {
  const candidates: number[] = [];
  const cumulative: number[] = [];
  let total = 0;
  for (let i = 0; i < width * height; i++) {
    const r = pixels[i * 4], g = pixels[i * 4 + 1];
    if (r < 45 || g < 12 || pixels[i * 4 + 3] < 128) continue;
    // Bright contours dominate, while faint sparks retain a small representation.
    total += persona==='maya' ? Math.pow((r*.15+g*.85)/255,2.6) : Math.pow((r + g) / 510, 1.7);
    candidates.push(i); cumulative.push(total);
  }
  if (!total) throw new Error('Empty gold reference');
  const positions = new Float32Array(count * 3);
  const colors = new Float32Array(count * 3);
  for (let i = 0; i < count; i++) {
    const q = ((i * 0.618033988749895) % 1) * total;
    let lo = 0, hi = cumulative.length - 1;
    while (lo < hi) { const mid = (lo + hi) >>> 1; if (cumulative[mid] < q) lo = mid + 1; else hi = mid; }
    const pixel = candidates[lo], x = pixel % width, y = Math.floor(pixel / width);
    const nx = (x + .5) / width - .5, ny = .5 - (y + .5) / height;
    positions[i * 3] = nx * 54 * width / height;
    positions[i * 3 + 1] = ny * 54;
    positions[i * 3 + 2] = 1.2 * Math.exp(-nx * nx * 30) + .15 * Math.sin(ny * 10);
    colors[i * 3] = 1;
    colors[i * 3 + 1] = persona==='maya' ? .07+.38*pixels[pixel*4+1]/255 : .22 + .4 * pixels[pixel * 4 + 1] / 255;
    colors[i * 3 + 2] = persona==='maya' ? .38+.45*pixels[pixel*4+2]/255 : .015 + .12 * pixels[pixel * 4 + 2] / 255;
  }
  return { positions, colors };
}

export function speechAura(speaking: boolean, bass: number, mid: number, time: number, hasAnalyser = false, treble = 0) {
  if (!speaking) return 0;
  if (hasAnalyser) {
    const spectralPower = bass * 1.15 + mid * 0.95 + treble * 0.75;
    return Math.min(1, Math.max(0.12, spectralPower * 1.35));
  }
  return .35 + .2 * (Math.sin(time * 9) * .5 + .5);
}

export interface BustSilhouetteMask {
  data: Uint8Array<ArrayBuffer>;
  width: number;
  height: number;
  worldWidth: number;
}

/**
 * Extracts a smooth 2D flood-filled body-contour silhouette directly from the bust artwork.
 * Erodes slightly inward so background waves hug the luminous rim tightly with zero halo gap.
 */
export function extractBustSilhouette(pixels: Uint8ClampedArray, width: number, height: number): BustSilhouetteMask {
  const GRID_W = 192;
  const GRID_H = 144;
  const WORLD_H = 54;
  const worldWidth = WORLD_H * (width / Math.max(1, height));
  const grid = new Uint8Array(GRID_W * GRID_H);

  for (let gy = 0; gy < GRID_H; gy++) {
    const py0 = Math.floor((gy * height) / GRID_H);
    const py1 = Math.max(py0 + 1, Math.floor(((gy + 1) * height) / GRID_H));
    const thresh = gy < 16 ? 72 : 54;
    for (let gx = 0; gx < GRID_W; gx++) {
      const px0 = Math.floor((gx * width) / GRID_W);
      const px1 = Math.max(px0 + 1, Math.floor(((gx + 1) * width) / GRID_W));
      let hit = 0;
      for (let py = py0; py < py1 && !hit; py++) {
        for (let px = px0; px < px1; px++) {
          const idx = (py * width + px) * 4;
          const luma = Math.max(pixels[idx], pixels[idx + 1], pixels[idx + 2]);
          if (luma >= thresh && pixels[idx + 3] >= 128) {
            hit = 1;
            break;
          }
        }
      }
      grid[gy * GRID_W + gx] = hit;
    }
  }

  // Filter sparse outer dust sparks via 3x3 neighborhood density (>= 4 active cells)
  const clean = new Uint8Array(GRID_W * GRID_H);
  for (let gy = 1; gy < GRID_H; gy++) {
    for (let gx = 0; gx < GRID_W; gx++) {
      if (!grid[gy * GRID_W + gx]) continue;
      let count = 0;
      for (let dy = -1; dy <= 1; dy++) {
        const ny = gy + dy;
        if (ny < 0 || ny >= GRID_H) continue;
        for (let dx = -1; dx <= 1; dx++) {
          const nx = gx + dx;
          if (nx >= 0 && nx < GRID_W && grid[ny * GRID_W + nx]) count++;
        }
      }
      if (count >= 4) clean[gy * GRID_W + gx] = 1;
    }
  }

  // Seal the lower torso cleanly from the widest shoulder line down to the bottom border
  // so flood-fill never leaks into the fading ribcage area or leaves a bottom spine notch.
  let widestGy = Math.floor(GRID_H * 0.82);
  let widestSpan = -1;
  let widestL = Math.floor(GRID_W * 0.25);
  let widestR = Math.floor(GRID_W * 0.75);
  const scanTop = Math.floor(GRID_H * 0.68);
  const scanBot = Math.floor(GRID_H * 0.90);
  for (let gy = scanTop; gy <= scanBot; gy++) {
    let rowL = GRID_W;
    let rowR = -1;
    for (let gx = 0; gx < GRID_W; gx++) {
      if (clean[gy * GRID_W + gx]) {
        if (gx < rowL) rowL = gx;
        if (gx > rowR) rowR = gx;
      }
    }
    if (rowR - rowL > widestSpan) {
      widestSpan = rowR - rowL;
      widestGy = gy;
      widestL = rowL;
      widestR = rowR;
    }
  }
  if (widestSpan > 0) {
    let curL = widestL;
    let curR = widestR;
    for (let gy = widestGy; gy < GRID_H; gy++) {
      let rowL = GRID_W;
      let rowR = -1;
      for (let gx = 0; gx < GRID_W; gx++) {
        if (clean[gy * GRID_W + gx]) {
          if (gx < rowL) rowL = gx;
          if (gx > rowR) rowR = gx;
        }
      }
      if (rowR > rowL) {
        // Allow natural widening along outer chest slope while never caving inward
        curL = Math.min(curL, rowL);
        curR = Math.max(curR, rowR);
      }
      for (let gx = curL; gx <= curR; gx++) {
        clean[gy * GRID_W + gx] = 1;
      }
    }
  }

  // Flood-fill exterior sky from image borders
  const sky = new Uint8Array(GRID_W * GRID_H);
  const stack: number[] = [];
  const trySeed = (gx: number, gy: number) => {
    const idx = gy * GRID_W + gx;
    if (!clean[idx] && !sky[idx]) {
      sky[idx] = 1;
      stack.push(idx);
    }
  };
  for (let gx = 0; gx < GRID_W; gx++) {
    trySeed(gx, 0);
    trySeed(gx, GRID_H - 1);
  }
  for (let gy = 0; gy < GRID_H; gy++) {
    trySeed(0, gy);
    trySeed(GRID_W - 1, gy);
  }
  while (stack.length > 0) {
    const cur = stack.pop()!;
    const cx = cur % GRID_W;
    const cy = (cur - cx) / GRID_W;
    if (cx > 0) trySeed(cx - 1, cy);
    if (cx + 1 < GRID_W) trySeed(cx + 1, cy);
    if (cy > 0) trySeed(cx, cy - 1);
    if (cy + 1 < GRID_H) trySeed(cx, cy + 1);
  }

  let field = new Float32Array(GRID_W * GRID_H);
  for (let i = 0; i < field.length; i++) field[i] = sky[i] ? 0 : 1;

  // Erode inward by 2 passes (~0.75 world units) so mask stops cleanly beneath the bright outline rim
  let scratch = new Float32Array(GRID_W * GRID_H);
  for (let pass = 0; pass < 2; pass++) {
    for (let gy = 0; gy < GRID_H; gy++) {
      for (let gx = 0; gx < GRID_W; gx++) {
        const up = gy > 0 ? field[(gy - 1) * GRID_W + gx] : 0;
        const dn = gy + 1 < GRID_H ? field[(gy + 1) * GRID_W + gx] : field[gy * GRID_W + gx];
        const lt = gx > 0 ? field[gy * GRID_W + gx - 1] : 0;
        const rt = gx + 1 < GRID_W ? field[gy * GRID_W + gx + 1] : 0;
        scratch[gy * GRID_W + gx] = Math.min(field[gy * GRID_W + gx], up, dn, lt, rt);
      }
    }
    field.set(scratch);
  }

  // Smooth 3-pass separable 3x3 blur for soft anti-aliased transition right under the rim particles
  for (let pass = 0; pass < 3; pass++) {
    for (let gy = 0; gy < GRID_H; gy++) {
      for (let gx = 0; gx < GRID_W; gx++) {
        let sum = 0;
        for (let dy = -1; dy <= 1; dy++) {
          const ny = gy + dy;
          for (let dx = -1; dx <= 1; dx++) {
            const nx = gx + dx;
            if (nx < 0 || nx >= GRID_W || ny < 0) continue;
            const cy = ny >= GRID_H ? GRID_H - 1 : ny;
            sum += field[cy * GRID_W + nx];
          }
        }
        scratch[gy * GRID_W + gx] = sum / 9;
      }
    }
    field.set(scratch);
  }

  // Pack bottom-to-top (`row 0 = bottom wy=-27`) into RGBA bytes for DataTexture
  const packed = new Uint8Array(GRID_W * GRID_H * 4);
  for (let gy = 0; gy < GRID_H; gy++) {
    const outRow = GRID_H - 1 - gy;
    for (let gx = 0; gx < GRID_W; gx++) {
      const val = Math.max(0, Math.min(255, Math.round(field[gy * GRID_W + gx] * 255)));
      const off = (outRow * GRID_W + gx) * 4;
      packed[off] = val;
      packed[off + 1] = val;
      packed[off + 2] = val;
      packed[off + 3] = 255;
    }
  }
  return { data: packed, width: GRID_W, height: GRID_H, worldWidth };
}


