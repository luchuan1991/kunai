/* 堆叠误差柱状图内核（stacked bar with error bars）
 *
 * 一张图两件事：柱高＝各变量均值**逐段累加**，误差棒＝该段自身均值的 ± 误差。
 *
 * 输入两种排布（自动认）：
 *   长表：分组 / 变量 / 数值 三列，同一（分组,变量）多行即重复样本；
 *   宽表：第 1 列分组，其余每列一个变量，同组多行竖向重复（原卡片与示例 xlsx 就是这种）。
 *
 * 误差口径：标准误 SE = SD/√n；标准差 SD（n−1）；95% 置信区间 = t(0.975, n−1)·SE。
 *   每组每变量样本数 n < 2 时算不出 SE/CI，该段只画柱不画棒，并在状态栏报数。
 *
 * 读图边界（写进说明页，别让审稿人问）：
 *   ① 误差棒是**该段自身均值**的误差，不是「累计和」的误差；累计误差要按方差相加，本图不做。
 *   ② 堆叠只看结构，段与段之间不能横向比高低 —— 同一段跨组比才有意义。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    original: {
      name: '原图配色（红 / 青）',
      colors: ['#E4573D', '#2F9E8F', '#4C78A8', '#E9C46A', '#9B5DE5', '#F4A261', '#6A9B7E', '#B5525C'],
    },
    tab10: {
      name: '分类十色',
      colors: ['#1F77B4', '#FF7F0E', '#2CA02C', '#D62728', '#9467BD', '#8C564B', '#E377C2', '#7F7F7F'],
    },
    nature: {
      name: 'Nature 冷色',
      colors: ['#4C78A8', '#72B7B2', '#F58518', '#E45756', '#54A24B', '#B279A2', '#EECA3B', '#9D755D'],
    },
    muted: {
      name: '柔和六色',
      colors: ['#C46A5A', '#7FA79C', '#7D8FC4', '#D9B36C', '#9B82C4', '#B7A9A0'],
    },
  };
  const PALETTE_NAMES = Object.keys(PALETTES).reduce((o, k) => { o[k] = PALETTES[k].name; return o; }, {});

  const DEFAULT_STYLE = {
    palette: 'original',
    colors: [],
    errMode: 'se',            /* se | sd | ci */
    barWidth: 0.62,           /* 柱宽 / 类目间距 */
    whiteEdge: 1.4,           /* 段与段之间的白色分隔线 */
    capWidth: 11,             /* 误差棒端帽宽 */
    errLine: 1.3,
    errColor: '#2B2F45',
    errUpperOnly: false,      /* 只画上半段（段顶以上） */
    errScope: 'total',        /* total（整根柱顶，误差按方差相加）| segment（每段各自一段） */
    stackOrder: 'data',       /* data | asc | desc（按首组均值重排变量顺序） */
    showGrid: true,
    gridColor: '#E6E9F0',
    axisColor: '#2B2F45',
    axisSize: 11,
    xLabelRotate: null,       /* null = 自动（放不下就斜 30°） */
    yTitle: '',
    yMin: null,
    yMax: null,
    yTickStep: null,
    showValue: false,         /* 段内写数值 */
    valueSize: 9,
    showLegend: true,
    legendSize: 11,
    legendPos: 'inside',      /* inside（绘图区右上）| top（图上方居中）| none */
    titleText: '',
    titleSize: 14,
    titleColor: '#2B2F45',
    width: 720,
    height: 520,
  };

  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const isNum = (v) => v !== null && v !== '' && v !== undefined && isFinite(+v);
  const n2 = (v) => (Math.round(v * 100) / 100).toString();
  const fmt = (v, d) => {
    const x = +v;
    if (!isFinite(x)) return '';
    const s = x.toFixed(d == null ? 3 : d);
    return s.indexOf('.') >= 0 ? s.replace(/0+$/, '').replace(/\.$/, '') : s;
  };

  /* 双侧 0.975 分位 t 值（df 1..30），df>30 用 1.96 */
  const T975 = [12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228,
    2.201, 2.179, 2.160, 2.145, 2.131, 2.120, 2.110, 2.101, 2.093, 2.086,
    2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042];
  const t975 = (df) => (df >= 1 && df <= 30 ? T975[df - 1] : 1.96);

  function stats(values) {
    const n = values.length;
    if (!n) return null;
    const mean = values.reduce((a, b) => a + b, 0) / n;
    if (n < 2) return { n, mean, sd: null, se: null, ci: null };
    const varr = values.reduce((a, b) => a + (b - mean) * (b - mean), 0) / (n - 1);
    const sd = Math.sqrt(varr);
    const se = sd / Math.sqrt(n);
    return { n, mean, sd, se, ci: t975(n - 1) * se };
  }

  const errOf = (s, mode) => {
    if (!s) return 0;
    if (mode === 'sd') return s.sd || 0;
    if (mode === 'ci') return s.ci || 0;
    return s.se || 0;
  };

  /* ---------------- 解析 ---------------- */
  function parse(rows) {
    if (!rows || !rows.length) throw new Error('没有数据：第一列分组，其余每列一个变量（长表则是 分组/变量/数值 三列）');
    const head = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    const body = rows.slice(1).filter((r) => r && r.length && String(r[0] == null ? '' : r[0]).trim() !== '');
    if (!body.length) throw new Error('只有表头没有数据行');

    /* 长表判定：≥3 列，且第 2 列存在非数值内容（变量名） */
    let longCnt = 0;
    body.forEach((r) => { if (!isNum(r[1]) && String(r[1] == null ? '' : r[1]).trim() !== '') longCnt++; });
    const isLong = head.length >= 3 && longCnt >= Math.ceil(body.length * 0.8);

    const groups = [];
    const gIndex = new Map();
    const touch = (name) => {
      if (!gIndex.has(name)) { gIndex.set(name, groups.length); groups.push({ name, cells: new Map() }); }
      return groups[gIndex.get(name)];
    };
    const push = (g, v, x) => {
      if (!g.cells.has(v)) g.cells.set(v, []);
      g.cells.get(v).push(x);
    };

    const varOrder = [];
    let skipped = 0;
    if (isLong) {
      body.forEach((r) => {
        const gn = String(r[0] == null ? '' : r[0]).trim();
        const vn = String(r[1] == null ? '' : r[1]).trim();
        if (!gn || !vn || !isNum(r[2])) { skipped++; return; }
        if (varOrder.indexOf(vn) < 0) varOrder.push(vn);
        push(touch(gn), vn, +r[2]);
      });
    } else {
      const vars = head.slice(1);
      vars.forEach((v) => { if (v) varOrder.push(v); });
      body.forEach((r) => {
        const gn = String(r[0] == null ? '' : r[0]).trim();
        const g = touch(gn);
        let any = false;
        vars.forEach((v, i) => {
          const x = r[i + 1];
          if (v && isNum(x)) { push(g, v, +x); any = true; }
        });
        if (!any) skipped++;
      });
    }
    if (!varOrder.length) throw new Error('没认出变量列：宽表首行要有变量名，长表第 2 列要是变量名');
    if (groups.length < 1) throw new Error('没认出分组：第一列不能为空');

    let thinCnt = 0;
    groups.forEach((g) => {
      g.segs = varOrder.map((v) => {
        const s = stats(g.cells.get(v) || []);
        if (s && s.n === 1) thinCnt++;
        return s;
      });
      g.total = g.segs.reduce((a, s) => a + (s ? s.mean : 0), 0);
    });

    const nVars = varOrder.length;
    const nRep = groups.length ? Math.max.apply(null, groups.map((g) =>
      Math.max.apply(null, varOrder.map((v) => (g.cells.get(v) || []).length)))) : 0;
    return {
      layout: isLong ? 'long' : 'wide',
      vars: varOrder, groups, nGroups: groups.length, nVars,
      maxRep: nRep, skipped, thinCnt,
    };
  }

  /* ---------------- 坐标与刻度 ---------------- */
  function niceStep(span, target) {
    if (!(span > 0)) return 1;
    const raw = span / Math.max(1, target);
    const mag = Math.pow(10, Math.floor(Math.log(raw) / Math.LN10));
    const norm = raw / mag;
    const step = norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 2.5 ? 2.5 : norm <= 5 ? 5 : 10;
    return step * mag;
  }

  function render(data, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(360, +st.width || DEFAULT_STYLE.width);
    const H = Math.max(280, +st.height || DEFAULT_STYLE.height);
    const pal = PALETTES[st.palette] || PALETTES.original;
    const colorOf = (i) => (Array.isArray(st.colors) && st.colors[i]) || pal.colors[i % pal.colors.length];

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, sans-serif">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');
    if (!data || !data.groups || !data.groups.length) {
      out.push('<text x="' + W / 2 + '" y="' + H / 2 + '" font-size="14" fill="#999" text-anchor="middle">'
        + '没有可画的数据</text></svg>');
      return out.join('');
    }

    /* 变量顺序（可按首组均值重排） */
    let order = data.vars.map((v, i) => i);
    if (st.stackOrder === 'asc' || st.stackOrder === 'desc') {
      const base = data.groups[0].segs;
      order = order.slice().sort((a, b) => {
        const va = base[a] ? base[a].mean : 0;
        const vb = base[b] ? base[b].mean : 0;
        return st.stackOrder === 'asc' ? va - vb : vb - va;
      });
    }

    /* 绘图区 */
    let top = 18;
    if (st.titleText) top += +st.titleSize * 1.9;
    if (st.showLegend && st.legendPos === 'top') top += +st.legendSize * 1.8;
    const L = 66, R = 22, B = 58;
    const pw = W - L - R;
    const ph = H - top - B;
    const x0 = L, y0 = top + ph;

    /* Y 轴上限：累计最高 + 误差，再留 12% */
    let yMax = 0;
    data.groups.forEach((g) => {
      let acc = 0;
      order.forEach((vi) => {
        const s = g.segs[vi];
        if (!s) return;
        acc += s.mean;
        const e = errOf(s, st.errMode);
        if (acc + e > yMax) yMax = acc + e;
        if (acc > yMax) yMax = acc;
      });
    });
    yMax = yMax > 0 ? yMax * 1.12 : 1;
    if (isNum(st.yMax) && +st.yMax > 0 && +st.yMax >= yMax * 0.6) yMax = +st.yMax;
    let yMin = 0;
    if (isNum(st.yMin) && +st.yMin < 0) yMin = +st.yMin;
    const step = isNum(st.yTickStep) && +st.yTickStep > 0 ? +st.yTickStep : niceStep(yMax - yMin, 6);
    const yTop = Math.ceil(yMax / step) * step;
    const Y = (v) => y0 - ((v - yMin) / (yTop - yMin)) * ph;

    /* 横向网格与 Y 轴刻度 */
    for (let v = yMin; v <= yTop + 1e-9; v += step) {
      const yy = Y(v);
      if (st.showGrid) {
        out.push('<line x1="' + n2(x0) + '" y1="' + n2(yy) + '" x2="' + n2(x0 + pw) + '" y2="' + n2(yy)
          + '" stroke="' + st.gridColor + '" stroke-width="1"/>');
      }
      out.push('<line x1="' + n2(x0 - 5) + '" y1="' + n2(yy) + '" x2="' + n2(x0) + '" y2="' + n2(yy)
        + '" stroke="' + st.axisColor + '" stroke-width="1"/>');
      out.push('<text x="' + n2(x0 - 9) + '" y="' + n2(yy + 3.6) + '" font-size="' + st.axisSize
        + '" fill="' + st.axisColor + '" text-anchor="end">' + fmt(step < 1 ? v.toFixed(2) : v, 2) + '</text>');
    }
    /* 轴线：先记下来，等柱画完再压上去 —— 否则柱的白描边会把基线啃出一段段缺口 */
    const axisLines = [
      '<line x1="' + n2(x0) + '" y1="' + n2(top) + '" x2="' + n2(x0) + '" y2="' + n2(y0)
        + '" stroke="' + st.axisColor + '" stroke-width="1.2"/>',
      '<line x1="' + n2(x0) + '" y1="' + n2(y0) + '" x2="' + n2(x0 + pw) + '" y2="' + n2(y0)
        + '" stroke="' + st.axisColor + '" stroke-width="1.2"/>',
    ];
    if (st.yTitle) {
      out.push('<text x="' + n2(x0 - 46) + '" y="' + n2(top + ph / 2) + '" font-size="' + st.axisSize
        + '" fill="' + st.axisColor + '" text-anchor="middle" transform="rotate(-90 ' + n2(x0 - 46) + ' '
        + n2(top + ph / 2) + ')">' + esc(st.yTitle) + '</text>');
    }

    /* 柱 */
    const slot = pw / data.groups.length;
    const barW = Math.max(6, slot * Math.max(0.15, Math.min(0.95, +st.barWidth)));
    const capH = Math.max(3, +st.capWidth) / 2;

    /* x 轴标签是否要斜 */
    let rot = st.xLabelRotate;
    if (rot == null) {
      const widest = Math.max.apply(null, data.groups.map((g) => {
        const cjk = /[\u4e00-\u9fff]/.test(g.name);
        return g.name.length * st.axisSize * (cjk ? 1.0 : 0.56);
      }));
      rot = widest > slot * 0.92 ? 30 : 0;
    }

    /* 先铺满所有柱段，误差棒最后统一压在最上层（否则下段的棒会被上段盖掉） */
    const errs = [];
    data.groups.forEach((g, gi) => {
      const cx = x0 + slot * (gi + 0.5);
      let acc = 0;
      let sumVar = 0;
      let lastTop = 0;
      order.forEach((vi) => {
        const s = g.segs[vi];
        if (!s || s.mean <= 0) { return; }
        const yb = Y(acc);
        acc += s.mean;
        lastTop = acc;
        const yt = Y(acc);
        const h = Math.max(0.6, yb - yt);
        out.push('<rect x="' + n2(cx - barW / 2) + '" y="' + n2(yt) + '" width="' + n2(barW)
          + '" height="' + n2(h) + '" fill="' + colorOf(vi) + '" stroke="#FFFFFF" stroke-width="'
          + (+st.whiteEdge) + '"><title>' + esc(g.name) + ' · ' + esc(data.vars[vi]) + '：'
          + fmt(s.mean) + '（n=' + s.n + '）</title></rect>');
        if (st.showValue && h > 16) {
          out.push('<text x="' + n2(cx) + '" y="' + n2(yt + h / 2 + 3.4) + '" font-size="' + st.valueSize
            + '" fill="#FFFFFF" text-anchor="middle" font-weight="600">' + fmt(s.mean, 2) + '</text>');
        }
        const e = errOf(s, st.errMode);
        sumVar += e * e;
        if (st.errScope === 'segment' && e > 0) errs.push({ cx, base: acc, e });
      });
      /* 整根柱顶：各段误差按独立假说做方差相加 */
      if (st.errScope !== 'segment') {
        const e = Math.sqrt(sumVar);
        if (e > 0) errs.push({ cx, base: lastTop, e });
      }
      /* 组名 */
      const ly = y0 + st.axisSize + 6;
      if (rot) {
        out.push('<text x="' + n2(cx) + '" y="' + n2(ly) + '" font-size="' + st.axisSize + '" fill="' + st.axisColor
          + '" text-anchor="end" transform="rotate(-' + rot + ' ' + n2(cx) + ' ' + n2(ly) + ')">'
          + esc(g.name) + '</text>');
      } else {
        out.push('<text x="' + n2(cx) + '" y="' + n2(ly) + '" font-size="' + st.axisSize + '" fill="' + st.axisColor
          + '" text-anchor="middle">' + esc(g.name) + '</text>');
      }
    });

    /* 误差棒 */
    axisLines.forEach((l) => out.push(l));
    errs.forEach((it) => {
      const y2 = Y(it.base + it.e);
      const y1 = st.errUpperOnly ? Y(it.base) : Y(it.base - it.e);
      out.push('<line x1="' + n2(it.cx) + '" y1="' + n2(y1) + '" x2="' + n2(it.cx) + '" y2="' + n2(y2)
        + '" stroke="' + st.errColor + '" stroke-width="' + (+st.errLine) + '"/>');
      out.push('<line x1="' + n2(it.cx - capH) + '" y1="' + n2(y2) + '" x2="' + n2(it.cx + capH) + '" y2="' + n2(y2)
        + '" stroke="' + st.errColor + '" stroke-width="' + (+st.errLine) + '"/>');
      if (!st.errUpperOnly) {
        out.push('<line x1="' + n2(it.cx - capH) + '" y1="' + n2(y1) + '" x2="' + n2(it.cx + capH) + '" y2="' + n2(y1)
          + '" stroke="' + st.errColor + '" stroke-width="' + (+st.errLine) + '"/>');
      }
    });

    /* 图例 */
    if (st.showLegend && st.legendPos !== 'none') {
      const items = order.map((vi) => ({ name: data.vars[vi], c: colorOf(vi) }));
      const box = items.map((it) => it.name.length * st.legendSize * 0.62 + 20);
      const total = box.reduce((a, b) => a + b, 0) + (items.length - 1) * 14;
      let lx = st.legendPos === 'top' ? (x0 + pw / 2 - total / 2) : (x0 + pw - total);
      const ly = st.legendPos === 'top' ? (top - +st.legendSize * 1.5) : (top + 12);
      items.forEach((it, i) => {
        out.push('<rect x="' + n2(lx) + '" y="' + n2(ly - st.legendSize * 0.8) + '" width="' + st.legendSize
          + '" height="' + st.legendSize + '" fill="' + it.c + '"/>');
        out.push('<text x="' + n2(lx + st.legendSize + 5) + '" y="' + n2(ly) + '" font-size="' + st.legendSize
          + '" fill="#2B2F45">' + esc(it.name) + '</text>');
        lx += box[i] + 14;
      });
    }

    /* 标题 */
    if (st.titleText) {
      out.push('<text x="' + n2(W / 2) + '" y="' + n2(+st.titleSize + 6) + '" font-size="' + st.titleSize
        + '" fill="' + st.titleColor + '" text-anchor="middle" font-weight="600">' + esc(st.titleText) + '</text>');
    }

    out.push('</svg>');
    data.geo = { x0, y0, pw, ph, top, slot, barW, yTop, step, order, rot };
    return out.join('');
  }

  function toCsv(data) {
    const lines = ['group,variable,n,mean,sd,se,ci'];
    data.groups.forEach((g) => {
      data.vars.forEach((v, i) => {
        const s = g.segs[i];
        if (!s) return;
        lines.push([g.name, v, s.n, s.mean.toFixed(6),
          s.sd == null ? '' : s.sd.toFixed(6),
          s.se == null ? '' : s.se.toFixed(6),
          s.ci == null ? '' : s.ci.toFixed(6)].join(','));
      });
    });
    return lines.join('\n');
  }

  root.STE = { DEFAULT_STYLE, PALETTES, PALETTE_NAMES, parse, render, toCsv, stats, niceStep, t975 };
})(typeof window !== 'undefined' ? window : this);
