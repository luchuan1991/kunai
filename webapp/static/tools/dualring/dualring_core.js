/* 双环旭日图内核：内环 = 分组，外环 = 亚群，外环颜色取内环同色的明度梯度
 *
 * 数据：A 分组 / B 亚群 / C 数量（可多一列「分面」；有分面就并排画多幅）。
 * 角度：12 点起顺时针，内环按分组总量切，外环在父分组区间内按亚群数量切。
 * 标签：内环沿弧（切向）写分组名，外环沿半径写亚群名；弧太窄自动省略。
 */
(function (root) {
  'use strict';

  /* 内环配色：饱和、相邻不撞色（与原图那种"高对比"一致） */
  const PAL = ['#d62728', '#1f4fd8', '#2ca02c', '#9467bd', '#ff7f0e', '#17becf', '#8c564b',
    '#e377c2', '#bcbd22', '#7f7f7f', '#393b79', '#637939', '#8c6d31'];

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
    return '"' + f + '", "Arial", "Microsoft YaHei", sans-serif';
  }
  function T(x, y, s, o) {
    o = o || {};
    const ang = o.rotate ? ' transform="rotate(' + o.rotate + ' ' + (+x).toFixed(1) + ' ' + (+y).toFixed(1) + ')"' : '';
    return '<text x="' + (+x).toFixed(1) + '" y="' + (+y).toFixed(1) + '"'
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 10) + '"'
      + ' fill="' + (o.fill || '#26303f') + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + ang + '>' + esc(s) + '</text>';
  }
  function hex2rgb(h) {
    const s = String(h).replace('#', '');
    return [parseInt(s.slice(0, 2), 16), parseInt(s.slice(2, 4), 16), parseInt(s.slice(4, 6), 16)];
  }
  function rgbStr(c) { return 'rgb(' + Math.round(c[0]) + ',' + Math.round(c[1]) + ',' + Math.round(c[2]) + ')'; }
  function mix(hex, target, f) {
    const a = hex2rgb(hex), b = hex2rgb(target);
    return rgbStr([a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f]);
  }
  function lighten(h, f) { return mix(h, '#ffffff', f); }

  /* ---------------- 解析 ---------------- */
  function parseTable(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (t.length < 3) throw new Error('至少要有 3 行（表头 + 2 条记录）');
    const head = t[0].map((c) => String(c == null ? '' : c).trim());
    const body = t.slice(1);
    const nCol = Math.max.apply(null, body.map((r) => r.length));
    if (nCol < 3) throw new Error('至少三列：分组 / 亚群 / 数量');

    /* 第三列数值；若给了第四列，就当分面 */
    const cell = (r, j) => String(r[j] == null ? '' : r[j]).trim();
    const recs = [];
    let bad = 0;
    for (const r of body) {
      const g = cell(r, 0), s = cell(r, 1);
      const vRaw = cell(r, 2);
      if (!g && !s) continue;
      const v = vRaw === '' ? 0 : parseFloat(vRaw);
      if (!isFinite(v)) { bad++; continue; }
      recs.push({ g: g, s: s, v: v, facet: nCol >= 4 ? cell(r, 3) : '' });
    }
    if (!recs.length) throw new Error('没有有效记录：第三列必须是数值');
    const facets = [];
    recs.forEach((r) => { if (r.facet && facets.indexOf(r.facet) < 0) facets.push(r.facet); });

    /* 分组必须连续（原图数据规范）：不连续就提示，并照样按分组合并 */
    let breaks = 0;
    const seen = [];
    let prev = null;
    recs.forEach((r) => {
      if (r.g !== prev) {
        if (seen.indexOf(r.g) >= 0) breaks++;
        else seen.push(r.g);
        prev = r.g;
      }
    });
    return {
      recs: recs, nCols: nCol,
      labs: { g: head[0] || '分组', s: head[1] || '亚群', v: head[2] || '数量' },
      facets: facets, badRows: bad, groupBreaks: breaks,
      total: recs.reduce((a, r) => a + Math.max(0, r.v), 0),
    };
  }

  /* ---------------- 建树 ---------------- */
  function buildTree(recs) {
    const groups = [];
    const map = new Map();
    recs.forEach((r) => {
      if (!map.has(r.g)) { const n = { name: r.g, subs: [], value: 0 }; map.set(r.g, n); groups.push(n); }
      const g = map.get(r.g);
      let sub = g.subs.find((x) => x.name === r.s);
      if (!sub) { sub = { name: r.s, value: 0 }; g.subs.push(sub); }
      sub.value += Math.max(0, r.v);
      g.value += Math.max(0, r.v);
    });
    return groups.filter((g) => g.value > 0);
  }

  function compute(d, opt) {
    opt = opt || {};
    const facets = d.facets.length ? d.facets : [''];
    const panels = facets.map((f) => {
      const recs = f ? d.recs.filter((r) => r.facet === f) : d.recs;
      return { name: f, groups: buildTree(recs), total: recs.reduce((a, r) => a + Math.max(0, r.v), 0) };
    }).filter((p) => p.groups.length);
    return { data: d, panels: panels, nPanels: panels.length };
  }

  /* ---------------- 几何 ---------------- */
  function arcPath(cx, cy, r0, r1, a0, a1) {
    const big = (a1 - a0) > Math.PI ? 1 : 0;
    const x00 = cx + r1 * Math.cos(a0), y00 = cy + r1 * Math.sin(a0);
    const x11 = cx + r1 * Math.cos(a1), y11 = cy + r1 * Math.sin(a1);
    const x10 = cx + r0 * Math.cos(a1), y10 = cy + r0 * Math.sin(a1);
    const x01 = cx + r0 * Math.cos(a0), y01 = cy + r0 * Math.sin(a0);
    return 'M' + x00.toFixed(2) + ' ' + y00.toFixed(2)
      + 'A' + r1.toFixed(2) + ' ' + r1.toFixed(2) + ' 0 ' + big + ' 1 ' + x11.toFixed(2) + ' ' + y11.toFixed(2)
      + 'L' + x10.toFixed(2) + ' ' + y10.toFixed(2)
      + 'A' + r0.toFixed(2) + ' ' + r0.toFixed(2) + ' 0 ' + big + ' 0 ' + x01.toFixed(2) + ' ' + y01.toFixed(2) + 'Z';
  }

  function panelSvg(panel, x0, y0, w, h, st, pal) {
    const out = [];
    const cx = x0 + w / 2, cy = y0 + h / 2;
    const R = Math.min(w, h) * 0.44;
    const holeR = R * 0.16;
    const frac = Math.max(0.3, Math.min(0.8, +st.innerFrac || 0.6));
    const innerR0 = holeR, innerR1 = R * frac;
    const gap = Math.max(1.5, R * 0.02);
    const outerR0 = innerR1 + gap, outerR1 = R;
    const a0 = -Math.PI / 2;
    let cur = a0;
    const total = panel.total || 1;
    const labelInner = +st.labelInner || 8;
    const labelOuter = +st.labelOuter || 6;
    /* 外环标签：auto = 切片超过 100 个就自动隐藏（再多只会糊成一片） */
    const nSlices = panel.groups.reduce((a, g) => a + g.subs.length, 0);
    const outMode = st.outerMode || 'auto';
    const showOuter = outMode === 'on' || (outMode === 'auto' && nSlices <= 100);

    panel.groups.forEach((g, gi) => {
      const span = g.value / total * Math.PI * 2;
      const gA0 = cur, gA1 = cur + span;
      cur = gA1;
      const base = (st.colors && st.colors[g.name]) || pal[gi % pal.length];
      out.push('<path d="' + arcPath(cx, cy, innerR0, innerR1, gA0, gA1) + '" fill="' + base
        + '" stroke="#ffffff" stroke-width="1.2"/>');
      /* 内环标签：切向写（沿弧），字头朝外 */
      const mid = (gA0 + gA1) / 2;
      const deg = mid * 180 / Math.PI;
      const rm = (innerR0 + innerR1) / 2;
      if (st.showInner !== false && span > 0.10) {
        const flip = deg > 90 || deg < -90;
        out.push(T(cx + rm * Math.cos(mid), cy + rm * Math.sin(mid), g.name, {
          size: labelInner, font: st.font, fill: '#ffffff', anchor: 'middle', weight: '600',
          rotate: flip ? deg + 180 : deg,
        }));
      }
      /* 外环：亚群按数值切，颜色沿父色取明度梯度 */
      let sa = gA0;
      const subs = g.subs.slice().sort((a, b) => b.value - a.value);
      subs.forEach((s, si) => {
        const sp = s.value / (g.value || 1) * span;
        const sA0 = sa, sA1 = sa + sp;
        sa = sA1;
        const shade = lighten(base, Math.min(0.72, 0.10 + si * 0.055));
        out.push('<path d="' + arcPath(cx, cy, outerR0, outerR1, sA0, sA1) + '" fill="' + shade
          + '" stroke="#ffffff" stroke-width="0.8"/>');
        /* 外环标签：沿半径写；弧宽装得下字高、径向装得下字长才写，颜色按底色明暗反白 */
        if (showOuter) {
          const smid = (sA0 + sA1) / 2;
          const ro = (outerR0 + outerR1) / 2;
          const arcLen = sp * ro;
          const txt = s.name.length > 30 ? s.name.slice(0, 29) + '…' : s.name;
          const c2 = hex2rgb(shade);
          const light = (0.2126 * c2[0] + 0.7152 * c2[1] + 0.0722 * c2[2]) / 255 > 0.66;
          if (arcLen > labelOuter * 0.95 && (outerR1 - outerR0) > textW(txt, labelOuter) * 0.92) {
            const sdeg = smid * 180 / Math.PI;
            const flip2 = sdeg > 90 || sdeg < -90;
            out.push(T(cx + ro * Math.cos(smid), cy + ro * Math.sin(smid), txt, {
              size: labelOuter, font: st.font, fill: light ? '#26303f' : '#ffffff', anchor: 'middle',
              rotate: flip2 ? sdeg + 90 : sdeg - 90,
            }));
          }
        }
      });
    });
    /* 中心留白 */
    out.push('<circle cx="' + cx.toFixed(1) + '" cy="' + cy.toFixed(1) + '" r="' + holeR.toFixed(1)
      + '" fill="#ffffff"/>');
    if (st.centerText) {
      out.push(T(cx, cy + labelInner * 0.35, st.centerText, {
        size: Math.max(6, labelInner * 0.9), font: st.font, fill: '#26303f', anchor: 'middle',
      }));
    }
    /* 分面名 */
    if (panel.name) {
      out.push(T(cx, y0 + h - 6, panel.name, {
        size: Math.max(8, labelInner), font: st.font, fill: '#26303f', anchor: 'middle',
      }));
    }
    return out.join('');
  }

  function fig(res, st) {
    st = st || {};
    const H0 = Math.max(320, +st.height || 520);
    const nPanel = Math.max(1, (res.panels || []).length);
    /* 每个面板的圆直径被高度卡死，面板再宽也只会剩下左右两条白边。
     * 单个双环时把画布宽收到「高 × 面板数」，圆正好撑满；多个面板并排仍按传入宽度。 */
    const Wraw = Math.max(360, +st.width || 760);
    const W = Math.max(360, Math.min(Wraw, H0 * nPanel));
    const H = H0;
    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H + '" viewBox="0 0 ' + W + ' ' + H
      + '" font-family="' + esc(fam(st.font || 'Arial')) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#ffffff"/>');
    const pal = PAL;
    const n = res.panels.length;
    const titleH = st.title || st.subtitle ? 46 : 6;
    const pw = W / n;
    res.panels.forEach((p, i) => {
      out.push(panelSvg(p, i * pw, titleH, pw, H - titleH, st, pal));
    });
    if (st.title) {
      out.push(T(12, 24, st.title, {
        size: +st.titleSize || 14, font: st.font, fill: st.titleColor || '#1c2230',
        weight: st.titleBold ? '700' : '', anchor: 'start',
      }));
    }
    if (st.subtitle) {
      out.push(T(12, 40, st.subtitle, {
        size: Math.max(8, (+st.titleSize || 14) * 0.72), font: st.font, fill: st.titleColor || '#5b6472',
        anchor: 'start',
      }));
    }
    out.push('</svg>');
    return out.join('');
  }

  function csvOf(res) {
    const rows = [['分组', '亚群', '数值', '占全体', '占分组']];
    res.data.recs.forEach((r) => {
      const g = res.panels.reduce((acc, p) => acc + (p.groups.find((x) => x.name === r.g) || { value: 0 }).value, 0);
      rows.push([r.g, r.s, r.v, (r.v / (res.data.total || 1) * 100).toFixed(3) + '%',
        g ? (r.v / g * 100).toFixed(2) + '%' : '']);
    });
    return '\ufeff' + rows.map((r) => r.join(',')).join('\n');
  }

  root.SR = {
    PAL: PAL, parseTable: parseTable, compute: compute, fig: fig, csvOf: csvOf,
  };
})(typeof window !== 'undefined' ? window : this);
