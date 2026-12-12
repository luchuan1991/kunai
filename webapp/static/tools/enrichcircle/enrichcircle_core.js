/* 富集圈图：四圈极坐标组合图（纯 SVG）
 *   第 1 圈（外）：通路 ID + 所属分类色带
 *   第 2 圈：背景基因数（区块长度 ∝ 数量，颜色 = -log10(P) 渐变，数值写在区块里）
 *   第 3 圈：区分上下调时画上/下调比例条；否则画前景基因数区块
 *   第 4 圈（内）：RichFactor 极坐标柱，0.1 一格
 */
(function (root) {
  'use strict';

  const DEFAULTS = {
    width: 780,
    height: 780,
    topN: 20,
    split: true,          // 是否区分上下调
    labelSize: 9,
    titleSize: 14,
    title: '',
    catColors: { BP: '#C0392B', CC: '#2C5F9E', MF: '#2E8B57' },
    otherColor: '#8C8C8C',
    upColor: '#4B0082',   // 深紫 = 上调
    downColor: '#D9B3E6', // 浅紫 = 下调
    fgColor: '#D9B3E6',
    pLow: '#FDE7D8',      // 小 p（更显著）→ 深
    pHigh: '#A50F15',
    showBgText: true,
    font: 'Arial',
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function fam(f) { return '"' + (f || 'Arial') + '", "Microsoft YaHei", "PingFang SC", sans-serif'; }
  function r1(v) { return Math.round(v * 10) / 10; }
  function pt(cx, cy, r, a) { return [cx + Math.cos(a) * r, cy + Math.sin(a) * r]; }
  function hex2rgb(h) {
    h = String(h).replace('#', '');
    if (h.length === 3) h = h.split('').map((c) => c + c).join('');
    return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16)];
  }
  function mix(a, b, t) {
    const A = hex2rgb(a), B = hex2rgb(b);
    const k = Math.max(0, Math.min(1, t));
    return 'rgb(' + A.map((v, i) => Math.round(v + (B[i] - v) * k)).join(',') + ')';
  }
  function T(x, y, text, o) {
    o = o || {};
    const tr = o.rotate ? ' transform="rotate(' + o.rotate + ' ' + r1(x) + ' ' + r1(y) + ')"' : '';
    return '<text x="' + r1(x) + '" y="' + r1(y) + '" font-family="' + esc(fam(o.font))
      + '" font-size="' + o.size + '"' + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + ' fill="' + esc(o.fill || '#333') + '"' + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + tr + '>' + esc(text) + '</text>';
  }
  /* 环形扇区（r0 内半径，r1 外半径） */
  function sectorPath(cx, cy, r0, r1_, a0, a1) {
    const [x0, y0] = pt(cx, cy, r1_, a0), [x1, y1] = pt(cx, cy, r1_, a1);
    const [x2, y2] = pt(cx, cy, r0, a1), [x3, y3] = pt(cx, cy, r0, a0);
    const large = Math.abs(a1 - a0) > Math.PI ? 1 : 0;
    return 'M' + r1(x0) + ' ' + r1(y0)
      + ' A' + r1(r1_) + ' ' + r1(r1_) + ' 0 ' + large + ' 1 ' + r1(x1) + ' ' + r1(y1)
      + ' L' + r1(x2) + ' ' + r1(y2)
      + ' A' + r1(r0) + ' ' + r1(r0) + ' 0 ' + large + ' 0 ' + r1(x3) + ' ' + r1(y3) + ' Z';
  }

  function parse(rows) {
    const out = [];
    (rows || []).forEach((r) => {
      if (!r || !r.length) return;
      const id = String(r[0] == null ? '' : r[0]).trim();
      if (!id || /^(id|pathway|term)$/i.test(id)) return;
      const cat = String(r[1] == null ? '' : r[1]).trim();
      const bg = Number(String(r[2] == null ? '' : r[2]).replace(/,/g, ''));
      const p = Number(String(r[3] == null ? '' : r[3]).replace(/,/g, ''));
      if (!isFinite(bg) || !isFinite(p)) return;
      const has6 = r.length >= 6 && String(r[5] == null ? '' : r[5]).trim() !== '';
      const v5 = Number(String(r[4] == null ? '' : r[4]).replace(/,/g, ''));
      let up = null, down = null, fg;
      if (has6) {
        up = isFinite(v5) ? v5 : 0;
        down = Number(String(r[5]).replace(/,/g, '')) || 0;
        fg = up + down;
      } else {
        fg = isFinite(v5) ? v5 : 0;
      }
      out.push({
        id, cat, bg, p, up, down, fg, ratio: bg > 0 ? fg / bg : 0,
        logp: -Math.log10(Math.max(p, 1e-300)),
      });
    });
    if (!out.length) throw new Error('没有读到有效行：需要至少 4 列（ID、分类、背景数、P）');
    return out;
  }

  function render(data, styleIn) {
    const st = Object.assign({}, DEFAULTS, styleIn || {});
    const W = Math.round(st.width), H = Math.round(st.height);
    let rows = data.slice(0, Math.max(3, st.topN));
    if (!rows.length) return empty(W, H, '没有数据');

    const titleH = st.title ? 34 : 0;
    const cx = W / 2, cy = titleH + (H - titleH) / 2 + 6;
    const R = Math.min(W * 0.40, (H - titleH) * 0.40);

    /* 半径从外到内 */
    const rLab = R * 1.045;
    const ring1 = [R * 0.90, R * 0.965];
    const ring2 = [R * 0.745, R * 0.875];
    const ring3 = [R * 0.545, R * 0.705];
    const ring4 = [R * 0.255, R * 0.455];

    const n = rows.length;
    const gap = Math.min(0.035, (Math.PI * 2) / n * 0.18);
    const span = (Math.PI * 2 - gap * n) / n;
    const start = -Math.PI / 2;

    const maxBg = Math.max.apply(null, rows.map((r) => r.bg));
    const maxFg = Math.max.apply(null, rows.map((r) => r.fg));
    const minLogp = Math.min.apply(null, rows.map((r) => r.logp));
    const maxLogp = Math.max.apply(null, rows.map((r) => r.logp));
    const maxRatio = Math.max.apply(null, rows.map((r) => r.ratio * 1.15));
    const rfStep = 0.1;
    const rfTicks = Math.ceil(maxRatio / rfStep);

    const p = [];
    p.push('<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"></rect>');
    if (st.title) {
      p.push(T(W / 2, 22, st.title, { size: st.titleSize, weight: '600', anchor: 'middle', fill: '#1C2230', font: st.font }));
    }

    rows.forEach((r, i) => {
      const a0 = start + i * (span + gap);
      const a1 = a0 + span;
      const mid = (a0 + a1) / 2;
      const cat = st.catColors[r.cat] || st.otherColor;

      /* 第 1 圈：分类色带 */
      p.push('<path d="' + sectorPath(cx, cy, ring1[0], ring1[1], a0, a1) + '" fill="' + cat
        + '"><title>' + esc(r.id + '（' + r.cat + '）') + '</title></path>');

      /* 标签：沿半径外侧，右半顺时针、左半逆时针翻正 */
      const deg = mid * 180 / Math.PI;
      const flip = deg > 90 && deg < 270;
      const [lx, ly] = pt(cx, cy, rLab, mid);
      p.push(T(lx, ly, r.id, {
        size: st.labelSize, fill: '#3A4252', font: st.font,
        anchor: flip ? 'end' : 'start',
        rotate: flip ? deg + 180 : deg,
      }));

      /* 第 2 圈：背景基因数（长度 ∝ 数量），颜色 = -log10(P) */
      const t2 = (r.bg / maxBg) * span * 0.94 + span * 0.04;
      const b0 = a0 + span * 0.03;
      const bgColor = mix(st.pLow, st.pHigh,
        maxLogp === minLogp ? 0.6 : 1 - (r.logp - minLogp) / (maxLogp - minLogp));
      p.push('<path d="' + sectorPath(cx, cy, ring2[0], ring2[1], b0, b0 + t2) + '" fill="' + bgColor
        + '" stroke="#FFFFFF" stroke-width="0.6"><title>'
        + esc(r.id + '：背景 ' + r.bg + '，p=' + r.p) + '</title></path>');
      if (st.showBgText && span > 0.12) {
        const [tx, ty] = pt(cx, cy, (ring2[0] + ring2[1]) / 2, b0 + t2 / 2);
        p.push(T(tx, ty, String(r.bg), {
          size: Math.max(6, st.labelSize - 2), fill: '#FFFFFF', anchor: 'middle', font: st.font, weight: '600',
          rotate: (b0 + t2 / 2) * 180 / Math.PI + 90,
        }));
      }

      /* 第 3 圈：上调/下调比例 或 前景基因数 */
      if (st.split && r.up != null && (r.up + r.down) > 0) {
        const total = r.up + r.down;
        const wUp = span * 0.92 * (r.up / total);
        const u0 = a0 + span * 0.04;
        if (r.up > 0) {
          p.push('<path d="' + sectorPath(cx, cy, ring3[0], ring3[1], u0, u0 + wUp) + '" fill="' + st.upColor
            + '"><title>' + esc(r.id + ' 上调 ' + r.up) + '</title></path>');
        }
        if (r.down > 0) {
          p.push('<path d="' + sectorPath(cx, cy, ring3[0], ring3[1], u0 + wUp, u0 + span * 0.92) + '" fill="' + st.downColor
            + '"><title>' + esc(r.id + ' 下调 ' + r.down) + '</title></path>');
        }
        if (span > 0.16) {
          /* 数字放在 ring3 与 ring4 之间的空隙里，沿弧线方向排（不要径向，径向会压到环形色块） */
          const rr = ring3[1] + (ring2[0] - ring3[1]) * 0.52;
          const fs = Math.max(6, st.labelSize - 2.5);
          const put = (ang, txt, col) => {
            const [x, y] = pt(cx, cy, rr, ang);
            const deg = ang * 180 / Math.PI;
            const flip = deg > 90 && deg < 270;
            p.push(T(x, y + fs * 0.34, txt, {
              size: fs, fill: col, anchor: 'middle', font: st.font,
              rotate: flip ? deg + 180 : deg,
            }));
          };
          if (r.up > 0 && wUp > span * 0.10) put(u0 + wUp / 2, String(r.up), st.upColor);
          if (r.down > 0 && (span * 0.92 - wUp) > span * 0.10) {
            put(u0 + wUp + (span * 0.92 - wUp) / 2, String(r.down), '#8E5FA8');
          }
        }
      } else {
        const w = (r.fg / Math.max(maxFg, 1)) * span * 0.92;
        p.push('<path d="' + sectorPath(cx, cy, ring3[0], ring3[1], a0 + span * 0.04, a0 + span * 0.04 + w)
          + '" fill="' + st.fgColor + '"><title>' + esc(r.id + ' 前景 ' + r.fg) + '</title></path>');
        if (st.showBgText && span > 0.14) {
          const [tx, ty] = pt(cx, cy, (ring3[0] + ring3[1]) / 2, a0 + span * 0.04 + w / 2);
          p.push(T(tx, ty, String(r.fg), {
            size: Math.max(6, st.labelSize - 2), fill: '#5B2B6B', anchor: 'middle', font: st.font,
          }));
        }
      }

      /* 第 4 圈：RichFactor 极坐标柱（0.1 一格） */
      const hMax = ring4[1] - ring4[0];
      const hgt = Math.min(1, r.ratio / (rfTicks * rfStep)) * hMax;
      p.push('<path d="' + sectorPath(cx, cy, ring4[0], ring4[0] + Math.max(hgt, 0.6), a0 + span * 0.12, a1 - span * 0.12)
        + '" fill="' + cat + '"><title>' + esc(r.id + '：RichFactor=' + r.ratio.toFixed(3))
        + '（' + r.fg + '/' + r.bg + '）</title></path>');
    });

    /* 第 4 圈的刻度：只在 ring4 外缘画 0.1 一格的短刻度，不打数字（数字会挤到中心） */
    const aTick = start + span + gap * 0.5;
    for (let k = 0; k <= rfTicks; k++) {
      const rr = ring4[0] + (k / rfTicks) * (ring4[1] - ring4[0]);
      const [tx0, ty0] = pt(cx, cy, rr, aTick - 0.015);
      const [tx1, ty1] = pt(cx, cy, rr, aTick - 0.055);
      p.push('<line x1="' + r1(tx0) + '" y1="' + r1(ty0) + '" x2="' + r1(tx1) + '" y2="' + r1(ty1)
        + '" stroke="#B9C2D2" stroke-width="0.7"></line>');
    }
    p.push(T(cx, cy - 3, 'RichFactor', { size: Math.max(6.5, st.labelSize - 1), anchor: 'middle', fill: '#4A5262', font: st.font, weight: '600' }));
    p.push(T(cx, cy + 9, '0 – ' + (rfTicks * rfStep).toFixed(1) + '（每格 ' + rfStep + '）', {
      size: Math.max(5.5, st.labelSize - 3), anchor: 'middle', fill: '#8B94A5', font: st.font,
    }));

    /* 图例：分类色 + -log10(P) 色带 + 上下调 */
    const lx = W - 122;
    let ly = titleH + 26;
    Object.keys(st.catColors).forEach((k) => {
      p.push('<rect x="' + lx + '" y="' + (ly - 8) + '" width="9" height="9" fill="' + st.catColors[k] + '"/>');
      p.push(T(lx + 14, ly, k, { size: st.labelSize, fill: '#4A5262', font: st.font }));
      ly += 15;
    });
    ly += 10;
    p.push(T(lx, ly, '-log10(P)', { size: st.labelSize - 1, fill: '#4A5262', font: st.font }));
    const gh = 60;
    for (let i = 0; i < gh; i += 2) {
      const t = i / gh;                        // 上=小 p（深）
      p.push('<rect x="' + lx + '" y="' + (ly + 5 + i) + '" width="9" height="2" fill="'
        + mix(st.pHigh, st.pLow, t) + '"></rect>');
    }
    p.push(T(lx + 14, ly + 9, maxLogp.toFixed(1), { size: st.labelSize - 2.5, fill: '#7B8496', font: st.font }));
    p.push(T(lx + 14, ly + 5 + gh, minLogp.toFixed(1), { size: st.labelSize - 2.5, fill: '#7B8496', font: st.font }));
    ly += gh + 26;
    if (st.split) {
      p.push('<rect x="' + lx + '" y="' + (ly - 8) + '" width="9" height="9" fill="' + st.upColor + '"/>');
      p.push(T(lx + 14, ly, 'Up', { size: st.labelSize, fill: '#4A5262', font: st.font }));
      ly += 15;
      p.push('<rect x="' + lx + '" y="' + (ly - 8) + '" width="9" height="9" fill="' + st.downColor + '"/>');
      p.push(T(lx + 14, ly, 'Down', { size: st.labelSize, fill: '#4A5262', font: st.font }));
    } else {
      p.push('<rect x="' + lx + '" y="' + (ly - 8) + '" width="9" height="9" fill="' + st.fgColor + '"/>');
      p.push(T(lx + 14, ly, '前景基因数', { size: st.labelSize, fill: '#4A5262', font: st.font }));
    }

    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H + '" viewBox="0 0 ' + W + ' ' + H
      + '" font-family="' + esc(fam(st.font)) + '">' + p.join('') + '</svg>';
  }

  function empty(W, H, msg) {
    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H + '">'
      + '<rect width="' + W + '" height="' + H + '" fill="#fff"/>'
      + '<text x="' + W / 2 + '" y="' + H / 2 + '" text-anchor="middle" font-size="13" fill="#8b94a5">' + esc(msg) + '</text></svg>';
  }

  function tableCsv(data) {
    const head = ['ID', 'category', 'background', 'pvalue', 'foreground', 'up', 'down', 'RichFactor', 'minus_log10_p'];
    const body = data.map((r) => [r.id, r.cat, r.bg, r.p, r.fg,
      r.up == null ? '' : r.up, r.down == null ? '' : r.down,
      r.ratio.toFixed(4), r.logp.toFixed(3)].join(','));
    return '\ufeff' + [head.join(',')].concat(body).join('\n');
  }

  root.EC = { parse, render, tableCsv, DEFAULTS };
})(typeof window !== 'undefined' ? window : globalThis);
