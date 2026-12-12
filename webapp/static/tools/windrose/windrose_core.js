/* 风玫瑰图内核
 *
 * 输入是三列长表：分组 + 风向(0-360) + 风速。
 *   - 风向按「风向间隔」切扇区（默认 30°，即 12 个方位）；
 *   - 风速按区间切层（自动：起始 0、步长 w、共 n 档；或自定义切点）；
 *   - 每个扇区按风速层堆叠计数。
 * 这里只算数与布局，不画图。
 */
(function (root) {
  'use strict';

  const DIR_STEPS = [10, 15, 22.5, 30, 45, 60, 90];

  const NA_RE = /^(na|n\/a|null|nan|none|\.|-|—|\/)$/i;

  function toNum(v) {
    if (v == null) return NaN;
    if (typeof v === 'number') return isFinite(v) ? v : NaN;
    const s = String(v).trim();
    if (!s || NA_RE.test(s)) return NaN;
    /* 先洗掉千分位与单位，但清洗后必须还剩数字：否则中文表头（风向/风速）
     * 会被洗成空串，Number('') === 0，凭空多出一组全是 0 的记录 */
    const cleaned = s.replace(/,/g, '').replace(/[^\d.eE+\-]/g, '');
    if (!/\d/.test(cleaned)) return NaN;
    const x = Number(cleaned);
    return isFinite(x) ? x : NaN;
  }

  /* ============================ 解析 ============================ */
  function parseRows(aoa) {
    if (!aoa || aoa.length < 2) throw new Error('至少要有表头 + 1 行数据');
    const rows = [];
    const badDir = [];
    const badNum = [];
    aoa.forEach((r, i) => {
      if (!r) return;
      const g = String(r[0] == null ? '' : r[0]).trim();
      if (!g) return;
      const dir = toNum(r[1]);
      const sp = toNum(r[2]);
      if (!isFinite(dir) || !isFinite(sp)) {
        /* 表头行不算错，其余记下来 */
        if (i > 0) badNum.push(i + 1);
        return;
      }
      if (dir < 0 || dir > 360) { badDir.push('第 ' + (i + 1) + ' 行 ' + dir + '°'); return; }
      rows.push({ group: g, dir: dir === 360 ? 0 : dir, speed: sp });
    });
    if (!rows.length) throw new Error('没读到有效数据：需要「分组 / 风向 / 风速」三列');
    if (badDir.length) {
      throw new Error('风向必须在 0–360 之间：' + badDir.length + ' 行超界（'
        + badDir.slice(0, 3).join('，') + (badDir.length > 3 ? ' 等' : '') + '）');
    }
    return { rows: rows, skipped: badNum.length };
  }

  /* ============================ 风速分档 ============================ */
  function parseCuts(text) {
    const arr = String(text || '').split(/[,，\s]+/).map(toNum).filter(isFinite);
    if (arr.length < 2) throw new Error('自定义区间至少要有 2 个切点，例如 0,4,8,12,16');
    for (let i = 1; i < arr.length; i++) {
      if (arr[i] <= arr[i - 1]) throw new Error('自定义区间必须递增：' + arr.join(','));
    }
    return arr;
  }

  function autoCuts(count, width) {
    const n = Math.max(1, Math.round(count || 4));
    const w = width > 0 ? width : 3;
    const cuts = [];
    for (let i = 0; i <= n; i++) cuts.push(Number((i * w).toFixed(4)));
    return cuts;
  }

  /* 由切点生成每档标签：0-3 / 3-6 / 6-9 / ≥9 */
  function labelsOf(cuts) {
    const out = [];
    for (let i = 0; i < cuts.length - 1; i++) {
      const last = i === cuts.length - 2;
      out.push(last ? '≥' + trim(cuts[i]) : trim(cuts[i]) + '-' + trim(cuts[i + 1]));
    }
    return out;
  }

  function trim(v) {
    const s = Number(v).toFixed(2);
    return s.replace(/\.?0+$/, '');
  }

  /* ============================ 主流程 ============================ */
  function compute(aoa, opt) {
    const o = opt || {};
    const parsed = parseRows(aoa);
    const rows = parsed.rows;

    const step = o.dirStep > 0 ? o.dirStep : 30;
    const nSec = Math.max(1, Math.round(360 / step));
    const realStep = 360 / nSec;

    const cuts = (o.custom && String(o.cuts || '').trim())
      ? parseCuts(o.cuts)
      : autoCuts(o.binCount, o.binWidth);
    const labels = labelsOf(cuts);
    const nBins = labels.length;

    const warnings = [];
    if (parsed.skipped) warnings.push(parsed.skipped + ' 行数值缺失，已跳过');

    const order = [];
    const map = new Map();
    rows.forEach((r) => {
      if (!map.has(r.group)) { map.set(r.group, { name: r.group, n: 0, sectors: null, total: 0 }); order.push(r.group); }
      const g = map.get(r.group);
      if (!g.sectors) {
        g.sectors = [];
        for (let s = 0; s < nSec; s++) {
          g.sectors.push({ start: s * realStep, total: 0, bins: new Array(nBins).fill(0) });
        }
      }
      const si = Math.min(nSec - 1, Math.floor(r.dir / realStep));
      let bi = nBins - 1;
      for (let i = 0; i < nBins - 1; i++) {
        if (r.speed >= cuts[i] && r.speed < cuts[i + 1]) { bi = i; break; }
      }
      if (r.speed < cuts[0]) bi = 0;
      g.sectors[si].bins[bi]++;
      g.sectors[si].total++;
      g.total++;
      g.n++;
    });

    const groups = order.map((k) => map.get(k));
    if (!groups.length) throw new Error('没有可用的分组');

    /* 超出最后一档上界的观测单独报一下，避免用户以为数据丢了 */
    let over = 0;
    const top = cuts[cuts.length - 1];
    rows.forEach((r) => { if (r.speed >= top) over++; });
    if (over) warnings.push(over + ' 个观测的风速 ≥ ' + trim(top) + '，并入最后一档');

    let maxCount = 0;
    groups.forEach((g) => g.sectors.forEach((s) => { if (s.total > maxCount) maxCount = s.total; }));
    if (maxCount <= 0) throw new Error('每个方位都没有数据，检查风向列');

    /* target 6 让每格更细：27 次 → 0/5/10/…/30，而不是 0/10/20/30 */
    const scale = niceScale(0, maxCount, 6);

    return {
      groups: groups,
      step: realStep,
      nSectors: nSec,
      cuts: cuts,
      labels: labels,
      nBins: nBins,
      maxCount: maxCount,
      scale: scale,
      n: rows.length,
      warnings: warnings,
      skipped: parsed.skipped,
    };
  }

  /* 径向 nice 刻度：0 起，1-2-2.5-5 档 */
  function niceScale(min, max, target) {
    const want = target || 5;
    if (!isFinite(min) || !isFinite(max)) { min = 0; max = 10; }
    if (min === max) { max = min + 1; }
    const raw = (max - min) / want;
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const norm = raw / mag;
    let step;
    if (norm <= 1) step = 1;
    else if (norm <= 2) step = 2;
    else if (norm <= 2.5) step = 2.5;
    else if (norm <= 5) step = 5;
    else step = 10;
    step *= mag;
    if (step < 1) step = 1;
    const hi = Math.ceil(max / step) * step;
    const ticks = [];
    for (let v = min; v <= hi + step * 1e-6; v += step) ticks.push(Math.round(v / step) * step);
    return { lo: min, hi: hi, step: step, ticks: ticks };
  }

  /* 结果导出 CSV：分组 × 风向 × 风速档 */
  function csvOf(res) {
    const head = ['分组', '风向起', '风向止'].concat(res.labels).concat(['合计']);
    const lines = [head.join(',')];
    res.groups.forEach((g) => {
      g.sectors.forEach((s, i) => {
        const end = (i + 1) * res.step;
        lines.push([g.name, trim(s.start), trim(end === 360 ? 360 : end)]
          .concat(s.bins).concat([s.total]).join(','));
      });
    });
    return lines.join('\n');
  }

  root.WROSE = {
    DIR_STEPS: DIR_STEPS,
    toNum: toNum,
    parseRows: parseRows,
    parseCuts: parseCuts,
    autoCuts: autoCuts,
    labelsOf: labelsOf,
    compute: compute,
    niceScale: niceScale,
    csvOf: csvOf,
    trim: trim,
  };
})(window);
