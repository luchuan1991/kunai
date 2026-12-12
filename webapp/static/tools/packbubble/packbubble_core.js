/* 包珠图内核（packed bubble / nested circle packing）
 *
 * 结构
 * ----
 * 最后一列数值决定叶子的面积（半径 ∝ √值），中间若干列是层级（A → B → C），
 * 每一层用"把子圆塞进父圆"的方式排布：先按面积等比定半径，再用螺旋初始位 + 松弛消重叠，
 * 最后取包住所有子圆的最小半径当父圆半径。
 *
 * 口径
 * ----
 * 1. 面积可比：半径按 √值 取，别按值线性取，否则大值会吃掉整张图。
 * 2. 父圆半径由子圆撑出来，不是简单相加；层与层之间留 2% 余量，免得贴边。
 * 3. 排布是启发式（松弛 + 必要时整体外扩），不保证数学最优，但保证**不重叠**。
 * 4. 灵活性：层级列数自适应（2 层、3 层、4 层都能画），最后一列恒为数值。
 * 5. render() 返回纯 SVG 字符串，交给 VExport 出 PNG / PDF / TIFF。
 */
(function (root) {
  'use strict';

  const RAMPS = {
    teal: ['#A3F5CF', '#73D7CB', '#51B7C5', '#3F93B4', '#2E6E8E'],
    blue: ['#D6E4F7', '#A8C6EC', '#7AA5DE', '#4F7FC4', '#31599B'],
    purple: ['#E4DCF5', '#C4B4E6', '#A18BD4', '#7C63B8', '#55408F'],
    warm: ['#FBE3C8', '#F5C48F', '#EDA25E', '#DC7C46', '#B85A31'],
  };
  const RAMP_NAMES = { teal: '青绿（原图）', blue: '蓝', purple: '紫', warm: '暖橙' };

  const DEFAULT_STYLE = {
    width: 720, height: 680,
    ramp: 'teal', leafFill: '#ffffff',
    opacity: 1, strokeW: 1.2, stroke: '#ffffff',
    pad: 0.02,                 /* 父圆相对子圆包络的余量 */
    showRoot: true,
    labelMode: 'name',         /* name | value | both | none */
    labelSize: 8, labelColor: '#0f4b47', leafTextColor: '#3a4252',
    minLabelR: 9,              /* 小于这个半径不标字 */
    showLevelName: false, levelNameSize: 9,
    sort: 'desc',              /* desc | data */
    font: 'Arial',
    title: '', titleSize: 15, titleColor: '#1c2230', titleBold: true,
    legend: true, legendSize: 9.5,
  };

  /* ---------------- 小工具 ---------------- */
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
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 9) + '"'
      + ' fill="' + (o.fill || '#333') + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + '>' + esc(s) + '</text>';
  }
  function r2(v) { return Math.round(v * 100) / 100; }
  function isNum(v) { return v != null && String(v).trim() !== '' && isFinite(parseFloat(v)); }
  function num(v) { return parseFloat(v); }
  function fmtNum(v) {
    if (!isFinite(v)) return '';
    if (Math.abs(v) >= 100000) return (v / 1000).toFixed(0) + 'k';
    if (Math.abs(v) >= 10000) return (v / 1000).toFixed(1) + 'k';
    return Math.abs(v - Math.round(v)) < 1e-9 ? String(Math.round(v)) : String(Math.round(v * 100) / 100);
  }

  /* ---------------- 解析：自动认层级列 ---------------- */
  function parseRows(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (t.length < 2) throw new Error('至少要有表头 + 1 行数据');
    const head = t[0].map((c) => String(c == null ? '' : c).trim());

    /* 数值列：优先叫 value/size/值，否则取"整列都是数值"的最后一列 */
    let iV = head.findIndex((h) => /^(value|size|数值|值|amount)$/i.test(h));
    if (iV < 0) {
      for (let j = head.length - 1; j >= 0; j--) {
        let ok = 0, tot = 0;
        for (let i = 1; i < t.length; i++) {
          const v = t[i][j];
          if (v == null || String(v).trim() === '') continue;
          tot++;
          if (isNum(v)) ok++;
        }
        if (tot && ok / tot >= 0.9) { iV = j; break; }
      }
    }
    if (iV < 0) throw new Error('找不到数值列（最后一列应为数值）');

    /* 其余列里：首列若各行都相同（如 name 全是 a），视为叶名占位而非层级 */
    const cand = head.map((h, j) => j).filter((j) => j !== iV);
    let levels = cand.slice();
    if (levels.length > 1) {
      const first = levels[0];
      const vals = new Set();
      for (let i = 1; i < t.length; i++) vals.add(String(t[i][first] == null ? '' : t[i][first]).trim());
      if (vals.size === 1) levels = levels.slice(1);
    }
    if (!levels.length) levels = cand.slice();
    if (!levels.length) throw new Error('除数值列外至少要有一列分组');

    const recs = [];
    let skipped = 0;
    for (let i = 1; i < t.length; i++) {
      const r = t[i];
      if (!isNum(r[iV])) { skipped++; continue; }
      const path = levels.map((j) => String(r[j] == null ? '' : r[j]).trim() || '未命名');
      recs.push({ path: path, name: path[path.length - 1], v: num(r[iV]) });
    }
    if (!recs.length) throw new Error('没有可用的数值行');

    /* 建树 */
    const rootNode = { name: 'root', depth: 0, children: [], value: 0, isLeaf: false };
    const map = new Map();
    recs.forEach((rec) => {
      let node = rootNode;
      rec.path.forEach((nm, d) => {
        const key = rec.path.slice(0, d + 1).join('\u0001');
        let child = map.get(key);
        if (!child) {
          child = { name: nm, depth: d + 1, children: [], value: 0, isLeaf: false };
          map.set(key, child);
          node.children.push(child);
        }
        node = child;
      });
      node.isLeaf = true;
      node.value = rec.v;
      /* 父级累加，用于面积分配 */
      let p = rootNode;
      rec.path.forEach((nm, d) => {
        p.value += rec.v;
        const key = rec.path.slice(0, d + 1).join('\u0001');
        p = map.get(key);
      });
    });

    const depth = levels.length;
    return {
      root: rootNode, levels: levels.map((j) => head[j]), depth: depth,
      n: recs.length, skipped: skipped,
      leaves: map.size, vmax: Math.max.apply(null, recs.map((r) => r.v)),
      vmin: Math.min.apply(null, recs.map((r) => r.v)),
      names: head,
    };
  }

  /* ---------------- 圆填充：统一走共享库 Pack2D（与圆形树图同一套） ---------------- */
  function packChildren(items) {
    return Pack2D.pack(items);
  }

  /* 递归：叶子半径 ∝ √值，父半径由包络决定 */
  function layoutTree(data) {
    const scale = 1;
    (function walk(node) {
      if (node.isLeaf) {
        node.r = Math.sqrt(Math.max(node.value, 0)) * scale;
        node.x = 0; node.y = 0;
        return;
      }
      node.children.forEach(walk);
      const sorted = node.children.slice();
      if (sorted.length > 1) sorted.sort((a, b) => b.r - a.r);
      const packed = packChildren(sorted);
      node.children = packed.items;
      node.r = packed.radius;
    })(data.root);
    return data;
  }

  /* ---------------- 出图 ---------------- */
  function render(data, stIn) {
    const st = Object.assign({}, DEFAULT_STYLE, stIn || {});
    const d = layoutTree(JSON.parse(JSON.stringify({
      root: data.root, depth: data.depth,
    })));

    const W = Math.max(360, +st.width || 720), H = Math.max(360, +st.height || 680);
    const font = st.font || 'Arial';
    const ramp = RAMPS[st.ramp] || RAMPS.teal;
    const depthOf = data.depth;          /* 1..depth 为层级，0 为根 */
    const colorAt = (lv) => ramp[Math.min(ramp.length - 1, lv)];

    const pad = Math.max(0, Math.min(0.25, st.pad == null ? 0.02 : +st.pad));
    const avail = Math.min(W, H) / 2 - 12;

    /* 根圆半径可能被撑大，统一缩放到画布 */
    const Rroot = d.root.r * (1 + pad) || 1;
    const k = avail / Rroot;

    const cx = W / 2, cy = H / 2 + (st.title ? 6 : 0);
    const px = (v) => cx + v * k;
    const py = (v) => cy + v * k;

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#fff"/>');

    const op = Math.max(0.2, Math.min(1, st.opacity == null ? 1 : +st.opacity));
    const sw = Math.max(0, +st.strokeW || 0);
    const strokeCol = st.stroke || '#fff';
    const ls = +st.labelSize || 8;

    /* 根圆 */
    if (st.showRoot !== false) {
      out.push('<circle cx="' + r2(cx) + '" cy="' + r2(cy) + '" r="' + r2(d.root.r * k)
        + '" fill="' + esc(colorAt(0)) + '" fill-opacity="' + op + '" stroke="' + esc(strokeCol)
        + '" stroke-width="' + sw + '"/>');
    }

    /* 逐层：把父坐标一路加下去 */
    function drawNode(node, ax, ay, level, parentR) {
      node.children.forEach((c) => {
        const X = ax + c.x, Y = ay + c.y;
        const r = c.r * k;
        const degenerate = parentR != null && (parentR - c.r) < parentR * 1e-3;
        if (c.isLeaf) {
          out.push('<circle cx="' + r2(px(X)) + '" cy="' + r2(py(Y)) + '" r="' + r2(r)
            + '" fill="' + esc(st.leafFill || '#ffffff') + '" fill-opacity="' + op
            + '" stroke="' + esc(strokeCol) + '" stroke-width="' + sw + '">'
            + '<title>' + esc(c.name + ' · ' + fmtNum(c.value)) + '</title></circle>');
          const mode = st.labelMode || 'name';
          if (mode !== 'none' && r >= (+st.minLabelR || 9)) {
            const txt = mode === 'value' ? fmtNum(c.value)
              : mode === 'both' ? (c.name + ' ' + fmtNum(c.value)) : c.name;
            /* 中文按 1.0 字宽、西文按 0.55 估：估宽超过直径就不写，免得糊出圆外 */
            const estW = txt.length * ls * (/[\u4e00-\u9fa5]/.test(txt) ? 1.0 : 0.56);
            if (2 * r >= estW + 4) {
              out.push(T(px(X), py(Y) + ls * 0.35, txt, {
                size: ls, font: font, fill: st.leafTextColor || '#3a4252', anchor: 'middle',
              }));
            }
          }
          return;
        }
        const lv = Math.min(ramp.length - 1, c.depth);
        if (!degenerate) {
          out.push('<circle cx="' + r2(px(X)) + '" cy="' + r2(py(Y)) + '" r="' + r2(r)
            + '" fill="' + esc(colorAt(lv)) + '" fill-opacity="' + op + '" stroke="' + esc(strokeCol)
            + '" stroke-width="' + sw + '">'
            + '<title>' + esc(c.name + ' · 合计 ' + fmtNum(c.value)) + '</title></circle>');
        }
        if (st.showLevelName !== false && r >= Math.max(18, (+st.levelNameSize || 9) * 2.2)) {
          const lnsz = +st.levelNameSize || 9;
          out.push(T(px(X), py(Y) + lnsz * 0.35, c.name, {
            size: lnsz, font: font, fill: st.labelColor || '#0f4b47',
            anchor: 'middle', weight: '600', halo: 2.6,
          }));
        }
        drawNode(c, X, Y, lv, c.r);
      });
    }
    drawNode(d.root, 0, 0, 0, null);

    /* 层级图例 */
    if (st.legend !== false) {
      const lx = 12, ly0 = H - 12 - (depthOf + 1) * 16;
      const fs = +st.legendSize || 9.5;
      let ly = ly0;
      for (let lv = 0; lv <= depthOf; lv++) {
        const name = lv === 0 ? '全部' : (data.levels[lv - 1] || ('层级 ' + lv));
        out.push('<circle cx="' + (lx + 5) + '" cy="' + r2(ly - 3.2) + '" r="5" fill="'
          + esc(lv === depthOf ? (st.leafFill || '#ffffff') : colorAt(Math.min(ramp.length - 1, lv)))
          + '" stroke="#c8ccd4" stroke-width="0.8"/>');
        out.push(T(lx + 16, ly, name, { size: fs, font: font, fill: '#4a5262' }));
        ly += 16;
      }
    }

    if (st.title) {
      out.push(T(W / 2, 26, st.title, {
        size: +st.titleSize || 15, font: font, fill: st.titleColor || '#1c2230',
        anchor: 'middle', weight: st.titleBold ? '700' : '400',
      }));
    }
    out.push('</svg>');
    return out.join('');
  }

  function toCsv(data) {
    const out = [['path', 'leaf', 'value'].join(',')];
    (function walk(node, path) {
      if (node.isLeaf) { out.push([path.join('/'), node.name, node.value].join(',')); return; }
      node.children.forEach((c) => walk(c, path.concat(c.isLeaf ? [] : [c.name])));
    })(data.root, []);
    return '\ufeff' + out.join('\n');
  }

  root.PBC = {
    DEFAULT_STYLE: DEFAULT_STYLE, RAMPS: RAMPS, RAMP_NAMES: RAMP_NAMES,
    parseRows: parseRows, render: render, toCsv: toCsv,
  };
})(typeof window !== 'undefined' ? window : this);
