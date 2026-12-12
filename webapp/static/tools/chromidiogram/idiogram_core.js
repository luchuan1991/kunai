/* 染色体结构图（idiogram）：三张表的解析 + SVG 出图
 *
 * 为什么单独一个 core 而不是写在页面里：三张表的容错（表头、chr 前缀、千分位、
 * 越界区间）与几何计算（长度缩放、着丝粒缢痕、标签避让）都属于「算法」，
 * 页面只负责把 textarea 里的文本递进来、把 SVG 塞回去。这样换入口（OM 卡片 / 组学视图）
 * 不用抄一遍绘图。
 *
 * 与 R 包 RIdeogram 的对应关系
 * ---------------------------
 * karyotype(5 列) → 染色体轮廓；heatmap(4 列) → 条带上的色段；overlay(6 列) → 形状标签。
 * RIdeogram 默认横向排布，这里按平台卡片的一致观感做竖向（染色体从下往上长），
 * 竖排的好处是 24 条染色体一屏放得下、X/Y 不会挤在最右边一条窄缝里。
 * 文献：Hao Z, Lv D, Ge Y, et al. PeerJ Comput Sci 2020;6:e251. DOI: 10.7717/peerj-cs.251
 */
'use strict';

const IDG = (function () {
  /* ---------------- 配色 ---------------- */
  const PALETTES = {
    bluered: { cn: '蓝—黄—红（RIdeogram 经典）', colors: ['#dceaf7', '#9cc4e4', '#f3e3a4', '#efa055', '#cf4436'] },
    bluewhite: { cn: '深蓝—白—红', colors: ['#1b4f7d', '#7fb2d9', '#f6f6f6', '#f0a24b', '#b3231f'] },
    viridis: { cn: 'Viridis（色盲友好）', colors: ['#440154', '#3b528b', '#21918c', '#5ec962', '#fde725'] },
    purple: { cn: '浅紫—深紫', colors: ['#f6eff8', '#d3b4e2', '#a97cc7', '#7a4d9e', '#3d2159'] },
    green: { cn: '浅绿—墨绿', colors: ['#eff7ec', '#b9dfb0', '#6cb96c', '#2f8a4e', '#14532d'] },
    teal: { cn: '青—橙（对比强）', colors: ['#e0f2f1', '#7fc4c0', '#f6d6a8', '#ef9a4b', '#c2452f'] },
  };

  const DEFAULT_STYLE = {
    palette: 'bluered',
    barColor: '#5b86b3',
    sort: 'genome',
    title: '',
    width: 760,
    height: 704,
    background: '#ffffff',
    showHeat: true,
    showLabel: true,
    showLegend: true,
    showAxis: true,
    showLen: true,
    fontScale: 1,
  };

  const SHAPES = ['circle', 'triangle', 'square', 'diamond', 'star'];

  /* ---------------- 数字与文本 ---------------- */
  function num(v) {
    if (v == null) return NaN;
    const s = String(v).replace(/[,，\s]/g, '');
    if (s === '') return NaN;
    const n = Number(s);
    return isFinite(n) ? n : NaN;
  }

  /* 'chr7' / 'CHR7' / '7' 统一成 '7'，避免同名染色体重画两条 */
  function chrName(v) {
    return String(v == null ? '' : v).trim().replace(/^chr/i, '').trim();
  }

  function shapeOf(v) {
    const t = String(v || '').toLowerCase();
    if (/tri|三角/.test(t)) return 'triangle';
    if (/squ|rect|方/.test(t)) return 'square';
    if (/dia|菱/.test(t)) return 'diamond';
    if (/star|星/.test(t)) return 'star';
    return 'circle';
  }

  /* 文本 → 二维数组：Tab / 逗号 / 分号 / 多空格都能吃 */
  function toRows(text) {
    const t = String(text || '').replace(/^\ufeff/, '').replace(/\r\n?/g, '\n').trim();
    if (!t) return [];
    const lines = t.split('\n').filter((l) => l.trim() !== '');
    const probe = lines.slice(0, 6).join('\n');
    const nTab = (probe.match(/\t/g) || []).length;
    const nComma = (probe.match(/,/g) || []).length;
    const nSemi = (probe.match(/;/g) || []).length;
    let delim = null;
    if (nTab && nTab >= nComma) delim = '\t';
    else if (nComma && nComma >= nSemi) delim = ',';
    else if (nSemi) delim = ';';
    return lines.map((l) => (delim ? l.split(delim) : l.trim().split(/\s+/))
      .map((c) => c.replace(/^["']|["']$/g, '').trim()));
  }

  /* ---------------- 三张表的解析 ---------------- */
  /* 数据一：Chr / Start / End / CE_start / CE_end，任一行为表头或坏行都跳过 */
  function parseKaryo(rows) {
    const out = [];
    (rows || []).forEach((r) => {
      const chr = chrName(r && r[0]);
      const s = num(r && r[1]);
      const e = num(r && r[2]);
      if (!chr || !isFinite(s) || !isFinite(e) || e <= s) return;
      let ceS = num(r[3]);
      let ceE = num(r[4]);
      if (!isFinite(ceS) || !isFinite(ceE) || ceE <= ceS) { ceS = NaN; ceE = NaN; }
      if (ceS < s) ceS = NaN;
      if (ceE > e) ceE = NaN;
      out.push({ chr, start: s, end: e, len: e - s, ceS, ceE });
    });
    /* 同名染色体只留第一条：重复行会让两条同号染色体叠在一起，肉眼看不出来但导出图会重影 */
    const seen = {};
    return out.filter((k) => (seen[k.chr] ? false : (seen[k.chr] = 1)));
  }

  /* 数据二：Chr / Start / End / Value */
  function parseHeat(rows) {
    const out = [];
    (rows || []).forEach((r) => {
      const chr = chrName(r && r[0]);
      const s = num(r && r[1]);
      const e = num(r && r[2]);
      const v = num(r && r[3]);
      if (!chr || !isFinite(s) || !isFinite(e) || !isFinite(v) || e <= s) return;
      out.push({ chr, start: s, end: e, value: v });
    });
    return out;
  }

  /* 数据三：Type / Shape / Chr / Start / End / Color */
  function parseLabels(rows) {
    const out = [];
    (rows || []).forEach((r) => {
      const chr = chrName(r && r[2]);
      const s = num(r && r[3]);
      const e = num(r && r[4]);
      if (!chr || !isFinite(s) || !isFinite(e)) return;
      const color = String((r && r[5]) || '').trim();
      out.push({
        type: String((r && r[0]) || '').trim() || '标签',
        shape: shapeOf(r && r[1]),
        chr,
        start: s,
        end: e,
        color: /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.test(color) ? color : '#e8703a',
      });
    });
    return out;
  }

  /* ---------------- 小工具 ---------------- */
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"]/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]
    ));
  }
  function mb(v) {
    const x = v / 1e6;
    if (v === 0) return '0';
    return x >= 100 ? x.toFixed(0) : x.toFixed(x >= 10 ? 0 : 1);
  }
  function hex2rgb(h) {
    const v = String(h).replace('#', '');
    const f = v.length === 3 ? v.split('').map((c) => c + c).join('') : v;
    return [parseInt(f.slice(0, 2), 16), parseInt(f.slice(2, 4), 16), parseInt(f.slice(4, 6), 16)];
  }

  /* 5 个色标插值成 8 级：直接 5 级跳色太生硬，64 级又会糊成渐变 */
  function makeLut(pal) {
    const n = 8;
    const out = [];
    for (let i = 0; i < n; i++) {
      const t = (i / (n - 1)) * (pal.length - 1);
      const i0 = Math.floor(t);
      const i1 = Math.min(pal.length - 1, i0 + 1);
      const f = t - i0;
      const a = hex2rgb(pal[i0]);
      const b = hex2rgb(pal[i1]);
      const c = [0, 1, 2].map((k) => Math.round(a[k] + (b[k] - a[k]) * f));
      out.push('rgb(' + c[0] + ',' + c[1] + ',' + c[2] + ')');
    }
    return out;
  }

  function shapeSvg(shape, x, y, color, size) {
    const s = size;
    const body = 'fill="' + color + '" stroke="#ffffff" stroke-width="' + (s * 0.18).toFixed(2) + '"';
    if (shape === 'triangle') {
      return '<polygon points="' + x + ',' + (y - s * 1.15) + ' ' + (x + s * 1.15) + ','
        + (y + s * 0.9) + ' ' + (x - s * 1.15) + ',' + (y + s * 0.9) + '" ' + body + '/>';
    }
    if (shape === 'square') {
      return '<rect x="' + (x - s * 0.85) + '" y="' + (y - s * 0.85) + '" width="' + (s * 1.7)
        + '" height="' + (s * 1.7) + '" rx="1" ' + body + '/>';
    }
    if (shape === 'diamond') {
      return '<polygon points="' + x + ',' + (y - s * 1.3) + ' ' + (x + s) + ',' + y + ' ' + x
        + ',' + (y + s * 1.3) + ' ' + (x - s) + ',' + y + '" ' + body + '/>';
    }
    if (shape === 'star') {
      const pts = [];
      for (let i = 0; i < 10; i++) {
        const r = i % 2 === 0 ? s * 1.35 : s * 0.58;
        const a = -Math.PI / 2 + (i * Math.PI) / 5;
        pts.push((x + r * Math.cos(a)).toFixed(2) + ',' + (y + r * Math.sin(a)).toFixed(2));
      }
      return '<polygon points="' + pts.join(' ') + '" ' + body + '/>';
    }
    return '<circle cx="' + x + '" cy="' + y + '" r="' + s + '" ' + body + '/>';
  }

  /* ---------------- 出图 ---------------- */
  /* 关键几何：染色体是一条闭合路径（不是矩形 + 白洞）。
   * 着丝粒处左右各内收 indent，路径连续收窄 → 真正的缢痕；
   * 热图用同一条路径做 clipPath，色带在缢痕处自然变细，不会出现「被切断」的观感。 */
  function render(kar, heat, lab, styleIn) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    if (!kar || !kar.length) {
      throw new Error('数据一没有可用行：至少要 Chr / Start / End 三列数值');
    }
    const W = Math.max(420, Number(st.width) || 1080);
    const H = Math.max(320, Number(st.height) || 704);
    const k = Math.max(0.55, Math.min(1.7, Math.min(W / 1080, H / 704)));
    const fs = (n) => (n * k * (st.fontScale || 1)).toFixed(1);

    const hasTitle = !!(st.title && String(st.title).trim());
    const ML = Math.round(62 * k);
    const MR = Math.round(26 * k);
    const MT = Math.round((hasTitle ? 56 : 34) * k);
    const MB = Math.round(54 * k);
    const PLOT_W = W - ML - MR;
    const PLOT_H = H - MT - MB;
    const BASE_Y = H - MB;

    const pal = (PALETTES[st.palette] || PALETTES.bluered).colors;
    const lut = makeLut(pal);
    const fam = 'Segoe UI, Microsoft YaHei, sans-serif';

    let list = kar.slice();
    if (st.sort === 'length') list.sort((a, b) => b.len - a.len);

    const maxLen = Math.max.apply(null, list.map((x) => x.len));
    const hMax = PLOT_H * 0.97;
    const step = PLOT_W / list.length;
    const barW = Math.min(Math.max(step * 0.62, 7), step * 0.72);

    const yOf = (pos) => BASE_Y - (pos / maxLen) * hMax;
    const out = [];
    /* 必须返回完整的 <svg>：页面用 innerHTML 插入，只给内部元素会落到 HTML 命名空间里，
     * rect/text 不渲染，文字会以纯文本形式漏在页面上 */
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" preserveAspectRatio="xMidYMid meet">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="' + st.background + '"/>');

    if (hasTitle) {
      out.push('<text x="' + ML + '" y="' + (MT - 22 * k).toFixed(1) + '" font-size="' + fs(14.5)
        + '" font-weight="600" fill="#1f2937" font-family="' + fam + '">' + esc(st.title) + '</text>');
    }

    /* 纵轴：刻度 + 网格 */
    if (st.showAxis) {
      const tickStep = maxLen > 2e8 ? 50e6 : (maxLen > 1e8 ? 25e6 : 10e6);
      const ticks = [];
      for (let t = 0; t <= maxLen; t += tickStep) ticks.push(t);
      out.push('<g font-family="' + fam + '">');
      ticks.forEach((t) => {
        const y = yOf(t).toFixed(1);
        out.push('<line x1="' + ML + '" y1="' + y + '" x2="' + (W - MR) + '" y2="' + y
          + '" stroke="#e8ebf0" stroke-width="1"/>');
        out.push('<text x="' + (ML - 9 * k).toFixed(1) + '" y="' + (Number(y) + 3.6 * k).toFixed(1)
          + '" text-anchor="end" font-size="' + fs(10.5) + '" fill="#7b8494">' + mb(t) + '</text>');
      });
      out.push('</g>');
      out.push('<text x="' + (14 * k).toFixed(1) + '" y="' + (MT + PLOT_H / 2).toFixed(1)
        + '" text-anchor="middle" font-size="' + fs(11) + '" fill="#7b8494" font-family="' + fam
        + '" transform="rotate(-90 ' + (14 * k).toFixed(1) + ' ' + (MT + PLOT_H / 2).toFixed(1)
        + ')">基因组位置（Mb）</text>');
    }

    /* 热图色标范围 */
    let vmin = 0;
    let vmax = 1;
    if (heat && heat.length) {
      vmin = Math.min.apply(null, heat.map((d) => d.value));
      vmax = Math.max.apply(null, heat.map((d) => d.value));
      if (!(vmax > vmin)) vmax = vmin + 1;
    }
    const colorOf = (v) => {
      const t = Math.max(0, Math.min(0.9999, (v - vmin) / (vmax - vmin)));
      return lut[Math.floor(t * lut.length)];
    };

    const heatByChr = {};
    const labByChr = {};
    (heat || []).forEach((d) => { (heatByChr[d.chr] = heatByChr[d.chr] || []).push(d); });
    (lab || []).forEach((d) => { (labByChr[d.chr] = labByChr[d.chr] || []).push(d); });

    list.forEach((c, i) => {
      const x = ML + step * (i + 0.5) - barW / 2;
      const h = (c.len / maxLen) * hMax;
      const top = BASE_Y - h;
      const clipId = 'idg' + i;
      const hasCe = isFinite(c.ceS) && isFinite(c.ceE) && c.ceE > c.ceS;
      const ceTop = hasCe ? yOf(Math.min(c.ceE, c.end)) : 0;
      const ceBot = hasCe ? yOf(Math.max(c.ceS, c.start)) : 0;
      const indent = barW * 0.23;
      const rr = Math.min(3 * k, barW / 3);
      const lx0 = x;
      const rx0 = x + barW;
      const f = (v) => v.toFixed(2);

      let d;
      if (hasCe) {
        d = 'M ' + f(lx0) + ' ' + f(BASE_Y)
          + ' L ' + f(lx0) + ' ' + f(ceBot)
          + ' L ' + f(lx0 + indent) + ' ' + f(ceBot)
          + ' L ' + f(lx0 + indent) + ' ' + f(ceTop)
          + ' L ' + f(lx0) + ' ' + f(ceTop)
          + ' L ' + f(lx0) + ' ' + f(top + rr)
          + ' Q ' + f(lx0) + ' ' + f(top) + ' ' + f(lx0 + rr) + ' ' + f(top)
          + ' L ' + f(rx0 - rr) + ' ' + f(top)
          + ' Q ' + f(rx0) + ' ' + f(top) + ' ' + f(rx0) + ' ' + f(top + rr)
          + ' L ' + f(rx0) + ' ' + f(ceTop)
          + ' L ' + f(rx0 - indent) + ' ' + f(ceTop)
          + ' L ' + f(rx0 - indent) + ' ' + f(ceBot)
          + ' L ' + f(rx0) + ' ' + f(ceBot)
          + ' L ' + f(rx0) + ' ' + f(BASE_Y) + ' Z';
      } else {
        d = 'M ' + f(lx0) + ' ' + f(BASE_Y)
          + ' L ' + f(lx0) + ' ' + f(top + rr)
          + ' Q ' + f(lx0) + ' ' + f(top) + ' ' + f(lx0 + rr) + ' ' + f(top)
          + ' L ' + f(rx0 - rr) + ' ' + f(top)
          + ' Q ' + f(rx0) + ' ' + f(top) + ' ' + f(rx0) + ' ' + f(top + rr)
          + ' L ' + f(rx0) + ' ' + f(BASE_Y) + ' Z';
      }

      out.push('<clipPath id="' + clipId + '"><path d="' + d + '"/></clipPath>');
      out.push('<path d="' + d + '" fill="' + st.barColor + '"/>');

      const hs = heatByChr[c.chr];
      if (st.showHeat && hs && hs.length) {
        out.push('<g clip-path="url(#' + clipId + ')">');
        hs.forEach((row) => {
          const y1 = yOf(Math.min(row.end, c.end));
          const y2 = yOf(Math.max(row.start, c.start));
          if (y2 <= y1) return;
          out.push('<rect x="' + f(lx0 - 1) + '" y="' + f(y1) + '" width="' + f(barW + 2)
            + '" height="' + f(y2 - y1 + 0.35) + '" fill="' + colorOf(row.value) + '"><title>'
            + esc('chr' + row.chr + '  ' + mb(row.start) + '–' + mb(row.end) + ' Mb  值 ' + row.value)
            + '</title></rect>');
        });
        out.push('</g>');
      }

      out.push('<path d="' + d + '" fill="none" stroke="rgba(32,45,64,.22)" stroke-width="'
        + (0.8 * k).toFixed(2) + '"/>');

      const ls = labByChr[c.chr];
      if (st.showLabel && ls && ls.length) {
        const gap = 9.2 * k;
        const arr = ls.map((row) => ({
          row,
          y: yOf(Math.max(c.start, Math.min(c.end, (row.start + row.end) / 2))),
        })).sort((a, b) => a.y - b.y);
        let prev = -1e9;
        arr.forEach((o) => {
          if (o.y - prev < gap) o.y = prev + gap;
          if (o.y > BASE_Y - 4 * k) o.y = BASE_Y - 4 * k;
          prev = o.y;
        });
        arr.forEach((o) => {
          out.push('<g><title>' + esc(o.row.type + ' · chr' + o.row.chr + '  ' + mb(o.row.start)
            + '–' + mb(o.row.end) + ' Mb') + '</title>'
            + shapeSvg(o.row.shape, x + barW / 2, o.y, o.row.color, 4.9 * k) + '</g>');
        });
      }

      out.push('<text x="' + f(x + barW / 2) + '" y="' + f(BASE_Y + 17 * k) + '" text-anchor="middle"'
        + ' font-size="' + fs(11) + '" fill="#3f4753" font-family="' + fam + '">' + esc(c.chr) + '</text>');
      if (st.showLen && barW >= 13) {
        out.push('<text x="' + f(x + barW / 2) + '" y="' + f(BASE_Y + 30 * k) + '" text-anchor="middle"'
          + ' font-size="' + fs(8.5) + '" fill="#a6aeb9" font-family="' + fam + '">' + mb(c.len) + 'Mb</text>');
      }
    });

    /* 图例 */
    if (st.showLegend) {
      const rowsSeen = {};
      const legendRows = [];
      (lab || []).forEach((d) => {
        const key = d.type + '|' + d.shape;
        if (!rowsSeen[key]) { rowsSeen[key] = 1; legendRows.push(d); }
      });
      const lw = 148 * k;
      const lh = (12 + (st.showHeat && heat && heat.length ? 98 : 0)
        + (legendRows.length ? legendRows.length * 17 + 8 : 0)) * k;
      const lx = ML + PLOT_W - lw - 4 * k;
      const ly = MT - 26 * k;
      out.push('<g font-family="' + fam + '">');
      out.push('<rect x="' + lx.toFixed(1) + '" y="' + ly.toFixed(1) + '" width="' + lw.toFixed(1)
        + '" height="' + lh.toFixed(1) + '" rx="' + (7 * k).toFixed(1)
        + '" fill="' + st.background + '" fill-opacity="0.94" stroke="#eceff3"/>');

      let cy = ly + 15 * k;
      if (st.showHeat && heat && heat.length) {
        out.push('<text x="' + (lx + 11 * k).toFixed(1) + '" y="' + cy.toFixed(1) + '" font-size="'
          + fs(10.5) + '" font-weight="600" fill="#4b5563">基因密度</text>');
        cy += 9 * k;
        const gx = lx + 12 * k;
        const gy = cy;
        const gw = 13 * k;
        const gh = 62 * k;
        const stops = pal.map((c, idx) => '<stop offset="' + ((idx / (pal.length - 1)) * 100).toFixed(1)
          + '%" stop-color="' + c + '"/>').join('');
        out.push('<defs><linearGradient id="idgGrad" x1="0" y1="1" x2="0" y2="0">' + stops
          + '</linearGradient></defs>');
        out.push('<rect x="' + gx.toFixed(1) + '" y="' + gy.toFixed(1) + '" width="' + gw.toFixed(1)
          + '" height="' + gh.toFixed(1) + '" rx="2" fill="url(#idgGrad)" stroke="#e4e8ee" stroke-width="0.6"/>');
        const fv = (v) => String(Math.round(v * 10) / 10);
        out.push('<text x="' + (gx + gw + 7 * k).toFixed(1) + '" y="' + (gy + 5 * k).toFixed(1)
          + '" font-size="' + fs(9.5) + '" fill="#6b7280">' + fv(vmax) + '</text>');
        out.push('<text x="' + (gx + gw + 7 * k).toFixed(1) + '" y="' + (gy + gh / 2 + 3.5 * k).toFixed(1)
          + '" font-size="' + fs(9.5) + '" fill="#6b7280">' + fv((vmax + vmin) / 2) + '</text>');
        out.push('<text x="' + (gx + gw + 7 * k).toFixed(1) + '" y="' + (gy + gh).toFixed(1)
          + '" font-size="' + fs(9.5) + '" fill="#6b7280">' + fv(vmin) + '</text>');
        cy = gy + gh + 15 * k;
      }
      if (legendRows.length) {
        if (st.showHeat && heat && heat.length) {
          out.push('<line x1="' + (lx + 9 * k).toFixed(1) + '" y1="' + (cy - 7 * k).toFixed(1)
            + '" x2="' + (lx + lw - 9 * k).toFixed(1) + '" y2="' + (cy - 7 * k).toFixed(1)
            + '" stroke="#eef0f3" stroke-width="1"/>');
        }
        legendRows.forEach((d) => {
          out.push(shapeSvg(d.shape, lx + 18 * k, cy + 2 * k, d.color, 4.6 * k));
          out.push('<text x="' + (lx + 31 * k).toFixed(1) + '" y="' + (cy + 5.5 * k).toFixed(1)
            + '" font-size="' + fs(10) + '" fill="#4b5563">' + esc(d.type) + '</text>');
          cy += 17 * k;
        });
      }
      out.push('</g>');
    }

    out.push('</svg>');
    return out.join('');
  }

  /* ---------------- 摘要 ---------------- */
  function stats(kar, heat, lab) {
    const names = {};
    (kar || []).forEach((c) => { names[c.chr] = 1; });
    let miss = 0;
    (heat || []).concat(lab || []).forEach((d) => { if (!names[d.chr]) miss++; });
    return {
      nChr: (kar || []).length,
      nHeat: (heat || []).length,
      nLab: (lab || []).length,
      miss,
      totalLen: (kar || []).reduce((a, c) => a + c.len, 0),
    };
  }

  /* 核型表导出（改过数据后存一份，下次直接粘回来） */
  function karyoCsv(kar) {
    const head = 'Chr,Start,End,CE_start,CE_end';
    return '\ufeff' + [head].concat((kar || []).map((c) => [c.chr, c.start, c.end,
      isFinite(c.ceS) ? c.ceS : '', isFinite(c.ceE) ? c.ceE : ''].join(','))).join('\n');
  }

  return { PALETTES, DEFAULT_STYLE, SHAPES, toRows, parseKaryo, parseHeat, parseLabels, render, stats, karyoCsv, mb, esc };
})();
