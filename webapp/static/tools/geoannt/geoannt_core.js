/* GEO 探针注释核心：probe → Gene Symbol 映射与三种去重
 *
 * 映射表由页面注入（anno_gpl16686.js / anno_gpl85.js），格式是 "probe=SYMBOL|probe=SYMBOL"。
 * 未命中映射的探针一律删除——这是标准做法，数量会回报给界面。
 */
'use strict';

const GA = (function () {
  function parseMap(str) {
    const m = {};
    if (!str) return m;
    const parts = String(str).split('|');
    for (let i = 0; i < parts.length; i++) {
      const k = parts[i].indexOf('=');
      if (k > 0) m[parts[i].slice(0, k)] = parts[i].slice(k + 1);
    }
    return m;
  }

  function fmt(v) {
    if (!isFinite(v)) return '';
    if (v === 0) return '0';
    const a = Math.abs(v);
    if (a >= 1000) return String(Math.round(v * 1e4) / 1e4);
    if (a >= 1) return String(Math.round(v * 1e6) / 1e6);
    return String(parseFloat(v.toPrecision(4)));
  }

  /**
   * @param {string[][]} grid 第一列探针 ID，其余列原样保留
   * @param {Object} map probe -> symbol
   * @param {{dup:string}} opt dup: dot | mean | max
   */
  function annotate(grid, map, opt) {
    const head = grid[0];
    const ns = head.length - 1;
    const groups = {};
    const order = [];
    let hit = 0;
    let miss = 0;

    for (let r = 1; r < grid.length; r++) {
      const id = String(grid[r][0] == null ? '' : grid[r][0]).trim();
      const sym = map[id];
      if (!sym) { miss++; continue; }
      hit++;
      if (!groups[sym]) { groups[sym] = []; order.push(sym); }
      groups[sym].push(grid[r]);
    }

    const out = [['Gene Symbol'].concat(head.slice(1))];
    let dup = 0;

    order.forEach(function (sym) {
      const list = groups[sym];
      if (list.length > 1) dup++;

      if (opt.dup === 'dot' || ns === 0) {
        list.forEach(function (row, i) {
          out.push([i === 0 ? sym : sym + '.' + i].concat(row.slice(1)));
        });
      } else if (opt.dup === 'mean') {
        const line = [sym];
        for (let c = 1; c <= ns; c++) {
          const nums = list.map(function (r) { return Number(r[c]); })
            .filter(function (v) { return isFinite(v); });
          line.push(nums.length ? fmt(nums.reduce(function (a, b) { return a + b; }, 0) / nums.length) : '');
        }
        out.push(line);
      } else {
        let best = list[0];
        let bestAvg = -Infinity;
        list.forEach(function (r) {
          const nums = r.slice(1).map(Number).filter(function (v) { return isFinite(v); });
          const avg = nums.length ? nums.reduce(function (a, b) { return a + b; }, 0) / nums.length : -Infinity;
          if (avg > bestAvg) { bestAvg = avg; best = r; }
        });
        out.push([sym].concat(best.slice(1)));
      }
    });

    return { rows: out, hit: hit, miss: miss, dup: dup, uniq: order.length, probes: grid.length - 1 };
  }

  /* 用户自备注释表（两列：probe / symbol） */
  function mapFromGrid(grid) {
    const m = {};
    let n = 0;
    for (let i = 0; i < grid.length; i++) {
      const r = grid[i] || [];
      const id = String(r[0] == null ? '' : r[0]).trim();
      const sym = String(r[1] == null ? '' : r[1]).trim();
      if (!id || !sym) continue;
      if (/^(probe|id|id_ref|probe_?id|探针)/i.test(id)) continue;
      if (m[id] === undefined) { m[id] = sym; n++; }
    }
    return { map: m, n: n };
  }

  function toCsv(rows) {
    const q = function (v) {
      const s = String(v == null ? '' : v);
      return /[",\n\r]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
    };
    return '\ufeff' + rows.map(function (r) { return r.map(q).join(','); }).join('\r\n');
  }

  return { parseMap: parseMap, annotate: annotate, mapFromGrid: mapFromGrid, toCsv: toCsv };
})();
