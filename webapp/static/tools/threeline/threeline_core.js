/* 标准三线表：主表（header + 各列）+ 副表（label/unit/标签映射）→ 三线表 SVG
 *
 * 规则：
 * - 主表首列固定为 header，取值是分组标签数字；副表首两列为 label / unit，
 *   其后每列以标签数字（0,1,2...）命名。
 * - header 行：把标签数字映射为组名，表头显示「组名 (N=n)」。
 * - 若某列在副表对应行填了标签数字的名称，则按分类变量输出 "n (百分比%)"；
 *   若标签数字列全空，则按连续变量输出 Mean (SD) 与 Median [Min, Max]。
 * - 连续值按 3 位有效数字排版并四舍五入（1.355→1.36、0.16→0.160）。
 * - 行顺序按副表 label 列，不按主表列顺序；副表没列的变量不输出。
 * - skipMissing=TRUE 不显示 Missing 行；showTotal=TRUE 加 Total 列。
 * 纯 SVG，无外部依赖。
 */
(function (root) {
  'use strict';

  const DEFAULT_STYLE = {
    font: 'Arial', fontSize: 10,
    bg: '#EEF0FB', headerBg: '#DCDCF5',
    border: '#000000', text: '#222222',
    width: 760, rowH: 30, headerH: 38,
    titleSize: 13, footnoteSize: 9,
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function family(f) { return '"' + (f || 'Arial') + '", "Microsoft YaHei", sans-serif'; }
  function r2(v) { return Math.round(v * 100) / 100; }
  function num(v) {
    const s = String(v == null ? '' : v).trim().replace(/,/g, '');
    if (s === '' || /^(na|nan|null|-)$/i.test(s)) return NaN;
    const x = Number(s);
    return isFinite(x) ? x : NaN;
  }
  function sig3(v) {
    if (!isFinite(v)) return 'NA';
    if (v === 0) return '0.00';
    const dec = Math.max(0, 2 - Math.floor(Math.log10(Math.abs(v))));
    const f = Math.pow(10, dec);
    return (Math.round((v + Number.EPSILON * Math.sign(v)) * f) / f).toFixed(dec);
  }
  function textW(s, size) {
    let w = 0;
    for (const ch of String(s)) w += /[\u3400-\u9fff\uff00-\uffef]/.test(ch) ? 1 : 0.56;
    return w * size;
  }

  /* mainRows[0] = ['header', var1, var2, ...]；mapRows[0] = ['label','unit', code...] */
  function compute(mainRows, mapRows, params) {
    params = params || {};
    if (!mainRows || mainRows.length < 2) throw new Error('主表至少要有表头和一行数据');
    if (!mapRows || mapRows.length < 2) throw new Error('副表至少要有表头和一行映射');
    const mh = (mainRows[0] || []).map((x) => String(x == null ? '' : x).trim());
    if (mh[0].toLowerCase() !== 'header') throw new Error('主表第一列必须是 header');
    const th = (mapRows[0] || []).map((x) => String(x == null ? '' : x).trim());
    if (th[0].toLowerCase() !== 'label' || th[1].toLowerCase() !== 'unit') {
      throw new Error('副表前两列必须是 label / unit');
    }
    const codes = th.slice(2).filter(Boolean);
    if (!codes.length) throw new Error('副表至少要有标签数字列（0、1、2...）');

    const vars = mh.slice(1).filter(Boolean);
    const data = mainRows.slice(1).map((r) => ({
      group: String(r[0] == null ? '' : r[0]).trim(),
      values: vars.map((_, j) => num(r[j + 1])),
    })).filter((x) => x.group);
    if (!data.length) throw new Error('主表没有有效数据行');

    /* 副表映射：label -> { unit, codes: {code: 名称} } */
    const map = {};
    const labelOrder = [];
    for (let i = 1; i < mapRows.length; i++) {
      const r = mapRows[i] || [];
      const key = String(r[0] == null ? '' : r[0]).trim();
      if (!key) continue;
      if (!map[key]) { map[key] = { unit: String(r[1] == null ? '' : r[1]).trim(), codes: {} }; labelOrder.push(key); }
      codes.forEach((c, j) => {
        const v = String(r[j + 2] == null ? '' : r[j + 2]).trim();
        if (v) map[key].codes[c] = v;
      });
    }
    if (!map.header || !Object.keys(map.header.codes).length) {
      throw new Error('副表必须包含 header 行并填写分组名称');
    }

    const groupNames = codes.map((c) => map.header.codes[c]).filter(Boolean);
    const groupCodes = codes.filter((c) => map.header.codes[c]);
    const N = {};
    groupCodes.forEach((g) => { N[g] = data.filter((d) => d.group === g).length; });

    const skipMissing = params.skipMissing === true || params.skipMissing === 'true';
    const showTotal = params.showTotal === true || params.showTotal === 'true';
    const headers = groupNames.map((nm, i) => nm + ' (N=' + N[groupCodes[i]] + ')');
    if (showTotal) headers.push('Total (N=' + data.length + ')');

    const rows = [];   // { label, values:[], isHeader:boolean }
    labelOrder.forEach((key) => {
      if (key === 'header' || vars.indexOf(key) < 0) return;
      const info = map[key];
      const colIdx = vars.indexOf(key);
      const unit = info.unit ? ' (' + info.unit + ')' : '';
      rows.push({ label: key + unit, values: headers.map(() => ''), isHeader: true });

      const usedCodes = codes.filter((c) => info.codes[c]);
      if (usedCodes.length) {
        usedCodes.forEach((code) => {
          const vals = groupCodes.map((g) => {
            const sub = data.filter((d) => d.group === g);
            const target = num(code);
            const n = sub.filter((d) => num(d.values[colIdx]) === target).length;
            const den = N[g] || 1;
            return n + ' (' + (100 * n / den).toFixed(1) + '%)';
          });
          if (showTotal) {
            const n = data.filter((d) => num(d.values[colIdx]) === num(code)).length;
            vals.push(n + ' (' + (100 * n / (data.length || 1)).toFixed(1) + '%)');
          }
          rows.push({ label: info.codes[code], values: vals, isHeader: false });
        });
        if (!skipMissing) {
          const vals = groupCodes.map((g) => {
            const sub = data.filter((d) => d.group === g);
            const n = sub.filter((d) => !isFinite(d.values[colIdx])).length;
            const den = N[g] || 1;
            return n + ' (' + (100 * n / den).toFixed(1) + '%)';
          });
          if (showTotal) {
            const n = data.filter((d) => !isFinite(d.values[colIdx])).length;
            vals.push(n + ' (' + (100 * n / (data.length || 1)).toFixed(1) + '%)');
          }
          if (vals.some((v) => !/^0 \(0\.0%\)$/.test(v))) {
            rows.push({ label: 'Missing', values: vals, isHeader: false });
          }
        }
      } else {
        const stats = groupCodes.map((g) => {
          const v = data.filter((d) => d.group === g)
            .map((d) => d.values[colIdx]).filter(isFinite);
          return {
            mean: v.length ? sig3(v.reduce((a, b) => a + b, 0) / v.length) : 'NA',
            sd: v.length > 1 ? sig3(Math.sqrt(
              v.reduce((s, x) => s + (x - v.reduce((a, b) => a + b, 0) / v.length) ** 2, 0)
              / (v.length - 1))) : 'NA',
            med: v.length ? sig3(median(v)) : 'NA',
            min: v.length ? sig3(Math.min.apply(null, v)) : 'NA',
            max: v.length ? sig3(Math.max.apply(null, v)) : 'NA',
          };
        });
        if (showTotal) {
          const v = data.map((d) => d.values[colIdx]).filter(isFinite);
          stats.push({
            mean: v.length ? sig3(v.reduce((a, b) => a + b, 0) / v.length) : 'NA',
            sd: v.length > 1 ? sig3(Math.sqrt(
              v.reduce((s, x) => s + (x - v.reduce((a, b) => a + b, 0) / v.length) ** 2, 0)
              / (v.length - 1))) : 'NA',
            med: v.length ? sig3(median(v)) : 'NA',
            min: v.length ? sig3(Math.min.apply(null, v)) : 'NA',
            max: v.length ? sig3(Math.max.apply(null, v)) : 'NA',
          });
        }
        rows.push({ label: 'Mean (SD)',
          values: stats.map((s) => s.mean + ' (' + s.sd + ')'), isHeader: false });
        rows.push({ label: 'Median [Min, Max]',
          values: stats.map((s) => s.med + ' [' + s.min + ', ' + s.max + ']'), isHeader: false });
      }
    });
    if (!rows.length) throw new Error('副表 label 列没有匹配到主表变量');

    return { headers, rows, groupCodes, groupNames, N, n: data.length,
      title: params.title || '', footnote: params.footnote || '' };
  }

  function median(v) {
    const a = v.slice().sort((x, y) => x - y);
    const m = Math.floor(a.length / 2);
    return a.length % 2 ? a[m] : (a[m - 1] + a[m]) / 2;
  }

  function render(res, styleIn) {
    if (!res) return '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="60"><text x="10" y="35">无数据</text></svg>';
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    const fs = Number(st.fontSize) || 10;
    const rowH = Math.max(20, Number(st.rowH) || 30);
    const headH = Math.max(28, Number(st.headerH) || 38);
    const titleH = res.title ? Number(st.titleSize) + 12 : 0;
    const footH = res.footnote ? Number(st.footnoteSize) + 10 : 0;
    const labelW = Math.max(110, Math.ceil(Math.max.apply(null,
      [''].concat(res.rows.map((r) => r.label)).map((s) => textW(s, fs)))) + 24);
    const ncol = res.headers.length;
    const valW = Math.max(96, Math.ceil(Math.max.apply(null,
      [''].concat(res.rows.reduce((a, r) => a.concat(r.values), []), res.headers)
        .map((s) => textW(String(s).split('\n')[0], fs)))) + 26);
    const W = Math.max(420, Number(st.width) || (labelW + ncol * valW + 24));
    const bodyW = W - 24;
    const colW = (bodyW - labelW) / ncol;
    const H = Math.ceil(titleH + footH + headH + res.rows.length * rowH + 24);
    const x0 = 12;
    const yTop = titleH + 12;
    const yHead = yTop + headH;
    const yBot = yHead + res.rows.length * rowH;

    const p = [];
    p.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(family(st.font)) + '">');
    p.push('<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');
    if (res.title) {
      p.push('<text x="' + r2(W / 2) + '" y="' + r2(titleH)
        + '" font-size="' + st.titleSize + '" font-weight="600" fill="#222222"'
        + ' text-anchor="middle">' + esc(res.title) + '</text>');
    }
    p.push('<rect x="' + x0 + '" y="' + yTop + '" width="' + bodyW + '" height="'
      + (yBot - yTop) + '" fill="' + esc(st.bg) + '"/>');
    p.push('<rect x="' + x0 + '" y="' + yTop + '" width="' + bodyW + '" height="'
      + headH + '" fill="' + esc(st.headerBg) + '"/>');

    const top = 1.5, thin = 0.8;
    p.push('<line x1="' + x0 + '" y1="' + yTop + '" x2="' + (x0 + bodyW)
      + '" y2="' + yTop + '" stroke="' + esc(st.border) + '" stroke-width="' + top + '"/>');
    p.push('<line x1="' + x0 + '" y1="' + yHead + '" x2="' + (x0 + bodyW)
      + '" y2="' + yHead + '" stroke="' + esc(st.border) + '" stroke-width="' + thin + '"/>');
    p.push('<line x1="' + x0 + '" y1="' + yBot + '" x2="' + (x0 + bodyW)
      + '" y2="' + yBot + '" stroke="' + esc(st.border) + '" stroke-width="' + top + '"/>');

    res.headers.forEach((h, i) => {
      const cx = x0 + labelW + (i + 0.5) * colW;
      const parts = String(h).split('\n');
      parts.forEach((line, k) => {
        const y = yTop + headH / 2 + (k - (parts.length - 1) / 2) * fs * 1.2 + fs * 0.35;
        p.push('<text x="' + r2(cx) + '" y="' + r2(y) + '" font-size="' + fs
          + '" font-weight="600" fill="' + esc(st.text) + '" text-anchor="middle">'
          + esc(line) + '</text>');
      });
    });

    res.rows.forEach((row, i) => {
      const y = yHead + (i + 0.5) * rowH + fs * 0.35;
      p.push('<text x="' + (x0 + 4) + '" y="' + r2(y) + '" font-size="' + fs
        + (row.isHeader ? '" font-weight="600"' : '"')
        + ' fill="' + esc(st.text) + '">' + esc(row.label) + '</text>');
      row.values.forEach((v, j) => {
        if (!v) return;
        const cx = x0 + labelW + (j + 0.5) * colW;
        p.push('<text x="' + r2(cx) + '" y="' + r2(y) + '" font-size="' + fs
          + '" fill="' + esc(st.text) + '" text-anchor="middle">' + esc(v) + '</text>');
      });
    });
    if (res.footnote) {
      p.push('<text x="' + x0 + '" y="' + (yBot + footH + 2)
        + '" font-size="' + st.footnoteSize + '" fill="#555555">' + esc(res.footnote) + '</text>');
    }
    p.push('</svg>');
    return p.join('');
  }

  function toCsv(res) {
    if (!res) return '';
    const lines = [[''].concat(res.headers).join(',')];
    res.rows.forEach((r) => lines.push([r.label].concat(r.values).join(',')));
    return lines.join('\n');
  }

  root.TLT = { DEFAULT_STYLE, compute, render, toCsv };
})(window);
