/* SNP 密度图内核
 *
 * 三列：SNP / Chromosome / Position。
 * 每条染色体按窗口（默认 2 Mb）切格，统计每格内的 SNP 数，得到一张「染色体 × 位置」的密度矩阵。
 * 只算数与分档，不画图。
 */
(function (root) {
  'use strict';

  const NA_RE = /^(na|n\/a|null|nan|none|\.|-|—|\/)$/i;

  function toNum(v) {
    if (v == null) return NaN;
    if (typeof v === 'number') return isFinite(v) ? v : NaN;
    const s = String(v).trim();
    if (!s || NA_RE.test(s)) return NaN;
    const cleaned = s.replace(/,/g, '').replace(/[^\d.eE+\-]/g, '');
    if (!/\d/.test(cleaned)) return NaN;
    const x = Number(cleaned);
    return isFinite(x) ? x : NaN;
  }

  function chrRank(name) {
    const s = String(name).trim();
    if (/^\d+$/.test(s)) return [0, Number(s)];
    if (/^x$/i.test(s)) return [1, 0];
    if (/^y$/i.test(s)) return [1, 1];
    if (/^mt?$/i.test(s)) return [1, 2];
    return [2, 0];
  }
  function compareChr(a, b) {
    const ra = chrRank(a), rb = chrRank(b);
    if (ra[0] !== rb[0]) return ra[0] - rb[0];
    if (ra[1] !== rb[1]) return ra[1] - rb[1];
    return String(a).localeCompare(String(b));
  }

  /* ============================ 解析 ============================ */
  function parse(aoa) {
    if (!aoa || aoa.length < 2) throw new Error('至少要有表头 + 1 行数据');
    const header = aoa[0].map((v) => String(v == null ? '' : v).trim());
    const findCol = (re, fallback) => {
      for (let j = 0; j < header.length; j++) if (re.test(header[j])) return j;
      return fallback;
    };
    const iSnp = findCol(/^snp$|^rs|标记/i, 0);
    const iChr = findCol(/^chr|chromosome|染色体/i, 1);
    const iPos = findCol(/^pos|position|位置/i, 2);
    if (iChr < 0 || iPos < 0) throw new Error('找不到染色体列或位置列（列名需含 Chromosome / Position）');

    const byChr = new Map();
    let skipped = 0;
    for (let i = 1; i < aoa.length; i++) {
      const r = aoa[i];
      if (!r) continue;
      const chr = String(r[iChr] == null ? '' : r[iChr]).trim();
      const pos = toNum(r[iPos]);
      if (!chr || !isFinite(pos) || pos < 0) { skipped++; continue; }
      if (!byChr.has(chr)) byChr.set(chr, []);
      byChr.get(chr).push(pos);
    }
    if (!byChr.size) throw new Error('没有可用数据：检查染色体与位置列');

    const chrs = Array.from(byChr.keys()).sort(compareChr);
    const bands = chrs.map((c) => {
      const arr = byChr.get(c);
      let mx = 0;
      arr.forEach((p) => { if (p > mx) mx = p; });
      return { chr: c, positions: arr, maxPos: mx, n: arr.length };
    });

    let totalPos = 0;
    let maxLen = 0;
    bands.forEach((b) => { totalPos += b.maxPos; if (b.maxPos > maxLen) maxLen = b.maxPos; });

    return { bands: bands, n: totalPos ? bands.reduce((a, b) => a + b.n, 0) : 0, maxLen: maxLen, skipped: skipped, header: header };
  }

  /* ============================ 分格 ============================ */
  function grid(parsed, opt) {
    const o = opt || {};
    const bin = Math.max(1000, o.binSize || 2000000);    /* 默认 2 Mb */
    const bands = parsed.bands;

    let maxCount = 0;
    let totalCells = 0;
    const rows = bands.map((b) => {
      const nb = Math.floor(b.maxPos / bin) + 1;
      const cells = new Array(nb).fill(0);
      b.positions.forEach((p) => {
        const k = Math.min(nb - 1, Math.floor(p / bin));
        cells[k]++;
        if (cells[k] > maxCount) maxCount = cells[k];
      });
      totalCells += nb;
      return { chr: b.chr, n: b.n, cells: cells, nb: nb, len: b.maxPos };
    });
    if (!(maxCount > 0)) maxCount = 1;

    return {
      rows: rows,
      bin: bin,
      maxCount: maxCount,
      maxLen: parsed.maxLen,
      n: parsed.n,
      nChr: rows.length,
      totalCells: totalCells,
      skipped: parsed.skipped,
    };
  }

  /* 颜色分级：线性等分，返回每档的上下界 */
  function levels(maxCount, n) {
    const k = n || 8;
    const step = maxCount / k;
    const out = [];
    for (let i = 0; i < k; i++) out.push({ lo: i * step, hi: (i + 1) * step });
    return out;
  }

  function levelOf(v, maxCount, k) {
    if (!(v > 0)) return -1;
    const idx = Math.floor((v / maxCount) * k);
    return Math.max(0, Math.min(k - 1, idx));
  }

  root.SNPD = {
    toNum: toNum,
    parse: parse,
    grid: grid,
    levels: levels,
    levelOf: levelOf,
    compareChr: compareChr,
  };
})(window);
