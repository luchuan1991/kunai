/* 染色体结构图（页面版）：核型 + 热图 + 标签三张表 → SVG 条带图
 *
 * 版式与平台其它工具一致（左图右四页签）。三张表各自独立录入：
 * 只有数据一时画空条带，给数据二上色，给数据三打标签。
 * 计算与几何全在 /static/tools/chromidiogram/idiogram_core.js。
 */
Pages.tool_chromidiogram = function (view, it) {
  const S = {
    k: [], h: [], l: [],
    style: Object.assign({}, IDG.DEFAULT_STYLE, { title: '' }),
    warn: '',
  };

  const ui = TK.shell(view, {
    title: it.name,
    sub: '核型 → 条带；热图 → 色段；标签 → 形状。24 条染色体一屏看完整条基因组',
  });

  ui.pane('数据',
    '<div class="tk-drop" id="ci-drop1">数据一（必需）：Chr / Start / End / CE_start / CE_end</div>'
    + '<textarea class="tk-input tk-area" id="ci-1" spellcheck="false" style="height:104px" '
    + 'placeholder="Chr\tStart\tEnd\tCE_start\tCE_end&#10;1\t0\t248956422\t122026459\t124932724&#10;2\t0\t242193529\t92188145\t94090557"></textarea>'
    + '<div class="tk-drop" id="ci-drop2">数据二（可选）：Chr / Start / End / Value，值=该区段的填充量</div>'
    + '<textarea class="tk-input tk-area" id="ci-2" spellcheck="false" style="height:72px" '
    + 'placeholder="Chr\tStart\tEnd\tValue&#10;1\t0\t5000000\t1.82&#10;1\t5000000\t10000000\t2.4"></textarea>'
    + '<div class="tk-drop" id="ci-drop3">数据三（可选）：Type / Shape / Chr / Start / End / Color</div>'
    + '<textarea class="tk-input tk-area" id="ci-3" spellcheck="false" style="height:72px" '
    + 'placeholder="Type\tShape\tChr\tStart\tEnd\tColor&#10;基因\tcircle\t1\t18000000\t26000000\t#e8703a"></textarea>'
    + '<div class="tk-field"><label for="ci-recent">最近上传（按列数自动归到数据一/二/三）</label>'
    + '<select class="tk-input" id="ci-recent"><option value="">（不用，从本机选）</option></select></div>'
    + '<div class="tk-row"><button class="btn sm primary" id="ci-run">画图</button>'
    + '<button class="btn sm" id="ci-demo">示例数据</button>'
    + '<button class="btn sm" id="ci-csv">导出核型表</button></div>'
    + '<div class="tk-hint">表格可从 Excel 直接框选复制粘贴（Tab 分隔即可）。'
    + '染色体编号写 <b>1</b> 或 <b>chr1</b> 都认；Start/End 必须是数值（千分位逗号会自动去掉）。'
    + '数据一里着丝粒两列可以留空——留空就不画缢痕，条带仍是完整一条。</div>');

  ui.pane('参数',
    TK.field({
      key: 'style.palette', label: '配色方案（热图）', type: 'select',
      options: Object.keys(IDG.PALETTES).map((k) => ({ v: k, t: IDG.PALETTES[k].cn })),
    }, S.style.palette)
    + TK.field({
      key: 'style.sort', label: '染色体排序', type: 'select',
      options: [{ v: 'genome', t: '按输入顺序（1–22, X, Y）' }, { v: 'length', t: '按长度降序' }],
    }, S.style.sort)
    + TK.field({ key: 'style.showHeat', label: '热图色段', type: 'switch' }, S.style.showHeat)
    + TK.field({ key: 'style.showLabel', label: '标签形状', type: 'switch' }, S.style.showLabel)
    + TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
    + TK.field({ key: 'style.showAxis', label: '纵轴与网格', type: 'switch' }, S.style.showAxis)
    + TK.field({ key: 'style.showLen', label: '染色体下长度标注', type: 'switch' }, S.style.showLen)
    + '<div class="tk-note">热图色标按 Value 的<b>全局最小—最大值</b>等分 5 档（内部插值成 8 级）。'
    + '换一批数据后色标会重算，所以两张图的同一颜色不代表同一数值——跨图比较请统一给色标范围。</div>');

  ui.pane('样式',
    TK.field({ key: 'style.barColor', label: '染色体颜色', type: 'color' }, S.style.barColor)
    + TK.field({ key: 'style.title', label: '标题（留空则不画）', type: 'text' }, S.style.title)
    + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
    + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height)
    + TK.field({ key: 'style.fontScale', label: '字号倍率', type: 'range', min: 0.8, max: 1.6, step: 0.05 }, S.style.fontScale)
    + TK.field({ key: 'style.background', label: '背景色', type: 'color' }, S.style.background)
    + '<div class="tk-note">画布改宽会同步放宽条带间距，不会把图拉变形。'
    + '要投单栏（85 mm）建议 900×620；要放附录大图用 1400×820。</div>');

  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>三张表各管什么</b>：数据一定义「染色体有多长、着丝粒在哪」；'
    + '数据二在条带上刷色段（常放基因密度、GC 含量、CNV、甲基化水平）；'
    + '数据三在条带上打形状标签（基因、miRNA、lncRNA、QTL、GWAS 位点）。'
    + '三张表用染色体编号对齐，编号写法 <code>1</code> 与 <code>chr1</code> 等价。</p>'
    + '<p><b>怎么读</b>：条带高度按染色体长度线性缩放，所以 chr1 最长、chr21 最短；'
    + '条带中段变细的位置就是着丝粒（缢痕），p 臂在上、q 臂在下。'
    + '色段深浅表示该区段的数值大小，同一张图内可比，跨图不可比。</p>'
    + '<p><b>常见错法</b>：① 着色区间超出染色体末端——本页会裁到 [Start, End] 内，不会画出界，'
    + '但说明原始坐标可能用了别的基因组版本（GRCh37 vs GRCh38 差几 Mb）；'
    + '② 染色体编号写成 <code>chr1_random</code> 或 <code>1_random</code> 这类未定义序列——'
    + '核型表里没有的编号不会画出来，状态栏会提示未匹配条数；'
    + '③ 数据三的 Color 写成 <code>#e8703</code> 少一位——非法色值会退回默认橙色。</p>'
    + '<p><b>与 R 包 RIdeogram 的差别</b>：本页按平台卡片观感做竖排（染色体从下往上长），'
    + 'RIdeogram 默认横排；标签用形状 + 颜色双编码，位置取区间中点并做最小间距避让，'
    + '所以同一个簇里挨得很近的标签会被轻微推开几像素——精确位置请以数据表为准。</p>'
    + '<p><b>引用</b>：Hao Z, Lv D, Ge Y, et al. RIdeogram: drawing SVG graphics to visualize '
    + 'and map genome-wide data on the idiograms. <i>PeerJ Computer Science</i> 2020, 6: e251. '
    + 'DOI: 10.7717/peerj-cs.251。图注需写明基因组版本（如 GRCh38）、热图指标的定义与色标范围、'
    + '标签的筛选标准。</p>'
    + '</div>');

  /* ---------------- 解析 ---------------- */
  function parse() {
    S.k = IDG.parseKaryo(IDG.toRows(view.querySelector('#ci-1').value));
    S.h = IDG.parseHeat(IDG.toRows(view.querySelector('#ci-2').value));
    S.l = IDG.parseLabels(IDG.toRows(view.querySelector('#ci-3').value));
  }

  function paint() {
    if (!S.k.length) {
      ui.setPlot('');
      ui.setChips('');
      ui.setStatus('数据一还没有可用行：需要 Chr / Start / End 三列数值（可直接从 Excel 粘贴）');
      return;
    }
    let svg = '';
    try {
      svg = IDG.render(S.k, S.h, S.l, S.style);
    } catch (e) {
      ui.setStatus('出图失败：' + e.message);
      return;
    }
    ui.setPlot(svg);

    const st = IDG.stats(S.k, S.h, S.l);
    ui.setChips('<span class="chip">染色体 <b>' + st.nChr + '</b></span>'
      + '<span class="chip">热图段 <b>' + st.nHeat + '</b></span>'
      + '<span class="chip">标签 <b>' + st.nLab + '</b></span>'
      + '<span class="chip">总长 <b>' + Math.round(st.totalLen / 1e6) + ' Mb</b></span>');

    const bits = [];
    bits.push('最长 ' + IDG.mb(Math.max.apply(null, S.k.map((c) => c.len))) + ' Mb');
    if (st.nLab) {
      const types = [];
      const seen = {};
      S.l.forEach((d) => { if (!seen[d.type]) { seen[d.type] = 1; types.push(d.type); } });
      bits.push('标签类型：' + types.join('、'));
    }
    if (st.miss) {
      const bad = [];
      const names = {};
      S.k.forEach((c) => { names[c.chr] = 1; });
      S.h.concat(S.l).forEach((d) => { if (!names[d.chr] && bad.indexOf(d.chr) < 0) bad.push(d.chr); });
      bits.push('⚠ ' + st.miss + ' 条记录的染色体不在核型表里（' + bad.slice(0, 6).join('、')
        + (bad.length > 6 ? '…' : '') + '），这些不会画出来');
    }
    if (!S.h.length) bits.push('未给热图：条带为单色');
    ui.setStatus(bits.join('；'));
  }

  function refresh() { parse(); paint(); }

  ui.bind(S, (key) => { if (key.indexOf('style.') === 0) paint(); });

  view.querySelector('#ci-run').addEventListener('click', () => {
    refresh();
    Tools.toast('已重绘');
  });

  view.querySelector('#ci-csv').addEventListener('click', () => {
    if (!S.k.length) { Tools.toast('还没有核型数据', true); return; }
    Tools.download(IDG.karyoCsv(S.k), 'karyotype_' + Tools.stamp() + '.csv');
  });

  ['#ci-1', '#ci-2', '#ci-3'].forEach((sel) => {
    view.querySelector(sel).addEventListener('input', () => {
      clearTimeout(view._ciT);
      view._ciT = setTimeout(refresh, 650);
    });
  });

  /* ---------------- 文件导入 ---------------- */
  /* xlsx 的多张工作表按顺序对到数据一/二/三；csv/txt 按列数归位 */
  function fill(kind, rows) {
    const txt = rows.filter((r) => r && r.some((c) => String(c).trim() !== ''))
      .map((r) => r.join('\t')).join('\n');
    view.querySelector('#ci-' + kind).value = txt;
  }
  function routeByCols(rows) {
    const width = rows.reduce((m, r) => Math.max(m, r.length), 0);
    if (width >= 6) return '3';
    if (width === 5) return '1';
    return '2';
  }

  ['1', '2', '3'].forEach((k) => {
    Tools.dropzone(view.querySelector('#ci-drop' + k), '.csv,.tsv,.txt,.xlsx', async (file) => {
      try {
        const rows = await XLSXRead(file);
        if (!rows.length) throw new Error('文件里没有数据');
        fill(k, rows);
        refresh();
        Tools.toast('已载入 ' + file.name + ' → 数据' + k);
      } catch (err) { Tools.toast('读取失败：' + err.message, true); }
    });
  });

  /* 最近上传：列数自动判定归属（5 列核型 / 4 列热图 / 6 列标签） */
  (async function bindRecent() {
    const sel = view.querySelector('#ci-recent');
    try {
      await Tools.bindRecent(sel, (rows, name) => {
        const kind = routeByCols(rows);
        fill(kind, rows);
        refresh();
        Tools.toast('已载入 ' + (name || '数据集') + ' → 数据' + kind);
      });
    } catch (e) { /* 后端没有该接口时静默降级 */ }
  })();

  ui.onExport(() => 'idiogram_' + Tools.stamp());

  /* ---------------- 示例数据 ---------------- */
  async function loadDemo() {
    try {
      const names = ['demo1.csv', 'demo2.csv', 'demo3.csv'];
      const texts = await Promise.all(names.map((f) => fetch('/static/tools/chromidiogram/' + f, { cache: 'no-store' })
        .then((r) => { if (!r.ok) throw new Error(f + ' ' + r.status); return r.text(); })));
      ['1', '2', '3'].forEach((k, i) => {
        view.querySelector('#ci-' + k).value = texts[i].replace(/^\ufeff/, '')
          .split(/\r?\n/).filter((l) => l.trim()).join('\n');
      });
      refresh();
      const st = IDG.stats(S.k, S.h, S.l);
      Tools.toast('示例：' + st.nChr + ' 条染色体 / ' + st.nHeat + ' 段热图 / ' + st.nLab + ' 个标签');
    } catch (err) {
      Tools.toast('示例数据取不到：' + err.message, true);
    }
  }
  view.querySelector('#ci-demo').addEventListener('click', loadDemo);

  loadDemo();
};
