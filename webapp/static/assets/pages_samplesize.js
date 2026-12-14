/* 样本量规划与预设效应下的把握度核算 */
Pages.sampleSize = function (view) {
  setTitle('样本量与把握度',
    '<a href="#/">概览</a> / <a href="#/market?sec=analysis">技能市场</a> / 样本量与把握度', 'stats');

  const designs = {
    means2: { title: '两均数', groups: ['第 1 组', '第 2 组'],
      fields: [['delta', '均值差 Δ（第 2 组 − 第 1 组）', 5], ['sd', '共同标准差 σ', 12]] },
    props2: { title: '两率', groups: ['对照组', '试验组'],
      fields: [['p1', '对照组率 p₁', 0.4], ['p2', '试验组率 p₂', 0.25]] },
    auc: { title: '诊断 AUC', groups: ['病例组', '对照组'],
      fields: [['auc', '目标 AUC（与 0.5 比较）', 0.75]] },
    cox: { title: 'Cox 生存', groups: ['对照组', '试验组'],
      fields: [['hr', '风险比 HR（试验组 / 对照组）', 0.70], ['event_rate', '随访期总体事件率', 0.35]] },
  };
  const common = [['alpha', '显著性水平 α', 0.05], ['power', '目标把握度', 0.8],
    ['loss', '预计失访比例', 0.1]];
  let design = 'means2';
  let revision = 0;
  const el = (key) => view.querySelector('#smp-' + key);
  const percent = (x) => +(x * 100).toFixed(2) + '%';
  const input = ([key, label, value]) => '<label>' + esc(label)
    + '<input class="smp-num" id="smp-' + key + '" type="number" step="any" value="' + value + '"></label>';

  view.innerHTML = '<div class="card tight">'
    + '<div class="row spread"><b style="font-size:17px">样本量与把握度</b>'
    + '<button class="btn sm ghost" id="smp-back">← 返回分析工具</button></div>'
    + '<div class="tabs" id="smp-tabs">'
    + Object.entries(designs).map(([key, data]) => '<button class="tab" data-d="' + key + '">' + data.title + '</button>').join('')
    + '</div><div id="smp-form"></div></div><div id="smp-out" aria-live="polite"></div>';

  function resetOutput() {
    revision++;
    el('out').replaceChildren();
    el('st').textContent = '';
    el('note').textContent = '';
    el('run').disabled = el('rev').disabled = el('demo').disabled = false;
  }

  function paintForm() {
    const { fields, groups } = designs[design];
    const [first, second] = groups;
    view.querySelectorAll('#smp-tabs button').forEach((b) => {
      b.classList.toggle('on', b.dataset.d === design);
      b.setAttribute('aria-pressed', b.dataset.d === design);
    });
    el('form').innerHTML = '<div class="row spread smp-heading"><b>研究假设</b>'
      + '<button class="btn sm ghost" id="smp-demo">载入本地示例</button></div>'
      + '<div class="smp-fields">' + fields.map(input).join('')
      + input(['ratio', '分配比（' + second + ' / ' + first + '）', 1])
      + '<label>检验方向<select class="smp-sel" id="smp-sided"><option value="2">双侧</option>'
      + '<option value="1">单侧（预设方向）</option></select></label>'
      + common.map(input).join('') + '</div>'
      + '<div class="sub smp-help">比例按小数填写，例如 0.10 表示 10%。<span id="smp-note"></span></div>'
      + '<div class="smp-actions"><div><b>规划招募人数</b>'
      + '<div class="sub">根据目标把握度确定可分析例数，再按组校正失访。</div>'
      + '<button class="btn primary" id="smp-run">计算样本量</button></div>'
      + '<div><b>核算现有样本的把握度</b>'
      + '<div class="sub">填写可分析例数。第二项留空时按分配比向上取整。</div>'
      + '<div class="smp-reverse"><label>' + first + '<input class="smp-num" id="smp-n1" type="number" min="2" placeholder="例数"></label>'
      + '<label>' + second + '<input class="smp-num" id="smp-n2" type="number" min="2" placeholder="可选"></label>'
      + '<button class="btn" id="smp-rev">反算把握度</button></div></div></div>'
      + '<div class="sub" id="smp-st" role="status"></div>';
    resetOutput();
    el('run').onclick = () => run('n');
    el('rev').onclick = () => run('power');
    el('demo').onclick = loadDemo;
    el('form').oninput = resetOutput;
    el('form').onchange = resetOutput;
  }

  async function loadDemo() {
    resetOutput();
    const request = revision;
    el('demo').disabled = true;
    try {
      const demo = await api('/api/tools/sample-size/demo?design=' + design);
      if (request !== revision || !el('demo')) return;
      paintForm();
      designs[design].fields.forEach(([key]) => { el(key).value = demo[key]; });
      el('n1').value = 60;
      el('note').textContent = demo.note + ' 反算示例以第一组 60 例起算。';
    } catch (error) {
      if (request !== revision || !el('demo')) return;
      el('demo').disabled = false;
      el('st').textContent = error.message;
    }
  }

  function curve(r) {
    const max = r.curve.at(-1).n1;
    const x = (n) => 52 + 394 * n / max;
    const y = (p) => 168 - 146 * p;
    const path = r.curve.map((p, i) => (i ? 'L' : 'M') + x(p.n1) + ' ' + y(p.power)).join(' ');
    const ref = y(r.target_power);
    const ticks = [0, 0.25, 0.5, 0.75, 1].filter((p) => Math.abs(p - r.target_power) > 0.09);
    const sizes = [...new Set([0, r.n1, max])];
    return '<svg class="smp-svg" role="img" aria-label="把握度随' + r.groups[0] + '例数变化" viewBox="0 0 470 216">'
      + '<g fill="#54677e" font-size="12">'
      + ticks.map((p) => '<path stroke="#dee7f1" d="M52 ' + y(p) + 'H446"/>'
        + '<text x="46" text-anchor="end" y="' + (y(p) + 4) + '">' + percent(p) + '</text>').join('')
      + '<path stroke="#137f73" stroke-dasharray="5 4" d="M52 ' + ref + 'H446"/>'
      + '<text fill="#137f73" x="46" y="' + (ref + 4) + '" text-anchor="end">' + percent(r.target_power) + '</text>'
      + '<path stroke="#99b6d6" stroke-dasharray="3 3" d="M' + x(r.n1) + ' 168V' + y(r.power) + '"/>'
      + '<path d="' + path + '" stroke="#2463cd" stroke-width="2.5" fill="none"/>'
      + r.curve.map((p) => '<circle fill="#2463cd" cx="' + x(p.n1) + '" cy="' + y(p.power)
        + '" r="' + (p.n1 === r.n1 ? 5 : 2.5) + '"><title>' + p.n1 + ' / ' + p.n2 + ' 例 · ' + percent(p.power) + '</title></circle>').join('')
      + sizes.map((n) => '<text x="' + x(n) + '" y="186" text-anchor="middle">' + n + '</text>').join('')
      + '<text x="249" y="209" text-anchor="middle">' + r.groups[0] + '可分析例数</text></g></svg>';
  }

  function download(r) {
    const keys = Object.keys(r.parameters);
    const head = ['设计', '计算方向', ...keys, 'alpha', '检验侧数', '目标把握度', '分配比', '失访率',
      ...r.groups, '分析总数', '实际把握度', '第一组招募', '第二组招募', '招募总数', '所需事件数', '预计事件数',
      '曲线第一组', '曲线第二组', '曲线把握度', '计算方法'];
    const summary = [r.design_cn, r.mode === 'n' ? '样本量' : '把握度', ...Object.values(r.parameters),
      r.alpha, r.sided, r.target_power, r.ratio, r.loss, r.n1, r.n2, r.total, r.power, r.n1_adj, r.n2_adj,
      r.total_adj, r.events, r.expected_events];
    const rows = [head, ...r.curve.map((p) => [...summary, p.n1, p.n2, p.power, r.method])];
    const csv = rows.map((row) => row.map((v) => '"' + String(v ?? '').replace(/"/g, '""') + '"').join(',')).join('\r\n');
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob(['\uFEFF' + csv], { type: 'text/csv;charset=utf-8' }));
    a.download = '样本量与把握度_' + r.design + '_' + r.mode + '.csv';
    a.click();
    URL.revokeObjectURL(a.href);
  }

  function paint(r) {
    const counts = r.groups.map((g, i) => [g + '可分析例数', i ? r.n2 : r.n1]);
    const title = r.mode === 'n' ? '招募计划' : '把握度核算';
    const details = designs[r.design].fields.map(([key, name]) => name + ' = ' + r.parameters[key]);
    el('out').innerHTML = '<div class="card tight" data-task="samplesize" style="margin-top:12px">'
      + '<div class="row spread"><b>' + title + '</b><button class="btn sm ghost" id="smp-csv">下载结果与曲线 CSV</button></div>'
      + '<div class="sub">' + esc(r.design_cn) + ' · α = ' + r.alpha + ' · ' + (r.sided === 2 ? '双侧' : '单侧')
      + ' · 分配比 ' + +r.ratio.toPrecision(5) + ' · 目标把握度 ' + percent(r.target_power) + '</div>'
      + '<div class="smp-kpi">'
      + [...counts, ['计划招募总数', r.total_adj]].map(([label, n]) => '<div><span>' + label + '</span><b>' + n + '</b></div>').join('')
      + '<div><span>把握度 · ' + (r.target_met ? '已达目标' : '低于目标') + '</span>'
      + '<b class="' + (r.target_met ? 'smp-ok' : 'smp-bad') + '">' + percent(r.power) + '</b></div></div>'
      + (r.events != null ? '<div class="smp-warn">目标所需终点事件 <b>' + r.events
        + '</b> 个，按当前样本量预计发生 <b>' + +r.expected_events.toFixed(2) + '</b> 个。</div>' : '')
      + '<div class="smp-two"><div><div class="smp-sec">把握度曲线 · 虚线为目标值</div>' + curve(r) + '</div>'
      + '<div><div class="smp-sec">计算依据</div><ul class="smp-notes">'
      + [details.join('，'), ...r.notes].map((note) => '<li>' + esc(note) + '</li>').join('')
      + '</ul><details class="smp-method"><summary>方法与适用条件</summary><div class="smp-mtd">'
      + esc(r.method) + '<p>' + esc(r.caveat) + '</p></div></details></div></div></div>';
    el('csv').onclick = () => download(r);
    el('out').scrollIntoView?.({ block: 'nearest', behavior: 'smooth' });
  }

  function number(key) {
    const field = el(key);
    if (field.value === '' || !Number.isFinite(field.valueAsNumber)) {
      field.focus();
      throw new Error('请填写有效数值 · ' + field.parentElement.firstChild.textContent);
    }
    return field.valueAsNumber;
  }

  async function run(mode) {
    el('out').replaceChildren();
    const request = ++revision;
    el('run').disabled = el('rev').disabled = true;
    el('st').textContent = '计算中…';
    try {
      const body = { design, mode, sided: Number(el('sided').value), ratio: number('ratio') };
      [...designs[design].fields, ...common].forEach(([key]) => { body[key] = number(key); });
      if (mode === 'power') {
        body.n1 = number('n1');
        if (el('n2').value !== '' || el('n2').validity.badInput) body.n2 = number('n2');
        if (![body.n1, body.n2 ?? 2].every((n) => Number.isSafeInteger(n) && n >= 2)) {
          throw new Error('可分析例数须为至少 2 的整数');
        }
      }
      const data = await api('/api/tools/sample-size/run', { method: 'POST', body: JSON.stringify(body) });
      if (request !== revision || !el('out')) return;
      el('st').textContent = '';
      paint(data);
    } catch (error) {
      if (request === revision && el('st')) el('st').textContent = error.message;
    } finally {
      if (request === revision && el('run')) el('run').disabled = el('rev').disabled = false;
    }
  }

  el('back').onclick = () => { location.hash = '#/market?sec=analysis'; };
  el('tabs').onclick = (e) => {
    const button = e.target.closest('button[data-d]');
    if (!button || button.dataset.d === design) return;
    design = button.dataset.d;
    paintForm();
  };
  paintForm();
};
