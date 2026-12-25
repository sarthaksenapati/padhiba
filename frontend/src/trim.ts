export type Box = { x: number; y: number; w: number; h: number };

const CELL = 10; // pixels, on a picture whose long side is about 400

/**
 * Find the writing on a mostly empty page, so blank paper can be cut away.
 * Document AI reads small handwriting better when it fills the picture.
 * `gray` is a small greyscale copy. Returns null when there is nothing worth
 * cutting: no clear writing, or writing that already fills the picture.
 */
export function inkBox(gray: Uint8ClampedArray | number[], w: number, h: number): Box | null {
  // Compare each pixel with its own neighbourhood, so shadows do not count as ink.
  const sum = new Float64Array((w + 1) * (h + 1));
  for (let y = 0; y < h; y++) {
    let row = 0;
    for (let x = 0; x < w; x++) {
      row += gray[y * w + x];
      sum[(y + 1) * (w + 1) + x + 1] = sum[y * (w + 1) + x + 1] + row;
    }
  }
  const R = 12;
  const cols = Math.ceil(w / CELL), rows = Math.ceil(h / CELL);
  const ink = new Uint16Array(cols * rows);
  for (let y = 0; y < h; y++) {
    const y0 = Math.max(0, y - R), y1 = Math.min(h, y + R + 1);
    for (let x = 0; x < w; x++) {
      const x0 = Math.max(0, x - R), x1 = Math.min(w, x + R + 1);
      const total = sum[y1 * (w + 1) + x1] - sum[y0 * (w + 1) + x1] - sum[y1 * (w + 1) + x0] + sum[y0 * (w + 1) + x0];
      const mean = total / ((x1 - x0) * (y1 - y0));
      if (gray[y * w + x] < mean * 0.85 - 4) ink[Math.floor(y / CELL) * cols + Math.floor(x / CELL)]++;
    }
  }
  // Keep groups of touching cells. A lone speck of dirt is not a word.
  const seen = new Uint8Array(ink.length);
  let minX = cols, minY = rows, maxX = -1, maxY = -1;
  for (let i = 0; i < ink.length; i++) {
    if (seen[i] || ink[i] < 3) continue;
    const group = [i];
    seen[i] = 1;
    for (let k = 0; k < group.length; k++) {
      const cx = group[k] % cols, cy = Math.floor(group[k] / cols);
      for (let ny = Math.max(0, cy - 1); ny <= Math.min(rows - 1, cy + 1); ny++) {
        for (let nx = Math.max(0, cx - 1); nx <= Math.min(cols - 1, cx + 1); nx++) {
          const n = ny * cols + nx;
          if (!seen[n] && ink[n] >= 3) { seen[n] = 1; group.push(n); }
        }
      }
    }
    if (group.length < 3) continue;
    for (const g of group) {
      minX = Math.min(minX, g % cols); maxX = Math.max(maxX, g % cols);
      minY = Math.min(minY, Math.floor(g / cols)); maxY = Math.max(maxY, Math.floor(g / cols));
    }
  }
  if (maxX < 0) return null;
  const pad = CELL * 2.5; // generous: a cut-off vowel sign is worse than spare paper
  const x = Math.max(0, minX * CELL - pad), y = Math.max(0, minY * CELL - pad);
  const right = Math.min(w, (maxX + 1) * CELL + pad), bottom = Math.min(h, (maxY + 1) * CELL + pad);
  const box = { x, y, w: right - x, h: bottom - y };
  return box.w * box.h > 0.8 * w * h ? null : box;
}
