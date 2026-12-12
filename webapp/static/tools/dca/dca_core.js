/* DCA（决策曲线）内核
 *
 * 净获益的定义
 * -----------
 * 把阈值 pt 以上的样本判为阳性、采取干预。设 TP/FP 为该阈值下的真/假阳性数，n 为总样本：
 *
 *     NB = TP/n − (FP/n) · pt/(1−pt)
 *
 * 第二项是"误伤代价"：把阴性判成阳性，相当于用 pt/(1−pt) 的权重去抵消一个真阳性。
 * pt 越大，这一项越重——阈值高到 0.5 时，一个假阳性要拿一个真阳性来抵。
 *
 * 两条参考线
 * ---------
 * All（全部干预）：TP = n_pos、FP = n_neg，NB = prev − (1−prev)·pt/(1−pt)，随 pt 单调下降；
 * None（都不干预）：NB ≡ 0。
 * 模型曲线只有在某个阈值区间里高于这两条线，才算"值得用"。
 *
 * 一个容易被忽略的前提
 * ------------------
 * DCA 要求输入是**概率**。上传的"预测值"如果是表达量或评分（比如本例 0–15），
 * 直接当概率会让所有样本在所有阈值下都判阳，模型曲线会退化成 All 线。
 * 这里做一次范围检测：全在 [0,1] 就按概率用；否则按 min-max 归一到 [0,1]，
 * 并在状态栏明确写出"已归一化"。这是粗转换，严格的 DCA 应该用 logistic 校准后的概率。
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

  /* ============================ 解析 ============================ */
  function parse(rows) {
    if (!rows || rows.length < 12) throw new Error('至少要有表头 + 11 行样本');
    const head = rows[0].map((v) => String(v == null ? '' : v).trim());
    const body = rows.slice(1).filter((r) => r && r.some((v) => String(v == null ? '' : v).trim() !== ''));
    if (body.length < 10) throw new Error('有效样本太少（' + body.length + ' 行）');

    const names = head.slice(1);
    if (!names.length) throw new Error('除首列结局外，至少要有 1 列模型预测值');
    if (names.length > 12) throw new Error('模型列有 ' + names.length + ' 个，超过 12 个，图会挤成一团');

    const y = [];
    const keep = [];
    let badY = 0;
    for (let i = 0; i < body.length; i++) {
      const v = toNum(body[i][0]);
      if (!isFinite(v)) { badY++; continue; }
      y.push(v > 0.5 ? 1 : 0);
      keep.push(i);
    }
    if (keep.length < 10) throw new Error('结局列有效值不足 10 行');
    const nPos = y.reduce((s, v) => s + v, 0);
    if (nPos < 3 || keep.length - nPos < 3) {
      throw new Error('两组样本太少（阳性 ' + nPos + ' / 阴性 ' + (keep.length - nPos)
        + '）。DCA 在少数类 < 3 例时曲线会剧烈跳变。');
    }

    const models = [];
    const normalized = [];
    for (let j = 0; j < names.length; j++) {
      const raw = new Float64Array(keep.length);
      let miss = 0;
      for (let a = 0; a < keep.length; a++) {
        const v = toNum(body[keep[a]][j + 1]);
        if (!isFinite(v)) { miss++; raw[a] = NaN; } else raw[a] = v;
      }
      if (miss > keep.length * 0.3) {
        throw new Error('「' + names[j] + '」缺失 ' + miss + ' 个（超过 30%），先补全再做 DCA');
      }
      const ok = Array.from(raw).filter((v) => isFinite(v)).sort((p, q) => p - q);
      const med = ok.length ? ok[Math.floor(ok.length / 2)] : 0;
      let lo = Infinity, hi = -Infinity;
      for (let a = 0; a < raw.length; a++) {
        if (!isFinite(raw[a])) raw[a] = med;
        if (raw[a] < lo) lo = raw[a];
        if (raw[a] > hi) hi = raw[a];
      }
      let p = new Float64Array(keep.length);
      let how = 'prob';
      if (lo >= 0 && hi <= 1 && hi > lo) {
        p.set(raw);
      } else if (hi > lo) {
        for (let a = 0; a < raw.length; a++) p[a] = (raw[a] - lo) / (hi - lo);
        how = 'minmax';
        normalized.push(names[j]);
      } else {
        throw new Error('「' + names[j] + '」是常数列，无法用于 DCA');
      }
      models.push({ name: names[j], p, how, min: lo, max: hi });
    }

    const yArr = new Uint8Array(keep.length);
    for (let i = 0; i < y.length; i++) yArr[i] = y[i];

    return {
      y: yArr,
      n: keep.length, nPos, nNeg: keep.length - nPos,
      prev: nPos / keep.length,
      models, normalized, dropped: badY,
      outcomeName: head[0] || 'status',
    };
  }

  /* ============================ 净获益 ============================ */
  /* 阈值网格：默认 0.01–0.90、步长 0.01。pt→1 时 pt/(1−pt) 发散，All 线会掉到 -80 这种量级，
   * 把整个 y 轴压扁；临床上 0.9 以上也基本没人用，所以默认不画那一段。 */
  function grid(opt) {
    const from = Math.max(0.001, +(opt.from == null ? 0.01 : opt.from));
    const to = Math.min(0.999, +(opt.to == null ? 0.9 : opt.to));
    const step = Math.max(0.002, Math.min(0.05, +(opt.step || 0.01)));
    const out = [];
    for (let v = from; v <= to + 1e-9; v += step) out.push(+v.toFixed(6));
    return out;
  }

  function netBenefit(y, p, pt) {
    let tp = 0, fp = 0;
    for (let i = 0; i < y.length; i++) {
      if (p[i] >= pt) { if (y[i]) tp++; else fp++; }
    }
    const n = y.length;
    const w = pt / (1 - pt);
    return tp / n - (fp / n) * w;
  }

  function compute(data, opt) {
    const pts = grid(opt || {});
    const yy = data.y;
    const series = data.models.map((m) => ({
      name: m.name,
      nb: pts.map((pt) => netBenefit(yy, m.p, pt)),
    }));
    const all = pts.map((pt) => data.prev - (1 - data.prev) * (pt / (1 - pt)));
    return { pts, series, all, none: pts.map(() => 0) };
  }

  /* ============================ 导出 ============================ */
  function csvOf(res, data) {
    const head = ['threshold', 'All'].concat(res.series.map((s) => s.name));
    const lines = [head.join(',')];
    res.pts.forEach((pt, i) => {
      const row = [pt.toFixed(3), res.all[i].toFixed(6)]
        .concat(res.series.map((s) => s.nb[i].toFixed(6)));
      lines.push(row.join(','));
    });
    lines.push('');
    lines.push('# n=' + data.n + '（阳性 ' + data.nPos + ' / 阴性 ' + data.nNeg + '），患病率 '
      + (data.prev * 100).toFixed(1) + '%');
    return lines.join('\n');
  }

  root.DCA = { parse, grid, netBenefit, compute, csvOf };
})(typeof globalThis !== 'undefined' ? globalThis : this);
