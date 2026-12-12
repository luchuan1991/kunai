/* 随机森林（回归）：交叉验证特征重要性 + 预测-实际散点
 *
 * 图1 照原卡片：横条 + 误差线（折间 SD）+ 名字前的显著性星号。
 * G 这类"一枝独秀"的特征会把坐标轴拉到几百，其余特征挤成一条线，
 * 所以默认对超长条做截断（带断口标记 + 真值写在条末），可在图形设置里关掉。
 */
(function (root) {
  'use strict';

  const C = { ink: '#1c2230', ink2: '#4b5563', mute: '#8b94a5', axis: '#c9d0dd', grid: '#eef1f7' };
  const BAR = '#F0437B';      // 原图那种洋红
  const DOT = '#F2A65A';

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
    const s = Math.abs(v) >= 1000 ? v.toFixed(0) : (+v).toFixed(d == null ? 2 : d);
    return s.replace(/(\.\d*?)0+$/, '$1').replace(/\.$/, '');
  }

  function tx(x, y, s, o) {
    const op = o || {};
    return '<text x="' + (+x).toFixed(1) + '" y="' + (+y).toFixed(1) + '" font-size="'
      + (op.size || 10) + '" fill="' + (op.fill || C.ink) + '"'
      + (op.anchor ? ' text-anchor="' + op.anchor + '"' : '')
      + (op.weight ? ' font-weight="' + op.weight + '"' : '')
      + (op.style ? ' font-style="' + op.style + '"' : '')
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
    return Math.max(0, Math.min(3, -Math.floor(Math.log10(step) + 1e-9)));
  }

  function head(W, H, st, defTitle) {
    const font = famOf(st.font);
    const out = [];
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="' + (st.bg || '#ffffff') + '"/>');
    const ts = +(st.titleSize || 15);
    let top = 14;
    const ttl = st.showTitle === false ? '' : (st.title || defTitle || '');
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

  /* ============================ 图1：交叉验证特征重要性 ============================ */
  function impFig(res, st0) {
    const st = st0 || {};
    const font = famOf(st.font);
    const axisSize = +(st.axisSize || 10);
    const items = res.stats.slice();
    items.sort((a, b) => (st.flip ? a.mean - b.mean : b.mean - a.mean));

    const W = Math.max(440, Math.round(+st.width || 720));
    const wantH = Math.round(+st.height || 500);
    const nItems = Math.max(1, items.length);
    const probeTop = 14 + (st.showTitle === false ? 0 : (+(st.titleSize || 15) + 8)) + (st.subtitle ? 18 : 0);
    const rowH = Math.max(22, Math.min(46, (wantH - probeTop - 88) / nItems));
    const natural = probeTop + nItems * rowH + 88;
    const H = Math.round(Math.max(natural, Math.min(wantH, natural * 1.5)));
    const h = head(W, H, st, '交叉验证特征重要性');
    const out = h.out;

    /* 名字前带星号：(***)G 这种写法与原卡片一致 */
    const labels = items.map((r) => '(' + (r.star || 'ns') + ')' + r.name);
    const leftW = Math.max(64, Math.max.apply(null, labels.map((s) => textW(s, axisSize + 0.5))) + 14);
    const x0 = leftW;
    const plotW = W - leftW - (st.showValue === false ? 24 : 74);
    const blockH = nItems * rowH;
    const y0 = h.top + 12 + Math.max(0, (H - h.top - 88 - blockH) / 2);

    /* 轴范围：负数要留地方；超长条默认截断，否则其余特征全挤成一条线 */
    const maxV = Math.max.apply(null, items.map((r) => r.mean));
    const second = items.length > 1 ? items[1].mean : 0;
    const minV = Math.min(0, Math.min.apply(null, items.map((r) => r.mean)));
    let cap = maxV;
    let clipped = false;
    if (st.clip !== false) {
      cap = Math.min(maxV, Math.max(second * 5, 10));
      if (cap < maxV - 1e-9) clipped = true;
    }
    const lo = minV < 0 ? minV * 1.12 : 0;
    const hi = cap * 1.04 || 1;
    const sx = (v) => x0 + ((v - lo) / (hi - lo)) * plotW;

    const xt = ticksIn(lo, hi, 5);
    const xd = tickDec(xt);
    xt.forEach((v) => {
      out.push('<line x1="' + sx(v).toFixed(1) + '" y1="' + y0 + '" x2="' + sx(v).toFixed(1) + '" y2="'
        + (y0 + blockH) + '" stroke="' + (v === 0 ? '#c9d0dd' : C.grid) + '"/>');
      out.push(tx(sx(v), y0 + blockH + 15, v.toFixed(xd), {
        size: axisSize, anchor: 'middle', fill: C.mute, font,
      }));
    });

    const barCol = st.barColor || BAR;
    items.forEach((r, i) => {
      const y = y0 + i * rowH;
      const bh = Math.min(rowH * 0.62, 22);
      const isClip = clipped && r.mean > cap;
      const vEnd = isClip ? cap : r.mean;
      const xA = sx(0), xB = sx(vEnd);
      const xx = Math.min(xA, xB), w = Math.max(0.8, Math.abs(xB - xA));
      out.push('<rect x="' + xx.toFixed(1) + '" y="' + (y + (rowH - bh) / 2).toFixed(1) + '" width="'
        + w.toFixed(1) + '" height="' + bh.toFixed(1) + '" fill="' + (r.color || st.barColor || BAR)
        + '" fill-opacity="' + (st.barAlpha == null ? 0.92 : +st.barAlpha) + '"><title>'
        + esc(r.name + '：' + fmt(r.mean, 2) + '% ± ' + fmt(r.sd, 2) + '（p=' + r.p.toFixed(4) + ' ' + r.star + '）')
        + '</title></rect>');

      /* 误差线：均值 ± SD，两端都夹到 [lo, cap]，避免线跑出绘图区 */
      if (r.sd > 0) {
        const eA = Math.min(Math.max(r.mean - r.sd, lo), cap);
        const eB = Math.min(Math.max(r.mean + r.sd, lo), cap);
        out.push('<line x1="' + sx(eA).toFixed(1) + '" y1="' + (y + rowH / 2).toFixed(1) + '" x2="'
          + sx(eB).toFixed(1) + '" y2="' + (y + rowH / 2).toFixed(1)
          + '" stroke="#5a5560" stroke-width="0.9"/>');
        [eA, eB].forEach((v) => {
          const px = sx(v);
          out.push('<line x1="' + px.toFixed(1) + '" y1="' + (y + rowH / 2 - 4).toFixed(1) + '" x2="'
            + px.toFixed(1) + '" y2="' + (y + rowH / 2 + 4).toFixed(1) + '" stroke="#5a5560" stroke-width="0.9"/>');
        });
      }

      /* 断口标记：两条斜线压在条的末端，提示"真实值比画出来的长" */
      if (isClip) {
        const bx = sx(cap);
        out.push('<path d="M' + (bx - 5).toFixed(1) + ' ' + (y + rowH / 2 - 6).toFixed(1)
          + 'l5 12M' + (bx + 1).toFixed(1) + ' ' + (y + rowH / 2 - 6).toFixed(1)
          + 'l5 12" stroke="#ffffff" stroke-width="2"/>');
        out.push('<path d="M' + (bx - 5).toFixed(1) + ' ' + (y + rowH / 2 - 6).toFixed(1)
          + 'l5 12M' + (bx + 1).toFixed(1) + ' ' + (y + rowH / 2 - 6).toFixed(1)
          + 'l5 12" stroke="' + (r.color || barCol) + '" stroke-width="1"/>');
      }

      out.push(tx(x0 - 8, y + rowH / 2 + 3.6, labels[i], {
        size: axisSize + 0.5, anchor: 'end', fill: st.labelColor || C.ink, font,
      }));
      if (st.showValue !== false) {
        out.push(tx(Math.min(xB + 6, W - 30), y + rowH / 2 + 3.6, fmt(r.mean, 1), {
          size: axisSize - 0.5, fill: C.ink2, font,
        }));
      }
    });

    out.push('<line x1="' + x0 + '" y1="' + y0 + '" x2="' + x0 + '" y2="' + (y0 + blockH)
      + '" stroke="' + C.axis + '"/>');
    out.push('<line x1="' + x0 + '" y1="' + (y0 + blockH) + '" x2="' + (x0 + plotW) + '" y2="'
      + (y0 + blockH) + '" stroke="' + C.axis + '"/>');
    out.push(tx(x0 + plotW / 2, y0 + blockH + 34, st.xLabel || 'Increase in MSE (%)', {
      size: axisSize + 0.5, anchor: 'middle', fill: C.ink2, font,
    }));

    if (st.showNote !== false) {
      const notes = ['误差线 = ' + res.foldsUsed + ' 折间的 ±SD；星号来自各折均值的 t 检验'
        + '（*** p<0.001，** p<0.01，* p<0.05，ns 不显著）'];
      if (clipped) notes.push('最长一条超出坐标上限（' + fmt(maxV, 1) + '%），已截断并标出真值');
      out.push(tx(12, H - 6, notes.join('；'), { size: 8.6, fill: C.mute, font }));
    }
    return wrap(W, H, out);
  }

  /* ============================ 图2：预测 vs 实际 ============================ */
  function scatterFig(res, st0) {
    const st = st0 || {};
    const font = famOf(st.font);
    const axisSize = +(st.axisSize || 10);
    const W = Math.max(420, Math.round(+st.width || 620));
    const H = Math.max(380, Math.round(+st.height || 560));
    const h = head(W, H, st, '模型预测 R² 散点图');
    const out = h.out;

    const leftW = 62, bottom = axisSize + 46, top = h.top + 16, right = 24;
    const x0 = leftW, y0 = top;
    const plotW = W - leftW - right;
    const plotH = H - top - bottom;

    const yt = res.yTrue, yp = res.yPred;
    let lo = Infinity, hi = -Infinity;
    for (let i = 0; i < yt.length; i++) {
      lo = Math.min(lo, yt[i], yp[i]);
      hi = Math.max(hi, yt[i], yp[i]);
    }
    const pad = (hi - lo) * 0.06 || 0.5;
    lo -= pad; hi += pad;
    const sx = (v) => x0 + ((v - lo) / (hi - lo)) * plotW;
    const sy = (v) => y0 + plotH - ((v - lo) / (hi - lo)) * plotH;

    const tk = ticksIn(lo, hi, 5);
    const td = tickDec(tk);
    tk.forEach((v) => {
      out.push('<line x1="' + sx(v).toFixed(1) + '" y1="' + y0 + '" x2="' + sx(v).toFixed(1) + '" y2="'
        + (y0 + plotH) + '" stroke="' + C.grid + '"/>');
      out.push('<line x1="' + x0 + '" y1="' + sy(v).toFixed(1) + '" x2="' + (x0 + plotW) + '" y2="'
        + sy(v).toFixed(1) + '" stroke="' + C.grid + '"/>');
      out.push(tx(sx(v), y0 + plotH + 15, v.toFixed(td), { size: axisSize, anchor: 'middle', fill: C.mute, font }));
      out.push(tx(x0 - 8, sy(v) + 3.4, v.toFixed(td), { size: axisSize, anchor: 'end', fill: C.mute, font }));
    });

    /* 对角线 y = x */
    const d0 = Math.max(lo, Math.min(hi, lo));
    out.push('<line x1="' + sx(d0).toFixed(1) + '" y1="' + sy(d0).toFixed(1) + '" x2="'
      + sx(hi).toFixed(1) + '" y2="' + sy(hi).toFixed(1) + '" stroke="' + (st.lineColor || '#1c2230')
      + '" stroke-width="1.2"/>');

    const r = +(st.pointSize || 4.4);
    for (let i = 0; i < yt.length; i++) {
      out.push('<circle cx="' + sx(yt[i]).toFixed(1) + '" cy="' + sy(yp[i]).toFixed(1) + '" r="' + r
        + '" fill="' + (st.pointColor || DOT) + '" fill-opacity="' + (st.pointAlpha == null ? 0.86 : +st.pointAlpha)
        + '" stroke="#4a3b2a" stroke-width="0.6"><title>' + esc('实际 ' + fmt(yt[i], 2) + '，预测 ' + fmt(yp[i], 2))
        + '</title></circle>');
    }

    out.push('<line x1="' + x0 + '" y1="' + (y0 + plotH) + '" x2="' + (x0 + plotW) + '" y2="'
      + (y0 + plotH) + '" stroke="' + C.axis + '"/>');
    out.push('<line x1="' + x0 + '" y1="' + y0 + '" x2="' + x0 + '" y2="' + (y0 + plotH)
      + '" stroke="' + C.axis + '"/>');
    out.push(tx(x0 + plotW / 2, H - 14, st.xLabel || 'Actual Outcome', {
      size: axisSize + 1, anchor: 'middle', fill: C.ink2, font,
    }));
    out.push('<text transform="translate(' + (axisSize + 4) + ',' + (y0 + plotH / 2).toFixed(1)
      + ') rotate(-90)" font-size="' + (axisSize + 1) + '" fill="' + C.ink2
      + '" text-anchor="middle" font-family="' + font + '">'
      + esc(st.yLabel || 'Predicted Outcome') + '</text>');

    /* R² 标注放左上（原卡片位置） */
    if (st.showR2 !== false) {
      out.push(tx(x0 + 14, y0 + 24, 'R² = ' + res.r2.toFixed(4), {
        size: +(st.r2Size || 14), fill: C.ink, weight: '600', font,
      }));
      out.push(tx(x0 + 14, y0 + 41, 'RMSE = ' + res.rmse.toFixed(3) + '（折外，n=' + res.nOof + '）', {
        size: 9, fill: C.mute, font,
      }));
    }
    if (st.showNote !== false) {
      out.push(tx(12, H - 2, '每点 = 一个样本的折外预测（该样本未被预测它的树见过）；'
        + '实线是 y = x，点越贴近说明预测越准', { size: 8.6, fill: C.mute, font }));
    }
    return wrap(W, H, out);
  }

  root.RFREGF = { impFig, scatterFig, BAR, fmt, esc };
}(typeof window !== 'undefined' ? window : globalThis));
