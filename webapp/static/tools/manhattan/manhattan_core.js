/* 方形曼哈顿图内核
 *
 * 输入：SNP / Chromosome / Position 三列固定 + 一列或多列 P 值（多列取均值）。
 *   - 默认对 P 取 -log10，得到纵坐标；
 *   - 按染色体顺序拼出全基因组坐标（每条染色体各自从 0 起，累加前面染色体的长度）；
 *   - 染色体交替配色，返回每条染色体的区间信息供 x 轴标号。
 * 只算数与坐标，不画图。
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

  /* 染色体自然序：数字从小到大，X、Y 垫后，其余按出现顺序 */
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
  function parse(aoa, opt) {
    const o = opt || {};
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

    /* 其余列当 P 值；至少要有一列，且得是数值 */
    const pCols = [];
    header.forEach((h, j) => {
      if (j === iSnp || j === iChr || j === iPos) return;
      let ok = 0;
      for (let i = 1; i < Math.min(aoa.length, 200); i++) {
        const v = toNum(aoa[i] && aoa[i][j]);
        if (isFinite(v)) ok++;
      }
      if (ok >= 3) pCols.push(j);
    });
    if (!pCols.length) throw new Error('没找到 P 值列：前三列之后应至少有一列 0–1 的 P 值');

    /* GWAS 软件常把极显著位点写成 0（下溢）。直接 -log10(0) 是无穷，
     * 早期按 1e-300 兜底会让纵轴冲到 300、真实点全压成贴底一条线。
     * 先扫出所有 P 列的最小正值，0 用它的 1/10 兜底。 */
    let minPos = Infinity;
    for (let i = 1; i < aoa.length; i++) {
      const r0 = aoa[i];
      if (!r0) continue;
      for (const j of pCols) {
        const v0 = toNum(r0[j]);
        if (isFinite(v0) && v0 > 0 && v0 < minPos) minPos = v0;
      }
    }
    const zeroFloor = isFinite(minPos) ? minPos / 10 : 1e-300;
    if (!isFinite(minPos)) {
      throw new Error('所有 P 值都是 0（或都不是正数），算不出 -log10(P)：请检查 P 值列是否选错，'
        + '或改用原始 P 值而不是已取过对数的列');
    }

    const points = [];
    let skipped = 0, zeroP = 0;
    for (let i = 1; i < aoa.length; i++) {
      const r = aoa[i];
      if (!r) continue;
      const chr = String(r[iChr] == null ? '' : r[iChr]).trim();
      const pos = toNum(r[iPos]);
      if (!chr || !isFinite(pos)) { skipped++; continue; }

      let sum = 0, cnt = 0;
      for (const j of pCols) {
        const v = toNum(r[j]);
        if (isFinite(v)) { sum += v; cnt++; }
      }
      if (!cnt) { skipped++; continue; }
      let p = sum / cnt;
      if (!(p > 0)) { p = zeroFloor; zeroP++; }
      if (p > 1) p = 1;
      const y = o.log10 === false ? p : -Math.log10(p);
      points.push({
        snp: String(r[iSnp] == null ? '' : r[iSnp]).trim(),
        chr: chr, pos: pos, p: p, y: y,
      });
    }
    if (!points.length) throw new Error('没有可用数据：检查染色体与位置列是否为空');

    /* 按染色体分组并按位置排序 */
    const byChr = new Map();
    points.forEach((pt) => {
      if (!byChr.has(pt.chr)) byChr.set(pt.chr, []);
      byChr.get(pt.chr).push(pt);
    });
    const chrs = Array.from(byChr.keys()).sort(compareChr);

    const bands = [];
    chrs.forEach((c) => {
      const arr = byChr.get(c);
      arr.sort((a, b) => a.pos - b.pos);
      let maxPos = 0;
      arr.forEach((pt) => { if (pt.pos > maxPos) maxPos = pt.pos; });
      bands.push({ chr: c, arr: arr, n: arr.length, len: Math.max(maxPos, 1) });
    });

    /* X / Y 这类很短的染色体按真实长度只有几像素，标号会叠在一起，
     * 给个最小宽度（总长的 1.5%），保证标号还分得开 */
    let total = bands.reduce((a, b) => a + b.len, 0);
    const minLen = total * 0.015;
    bands.forEach((b) => { if (b.len < minLen) b.len = minLen; });

    let offset = 0;
    bands.forEach((b) => {
      b.start = offset;
      b.end = offset + b.len;
      b.mid = (b.start + b.end) / 2;
      offset += b.len;
    });

    /* 染色体之间留 0.35% 的缝，靠色块分辨 */
    const gap = total * 0.0035;
    let acc = 0;
    bands.forEach((b) => {
      b.start = acc;
      b.end = acc + b.len;
      b.mid = (b.start + b.end) / 2;
      acc += b.len + gap;
      b.arr.forEach((pt) => { pt.x = b.start + pt.pos; });
    });
    const xMax = acc - gap;

    let maxY = 0;
    points.forEach((pt) => { if (pt.y > maxY) maxY = pt.y; });
    if (!(maxY > 0)) maxY = o.log10 === false ? 1 : 1;

    return {
      points: points,
      bands: bands,
      xMax: xMax,
      maxY: maxY,
      total: total,
      n: points.length,
      log10: o.log10 !== false,
      pCols: pCols.map((j) => header[j]),
      header: header,
      skipped: skipped,
      zeroP: zeroP,
    };
  }

  /* 把 P 阈值换算成纵轴位置；超出当前 y 范围的不画 */
  function thresholdsOf(list, res, opt) {
    const o = opt || {};
    const out = [];
    (list || []).forEach((t) => {
      const p = toNum(t.p);
      if (!isFinite(p) || p <= 0) return;
      const v = res.log10 ? -Math.log10(p) : p;
      out.push({ p: p, label: t.label || ('P=' + fmtP(p)), y: v, inRange: v <= res.maxY * 1.02 });
    });
    return out;
  }

  function fmtP(p) {
    if (p >= 0.01) return String(p);
    const e = Math.floor(Math.log10(p));
    const m = p / Math.pow(10, e);
    return (Math.abs(m - 1) < 1e-9 ? '1' : m.toFixed(1)) + 'e' + e;
  }

  function niceScale(max, target) {
    const want = target || 5;
    if (!(max > 0)) max = 1;
    const raw = max / want;
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const nz = raw / mag;
    let step;
    if (nz <= 1) step = 1;
    else if (nz <= 2) step = 2;
    else if (nz <= 2.5) step = 2.5;
    else if (nz <= 5) step = 5;
    else step = 10;
    step *= mag;
    const hi = Math.ceil(max / step) * step;
    const ticks = [];
    for (let v = 0; v <= hi + step * 1e-9; v += step) ticks.push(Math.round(v / step) * step);
    return { lo: 0, hi: hi, step: step, ticks: ticks };
  }

  /* 显著位点：按 y 取前 k 个，且必须超过给定阈值 */
  function topHits(res, k, minY) {
    const arr = res.points.slice();
    arr.sort((a, b) => b.y - a.y);
    const out = [];
    for (let i = 0; i < arr.length && out.length < k; i++) {
      if (minY != null && arr[i].y < minY) break;
      out.push(arr[i]);
    }
    return out;
  }

  /* 导出：SNP / 染色体 / 位置 / P / 纵坐标 */
  function csvOf(res) {
    const head = ['SNP', 'Chromosome', 'Position', 'P', res.log10 ? '-log10P' : 'value'];
    const lines = [head.join(',')];
    res.points.forEach((pt) => {
      lines.push([pt.snp, pt.chr, pt.pos, pt.p, pt.y.toFixed(5)].join(','));
    });
    return lines.join('\n');
  }

  root.MANH = {
    toNum: toNum,
    parse: parse,
    thresholdsOf: thresholdsOf,
    niceScale: niceScale,
    topHits: topHits,
    csvOf: csvOf,
    fmtP: fmtP,
    compareChr: compareChr,
  };
})(window);
