/* 数据去重内核：合并重复的 gene symbol
 *
 * 场景：表达矩阵行名从 ensembl_id 换成 gene symbol 后，多个 ensembl 落到同一个
 * symbol 上，行名重复就没法做差异分析、热图、WGCNA。这里给三种处理口径：
 *   unique  —— 行数不变，重复名加 .1 .2（等价 make.unique）
 *   mean    —— 同名多行按样本求均值
 *   max     —— 同名多行按样本取最大值
 * 均值与最大值只作用于数值列，非数值列按首次出现保留。
 */
(function (root) {
  'use strict';

  const METHODS = [
    ['max', '最大值'],
    ['mean', '平均值'],
    ['unique', '. 符号生成唯一值'],
  ];

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function isNA(v) { return v === null || v === undefined || String(v).trim() === ''; }
  function toNum(v) {
    if (typeof v === 'number') return v;
    const n = parseFloat(String(v).replace(/,/g, ''));
    return isNaN(n) ? null : n;
  }
  function fmt(v) {
    if (typeof v === 'number') {
      if (!isFinite(v)) return '';
      const r = Math.round(v * 1e6) / 1e6;
      return String(r);
    }
    return String(v == null ? '' : v);
  }

  function parse(rows) {
    if (!rows || rows.length < 2) throw new Error('至少要 2 行（表头 + 数据）');
    const head = (rows[0] || []).map((h) => String(h == null ? '' : h).trim());
    const body = rows.slice(1).filter((r) => r.some((v) => !isNA(v)));
    if (!head.length) throw new Error('表头是空的');
    if (body.length < 1) throw new Error('没有数据行');
    const rowsN = body.length, colsN = head.length;
    if (colsN < 2) throw new Error('至少需要 2 列（第一列 ID，其余为数值列）');

    /* 重复统计 */
    const cnt = new Map();
    body.forEach((r) => { const k = String(r[0]); cnt.set(k, (cnt.get(k) || 0) + 1); });
    const dupRows = body.filter((r) => cnt.get(String(r[0])) > 1).length;
    const uniq = cnt.size;
    return { head, body, rowsN, colsN, dupRows, uniq, groups: cnt };
  }

  function dedup(m, method) {
    const { head, body } = m;
    const nCol = head.length - 1;

    if (method === 'unique') {
      const used = new Map();
      const out = body.map((r) => {
        const base = String(r[0]);
        const k = used.get(base) || 0;
        used.set(base, k + 1);
        return [k === 0 ? base : base + '.' + k].concat(r.slice(1));
      });
      const merged = [...m.groups.values()].filter((v) => v > 1).length;
      return { head, rows: out, srcRows: body.length, merged, method };
    }

    /* 保持首次出现顺序 */
    const order = [], bag = new Map();
    body.forEach((r) => {
      const k = String(r[0]);
      if (!bag.has(k)) { bag.set(k, []); order.push(k); }
      bag.get(k).push(r);
    });

    let merged = 0;
    const out = order.map((name) => {
      const list = bag.get(name);
      if (list.length > 1) merged++;
      const row = [name];
      for (let c = 1; c <= nCol; c++) {
        let acc = null, first = null, seen = 0;
        list.forEach((r) => {
          const v = r[c];
          const n = toNum(v);
          if (n === null) { if (first === null) first = v; return; }
          seen++;
          if (acc === null) acc = n;
          else acc = method === 'mean' ? acc + n : Math.max(acc, n);
        });
        if (acc === null) row.push(first == null ? '' : first);
        else row.push(fmt(method === 'mean' ? acc / seen : acc));
      }
      return row;
    });
    return { head, rows: out, srcRows: body.length, merged, method };
  }

  /* 矩阵表格：列多，首列固定、其余横向滚动 */
  function tableHtml(res, maxRows) {
    const limit = maxRows || 400;
    const show = res.rows.slice(0, limit);
    const nCol = res.head.length;
    const ths = res.head.map((h, i) => '<th' + (i === 0 ? ' class="key"' : '') + '>' + esc(h) + '</th>').join('');
    const trs = show.map((r) => '<tr>' + r.map((v, i) => {
      const isDupName = i === 0 && /\.\d+$/.test(String(v));
      const cls = i === 0 ? ('key' + (isDupName ? ' gen' : '')) : 'num';
      return '<td class="' + cls + '">' + esc(v) + '</td>';
    }).join('') + '</tr>').join('');
    return '<style>'
      + '.smt{width:100%;border-collapse:collapse;font-size:11.5px}'
      + '.smt th{position:sticky;top:0;background:#eef1f7;color:#3a4252;font-weight:600;padding:5px 8px;'
      + 'border:1px solid #e2e7f0;white-space:nowrap;z-index:3}'
      + '.smt th.key{left:0;z-index:4}'
      + '.smt td{padding:3px 8px;border:1px solid #eceff5;white-space:nowrap;color:#4a5262}'
      + '.smt td.num{text-align:right;font-family:Consolas,Menlo,monospace;font-size:11px}'
      + '.smt td.key{position:sticky;left:0;background:#f4f6fb;font-weight:600;color:#2f3a4d;z-index:2}'
      + '.smt tr:nth-child(even) td{background:#fafbfe}'
      + '.smt tr:nth-child(even) td.key{background:#eef1f8}'
      + '.smt td.gen{color:#b07a2a}'
      + '</style>'
      + '<div style="max-height:100%;overflow:auto;border:1px solid #e6e9f0;border-radius:6px;background:#fff">'
      + '<table class="smt"><thead><tr>' + ths + '</tr></thead><tbody>' + trs + '</tbody></table></div>'
      + (res.rows.length > limit
        ? '<div class="tk-hint" style="margin-top:4px">只显示前 ' + limit + ' 行，导出的 CSV 是全部 '
          + res.rows.length + ' 行。</div>'
        : '');
  }

  function toCsv(res) {
    const lines = [res.head.join(',')];
    res.rows.forEach((r) => {
      lines.push(r.map((v) => {
        const s = String(v == null ? '' : v);
        return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
      }).join(','));
    });
    return '\ufeff' + lines.join('\n');
  }

  root.SM = { METHODS, parse, dedup, tableHtml, toCsv, esc, fmt };
}(typeof window !== 'undefined' ? window : globalThis));
