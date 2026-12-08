/* Pure ISO/IEC 18004 QR Code SVG Encoder (Byte mode, ECC Level L, Versions 1..10)
 * Renders crisp scannable SVG QR codes for WhatsApp Web pairing strings without external deps.
 */

// Version 1..10 ECC-L capacity table: [version, size, totalCodewords, dataCodewords, ecPerBlock, blocksG1, dataG1, blocksG2, dataG2, alignCenters]
const QR_VERSIONS = [
  null,
  [1, 21, 26, 19, 7, 1, 19, 0, 0, []],
  [2, 25, 44, 34, 10, 1, 34, 0, 0, [6, 18]],
  [3, 29, 70, 55, 15, 1, 55, 0, 0, [6, 22]],
  [4, 33, 100, 80, 20, 1, 80, 0, 0, [6, 26]],
  [5, 37, 134, 108, 26, 1, 108, 0, 0, [6, 30]],
  [6, 41, 172, 136, 18, 2, 68, 0, 0, [6, 34]],
  [7, 45, 196, 156, 20, 2, 78, 0, 0, [6, 22, 38]],
  [8, 49, 242, 194, 24, 2, 97, 0, 0, [6, 24, 42]],
  [9, 53, 292, 232, 30, 2, 116, 0, 0, [6, 26, 46]],
  [10, 57, 346, 274, 18, 2, 68, 2, 69, [6, 28, 50]],
];

const GF_EXP = new Uint8Array(512);
const GF_LOG = new Uint8Array(256);
(() => {
  let x = 1;
  for (let i = 0; i < 255; i += 1) {
    GF_EXP[i] = x;
    GF_LOG[x] = i;
    x <<= 1;
    if (x & 0x100) x ^= 0x11d;
  }
  for (let i = 255; i < 512; i += 1) GF_EXP[i] = GF_EXP[i - 255];
})();

function gfMul(a, b) {
  if (a === 0 || b === 0) return 0;
  return GF_EXP[GF_LOG[a] + GF_LOG[b]];
}

function rsGeneratorPoly(degree) {
  let poly = [1];
  for (let i = 0; i < degree; i += 1) {
    const next = new Array(poly.length + 1).fill(0);
    const root = GF_EXP[i];
    for (let j = 0; j < poly.length; j += 1) {
      next[j] ^= poly[j];
      next[j + 1] ^= gfMul(poly[j], root);
    }
    poly = next;
  }
  return poly;
}

function rsComputeEc(data, ecCount) {
  const gen = rsGeneratorPoly(ecCount);
  const res = new Uint8Array(ecCount);
  for (let i = 0; i < data.length; i += 1) {
    const factor = data[i] ^ res[0];
    res.copyWithin(0, 1);
    res[ecCount - 1] = 0;
    for (let j = 0; j < ecCount; j += 1) {
      res[j] ^= gfMul(gen[j + 1], factor);
    }
  }
  return Array.from(res);
}

function chooseVersion(byteLen) {
  for (let v = 1; v < QR_VERSIONS.length; v += 1) {
    const cap = QR_VERSIONS[v][3];
    const headerBits = v < 10 ? 12 : 20;
    const neededBytes = Math.ceil((headerBits + byteLen * 8) / 8);
    if (neededBytes <= cap) return QR_VERSIONS[v];
  }
  return null;
}

function encodeDataCodewords(bytes, spec) {
  const [ver, , , dataCap] = spec;
  const bits = [];
  const pushBits = (val, len) => {
    for (let i = len - 1; i >= 0; i -= 1) bits.push((val >> i) & 1);
  };
  // Mode 0100 (Byte)
  pushBits(0b0100, 4);
  pushBits(bytes.length, ver < 10 ? 8 : 16);
  for (const b of bytes) pushBits(b, 8);

  const maxBits = dataCap * 8;
  const term = Math.min(4, maxBits - bits.length);
  for (let i = 0; i < term; i += 1) bits.push(0);
  while (bits.length % 8 !== 0) bits.push(0);

  const codewords = [];
  for (let i = 0; i < bits.length; i += 8) {
    let val = 0;
    for (let j = 0; j < 8; j += 1) val = (val << 1) | bits[i + j];
    codewords.push(val);
  }
  const pads = [0xec, 0x11];
  let p = 0;
  while (codewords.length < dataCap) {
    codewords.push(pads[p % 2]);
    p += 1;
  }
  return codewords;
}

function interleaveBlocks(dataCodewords, spec) {
  const [, , , , ecPerBlock, b1, d1, b2, d2] = spec;
  const blocks = [];
  let offset = 0;
  for (let i = 0; i < b1; i += 1) {
    blocks.push(dataCodewords.slice(offset, offset + d1));
    offset += d1;
  }
  for (let i = 0; i < b2; i += 1) {
    blocks.push(dataCodewords.slice(offset, offset + d2));
    offset += d2;
  }
  const ecs = blocks.map((blk) => rsComputeEc(blk, ecPerBlock));
  const out = [];
  const maxData = Math.max(d1, d2);
  for (let i = 0; i < maxData; i += 1) {
    for (const blk of blocks) {
      if (i < blk.length) out.push(blk[i]);
    }
  }
  for (let i = 0; i < ecPerBlock; i += 1) {
    for (const ec of ecs) out.push(ec[i]);
  }
  return out;
}

function buildMatrix(spec) {
  const [ver, size, , , , , , , , align] = spec;
  const grid = Array.from({ length: size }, () => new Int8Array(size).fill(-1));
  const reserved = Array.from({ length: size }, () => new Uint8Array(size));

  const setMod = (r, c, val, isRes = true) => {
    if (r < 0 || c < 0 || r >= size || c >= size) return;
    grid[r][c] = val ? 1 : 0;
    if (isRes) reserved[r][c] = 1;
  };

  const placeFinder = (top, left) => {
    for (let r = -1; r <= 7; r += 1) {
      for (let c = -1; c <= 7; c += 1) {
        const rr = top + r;
        const cc = left + c;
        if (rr < 0 || cc < 0 || rr >= size || cc >= size) continue;
        const inBorder = r >= 0 && r <= 6 && c >= 0 && c <= 6;
        const isDark =
          inBorder &&
          (r === 0 || r === 6 || c === 0 || c === 6 || (r >= 2 && r <= 4 && c >= 2 && c <= 4));
        setMod(rr, cc, isDark, true);
      }
    }
  };

  placeFinder(0, 0);
  placeFinder(0, size - 7);
  placeFinder(size - 7, 0);

  // Timing patterns
  for (let i = 8; i < size - 8; i += 1) {
    const bit = i % 2 === 0 ? 1 : 0;
    if (!reserved[6][i]) setMod(6, i, bit, true);
    if (!reserved[i][6]) setMod(i, 6, bit, true);
  }

  // Alignment patterns
  for (const ar of align) {
    for (const ac of align) {
      if (reserved[ar][ac]) continue;
      for (let dr = -2; dr <= 2; dr += 1) {
        for (let dc = -2; dc <= 2; dc += 1) {
          const dark = Math.abs(dr) === 2 || Math.abs(dc) === 2 || (dr === 0 && dc === 0);
          setMod(ar + dr, ac + dc, dark, true);
        }
      }
    }
  }

  // Dark module & format/version reservations
  setMod(4 * ver + 9, 8, 1, true);
  for (let i = 0; i < 9; i += 1) {
    if (!reserved[8][i]) reserved[8][i] = 1;
    if (!reserved[i][8]) reserved[i][8] = 1;
  }
  for (let i = 0; i < 8; i += 1) {
    if (!reserved[8][size - 1 - i]) reserved[8][size - 1 - i] = 1;
    if (!reserved[size - 1 - i][8]) reserved[size - 1 - i][8] = 1;
  }
  if (ver >= 7) {
    for (let r = 0; r < 6; r += 1) {
      for (let c = 0; c < 3; c += 1) {
        reserved[r][size - 11 + c] = 1;
        reserved[size - 11 + c][r] = 1;
      }
    }
  }

  return { grid, reserved, size, ver };
}

function placeDataAndMask(ctx, finalCodewords, maskId) {
  const { grid, reserved, size, ver } = ctx;
  const bits = [];
  for (const cw of finalCodewords) {
    for (let b = 7; b >= 0; b -= 1) bits.push((cw >> b) & 1);
  }
  let idx = 0;
  let dir = -1;
  for (let right = size - 1; right >= 1; right -= 2) {
    if (right === 6) right = 5;
    for (let step = 0; step < size; step += 1) {
      const r = dir === -1 ? size - 1 - step : step;
      for (const c of [right, right - 1]) {
        if (reserved[r][c]) continue;
        const bit = idx < bits.length ? bits[idx++] : 0;
        const maskBit =
          maskId === 0
            ? (r + c) % 2 === 0
            : maskId === 1
              ? r % 2 === 0
              : (r * c) % 2 + ((r * c) % 3) === 0;
        grid[r][c] = bit ^ (maskBit ? 1 : 0);
      }
    }
    dir = -dir;
  }

  // Format information for ECC L (01) + maskId (0..7)
  // Compute BCH(15,5) format bits XOR 0x5412
  const data = (0b01 << 3) | maskId;
  let rem = data << 10;
  const gen = 0b10100110111;
  for (let i = 4; i >= 0; i -= 1) {
    if ((rem >> (i + 10)) & 1) rem ^= gen << i;
  }
  const fmt = ((data << 10) | rem) ^ 0x5412;

  for (let i = 0; i <= 5; i += 1) grid[8][i] = (fmt >> (14 - i)) & 1;
  grid[8][7] = (fmt >> 8) & 1;
  grid[8][8] = (fmt >> 7) & 1;
  grid[7][8] = (fmt >> 6) & 1;
  for (let i = 0; i <= 5; i += 1) grid[5 - i][8] = (fmt >> (5 - i)) & 1;

  for (let i = 0; i <= 7; i += 1) grid[8][size - 1 - i] = (fmt >> i) & 1;
  for (let i = 0; i <= 6; i += 1) grid[size - 1 - i][8] = (fmt >> (14 - i)) & 1;

  // Version info for ver >= 7
  if (ver >= 7) {
    let vrem = ver << 12;
    const vgen = 0b1111100100101;
    for (let i = 5; i >= 0; i -= 1) {
      if ((vrem >> (i + 12)) & 1) vrem ^= vgen << i;
    }
    const vbits = (ver << 12) | vrem;
    for (let i = 0; i < 18; i += 1) {
      const bit = (vbits >> i) & 1;
      const r = Math.floor(i / 3);
      const c = size - 11 + (i % 3);
      grid[r][c] = bit;
      grid[c][r] = bit;
    }
  }
}

export function encodeQrMatrix(text) {
  const bytes = new TextEncoder().encode(String(text || ""));
  const spec = chooseVersion(bytes.length);
  if (!spec) return null;
  const dataCodewords = encodeDataCodewords(bytes, spec);
  const interleaved = interleaveBlocks(dataCodewords, spec);
  const ctx = buildMatrix(spec);
  placeDataAndMask(ctx, interleaved, 0);
  return ctx.grid;
}

export function renderQrSvg(text, { quietZone = 3, ariaLabel = "QR Code WhatsApp" } = {}) {
  const grid = encodeQrMatrix(text);
  if (!grid) {
    return "";
  }
  const n = grid.length;
  const total = n + quietZone * 2;
  let path = "";
  for (let r = 0; r < n; r += 1) {
    for (let c = 0; c < n; c += 1) {
      if (grid[r][c] === 1) {
        path += `M${c + quietZone},${r + quietZone}h1v1h-1z`;
      }
    }
  }
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${total} ${total}" role="img" aria-label="${ariaLabel}" shape-rendering="crispEdges"><rect width="${total}" height="${total}" fill="oklch(99% 0 0)"/><path d="${path}" fill="oklch(10% 0 0)"/></svg>`;
}
