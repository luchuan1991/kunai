/* 3D 金字塔图（锥形漏斗）内核
 *
 * 形态（对齐平台卡片截图）：
 *   · 一个正圆锥：底面是椭圆（只露前半弧），锥尖朝上；
 *   · 数据按行从**底往上**叠：第一行铺在最下面（最宽），最后一行最靠锥尖；
 *   · 每一带的**竖高按数值占比**分（值越大那一带越高），半径由锥面线性决定
 *     —— 所以最下面那带既最宽也最高，锥尖那带又窄又薄；
 *   · 每带横向做圆柱渐变：中间亮、左右两侧暗（实测是"每通道统一减 ~40"）；
 *   · 每带的标签写在这一带的**上边界**右侧，格式「名称 (数值)」，数值用空格分千位。
 *
 * 口径（从截图量的，1729×719 的原始截图）：
 *   锥心 x=583；锥尖 y=324；底面 y=601；底面半径 168px；底面椭圆 ry=40 → flat=0.238；
 *   侧边斜率 dr/dy = 0.605 → 锥高/底面半径 = 277/168 = 1.65；
 *   各带中轴取色：#69A3DA（蓝）/ #323238（黑）/ #87E474（绿）/ #EA954C（橙）/ #676DD0（紫）；
 *   横向渐变：中心 (105,163,218)、两侧 (62,120,175) → 统一减 40 的暗化。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    original: {
      name: '原图五色（蓝 / 黑 / 绿 / 橙 / 紫）',
      colors: ['#69A3DA', '#323238', '#87E474', '#EA954C', '#676DD0',
        '#C0504D', '#4F8A5B', '#8C6BB1', '#D9A441', '#5B7C99'],
    },
    vivid: {
      name: '鲜亮五色',
      colors: ['#2E86DE', '#1B1B1F', '#27AE60', '#E67E22', '#8E44AD',
        '#16A085', '#C0392B', '#2980B9', '#D4AC0D', '#7F8C8D'],
    },
    muted: {
      name: '低饱和五色',
      colors: ['#7FA6C8', '#3A3A40', '#8FC08A', '#D8A377', '#8E86B8',
        '#B98A8A', '#7FA98B', '#A99BC0', '#C9B078', '#8C99A6'],
    },
  };
  const PALETTE_NAMES = Object.keys(PALETTES).reduce((o, k) => { o[k] = PALETTES[k].name; return o; }, {});

  const DEFAULT_STYLE = {
    palette: 'original',
    colors: [],
    autoSort: true,       /* 数值大的排底下（不正排会画歪） */
    heightMode: 'value',  /* value | sqrt | equal */
    flat: 0.238,          /* 底面椭圆扁度 ry/rx */
    aspect: 1.65,         /* 锥高 / 底面半径 */
    shade: 0.155,         /* 两侧暗化量（0~0.4，实测 40/255 ≈ 0.157） */
    gap: 0,               /* 带与带之间的白缝（px） */
    strokeWidth: 0,
    strokeColor: '#FFFFFF',
    labelShow: true,
    labelSize: 15,
    labelColor: '#1A1A1A',
    labelBold: true,
    labelOffset: 10,      /* 标签离锥体侧边的水平距离 */
    labelGap: 6,          /* 相邻标签的最小竖直间距 */
    labelLeader: true,    /* 引导线 */
    labelFmt: 'space',    /* space | comma | plain | pct */
    leaderColor: '#9A9A9A',
    titleText: '',
    titleSize: 15,
    titleColor: '#2B2F45',
    width: 700,
    height: 580,
  };

  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const isNum = (v) => v !== null && v !== '' && v !== undefined && isFinite(+v);
  const n2 = (v) => (Math.round(v * 100) / 100).toString();

  function hex2rgb(h) {
    let s = String(h || '').replace('#', '');
    if (s.length === 3) s = s[0] + s[0] + s[1] + s[1] + s[2] + s[2];
    const v = parseInt(s, 16);
    return [(v >> 16) & 255, (v >> 8) & 255, v & 255];
  }
  /* 每通道统一减：实测 #69A3DA 中心 (105,163,218) → 侧边 (62,120,175)，差值都在 40 上下 */
  function shadeHex(hex, k) {
    const c = hex2rgb(hex);
    const d = Math.max(0, Math.min(1, k)) * 255;
    return '#' + c.map((x) => {
      const v = Math.max(0, Math.round(x - d));
      return ('0' + v.toString(16)).slice(-2);
    }).join('').toUpperCase();
  }

  /* 千分位：原图写 "5 654"（空格），也支持逗号 / 纯数字 / 百分比 */
  function fmtVal(v, mode, total) {
    if (mode === 'pct') return (total > 0 ? (v / total * 100) : 0).toFixed(1) + '%';
    const dec = Math.abs(v - Math.round(v)) < 1e-9 ? 0 : 1;
    const s = Math.abs(v).toFixed(dec);
    const parts = s.split('.');
    let out = '';
    if (mode === 'space' || mode === 'comma') {
      const sep = mode === 'comma' ? ',' : ' ';
      out = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, sep);
    } else {
      out = parts[0];
    }
    if (parts[1]) out += '.' + parts[1];
    return (v < 0 ? '-' : '') + out;
  }

  /* 两列宽表：名称 / 数值（首行可当表头） */
  function parse(obj) {
    let rows = Array.isArray(obj) ? obj : (obj && obj.rows) || [];
    rows = rows.map((r) => (Array.isArray(r) ? r.slice() : []));
    const empty = { items: [], total: 0, max: 0, empty: true, skipped: 0, nameCol: 'name', valueCol: 'value' };
    if (!rows.length) return empty;

    const head = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    const low = head.map((h) => h.toLowerCase());
    const hasHead = low.some((h) => /^(name|label|item|名称|项目|阶段|id|value|值|数值|count)/.test(h))
      || (!isNum(head[1]) && isNum((rows[1] || [])[1]));
    const body = hasHead ? rows.slice(1) : rows;

    let iName = 0;
    let iVal = 1;
    if (hasHead) {
      const jn = low.findIndex((h) => /^(name|label|item|名称|项目|阶段|id)$/.test(h));
      if (jn >= 0) iName = jn;
      const jv = low.findIndex((h) => /^(value|值|数值|count|mean|数量|num)$/.test(h));
      if (jv >= 0) iVal = jv;
      else if (iName === 1) iVal = 0;
    }

    const items = [];
    let skipped = 0;
    body.forEach((r) => {
      const nm = String(r[iName] == null ? '' : r[iName]).trim();
      const v = r[iVal];
      if (!nm || !isNum(v)) { skipped++; return; }
      items.push({ name: nm, value: +v });
    });
    if (!items.length) return empty;

    let total = 0;
    let max = 0;
    items.forEach((it) => { total += it.value; if (it.value > max) max = it.value; });
    items.forEach((it) => { it.share = total > 0 ? it.value / total : 0; });
    return {
      items, total, max, skipped, empty: false,
      nameCol: hasHead && head[iName] ? head[iName] : 'name',
      valueCol: hasHead && head[iVal] ? head[iVal] : 'value',
    };
  }

  function render(data, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(320, +st.width || 760);
    const H = Math.max(300, +st.height || 620);
    const pal = PALETTES[st.palette] || PALETTES.original;
    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, sans-serif">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');

    if (data.empty) {
      out.push('<text x="' + (W / 2) + '" y="' + (H / 2) + '" font-size="14" fill="#999999"'
        + ' text-anchor="middle">没有可画的数据（两列：名称 / 数值）</text></svg>');
      return out.join('');
    }

    /* 底 → 顶：数值大的铺在最下面 */
    const items = data.items.slice();
    if (st.autoSort !== false) items.sort((a, b) => b.value - a.value);
    const n = items.length;
    const total = items.reduce((s, it) => s + it.value, 0) || 1;

    /* ---- 版面：左边锥体、右边标签 ---- */
    let top = 10;
    if (st.titleText) {
      out.push('<text x="' + (W / 2) + '" y="' + (top + st.titleSize) + '" font-size="' + st.titleSize
        + '" fill="' + st.titleColor + '" text-anchor="middle" font-weight="600">'
        + esc(st.titleText) + '</text>');
      top += st.titleSize * 1.9;
    }
    const pad = 14;
    const labelSize = +st.labelSize || 11;
    let tw = 0;
    if (st.labelShow) {
      items.forEach((it) => {
        const s = String(it.name) + ' (' + fmtVal(it.value, st.labelFmt, total) + ')';
        let w = 0;
        for (let i = 0; i < s.length; i++) w += s.charCodeAt(i) > 0x2000 ? 1 : 0.56;
        tw = Math.max(tw, w * labelSize);
      });
    }
    const labelW = st.labelShow ? Math.min(W * 0.52, tw + (+st.labelOffset || 0) + 26) : 0;
    const coneW = W - labelW - pad * 2;
    const flat = Math.max(0.02, Math.min(0.6, +st.flat || 0.238));
    const aspect = Math.max(0.4, Math.min(6, +st.aspect || 1.65));
    const availH = H - top - pad * 2;
    /* 竖高 = 锥高 + 底面椭圆下半（flat·R） */
    const R = Math.max(20, Math.min(coneW / 2, availH / (aspect + flat)));
    const hCone = R * aspect;
    const cx = pad + coneW / 2;
    const ryBase = R * flat;
    /* 宽定住时竖直方向还有富余，就把整锥居中，别贴着顶 */
    const apexY = top + pad + Math.max(0, (availH - hCone - ryBase) / 2);
    const baseY = apexY + hCone;

    const rAt = (y) => Math.max(0, R * (y - apexY) / hCone);   /* 锥尖 0、底面 R */
    const yOfFrac = (f) => baseY - hCone * f;   /* f = 从底往上的累计占比 */

    /* ---- 每带高度：value（默认）/ sqrt / equal ---- */
    const heights = items.map((it) => {
      let h;
      if (st.heightMode === 'equal') h = hCone / n;
      else if (st.heightMode === 'sqrt') h = hCone * Math.sqrt(Math.max(0, it.value)) / (items.reduce((s, x) => s + Math.sqrt(Math.max(0, x.value)), 0) || 1);
      else h = hCone * (it.value / total);
      return Math.max(0, h);   /* 负值/0 值只留一条线，别把上面的带顶穿 */
    });

    const bands = [];
    let acc = 0;
    for (let i = 0; i < n; i++) {
      const yBot = yOfFrac(acc);
      acc += heights[i] / hCone;
      const yTop = yOfFrac(acc);
      bands.push({
        it: items[i],
        idx: i,
        yBot,
        yTop,
        rBot: rAt(yBot),
        rTop: i === n - 1 ? 0 : rAt(yTop),
      });
    }

    /* ---- 逐带画锥面（底 → 顶，上带压住下带的上缘） ---- */
    const gapPx = Math.max(0, +st.gap || 0);
    bands.forEach((b, i) => {
      const color = (Array.isArray(st.colors) && st.colors[i]) || pal.colors[i % pal.colors.length];
      const gid = 'pyrg' + i;
      const dark = shadeHex(color, +st.shade || 0);
      out.push('<defs><linearGradient id="' + gid + '" gradientUnits="userSpaceOnUse" x1="'
        + n2(cx - b.rBot) + '" y1="0" x2="' + n2(cx + b.rBot) + '" y2="0">'
        + '<stop offset="0" stop-color="' + dark + '"/>'
        + '<stop offset="0.5" stop-color="' + color + '"/>'
        + '<stop offset="1" stop-color="' + dark + '"/></linearGradient></defs>');
      const rTop = Math.max(0.5, b.rTop);
      const yT = b.yTop + (gapPx > 0 ? gapPx / 2 : 0);
      const yB = b.yBot - (gapPx > 0 ? gapPx / 2 : 0);
      const ryT = rTop * flat;
      const ryB = b.rBot * flat;
      const d = 'M' + n2(cx - rTop) + ' ' + n2(yT)
        + 'A' + n2(rTop) + ' ' + n2(ryT) + ' 0 0 1 ' + n2(cx + rTop) + ' ' + n2(yT)
        + 'L' + n2(cx + b.rBot) + ' ' + n2(yB)
        + 'A' + n2(b.rBot) + ' ' + n2(ryB) + ' 0 0 1 ' + n2(cx - b.rBot) + ' ' + n2(yB) + 'Z';
      out.push('<path d="' + d + '" fill="url(#' + gid + ')"'
        + (+st.strokeWidth > 0 ? ' stroke="' + st.strokeColor + '" stroke-width="' + st.strokeWidth + '"' : ' stroke="none"')
        + '><title>' + esc(b.it.name) + '：' + esc(fmtVal(b.it.value, st.labelFmt, total))
        + '，占比 ' + (b.it.share * 100).toFixed(1) + '%</title></path>');
    });

    /* ---- 标签：写在本带上边界右侧，顶到头就往下让位 ---- */
    if (st.labelShow && labelSize > 0) {
      const rows = bands.map((b) => ({
        y: b.yTop,
        r: Math.max(b.rTop, b.rBot),
        it: b.it,
      })).reverse();   /* 从上往下排，避免上字压住下字 */
      const minGap = labelSize * 1.15 + (+st.labelGap || 0);
      for (let i = 1; i < rows.length; i++) {
        if (rows[i].y - rows[i - 1].y < minGap) rows[i].y = rows[i - 1].y + minGap;
      }
      rows.forEach((row) => {
        /* 让位之后要按新的 y 重算半径，否则标签会压在锥面上 */
        const x0 = cx + Math.max(row.r, rAt(row.y));
        const x1 = x0 + Math.max(2, +st.labelOffset || 10);
        if (st.labelLeader && x1 - x0 > 1) {
          out.push('<line x1="' + n2(x0) + '" y1="' + n2(row.y) + '" x2="' + n2(x1) + '" y2="'
            + n2(row.y) + '" stroke="' + st.leaderColor + '" stroke-width="0.8"/>');
        }
        out.push('<text x="' + n2(x1 + 2) + '" y="' + n2(row.y + labelSize * 0.34) + '" font-size="'
          + labelSize + '" fill="' + st.labelColor + '"'
          + (st.labelBold ? ' font-weight="700"' : '') + '>'
          + esc(row.it.name) + ' (' + esc(fmtVal(row.it.value, st.labelFmt, total)) + ')</text>');
      });
    }

    out.push('</svg>');
    data.R = R; data.hCone = hCone; data.bands = bands;
    return out.join('');
  }

  function toCsv(data) {
    const lines = ['name,value,share'];
    data.items.forEach((it) => lines.push([it.name, it.value, (it.share * 100).toFixed(2)].join(',')));
    return lines.join('\n');
  }

  root.PYR = { DEFAULT_STYLE, PALETTES, PALETTE_NAMES, parse, render, toCsv, fmtVal, shadeHex };
})(typeof window !== 'undefined' ? window : this);
