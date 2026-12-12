/* 多轨方形曼哈顿图内核
 *
 * 与单轨的区别：每个 SNP 在若干 trait 上各有一个 P 值，图里按 trait 分色叠加，
 * 一个 SNP 会贡献多组 (x, y)，共用同一套染色体坐标。
 *   - 前三列 SNP / Chromosome / Position 固定；
 *   - 其后每一列是一个 trait，各自 -log10；
 *   - 纵轴上限取所有 trait 的最大值；
 *   - 底部色带按染色体分块，方便对齐。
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

    const tCols = [];
    header.forEach((h, j) => {
      if (j === iSnp || j === iChr || j === iPos) return;
      let ok = 0;
      for (let i = 1; i < Math.min(aoa.length, 200); i++) {
        if (isFinite(toNum(aoa[i] && aoa[i][j]))) ok++;
      }
      if (ok >= 3) tCols.push(j);
    });
    if (!tCols.length) throw new Error('没找到 P 值列：前三列之后应至少有一列 0–1 的 P 值');
    if (tCols.length > 8) throw new Error('trait 列太多了（' + tCols.length + ' 列），最多 8 列');

    const traits = tCols.map((j) => header[j] || ('trait' + (j + 1)));
    const points = [];
    let skipped = 0;
    let zeroP = 0;

    /* P=0 是软件下溢的结果，直接 -log10 会变成 300 把纵轴拉爆。
     * 先扫一遍每列的最小正 P，P=0 用「该列最小正 P 的 1/10」兜底。 */
    const minPos = tCols.map(() => Infinity);
    for (let i = 1; i < aoa.length; i++) {
      const r = aoa[i];
      if (!r) continue;
      for (let ti = 0; ti < tCols.length; ti++) {
        const v = toNum(r[tCols[ti]]);
        if (isFinite(v) && v > 0 && v < minPos[ti]) minPos[ti] = v;
      }
    }
    const floors = minPos.map((m) => (isFinite(m) ? m / 10 : 1e-300));

    for (let i = 1; i < aoa.length; i++) {
      const r = aoa[i];
      if (!r) continue;
      const chr = String(r[iChr] == null ? '' : r[iChr]).trim();
      const pos = toNum(r[iPos]);
      if (!chr || !isFinite(pos)) { skipped++; continue; }

      const ys = [];
      let any = false;
      for (let ti = 0; ti < tCols.length; ti++) {
        const v = toNum(r[tCols[ti]]);
        if (!isFinite(v)) { ys.push(null); continue; }
        let p = v;
        if (!(p > 0)) { p = floors[ti]; zeroP++; }
        if (p > 1) p = 1;
        ys.push(o.log10 === false ? p : -Math.log10(p));
        any = true;
      }
      if (!any) { skipped++; continue; }
      points.push({ snp: String(r[iSnp] == null ? '' : r[iSnp]).trim(), chr: chr, pos: pos, ys: ys });
    }
    if (!points.length) throw new Error('没有可用数据：检查染色体与位置列是否为空');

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

    let total = bands.reduce((a, b) => a + b.len, 0);
    const minLen = total * 0.015;     /* X / Y 这类太短的按 1.5% 画，标号才分得开 */
    bands.forEach((b) => { if (b.len < minLen) b.len = minLen; });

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

    let maxY = 0, peak = null;
    points.forEach((pt) => {
      pt.ys.forEach((y, ti) => {
        if (y != null && y > maxY) { maxY = y; peak = { snp: pt.snp, chr: pt.chr, pos: pt.pos, trait: traits[ti], y: y }; }
      });
    });
    if (!(maxY > 0)) maxY = 1;

    /* 两个 trait 的 P 值几乎完全相同时，图上只会看到后画的那层颜色，
     * 容易被当成"某个 trait 没画出来"，这里先查出来提示 */
    const dupPairs = [];
    for (let a = 0; a < traits.length; a++) {
      for (let b = a + 1; b < traits.length; b++) {
        let same = 0, cmp = 0;
        for (let k = 0; k < points.length; k++) {
          const ya = points[k].ys[a], yb = points[k].ys[b];
          if (ya == null || yb == null) continue;
          cmp++;
          if (Math.abs(ya - yb) < 1e-9) same++;
        }
        if (cmp > 100 && same / cmp > 0.9) dupPairs.push(traits[a] + ' 与 ' + traits[b]);
      }
    }

    return {
      points: points,
      bands: bands,
      traits: traits,
      dupPairs: dupPairs,
      tCols: tCols,
      xMax: xMax,
      maxY: maxY,
      n: points.length,
      peak: peak,
      log10: o.log10 !== false,
      header: header,
      skipped: skipped,
      zeroP: zeroP,
      nDraw: points.length * traits.length,
    };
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

  /* 每个 trait 的最高位点（图例或标注用） */
  function tops(res, k) {
    const out = [];
    res.traits.forEach((name, ti) => {
      const arr = res.points.filter((p) => p.ys[ti] != null).sort((a, b) => b.ys[ti] - a.ys[ti]);
      out.push({ trait: name, index: ti, items: arr.slice(0, k || 3) });
    });
    return out;
  }

  function csvOf(res) {
    const head = ['SNP', 'Chromosome', 'Position'].concat(res.traits.map((t) => res.log10 ? '-log10P(' + t + ')' : 'P(' + t + ')'));
    const lines = [head.join(',')];
    res.points.forEach((pt) => {
      lines.push([pt.snp, pt.chr, pt.pos].concat(pt.ys.map((y) => (y == null ? 'NA' : y.toFixed(5)))).join(','));
    });
    return lines.join('\n');
  }

  root.MMANH = {
    toNum: toNum,
    parse: parse,
    niceScale: niceScale,
    tops: tops,
    csvOf: csvOf,
    compareChr: compareChr,
  };
})(window);
