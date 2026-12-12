/* 多组相关性矩阵饼图内核
 *
 * 主表（长表）：标签1 / 标签2 / 类别 / 数量 —— 每个 (标签1,标签2) 是一张饼，
 *              类别是饼里的扇形（Positive / Negative / Non-significant），数量是扇区计数。
 * 分组表：标签 / 分组 —— 给行列标签上色带，同组连续排在一起。
 *
 * 布局：行按分组顺序从上到下、列按同一顺序**反过来**从左到右，
 *       于是对角线从右上拉到左下（左上角那张饼有 n 个格子，最下面一行只剩 1 个），
 *       每行都从第 1 列起画，行标签才对得齐。
 */
(function (root) {
  'use strict';

  /* 相关性三分类的默认配色（按名字识别，认不出就按出现顺序用 PAL） */
  const CLASS_COLORS = { pos: '#e8272b', neg: '#1f4fd8', ns: '#c9c9c9' };
  const PAL = ['#e8272b', '#1f4fd8', '#c9c9c9', '#4caf50', '#ff9800', '#9c27b0'];
  const GROUP_PAL = ['#8c7bd6', '#f5822b', '#7ec17e', '#f2e34c', '#f2a3c0', '#f47b6a',
    '#9aa7d8', '#4bbfae', '#c9a227', '#7a8a99', '#b06ab3', '#3f9e6e'];

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function cjk(ch) { return /[\u3400-\u9FFF]/.test(ch); }
  function textW(s, size) {
    let w = 0;
    for (const ch of String(s)) {
      if (cjk(ch)) w += size;
      else if (/[A-Z]/.test(ch)) w += size * 0.68;
      else if (/[a-z]/.test(ch)) w += size * 0.52;
      else if (/[0-9]/.test(ch)) w += size * 0.56;
      else w += size * 0.32;
    }
    return w;
  }
  function fam(f) {
    if (!f || f === 'Arial') return '"Arial", "Helvetica Neue", "Microsoft YaHei", sans-serif';
    if (f === 'Times') return '"Times New Roman", "Songti SC", "SimSun", serif';
    if (f === 'Georgia') return 'Georgia, "Songti SC", serif';
    return '"' + f + '", "Arial", "Microsoft YaHei", sans-serif';
  }
  function T(x, y, s, o) {
    o = o || {};
    const ang = o.rotate ? ' transform="rotate(' + o.rotate + ' ' + (+x).toFixed(1) + ' ' + (+y).toFixed(1) + ')"' : '';
    return '<text x="' + (+x).toFixed(1) + '" y="' + (+y).toFixed(1) + '"'
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 10) + '"'
      + ' fill="' + esc(o.fill || '#26303f') + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + (o.opacity != null ? ' opacity="' + o.opacity + '"' : '')
      + ang + '>' + esc(s) + '</text>';
  }
  function isNum(v) { return v !== '' && v != null && isFinite(Number(v)); }
  function fmt(v) {
    if (!isFinite(v)) return '0';
    return Math.abs(v - Math.round(v)) < 1e-9 ? String(Math.round(v)) : v.toFixed(2);
  }

  /* ---------------- 解析 ---------------- */
  function parseTable(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (t.length < 4) throw new Error('至少 4 行：表头 + 三行以上的数据');
    const cell = (r, j) => String((r && r[j]) == null ? '' : r[j]).trim();
    const nCol = Math.max.apply(null, t.map((r) => r.length));
    if (nCol < 4) throw new Error('需要 4 列：标签1 / 标签2 / 类别 / 数量');

    /* 表头判定：第一行最后一列不是数字、第二行是数字 */
    let body = t, head = null;
    if (!isNum(cell(t[0], 3)) && isNum(cell(t[1], 3))) {
      head = t[0].map((c) => String(c == null ? '' : c).trim());
      body = t.slice(1);
    }
    if (!body.length) throw new Error('表里没有数据行');

    const a = [], b = [], cls = [], val = [];
    let bad = 0;
    for (const r of body) {
      const a1 = cell(r, 0), b1 = cell(r, 1), c1 = cell(r, 2), v1 = cell(r, 3);
      if (!a1 && !b1) continue;
      const v = v1 === '' ? 0 : Number(v1);
      if (!isFinite(v)) { bad++; continue; }
      a.push(a1); b.push(b1); cls.push(c1 || 'count'); val.push(v);
    }
    if (!a.length) throw new Error('没有有效记录：第四列必须是数字');

    /* 类别顺序 = 首次出现顺序 */
    const classes = [];
    cls.forEach((c) => { if (classes.indexOf(c) < 0) classes.push(c); });
    /* 标签顺序 = 首次出现顺序（标签2 通常先于标签1，用「先见到就先排」） */
    const labels = [];
    for (let i = 0; i < a.length; i++) {
      if (labels.indexOf(b[i]) < 0) labels.push(b[i]);
      if (labels.indexOf(a[i]) < 0) labels.push(a[i]);
    }

    const cells = new Map();
    for (let i = 0; i < a.length; i++) {
      const key = a[i] + '\u0001' + b[i];
      let rec = cells.get(key);
      if (!rec) { rec = {}; cells.set(key, rec); }
      rec[cls[i]] = (rec[cls[i]] || 0) + val[i];
    }
    return {
      labels: labels, classes: classes, cells: cells,
      head: head, badRows: bad, rows: a.length,
    };
  }

  function parseGroups(rows, labels) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (t.length < 2) throw new Error('分组表至少两行（表头 + 1 条）');
    const cell = (r, j) => String((r && r[j]) == null ? '' : r[j]).trim();
    const map = {};
    let start = 0;
    if (!(labels || []).some((l) => cell(t[0], 0) === l)) start = 1;   /* 第一行不是标签名就当表头 */
    const list = [];
    for (let i = start; i < t.length; i++) {
      const name = cell(t[i], 0);
      if (!name) continue;
      const g = cell(t[i], 1) || '未分组';
      map[name] = g;
      if (list.indexOf(g) < 0) list.push(g);
    }
    const missing = (labels || []).filter((l) => !(l in map));
    return { map: map, list: list, missing: missing };
  }

  /* ---------------- 组织数据 ---------------- */
  function compute(t, g, opt) {
    opt = opt || {};
    const missing = g.missing || [];
    if (missing.length) {
      throw new Error('分组表缺 ' + missing.length + ' 个标签：' + missing.slice(0, 3).join('、')
        + (missing.length > 3 ? '…' : '') + '。主表里出现的每个标签都要在分组表里有一行');
    }
    /* 显示顺序：按分组排（组按首次出现顺序），组内保持原顺；也可强制按表格顺序 */
    let labels = t.labels.slice();
    if (opt.sort !== 'table') {
      const order = g.list.slice();
      const idx = (l) => {
        const k = order.indexOf(g.map[l]);
        return k < 0 ? order.length : k;
      };
      labels = labels.map((l, i) => ({ l: l, i: i }))
        .sort((p, q) => (idx(p.l) - idx(q.l)) || (p.i - q.i))
        .map((o) => o.l);
    }
    const n = labels.length;

    /* 类别配色 */
    const classColor = {};
    const colorByName = (c) => {
      const s = String(c).toLowerCase();
      if (/pos/.test(s)) return CLASS_COLORS.pos;
      if (/neg/.test(s)) return CLASS_COLORS.neg;
      if (/non|ns|insig|not/.test(s)) return CLASS_COLORS.ns;
      return null;
    };
    t.classes.forEach((c, i) => {
      classColor[c] = (opt.classColors && opt.classColors[c]) || colorByName(c) || PAL[i % PAL.length];
    });
    /* 类别画序：识别出的三类优先（正 → 负 → 不显著），其余按原顺序垫后 */
    const classOrder = t.classes.slice().sort((p, q) => {
      const rank = (c) => {
        const s = String(c).toLowerCase();
        if (/pos/.test(s)) return 0;
        if (/neg/.test(s)) return 1;
        if (/non|ns|insig|not/.test(s)) return 2;
        return 3;
      };
      return rank(p) - rank(q);
    });

    const groupColor = {};
    g.list.forEach((name, i) => {
      groupColor[name] = (opt.groupColors && opt.groupColors[name]) || GROUP_PAL[i % GROUP_PAL.length];
    });

    /* 每张饼：按类别取数 */
    const pies = new Array(n * n);
    let maxTotal = 0, nNonEmpty = 0;
    for (let r = 0; r < n; r++) {
      for (let c = 0; c < n; c++) {
        /* 行 r 从标签 r 起；列 c 从右往左数 → 列 c 对应标签 n-1-c */
        const rowLab = labels[r];
        const colLab = labels[n - 1 - c];
        if (c > n - 1 - r) continue;      /* 只画对角线右上那一半 */
        const rec = t.cells.get(rowLab + '\u0001' + colLab) || t.cells.get(colLab + '\u0001' + rowLab) || null;
        let total = 0;
        const parts = [];
        if (rec) {
          classOrder.forEach((k) => {
            const v = rec[k] || 0;
            if (v > 0) parts.push({ k: k, v: v });
            total += v;
          });
        }
        pies[r * n + c] = { r: r, c: c, row: rowLab, col: colLab, total: total, parts: parts, diag: rowLab === colLab };
        if (total > 0) nNonEmpty++;
        maxTotal = Math.max(maxTotal, total);
      }
    }

    return {
      labels: labels, n: n, pies: pies, classes: classOrder, classColor: classColor,
      groupOf: (l) => g.map[l], groups: g.list, groupColor: groupColor,
      maxTotal: maxTotal, nNonEmpty: nNonEmpty,
    };
  }

  /* ---------------- 出图 ---------------- */
  function fig(res, st) {
    st = st || {};
    const W = Math.max(360, Math.round(+st.width || 860));
    const H = Math.max(300, Math.round(+st.height || 720));
    const font = st.font || 'Arial';
    const n = res.n;
    const titleSize = +st.titleSize || 15;
    const subSize = +st.subSize || 10.5;
    const rowSize = +st.rowSize || 6.6;
    const colSize = +st.colSize || 6.6;
    const legSize = +st.legSize || 8;
    const barH = Math.max(0, st.barH == null ? 11 : +st.barH);
    const pieFill = Math.max(0.3, Math.min(1, st.pieScale == null ? 0.92 : +st.pieScale));
    const showGroups = st.showGroups !== false;
    const showRowLab = st.showRowLab !== false;
    const colRot = st.colRot == null ? -90 : +st.colRot;
    const padR = 14, padB = 12;

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="' + esc(st.bg || '#ffffff') + '"/>');

    /* 标题 */
    let topY = 12;
    if (st.title) {
      out.push(T(W / 2, topY + titleSize * 0.92, st.title, {
        size: titleSize, font: font, fill: st.titleColor || '#1c2230',
        anchor: 'middle', weight: st.titleBold === false ? '' : '700',
      }));
      topY += titleSize + 9;
    }
    if (st.subtitle) {
      out.push(T(W / 2, topY + subSize * 0.9, st.subtitle, {
        size: subSize, font: font, fill: st.subColor || '#6b7484', anchor: 'middle',
      }));
      topY += subSize + 7;
    }
    topY += 6;

    /* 标签区尺寸 */
    let maxRowW = 0, maxColW = 0;
    res.labels.forEach((l) => {
      maxRowW = Math.max(maxRowW, textW(l, rowSize));
      maxColW = Math.max(maxColW, textW(l, colSize));
    });
    /* 斜排（-45）时标签会向左上方伸出，左边要再让出半个字宽，免得压到行标签 */
    const diagPad = (Math.abs(colRot) !== 90 && Math.abs(colRot) > 1) ? maxColW * 0.5 : 0;
    const leftW = showRowLab ? Math.min(W * 0.34, maxRowW + 10 + diagPad) : 6 + diagPad;
    const topLabelH = Math.min(H * 0.24, maxColW * (Math.abs(colRot) === 90 ? 1 : 0.72));
    const topH = topY + topLabelH + (showGroups ? barH + 4 : 4);

    /* 格距 */
    const availW = W - leftW - (showGroups ? barH + 4 : 6) - padR;
    const availH = H - topH - padB;
    let cell = Math.min(availW / n, availH / n);
    cell = Math.max(3, Math.min(52, cell));
    const gridW = cell * n, gridH = cell * n;
    const gx = leftW + (showGroups ? barH + 4 : 4);
    const gy = topH;
    const cx0 = gx + Math.max(0, (availW - gridW) / 2);   /* 高度受限时格子在右边留白，居中放 */
    const cy0 = gy;

    /* 顶部：分组色条（列顺序与标签顺序相反） */
    if (showGroups) {
      const barY = cy0 - barH - 3;
      let c = 0;
      while (c < n) {
        const gname = res.groupOf(res.labels[n - 1 - c]);
        let c2 = c + 1;
        while (c2 < n && res.groupOf(res.labels[n - 1 - c2]) === gname) c2++;
        out.push('<rect x="' + (cx0 + c * cell).toFixed(1) + '" y="' + barY.toFixed(1)
          + '" width="' + ((c2 - c) * cell).toFixed(1) + '" height="' + barH
          + '" fill="' + esc(res.groupColor[gname]) + '"/>');
        c = c2;
      }
      /* 左侧：竖向分组色条（行顺序为标签顺序） */
      const barX = cx0 - barH - 3;
      let r = 0;
      while (r < n) {
        const gname = res.groupOf(res.labels[r]);
        let r2 = r + 1;
        while (r2 < n && res.groupOf(res.labels[r2]) === gname) r2++;
        out.push('<rect x="' + barX.toFixed(1) + '" y="' + (cy0 + r * cell).toFixed(1)
          + '" width="' + barH + '" height="' + ((r2 - r) * cell).toFixed(1)
          + '" fill="' + esc(res.groupColor[gname]) + '"/>');
        r = r2;
      }
    }

    /* 列标签（默认竖排，底端贴着色条） */
    if (st.showColLab !== false) {
      const ty = cy0 - (showGroups ? barH + 5 : 4);
      for (let c = 0; c < n; c++) {
        const lab = res.labels[n - 1 - c];
        const x = cx0 + (c + 0.5) * cell;
        if (Math.abs(colRot) === 90) {
          out.push(T(x, ty, lab, {
            size: colSize, font: font, fill: st.labelColor || '#26303f',
            anchor: 'start', rotate: -90,
          }));
        } else {
          out.push(T(x, ty, lab, {
            size: colSize, font: font, fill: st.labelColor || '#26303f',
            anchor: 'end', rotate: colRot,
          }));
        }
      }
    }
    /* 行标签 */
    if (showRowLab) {
      const tx = cx0 - (showGroups ? barH + 4 : 3);
      for (let r = 0; r < n; r++) {
        out.push(T(tx, cy0 + (r + 0.5) * cell + rowSize * 0.34, res.labels[r], {
          size: rowSize, font: font, fill: st.labelColor || '#26303f', anchor: 'end',
        }));
      }
    }

    /* 饼 */
    const R = (cell * pieFill) / 2;
    for (let r = 0; r < n; r++) {
      for (let c = 0; c <= n - 1 - r; c++) {
        const p = res.pies[r * n + c];
        if (!p) continue;
        const x = cx0 + (c + 0.5) * cell;
        const y = cy0 + (r + 0.5) * cell;
        if (!p.parts.length || !(p.total > 0)) {
          out.push('<circle cx="' + x.toFixed(2) + '" cy="' + y.toFixed(2) + '" r="' + R.toFixed(2)
            + '" fill="none" stroke="#e6e9f0" stroke-width="0.5"/>');
          continue;
        }
        const tip = p.row + ' × ' + p.col + '：' + p.parts.map((q) => q.k + ' ' + fmt(q.v)
          + '（' + (q.v / p.total * 100).toFixed(0) + '%）').join('，');
        let s = '<g><title>' + esc(tip) + '</title>';
        if (p.parts.length === 1) {
          s += '<circle cx="' + x.toFixed(2) + '" cy="' + y.toFixed(2) + '" r="' + R.toFixed(2)
            + '" fill="' + esc(res.classColor[p.parts[0].k]) + '"/>';
        } else {
          let acc = 90;      /* 从 12 点起，顺时针 */
          p.parts.forEach((q) => {
            const frac = q.v / p.total;
            const a0 = acc, a1 = acc - frac * 360;
            const large = frac > 0.5 ? 1 : 0;
            const p0 = [x + R * Math.cos(a0 * Math.PI / 180), y - R * Math.sin(a0 * Math.PI / 180)];
            const p1 = [x + R * Math.cos(a1 * Math.PI / 180), y - R * Math.sin(a1 * Math.PI / 180)];
            if (frac >= 0.9999) {
              s += '<circle cx="' + x.toFixed(2) + '" cy="' + y.toFixed(2) + '" r="' + R.toFixed(2)
                + '" fill="' + esc(res.classColor[q.k]) + '"/>';
            } else if (frac > 0.0001) {
              s += '<path d="M' + x.toFixed(2) + ',' + y.toFixed(2)
                + 'L' + p0[0].toFixed(2) + ',' + p0[1].toFixed(2)
                + 'A' + R.toFixed(2) + ',' + R.toFixed(2) + ' 0 ' + large + ' 1 '
                + p1[0].toFixed(2) + ',' + p1[1].toFixed(2) + 'Z"'
                + ' fill="' + esc(res.classColor[q.k]) + '"/>';
            }
            acc = a1;
          });
        }
        s += '</g>';
        out.push(s);
      }
    }

    /* 图例：相关性（左）+ 分组（右，两列） */
    if (st.showLegend !== false) {
      const items = res.classes.map((k) => ({ t: k, c: res.classColor[k] }));
      const git = res.groups.map((k) => ({ t: k, c: res.groupColor[k] }));
      const sw = legSize * 0.86;
      const lineH = legSize * 1.7;
      const col1W = 12 + Math.max.apply(null, items.map((i) => textW(i.t, legSize))) + 10;
      const gcolW = 12 + Math.max.apply(null, git.map((i) => textW(i.t, legSize))) + 10;
      const gRows = Math.ceil(git.length / 2);
      const blockH = Math.max(items.length, gRows) * lineH;
      const totalW = col1W + gcolW * 2;
      const x0 = Math.max(8, (W - totalW) / 2);
      let ly = H - padB - blockH + legSize;
      items.forEach((it, i) => {
        const y = ly + i * lineH;
        out.push('<rect x="' + x0.toFixed(1) + '" y="' + (y - sw * 0.8).toFixed(1) + '" width="'
          + sw.toFixed(1) + '" height="' + sw.toFixed(1) + '" rx="1.2" fill="' + esc(it.c) + '"/>');
        out.push(T(x0 + sw + 4, y, it.t, {
          size: legSize, font: font, fill: st.legendColor || '#26303f',
        }));
      });
      git.forEach((it, i) => {
        const col = Math.floor(i / gRows), row = i % gRows;
        const x = x0 + col1W + col * gcolW;
        const y = ly + row * lineH;
        out.push('<rect x="' + x.toFixed(1) + '" y="' + (y - sw * 0.8).toFixed(1) + '" width="'
          + sw.toFixed(1) + '" height="' + sw.toFixed(1) + '" rx="1.2" fill="' + esc(it.c) + '"/>');
        out.push(T(x + sw + 4, y, it.t, {
          size: legSize, font: font, fill: st.legendColor || '#26303f',
        }));
      });
    }

    out.push('</svg>');
    return out.join('');
  }

  function csvOf(res) {
    const rows = [['标签1', '标签2', '类别', '数量', '占比']];
    res.pies.forEach((p) => {
      if (!p || !p.parts.length) return;
      p.parts.forEach((q) => {
        rows.push([p.row, p.col, q.k, fmt(q.v), (q.v / p.total * 100).toFixed(2) + '%']);
      });
    });
    return '\ufeff' + rows.map((r) => r.map((c) => {
      const v = String(c);
      return /[",\n]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v;
    }).join(',')).join('\n');
  }

  const api = {
    CLASS_COLORS: CLASS_COLORS, GROUP_PAL: GROUP_PAL,
    parseTable: parseTable, parseGroups: parseGroups, compute: compute, fig: fig, csvOf: csvOf,
    textW: textW,
  };
  if (typeof module !== 'undefined' && module.exports) module.exports.MX = api;
  root.MX = api;
})(typeof window !== 'undefined' ? window : this);
