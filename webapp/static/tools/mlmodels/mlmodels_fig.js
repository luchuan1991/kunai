/* 机器学习模型筛选的两张输出：ROC 叠加图 / 指标表
 *
 * ROC 用阶梯画法（step-after）：每换一个阈值，敏感度不变、特异度降一格，
 * 曲线上就会出现一小段水平线。用直线连点会把这条折线抹成斜线，
 * 让人误以为中间那些阈值真的存在对应的工作点。
 */
(function (root) {
  'use strict';

  const C = {
    ink: '#1c2230', ink2: '#4b5563', mute: '#8b94a5',
    grid: '#eceff4', axis: '#c9d0dd',
  };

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
    return (+v).toFixed(d == null ? 3 : d);
  }

  function tx(x, y, s, o) {
    o = o || {};
    return '<text x="' + x.toFixed(1) + '" y="' + y.toFixed(1) + '" font-size="' + (o.size || 11)
      + '" fill="' + esc(o.fill || C.ink2) + '"' + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + (o.weight ? ' font-weight="' + o.weight + '"' : '') + '>' + esc(s) + '</text>';
  }

  function head(W, H, st, font, titleText) {
    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(font) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="' + esc(st.bg || '#ffffff') + '"/>');
    let top = 10;
    const ts = +st.titleSize || 15;
    const ttl = titleText == null ? st.title : (st.title || titleText);
    if (ttl) {
      out.push(tx(W / 2, top + ts, ttl, {
        size: ts, anchor: 'middle', fill: st.titleColor || C.ink,
        weight: st.titleBold === false ? '' : '700',
      }));
      top += ts + 10;
    }
    if (st.subtitle) {
      out.push(tx(W / 2, top + 10, st.subtitle, { size: 10.5, anchor: 'middle', fill: C.mute }));
      top += 16;
    }
    return { out, top };
  }

  /* ============================ ROC 叠加 ============================ */
  function rocFig(res, data, st) {
    const W = Math.max(440, Math.round(+st.width || 720));
    const H = Math.max(380, Math.round(+st.height || 560));
    const font = famOf(st.font);
    const h = head(W, H, st, font, 'Receiver Operating Characteristic');
    const out = h.out;

    const leftW = 68, rightW = 18;
    const top = h.top + 10;
    const bottom = 62;
    const plotW = W - leftW - rightW;
    const plotH = H - top - bottom;
    const sx = (v) => leftW + v * plotW;
    const sy = (v) => top + plotH - v * plotH;
    const fs = +st.axisSize || 10;

    // 网格与刻度
    const ticks = [0, 0.2, 0.4, 0.6, 0.8, 1];
    ticks.forEach((v) => {
      out.push('<line x1="' + sx(v).toFixed(1) + '" y1="' + top + '" x2="' + sx(v).toFixed(1) + '" y2="'
        + (top + plotH) + '" stroke="' + C.grid + '"/>');
      out.push(tx(sx(v), top + plotH + 15, v.toFixed(1), { size: fs, anchor: 'middle', fill: C.mute }));
      out.push('<line x1="' + leftW + '" y1="' + sy(v).toFixed(1) + '" x2="' + (leftW + plotW) + '" y2="'
        + sy(v).toFixed(1) + '" stroke="' + C.grid + '"/>');
      out.push(tx(leftW - 8, sy(v) + 3.5, v.toFixed(1), { size: fs, anchor: 'end', fill: C.mute }));
    });

    // 对角参考线：随机猜的水平
    out.push('<line x1="' + sx(0) + '" y1="' + sy(0) + '" x2="' + sx(1) + '" y2="' + sy(1)
      + '" stroke="#b9c1cd" stroke-dasharray="5 4"/>');
    if (st.showDiagonalText !== false) {
      out.push(tx(sx(0.52), sy(0.52) - 6, '随机猜测', { size: 9, fill: '#a8b0bd', anchor: 'middle' }));
    }

    const lw = Math.max(1, Math.min(3, +st.lineWidth || 1.8));
    res.rows.forEach((r) => {
      const fpr = r.roc.fpr, tpr = r.roc.tpr;
      let d = 'M' + sx(fpr[0]).toFixed(1) + ',' + sy(tpr[0]).toFixed(1);
      for (let i = 1; i < fpr.length; i++) {
        d += 'L' + sx(fpr[i]).toFixed(1) + ',' + sy(tpr[i - 1]).toFixed(1)
          + 'L' + sx(fpr[i]).toFixed(1) + ',' + sy(tpr[i]).toFixed(1);
      }
      out.push('<path d="' + d + '" fill="none" stroke="' + esc(r.color) + '" stroke-width="' + lw
        + '" stroke-linejoin="miter"><title>' + esc(r.label + '  AUC=' + r.auc.toFixed(4)) + '</title></path>');
    });

    // 轴
    out.push('<line x1="' + leftW + '" y1="' + (top + plotH) + '" x2="' + (leftW + plotW) + '" y2="'
      + (top + plotH) + '" stroke="' + C.axis + '"/>');
    out.push('<line x1="' + leftW + '" y1="' + top + '" x2="' + leftW + '" y2="' + (top + plotH)
      + '" stroke="' + C.axis + '"/>');
    out.push(tx(leftW + plotW / 2, H - 14, st.xLabel || '1-Specificity(False positive rate)', {
      size: fs + 1, anchor: 'middle', fill: C.ink2,
    }));
    out.push('<text transform="translate(16,' + (top + plotH / 2).toFixed(1) + ') rotate(-90)" font-size="'
      + (fs + 1) + '" text-anchor="middle" fill="' + C.ink2 + '">Sensitivity(True positive rate)</text>');

    // 图例：右下角，按 AUC 降序，与线同序
    if (st.showLegend !== false) {
      const lines = res.rows.map((r) => ({
        text: (st.legendCn ? r.cn : r.label) + '(AUC = ' + (st.aucDigits === 3 ? r.auc.toFixed(3) : r.auc.toFixed(4)) + ')',
        color: r.color,
      }));
      const ls = +st.legendSize || 9.5;
      const boxW = Math.max.apply(null, lines.map((l) => textW(l.text, ls))) + 26;
      const boxH = lines.length * (ls + 6) + 10;
      let bx = W - rightW - boxW - 4;
      let by = top + plotH - boxH - 6;
      if (st.legendPos === 'bottom') { bx = leftW + plotW * 0.42; by = top + 8; }
      lines.forEach((l, i) => {
        const y = by + 8 + i * (ls + 6);
        out.push('<line x1="' + bx.toFixed(1) + '" y1="' + (y + 3.5).toFixed(1) + '" x2="'
          + (bx + 16).toFixed(1) + '" y2="' + (y + 3.5).toFixed(1) + '" stroke="' + esc(l.color)
          + '" stroke-width="' + Math.min(2.4, lw + 0.2) + '"/>');
        out.push(tx(bx + 20, y + 7, l.text, { size: ls, fill: C.ink2 }));
      });
    }

    if (st.showNote !== false) {
      out.push(tx(leftW, H - 4, data.n + ' 样本 × ' + data.p + ' 特征，' + res.K + ' 折分层交叉验证；'
        + 'AUC 由折外概率计算', { size: 8.5, fill: C.mute }));
    }
    out.push('</svg>');
    return out.join('');
  }

  /* ============================ 指标表 ============================ */
  function tableFig(res, data, st) {
    const W = Math.max(520, Math.round(+st.width || 760));
    const rowH = Math.max(18, Math.min(30, +st.rowH || 24));
    const nRow = res.rows.length + 1;
    const H = Math.max(200, Math.round(+st.height || (86 + nRow * rowH + 54)));
    const font = famOf(st.font);
    const h = head(W, H, st, font, '模型性能指标');
    const out = h.out;

    const cols = [
      { key: 'label', title: '模型', w: 0.34, align: 'start' },
      { key: 'auc', title: 'AUC', w: 0.12, align: 'end' },
      { key: 'acc', title: '准确率', w: 0.12, align: 'end' },
      { key: 'sens', title: '敏感度', w: 0.12, align: 'end' },
      { key: 'spec', title: '特异度', w: 0.12, align: 'end' },
      { key: 'thr', title: '最佳阈值', w: 0.10, align: 'end' },
      { key: 'f1', title: 'F1', w: 0.10, align: 'end' },
    ];
    const x0 = 20, tableW = W - 40;
    const colX = [];
    let acc = x0;
    cols.forEach((c) => { colX.push(acc); acc += tableW * c.w; });
    const y0 = h.top + 6;
    const fs = +st.labelSize || 11;

    out.push('<rect x="' + x0 + '" y="' + y0 + '" width="' + tableW + '" height="' + (rowH + 4)
      + '" fill="#f2f5fa"/>');
    cols.forEach((c, i) => {
      const px = c.align === 'end' ? colX[i] + tableW * c.w - 8 : colX[i] + 8;
      out.push(tx(px, y0 + rowH - 2, c.title, {
        size: fs - 0.5, fill: C.ink, weight: '600', anchor: c.align,
      }));
    });

    let y = y0 + rowH + 4;
    res.rows.forEach((r, i) => {
      if (i % 2 === 1) {
        out.push('<rect x="' + x0 + '" y="' + y + '" width="' + tableW + '" height="' + rowH
          + '" fill="#fafbfd"/>');
      }
      const vals = [r.label, r.auc.toFixed(4), r.acc.toFixed(3), r.sens.toFixed(3),
        r.spec.toFixed(3), r.thr.toFixed(2), r.f1.toFixed(3)];
      vals.forEach((v, j) => {
        const c = cols[j];
        const px = c.align === 'end' ? colX[j] + tableW * c.w - 8 : colX[j] + 8;
        let fill = C.ink2;
        if (j === 0) {
          fill = C.ink;
          out.push('<circle cx="' + (colX[0] + 12) + '" cy="' + (y + rowH / 2) + '" r="3.4" fill="'
            + esc(r.color) + '"/>');
        }
        if (j === 1 && i === 0) fill = '#1F7A3D';
        out.push(tx(px + (j === 0 ? 10 : 0), y + rowH - 7, v, {
          size: fs, anchor: c.align, fill,
          weight: (j === 1 && i === 0) ? '700' : '',
        }));
      });
      y += rowH;
    });

    out.push('<line x1="' + x0 + '" y1="' + (y0 + rowH + 4) + '" x2="' + (x0 + tableW) + '" y2="'
      + (y0 + rowH + 4) + '" stroke="#c9d0dd"/>');
    out.push(tx(x0, y + 20, '准确率按 0.5 阈值；敏感度/特异度按 Youden 指数（敏感度+特异度−1 最大）'
      + '对应的阈值，该阈值写在「最佳阈值」列。', { size: 8.8, fill: C.mute }));
    out.push(tx(x0, y + 34, data.n + ' 样本 × ' + data.p + ' 特征，' + res.K
      + ' 折分层交叉验证的折外预测；正类 = ' + data.levels[1], { size: 8.8, fill: C.mute }));
    out.push('</svg>');
    return out.join('');
  }

  root.MLMF = { rocFig, tableFig, fmt };
})(typeof globalThis !== 'undefined' ? globalThis : this);
