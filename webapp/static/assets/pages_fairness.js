/* 亚组审计。按组汇总判别、决策和校准，再与预设参照组比较。 */
Pages.fairness = function (view) {
  setTitle('模型公平性体检',
    '<a href="#/">概览</a> / <a href="#/market?sec=analysis">技能市场</a> / 公平性体检', 'stats');

  const el = (key) => view.querySelector('#fa-' + key);
  const metrics = { auc: 'AUC', sens: '敏感度', fpr: '假阳性率', ppv: 'PPV',
    pos_rate: '预测阳性率', ece: 'ECE', mean_pred: '平均预测概率' };
  const keys = Object.keys(metrics);
  const counts = { n: '例数', pos: '实际阳性', tp: 'TP', fp: 'FP', tn: 'TN', fn: 'FN' };
  const fmt = (v) => v == null ? '—' : v.toFixed(4);
  const signed = (v) => (v > 0 ? '+' : '') + fmt(v);
  let revision = 0;

  view.innerHTML = `
    <div class="card tight">
      <div class="row spread"><b style="font-size:17px">模型公平性体检</b>
        <button class="btn sm ghost" id="fa-back">← 返回分析工具</button></div>
      <div class="sub">使用同一模型的独立验证数据，按预设亚组比较判别能力、误判率和校准误差。</div>
      <div class="fa-sec row spread"><b>验证数据</b><span id="fa-hint"></span></div>
      <div class="row" style="gap:8px;flex-wrap:wrap">
        <button class="btn sm" id="fa-demo">载入本地示例（3 组 825 例）</button>
        <input type="file" id="fa-file" accept=".csv,.tsv,.txt" hidden>
        <button class="btn sm ghost" id="fa-pick">导入 CSV / TSV</button>
        <span class="sub">每人一行，依次为分组、预测概率（0–1）和实际结局（0/1）。</span>
      </div>
      <textarea id="fa-table" aria-label="验证数据" class="fa-ta" rows="5" placeholder="group,prob,label&#10;A,0.82,1&#10;B,0.31,0"></textarea>
      <div class="fa-form">
        <label>判定阈值<input class="fa-num" id="fa-thr" type="number" min="0.05" max="0.95" step="any" value="0.5"></label>
        <label>参照组<input class="fa-num" id="fa-ref" placeholder="默认选最大组"></label>
        <label>Bootstrap 次数<input class="fa-num" id="fa-boot" type="number" min="2" max="10000" value="400"></label>
        <label>随机种子<input class="fa-num" id="fa-seed" type="number" min="0" value="11"></label>
        <button class="btn primary" id="fa-run">开始审计</button>
      </div>
      <div class="sub" id="fa-st" role="status"></div>
    </div>
    <div id="fa-out"></div>`;

  function reset() {
    revision++;
    el('out').replaceChildren();
    el('st').textContent = '';
    el('run').disabled = false;
    el('demo').disabled = false;
  }

  function gapChart(gaps) {
    const colors = ['#2766bb', '#138478', '#9256b2', '#c57823', '#4d588d', '#ad4e6a', '#477f38'];
    const extent = Math.max(0.05, ...gaps.flatMap((g) => keys.map((k) => Math.abs(g[k] ?? 0))));
    const scale = Math.ceil(extent * 20) / 20;
    const width = 560, mid = 310;
    const step = 16 + 10 * gaps.length;
    const height = 28 + keys.length * step;
    let bars = '';
    keys.forEach((key, i) => {
      const center = 22 + (i + 0.5) * step;
      bars += `<text x="82" y="${center + 4}" text-anchor="end">${metrics[key]}</text>`;
      gaps.forEach((g, j) => {
        if (g[key] == null) return;
        const dx = 212 * g[key] / scale;
        const y = center + (j - (gaps.length - 1) / 2) * 10 - 4;
        bars += `<rect x="${mid + Math.min(0, dx)}" y="${y}" width="${Math.max(1, Math.abs(dx))}" height="8" rx="2" fill="${colors[j]}">
          <title>${esc(g.name)} · ${metrics[key]} ${signed(g[key])}</title></rect>`;
      });
    });
    return '<div class="fa-legend">' + gaps.map((g, i) =>
      `<span><i style="background:${colors[i]}"></i>${esc(g.name)}</span>`).join('') + '</div>'
      + `<div class="fa-scroll"><svg class="fa-svg" role="img" aria-label="各组与参照组的差值" viewBox="0 0 ${width} ${height}">
        <g fill="#53667c" font-size="13"><line x1="${mid}" x2="${mid}" y1="18" y2="${height}" stroke="#a9b9ca"/>
        <g text-anchor="middle"><text x="98" y="13">−${scale.toFixed(2)}</text><text x="${mid}" y="13">0</text>
        <text x="522" y="13">+${scale.toFixed(2)}</text></g>${bars}</g></svg></div>`;
  }

  function download(r) {
    const fields = { ...counts, prev: '实际阳性率', ...metrics, spec: '特异度', npv: 'NPV' };
    const rows = [['范围', '组名', '参照组', '阈值', 'Bootstrap 次数', '随机种子', ...Object.values(fields),
      ...keys.flatMap((k) => ['差值', '95%下限', '95%上限', '有效重复'].map((item) => metrics[k] + item))]];
    for (const group of [r.overall, ...r.groups]) {
      const diff = r.gaps.find((g) => g.name === group.name);
      rows.push([group.name == null ? '总体' : '亚组', group.name, r.reference, r.threshold, r.boot, r.seed,
        ...Object.keys(fields).map((k) => group[k]),
        ...keys.flatMap((k) => [diff?.[k], diff?.['ci_' + k]?.[0], diff?.['ci_' + k]?.[1], diff?.['valid_' + k]])]);
    }
    const cell = (value) => {
      const safe = typeof value === 'string' && /^[=+@-]/.test(value) ? "'" + value : value;
      return '"' + String(safe ?? '').replace(/"/g, '""') + '"';
    };
    const csv = rows.map((row) => row.map(cell).join(',')).join('\r\n');
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob(['\uFEFF' + csv], { type: 'text/csv;charset=utf-8' }));
    a.download = '模型公平性_亚组审计.csv';
    a.click();
    URL.revokeObjectURL(a.href);
  }

  function table(headers, rows) {
    return `<div class="fa-scroll"><table class="fa-tbl"><thead><tr>${headers.map((h) => '<th>' + h + '</th>').join('')}</tr></thead>
      <tbody>${rows.map((row) => '<tr>' + row.map((v) => '<td>' + v + '</td>').join('') + '</tr>').join('')}</tbody></table></div>`;
  }

  function paint(r) {
    const groupName = (g) => esc(g.name) + (g.name === r.reference ? '（参照）' : '');
    const kpi = [['整体 AUC', fmt(r.overall.auc)], ['整体敏感度', fmt(r.overall.sens)],
      ['整体假阳性率', fmt(r.overall.fpr)], ['整体 ECE', fmt(r.overall.ece)]];
    const groupRows = r.groups.map((g) => [groupName(g), g.n, g.pos, ...keys.map((k) => fmt(g[k]))]);
    const gapRows = r.gaps.map((g) => [esc(g.name), ...keys.map((k) => {
      if (g[k] == null) return '—';
      const ci = g['ci_' + k];
      const valid = g['valid_' + k];
      return signed(g[k]) + '<small>' + (ci ? '[' + ci.map(fmt).join(', ') + ']' : '区间不可估')
        + (valid < r.boot ? '<br>有效 ' + valid + '/' + r.boot : '') + '</small>';
    })]);
    const details = r.groups.map((g) => [groupName(g), ...Object.keys(counts).map((k) => g[k]), fmt(g.spec), fmt(g.npv)]);
    el('out').innerHTML = `
      <div class="card tight" data-task="fair" style="margin-top:12px">
        <div class="row spread"><b>审计结果</b><button class="btn sm ghost" id="fa-csv">下载指标与区间 CSV</button></div>
        <div class="sub">${r.n} 例 · ${r.n_groups} 组 · 预测概率 ≥ ${r.threshold} 判阳性 · 参照组 ${esc(r.reference)}</div>
        <div class="fa-kpi">${kpi.map(([label, val]) => `<div><span>${label}</span><b>${val}</b></div>`).join('')}</div>
        <div class="fa-sec">各组指标</div>
        ${table(['组别', '例数', '实际阳性', ...Object.values(metrics)], groupRows)}
        <div class="fa-sec">本组 − 参照组 · 差值及 95% Bootstrap 区间</div>
        ${table(['组别', ...Object.values(metrics)], gapRows)}
        <div class="sub">正值表示本组指标较高。缺少阳性或阴性结局时 AUC 无法估计，分母为零的指标同样显示为“—”。</div>
        <div class="fa-two"><div><div class="fa-sec">组间差值</div>${gapChart(r.gaps)}</div>
        <div><div class="fa-sec">复核提示</div>
        ${r.flags.length ? '<ul class="fa-flags">' + r.flags.map((f) =>
          `<li class="${f.level}"><b>${esc(f.group)}</b> · ${esc(f.msg)}</li>`).join('') + '</ul>' : '<div class="sub">各组均未触发预设提示。</div>'}
        <ul class="fa-notes">${r.notes.map((note) => '<li>' + esc(note) + '</li>').join('')}</ul></div></div>
        <details class="fa-method"><summary>混淆矩阵与计算方法</summary>
          ${table(['组别', ...Object.values(counts), '特异度', 'NPV'], details)}
          <div class="fa-mtd">
            <p>敏感度为 TP / (TP + FN)，假阳性率为 FP / (FP + TN)，阳性预测值 PPV 为 TP / (TP + FP)。预测阳性率分母为全组例数。</p>
            <p>每组按 8 个等宽概率区间计算预测均值与实际阳性率的绝对差，再按箱内例数加权得到 ECE。AUC 对同分的正负例对计 0.5。</p>
            <p>组内少于 50 例、指标分母少于 10 例时提示样本稀疏。敏感度或假阳性率相差至少 10 个百分点、ECE 相差至少 5 个百分点时提示复核。${esc(r.caveat)}</p>
          </div>
        </details>
      </div>`;
    el('csv').onclick = () => download(r);
    el('out').scrollIntoView?.({ block: 'start', behavior: 'smooth' });
  }

  async function run() {
    reset();
    const request = revision;
    const table = el('table').value.trim();
    const threshold = el('thr').valueAsNumber;
    const boot = el('boot').valueAsNumber;
    const seed = el('seed').valueAsNumber;
    const reference = el('ref').value.trim();
    el('run').disabled = true;
    el('st').textContent = '正在按组重抽样…';
    try {
      if (!table) throw new Error('请导入验证数据或载入本地示例');
      if (!(threshold >= 0.05 && threshold <= 0.95)) throw new Error('判定阈值应在 0.05–0.95 之间');
      if (!Number.isInteger(boot) || boot < 2 || boot > 10000) throw new Error('Bootstrap 次数应为 2–10000 的整数');
      if (!Number.isSafeInteger(seed) || seed < 0) throw new Error('随机种子应为非负整数');
      const result = await api('/api/tools/fairness/run', {
        method: 'POST', body: JSON.stringify({ table, threshold, boot, seed, reference }),
      });
      if (request !== revision || !el('out')) return;
      paint(result);
      el('st').textContent = '已完成 · ' + result.n_groups + ' 组 · ' + result.flags.length + ' 条提示';
    } catch (e) {
      if (request === revision && el('st')) el('st').textContent = e.message;
    } finally {
      if (request === revision && el('run')) el('run').disabled = false;
    }
  }

  async function loadData(file) {
    reset();
    const request = revision;
    el('demo').disabled = el('run').disabled = true;
    try {
      const table = file ? await file.text() : (await api('/api/tools/fairness/demo')).table;
      if (request !== revision || !el('table')) return;
      el('table').value = table;
      el('ref').value = '';
      if (!file) {
        el('thr').value = '0.5';
        el('boot').value = '400';
        el('seed').value = '11';
      }
      el('hint').textContent = file ? file.name : '本地示例 · 825 例';
    } catch (e) {
      if (request === revision && el('st')) el('st').textContent = e.message;
    } finally {
      if (request === revision && el('demo')) el('demo').disabled = el('run').disabled = false;
    }
  }

  el('back').onclick = () => { location.hash = '#/market?sec=analysis'; };
  el('demo').onclick = () => loadData();
  el('pick').onclick = () => el('file').click();
  el('file').onchange = () => {
    const file = el('file').files[0];
    el('file').value = '';
    if (file) loadData(file);
  };
  el('table').oninput = () => { reset(); el('hint').textContent = ''; };
  for (const id of ['thr', 'ref', 'boot', 'seed']) el(id).oninput = reset;
  el('run').onclick = run;
};
