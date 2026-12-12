/* XGBoost 特征筛选：Top N 条形图 + 全部特征表
 *
 * 版式照原卡片：横条、左侧基因名、横轴是重要性、标题带 top N。
 * 条色沿用原图的粉彩轮换色，换配色在「图形颜色」里。
 */
(function (root) {
  'use strict';

  const C = { ink: '#1c2230', ink2: '#4b5563', mute: '#8b94a5', axis: '#c9d0dd', grid: '#eef1f7' };
  /* 原卡片那套粉彩：紫 / 灰 / 粉 / 绿 / 橙 / 蓝 / 珊瑚 / 淡紫 / 米黄 / 青 */
  const PAL = ['#B07AC8', '#C9C9C9', '#F4B8D8', '#A8D08D', '#F4B183',
    '#6FA8C8', '#E8735A', '#B3AED6', '#F7F0A8', '#7FC8BF'];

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

  function fmt(v, d) {
    if (!isFinite(v)) return '—';
    const s = Math.abs(v) >= 1000 ? v.toFixed(0) : (+v).toFixed(d == null ? 3 : d);
    return s.replace(/(\.\d*?)0+$/, '$1').replace(/\.$/, '');
  }

  function tx(x, y, s, o) {
    const op = o || {};
    return '<text x="' + (+x).toFixed(1) + '" y="' + (+y).toFixed(1) + '" font-size="'
      + (op.size || 10) + '" fill="' + (op.fill || C.ink) + '"'
      + (op.anchor ? ' text-anchor="' + op.anchor + '"' : '')
      + (op.weight ? ' font-weight="' + op.weight + '"' : '')
      + (op.rotate ? ' transform="rotate(' + op.rotate + ' ' + (+x).toFixed(1) + ' ' + (+y).toFixed(1) + ')"' : '')
      + ' font-family="' + (op.font || famOf()) + '"'
      + '>' + esc(s) + '</text>';
  }

  function ticksIn(lo, hi, count) {
    if (!isFinite(lo) || !isFinite(hi) || hi <= lo) return [lo];
    const raw = (hi - lo) / Math.max(1, count);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const n = raw / mag;
    const step = (n <= 1 ? 1 : n <= 2 ? 2 : n <= 5 ? 5 : 10) * mag;
    const out = [];
    for (let v = Math.ceil(lo / step) * step; v <= hi + step * 1e-9; v += step) out.push(+v.toFixed(10));
    return out;
  }

  function tickDec(ticks) {
    const step = ticks.length > 1 ? Math.abs(ticks[1] - ticks[0]) : 1;
    return Math.max(0, Math.min(4, -Math.floor(Math.log10(step) + 1e-9)));
  }

  function head(W, H, st, defTitle) {
    const font = famOf(st.font);
    const out = [];
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="' + (st.bg || '#ffffff') + '"/>');
    const ts = +(st.titleSize || 15);
    let top = 14;
    const ttl = st.title === '' ? '' : (st.title || defTitle || '');
    if (ttl) {
      out.push(tx(W / 2, top + ts * 0.85, ttl, {
        size: ts, anchor: 'middle', fill: st.titleColor || C.ink,
        weight: st.titleBold === false ? '' : '600', font,
      }));
      top += ts + 8;
    }
    if (st.subtitle) {
      out.push(tx(W / 2, top + 9, st.subtitle, { size: 10.5, anchor: 'middle', fill: C.mute, font }));
      top += 18;
    }
    return { out, top, font };
  }

  function wrap(W, H, out) {
    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H + '" viewBox="0 0 '
      + W + ' ' + H + '" font-family="' + famOf() + '">' + out.join('') + '</svg>';
  }

  const LABEL = { gain: 'Gain', cover: 'Cover', weight: 'Weight' };

  /* ============================ 图1：Top N 条形图 ============================ */
  function barFig(fr, st0) {
    const st = st0 || {};
    const font = famOf(st.font);
    const axisSize = +(st.axisSize || 10);
    const items = fr.top.slice();
    /* 默认最大的在最上面；勾「从下往上」后改成升序（与部分 R 图习惯一致） */
    items.sort((a, b) => (st.flip ? a.value - b.value : b.value - a.value));

    const W = Math.max(420, Math.round(+st.width || 720));
    const wantH = Math.round(+st.height || 460);
    const nItems = Math.max(1, items.length);
    const probeTop = 14 + (st.showTitle === false ? 0 : (+(st.titleSize || 15) + 8)) + (st.subtitle ? 18 : 0);
    const rowH = Math.max(22, Math.min(46, (wantH - probeTop - 84) / nItems));
    const natural = probeTop + nItems * rowH + 84;
    const H = Math.round(Math.max(natural, Math.min(wantH, natural * 1.5)));

    /* 参数页写的是「留空 = Top N gene in XGBoost」，所以空标题要落到默认文案；
     * 真要一张无标题的图，用 showTitle 关掉。 */
    const ttl = st.showTitle === false ? '' : (st.title || ('Top ' + items.length + ' gene in XGBoost'));
    const h = head(W, H, Object.assign({}, st, { title: ttl }), ttl);
    const out = h.out;

    const leftW = Math.max(64, Math.max.apply(null, items.map((r) => textW(r.name, axisSize + 0.5))) + 16);
    const x0 = leftW;
    const plotW = W - leftW - (st.showValue === false ? 22 : 62);
    const blockH = nItems * rowH;
    const y0 = h.top + 12 + Math.max(0, (H - h.top - 84 - blockH) / 2);

    const vmax = Math.max.apply(null, items.map((r) => r.value)) * 1.06 || 1;
    const xt = ticksIn(0, vmax, 5);
    const xd = tickDec(xt);
    const sx = (v) => x0 + (v / vmax) * plotW;

    xt.forEach((v) => {
      out.push('<line x1="' + sx(v).toFixed(1) + '" y1="' + y0 + '" x2="' + sx(v).toFixed(1) + '" y2="'
        + (y0 + blockH) + '" stroke="' + C.grid + '"/>');
      out.push(tx(sx(v), y0 + blockH + 15, v.toFixed(xd), {
        size: axisSize, anchor: 'middle', fill: C.mute, font,
      }));
    });

    items.forEach((r, i) => {
      const y = y0 + i * rowH;
      const bh = Math.min(rowH * 0.78, 30);
      const w = (r.value / vmax) * plotW;
      const col = (st.colors && st.colors[i]) || PAL[i % PAL.length];
      out.push('<rect x="' + x0 + '" y="' + (y + (rowH - bh) / 2).toFixed(1) + '" width="'
        + Math.max(0.8, w).toFixed(1) + '" height="' + bh.toFixed(1) + '" fill="' + col
        + '" fill-opacity="' + (st.barAlpha == null ? 0.95 : +st.barAlpha) + '"><title>'
        + esc(r.name + '：' + LABEL[fr.type] + ' ' + fmt(r.value, 4) + '（占比 '
          + (r.share * 100).toFixed(1) + '%，分裂 ' + r.weight + ' 次）') + '</title></rect>');
      out.push(tx(x0 - 8, y + rowH / 2 + 3.6, r.name, {
        size: axisSize + 0.5, anchor: 'end', fill: st.labelColor || C.ink, font,
      }));
      if (st.showValue !== false) {
        out.push(tx(Math.min(x0 + w + 6, W - 30), y + rowH / 2 + 3.6, fmt(r.value, 3), {
          size: axisSize - 0.5, fill: C.ink2, font,
        }));
      }
    });

    out.push('<line x1="' + x0 + '" y1="' + y0 + '" x2="' + x0 + '" y2="' + (y0 + blockH)
      + '" stroke="' + C.axis + '"/>');
    /* 底部轴线：只画刻度文字会像飘在空中 */
    out.push('<line x1="' + x0 + '" y1="' + (y0 + blockH) + '" x2="' + (x0 + plotW) + '" y2="'
      + (y0 + blockH) + '" stroke="' + C.axis + '"/>');
    out.push(tx(x0 + plotW / 2, y0 + blockH + 34, st.xLabel || LABEL[fr.type], {
      size: axisSize + 0.5, anchor: 'middle', fill: C.ink2, font,
    }));
    if (st.showNote !== false) {
      out.push(tx(12, H - 6, '条长 = 该特征在所有树里的 ' + LABEL[fr.type] + ' 累计（Top '
        + items.length + ' / 共 ' + fr.ranked.length + ' 个特征）；悬停可看占比与分裂次数', {
        size: 8.8, fill: C.mute, font,
      }));
    }
    return wrap(W, H, out);
  }

  /* ============================ 图2：全部特征表 ============================ */
  function tableFig(fr, st0) {
    const st = st0 || {};
    const font = famOf(st.font);
    const fs = +(st.valueSize || 10);
    const rowH = Math.max(18, fs + 8);
    const W = Math.max(480, Math.round(+st.width || 680));
    const rows = fr.ranked;
    const nRow = Math.min(rows.length, 40);
    const headH = (+(st.titleSize || 15) + 10) + (st.subtitle ? 18 : 0);
    const H = Math.round(Math.max(260, 44 + headH + (rowH + 2) + nRow * rowH + 46));
    const ttl2 = st.showTitle === false ? '' : (st.title || 'XGBoost feature importance');
    const h = head(W, H, Object.assign({}, st, { title: ttl2 }), ttl2);
    const out = h.out;

    const x0 = 16;
    const y0 = h.top + 8;
    const colW = [W * 0.06, W * 0.30, W * 0.17, W * 0.17, W * 0.12, W * 0.12];
    const totalW = colW.reduce((a, b) => a + b, 0);
    const cols = ['#', '特征', 'Gain', 'Cover', '分裂次数', '占比'];

    out.push('<rect x="' + x0 + '" y="' + y0 + '" width="' + totalW + '" height="' + (rowH + 2)
      + '" fill="#f2f5fa"/>');
    let cx = x0;
    cols.forEach((c, i) => {
      out.push(tx(i === 0 ? cx + 10 : cx + colW[i] - 8, y0 + rowH - 3, c, {
        size: fs - 0.5, fill: C.ink, weight: '600', font,
        anchor: i === 0 ? 'start' : 'end',
      }));
      cx += colW[i];
    });

    for (let k = 0; k < nRow; k++) {
      const r = rows[k];
      const y = y0 + rowH + 2 + k * rowH;
      if (k % 2 === 1) {
        out.push('<rect x="' + x0 + '" y="' + y.toFixed(1) + '" width="' + totalW + '" height="' + rowH
          + '" fill="#fafbfd"/>');
      }
      const col = k < fr.topN ? ((st.colors && st.colors[k]) || PAL[k % PAL.length]) : null;
      if (col) {
        out.push('<rect x="' + (x0 + 3) + '" y="' + (y + rowH / 2 - 3) + '" width="4" height="6" fill="'
          + col + '"/>');
      }
      out.push(tx(x0 + 10, y + rowH - 3, String(r.rank), { size: fs, fill: C.ink2, font }));
      out.push(tx(x0 + colW[0] + colW[1] - 8, y + rowH - 3, r.name, {
        size: fs, fill: C.ink, font, anchor: 'end', weight: k < fr.topN ? '600' : '',
      }));
      out.push(tx(x0 + colW[0] + colW[1] + colW[2] - 8, y + rowH - 3, fmt(r.gain, 3), {
        size: fs, fill: C.ink2, font, anchor: 'end',
      }));
      out.push(tx(x0 + colW[0] + colW[1] + colW[2] + colW[3] - 8, y + rowH - 3, fmt(r.cover, 1), {
        size: fs, fill: C.ink2, font, anchor: 'end',
      }));
      out.push(tx(x0 + colW[0] + colW[1] + colW[2] + colW[3] + colW[4] - 8, y + rowH - 3, String(r.weight), {
        size: fs, fill: C.ink2, font, anchor: 'end',
      }));
      out.push(tx(x0 + totalW - 8, y + rowH - 3, (r.share * 100).toFixed(1) + '%', {
        size: fs, fill: C.ink2, font, anchor: 'end',
      }));
    }

    if (rows.length > nRow) {
      out.push(tx(x0 + 10, y0 + rowH + 2 + nRow * rowH + rowH - 4,
        '⋯ 另有 ' + (rows.length - nRow) + ' 个特征未显示（完整清单请导出 CSV）', { size: fs - 0.5, fill: C.mute, font }));
    }
    if (st.showNote !== false) {
      out.push(tx(x0 + 10, H - 6, '加粗的是入选的 Top ' + fr.topN + '；'
        + 'Gain 与 Cover 常排序不同，写文章时应说明以哪一个为准', { size: 8.8, fill: C.mute, font }));
    }
    return wrap(W, H, out);
  }

  root.XGBFSF = { barFig, tableFig, PAL, fmt, esc };
}(typeof window !== 'undefined' ? window : globalThis));
