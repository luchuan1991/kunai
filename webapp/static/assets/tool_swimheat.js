/* 热图泳道图（页面版）：临床注释热图 + 随访线 + 事件点
 *
 * 纯前端：40 个患者 × 4 列注释 × 81 个事件，重排一次在毫秒级。
 */
Pages.tool_swimheat = function (view, it) {
  const S = {
    data: null,
    style: Object.assign({}, SH.DEFAULT_STYLE, { title: '', width: 1180, height: 860 }),
  };
  const ui = TK.shell(view, {
    title: it.name,
    sub: '左侧临床注释热图，右侧随访虚线，线上标出治疗与进展事件',
  });

  ui.pane('数据',
    '<div class="tk-drop" id="sh-drop1">数据一（必需）：患者 + 临床注释列，拖入 CSV 或 XLSX</div>'
    + '<textarea class="tk-input tk-area" id="sh-1" spellcheck="false" style="height:120px" '
    + 'placeholder="No\tGender\tStage\tTrBest\tMetastasis&#10;pt1\tMale\tⅢ\tPR\tYes"></textarea>'
    + '<div class="tk-drop" id="sh-drop2">数据二：患者 / 跟踪总时间 / 末次状态</div>'
    + '<textarea class="tk-input tk-area" id="sh-2" spellcheck="false" style="height:80px" '
    + 'placeholder="No\tYear\tStatus&#10;pt1\t0.56\tvivant"></textarea>'
    + '<div class="tk-drop" id="sh-drop3">数据三：患者 / 事件时间 / 事件标签</div>'
    + '<textarea class="tk-input tk-area" id="sh-3" spellcheck="false" style="height:80px" '
    + 'placeholder="No\ttime\tEvent&#10;pt1\t0.1\tTreatA"></textarea>'
    + '<div class="tk-row"><button class="btn sm primary" id="sh-run">画图</button>'
    + '<button class="btn sm" id="sh-demo">示例数据</button>'
    + '<button class="btn sm" id="sh-csv">导出整理表</button></div>'
    + '<div class="tk-hint">数据一首行是列名（Gender / Stage…），不会被当成患者；'
    + '数据二、三的首行表头会自动跳过。</div>');

  ui.pane('参数',
    TK.field({ key: 'style.sortBy', label: '患者排序', type: 'select',
      options: [{ v: 'total', t: '按随访时长降序' }, { v: 'input', t: '按输入顺序' }, { v: 'label', t: '按患者名' }] }, 'total')
    + TK.field({ key: 'style.endShape', label: '末端标记', type: 'select',
      options: [{ v: 'arrow', t: '向右箭头' }, { v: 'circle', t: '圆' }, { v: 'square', t: '方' }, { v: 'triangle', t: '三角' }] }, S.style.endShape)
    + TK.field({ key: 'style.lineStyle', label: '随访线型', type: 'select',
      options: [{ v: 'dotted', t: '点线' }, { v: 'dashed', t: '虚线' }, { v: 'solid', t: '实线' }] }, S.style.lineStyle)
    + TK.field({ key: 'style.cellW', label: '热图格宽', type: 'range', min: 8, max: 30, step: 1 }, S.style.cellW)
    + TK.field({ key: 'style.cellH', label: '格子高度占比', type: 'range', min: 0.3, max: 1, step: 0.02 }, S.style.cellH)
    + TK.field({ key: 'style.markerSize', label: '事件图形大小', type: 'range', min: 2, max: 10, step: 0.5 }, S.style.markerSize)
    + TK.field({ key: 'style.fontSize', label: '患者字号', type: 'range', min: 6, max: 16, step: 1 }, S.style.fontSize)
    + '<div class="tk-note">末端标记选「箭头」时，颜色仍按末次状态区分——箭头指向右表示随访到该时点，'
    + '不代表治疗仍在继续，图注要写清"末次随访"的定义。</div>');

  ui.pane('样式',
    TK.field({ key: 'style.axisSize', label: '坐标字号', type: 'range', min: 7, max: 18, step: 1 }, S.style.axisSize)
    + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 15, step: 0.5 }, S.style.legendSize)
    + TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
    + TK.field({ key: 'style.grid', label: '网格线', type: 'switch' }, S.style.grid)
    + TK.field({ key: 'style.xLabel', label: 'X 轴标题', type: 'text' }, S.style.xLabel)
    + TK.field({ key: 'style.background', label: '背景色', type: 'color' }, S.style.background)
    + TK.field({ key: 'style.title', label: '标题', type: 'text' }, S.style.title)
    + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 540 }, S.style.width)
    + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 380 }, S.style.height));

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>三张表</b>：数据一每行一个患者，第 2 列往后都是临床注释（性别、分期、最佳疗效、'
    + '是否有肝转移…），列数不限；数据二给随访总时长与末次状态；数据三给事件（治疗、进展、死亡）。</p>'
    + '<p><b>和"治疗泳道图"怎么选</b>：要知道每段治疗各占多久 → 用堆叠条那张；'
    + '只需要"随访到哪天、期间发生了什么" → 用这张，信息密度更高，患者多也不糊。</p>'
    + '<p><b>热图列再多也不建议超过 6 列</b>：每列挤占泳道宽度，超过 6 列时间轴会被压得很短，'
    + '拆成两张图更好读。</p>'
    + '<p><b>常见错法</b>：数据二的时间写成随访结束日期（应为时长，年/月）；'
    + '数据三把"治疗开始时间"和"疗效评估时间"混在同一列标签里，图例会变成一堆无法归类的形状。</p>'
    + '</div>');

  /* 只负责切列；表头判断交给 SH.build（表1 首行必是列名，表2/3 自动识别） */
  function parseTable(text) {
    return String(text || '').replace(/^\ufeff/, '').split(/\r?\n/).filter((l) => l.trim())
      .map((l) => l.split(/\t|,/).map((s) => s.trim()));
  }

  function compute() {
    const t1 = parseTable(view.querySelector('#sh-1').value);
    const t2 = parseTable(view.querySelector('#sh-2').value);
    const t3 = parseTable(view.querySelector('#sh-3').value);
    if (t1.length < 2) { Tools.toast('数据一至少要有表头和一行数据', true); return; }
    S.data = SH.build(t1, t2, t3);
    if (!S.data.nPatients) { Tools.toast('数据一没有可用患者', true); return; }
    paint();
  }

  function paint() {
    const d = S.data;
    if (!d) return;
    ui.setPlot(SH.render(d, S.style));
    ui.setChips('<span class="chip">患者 <b>' + d.nPatients + '</b></span>'
      + '<span class="chip">注释列 <b>' + d.colNames.length + '</b></span>'
      + '<span class="chip">事件 <b>' + d.nEvents + '</b></span>'
      + '<span class="chip">最长随访 <b>' + d.maxTotal.toFixed(2) + '</b></span>');
    const noStatus = d.patients.filter((p) => !p.status).length;
    ui.setStatus('注释列：' + d.colNames.join('、')
      + (noStatus ? '；' + noStatus + ' 个患者在数据二里没有状态记录' : '；状态齐全'));
  }

  ui.bind(S, () => paint());
  view.querySelector('#sh-run').addEventListener('click', compute);
  view.querySelector('#sh-demo').addEventListener('click', loadDemo);
  view.querySelector('#sh-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有数据', true); return; }
    Tools.download(SH.toCsv(S.data), 'swimheat_table_' + Tools.stamp() + '.csv');
  });
  ['#sh-1', '#sh-2', '#sh-3'].forEach((sel) => {
    view.querySelector(sel).addEventListener('input', () => {
      clearTimeout(view._shT);
      view._shT = setTimeout(compute, 600);
    });
  });

  ['1', '2', '3'].forEach((k) => {
    Tools.dropzone(view.querySelector('#sh-drop' + k), '.csv,.tsv,.txt,.xlsx', async (file) => {
      try {
        const rows = await XLSXRead(file);
        const lines = rows.filter((r) => r.length && r[0]).map((r) => r.join('\t'));
        view.querySelector('#sh-' + k).value = lines.join('\n');
        compute();
        Tools.toast('已载入 ' + lines.length + ' 行到数据' + k);
      } catch (err) { Tools.toast('读取失败：' + err.message, true); }
    });
  });

  ui.onExport(() => 'swimheat_' + Tools.stamp());

  async function loadDemo() {
    try {
      const [a, b, c] = await Promise.all(['demo1.csv', 'demo2.csv', 'demo3.csv'].map(
        (f) => fetch('/static/tools/swimheat/' + f, { cache: 'no-store' }).then((r) => r.text())
      ));
      const toText = (txt) => txt.replace(/^\ufeff/, '').split(/\r?\n/).filter((l) => l.trim())
        .map((l) => l.split(',').join('\t')).join('\n');
      view.querySelector('#sh-1').value = toText(a);
      view.querySelector('#sh-2').value = toText(b);
      view.querySelector('#sh-3').value = toText(c);
      compute();
    } catch (err) { Tools.toast('示例数据取不到：' + err.message, true); }
  }

  loadDemo();
};
