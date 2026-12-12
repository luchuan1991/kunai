/* 细胞周期比例图（堆叠比例 + 细胞数，双栏水平条形图）
 *
 * 左栏：每个亚群的 G1 / G2M / S 构成比（0–1 堆叠条）
 * 右栏：同一批亚群的细胞数（单色横条）
 * 两栏共用同一个亚群顺序，所以「某群增殖比例高但细胞少」这种错位能直接看出来。
 *
 * 全部是纯 SVG：出图不依赖 canvas，导出 PNG/PDF/SVG/TIFF 走平台的统一链路。
 */
(function (root) {
  'use strict';

  /* 图例与堆叠顺序都按 G1 → G2M → S（平台截图就是这个次序），
   * 注意不是 G1 → S → G2M：Seurat 的 Phase 因子默认 level 是 G1/S/G2M，
   * 但出图时按生物学时间顺序排更好读：生长期 → 分裂准备 → DNA 合成。 */
  const PH = ['G1', 'G2M', 'S'];

  const DEFAULTS = {
    width: 780, height: 520,
    title: '', titleSize: 15, titleColor: '#1c2230',
    font: 'Arial',
    barW: 0.56, gap: 52,
    yLabelSize: 11, xLabelSize: 10, xTitleSize: 11, legendSize: 11,
    xTitle1: 'proportion', xTitle2: 'cell_num',
    axisColor: '#3a4252', labelColor: '#1c2230', gridColor: '#e6e9f0',
    cBar: '#4d4d4d', cG1: '#4a8fe0', cG2M: '#22b14c', cS: '#f4614a',
    showLegend: true, showGrid: true, showNum: false,
    order: 'asc', by: 'cluster',
  };

  function isCJK(ch) { return /[\u3400-\u9FFF\u3000-\u303F\uFF00-\uFFEF]/.test(ch); }
  function textW(s, size) {
    let w = 0;
    for (const ch of String(s == null ? '' : s)) w += isCJK(ch) ? size : size * 0.55;
    return w;
  }
  function fam(f) {
    if (f === 'Times') return '"Times New Roman", "Songti SC", "SimSun", serif';
    if (f === 'Consolas') return '"Consolas", "Courier New", monospace';
    return '"Arial", "Helvetica Neue", "Microsoft YaHei", sans-serif';
  }
  function esc(s) {
    return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }
  function clamp(v, a, b) { return Math.max(a, Math.min(b, v)); }

  /* 整齐刻度：1 / 2 / 5 × 10^k */
  function niceTicks(hi, n) {
    n = n || 4;
    if (!(hi > 0)) return [0, 1];
    const raw = hi / n;
    const mag = Math.pow(10, Math.floor(Math.log10(raw || 1)));
    const k = raw / mag;
    const step = (k >= 7.5 ? 10 : k >= 3.5 ? 5 : k >= 1.5 ? 2 : 1) * mag;
    const out = [0];
    for (let v = step; v <= hi + step / 2; v += step) out.push(v);
    return out;
  }

  /* 计数轴：先定步长，再让上界取到步长的整数倍且 ≥ 最大值。
   * 之前直接拿 niceTicks 的最后一格当上界，maxN=312、刻度到 300 时最长那根条会顶到边框外。 */
  function countAxis(maxN, n) {
    if (!(maxN > 0)) return { top: 1, ticks: [0, 1] };
    const raw = maxN / (n || 5);
    const mag = Math.pow(10, Math.floor(Math.log10(raw || 1)));
    const k = raw / mag;
    const step = (k >= 7.5 ? 10 : k >= 3.5 ? 5 : k >= 1.5 ? 2 : 1) * mag;
    const top = Math.ceil(maxN / step) * step;
    const ticks = [];
    for (let v = 0; v <= top + step / 2; v += step) ticks.push(v);
    return { top: top, ticks: ticks };
  }

  /* ---------------- 统计：亚群 × 周期 ---------------- */
  /* model 来自 SCEngine.parseCells；phases 与 model.cells 等长，取值 G1 / S / G2M
   * by：行按什么分组。默认亚群（平台卡片的口径），另给 group / sample
   * ——平台原来那张「细胞周期比较」是按分组出图的，换成按亚群后那个视角不能丢。 */
  function stats(model, phases, opts) {
    opts = opts || {};
    const by = opts.by || 'cluster';
    const keyOf = (c) => {
      const v = by === 'group' ? c.group : by === 'sample' ? c.sample : c.cluster;
      return String(v == null ? '' : v).trim() || '(未命名)';
    };
    const use = model.cells.map((c, i) => ({ c: c, p: phases[i] || 'G1' }));
    const map = new Map();
    use.forEach((it) => {
      const key = keyOf(it.c);
      let o = map.get(key);
      if (!o) {
        o = { name: key, n: 0, count: { G1: 0, S: 0, G2M: 0 }, prop: {} };
        map.set(key, o);
      }
      o.n += 1;
      o.count[it.p] = (o.count[it.p] || 0) + 1;
    });
    const rows = Array.from(map.values());
    rows.forEach((r) => {
      PH.forEach((p) => { r.prop[p] = r.n ? r.count[p] / r.n : 0; });
    });
    const order = opts.order || DEFAULTS.order;
    if (order === 'asc') rows.sort((a, b) => a.n - b.n || String(a.name).localeCompare(String(b.name)));
    else if (order === 'desc') rows.sort((a, b) => b.n - a.n || String(a.name).localeCompare(String(b.name)));
    const total = rows.reduce((s, r) => s + r.n, 0);
    const byPhase = { G1: 0, S: 0, G2M: 0 };
    rows.forEach((r) => PH.forEach((p) => { byPhase[p] += r.count[p]; }));
    return {
      rows: rows, total: total, byPhase: byPhase, by: by,
      byLabel: by === 'group' ? '分组' : by === 'sample' ? '样本' : '亚群',
      maxN: rows.reduce((m, r) => Math.max(m, r.n), 0),
    };
  }

  /* ---------------- 出图 ---------------- */
  function fig(res, st) {
    st = Object.assign({}, DEFAULTS, st || {});
    const W = Math.round(st.width), H = Math.round(st.height);
    const rows = res.rows;
    const F = fam(st.font);
    const T = (x, y, s, o) => {
      o = o || {};
      return '<text x="' + x.toFixed(1) + '" y="' + y.toFixed(1) + '" font-family="' + esc(F)
        + '" font-size="' + o.size + '" fill="' + esc(o.fill || st.labelColor) + '"'
        + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
        + (o.weight ? ' font-weight="' + o.weight + '"' : '')
        + '>' + esc(s) + '</text>';
    };
    if (!rows.length) {
      return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H + '" viewBox="0 0 ' + W + ' ' + H + '">'
        + '<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"></rect>'
        + T(W / 2, H / 2, '没有可画的分组', { size: 13, anchor: 'middle', fill: '#8b94a5' }) + '</svg>';
    }

    /* 左边距按最长的亚群名留 */
    const labelW = Math.min(W * 0.34,
      Math.max.apply(null, rows.map((r) => textW(r.name, st.yLabelSize))) + 12);
    const legendW = st.showLegend
      ? Math.max(52, 18 + Math.max.apply(null, PH.map((p) => textW(p, st.legendSize)))) + 8 : 10;
    const padT = st.title ? Math.round(st.titleSize * 2.1) : 16;
    const padB = Math.round(st.xLabelSize + st.xTitleSize + 24);
    const xA = Math.round(labelW + 8);
    const xB = Math.max(xA + 120, W - legendW - 8);
    const y1 = padT, y0 = H - padB;
    const rh = (y0 - y1) / rows.length;
    /* 厚度上限 40：只有两个分组时 rh 能到 200，不封顶就会得到两根大色块，
     * 反而不像条形图。想让条更粗就加行（或调柱子宽度，但同样受这个上限约束）。 */
    const barH = clamp(rh * st.barW, 2, Math.min(40, Math.max(2, rh - 2)));

    /* 两栏宽度：左栏（比例）略宽一点，右栏只要放得下最长刻度 */
    const avail = xB - xA - st.gap;
    const leftW = Math.round(avail * 0.56);
    const rightW = Math.round(avail - leftW);
    const x0l = xA, x1l = xA + leftW;
    const x0r = x1l + st.gap, x1r = x0r + rightW;

    let s = '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '">'
      + '<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"></rect>';

    /* —— 左栏：0–1 堆叠比例 —— */
    const pTicks = [0, 0.2, 0.4, 0.6, 0.8, 1];
    s += '<rect x="' + x0l + '" y="' + y1 + '" width="' + leftW + '" height="' + (y0 - y1)
      + '" fill="#FFFFFF" stroke="#c9cfdb" stroke-width="1"></rect>';
    pTicks.forEach((v) => {
      const px = x0l + v * leftW;
      if (st.showGrid) {
        s += '<line x1="' + px.toFixed(1) + '" y1="' + y1 + '" x2="' + px.toFixed(1) + '" y2="' + y0
          + '" stroke="' + esc(st.gridColor) + '" stroke-width="1"></line>';
      }
    });

    /* —— 右栏：0–max 细胞数 —— */
    const na = countAxis(res.maxN, 5);
    const nTicks = na.ticks;
    const nTop = na.top || 1;
    s += '<rect x="' + x0r + '" y="' + y1 + '" width="' + rightW + '" height="' + (y0 - y1)
      + '" fill="#FFFFFF" stroke="#c9cfdb" stroke-width="1"></rect>';
    nTicks.forEach((v) => {
      const px = x0r + v / nTop * rightW;
      if (px > x1r + 0.5) return;
      if (st.showGrid) {
        s += '<line x1="' + px.toFixed(1) + '" y1="' + y1 + '" x2="' + px.toFixed(1) + '" y2="' + y0
          + '" stroke="' + esc(st.gridColor) + '" stroke-width="1"></line>';
      }
    });

    /* —— 条与标签 —— */
    const phaseColor = { G1: st.cG1, S: st.cS, G2M: st.cG2M };
    rows.forEach((r, i) => {
      const yc = y1 + (i + 0.5) * rh;
      const by = yc - barH / 2;
      /* 左：堆叠 */
      let acc = 0;
      PH.forEach((p) => {
        const w = r.prop[p] * leftW;
        if (w <= 0.2) { acc += w; return; }
        s += '<rect x="' + (x0l + acc).toFixed(2) + '" y="' + by.toFixed(1) + '" width="' + w.toFixed(2)
          + '" height="' + barH.toFixed(1) + '" fill="' + phaseColor[p] + '" stroke="#FFFFFF" stroke-width="0.8">'
          + '<title>' + esc(r.name + ' · ' + p + '：' + r.count[p] + ' 个（'
            + (r.prop[p] * 100).toFixed(1) + '%）') + '</title></rect>';
        acc += w;
      });
      /* 右：细胞数 */
      const bw = r.n / nTop * rightW;
      s += '<rect x="' + x0r + '" y="' + by.toFixed(1) + '" width="' + Math.max(0.8, bw).toFixed(2)
        + '" height="' + barH.toFixed(1) + '" fill="' + st.cBar + '"><title>'
        + esc(r.name + '：' + r.n + ' 个细胞') + '</title></rect>';
      if (st.showNum) {
        s += T(x0r + Math.max(0.8, bw) + 5, yc + st.xLabelSize * 0.35, String(r.n),
          { size: st.xLabelSize, fill: '#4a5262' });
      }
      /* 亚群名 */
      s += T(x0l - 8, yc + st.yLabelSize * 0.35, r.name,
        { size: st.yLabelSize, fill: st.labelColor, anchor: 'end' });
    });

    /* —— 刻度与轴标题 —— */
    pTicks.forEach((v) => {
      s += T(x0l + v * leftW, y0 + st.xLabelSize + 6, v === 0 || v === 1 ? String(v) : v.toFixed(1),
        { size: st.xLabelSize, fill: st.axisColor, anchor: 'middle' });
    });
    nTicks.forEach((v) => {
      const px = x0r + v / nTop * rightW;
      if (px > x1r + 0.5) return;
      s += T(px, y0 + st.xLabelSize + 6, String(+v.toFixed(0)),
        { size: st.xLabelSize, fill: st.axisColor, anchor: 'middle' });
    });
    const tyTitle = y0 + st.xLabelSize + st.xTitleSize + 18;
    s += T((x0l + x1l) / 2, tyTitle, st.xTitle1,
      { size: st.xTitleSize, fill: st.axisColor, anchor: 'middle' })
      + T((x0r + x1r) / 2, tyTitle, st.xTitle2,
        { size: st.xTitleSize, fill: st.axisColor, anchor: 'middle' });

    /* —— 图例（G1 / G2M / S，实心方块） —— */
    if (st.showLegend) {
      const lx = xB + 12;
      const step = st.legendSize + 11;
      let ly = (y0 + y1) / 2 - (PH.length * step) / 2 + st.legendSize;
      PH.forEach((p) => {
        const pct = res.total ? (res.byPhase[p] / res.total * 100).toFixed(1) : '0.0';
        s += '<rect x="' + lx + '" y="' + (ly - st.legendSize + 1).toFixed(1) + '" width="10" height="10" rx="1.5" fill="'
          + phaseColor[p] + '"><title>' + esc(p + '：' + res.byPhase[p] + ' 个细胞，' + pct + '%') + '</title></rect>'
          + T(lx + 15, ly, p, { size: st.legendSize, fill: st.labelColor });
        ly += step;
      });
    }

    if (st.title) {
      s += T(W / 2, Math.round(st.titleSize + 8), st.title,
        { size: st.titleSize, fill: st.titleColor, anchor: 'middle', weight: 600 });
    }
    return s + '</svg>';
  }

  /* ---------------- 结果表 ---------------- */
  function tableCsv(res) {
    const head = [res.byLabel || '亚群', '细胞数', 'G1数', 'G1比例', 'G2M数', 'G2M比例', 'S数', 'S比例'];
    const rows = res.rows.map((r) => [r.name, r.n,
      r.count.G1, (r.prop.G1 * 100).toFixed(2) + '%',
      r.count.G2M, (r.prop.G2M * 100).toFixed(2) + '%',
      r.count.S, (r.prop.S * 100).toFixed(2) + '%']);
    rows.push(['合计', res.total,
      res.byPhase.G1, (res.byPhase.G1 / res.total * 100).toFixed(2) + '%',
      res.byPhase.G2M, (res.byPhase.G2M / res.total * 100).toFixed(2) + '%',
      res.byPhase.S, (res.byPhase.S / res.total * 100).toFixed(2) + '%']);
    return '\ufeff' + [head].concat(rows).map((r) => r.join(',')).join('\n');
  }

  root.CB = { PH: PH, DEFAULTS: DEFAULTS, stats: stats, fig: fig, tableCsv: tableCsv, textW: textW };
})(window);
