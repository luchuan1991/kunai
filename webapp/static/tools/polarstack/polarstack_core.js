/* 极坐标分组堆叠柱状图内核（polar grouped stacked bar）
 *
 * 形态（对齐平台卡片 / CNSknowall 复现案例）：
 *   · 一圈 N 个类别，从**正下方**起**顺时针**排，每格 360/N 度；
 *   · 每格一根**堆叠柱**：从中心孔边缘（y=0）往上叠，样本按列顺序由内到外；
 *   · 外侧一条**分组色带**（= 原脚本里 y=120 的那层 geom_tile），一个类别一格，颜色按分组；
 *   · 一圈**虚线同心网格**（y 轴刻度）+ 一根径向主轴（在起始角上），刻度 0、300、600…
 *   · 类别名写在环外，水平；两组图例（分组 / 样本）在右侧。
 *
 * 口径（从截图逐像素量的，不是套模板）：
 *   拟合外圆 —— 圆心 (516.6,478.1)、外径 128.6、色带厚 12（Ri/Ro≈0.906）；
 *   柱区从孔边 0.26Ro 到 0.85Ro，类别名在 1.10Ro；
 *   轴顶 2100、步长 300 由「最大值 1844 × 1.1 → 对 300 取整」得到，
 *   与截图上的 0/300/…/2100 逐格吻合（候选步长集合里必须有 3，只有 1/2/5/10 会算成 2000/500）。
 *   分组色实测 A #05678C、B #8C4A04、C #08298E、D #00B4AE；
 *   样本色 sample1 #3B4E9B、sample2 #E40000、sample3 #008C44、sample4 #6E0D7D、sample5 #008288、sample6 #AA1538。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    original: {
      name: '原图配色',
      samples: ['#3B4E9B', '#E40000', '#008C44', '#6E0D7D', '#008288', '#AA1538',
        '#E8A33D', '#2F7FBF', '#8C6D31', '#B15928'],
      groups: ['#05678C', '#8C4A04', '#08298E', '#00B4AE', '#7A4E8C', '#4D7C0F', '#B03A2E', '#546E7A'],
    },
    tab10: {
      name: '分类十色',
      samples: ['#1F77B4', '#FF7F0E', '#2CA02C', '#D62728', '#9467BD',
        '#8C564B', '#E377C2', '#7F7F7F', '#BCBD22', '#17BECF'],
      groups: ['#1F77B4', '#FF7F0E', '#2CA02C', '#D62728', '#9467BD', '#8C564B', '#E377C2', '#7F7F7F'],
    },
    muted: {
      name: '柔和配色',
      samples: ['#3B4E9B', '#C0392B', '#1E8449', '#6C3483', '#117A8B', '#922B21',
        '#B7950B', '#2874A6', '#7E5109', '#873600'],
      groups: ['#1B6E7A', '#8A5A2B', '#22307A', '#2FA8A0', '#6B4C7A', '#4F6D28', '#8E3B2E', '#4A5A63'],
    },
  };
  const PALETTE_NAMES = Object.keys(PALETTES).reduce((o, k) => { o[k] = PALETTES[k].name; return o; }, {});

  const DEFAULT_STYLE = {
    palette: 'original',
    sampleColors: [],
    groupColors: [],
    startDeg: 180,         /* 起始角：180 = 正下方，顺时针 */
    holeR: 0.26,
    barOuter: 0.906,       /* 柱区外沿 = 环带内径：轴上 0..axisMax 正好铺满这一段 */
    ringInner: 0.906,
    ringOuter: 1.0,
    barWidth: 0.9,         /* 柱宽占格子的比例（原脚本 width=0.9） */
    ringWidth: 1.0,
    gapDeg: 0,             /* 额外留白（度） */
    axisStep: 0,           /* 0 = 自动 */
    axisMaxPad: 1.1,
    grid: true,
    gridColor: '#DDDDDD',
    gridDash: '3 3',
    axis: true,
    axisColor: '#333333',
    axisSize: 11,
    axisLabelMode: 'flat',  /* flat = 横向贴轴（默认，读得清）；tangent = 沿轴转（平台原样） */
    tickLen: 5,
    catSize: 12,
    catColor: '#222222',
    catR: 1.06,
    catRotate: false,      /* 类别名默认水平（截图如此） */
    legend: true,
    legendSize: 11,
    legendTitleSize: 12,
    titleText: '',
    titleSize: 16,
    titleColor: '#2B2F45',
    width: 860,
    height: 720,
  };

  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const isNum = (v) => v !== null && v !== '' && v !== undefined && isFinite(+v);
  const n2 = (v) => (Math.round(v * 100) / 100).toString();

  /* 候选步长里必须有 3：1844 → 2100/300 这条线只有它能算对 */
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
    let s = v.toFixed(dec);
    if (s.indexOf('.') >= 0) s = s.replace(/0+$/, '').replace(/\.$/, '');
    /* 千分位：截图里写的是 1,200 / 2,100 */
    const neg = s.charAt(0) === '-';
    if (neg) s = s.slice(1);
    const parts = s.split('.');
    parts[0] = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, ',');
    return (neg ? '-' : '') + parts.join('.');
  }

  /* 宽表：第 1 列类别、第 2 列分组、其余每列一个样本 */
  function parse(obj) {
    let rows = Array.isArray(obj) ? obj : (obj && obj.rows) || [];
    rows = rows.map((r) => (Array.isArray(r) ? r.slice() : []));
    const empty = { cats: [], samples: [], groups: [], maxTotal: 0, axisMax: 0, ticks: [], empty: true, skipped: 0 };
    if (!rows.length) return empty;

    const head = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    const headLower = head.map((h) => h.toLowerCase());
    const looksHead = headLower.some((h) => /^(sample|name|order|order?name|类别|名称|分组|group|class|classname)$/.test(h))
      || head.slice(2).some((h) => h !== '' && !isNum(h) && !/^sample\d*$/i.test(h) === false);
    const nCol = Math.max.apply(null, rows.map((r) => Math.max(r.length, 0)));
    const samples = [];
    for (let j = 2; j < nCol; j++) samples.push(looksHead ? (head[j] || ('sample' + (j - 1))) : ('sample' + (j - 1)));
    const body = looksHead ? rows.slice(1) : rows;

    const cats = [];
    let skipped = 0;
    body.forEach((r) => {
      const nm = String(r[0] == null ? '' : r[0]).trim();
      const grp = String(r[1] == null ? '' : r[1]).trim();
      if (!nm) { skipped++; return; }
      const vals = [];
      let sum = 0;
      for (let j = 2; j < nCol; j++) {
        const v = isNum(r[j]) && +r[j] > 0 ? +r[j] : 0;
        vals.push(v); sum += v;
      }
      if (!(sum > 0)) { skipped++; return; }
      cats.push({ name: nm, group: grp || '未分组', vals, sum });
    });
    if (!cats.length) return empty;

    const groups = [];
    cats.forEach((c) => { if (groups.indexOf(c.group) < 0) groups.push(c.group); });
    const maxTotal = Math.max.apply(null, cats.map((c) => c.sum));
    return { cats, samples, groups, maxTotal, empty: false, skipped };
  }

  function axisOf(data, st) {
    const step = +st.axisStep > 0 ? +st.axisStep : niceStep(data.maxTotal * (+st.axisMaxPad || 1.1), 7);
    const axisMax = Math.ceil((data.maxTotal * (+st.axisMaxPad || 1.1)) / step - 1e-9) * step;
    const ticks = [];
    for (let v = 0; v <= axisMax + step * 1e-6; v += step) ticks.push(+v.toFixed(10));
    return { step, axisMax, ticks };
  }

  function render(data, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(360, +st.width || 860);
    const H = Math.max(320, +st.height || 720);
    const pal = PALETTES[st.palette] || PALETTES.original;
    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, sans-serif">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');

    if (data.empty) {
      out.push('<text x="' + (W / 2) + '" y="' + (H / 2) + '" font-size="14" fill="#999999"'
        + ' text-anchor="middle">没有可画的数据（第 1 列类别、第 2 列分组、其余每列一个样本）</text></svg>');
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

    /* 右侧两列图例占位 */
    const hasLegend = st.legend;
    const legW = hasLegend ? Math.max(104, Math.round(st.legendSize * 8.4)) : 12;
    const pad = 18;
    const plotW = W - legW - pad * 2;
    const cx = pad + plotW / 2;
    const cy = top + (H - top - pad) / 2;
    const R = Math.min(plotW, H - top - pad) / 2 - (st.catSize * 2.2);
    const rHole = R * +st.holeR;
    const rBar = R * +st.barOuter;
    const rRing0 = R * +st.ringInner;
    const rRing1 = R * +st.ringOuter;

    /* 角度：startDeg 起，顺时针（与截图一致：从正下方开始，A→B→C→D 顺时针） */
    const a0 = +st.startDeg || 0;
    const pt = (deg, r) => {
      const t = (deg - 90) * Math.PI / 180;
      return [cx + r * Math.cos(t), cy + r * Math.sin(t)];
    };
    const annPath = (d0, d1, r0, r1) => {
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
    const ry = (v) => rHole + (v / ax.axisMax) * (rBar - rHole);

    const n = data.cats.length;
    const slot = 360 / n;
    const half = slot * (+st.barWidth || 0.9) / 2;
    const gap = Math.max(0, +st.gapDeg || 0) / 2;

    /* ---- 虚线同心网格 ---- */
    if (st.grid) {
      ax.ticks.forEach((v) => {
        if (v <= 0) return;
        out.push('<circle cx="' + n2(cx) + '" cy="' + n2(cy) + '" r="' + n2(ry(v)) + '" fill="none" stroke="'
          + st.gridColor + '" stroke-width="1" stroke-dasharray="' + st.gridDash + '"/>');
      });
    }

    /* ---- 堆叠柱 ---- */
    const cSamp = (Array.isArray(st.sampleColors) && st.sampleColors.length) ? st.sampleColors : pal.samples;
    data.cats.forEach((c, i) => {
      const mid = a0 + i * slot + slot / 2;
      const d0 = mid - half + gap;
      const d1 = mid + half - gap;
      if (d1 <= d0) return;
      let acc = 0;
      c.vals.forEach((v, j) => {
        if (!(v > 0)) return;
        const r0 = ry(acc);
        const r1 = ry(acc + v);
        acc += v;
        const color = cSamp[j % cSamp.length];
        out.push('<path d="' + annPath(d0, d1, r0, r1) + '" fill="' + color + '" stroke="#FFFFFF" stroke-width="0.6">'
          + '<title>' + esc(c.name) + ' · ' + esc(data.samples[j]) + '：' + v + '</title></path>');
      });
    });

    /* ---- 分组色带 ---- */
    const cGrp = (Array.isArray(st.groupColors) && st.groupColors.length) ? st.groupColors : pal.groups;
    data.cats.forEach((c, i) => {
      const mid = a0 + i * slot + slot / 2;
      const w = slot * (+st.ringWidth || 1) / 2;
      const gi = data.groups.indexOf(c.group);
      out.push('<path d="' + annPath(mid - w - gap, mid + w + gap, rRing0, rRing1) + '" fill="'
        + cGrp[gi % cGrp.length] + '" stroke="#FFFFFF" stroke-width="0.8"><title>'
        + esc(c.name) + ' · ' + esc(c.group) + '</title></path>');
    });

    /* ---- 起始角上的径向主轴 ---- */
    if (st.axis) {
      const p0 = pt(a0, rHole);
      const p1 = pt(a0, rRing0);
      out.push('<line x1="' + n2(p0[0]) + '" y1="' + n2(p0[1]) + '" x2="' + n2(p1[0]) + '" y2="'
        + n2(p1[1]) + '" stroke="' + st.axisColor + '" stroke-width="1.3"/>');
      ax.ticks.forEach((v) => {
        const r = ry(v);
        const q1 = pt(a0, r);
        const q2 = pt(a0 - 1.6, r);
        out.push('<line x1="' + n2(q1[0]) + '" y1="' + n2(q1[1]) + '" x2="' + n2(q2[0]) + '" y2="'
          + n2(q2[1]) + '" stroke="' + st.axisColor + '" stroke-width="1.1"/>');
        const q3 = pt(a0, r);
        const th = (a0 - 90) * Math.PI / 180;
        const nx = Math.sin(th);
        const ny = -Math.cos(th);
        if (st.axisLabelMode === 'tangent') {
          /* 沿轴排（平台原样）：字随轴转向，刻度密时会互相压住 */
          let rot = a0 - 90;
          if (rot > 90) rot -= 180;
          if (rot < -90) rot += 180;
          out.push('<text x="' + n2(q3[0] - nx * 4) + '" y="' + n2(q3[1] - ny * 4) + '" font-size="'
            + st.axisSize + '" fill="' + st.axisColor + '" text-anchor="end" dominant-baseline="middle"'
            + ' stroke="#FFFFFF" stroke-width="2.6" stroke-linejoin="round" paint-order="stroke"'
            + ' transform="rotate(' + n2(rot) + ' ' + n2(q3[0] - nx * 4) + ' ' + n2(q3[1] - ny * 4) + ')">'
            + fmtNum(v, ax.step) + '</text>');
        } else {
          /* 横向排（默认）：贴轴左侧右对齐，八个刻度也不打架 */
          const off = st.axisSize * 0.5 + 3;
          out.push('<text x="' + n2(q3[0] - nx * off) + '" y="' + n2(q3[1] - ny * off) + '" font-size="'
            + st.axisSize + '" fill="' + st.axisColor + '" text-anchor="end" dominant-baseline="middle"'
            + ' stroke="#FFFFFF" stroke-width="2.6" stroke-linejoin="round" paint-order="stroke">'
            + fmtNum(v, ax.step) + '</text>');
        }
      });
    }

    /* ---- 类别名 ---- */
    data.cats.forEach((c, i) => {
      const mid = a0 + i * slot + slot / 2;
      const p = pt(mid, R * (+st.catR || 1.1));
      const right = Math.cos((mid - 90) * Math.PI / 180) >= 0;
      const anchor = right ? 'start' : 'end';
      let rot = 0;
      if (st.catRotate) {
        rot = mid;
        if (rot > 90 && rot < 270) rot -= 180;
      }
      const tf = rot ? ' transform="rotate(' + n2(rot) + ' ' + n2(p[0]) + ' ' + n2(p[1]) + ')"' : '';
      out.push('<text x="' + n2(p[0]) + '" y="' + n2(p[1]) + '" font-size="' + st.catSize
        + '" fill="' + st.catColor + '" text-anchor="' + anchor + '" dominant-baseline="middle"' + tf + '>'
        + esc(c.name) + '</text>');
    });

    /* ---- 图例：分组 / 样本 两列文字块 ---- */
    if (hasLegend) {
      const lx = W - legW - pad + 4;
      let ly = cy - Math.min(200, (data.groups.length + data.samples.length) * st.legendSize * 1.9) / 2;
      const key = (color, label, y) => {
        out.push('<rect x="' + n2(lx) + '" y="' + n2(y - st.legendSize * 0.8) + '" width="' + n2(st.legendSize)
          + '" height="' + n2(st.legendSize) + '" fill="' + color + '"/>');
        out.push('<text x="' + n2(lx + st.legendSize + 6) + '" y="' + n2(y) + '" font-size="' + st.legendSize
          + '" fill="#222222">' + esc(label) + '</text>');
      };
      out.push('<text x="' + n2(lx) + '" y="' + n2(ly) + '" font-size="' + st.legendTitleSize
        + '" font-weight="600" fill="#111111">group</text>');
      ly += st.legendSize * 1.7;
      data.groups.forEach((g, gi) => { key(cGrp[gi % cGrp.length], g, ly); ly += st.legendSize * 1.55; });
      ly += st.legendSize * 0.9;
      out.push('<text x="' + n2(lx) + '" y="' + n2(ly) + '" font-size="' + st.legendTitleSize
        + '" font-weight="600" fill="#111111">sample</text>');
      ly += st.legendSize * 1.7;
      data.samples.forEach((s, j) => { key(cSamp[j % cSamp.length], s, ly); ly += st.legendSize * 1.55; });
    }

    /* ---- 中心孔 ---- */
    out.push('<circle cx="' + n2(cx) + '" cy="' + n2(cy) + '" r="' + n2(rHole) + '" fill="#FFFFFF"/>');

    out.push('</svg>');
    data.rOuter = R;
    return out.join('');
  }

  function toCsv(data) {
    const lines = [['类别', '分组'].concat(data.samples).join(',')];
    data.cats.forEach((c) => lines.push([c.name, c.group].concat(c.vals).join(',')));
    return lines.join('\n');
  }

  root.PGS = { DEFAULT_STYLE, PALETTES, PALETTE_NAMES, parse, render, toCsv, niceStep, axisOf };
})(typeof window !== 'undefined' ? window : this);
