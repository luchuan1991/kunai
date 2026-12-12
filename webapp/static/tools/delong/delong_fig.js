/* DeLong 检验热图：下三角 p 值矩阵
 *
 * 版式沿用原卡片：行列都按"最后一个指标在上/左"排，只画下三角；
 * 对角线固定 1；右上角列各指标 AUC，右下角放色标。
 *
 * 颜色方向容易被误读，所以特别说明：本图沿用原卡片的映射——**p 大是红、p 小是蓝**。
 * 也就是说"越蓝越显著"。图形设置里可以把高/中/低三色换掉，或者在说明页提示读者。
 */
(function (root) {
  'use strict';

  const C = { ink: '#1c2230', ink2: '#4b5563', mute: '#8b94a5', axis: '#c9d0dd' };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }

  function famOf(f) {
    const m = {
      Arial: 'Arial, Helvetica, sans-serif',
      Times: "'Times New Roman', Times, serif",
      Georgia: 'Georgia, serif',
      SimHei: "SimHei, 'Microsoft YaHei', sans-serif",
      'Microsoft YaHei': "'Microsoft YaHei', 'PingFang SC', sans-serif",
    };
    return m[f] || m.Arial;
  }

  function textW(s, size) {
    let w = 0;
    const str = String(s == null ? '' : s);
    for (let i = 0; i < str.length; i++) w += str.charCodeAt(i) > 0x2e80 ? size : size * 0.56;
    return w;
  }

  function hex2rgb(h) {
    const s = String(h || '').replace('#', '');
    const v = s.length === 3 ? s.split('').map((c) => c + c).join('') : s;
    const n = parseInt(v, 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  }

  function rgb2hex(a) {
    return '#' + a.map((v) => Math.max(0, Math.min(255, Math.round(v))).toString(16).padStart(2, '0')).join('');
  }

  /* 三停插值：低 → 中 → 高。按 p 值线性取色。 */
  function ramp(lo, mid, hi) {
    const a = hex2rgb(lo), b = hex2rgb(mid), c = hex2rgb(hi);
    return (t) => {
      t = Math.max(0, Math.min(1, t));
      /* 注意别用 v 当插值系数：它同时是颜色数组，v[2] 是蓝色通道（0–255），
       * 拿它当 0–1 的权重会让颜色溢出成黑色。 */
      const from = t < 0.5 ? a : b;
      const to = t < 0.5 ? b : c;
      const k = t < 0.5 ? t / 0.5 : (t - 0.5) / 0.5;
      return rgb2hex([
        from[0] + (to[0] - from[0]) * k,
        from[1] + (to[1] - from[1]) * k,
        from[2] + (to[2] - from[2]) * k,
      ]);
    };
  }

  function luminance(hex) {
    const [r, g, b] = hex2rgb(hex);
    return 0.299 * r + 0.587 * g + 0.114 * b;
  }

  function fmtP(v, d) {
    if (!isFinite(v)) return '—';
    if (v === 1) return '1';
    return (+v).toFixed(d == null ? 4 : d).replace(/(\.\d*?)0+$/, '$1').replace(/\.$/, '');
  }

  function tx(x, y, s, o) {
    o = o || {};
    return '<text x="' + x.toFixed(1) + '" y="' + y.toFixed(1) + '" font-size="' + (o.size || 11)
      + '" fill="' + esc(o.fill || C.ink2) + '"' + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + (o.weight ? ' font-weight="' + o.weight + '"' : '') + '>' + esc(s) + '</text>';
  }

  function fig(res, data, st) {
    const k = res.names.length;
    const W = Math.max(420, Math.round(+st.width || 720));
    const H = Math.max(360, Math.round(+st.height || 540));
    const font = famOf(st.font);
    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(font) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="' + esc(st.bg || '#ffffff') + '"/>');

    const ts = +st.titleSize || 15;
    let top = 10;
    if (st.title !== '') {
      out.push(tx(W / 2, top + ts, st.title || 'DeLong test', {
        size: ts, anchor: 'middle', fill: st.titleColor || C.ink,
        weight: st.titleBold === false ? '' : '700',
      }));
      top += ts + 10;
    }
    if (st.subtitle) {
      out.push(tx(W / 2, top + 10, st.subtitle, { size: 10.5, anchor: 'middle', fill: C.mute }));
      top += 16;
    }

    const labSize = +st.labelSize || 11;
    const valSize = +st.valueSize || 10;
    const dec = st.decimals == null ? 4 : +st.decimals;
    const colOf = ramp(st.colorLow || '#4A86C8', st.colorMid || '#E8D3A0', st.colorHigh || '#C0392B');

    // 行列顺序：与截图一致，最后一个指标排在最上/最左
    const ord = [];
    for (let i = k - 1; i >= 0; i--) ord.push(i);

    const maxLab = Math.max.apply(null, res.names.map((n) => textW(n, labSize)));
    const leftW = Math.min(W * 0.3, maxLab + 16);
    /* 底部要留两行：列标签 + 脚注。只留一行时脚注会压在列标签上 */
    const bottom = labSize + 28;
    const showAuc = st.showAuc !== false;
    const showBar = st.showColorbar !== false;
    const aucLines = res.names.map((n, i) => n + ':AUC=' + res.auc[i].toFixed(4));
    const aucW = showAuc
      ? Math.max.apply(null, aucLines.map((l) => textW(l, +st.aucSize || 11))) + 16
      : 0;
    const barW = showBar ? 34 : 0;
    const rightW = Math.max(aucW, barW) + 12;

    const plotTop = top + 8;
    const availW = W - leftW - rightW;
    const availH = H - plotTop - bottom;
    const cell = Math.max(18, Math.min(availW, availH) / k);
    const gridW = cell * k, gridH = cell * k;
    const gx = leftW + Math.max(0, (availW - gridW) / 2);
    const gy = plotTop + Math.max(0, (availH - gridH) / 2);

    for (let r = 0; r < k; r++) {
      for (let c = 0; c < k; c++) {
        const i = ord[r], j = ord[c];
        if (c > r) {
          /* 上三角留白：填「空白格颜色」，默认与背景同色；
           * 有人喜欢浅灰底让矩阵的三角形轮廓更清楚，所以做成参数。 */
          if (st.blank && st.blank !== (st.bg || '#ffffff')) {
            out.push('<rect x="' + (gx + c * cell).toFixed(1) + '" y="' + (gy + r * cell).toFixed(1)
              + '" width="' + cell.toFixed(1) + '" height="' + cell.toFixed(1) + '" fill="'
              + esc(st.blank) + '"/>');
          }
          continue;
        }
        const p = res.p[i][j];
        const bg = colOf(p);
        const x = gx + c * cell, y = gy + r * cell;
        out.push('<rect x="' + x.toFixed(1) + '" y="' + y.toFixed(1) + '" width="' + cell.toFixed(1)
          + '" height="' + cell.toFixed(1) + '" fill="' + bg + '"><title>'
          + esc(res.names[j] + ' vs ' + res.names[i] + '：p=' + p.toFixed(4)
            + (i === j ? '（自身）' : '，AUC 差 ' + (res.auc[j] - res.auc[i]).toFixed(4)))
          + '</title></rect>');
        const v = i === j ? '1' : fmtP(p, dec);
        out.push(tx(x + cell / 2, y + cell / 2 + valSize * 0.36, v, {
          size: valSize, anchor: 'middle', weight: i === j ? '600' : '',
          fill: luminance(bg) > 150 ? '#2a2f3a' : '#ffffff',
        }));
      }
    }

    // 行标签（左）与列标签（下）
    ord.forEach((idx, r) => {
      out.push(tx(gx - 8, gy + r * cell + cell / 2 + labSize * 0.36, res.names[idx], {
        size: labSize, anchor: 'end', fill: C.ink, weight: '600',
      }));
    });
    ord.forEach((idx, c) => {
      out.push(tx(gx + c * cell + cell / 2, gy + gridH + labSize + 4, res.names[idx], {
        size: labSize, anchor: 'middle', fill: C.ink, weight: '600',
      }));
    });

    /* 右上角：AUC 清单。放在热图右侧、与热图上沿对齐（原卡片的位置），
     * 不与色标抢空间——色标在下、AUC 在上。 */
    const rx = gx + gridW + 14;
    if (showAuc) {
      let y = gy + (st.aucSize || 11);
      aucLines.forEach((line) => {
        out.push(tx(rx, y, line, { size: +st.aucSize || 11, fill: C.ink2 }));
        y += (+st.aucSize || 11) + 5;
      });
    }

    if (showBar) {
      const barH = Math.min(gridH * 0.55, 150);
      const barX = rx;
      /* 色标要压在 AUC 清单下面再留 22px：贴太近时顶部的 "p" 和最后一行 AUC 会叠字 */
      const barY = gy + (showAuc ? aucLines.length * ((+st.aucSize || 11) + 5) + 22 : 0);
      const gradId = 'dlgrad';
      let stops = '';
      for (let s = 0; s <= 10; s++) {
        const t = s / 10;
        stops += '<stop offset="' + t + '" stop-color="' + colOf(t) + '"/>';
      }
      out.push('<defs><linearGradient id="' + gradId + '" x1="0" y1="1" x2="0" y2="0">'
        + stops + '</linearGradient></defs>');
      out.push('<rect x="' + barX + '" y="' + barY + '" width="12" height="' + barH.toFixed(1)
        + '" fill="url(#' + gradId + ')" stroke="#e2e6ee"/>');
      const tickVals = [1, 0.75, 0.5, 0.25, 0];
      tickVals.forEach((v) => {
        const y = barY + barH - v * barH;
        out.push('<line x1="' + (barX + 12) + '" y1="' + y.toFixed(1) + '" x2="' + (barX + 15)
          + '" y2="' + y.toFixed(1) + '" stroke="' + C.axis + '"/>');
        out.push(tx(barX + 18, y + 3, v === 0 ? '0' : String(v), {
          size: Math.max(7.5, valSize - 1), fill: C.mute,
        }));
      });
      if (st.colorbarLabel !== '') {
        out.push(tx(barX - 2, barY - 7, st.colorbarLabel || 'p', { size: 8.5, fill: C.mute }));
      }
    }

    if (st.showNote !== false) {
      out.push(tx(10, H - 5, data.n + ' 例（' + data.posLabel + ' ' + data.nPos + ' / ' + data.negLabel
        + ' ' + data.nNeg + '）；配对 DeLong 检验，对角线为自身', { size: 8.5, fill: C.mute }));
    }
    out.push('</svg>');
    return out.join('');
  }

  root.DELONGF = { fig, fmtP, ramp };
})(typeof globalThis !== 'undefined' ? globalThis : this);
