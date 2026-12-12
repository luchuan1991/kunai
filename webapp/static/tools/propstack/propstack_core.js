/* 分组比例柱状图内核（faceted 100% stacked bars）
 *
 * 输入：Group / category / type / 若干处理列（如 IgA+、IgA-）。
 * 输出：每个 Group 一个面板，面板内每个处理一根 100% 堆叠柱，图例按 category 分组。
 *
 * 口径
 * ----
 * 1. **按组内归一**：每根柱子 = 各 type 值 / 该（Group, 处理）合计，堆到 1.0。
 *    所以柱子高度不携带"总量"信息，只表达构成比例；总量差异要另画一张图。
 * 2. 堆叠顺序 = 数据里 category 首次出现顺序 + type 首次出现顺序，不按数值排序 ——
 *    排序会让不同面板的同色块错位，横向就没法比了。
 * 3. 图例按 category 分组竖排，色块顺序与堆叠顺序一致，从下往上看柱子就是对图例。
 */
(function (root) {
  'use strict';

  const SCHEMES = {
    platform: { name: '复刻原图（12 色）', colors: [
      '#7671B4', '#C75B0A', '#149F78',
      '#F2D14B', '#A7D952', '#E88BC4',
      '#F5906B', '#8EA1CC', '#66C3A8',
      '#E41C1F', '#F5ECA0', '#521F88'] },
    muted: { name: '柔和', colors: [
      '#8C88C0', '#C97A3E', '#4FA88C',
      '#E8D27A', '#B7CE79', '#E3A8CC',
      '#F0A98C', '#A3B2D6', '#8CC7B4',
      '#D9615F', '#EFE3B0', '#6E4A9B'] },
    spectrum: { name: '高对比', colors: [
      '#4E79A7', '#F28E2B', '#59A14F',
      '#EDC948', '#B07AA1', '#76B7B2',
      '#FF9DA7', '#9C755F', '#BAB0AC',
      '#E15759', '#D4A6C8', '#499894'] },
  };
  const SCHEME_NAMES = {};
  Object.keys(SCHEMES).forEach((k) => { SCHEME_NAMES[k] = SCHEMES[k].name; });

  const DEFAULT_STYLE = {
    width: 980, height: 560,
    scheme: 'platform', typeColors: {},
    panelGap: 34, barRatio: 0.45,
    norm: 'percent',              /* percent 归一化 | raw 原始值 */
    ylab: 'Relative abundance',
    tickSize: 9, tickColor: '#3a4252', tickCount: 5,
    xSize: 9.5, xRotate: -90,
    panelTitleSize: 11, panelTitleColor: '#1f2430',
    legend: true, legendSize: 9,
    grid: false, gridColor: '#eceff4',
    title: '', titleSize: 15, titleColor: '#1c2230', titleBold: true,
    font: 'Arial',
  };

  /* ---------------- 小工具 ---------------- */
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function fam(f) {
    if (!f || f === 'Arial') return '"Arial", "Helvetica Neue", "Microsoft YaHei", sans-serif';
    if (f === 'Times') return '"Times New Roman", "Songti SC", "SimSun", serif';
    return '"' + f + '", "Arial", "Microsoft YaHei", sans-serif';
  }
  function T(x, y, s, o) {
    o = o || {};
    return '<text x="' + (+x).toFixed(1) + '" y="' + (+y).toFixed(1) + '"'
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 9) + '"'
      + ' fill="' + (o.fill || '#333') + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + (o.rotate ? ' transform="rotate(' + o.rotate + ' ' + (+x).toFixed(1) + ' ' + (+y).toFixed(1) + ')"' : '')
      + '>' + esc(s) + '</text>';
  }
  function r2(v) { return Math.round(v * 100) / 100; }
  function isNum(v) { return v != null && String(v).trim() !== '' && isFinite(parseFloat(v)); }
  function textW(txt, fs) {
    let w = 0;
    String(txt).split('').forEach((ch) => {
      if (/[\u4e00-\u9fa5\uff00-\uffef]/.test(ch)) w += 1.0;
      else if (ch === ' ') w += 0.3;
      else if (/[A-Z0-9]/.test(ch)) w += 0.62;
      else w += 0.52;
    });
    return w * fs;
  }
  function fmtTick(v) {
    if (Math.abs(v - Math.round(v)) < 1e-9) return String(Math.round(v));
    return String(Math.round(v * 100) / 100);
  }

  /* ---------------- 解析 ---------------- */
  function parseRows(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (t.length < 2) throw new Error('至少要有表头 + 1 行数据');
    const head = t[0].map((c) => String(c == null ? '' : c).trim());
    const lower = head.map((h) => h.toLowerCase());
    const find = (re) => lower.findIndex((h) => re.test(h));
    let iG = find(/^(group|分组|组|部位|sample)$/);
    let iC = find(/^(category|门|类|大类)$/);
    let iT = find(/^(type|类型|种|子类)$/);
    if (iG < 0) iG = 0;
    if (iC < 0) iC = 1;
    if (iT < 0) iT = 2;

    /* 处理列：除前三列之外的数值列 */
    const treats = [];
    for (let j = 0; j < head.length; j++) {
      if (j === iG || j === iC || j === iT) continue;
      let n = 0, ok = 0;
      for (let i = 1; i < t.length; i++) {
        if (String(t[i][j] == null ? '' : t[i][j]).trim() === '') continue;
        n++;
        if (isNum(t[i][j])) ok++;
      }
      if (n && ok / n >= 0.6) treats.push({ name: head[j] || ('T' + j), col: j });
    }
    if (!treats.length) throw new Error('除前三列外没找到数值列（每个处理一列）');

    const groups = [], cats = [], types = [];
    const cell = {};   /* cell[group][treat][type] */
    let skipped = 0;
    for (let i = 1; i < t.length; i++) {
      const g = String(t[i][iG] == null ? '' : t[i][iG]).trim();
      const c = String(t[i][iC] == null ? '' : t[i][iC]).trim();
      const ty = String(t[i][iT] == null ? '' : t[i][iT]).trim();
      if (!g || !ty) { skipped++; continue; }
      if (groups.indexOf(g) < 0) groups.push(g);
      if (c && cats.indexOf(c) < 0) cats.push(c);
      if (!types.some((x) => x.name === ty)) types.push({ name: ty, cat: c });
      if (!cell[g]) cell[g] = {};
      treats.forEach((tr) => {
        if (!isNum(t[i][tr.col])) return;
        if (!cell[g][tr.name]) cell[g][tr.name] = {};
        cell[g][tr.name][ty] = (cell[g][tr.name][ty] || 0) + parseFloat(t[i][tr.col]);
      });
    }
    if (!groups.length) throw new Error('第一列没有可用的分组名');
    if (types.length < 2) throw new Error('类型少于 2 个，堆叠没有意义');

    return {
      groups: groups, cats: cats, types: types, treats: treats.map((x) => x.name),
      cell: cell, nG: groups.length, nT: treats.length, nType: types.length, skipped: skipped,
    };
  }

  /* 每个（group, treat）的堆叠段与合计 */
  function stackOf(model, g, treat) {
    const arr = model.cell[g] && model.cell[g][treat] ? model.cell[g][treat] : {};
    const segs = model.types.map((ty) => ({ name: ty.name, cat: ty.cat, v: arr[ty.name] || 0 }));
    const total = segs.reduce((s, o) => s + o.v, 0);
    return { segs: segs, total: total };
  }

  function colorOf(st, name, idx) {
    if (st.typeColors && st.typeColors[name]) return st.typeColors[name];
    const pal = (SCHEMES[st.scheme] || SCHEMES.platform).colors;
    return pal[idx % pal.length];
  }

  /* ---------------- 出图 ---------------- */
  function render(model, stIn) {
    const st = Object.assign({}, DEFAULT_STYLE, stIn || {});
    const W = Math.max(560, +st.width || 980), H = Math.max(320, +st.height || 560);
    const font = st.font || 'Arial';
    const ts = +st.tickSize || 9;
    const ls = +st.legendSize || 9;

    /* 图例尺寸：旋转的门名 + 色块 + 类型名 */
    const catW = ls * 1.6;
    const sw = 13;
    const longest = model.types.reduce((m, t) => Math.max(m, textW(t.name, ls)), 0);
    const legendW = st.legend === false ? 0 : catW + 8 + sw + 6 + longest + 14;
    const L = 62, R = W - legendW - 20;
    const Tp = (st.title ? 46 : 18) + 30;      /* 面板标题 */
    const Bt = H - 56;

    const panelGap = Math.max(8, +st.panelGap || 34);
    const panelW = (R - L - panelGap * (model.nG - 1)) / Math.max(1, model.nG);

    /* 原始值模式：所有面板共用同一上限 */
    let rawMax = 1;
    if (st.norm === 'raw') {
      rawMax = 0;
      model.groups.forEach((g) => model.treats.forEach((tr) => {
        const s = stackOf(model, g, tr);
        rawMax = Math.max(rawMax, s.total);
      }));
      rawMax = rawMax || 1;
    }

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#ffffff"/>');

    const tickN = Math.max(2, +st.tickCount || 5);
    model.groups.forEach((g, gi) => {
      const px0 = L + gi * (panelW + panelGap);
      const px1 = px0 + panelW;
      const top = st.norm === 'raw' ? rawMax : 1;

      /* 面板标题 */
      out.push(T((px0 + px1) / 2, Tp - 18, g, {
        size: +st.panelTitleSize || 11, font: font, fill: st.panelTitleColor || '#1f2430',
        anchor: 'middle', weight: '600',
      }));

      /* y 轴 + 刻度 + 网格 */
      for (let k = 0; k <= tickN; k++) {
        const v = (top * k) / tickN;
        const y = Bt - (v / top) * (Bt - Tp);
        if (st.grid && k > 0) {
          out.push('<line x1="' + r2(px0) + '" y1="' + r2(y) + '" x2="' + r2(px1) + '" y2="' + r2(y)
            + '" stroke="' + esc(st.gridColor || '#eceff4') + '" stroke-width="1"/>');
        }
        out.push(T(px0 - 7, y + ts * 0.33, fmtTick(v), {
          size: ts, font: font, fill: st.tickColor || '#3a4252', anchor: 'end',
        }));
      }
      out.push('<line x1="' + r2(px0) + '" y1="' + r2(Tp) + '" x2="' + r2(px0) + '" y2="' + r2(Bt)
        + '" stroke="#2f3542" stroke-width="1.1"/>');
      out.push('<line x1="' + r2(px0) + '" y1="' + r2(Bt) + '" x2="' + r2(px1) + '" y2="' + r2(Bt)
        + '" stroke="#2f3542" stroke-width="1.1"/>');

      /* 柱子 */
      const slot = panelW / Math.max(1, model.nT);
      const bw = slot * Math.max(0.2, Math.min(0.9, +st.barRatio || 0.56));
      model.treats.forEach((tr, ti) => {
        const cx = px0 + slot * (ti + 0.5);
        const stk = stackOf(model, g, tr);
        const denom = st.norm === 'raw' ? top : (stk.total || 1);
        let acc = 0;
        stk.segs.forEach((sg) => {
          if (!(sg.v > 0)) return;
          const h = (sg.v / denom) * (Bt - Tp);
          const y = Bt - acc - h;
          const idx = model.types.findIndex((x) => x.name === sg.name);
          out.push('<rect x="' + r2(cx - bw / 2) + '" y="' + r2(y) + '" width="' + r2(bw)
            + '" height="' + r2(h) + '" fill="' + esc(colorOf(st, sg.name, idx)) + '"><title>'
            + esc(g + ' · ' + tr + ' · ' + sg.name + ' = ' + (st.norm === 'raw'
              ? String(Math.round(sg.v * 100) / 100)
              : (Math.round((sg.v / denom) * 1000) / 10) + '%')) + '</title></rect>');
          acc += h;
        });
        /* 处理名（默认竖排） */
        const rot = +st.xRotate || 0;
        out.push(T(cx + (rot ? 4 : 0), Bt + (rot ? 12 : (+st.xSize || 9.5) * 1.7), tr, {
          size: +st.xSize || 9.5, font: font, fill: '#2f3542', anchor: rot ? 'end' : 'middle',
          rotate: rot,
        }));
      });

      if (gi === 0 && st.ylab) {
        out.push('<text x="14" y="' + r2((Tp + Bt) / 2) + '" font-family="' + esc(fam(font))
          + '" font-size="' + (+st.tickSize || 9) + '" fill="#2f3542" text-anchor="middle" transform="rotate(-90 14 '
          + r2((Tp + Bt) / 2) + ')">' + esc(st.ylab) + '</text>');
      }
    });

    /* 图例：按 category 分组，门名旋转 */
    if (st.legend !== false) {
      const lx = R + 26;
      const rowH = ls * 1.75;
      const blocks = model.cats.map((c) => {
        const list = model.types.filter((t) => t.cat === c);
        /* 旋转后的门名是竖排的，块高还要容得下这行字，不然相邻两块会叠字 */
        const need = textW(c, ls) + ls * 1.2;
        return { cat: c, list: list, h: Math.max(list.length * rowH, need) };
      }).filter((b) => b.list.length);
      const gap = ls * 1.3;
      const totalH = blocks.reduce((s, b) => s + b.h, 0) + gap * Math.max(0, blocks.length - 1);
      let y = (Tp + Bt) / 2 - totalH / 2;

      blocks.forEach((b) => {
        const cy = y + b.h / 2;
        out.push(T(lx, cy + ls * 0.35, b.cat, {
          size: ls, font: font, fill: '#2f3542', anchor: 'middle', rotate: -90,
        }));
        b.list.forEach((t, k) => {
          const rowY = y + k * rowH + rowH / 2;
          const idx = model.types.findIndex((x) => x.name === t.name);
          out.push('<rect x="' + r2(lx + catW + 6) + '" y="' + r2(rowY - sw / 2) + '" width="' + sw
            + '" height="' + sw + '" rx="2.5" fill="' + esc(colorOf(st, t.name, idx)) + '"/>');
          out.push(T(lx + catW + 6 + sw + 5, rowY + ls * 0.35, t.name, {
            size: ls, font: font, fill: '#3a4252', anchor: 'start',
          }));
        });
        y += b.h + gap;
      });
    }

    if (st.title) {
      out.push(T(W / 2, 24, st.title, {
        size: +st.titleSize || 15, font: font, fill: st.titleColor || '#1c2230',
        anchor: 'middle', weight: st.titleBold ? '700' : '400',
      }));
    }
    out.push('</svg>');
    return out.join('');
  }

  function toCsv(model) {
    const head = ['Group', 'category', 'type'].concat(model.treats);
    const rows = [head];
    model.groups.forEach((g) => {
      model.types.forEach((t) => {
        rows.push([g, t.cat, t.name].concat(model.treats.map((tr) => {
          const v = model.cell[g] && model.cell[g][tr] ? model.cell[g][tr][t.name] : '';
          return v == null ? '' : v;
        })));
      });
    });
    return rows.map((r) => r.join(',')).join('\n');
  }

  root.PRS = {
    DEFAULT_STYLE: DEFAULT_STYLE, SCHEMES: SCHEMES, SCHEME_NAMES: SCHEME_NAMES,
    parseRows: parseRows, render: render, toCsv: toCsv, colorOf: colorOf, stackOf: stackOf,
  };
})(typeof window !== 'undefined' ? window : global);
