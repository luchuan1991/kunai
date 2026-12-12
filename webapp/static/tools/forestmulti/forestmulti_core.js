/* 多列森林图内核
 *
 * 输入是一张"横着拼起来"的表：
 *   Variables | Estimate | Lower | Upper | 描述列 | ColumnForGraph | Estimate | Lower | Upper | ...
 * 每个分组以 Estimate/Lower/Upper 三列开头，用一列名为 ColumnForGraph 的空列标出森林图的位置。
 *
 * 这里只做解析与几何计算，不画图：
 *   - 找分组（三连列 + 图形列）；
 *   - 判断哪些行是亚组标题（无数据，且上一行有数据或它是首行）；
 *   - 每个分组各自算 log 轴的范围与刻度（各组的效应值量级差别很大，共用一个轴会挤成一团）。
 */
(function (root) {
  'use strict';

  const NA_RE = /^(na|n\/a|null|nan|none|\.|-|—|\/)$/i;

  function toNum(v) {
    if (v == null) return NaN;
    if (typeof v === 'number') return isFinite(v) ? v : NaN;
    const s = String(v).trim();
    if (!s || NA_RE.test(s)) return NaN;
    const x = Number(s.replace(/,/g, ''));
    return isFinite(x) ? x : NaN;
  }

  function normHeader(s) {
    return String(s == null ? '' : s).replace(/\s+/g, '').toLowerCase();
  }

  /* ============================ 解析 ============================ */
  function parse(rows, opt) {
    const o = opt || {};
    if (!rows || rows.length < 3) throw new Error('至少要有表头 + 2 行数据');
    const head = rows[0].map((v) => String(v == null ? '' : v).trim());
    const body = rows.slice(1).filter((r) => r && r.some((v) => String(v == null ? '' : v).trim() !== ''));
    if (!body.length) throw new Error('表头下面没有数据');

    /* 找分组：Estimate/Lower/Upper 必须是连续三列，且顺序不能错 */
    const blocks = [];
    for (let j = 1; j < head.length; j++) {
      if (normHeader(head[j]) !== 'estimate') continue;
      if (normHeader(head[j + 1]) !== 'lower' || normHeader(head[j + 2]) !== 'upper') {
        throw new Error('第 ' + (j + 1) + ' 列是 Estimate，但后面两列不是 Lower/Upper（'
          + head.slice(j, j + 3).join(' | ') + '）');
      }
      /* 图形列：从 Upper 之后开始找 ColumnForGraph */
      let graphJ = -1;
      for (let k = j + 3; k < head.length; k++) {
        if (normHeader(head[k]) === 'columnforgraph') { graphJ = k; break; }
        if (normHeader(head[k]) === 'estimate') break;
      }
      if (graphJ < 0) {
        throw new Error('第 ' + (j + 1) + ' 列所在的分组缺少 ColumnForGraph 列（'
          + head.slice(j, j + 4).join(' | ') + '…）');
      }
      /* 描述列：Upper 与图形列之间的第一列（可以没有） */
      const textJ = graphJ > j + 3 ? j + 3 : -1;
      blocks.push({ est: j, low: j + 1, up: j + 2, text: textJ, graph: graphJ });
      j = graphJ;
    }
    if (!blocks.length) {
      throw new Error('没找到 Estimate/Lower/Upper 三连列，检查表头是否写成了 '
        + head.slice(0, 6).join(' | '));
    }
    if (blocks.length > 6) throw new Error('分组有 ' + blocks.length + ' 个，一行放不下，最多 6 个');

    /* 行：无数据的行按"亚组标题"处理（首行，或上一行有数据） */
    const items = [];
    let prevHadData = false;
    let nData = 0;
    for (const r of body) {
      const label = String(r[0] == null ? '' : r[0]).trim();
      if (!label) { prevHadData = false; continue; }
      const cells = blocks.map((b) => ({
        est: toNum(r[b.est]), low: toNum(r[b.low]), up: toNum(r[b.up]),
        text: b.text >= 0 ? String(r[b.text] == null ? '' : r[b.text]).trim() : '',
      }));
      const has = cells.some((c) => isFinite(c.est));
      const isHeader = !has && (!items.length || prevHadData);
      items.push({ label, cells, has, isHeader });
      if (has) nData++;
      prevHadData = has;
    }
    if (!nData) throw new Error('所有行的 Estimate 都是空的，检查数据是否放在正确的位置');

    /* 首行 overall：参数说"是"时，把第一条数据行抽出来放到最底部 */
    let overall = null;
    if (o.overall) {
      /* 参数说的是"表格第二行"（除表头外首行），不是"第一条有数据的行"。
       * 首行若本身是亚组标题（比如 Age），就不存在 overall，直接不抽。 */
      const idx = items.length && items[0].has ? 0 : -1;
      if (idx >= 0) {
        overall = items[idx];
        overall.label = overall.label || 'Overall';
        items.splice(idx, 1);
        /* 抽走后要重新判断标题属性：规则与首次一致——无数据，且是首行或上一行有数据。
         * 这里若写成 isHeader = !prevHas 会把「60-70」这种参照组翻成标题。 */
        let prevHas = false;
        items.forEach((it, i) => {
          if (!it.has) it.isHeader = (i === 0) || prevHas;
          prevHas = it.has;
        });
      }
    }

    /* 每个分组的取值范围（log 轴），并把 1 强制包含进来 */
    blocks.forEach((b, bi) => {
      let lo = Infinity, hi = -Infinity, n = 0;
      const push = (cell) => {
        if (!isFinite(cell.low) || !isFinite(cell.up) || cell.low <= 0) return;
        lo = Math.min(lo, cell.low);
        hi = Math.max(hi, Math.min(cell.up, 1e6));
        n++;
      };
      items.forEach((it) => { if (it.has) push(it.cells[bi]); });
      if (overall) push(overall.cells[bi]);
      if (!n) { lo = 0.5; hi = 2; }
      lo = Math.min(lo, 1);
      hi = Math.max(hi, 1);
      const padLo = Math.pow(10, Math.log10(lo) - 0.06);
      const padHi = Math.pow(10, Math.log10(hi) + 0.06);
      b.range = { lo: padLo, hi: padHi };
      b.n = n;
    });

    return {
      head, blocks, items, overall,
      nBlocks: blocks.length,
      nRows: items.length,
      nData,
      labels: items.map((it) => it.label),
    };
  }

  /* log 轴刻度：1-2-5 三个档位，落在区间内即可。
   * 返回 [{v, label}]，label 已经按位宽取好小数（0.1 不写成 0.10）。 */
  function logTicks(lo, hi) {
    const out = [];
    const mant = [1, 2, 5];
    for (let e = Math.floor(Math.log10(lo)) - 1; e <= Math.ceil(Math.log10(hi)) + 1; e++) {
      for (const m of mant) {
        const v = m * Math.pow(10, e);
        if (v < lo * 0.999 || v > hi * 1.001) continue;
        out.push(v);
      }
    }
    out.sort((a, b) => a - b);
    /* 去重（浮点误差可能产生 0.9999999 与 1） */
    const uniq = [];
    out.forEach((v) => {
      if (!uniq.length || Math.abs(v - uniq[uniq.length - 1]) > 1e-9 * Math.max(1, v)) uniq.push(v);
    });
    return uniq.map((v) => ({ v, label: fmtTick(v) }));
  }

  function fmtTick(v) {
    if (v >= 1) return String(+v.toFixed(0));
    const s = v.toFixed(3).replace(/0+$/, '').replace(/\.$/, '');
    return s;
  }

  /* 文本描述：数据里没给描述列时，用 Estimate (Lower, Upper) 自动拼 */
  function autoText(cell, digits) {
    if (!isFinite(cell.est)) return '';
    const d = digits == null ? 2 : digits;
    const f = (v) => (isFinite(v) ? (+v).toFixed(d) : '—');
    return f(cell.est) + ' (' + f(cell.low) + ', ' + f(cell.up) + ')';
  }

  function csvOf(res) {
    const head = ['Variables'];
    res.blocks.forEach((b, i) => {
      head.push('G' + (i + 1) + '_Estimate', 'G' + (i + 1) + '_Lower', 'G' + (i + 1) + '_Upper');
    });
    const lines = [head.join(',')];
    const row = (it) => {
      const cols = [it.label];
      it.cells.forEach((c) => {
        cols.push(isFinite(c.est) ? c.est : '', isFinite(c.low) ? c.low : '', isFinite(c.up) ? c.up : '');
      });
      lines.push(cols.join(','));
    };
    res.items.forEach((it) => { if (!it.isHeader) row(it); });
    if (res.overall) row(res.overall);
    return lines.join('\n');
  }

  root.FMULTI = { parse, logTicks, autoText, csvOf, toNum, fmtTick };
}(typeof window !== 'undefined' ? window : globalThis));
