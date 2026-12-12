/* 泳道图（治疗时间线）（页面版）：三张表 → 横向堆叠条 + 结局 + 状态点
 *
 * 全部在前端算（几十个患者、上百段治疗，毫秒级），只做聚合与排版，不做统计。
 */
Pages.tool_swimlane = function (view, it) {
  const S = {
    t1: [], t2: [], t3: [], data: null,
    style: Object.assign({}, SW.DEFAULT_STYLE, { title: '', width: 1180, height: 900 }),
  };
  const ui = TK.shell(view, {
    title: it.name,
    sub: '每行一个患者，色块是治疗区间，图形是结局与事件',
  });

  ui.pane('数据',
    '<div class="tk-drop" id="sw-drop1">数据一（必需）：患者 / 时长 / 治疗，拖入 CSV 或 XLSX</div>'
    + '<textarea class="tk-input tk-area" id="sw-1" spellcheck="false" style="height:110px" '
    + 'placeholder="pt1\t0.4655\tTreatmentA&#10;pt2\t0.2018\tTreatmentA"></textarea>'
    + '<div class="tk-drop" id="sw-drop2">数据二（可选）：患者 / 结局</div>'
    + '<textarea class="tk-input tk-area" id="sw-2" spellcheck="false" style="height:70px" '
    + 'placeholder="pt1\tvivant&#10;pt5\tdied"></textarea>'
    + '<div class="tk-drop" id="sw-drop3">数据三（可选）：患者 / 时间点 / 状态</div>'
    + '<textarea class="tk-input tk-area" id="sw-3" spellcheck="false" style="height:70px" '
    + 'placeholder="pt1\t0.1\tTreat&#10;pt10\t1.0\tunTreat"></textarea>'
    + '<div class="tk-row"><button class="btn sm primary" id="sw-run">画图</button>'
    + '<button class="btn sm" id="sw-demo">示例数据</button>'
    + '<button class="btn sm" id="sw-csv">导出整理表</button></div>'
    + '<div class="tk-hint">三张表都可以直接粘贴 Excel 复制出来的多列文本（Tab 分隔）；首行是表头会自动跳过。</div>');

  ui.pane('参数',
    TK.field({ key: 'style.sortBy', label: '患者排序', type: 'select',
      options: [{ v: 'total', t: '按总时长降序' }, { v: 'input', t: '按输入顺序' }, { v: 'label', t: '按患者名' }] }, S.style.sortBy)
    + TK.field({ key: 'style.barHeight', label: '条高占比', type: 'range', min: 0.2, max: 1, step: 0.02 }, S.style.barHeight)
    + TK.field({ key: 'style.markerSize', label: '图形大小', type: 'range', min: 2, max: 12, step: 0.5 }, S.style.markerSize)
    + TK.field({ key: 'style.fontSize', label: '患者字号', type: 'range', min: 6, max: 18, step: 1 }, S.style.fontSize)
    + TK.field({ key: 'style.axisSize', label: '坐标字号', type: 'range', min: 7, max: 18, step: 1 }, S.style.axisSize)
    + TK.field({ key: 'style.xLabel', label: 'X 轴标题', type: 'text' }, S.style.xLabel)
    + '<div class="tk-note">排序只影响行序，不改变任何数值。默认按总时长降序——'
    + '最长的那条在最上面，读者第一眼看到的是随访最久的患者。</div>');

  ui.pane('样式',
    '<div class="tk-field"><label>治疗配色（按出现顺序）</label></div>'
    + '<div class="tk-row" id="sw-palette"></div>'
    + '<div class="tk-field"><label>结局形状</label><select class="tk-input" id="sw-oshape">'
    + '<option value="circle,square,triangle">圆 / 方 / 三角</option>'
    + '<option value="square,circle,triangle">方 / 圆 / 三角</option>'
    + '<option value="triangle,circle,square">三角 / 圆 / 方</option></select></div>'
    + '<div class="tk-field"><label>状态形状</label><select class="tk-input" id="sw-sshape">'
    + '<option value="circle,diamond,cross">圆 / 菱 / 叉</option>'
    + '<option value="diamond,circle,cross">菱 / 圆 / 叉</option>'
    + '<option value="cross,circle,diamond">叉 / 圆 / 菱</option></select></div>'
    + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 16, step: 1 }, S.style.legendSize)
    + TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
    + TK.field({ key: 'style.grid', label: '网格线', type: 'switch' }, S.style.grid)
    + TK.field({ key: 'style.background', label: '背景色', type: 'color' }, S.style.background)
    + TK.field({ key: 'style.title', label: '标题', type: 'text' }, S.style.title)
    + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 520 }, S.style.width)
    + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 380 }, S.style.height));

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>三张表各管什么</b>：表1 画条（每段治疗一个色块，按出现顺序拼接）；'
    + '表2 在条末打形状表示结局；表3 在某个时间点打形状表示事件。</p>'
    + '<p><b>表1 允许同一患者多行</b>——一个患者做过几段治疗就写几行，程序按行序累加，'
    + '总长就是随访时长。表2 的患者不许重复（一人只有一个结局）。</p>'
    + '<p><b>常见错法</b>：把"治疗开始时间"当成长度填进第二列。第二列必须是<b>时长</b>，'
    + '不是日期；若是日期请先自行相减换算成月/年。</p>'
    + '<p><b>引用</b>：泳道图（Swimlane plot）本身无专用软件引用要求；'
    + '数据来源与随访截止日期需在图注中写明。</p>'
    + '</div>');

  const HEAD_RE = /^[^\d]*$/;

  function parseTable(text, ncol) {
    const lines = String(text || '').replace(/^\ufeff/, '').split(/\r?\n/).filter((l) => l.trim());
    const out = [];
    let start = 0;
    if (lines.length) {
      const c = lines[0].split(/\t|,/).map((s) => s.trim());
      // 表头：第 2 列不是数字（表1/表3 的第 2 列必为数字）
      if (ncol >= 2 && HEAD_RE.test(c[1] || '')) start = 1;
    }
    for (let i = start; i < lines.length; i++) {
      const c = lines[i].split(/\t|,/).map((s) => s.trim());
      if (c.length < 2 || !c[0]) continue;
      out.push(c.slice(0, ncol));
    }
    return out;
  }

  function compute() {
    S.t1 = parseTable(view.querySelector('#sw-1').value, 3);
    S.t2 = parseTable(view.querySelector('#sw-2').value, 2);
    S.t3 = parseTable(view.querySelector('#sw-3').value, 3);
    if (!S.t1.length) { ui.setStatus(''); Tools.toast('数据一不能为空', true); return; }
    S.data = SW.build(S.t1, S.t2, S.t3);
    paint();
  }

  function paint() {
    if (!S.data) return;
    const d = S.data;
    ui.setPlot(SW.render(d, S.style));
    ui.setChips('<span class="chip">患者 <b>' + d.nPatients + '</b></span>'
      + '<span class="chip">治疗段 <b>' + d.nSegments + '</b></span>'
      + '<span class="chip">治疗种类 <b>' + d.treatments.length + '</b></span>'
      + (d.outcomes.length ? '<span class="chip">结局 <b>' + d.outcomes.join(' / ') + '</b></span>' : '')
      + (d.statuses.length ? '<span class="chip">状态 <b>' + d.statuses.join(' / ') + '</b></span>' : ''));
    const missing = d.patients.filter((p) => !p.outcome).length;
    ui.setStatus('最长随访 ' + d.maxTotal.toFixed(2) + '；共 ' + d.nPatients + ' 个患者，'
      + (d.outcomes.length ? (missing ? missing + ' 个没有结局记录；' : '结局齐全；') : '未提供结局表；')
      + '排序方式：' + ({ total: '总时长降序', input: '输入顺序', label: '患者名' })[S.style.sortBy]);

    const pal = view.querySelector('#sw-palette');
    if (pal) {
      pal.innerHTML = d.treatments.map((t, i) => '<span class="chip" style="border-left:4px solid '
        + S.style.palette[i % S.style.palette.length] + '">' + TK.esc(t) + '</span>').join('');
    }
  }

  ui.bind(S, () => paint());
  view.querySelector('#sw-oshape').addEventListener('change', (e) => { S.style.outcomeShapes = e.target.value.split(','); paint(); });
  view.querySelector('#sw-sshape').addEventListener('change', (e) => { S.style.statusShapes = e.target.value.split(','); paint(); });
  view.querySelector('#sw-run').addEventListener('click', compute);
  view.querySelector('#sw-demo').addEventListener('click', loadDemo);
  view.querySelector('#sw-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有数据', true); return; }
    Tools.download(SW.toCsv(S.data), 'swimlane_table_' + Tools.stamp() + '.csv');
  });
  [['#sw-1', compute], ['#sw-2', compute], ['#sw-3', compute]].forEach(([sel, fn]) => {
    view.querySelector(sel).addEventListener('input', () => {
      clearTimeout(view._swT);
      view._swT = setTimeout(fn, 600);
    });
  });

  ['1', '2', '3'].forEach((k) => {
    Tools.dropzone(view.querySelector('#sw-drop' + k), '.csv,.tsv,.txt,.xlsx', async (file) => {
      try {
        const rows = await XLSXRead(file);
        const lines = rows.filter((r) => r.length && r[0]).map((r) => r.slice(0, 3).join('\t'));
        view.querySelector('#sw-' + k).value = lines.join('\n');
        compute();
        Tools.toast('已载入 ' + lines.length + ' 行到数据' + k);
      } catch (err) { Tools.toast('读取失败：' + err.message, true); }
    });
  });

  ui.onExport(() => 'swimlane_' + Tools.stamp());

  async function loadDemo() {
    try {
      const [a, b, c] = await Promise.all(['demo1.csv', 'demo2.csv', 'demo3.csv'].map(
        (f) => fetch('/static/tools/swimlane/' + f, { cache: 'no-store' }).then((r) => r.text())
      ));
      const toText = (txt) => txt.replace(/^\ufeff/, '').split(/\r?\n/).filter((l) => l.trim())
        .map((l) => l.split(',').join('\t')).join('\n');
      view.querySelector('#sw-1').value = toText(a);
      view.querySelector('#sw-2').value = toText(b);
      view.querySelector('#sw-3').value = toText(c);
      compute();
    } catch (err) { Tools.toast('示例数据取不到：' + err.message, true); }
  }

  loadDemo();
};
