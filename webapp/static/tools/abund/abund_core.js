/* 丰度排序散点图内核（Abundance-sorted scatter / rank-abundance curve）
 *
 * 输入：2 列 —— 项目名（基因/物种）、丰度值（intensity，量级偏大）
 *   每行一个项目；按丰度降序排名，第 1 名排最左，排名即 X 位置。
 *   Y 轴默认对数刻度，跨 10^1~10^10 这种大跨度数据也能在一张图里看清头部与尾部。
 *
 * 显著性：给定一批名字（逗号/空格/换行分隔），这些项目的点改画成高亮色并加名字标签，
 *   其余点保持主题色，用于"在几千个基因里指出关心的那几个"。
 *
 * 返回纯 SVG 字符串。
 */
(function (root) {
  'use strict';

  const DEFAULT_STYLE = {
    width: 760, height: 520,
    /* 文本样式 */
    font: 'Arial', baseSize: 11,
    /* 标题 */
    title: '', titleOn: true, titleSize: 14, titleColor: '#1c2230', titleBold: false,
    /* 图形 */
    hi: '', hiLabel: true, ptSize: 3, alpha: 1,
    xTitle: 'Rank', yTitle: 'Abundance',
    axisTitleSize: 12,
    tickOn: true, logY: true, gridOn: false, gridColor: '#e8ebf0',
    pad: 0.25,                 /* Y 上端留白（以对数数量级计） */
    /* 颜色 */
    color: '#22d3ee', hiColor: '#e11d2e', axisColor: '#3b4252',
    labelColor: '#5b6472', bg: '#ffffff',
  };

  const THEMES = {
    cyan: { t: '青（原卡片）', c: '#22d3ee', h: '#e11d2e' },
    blue: { t: '蓝', c: '#4c72b0', h: '#dd8452' },
    teal: { t: '蓝绿', c: '#159f9f', h: '#d62728' },
    purple: { t: '紫', c: '#8c6bb1', h: '#e6550d' },
    gray: { t: '灰', c: '#6b7280', h: '#e11d2e' },
    green: { t: '绿', c: '#2ca25f', h: '#de2d26' },
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function fam(f) {
    if (!f || f === 'Arial') return '"Arial", "Helvetica Neue", "Microsoft YaHei", sans-serif';
    if (f === 'Times') return '"Times New Roman", "Songti SC", "SimSun", serif';
    return '"' + f + '", "Arial", "Microsoft YaHei", sans-serif';
  }
  function T(x, y, s, o) {
    o = o || {};
    return '<text x="' + (+x).toFixed(1) + '" y="' + (+y).toFixed(1) + '"'
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 11) + '"'
      + ' fill="' + (o.fill || '#333') + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + '>' + s + '</text>';
  }
  function num(v) {
    if (v == null || v === '') return null;
    if (typeof v === 'number') return isFinite(v) ? v : null;
    const s = String(v).trim().replace(/,/g, '');
    if (!/^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$/.test(s)) return null;
    const n = parseFloat(s);
    return isFinite(n) ? n : null;
  }
  /* 10 的 n 次方写成 10 上标，SVG 用 tspan 抬升 */
  function pow10(n) {
    return '10<tspan font-size="0.72em" dy="-0.42em">' + n + '</tspan>';
  }
  function fmtNum(v) {
    if (v == null) return '';
    if (Math.abs(v) >= 1e5 || (Math.abs(v) < 1e-3 && v !== 0)) return v.toExponential(1);
    return String(Math.round(v));
  }

  /* ---------------- 解析 ---------------- */
  function parseRows(rows) {
    if (!rows || !rows.length) throw new Error('没有数据');
    const body = rows.slice().filter((r) => r && r.length);
    if (!body.length) throw new Error('没有数据');

    /* 表头判定：第 2 列不是数字、且后面大多数行是数字 → 首行是列名 */
    const h = body[0] || [];
    const nNum = body.slice(1, 21).filter((r) => num(r[1]) != null).length;
    const hasHead = body.length > 1 && num(h[1]) == null && nNum >= Math.min(3, body.length - 1);
    if (hasHead) body.shift();

    const items = [];
    let bad = 0, nonpos = 0;
    body.forEach((r) => {
      const v = num(r[1]);
      if (v == null) { bad++; return; }
      const nm = r[0] == null ? '' : String(r[0]).trim();
      if (!nm) { bad++; return; }
      if (!(v > 0)) { nonpos++; return; }     /* 对数轴容不下 0 与负数 */
      items.push({ name: nm, v: v });
    });
    if (!items.length) throw new Error('第 2 列里没有可用的正数丰度值');

    /* 降序排名；同值按原顺序，保证稳定 */
    items.forEach((d, i) => { d._i = i; });
    items.sort((a, b) => (b.v - a.v) || (a._i - b._i));
    items.forEach((d, i) => { d.rank = i + 1; });

    const vals = items.map((d) => d.v);
    const names = items.map((d) => d.name);
    const dupNames = names.length - new Set(names).size;
    const dec = items.map((d) => Math.log10(d.v));

    return {
      items: items, n: items.length,
      vMin: Math.min.apply(null, vals), vMax: Math.max.apply(null, vals),
      logMin: Math.min.apply(null, dec), logMax: Math.max.apply(null, dec),
      dupNames: dupNames, skipped: bad + nonpos, nonpos: nonpos,
      head: hasHead ? [String(h[0] == null ? '' : h[0]), String(h[1] == null ? '' : h[1])] : null,
    };
  }

  function parseHi(s) {
    return String(s == null ? '' : s)
      .split(/[,;，；\s]+/).map((x) => x.trim()).filter(Boolean);
  }

  /* ---------------- 出图 ---------------- */
  function render(d, style) {
    const s = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(360, +s.width || 760);
    const H = Math.max(300, +s.height || 520);
    const fs = +s.baseSize || 11;
    const logY = !!s.logY;
    const showTitle = !!s.titleOn && !!String(s.title || '').trim();

    /* 边距：左侧要放下 10^10 这类标签，底部放刻度文字 */
    const mt = showTitle ? 22 + (+s.titleSize || 14) : 18;
    const ml = 58, mr = 22;
    const mb = s.tickOn ? 26 + fs + (s.xTitle ? 16 : 0) : 20;
    const pw = W - ml - mr, ph = H - mt - mb;
    if (pw < 60 || ph < 60) throw new Error('画布太小，调大宽或高');

    /* X：排名 1..n 等距 */
    const n = d.n;
    const xOf = (rank) => ml + (n <= 1 ? pw / 2 : (rank - 1) / (n - 1) * pw);

    /* Y：对数刻度时以数量级为轴，顶端留 pad 个数量级 */
    let y0, y1;
    if (logY) {
      y0 = Math.floor(d.logMin);
      y1 = d.logMax + Math.max(0, +s.pad || 0);
      if (y1 - y0 < 1) y1 = y0 + 1;
    } else {
      y0 = 0;
      y1 = d.vMax * (1 + Math.max(0, +s.pad || 0));
    }
    const yOf = (v) => {
      const t = logY ? (Math.log10(v) - y0) / (y1 - y0) : (v - y0) / (y1 - y0);
      return mt + ph - Math.max(0, Math.min(1, t)) * ph;
    };

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(s.font)) + '">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="' + esc(s.bg || '#fff') + '"/>');

    /* 标题 */
    if (showTitle) {
      out.push(T(ml + pw / 2, 22, esc(s.title), {
        size: +s.titleSize || 14, fill: s.titleColor, anchor: 'middle',
        weight: s.titleBold ? '700' : '', font: s.font,
      }));
    }

    /* 网格 */
    if (s.gridOn) {
      if (logY) {
        for (let e = Math.ceil(y0); e <= Math.floor(y1); e++) {
          const y = mt + ph - ((e - y0) / (y1 - y0)) * ph;
          out.push('<line x1="' + ml + '" y1="' + y.toFixed(1) + '" x2="' + (ml + pw) + '" y2="'
            + y.toFixed(1) + '" stroke="' + esc(s.gridColor) + '" stroke-width="1"/>');
        }
      } else {
        for (let i = 0; i <= 4; i++) {
          const y = mt + ph - (i / 4) * ph;
          out.push('<line x1="' + ml + '" y1="' + y.toFixed(1) + '" x2="' + (ml + pw) + '" y2="'
            + y.toFixed(1) + '" stroke="' + esc(s.gridColor) + '" stroke-width="1"/>');
        }
      }
    }

    /* 轴框：只画左 + 下（与原卡片一致） */
    const ax = esc(s.axisColor);
    out.push('<line x1="' + ml + '" y1="' + mt + '" x2="' + ml + '" y2="' + (mt + ph) + '" stroke="' + ax + '" stroke-width="1"/>');
    out.push('<line x1="' + ml + '" y1="' + (mt + ph) + '" x2="' + (ml + pw) + '" y2="' + (mt + ph) + '" stroke="' + ax + '" stroke-width="1"/>');

    /* Y 刻度 */
    if (logY) {
      for (let e = Math.ceil(y0); e <= Math.floor(y1); e++) {
        const y = mt + ph - ((e - y0) / (y1 - y0)) * ph;
        if (s.tickOn) {
          out.push('<line x1="' + (ml - 4) + '" y1="' + y.toFixed(1) + '" x2="' + ml + '" y2="' + y.toFixed(1)
            + '" stroke="' + ax + '" stroke-width="1"/>');
        }
        out.push(T(ml - 7, y + fs * 0.34, pow10(e), { size: fs, fill: s.axisColor, anchor: 'end', font: s.font }));
      }
    } else {
      for (let i = 0; i <= 4; i++) {
        const v = y0 + (y1 - y0) * (i / 4);
        const y = mt + ph - (i / 4) * ph;
        if (s.tickOn) {
          out.push('<line x1="' + (ml - 4) + '" y1="' + y.toFixed(1) + '" x2="' + ml + '" y2="' + y.toFixed(1)
            + '" stroke="' + ax + '" stroke-width="1"/>');
        }
        out.push(T(ml - 7, y + fs * 0.34, esc(fmtNum(v)), { size: fs, fill: s.axisColor, anchor: 'end', font: s.font }));
      }
    }

    /* X 刻度：1/2/5×10^k 取 4~6 个 */
    const xTicks = [];
    if (n > 1) {
      const raw = n / 5;
      const mag = Math.pow(10, Math.floor(Math.log10(raw)));
      const cand = [1, 2, 5, 10].map((m) => m * mag);
      const step = cand.find((c) => c >= raw) || cand[cand.length - 1];
      for (let v = step; v <= n; v += step) xTicks.push(Math.round(v));
    } else {
      xTicks.push(1);
    }
    xTicks.forEach((v) => {
      const x = xOf(v);
      if (s.tickOn) {
        out.push('<line x1="' + x.toFixed(1) + '" y1="' + (mt + ph) + '" x2="' + x.toFixed(1) + '" y2="'
          + (mt + ph + 4) + '" stroke="' + ax + '" stroke-width="1"/>');
      }
      out.push(T(x, mt + ph + 4 + fs + 2, String(v), { size: fs, fill: s.axisColor, anchor: 'middle', font: s.font }));
    });

    /* 散点：先画背景点，再画高亮点，保证高亮不被压住 */
    const hiSet = new Set(parseHi(s.hi).map((x) => x.toLowerCase()));
    const r = Math.max(0.8, +s.ptSize || 3);
    const hiHits = [];
    let body = '';
    let hiBody = '';
    d.items.forEach((it) => {
      const x = xOf(it.rank), y = yOf(it.v);
      const on = hiSet.has(it.name.toLowerCase());
      if (on) {
        hiHits.push({ x: x, y: y, name: it.name, v: it.v, rank: it.rank });
        hiBody += '<circle cx="' + x.toFixed(1) + '" cy="' + y.toFixed(1) + '" r="'
          + (r * 1.35).toFixed(2) + '" fill="' + esc(s.hiColor) + '" stroke="#5b1620" stroke-width="0.5"/>';
      } else {
        body += '<circle cx="' + x.toFixed(1) + '" cy="' + y.toFixed(1) + '" r="' + r.toFixed(2)
          + '" fill="' + esc(s.color) + '" fill-opacity="' + Math.max(0.15, Math.min(1, +s.alpha || 1))
          + '"/>';
      }
    });
    out.push(body);
    out.push(hiBody);

    /* 高亮标签：优先写在点左侧；左侧放不下（会压到 Y 轴刻度）就翻到右侧，
     * 两种情况都垫一层白底，避免被密集散点或轴标签吃掉。 */
    if (s.hiLabel) {
      const lfs = Math.max(7, fs - 1);
      hiHits.forEach((h) => {
        const gap = r * 1.35 + 6;
        const tw = String(h.name).length * lfs * 0.56;
        const roomLeft = (h.x - r * 1.35 - gap) - (ml + 2);
        const left = roomLeft >= tw + 2;
        const lx = left ? h.x - gap : h.x + gap;
        const by = h.y + lfs * 0.34;
        out.push('<line x1="' + (left ? h.x - r * 1.35 : h.x + r * 1.35).toFixed(1) + '" y1="' + h.y.toFixed(1)
          + '" x2="' + (left ? lx + 1.5 : lx - 1.5).toFixed(1) + '" y2="' + h.y.toFixed(1)
          + '" stroke="' + esc(s.labelColor) + '" stroke-width="0.6"/>');
        out.push('<rect x="' + (left ? lx - tw - 2 : lx - 2).toFixed(1) + '" y="' + (by - lfs * 1.02).toFixed(1)
          + '" width="' + (tw + 4).toFixed(1) + '" height="' + (lfs * 1.35).toFixed(1)
          + '" fill="' + esc(s.bg || '#fff') + '" fill-opacity="0.82"/>');
        out.push(T(lx, by, esc(h.name), {
          size: lfs, fill: s.labelColor, anchor: left ? 'end' : 'start', font: s.font,
        }));
      });
    }

    /* 轴标题 */
    if (s.xTitle) {
      out.push(T(ml + pw / 2, H - 4, esc(s.xTitle), {
        size: +s.axisTitleSize || 12, fill: s.axisColor, anchor: 'middle', font: s.font,
      }));
    }
    if (s.yTitle) {
      const cx = 14, cy = mt + ph / 2;
      out.push('<text x="' + cx + '" y="' + cy.toFixed(1) + '" transform="rotate(-90 ' + cx + ' ' + cy.toFixed(1) + ')"'
        + ' font-family="' + esc(fam(s.font)) + '" font-size="' + (+s.axisTitleSize || 12) + '"'
        + ' fill="' + esc(s.axisColor) + '" text-anchor="middle">' + esc(s.yTitle) + '</text>');
    }

    out.push('</svg>');
    return out.join('');
  }

  function toCsv(d) {
    const rows = [['Rank', 'Name', 'Intensity', 'log10']];
    d.items.forEach((it) => rows.push([it.rank, it.name, it.v, Math.log10(it.v).toFixed(4)]));
    return rows.map((r) => r.map((c) => {
      const t = String(c == null ? '' : c);
      return /[",\n]/.test(t) ? '"' + t.replace(/"/g, '""') + '"' : t;
    }).join(',')).join('\n');
  }

  root.ABUND = {
    DEFAULT_STYLE: DEFAULT_STYLE,
    THEMES: THEMES,
    parseRows: parseRows,
    parseHi: parseHi,
    render: render,
    toCsv: toCsv,
  };
})(typeof window !== 'undefined' ? window : globalThis);
