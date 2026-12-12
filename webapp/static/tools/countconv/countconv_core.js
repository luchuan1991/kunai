/* Count / FPKM / TPM 转换核心
 *
 * 三条路径都按 eff_length（有效长度）计算，与 RSEM / kallisto / salmon 口径一致：
 *   TPM  = (count/L) / Σ(count/L) × 1e6        每列合计恒为 1e6
 *   FPKM = count / (L/1000) / (Σcount/1e6)
 *   由 FPKM 求 TPM 不需要长度，只看相对比例
 *
 * 注意：TPM 与 FPKM 数学上互为线性变换，用同一组 count 算出来的 TPM 必然相同；
 * 但直接把一张 FPKM 表当输入时，结果取决于表里本身就是 FPKM，这个前提由调用方保证。
 */
'use strict';

const CC = (function () {
  const LABEL = {
    count2fpkm: 'count → FPKM',
    count2tpm: 'count → TPM',
    fpkm2tpm: 'FPKM → TPM',
  };

  function fmt(v) {
    if (!isFinite(v)) return '';
    if (v === 0) return '0';
    const a = Math.abs(v);
    if (a >= 1000) return String(Math.round(v));
    if (a >= 1) return String(Math.round(v * 1e4) / 1e4);
    return String(parseFloat(v.toPrecision(4)));
  }

  /**
   * @param {{ids:string[], samples:string[], X:number[][]}} input 基因 × 样本
   * @param {{log2:boolean, type:string, outLog2:boolean, lens:Object}} opt
   */
  function convert(input, opt) {
    const ns = input.samples.length;
    const needLen = opt.type !== 'fpkm2tpm';
    const rows = [];
    let skipped = 0;

    for (let i = 0; i < input.ids.length; i++) {
      const id = input.ids[i];
      let len = 1;
      if (needLen) {
        len = Number(opt.lens[id]) || 0;
        if (!len) { skipped++; continue; }
      }
      const raw = new Float64Array(ns);
      for (let c = 0; c < ns; c++) {
        let v = input.X[i][c];
        if (opt.log2) v = Math.pow(2, v) - 1;
        raw[c] = isFinite(v) ? v : 0;
      }
      rows.push({ id: id, len: len, raw: raw });
    }

    const out = rows.map(function () { return new Float64Array(ns); });

    for (let c = 0; c < ns; c++) {
      if (opt.type === 'count2tpm') {
        let sum = 0;
        const rate = new Float64Array(rows.length);
        for (let i = 0; i < rows.length; i++) {
          const t = rows[i].raw[c] / rows[i].len;
          rate[i] = t;
          sum += t;
        }
        for (let i = 0; i < rows.length; i++) out[i][c] = sum > 0 ? rate[i] / sum * 1e6 : 0;
      } else if (opt.type === 'count2fpkm') {
        let total = 0;
        for (let i = 0; i < rows.length; i++) total += rows[i].raw[c];
        for (let i = 0; i < rows.length; i++) {
          out[i][c] = total > 0
            ? rows[i].raw[c] / (rows[i].len / 1000) / (total / 1e6)
            : 0;
        }
      } else {
        let sum = 0;
        for (let i = 0; i < rows.length; i++) sum += rows[i].raw[c];
        for (let i = 0; i < rows.length; i++) out[i][c] = sum > 0 ? rows[i].raw[c] / sum * 1e6 : 0;
      }
    }

    let colSum = 0;
    for (let i = 0; i < rows.length; i++) colSum += out[i][0];
    let maxRaw = 0;
    for (let i = 0; i < rows.length; i++) {
      for (let c = 0; c < ns; c++) if (rows[i].raw[c] > maxRaw) maxRaw = rows[i].raw[c];
    }

    const X = rows.map(function (r, i) {
      const line = [];
      for (let c = 0; c < ns; c++) {
        let v = out[i][c];
        if (opt.outLog2) v = Math.log2(v + 1);
        line.push(fmt(v));
      }
      return line;
    });

    return {
      ids: rows.map(function (r) { return r.id; }),
      samples: input.samples,
      X: X,
      skipped: skipped,
      kept: rows.length,
      colSum: colSum,
      maxRaw: maxRaw,
    };
  }

  function toCsv(res) {
    const q = function (s) {
      const t = String(s == null ? '' : s);
      return /[",\n]/.test(t) ? '"' + t.replace(/"/g, '""') + '"' : t;
    };
    const lines = [['Gene', res.samples.join(',')].map(q).join(',')];
    for (let i = 0; i < res.ids.length; i++) {
      lines.push([q(res.ids[i])].concat(res.X[i].map(q)).join(','));
    }
    return lines.join('\r\n');
  }

  return { convert: convert, toCsv: toCsv, fmt: fmt, LABEL: LABEL };
})();
