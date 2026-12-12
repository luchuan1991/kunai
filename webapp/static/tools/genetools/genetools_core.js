/* 基因表工具核心：符号去重 / ID 转换
 *
 * 去重：把一个基因符号对应多行的矩阵合并成唯一符号。
 * ID 转换：先查内置表（常见基因），查不到的走 Ensembl REST 在线接口。
 */
'use strict';

const GT = (function () {
  function fmt(v) {
    if (!isFinite(v)) return '';
    if (v === 0) return '0';
    const a = Math.abs(v);
    if (a >= 1000) return String(Math.round(v * 1e4) / 1e4);
    if (a >= 1) return String(Math.round(v * 1e6) / 1e6);
    return String(parseFloat(v.toPrecision(4)));
  }

  /* ---------------- 符号去重 ---------------- */
  /**
   * @param {string[][]} grid 第一列基因符号，其余列为数值
   * @param {{method:string, skipNA:boolean}} opt method: unique | mean | max
   */
  function dedup(grid, opt) {
    const head = grid[0];
    const ns = head.length - 1;
    const groups = {};
    const order = [];
    let skipped = 0;

    for (let r = 1; r < grid.length; r++) {
      const sym = String(grid[r][0] == null ? '' : grid[r][0]).trim();
      if (!sym){ skipped++; continue; }
      if (!groups[sym]) { groups[sym] = []; order.push(sym); }
      groups[sym].push(grid[r]);
    }

    const out = [['Gene Symbol'].concat(head.slice(1))];
    let dup = 0;

    order.forEach(function (sym) {
      const list = groups[sym];
      if (list.length > 1) dup++;

      if (opt.method === 'unique' || ns === 0) {
        list.forEach(function (row, i) {
          out.push([i === 0 ? sym : sym + '.' + i].concat(row.slice(1)));
        });
      } else if (opt.method === 'mean') {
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

    return { rows: out, dup: dup, uniq: order.length, skipped: skipped, total: grid.length - 1 };
  }

  /* ---------------- ID 转换 ---------------- */
  function buildIndex(genes) {
    const byEns = {}, bySym = {}, byEz = {};
    genes.forEach(function (g) {
      if (g.ens) byEns[g.ens] = g;
      if (g.ez) byEz[String(g.ez)] = g;
      if (g.sym) {
        const k = g.sym.toUpperCase();
        (bySym[k] = bySym[k] || []).push(g);
      }
    });
    return { byEns: byEns, bySym: bySym, byEz: byEz };
  }

  function normId(raw, type) {
    let s = String(raw == null ? '' : raw).trim();
    if (!s) return '';
    if (type === 'ENSEMBL') return s.replace(/\.\d+$/, '').toUpperCase();
    if (type === 'SYMBOL') return s.toUpperCase();
    return s.replace(/\.0$/, '');
  }

  function localLookup(index, raw, type) {
    const k = normId(raw, type);
    if (!k) return null;
    if (type === 'ENSEMBL') return index.byEns[k] || null;
    if (type === 'SYMBOL') {
      const l = index.bySym[k];
      return l && l.length ? l[0] : null;
    }
    return index.byEz[k] || null;
  }

  /* Ensembl REST：只处理 ENSEMBL 与 SYMBOL 两种，逐批 200 个 */
  async function onlineLookup(ids, type, species) {
    const out = {};
    const list = ids.filter(function (v) { return v; });
    for (let i = 0; i < list.length; i += 200) {
      const chunk = list.slice(i, i + 200);
      if (type === 'ENSEMBL') {
        const r = await fetch('https://rest.ensembl.org/lookup/id', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
          body: JSON.stringify(chunk.reduce(function (a, id) { a[id] = null; return a; }, {})),
        });
        if (!r.ok) throw new Error('Ensembl 接口返回 ' + r.status);
        const js = await r.json();
        Object.keys(js).forEach(function (k) {
          const rec = js[k];
          if (rec && rec.display_name) out[k] = { sym: rec.display_name, ens: rec.id, desc: rec.description || '' };
        });
      } else if (type === 'SYMBOL') {
        const sp = (species || 'homo_sapiens').toLowerCase();
        const r = await fetch('https://rest.ensembl.org/lookup/symbol/' + sp, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
          body: JSON.stringify(chunk.reduce(function (a, id) { a[id] = null; return a; }, {})),
        });
        if (!r.ok) throw new Error('Ensembl 接口返回 ' + r.status);
        const js = await r.json();
        Object.keys(js).forEach(function (k) {
          const rec = js[k];
          if (rec && rec.id) out[k] = { sym: k, ens: rec.id, desc: rec.description || '' };
        });
      }
    }
    return out;
  }

  /**
   * 把一列 ID 转换过去，返回 { rows, hit, miss, online }
   * @param {string[][]} grid 原表，第一列为待转换 ID
   */
  async function convertIds(grid, opt, index) {
    const head = grid[0];
    const col = 0;
    const vals = grid.slice(1).map(function (r) { return String(r[col] == null ? '' : r[col]).trim(); });
    const uniq = Array.from(new Set(vals.filter(Boolean)));

    const found = {};
    let online = 0;
    const pending = [];

    uniq.forEach(function (id) {
      const hit = localLookup(index, id, opt.from);
      if (hit) found[id] = hit;
      else pending.push(id);
    });

    if (pending.length && opt.online) {
      try {
        const remote = await onlineLookup(pending, opt.from, opt.species);
        Object.keys(remote).forEach(function (k) {
          found[k] = remote[k];
          online++;
        });
      } catch (e) {
        // 在线失败不阻断：本地命中照样出结果
        console.warn(e);
        opt.onlineError = e.message;
      }
    }

    const key = opt.to === 'SYMBOL' ? 'sym' : opt.to === 'ENSEMBL' ? 'ens' : 'ez';
    const out = [['Gene Symbol'].concat(head.slice(1))];
    let hit = 0, miss = 0;

    grid.slice(1).forEach(function (r, i) {
      const id = vals[i];
      const rec = found[id];
      const v = rec ? rec[key] : '';
      if (v) hit++; else miss++;
      out.push([v || ''].concat(r.slice(1)));
    });

    return { rows: out, hit: hit, miss: miss, online: online, uniq: uniq.length };
  }

  function toCsv(rows) {
    const q = function (v) {
      const s = String(v == null ? '' : v);
      return /[",\n\r]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
    };
    return '\ufeff' + rows.map(function (r) { return r.map(q).join(','); }).join('\r\n');
  }

  return {
    dedup: dedup,
    buildIndex: buildIndex,
    convertIds: convertIds,
    toCsv: toCsv,
    fmt: fmt,
  };
})();
