/* 表格处理核心：转置 / 长宽互转 / 多表合并 / 条件筛选
 *
 * 统一约定：grid 是二维数组，grid[0] 是表头，之后是数据行；
 * 所有函数返回 { rows, meta }，rows 同样含表头，meta 放统计信息给界面显示。
 */
'use strict';

const TT = (function () {
  function nCols(g) {
    let c = 0;
    for (const r of g) if (r.length > c) c = r.length;
    return c;
  }

  function pad(g) {
    const n = nCols(g);
    return g.map(function (r) {
      const line = r.slice();
      while (line.length < n) line.push('');
      return line;
    });
  }

  function trimGrid(rows) {
    const clean = rows
      .map(function (r) { return (r || []).map(function (v) { return v == null ? '' : String(v).trim(); }); })
      .filter(function (r) { return r.some(function (v) { return v !== ''; }); });
    return clean.length ? pad(clean) : null;
  }

  function isNA(v) {
    const s = String(v == null ? '' : v).trim();
    return s === '' || /^(na|nan|null|none|-|—|\.)$/i.test(s);
  }

  /* ---------------- 转置 ---------------- */
  function transpose(g) {
    const n = nCols(g);
    const out = [];
    for (let c = 0; c < n; c++) {
      const line = [];
      for (let r = 0; r < g.length; r++) line.push(g[r][c] == null ? '' : g[r][c]);
      out.push(line);
    }
    return { rows: out, meta: { from: g.length + '×' + n, to: out.length + '×' + nCols(out) } };
  }

  /* ---------------- 宽 → 长 ---------------- */
  function wideToLong(g, opt) {
    const ids = (opt.idCols || [0]).slice().sort(function (a, b) { return a - b; });
    const head = g[0];
    const rest = [];
    for (let c = 0; c < nCols(g); c++) if (ids.indexOf(c) < 0) rest.push(c);

    const out = [[]];
    ids.forEach(function (c) { out[0].push(head[c] == null ? '' : head[c]); });
    out[0].push(opt.labelName || 'labels');
    out[0].push(opt.valueName || 'value');

    let dropped = 0;
    for (let r = 1; r < g.length; r++) {
      for (const c of rest) {
        const v = g[r][c] == null ? '' : g[r][c];
        if (opt.dropNA && isNA(v)) { dropped++; continue; }
        const line = [];
        ids.forEach(function (i) { line.push(g[r][i] == null ? '' : g[r][i]); });
        line.push(head[c] == null ? '' : head[c]);
        line.push(v);
        out.push(line);
      }
    }
    return { rows: out, meta: { dropped: dropped, kinds: rest.length } };
  }

  /* ---------------- 长 → 宽 ---------------- */
  function longToWide(g, opt) {
    const kc = opt.keyCol;
    const vc = opt.valCol;
    let ids = (opt.idCols || [0]).filter(function (i) { return i !== kc && i !== vc; }).sort(function (a, b) { return a - b; });
    if (!ids.length) ids = [0];

    const head = g[0];
    const newCols = [];
    const order = [];
    const map = {};
    let dupCells = 0;

    for (let r = 1; r < g.length; r++) {
      const idVals = ids.map(function (i) { return g[r][i] == null ? '' : g[r][i]; });
      const key = idVals.join('\u0001');
      const k = g[r][kc] == null ? '' : g[r][kc];
      const v = g[r][vc] == null ? '' : g[r][vc];
      if (!map[key]) {
        map[key] = { id: idVals, cells: {} };
        order.push(key);
      }
      if (newCols.indexOf(k) < 0) newCols.push(k);
      (map[key].cells[k] = map[key].cells[k] || []).push(v);
    }

    const out = [[]];
    ids.forEach(function (i) { out[0].push(head[i] == null ? '' : head[i]); });
    newCols.forEach(function (k) { out[0].push(k); });

    order.forEach(function (key) {
      const rec = map[key];
      const line = rec.id.slice();
      newCols.forEach(function (k) {
        const vals = rec.cells[k];
        if (!vals || !vals.length) { line.push(''); return; }
        if (vals.length > 1) dupCells++;
        line.push(agg(vals, opt.dup));
      });
      out.push(line);
    });

    return { rows: out, meta: { dupCells: dupCells, newCols: newCols.length } };
  }

  function agg(vals, mode) {
    if (mode === 'concat') return vals.join(' ');
    const nums = vals.map(Number).filter(function (v) { return isFinite(v); });
    if (!nums.length) return vals.join(' ');
    const sum = nums.reduce(function (a, b) { return a + b; }, 0);
    const v = mode === 'sum' ? sum : sum / nums.length;
    return String(Math.round(v * 1e6) / 1e6);
  }

  /* ---------------- 多表合并 ---------------- */
  function mergeTables(tables, opt) {
    if (tables.length < 2) return null;
    return opt.dir === 'h' ? joinH(tables, opt) : stackV(tables, opt);
  }

  function joinH(tables, opt) {
    const na = opt.na || 'N/A';
    const keysOf = function (t) { return t.grid.slice(1).map(function (r) { return r[0] == null ? '' : r[0]; }); };
    const sets = tables.map(function (t) { return new Set(keysOf(t)); });

    let keys = [];
    const seen = new Set();
    if (opt.how === 'inner') {
      keysOf(tables[0]).forEach(function (k) {
        if (seen.has(k)) return;
        seen.add(k);
        if (sets.every(function (s) { return s.has(k); })) keys.push(k);
      });
    } else if (opt.how === 'left') {
      keysOf(tables[0]).forEach(function (k) { if (!seen.has(k)) { seen.add(k); keys.push(k); } });
    } else {
      tables.forEach(function (t) {
        keysOf(t).forEach(function (k) { if (!seen.has(k)) { seen.add(k); keys.push(k); } });
      });
    }

    const counts = {};
    const head = [tables[0].grid[0][0] || '行名'];
    tables.forEach(function (t) {
      t.grid[0].slice(1).forEach(function (nm) {
        const base = nm || '列';
        const n = (counts[base] = (counts[base] || 0) + 1);
        let out = base;
        if (opt.dup === 'seq' && n > 1) out = base + '_' + n;
        if (opt.dup === 'table' && n > 1) out = base + '(' + t.name + ')';
        head.push(out);
      });
    });

    const maps = tables.map(function (t) {
      const m = new Map();
      let dup = 0;
      t.grid.slice(1).forEach(function (r) {
        const k = r[0] == null ? '' : r[0];
        if (m.has(k)) dup++; else m.set(k, r);
      });
      return { m: m, dup: dup };
    });

    const rows = [head];
    keys.forEach(function (k) {
      const line = [k];
      tables.forEach(function (t, i) {
        const rec = maps[i].m.get(k);
        const nc = t.grid[0].length;
        for (let c = 1; c < nc; c++) line.push(rec ? (rec[c] == null ? '' : rec[c]) : na);
      });
      rows.push(line);
    });

    return {
      rows: rows,
      meta: { dup: maps.reduce(function (a, b) { return a + b.dup; }, 0), keys: keys.length },
    };
  }

  function stackV(tables, opt) {
    const na = opt.na || 'N/A';
    const heads = tables.map(function (t) { return t.grid[0]; });
    let cols;
    if (opt.how === 'inner') {
      cols = heads[0].filter(function (c) {
        return heads.every(function (h) { return h.indexOf(c) >= 0; });
      });
    } else if (opt.how === 'left') {
      cols = heads[0].slice();
    } else {
      cols = [];
      heads.forEach(function (h) {
        h.forEach(function (c) { if (cols.indexOf(c) < 0) cols.push(c); });
      });
    }

    const rows = [cols.slice()];
    tables.forEach(function (t) {
      const h = t.grid[0];
      const idx = cols.map(function (c) { return h.indexOf(c); });
      t.grid.slice(1).forEach(function (r) {
        rows.push(cols.map(function (c, i) { return idx[i] >= 0 ? (r[idx[i]] == null ? '' : r[idx[i]]) : na; }));
      });
    });
    return { rows: rows, meta: { dup: 0, cols: cols.length } };
  }

  /* ---------------- 条件筛选 ---------------- */
  function filterTable(main, conds, opt) {
    const norm = function (v) {
      let s = String(v == null ? '' : v).trim();
      if (opt.ignoreCase) s = s.toLowerCase();
      return s;
    };
    if (opt.dir === 'row') {
      const sets = conds.map(function (t) {
        return new Set(t.grid.slice(1).map(function (r) { return norm(r[0]); }));
      });
      const kept = main.grid.slice(1).filter(function (r) {
        const k = norm(r[0]);
        const hits = sets.reduce(function (a, s) { return a + (s.has(k) ? 1 : 0); }, 0);
        if (opt.how === 'diff') return hits === 0;
        if (opt.how === 'all') return hits === sets.length;
        return hits >= 1;
      });
      return {
        rows: [main.grid[0]].concat(kept),
        meta: { kept: kept.length, total: main.grid.length - 1, unit: '行' },
      };
    }

    const head = main.grid[0];
    const condCols = conds.map(function (t) { return new Set(t.grid[0].map(norm)); });
    const keepIdx = [];
    head.forEach(function (nm, c) {
      if (c === 0 && opt.keepFirst) { keepIdx.push(c); return; }
      const k = norm(nm);
      const hits = condCols.reduce(function (a, s) { return a + (s.has(k) ? 1 : 0); }, 0);
      let ok;
      if (opt.how === 'diff') ok = hits === 0;
      else if (opt.how === 'all') ok = hits === condCols.length;
      else ok = hits >= 1;
      if (ok) keepIdx.push(c);
    });
    return {
      rows: main.grid.map(function (r) { return keepIdx.map(function (c) { return r[c] == null ? '' : r[c]; }); }),
      meta: { kept: keepIdx.length, total: head.length, unit: '列' },
    };
  }

  /* ---------------- 导出 ---------------- */
  function toCsv(rows) {
    const q = function (v) {
      const s = String(v == null ? '' : v);
      return /[",\n\r]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
    };
    return '\ufeff' + rows.map(function (r) { return r.map(q).join(','); }).join('\r\n');
  }

  return {
    transpose: transpose,
    wideToLong: wideToLong,
    longToWide: longToWide,
    mergeTables: mergeTables,
    filterTable: filterTable,
    toCsv: toCsv,
    trimGrid: trimGrid,
    nCols: nCols,
    isNA: isNA,
  };
})();
