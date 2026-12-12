/* 「曼哈顿 + SNP 密度」组合图内核
 *
 * 上半张图用 MANH.parse 的结果（须先加载 manhattan_core.js，全局名 MANH）：
 * 位点按染色体首尾相接拼成一条全基因组坐标，纵轴 -log10(P)。
 *
 * 下半条密度带复用同一套 x 坐标：按窗口（默认 10 Mb）统计每个区间内的 SNP 数，
 * 这样密度格与上方的点严格对齐，能直接看出「峰是否落在 SNP 稀疏区」。
 *
 * 只算数，不画图。
 */
(function (root) {
  'use strict';

  /* 可选窗口。组合图上每条染色体只占整幅宽度的百分之一二，
   * 窗口太小格子会细到看不见，默认给到 10 Mb。 */
  const WINDOWS = [
    { v: 1000000, t: '1 Mb' },
    { v: 2000000, t: '2 Mb' },
    { v: 5000000, t: '5 Mb' },
    { v: 10000000, t: '10 Mb' },
    { v: 20000000, t: '20 Mb' },
    { v: 50000000, t: '50 Mb' },
  ];

  /* 按窗口统计每条染色体上的 SNP 数
   * res 来自 MANH.parse：bands 里每个 band 有 arr（已按 pos 排序）、start、chr */
  function density(res, opt) {
    const o = opt || {};
    let bin = Number(o.bin);
    if (!isFinite(bin) || bin < 1e4) bin = 1e7;

    let maxCount = 0, totalCells = 0, filled = 0;

    const rows = res.bands.map((b) => {
      const n = b.arr.length;
      const maxPos = n ? b.arr[n - 1].pos : 1;
      const nb = Math.max(1, Math.ceil(maxPos / bin));
      const cells = new Array(nb).fill(0);
      for (let i = 0; i < n; i++) {
        const k = Math.min(nb - 1, Math.floor(b.arr[i].pos / bin));
        cells[k]++;
        if (cells[k] > maxCount) maxCount = cells[k];
      }
      for (let k = 0; k < nb; k++) if (cells[k] > 0) filled++;
      totalCells += nb;
      return { chr: b.chr, start: b.start, cells: cells, nb: nb, maxPos: maxPos };
    });

    if (!(maxCount > 0)) maxCount = 1;

    return {
      rows: rows,
      bin: bin,
      maxCount: maxCount,
      cells: totalCells,
      filled: filled,
      n: res.n,
      emptyPct: totalCells ? 1 - filled / totalCells : 0,
    };
  }

  /* 颜色分档：线性等分，和 SNP 密度图保持同一口径 */
  function levelOf(v, maxCount, k) {
    if (!(v > 0)) return -1;
    const idx = Math.floor((v / maxCount) * k);
    return Math.max(0, Math.min(k - 1, idx));
  }

  /* 密度最高的窗口，用来在状态栏点名 */
  function peakWindow(dens) {
    let best = null;
    dens.rows.forEach((r) => {
      r.cells.forEach((c, k) => {
        if (!best || c > best.count) {
          best = {
            chr: r.chr, count: c,
            from: k * dens.bin, to: Math.min((k + 1) * dens.bin, r.maxPos),
          };
        }
      });
    });
    return best;
  }

  function csvPoints(res, dens) {
    const head = ['SNP', 'Chromosome', 'Position', 'P', res.log10 ? '-log10P' : 'value',
      'WindowStart', 'WindowCount'];
    const lines = [head.join(',')];
    const winOf = new Map();
    if (dens) dens.rows.forEach((r) => winOf.set(r.chr, r));
    res.points.forEach((pt) => {
      const r = winOf.get(pt.chr);
      const k = r ? Math.min(r.nb - 1, Math.floor(pt.pos / dens.bin)) : -1;
      const cnt = r && k >= 0 ? r.cells[k] : '';
      lines.push([pt.snp, pt.chr, pt.pos, pt.p, pt.y.toFixed(5),
        k >= 0 ? k * dens.bin : '', cnt].join(','));
    });
    return lines.join('\n');
  }

  function csvDensity(dens) {
    const lines = ['Chromosome,WindowStart,WindowEnd,SNPCount'];
    dens.rows.forEach((r) => {
      r.cells.forEach((c, k) => {
        lines.push([r.chr, k * dens.bin, Math.min((k + 1) * dens.bin, r.maxPos), c].join(','));
      });
    });
    return lines.join('\n');
  }

  root.MHD = {
    WINDOWS: WINDOWS,
    density: density,
    levelOf: levelOf,
    peakWindow: peakWindow,
    csvPoints: csvPoints,
    csvDensity: csvDensity,
  };
})(window);
