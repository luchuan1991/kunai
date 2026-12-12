/* 环形柱状图内核（circular / polar bar，Nature 案例）
 *
 * 形态（对齐平台卡片 / CNSknowall 复现案例）：
 *   · 7 个类别沿圆周等分，柱从**圆心**向外长（没有中心孔），长度 = 数值；
 *   · 柱色按一个连续变量映射到浅→深的红色梯度，右上角一根竖色标（9.00 / 5.00 / 1.00）；
 *   · 同心圈线在柱子外面是淡紫灰、压在柱子上那一段是白的（原图如此，很显眼）；
 *   · 12 点方向一根径向轴，刻度 0…最大值，数字写在轴左侧、带白描边；
 *   · 类别名在圆外，各带一小段引线。
 *
 * 口径（从截图采的）：
 *   柱色 6 档实测 #FBD2BC / #F9C2AE / #F6B3A0 / #F29483 / #EF8475 / #E8554A，
 *   不是 RGB 线性插值（中点 (241,147,131) 对得上，但 t≈0.37 处实测偏亮），所以按这 6 档分段线性。
 *   圈线与外框 #D5DAE4，轴线 #8A8F9E，柱间白线 1px。
 */
(function (root) {
  'use strict';

  const RAMP = ['#FBD2BC', '#F9C2AE', '#F6B3A0', '#F29483', '#EF8475', '#E8554A'];
  const PALETTES = {
    original: { name: '原图红（浅→深）', ramp: RAMP },
    blue: { name: '蓝（浅→深）', ramp: ['#D6E4F0', '#B7D2E8', '#8FB8D9', '#5F94C4', '#3A6FA8', '#1F4A7A'] },
    green: { name: '绿（浅→深）', ramp: ['#DDEBD3', '#C2DDB1', '#9FC98A', '#77B061', '#4E8F3F', '#2E6B26'] },
    purple: { name: '紫（浅→深）', ramp: ['#E6DDF0', '#D0C0E4', '#B49CD4', '#9375BE', '#70509F', '#4B2F79'] },
    viridis: { name: 'viridis', ramp: ['#FDE725', '#7AD151', '#22A884', '#2A788E', '#414487', '#440154'] },
  };
  const PALETTE_NAMES = Object.keys(PALETTES).reduce((o, k) => { o[k] = PALETTES[k].name; return o; }, {});

  const DEFAULT_STYLE = {
    palette: 'original',
    customRamp: [],
    colorBy: 'color',      /* color = 用 color 列；value = 用数值 */
    startDeg: 0,           /* 0 = 从 12 点起顺时针 */
    innerR: 0,             /* >0 时挖中心孔 */
    barWidth: 0.92,
    gapDeg: 0,
    strokeWidth: 1,
    grid: true,
    gridColor: '#D5DAE4',
    gridOnBar: '#FFFFFF',
    axis: true,
    axisColor: '#8A8F9E',
    axisSize: 11,
    catSize: 12,
    catColor: '#4A5262',
    catR: 1.09,
    legend: true,
    legendTitle: 'legend',
    legendSize: 11,
    legendW: 14,
    legendH: 120,
    titleText: '',
    titleSize: 16,
    titleColor: '#2B2F45',
    width: 820,
    height: 640,
  };

  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const isNum = (v) => v !== null && v !== '' && v !== undefined && isFinite(+v);
  const n2 = (v) => (Math.round(v * 100) / 100).toString();

  function hex2rgb(h) {
    let s = String(h || '').replace('#', '');
    if (s.length === 3) s = s[0] + s[0] + s[1] + s[1] + s[2] + s[2];
    const v = parseInt(s, 16);
    return [(v >> 16) & 255, (v >> 8) & 255, v & 255];
  }
  function rampAt(ramp, t) {
    const k = Math.max(0, Math.min(1, t)) * (ramp.length - 1);
    const i = Math.min(ramp.length - 2, Math.floor(k));
    const f = k - i;
    const a = hex2rgb(ramp[i]);
    const b = hex2rgb(ramp[i + 1]);
    const c = [0, 1, 2].map((j) => Math.round(a[j] + (b[j] - a[j]) * f));
    return '#' + c.map((x) => ('0' + x.toString(16)).slice(-2)).join('').toUpperCase();
  }

  /* 候选步长含 3：与平台那套 nice 刻度一致（见 polar_stack 卡的经验） */
  function niceStep(span, target) {
    if (!(span > 0)) return 1;
    const raw = span / Math.max(1, target);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const f = raw / mag;
    const cand = [1, 1.5, 2, 2.5, 3, 4, 5, 10];
    let pick = 10;
    for (let i = 0; i < cand.length; i++) { if (cand[i] >= f - 1e-9) { pick = cand[i]; break; } }
    return mag * pick;
  }
  function fmtNum(v, step) {
    let dec = 0;
    for (let d = 0; d <= 6; d++) {
      const k = step * Math.pow(10, d);
      if (Math.abs(k - Math.round(k)) < 1e-7) { dec = d; break; }
    }
    return v.toFixed(Math.min(dec, 3));
  }

  /* 宽表：name / 值 / color(可选) / group(可选) */
  function parse(obj) {
    let rows = Array.isArray(obj) ? obj : (obj && obj.rows) || [];
    rows = rows.map((r) => (Array.isArray(r) ? r.slice() : []));
    const empty = { cats: [], names: [], vmin: 0, vmax: 0, cmin: 0, cmax: 0, axisMax: 0, ticks: [], empty: true, skipped: 0 };
    if (!rows.length) return empty;

    const head = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    const low = head.map((h) => h.toLowerCase());
    const hasHead = low.some((h) => /^(name|名称|类别|item|label)$/.test(h))
      || low.some((h) => /^(col_high|value|值|数值|count)$/.test(h));
    const find = (re, dflt) => {
      for (let i = 0; i < low.length; i++) { if (re.test(low[i])) return i; }
      return dflt;
    };
    const iName = hasHead ? find(/^(name|名称|类别|item|label)$/, 0) : 0;
    const iVal = hasHead ? find(/^(col_high|value|值|数值|count)$/, 1) : 1;
    const iCol = hasHead ? find(/^(color|colour|颜色|色值)$/, 2) : 2;
    const iGrp = hasHead ? find(/^(group|分组|组别|class)$/, 3) : 3;
    const body = hasHead ? rows.slice(1) : rows;

    const cats = [];
    const index = new Map();
    let skipped = 0;
    let vmin = Infinity, vmax = -Infinity, cmin = Infinity, cmax = -Infinity;
    let hasColor = false;

    body.forEach((r) => {
      const nm = String(r[iName] == null ? '' : r[iName]).trim();
      const v = r[iVal];
      if (!nm || !isNum(v)) { skipped++; return; }
      const cv = isNum(r[iCol]) ? +r[iCol] : null;
      if (cv != null) hasColor = true;
      if (!index.has(nm)) { index.set(nm, { name: nm, rows: [] }); cats.push(index.get(nm)); }
      index.get(nm).rows.push({
        value: +v,
        colorVal: cv,
        group: String(r[iGrp] == null ? '' : r[iGrp]).trim(),
      });
      if (+v < vmin) vmin = +v;
      if (+v > vmax) vmax = +v;
      if (cv != null) {
        if (cv < cmin) cmin = cv;
        if (cv > cmax) cmax = cv;
      }
    });
    if (!cats.length) return empty;

    return {
      cats, names: cats.map((c) => c.name), vmin, vmax,
      cmin: hasColor ? cmin : vmin, cmax: hasColor ? cmax : vmax,
      hasColor, skipped, empty: false,
      groups: (function () {
        const g = [];
        cats.forEach((c) => c.rows.forEach((r) => { if (r.group && g.indexOf(r.group) < 0) g.push(r.group); }));
        return g;
      })(),
    };
  }

  function axisOf(data, st) {
    /* 不额外加余量：vmax=5 时步长要落在 1（0..5 六格），乘 1.02 会被顶到 1.5 → 0..6 */
    const step = +st.axisStep > 0 ? +st.axisStep : niceStep(Math.max(data.vmax, 1), 5);
    const axisMax = Math.ceil(Math.max(data.vmax, step) / step - 1e-9) * step;
    const ticks = [];
    for (let v = 0; v <= axisMax + step * 1e-6; v += step) ticks.push(+v.toFixed(10));
    return { step, axisMax, ticks };
  }

  function render(data, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(340, +st.width || 820);
    const H = Math.max(320, +st.height || 640);
    const pal = PALETTES[st.palette] || PALETTES.original;
    const ramp = (Array.isArray(st.customRamp) && st.customRamp.length >= 2) ? st.customRamp : pal.ramp;
    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, sans-serif">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');

    if (data.empty) {
      out.push('<text x="' + (W / 2) + '" y="' + (H / 2) + '" font-size="14" fill="#999999"'
        + ' text-anchor="middle">没有可画的数据（name / 值，另可带 color、group 两列）</text></svg>');
      return out.join('');
    }

    let top = 16;
    if (st.titleText) {
      out.push('<text x="' + (W / 2) + '" y="' + (top + st.titleSize) + '" font-size="' + st.titleSize
        + '" fill="' + st.titleColor + '" text-anchor="middle" font-weight="600">'
        + esc(st.titleText) + '</text>');
      top += st.titleSize * 1.9;
    }

    const ax = axisOf(data, st);
    data.axisMax = ax.axisMax; data.axisStep = ax.step; data.ticks = ax.ticks;

    const legW = st.legend ? Math.max(110, Math.round(st.legendW + st.legendSize * 5.2)) : 16;
    const pad = 16;
    const plotW = W - legW - pad * 2;
    const cx = pad + plotW / 2;
    const cy = top + (H - top - pad) / 2;
    const R = Math.min(plotW, H - top - pad) / 2 - st.catSize * 2.1;
    const rIn = R * Math.max(0, Math.min(0.6, +st.innerR || 0));
    const ry = (v) => rIn + (v / ax.axisMax) * (R - rIn);

    const a0 = +st.startDeg || 0;
    const pt = (deg, r) => {
      const t = (deg - 90) * Math.PI / 180;
      return [cx + r * Math.cos(t), cy + r * Math.sin(t)];
    };
    const wedge = (d0, d1, r0, r1) => {
      const big = (d1 - d0) > 180 ? 1 : 0;
      const p1 = pt(d0, r1);
      const p2 = pt(d1, r1);
      const p3 = pt(d1, r0);
      const p4 = pt(d0, r0);
      return 'M' + n2(p1[0]) + ' ' + n2(p1[1])
        + ' A' + n2(r1) + ' ' + n2(r1) + ' 0 ' + big + ' 1 ' + n2(p2[0]) + ' ' + n2(p2[1])
        + ' L' + n2(p3[0]) + ' ' + n2(p3[1])
        + ' A' + n2(r0) + ' ' + n2(r0) + ' 0 ' + big + ' 0 ' + n2(p4[0]) + ' ' + n2(p4[1]) + 'Z';
    };
    const cmin = data.cmin;
    const cmax = data.cmax;
    const tOf = (row) => {
      const v = (st.colorBy === 'value' || row.colorVal == null) ? row.value : row.colorVal;
      if (!(cmax > cmin)) return 0.65;
      return (v - cmin) / (cmax - cmin);
    };

    const N = data.cats.length;
    const slot = 360 / N;
    const gap = Math.max(0, +st.gapDeg || 0) / 2;

    /* ---- 淡紫圈线（先画在底，柱子会盖住） ---- */
    if (st.grid) {
      ax.ticks.forEach((v) => {
        if (v <= 0) return;
        out.push('<circle cx="' + n2(cx) + '" cy="' + n2(cy) + '" r="' + n2(ry(v)) + '" fill="none" stroke="'
          + st.gridColor + '" stroke-width="1"/>');
      });
    }

    /* ---- 柱 ---- */
    data.cats.forEach((c, i) => {
      const k = c.rows.length;
      const sw = (slot / k) * (+st.barWidth || 0.92);
      c.rows.forEach((row, j) => {
        const mid = a0 + i * slot + (j + 0.5) * (slot / k);
        const d0 = mid - sw / 2 + gap;
        const d1 = mid + sw / 2 - gap;
        if (d1 <= d0) return;
        const r1 = ry(row.value);
        out.push('<path d="' + wedge(d0, d1, rIn, Math.max(rIn + 0.4, r1)) + '" fill="'
          + rampAt(ramp, tOf(row)) + '" stroke="' + (st.gridOnBar || '#FFFFFF') + '" stroke-width="'
          + (+st.strokeWidth || 0) + '"><title>' + esc(c.name)
          + (row.group ? ' · ' + esc(row.group) : '') + '：' + row.value
          + (row.colorVal != null ? '（color ' + row.colorVal + '）' : '') + '</title></path>');
        /* 圈线压在柱子上那一段要画成白色（原图最显眼的细节） */
        if (st.grid && +st.strokeWidth > 0) {
          ax.ticks.forEach((v) => {
            if (v <= 0 || v >= row.value) return;
            const rr = ry(v);
            const h = 0.7;
            out.push('<path d="' + wedge(d0, d1, rr - h, rr + h) + '" fill="' + st.gridOnBar
              + '" stroke="none"/>');
          });
        }
      });
    });

    /* ---- 外框 ---- */
    out.push('<circle cx="' + n2(cx) + '" cy="' + n2(cy) + '" r="' + n2(R) + '" fill="none" stroke="'
      + st.gridColor + '" stroke-width="1"/>');

    /* ---- 径向轴（12 点方向） ---- */
    if (st.axis) {
      const p0 = pt(a0, rIn);
      const p1 = pt(a0, R);
      out.push('<line x1="' + n2(p0[0]) + '" y1="' + n2(p0[1]) + '" x2="' + n2(p1[0]) + '" y2="'
        + n2(p1[1]) + '" stroke="' + st.axisColor + '" stroke-width="1.3"/>');
      ax.ticks.forEach((v) => {
        const q = pt(a0, ry(v));
        out.push('<text x="' + n2(q[0] - 5) + '" y="' + n2(q[1] + st.axisSize * 0.34) + '" font-size="'
          + st.axisSize + '" fill="' + st.axisColor + '" text-anchor="end" stroke="#FFFFFF" stroke-width="2.8"'
          + ' stroke-linejoin="round" paint-order="stroke">' + fmtNum(v, ax.step) + '</text>');
      });
    }

    /* ---- 类别名 + 引线 ---- */
    data.cats.forEach((c, i) => {
      const mid = a0 + i * slot + slot / 2;
      const t1 = pt(mid, R * 1.02);
      const t2 = pt(mid, R * 1.055);
      out.push('<line x1="' + n2(t1[0]) + '" y1="' + n2(t1[1]) + '" x2="' + n2(t2[0]) + '" y2="'
        + n2(t2[1]) + '" stroke="' + st.gridColor + '" stroke-width="1"/>');
      const p = pt(mid, R * (+st.catR || 1.09));
      const right = Math.cos((mid - 90) * Math.PI / 180) >= 0;
      out.push('<text x="' + n2(p[0]) + '" y="' + n2(p[1]) + '" font-size="' + st.catSize
        + '" fill="' + st.catColor + '" text-anchor="' + (right ? 'start' : 'end')
        + '" dominant-baseline="middle">' + esc(c.name) + '</text>');
    });

    /* ---- 连续色标 ---- */
    if (st.legend) {
      const gid = 'cba_grad';
      const lx = W - legW - pad + 8;
      const ly = top + 12;
      const lw = +st.legendW || 14;
      const lh = Math.min(+st.legendH || 120, H - top - 60);
      out.push('<defs><linearGradient id="' + gid + '" x1="0" y1="0" x2="0" y2="1">'
        + ramp.map((c, i) => '<stop offset="' + (i / (ramp.length - 1)).toFixed(3)
          + '" stop-color="' + c + '"/>').join('')
        + '</linearGradient></defs>');
      out.push('<text x="' + n2(lx) + '" y="' + n2(ly) + '" font-size="' + (st.legendSize + 2)
        + '" font-weight="600" fill="#222222">' + esc(st.legendTitle) + '</text>');
      const gy = ly + 10;
      out.push('<rect x="' + n2(lx) + '" y="' + n2(gy) + '" width="' + lw + '" height="' + lh
        + '" fill="url(#' + gid + ')" stroke="none"/>');
      const vals = [cmax, (cmax + cmin) / 2, cmin];
      vals.forEach((v, i) => {
        const yy = gy + (lh * i) / 2;
        out.push('<text x="' + n2(lx + lw + 8) + '" y="' + n2(yy + st.legendSize * 0.34)
          + '" font-size="' + st.legendSize + '" fill="#333333">' + v.toFixed(2) + '</text>');
      });
    }

    out.push('</svg>');
    data.rOuter = R;
    return out.join('');
  }

  function toCsv(data) {
    const lines = ['name,value,color,group'];
    data.cats.forEach((c) => c.rows.forEach((r) => {
      lines.push([c.name, r.value, r.colorVal == null ? '' : r.colorVal, r.group].join(','));
    }));
    return lines.join('\n');
  }

  root.CBA = { DEFAULT_STYLE, PALETTES, PALETTE_NAMES, RAMP, parse, render, toCsv, rampAt, niceStep, axisOf };
})(typeof window !== 'undefined' ? window : this);
