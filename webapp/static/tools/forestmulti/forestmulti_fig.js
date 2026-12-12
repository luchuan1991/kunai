/* 多列森林图：一列 Variables + 若干个「描述列 + 森林图列」的分组
 *
 * 版式照原卡片：
 *   顶部两行表头（分组名 + 该分组描述列的标题），标题下一条彩色横线；
 *   亚组标题占满整行的浅灰带；数据行白 / 浅灰交替；
 *   每个分组各自一条 log 轴和一条 x=1 的虚线；底部按分组各画一条刻度轴。
 * 各组的效应值量级差别很大（本例一组 0.03–3.8，另一组 0.01–18），
 * 共用一个轴会把点挤在两端，所以每个分组独立刻度。
 */
(function (root) {
  'use strict';

  const C = { ink: '#1c2230', ink2: '#3a3f4a', mute: '#8b94a5', axis: '#c9d0dd', grid: '#eef1f7' };
  const PAL = ['#2E9E8F', '#8E7CC3', '#5B8FF9', '#E49444', '#D65FA0', '#4FB3D9'];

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
    for (let i = 0; i < str.length; i++) w += str.charCodeAt(i) > 0x2e80 ? size : size * 0.55;
    return w;
  }

  function tx(x, y, s, o) {
    const op = o || {};
    return '<text x="' + (+x).toFixed(1) + '" y="' + (+y).toFixed(1) + '" font-size="'
      + (op.size || 10) + '" fill="' + (op.fill || C.ink) + '"'
      + (op.anchor ? ' text-anchor="' + op.anchor + '"' : '')
      + (op.weight ? ' font-weight="' + op.weight + '"' : '')
      + (op.style ? ' font-style="' + op.style + '"' : '')
      + ' font-family="' + (op.font || famOf()) + '">' + esc(s) + '</text>';
  }

  function wrap(W, H, out) {
    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H + '" viewBox="0 0 '
      + W + ' ' + H + '" font-family="' + famOf() + '">' + out.join('') + '</svg>';
  }

  /* ============================ 主图 ============================ */
  function fig(res, st0) {
    const st = st0 || {};
    const font = famOf(st.font);
    const fsLabel = +(st.labelSize || 10);
    const fsValue = +(st.valueSize || 9.4);
    const fsTick = +(st.tickSize || 8.2);
    const fsGroup = +(st.groupSize || 10.5);
    const rowH = Math.max(14, +(st.rowH || 18));
    const headH = Math.max(16, +(st.headH || 22));

    const pad = 10;
    /* 变量列宽：按最长的标签算，避免标题被截断 */
    const labW = Math.max.apply(null, res.items.map((it) => textW(it.label, fsLabel))
      .concat([textW('Variables', fsLabel + 0.5), 60]));
    const varW = Math.ceil(labW + 22);

    /* 每个分组的列宽：描述列按最长文本算，图形列用固定宽度 */
    const plotW = Math.max(70, +(st.plotW || 108));
    const allRows = res.items.concat(res.overall ? [res.overall] : []);
    const cols = res.blocks.map((b, i) => {
      /* 描述列宽按该分组里最长的文本算（含表头），上限 240，超了会被截断 */
      let tw = 0;
      allRows.forEach((it) => {
        const txt = it.cells[i] && it.cells[i].text;
        if (txt) tw = Math.max(tw, textW(txt, fsValue));
      });
      if (b.text >= 0) tw = Math.max(tw, textW(res.head[b.text], fsValue));
      const textWid = b.text >= 0 ? Math.ceil(Math.min(240, Math.max(64, tw + 14))) : 0;
      return { textW: textWid, plotW };
    });

    const bodyW = cols.reduce((s, c) => s + c.textW + c.plotW, 0);
    const naturalW = varW + bodyW + pad * 2;
    const W = Math.max(naturalW, Math.round(+st.width || 0) || naturalW);
    /* 多出来的宽度平分给各分组的图形列，图更舒展 */
    const extra = Math.max(0, W - naturalW);
    const add = res.blocks.length ? extra / res.blocks.length : 0;
    cols.forEach((c) => { c.plotW += add; });

    const axisH = 34;
    const nHead = res.items.filter((it) => it.isHeader).length;
    const nData = res.items.length - nHead;
    const bodyH = nHead * headH + nData * rowH + (res.overall ? rowH + 8 : 0);
    /* 表头两行占位：分组名 baseline≈y0+fsGroup+2，第二行标题 baseline≈
       hdrY+fsValue*0.9，下面还要留 4px 才轮到正文顶线。原来写死 46，
       这条黑线正好从「Adjusted Odds Ratio(95%CI)」中间穿过去。 */
    const topH = Math.ceil(Math.max(46, pad + 26 + fsValue * 0.9 + 8));
    const H = Math.ceil(topH + bodyH + axisH + pad * 2 + (st.showNote === false ? 0 : 12));

    const out = [];
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="' + (st.bg || '#ffffff') + '"/>');

    /* 列起点 */
    let x = pad;
    const varX = x;
    x += varW;
    const blocks = [];
    res.blocks.forEach((b, i) => {
      const c = cols[i];
      blocks.push({
        b, i,
        textX: x,
        textW: c.textW,
        plotX: x + c.textW,
        plotW: c.plotW,
        color: (st.colors && st.colors[i]) || PAL[i % PAL.length],
        name: (st.groupNames && st.groupNames[i]) || ('Group' + (i + 1)),
      });
      x += c.textW + c.plotW;
    });
    const rightEdge = x;

    /* ---------------- 表头：分组名 + 描述列标题 ---------------- */
    const y0 = pad;
    if (st.showGroupName !== false) {
      blocks.forEach((bk) => {
        const cx = bk.textX + (bk.textW + bk.plotW) / 2;
        out.push(tx(cx, y0 + fsGroup + 2, bk.name, {
          size: fsGroup, anchor: 'middle', fill: bk.color, weight: '600', font,
        }));
        /* 彩色横线：原卡片里分组名下面那条线 */
        const lx1 = bk.textX + 6, lx2 = bk.textX + bk.textW + bk.plotW - 6;
        out.push('<line x1="' + lx1.toFixed(1) + '" y1="' + (y0 + fsGroup + 8).toFixed(1)
          + '" x2="' + lx2.toFixed(1) + '" y2="' + (y0 + fsGroup + 8).toFixed(1)
          + '" stroke="' + bk.color + '" stroke-width="1.1" opacity="0.75"/>');
      });
    }
    const hdrY = y0 + 26;
    out.push(tx(varX + 2, hdrY + fsLabel * 0.9, 'Variables', {
      size: fsLabel + 0.5, fill: C.ink, weight: '700', font,
    }));
    blocks.forEach((bk) => {
      if (bk.b.text < 0) return;
      const headTxt = res.head[bk.b.text];
      out.push(tx(bk.textX + 6, hdrY + fsValue * 0.9, headTxt, {
        size: fsValue, fill: C.ink, weight: '700', font,
      }));
    });
    const bodyTop = topH;
    out.push('<line x1="' + pad + '" y1="' + (bodyTop - 6).toFixed(1) + '" x2="' + rightEdge.toFixed(1)
      + '" y2="' + (bodyTop - 6).toFixed(1) + '" stroke="#3a3f4a" stroke-width="1"/>');

    /* ---------------- 正文行 ---------------- */
    let y = bodyTop;
    const stripes = [];

    res.items.forEach((it, idx) => {
      const rh = it.isHeader ? headH : rowH;
      if (it.isHeader) {
        out.push('<rect x="' + pad + '" y="' + y.toFixed(1) + '" width="' + (rightEdge - pad).toFixed(1)
          + '" height="' + rh + '" fill="' + (st.headerBg || '#e8eaed') + '"/>');
        out.push(tx(varX + 6, y + rh - 6, it.label, {
          size: fsLabel, fill: C.ink, weight: '700', font,
        }));
      } else {
        /* 交替底色按"数据行"的序号算，标题行不打断条纹 */
        const k = stripes.length;
        if (k % 2 === 1) {
          out.push('<rect x="' + pad + '" y="' + y.toFixed(1) + '" width="' + (rightEdge - pad).toFixed(1)
            + '" height="' + rh + '" fill="' + (st.stripeColor || '#f6f7f9') + '"/>');
        }
        stripes.push(it.label);
        out.push(tx(varX + 6, y + rh - 5, it.label, { size: fsLabel, fill: C.ink2, font }));
      }

      blocks.forEach((bk) => {
        const cell = it.cells[bk.i];
        if (bk.b.text >= 0 && cell.text) {
          const t = cell.text.length > 46 ? cell.text.slice(0, 45) + '…' : cell.text;
          out.push(tx(bk.textX + 6, y + rh - 5, t, { size: fsValue, fill: C.ink2, font }));
        }
        if (!isFinite(cell.est)) return;
        const px = logScale(bk, cell.est);
        out.push(markCI(bk, cell, y, rh, st));
        void px;
      });
      y += rh;
    });

    /* ---------------- overall 行 ---------------- */
    if (res.overall) {
      out.push('<line x1="' + pad + '" y1="' + (y + 3).toFixed(1) + '" x2="' + rightEdge.toFixed(1)
        + '" y2="' + (y + 3).toFixed(1) + '" stroke="#3a3f4a" stroke-width="0.9"/>');
      y += 8;
      out.push(tx(varX + 6, y + rowH - 5, res.overall.label, {
        size: fsLabel, fill: C.ink, weight: '700', font,
      }));
      blocks.forEach((bk) => {
        const cell = res.overall.cells[bk.i];
        if (bk.b.text >= 0 && cell.text) {
          out.push(tx(bk.textX + 6, y + rowH - 5, cell.text, {
            size: fsValue, fill: C.ink, weight: '600', font,
          }));
        }
        if (!isFinite(cell.est)) return;
        out.push(diamond(bk, cell, y, rowH));
      });
      y += rowH;
    }

    /* ---------------- x=1 虚线（贯穿该分组的所有行） ---------------- */
    blocks.forEach((bk) => {
      if (st.showRef === false) return;
      const px = logScale(bk, 1);
      out.push('<line x1="' + px.toFixed(1) + '" y1="' + bodyTop + '" x2="' + px.toFixed(1) + '" y2="'
        + y.toFixed(1) + '" stroke="' + (st.refColor || '#b9a7d6') + '" stroke-width="0.9"'
        + ' stroke-dasharray="3 3" opacity="0.9"/>');
    });

    /* 外框：原卡片四周有细边 */
    if (st.showFrame !== false) {
      out.push('<rect x="' + (pad - 3) + '" y="' + (pad - 3) + '" width="' + (rightEdge - pad + 6).toFixed(1)
        + '" height="' + (y - pad + 6).toFixed(1) + '" fill="none" stroke="' + (st.frameColor || '#c9d0dd')
        + '" stroke-width="0.8"/>');
    }

    /* ---------------- 底部：每个分组各自的刻度轴 ---------------- */
    const ay = y + 6;
    blocks.forEach((bk) => {
      const x1 = bk.plotX + 6, x2 = bk.plotX + bk.plotW - 6;
      out.push('<line x1="' + x1.toFixed(1) + '" y1="' + ay.toFixed(1) + '" x2="' + x2.toFixed(1)
        + '" y2="' + ay.toFixed(1) + '" stroke="#3a3f4a" stroke-width="0.9"/>');
      const ticks = ticksFor(bk, x1, x2);
      let lastLabX = -1e9;
      ticks.forEach((t) => {
        out.push('<line x1="' + t.x.toFixed(1) + '" y1="' + ay.toFixed(1) + '" x2="' + t.x.toFixed(1)
          + '" y2="' + (ay + 4).toFixed(1) + '" stroke="#3a3f4a" stroke-width="0.9"/>');
        if (t.x - lastLabX < 22) return;   // 标签挤在一起时只留一个
        lastLabX = t.x;
        out.push(tx(t.x, ay + 13, t.label, { size: fsTick, anchor: 'middle', fill: C.ink2, font }));
      });
    });

    if (st.showNote !== false) {
      out.push(tx(pad, H - 3, st.note || '点 = 效应值，横线 = 95% 置信区间；竖虚线 = 无效线（' +
        (st.refValue || 1) + '）；每个分组各自的对数刻度', { size: 8.4, fill: C.mute, font }));
    }

    return wrap(W, H, out);
  }

  /* 对数位置：每个分组用自己的范围 */
  function logScale(bk, v) {
    const r = bk.b.range;
    const lo = Math.log10(r.lo), hi = Math.log10(r.hi);
    const t = (Math.log10(Math.max(v, 1e-9)) - lo) / (hi - lo);
    const inner = bk.plotW - 12;
    return bk.plotX + 6 + Math.max(0, Math.min(1, t)) * inner;
  }

  function markCI(bk, cell, y, rh, st) {
    const out = [];
    const cy = y + rh / 2;
    const col = bk.color;
    let x1 = logScale(bk, cell.low);
    let x2 = logScale(bk, cell.up);
    const t = logScale(bk, cell.est);
    /* 置信区间超出坐标范围时，画成箭头更诚实 */
    const r = bk.b.range;
    if (cell.low < r.lo) x1 = logScale(bk, r.lo);
    if (cell.up > r.hi) x2 = logScale(bk, r.hi);
    if (isFinite(cell.low) && isFinite(cell.up)) {
      out.push('<line x1="' + x1.toFixed(1) + '" y1="' + cy.toFixed(1) + '" x2="' + x2.toFixed(1)
        + '" y2="' + cy.toFixed(1) + '" stroke="' + col + '" stroke-width="1.3"/>');
      /* 两端小竖线 */
      out.push('<line x1="' + x1.toFixed(1) + '" y1="' + (cy - 2.6).toFixed(1) + '" x2="' + x1.toFixed(1)
        + '" y2="' + (cy + 2.6).toFixed(1) + '" stroke="' + col + '" stroke-width="1"/>');
      out.push('<line x1="' + x2.toFixed(1) + '" y1="' + (cy - 2.6).toFixed(1) + '" x2="' + x2.toFixed(1)
        + '" y2="' + (cy + 2.6).toFixed(1) + '" stroke="' + col + '" stroke-width="1"/>');
    }
    const rr = +(st.pointSize || 2.7);
    out.push('<circle cx="' + t.toFixed(1) + '" cy="' + cy.toFixed(1) + '" r="' + rr + '" fill="' + col
      + '" stroke="#ffffff" stroke-width="0.5"><title>'
      + esc('OR ' + fmtNum(cell.est) + '（' + fmtNum(cell.low) + '–' + fmtNum(cell.up) + '）')
      + '</title></circle>');
    return out.join('');
  }

  function diamond(bk, cell, y, rh) {
    const cy = y + rh / 2;
    const cyy = cy - 1.5;
    const l = logScale(bk, isFinite(cell.low) ? cell.low : cell.est);
    const r = logScale(bk, isFinite(cell.up) ? cell.up : cell.est);
    const c = logScale(bk, cell.est);
    return '<path d="M' + l.toFixed(1) + ' ' + cyy.toFixed(1) + 'L' + c.toFixed(1) + ' ' + (cyy - 5).toFixed(1)
      + 'L' + r.toFixed(1) + ' ' + cyy.toFixed(1) + 'L' + c.toFixed(1) + ' ' + (cyy + 5).toFixed(1)
      + 'Z" fill="' + bk.color + '" fill-opacity="0.75" stroke="' + bk.color + '" stroke-width="0.8"/>';
  }

  function fmtNum(v) {
    if (!isFinite(v)) return '—';
    return Math.abs(v) >= 100 ? v.toFixed(0) : (+v.toFixed(3)).toString();
  }

  function ticksFor(bk, x1, x2) {
    const ticks = root.FMULTI.logTicks(bk.b.range.lo, bk.b.range.hi);
    return ticks.map((t) => ({ v: t.v, label: t.label, x: logScale(bk, t.v) }))
      .filter((t) => t.x >= x1 - 1 && t.x <= x2 + 1);
  }

  root.FMULTIF = { fig, PAL, fmtNum, esc };
}(typeof window !== 'undefined' ? window : globalThis));
