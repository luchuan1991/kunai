/* 分组误差图：物质 ID + 分组 ID + 效应量 + 置信下限 + 置信上限
 *
 * 版式对齐平台卡片：x 按效应量升序排列、y 轴向下增大（数值越大越靠下），
 * 三个自定义水平分区用虚线分隔并标注区域名；点按分组着色，带纵向误差线。
 * 纯 SVG，无外部依赖。
 */
(function (root) {
  'use strict';

  const DEFAULT_STYLE = {
    font: 'Arial',
    title: '', titleSize: 13, titleColor: '#1c2230',
    width: 800, height: 560,
    labelSize: 8, axisSize: 9, legendSize: 9,
    pointSize: 4.2, lineWidth: 0.9, capSize: 3,
    background: '#FFFFFF', axisColor: '#333333',
    xMin: null, xMax: null, yMin: null, yMax: null,
    yStep: 100, xAngle: -90,
    showLegend: true, showZones: true,
    colors: ['#4A86C8', '#FFA000', '#2EAA5B', '#8E5AC8', '#00A0A0', '#D45B8C'],
    zones: [
      { lo: 150, hi: 340, label: '区域1', color: '#DCE6F1', side: 'left' },
      { lo: 115, hi: 150, label: '区域2', color: '#FFF2CC', side: 'right' },
      { lo: 70, hi: 115, label: '区域3', color: '#FFF2CC', side: 'right' },
    ],
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function family(f) {
    return '"' + (f || 'Arial') + '", "Microsoft YaHei", "PingFang SC", sans-serif';
  }
  function r2(v) { return Math.round(v * 100) / 100; }
  function num(v) {
    const s = String(v == null ? '' : v).trim().replace(/,/g, '');
    if (s === '') return NaN;
    const x = Number(s);
    return isFinite(x) ? x : NaN;
  }

  /* rows[0] = [物质ID, 分组ID, 效应量, 下限, 上限]；列名文字不限，列顺序固定 */
  function compute(rows) {
    if (!rows || rows.length < 3) throw new Error('至少要表头 + 2 行数据');
    const groups = [], items = [], dropped = [];
    for (let i = 1; i < rows.length; i++) {
      const r = rows[i] || [];
      const name = String(r[0] == null ? '' : r[0]).trim();
      const g = String(r[1] == null ? '' : r[1]).trim();
      const v = num(r[2]), lo = num(r[3]), hi = num(r[4]);
      if (!name || !g || !isFinite(v) || !isFinite(lo) || !isFinite(hi)) { dropped.push(i + 1); continue; }
      if (!groups.includes(g)) groups.push(g);
      items.push({ name, group: g, value: v, low: lo, high: hi });
    }
    if (!items.length) throw new Error('没有有效数据');
    items.sort((a, b) => a.value - b.value);   // x 按效应量升序，与卡片一致
    const vals = items.map((x) => x.value);
    const lows = items.map((x) => x.low), highs = items.map((x) => x.high);
    return {
      groups, items, dropped,
      rawMin: Math.min.apply(null, lows), rawMax: Math.max.apply(null, highs),
      valMin: Math.min.apply(null, vals), valMax: Math.max.apply(null, vals),
    };
  }

  function render(data, styleIn) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    const items = data.items, groups = data.groups;
    const validNum = (v) => v != null && v !== '' && isFinite(Number(v));
    const yMin = validNum(st.yMin) ? Number(st.yMin) : Math.min(0, data.rawMin - 20);
    const yMax = validNum(st.yMax) ? Number(st.yMax) : data.rawMax + 45;
    if (!(yMax > yMin)) throw new Error('Y 轴最大值必须大于最小值');
    const yStep = validNum(st.yStep) && Number(st.yStep) > 0 ? Number(st.yStep) : 100;

    const titleH = st.title ? Number(st.titleSize) + 12 : 0;
    const left = 58;
    const right = st.showLegend ? 80 : 26;
    const top = titleH + 18;
    const angle = Number(st.xAngle) || 0;
    const bottom = (angle ? 120 : 50) + (st.title ? 0 : 0);
    const W = Math.max(420, Number(st.width) || 800);
    const H = Math.max(360, Number(st.height) || 560);
    const plotW = Math.max(160, W - left - right);
    const plotH = Math.max(160, H - top - bottom);
    /* y 轴向下增大：数值越小越靠上 */
    const mapY = (v) => top + (v - yMin) / (yMax - yMin) * plotH;
    const mapX = (i) => left + (i + 0.5) / items.length * plotW;

    const p = [];
    p.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(family(st.font)) + '">');
    p.push('<rect width="' + W + '" height="' + H + '" fill="' + esc(st.background) + '"/>');
    if (st.title) {
      p.push('<text x="' + r2(W / 2) + '" y="' + r2(top - titleH + Number(st.titleSize))
        + '" font-size="' + st.titleSize + '" font-weight="600" fill="' + esc(st.titleColor)
        + '" text-anchor="middle">' + esc(st.title) + '</text>');
    }

    /* 分区：矩形 + 上下虚线 + 区域名（x 用像素、y 用映射后的像素） */
    if (st.showZones && Array.isArray(st.zones)) {
      st.zones.forEach((z) => {
        const lo = Number(z.lo), hi = Number(z.hi);
        if (!isFinite(lo) || !isFinite(hi) || !(hi > lo)) return;
        const y1 = mapY(Math.max(lo, yMin)), y2 = mapY(Math.min(hi, yMax));
        p.push('<rect x="' + left + '" y="' + r2(y1) + '" width="' + plotW
          + '" height="' + r2(y2 - y1) + '" fill="' + esc(z.color || '#EEEEEE') + '"/>');
        [lo, hi].forEach((v) => {
          if (v < yMin || v > yMax) return;
          p.push('<line x1="' + left + '" y1="' + r2(mapY(v)) + '" x2="' + (left + plotW)
            + '" y2="' + r2(mapY(v)) + '" stroke="#9A9A9A" stroke-width="0.8"'
            + ' stroke-dasharray="3 3"/>');
        });
        if (z.label) {
          const isLeft = z.side === 'left';
          p.push('<text x="' + (isLeft ? left + 8 : left + plotW - 8) + '" y="'
            + r2((y1 + y2) / 2 + 3) + '" font-size="10" fill="#A6A6A6"'
            + ' text-anchor="' + (isLeft ? 'start' : 'end') + '">' + esc(z.label) + '</text>');
        }
      });
    }

    /* 误差线 + 点 */
    items.forEach((it, i) => {
      const gi = groups.indexOf(it.group);
      const col = st.colors[gi % st.colors.length];
      const x = r2(mapX(i));
      const y1 = r2(mapY(it.low)), y2 = r2(mapY(it.high)), ym = r2(mapY(it.value));
      const cap = Number(st.capSize);
      p.push('<line x1="' + x + '" y1="' + y1 + '" x2="' + x + '" y2="' + y2
        + '" stroke="#9A9A9A" stroke-width="' + st.lineWidth + '"/>');
      [y1, y2].forEach((y) => {
        p.push('<line x1="' + r2(x - cap) + '" y1="' + y + '" x2="' + r2(x + cap)
          + '" y2="' + y + '" stroke="#9A9A9A" stroke-width="' + st.lineWidth + '"/>');
      });
      p.push('<circle cx="' + x + '" cy="' + ym + '" r="' + st.pointSize + '" fill="'
        + esc(col) + '"><title>' + esc(it.name + ' · ' + it.group + '：效应量='
          + it.value.toFixed(4) + '，CI [' + it.low.toFixed(4) + ', '
          + it.high.toFixed(4) + ']') + '</title></circle>');
    });

    /* 坐标框、y 刻度、x 标签 */
    p.push('<rect x="' + left + '" y="' + top + '" width="' + plotW + '" height="' + plotH
      + '" fill="none" stroke="' + esc(st.axisColor) + '" stroke-width="0.9"/>');
    for (let v = Math.ceil(yMin / yStep - 1e-9) * yStep; v <= yMax + 1e-9; v += yStep) {
      const y = r2(mapY(v));
      p.push('<line x1="' + (left - 3) + '" y1="' + y + '" x2="' + left + '" y2="' + y
        + '" stroke="' + esc(st.axisColor) + '" stroke-width="0.8"/>');
      p.push('<text x="' + (left - 7) + '" y="' + r2(y + st.axisSize * 0.35)
        + '" font-size="' + st.axisSize + '" fill="#333333" text-anchor="end">'
        + esc(String(Number(v.toFixed(4)))) + '</text>');
    }
    items.forEach((it, i) => {
      const x = r2(mapX(i)), y = top + plotH + 12;
      const tr = angle ? ' transform="rotate(' + angle + ' ' + x + ' ' + y + ')"' : '';
      p.push('<text x="' + x + '" y="' + y + '" font-size="' + st.labelSize
        + '" fill="#333333" text-anchor="' + (angle ? 'end' : 'middle') + '"' + tr + '>'
        + esc(it.name) + '</text>');
    });

    /* 图例 */
    if (st.showLegend) {
      const lx = left + plotW + 18;
      const ly = top + plotH / 2 - groups.length * 11;
      groups.forEach((g, gi) => {
        const y = ly + gi * 22;
        p.push('<circle cx="' + lx + '" cy="' + y + '" r="5" fill="'
          + esc(st.colors[gi % st.colors.length]) + '"/>');
        p.push('<text x="' + (lx + 11) + '" y="' + (y + st.legendSize * 0.35)
          + '" font-size="' + st.legendSize + '" fill="#333333">' + esc(g) + '</text>');
      });
    }
    p.push('</svg>');
    return p.join('');
  }

  function toCsv(data) {
    if (!data) return '';
    const lines = ['name,group,value,low,high'];
    data.items.forEach((x) => lines.push([x.name, x.group, x.value, x.low, x.high].join(',')));
    return lines.join('\n');
  }

  root.GE = { DEFAULT_STYLE, compute, render, toCsv };
})(window);
