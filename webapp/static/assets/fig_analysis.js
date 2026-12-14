/* 目录和各组学模块共用的本地分析工作台。 */
'use strict';

function renderFigAnalysis(view, active, item, demo) {
  const parent = active === 'omics' ? '组学分析' : '能力清单';
  const href = '#/figures/' + active;
  const endpoint = '/api/charts/analysis/' + encodeURIComponent(item.id);
  setTitle(item.name, '<a href="' + href + '">' + parent + '</a> / 本地分析', 'figures');
  const ui = TK.shell(view, { title: item.name, sub: item.desc });
  const host = view.querySelector('.tk-page');
  host.classList.add('fa-workbench');
  const find = (selector) => host.querySelector(selector);
  const back = find('#tk-actions a');
  back.href = href;
  back.textContent = '← ' + parent;
  ui.pane('输入数据', '<div class="fx-input fa-input">'
    + '<p>' + esc(item.need || item.note) + '</p>'
    + '<div class="row"><button class="btn sm" id="fa-import">导入 CSV / TSV</button>'
    + '<input id="fa-file" type="file" hidden accept=".csv,.tsv,.txt">'
    + '<button class="btn sm ghost" id="fa-reset">恢复示例</button></div>'
    + '<label for="fa-data">输入表格 · 可直接粘贴 Excel 数据</label>'
    + '<textarea id="fa-data" class="mono" rows="11" wrap="off" spellcheck="false"></textarea>'
    + '<div class="row"><button class="btn primary" id="fa-run">运行分析</button>'
    + '<button class="btn" id="fa-example" disabled>示例 CSV</button></div>'
    + '<p class="hint">本地示例使用演示或模拟数据。修改表格后请重新运行。</p>'
    + '<a href="' + href + '?result=' + encodeURIComponent(item.id) + '">已有结果表作图 →</a></div>');
  find('.tk-stage').insertAdjacentHTML('beforeend',
    '<section class="fa-output" hidden><div class="row"><select id="fa-tables" aria-label="结果表"></select>'
    + '<span class="hint" id="fa-size"></span><button class="btn sm" id="fa-csv">导出完整表 CSV</button></div>'
    + '<div class="fa-scroll"><table></table></div></section>');
  const input = find('#fa-data');
  const run = find('#fa-run');
  const output = find('.fa-output');
  const select = find('#fa-tables');
  const status = find('#tk-status');
  status.setAttribute('role', 'status');
  let tables;
  let sample;
  let revision = 0;

  function clear(message, busy = false) {
    revision++;
    tables = null;
    output.hidden = true;
    ui.setChips('');
    ui.setPlot('');
    ui.setStatus(message);
    status.classList.remove('fa-error');
    run.disabled = busy;
    run.textContent = busy ? '处理中…' : '运行分析';
    return revision;
  }

  function current(id) {
    return id === revision && host.isConnected;
  }

  function fail(id, error) {
    if (!current(id)) return;
    clear(error.message);
    status.classList.add('fa-error');
  }

  function preview() {
    const { columns, data } = tables[select.value];
    const format = (v) => typeof v === 'number' ? String(+v.toPrecision(6)) : String(v ?? '—');
    find('#fa-size').textContent = data.length > 10 ? '预览前 10 行，共 ' + data.length + ' 行' : data.length + ' 行';
    find('.fa-scroll table').innerHTML = '<thead><tr>'
      + columns.map((c) => '<th>' + esc(String(c)) + '</th>').join('') + '</tr></thead><tbody>'
      + data.slice(0, 10).map((row) => '<tr>' + row.map((v) => '<td>' + esc(format(v)) + '</td>').join('') + '</tr>').join('')
      + '</tbody>';
  }

  select.onchange = preview;
  find('#fa-csv').onclick = () => {
    const { columns, data } = tables[select.value];
    const cell = (value) => '"' + String(value ?? '').replace(/"/g, '""') + '"';
    const csv = [columns, ...data].map((row) => row.map(cell).join(',')).join('\r\n');
    Tools.download('\ufeff' + csv, item.id + '-' + select.value + '.csv');
  };
  ui.onExport(() => item.id);

  async function analyze() {
    const text = input.value;
    const id = clear('正在计算并生成图表…', true);
    try {
      const result = await api(endpoint, { method: 'POST', body: JSON.stringify({ text }) });
      if (!current(id)) return;
      tables = result.tables;
      select.replaceChildren(...Object.keys(tables).map((name) => new Option(name, name)));
      preview();
      output.hidden = false;
      ui.setChips('<span class="chip">' + (text === sample ? '本地示例' : '当前数据') + ' · ' + result.n + ' 行</span>');
      ui.setStatus(result.summary);
      ui.setPlot(result.svg);
      run.disabled = false;
      run.textContent = '重新运行';
    } catch (error) {
      fail(id, error);
    }
  }

  async function loadExample(autoRun) {
    const id = clear('正在读取本地示例…', true);
    try {
      if (!sample) sample = (await api(endpoint + '/example')).text;
      if (!host.isConnected) return;
      find('#fa-example').disabled = false;
      if (!current(id)) return;
      input.value = sample;
      if (autoRun) await analyze();
      else clear('已载入本地示例。检查输入表格后，点击「运行分析」。');
    } catch (error) {
      fail(id, error);
    }
  }

  input.oninput = () => clear('数据已更改，请重新运行分析。');
  find('#fa-import').onclick = () => find('#fa-file').click();
  find('#fa-file').onchange = async (event) => {
    const file = event.target.files[0];
    if (!file) return;
    event.target.value = '';
    const id = clear('正在读取文件…', true);
    try {
      if (file.size > 8000000) throw new Error('输入表格最多 200 万字符。');
      const text = await file.text();
      if (!current(id)) return;
      input.value = text;
      clear('已载入 ' + file.name + '，请检查表头后运行。');
    } catch (error) {
      fail(id, error);
    }
  };
  find('#fa-reset').onclick = () => loadExample(true);
  find('#fa-example').onclick = () => Tools.download('\ufeff' + sample, item.id + '-example.csv');
  run.onclick = analyze;
  return loadExample(demo);
}
