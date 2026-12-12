/* 单细胞CNV分析（inferCNV）页面
 *
 * 版式对齐平台卡片：右侧四页签「参数选择 / 上传数据 / 图形设置 / 说明」，
 * 左侧一块 inferCNV 热图（参考细胞块 + 观察细胞块 + 基因组分隔 + 细胞类型图例）。
 * 计算与出图在浏览器里完成（表达矩阵不出本机），只有 rds 要走一次后端解析。
 */
Pages.tool_infercnv = function (view, it) {
  const S = {
    pos: null, matrix: null, ann: null, res: null,
    params: {
      hmm: true, refTypes: '', minExpr: 0.1, bins: 700, smooth: 5, denoise: true,
    },
    style: Object.assign({}, ICNV.DEFAULTS, { title: 'inferCNV', width: 760, height: 660 }),
  };
  const ui = TK.shell(view, {
    title: it.name,
    sub: '表达矩阵 + 细胞注释 → 相对表达平滑 → 3 状态 HMM，蓝缺失 / 红扩增',
  });
  view.querySelector('.tk-stage').insertAdjacentHTML('beforeend', '<div id="ic-tip" class="tk-hint"></div>');

  /* ---------------- 页签 1：参数选择 ---------------- */
  ui.pane('参数选择',
    '<div class="tk-sec"><b>参数选择</b></div>'
    + TK.field({
      key: 'params.hmm', label: '隐马尔可夫模型（HMM）', type: 'select',
      tip: 'TRUE：每行细胞沿基因组做 3 状态 Viterbi（缺失 / 中性 / 扩增），输出状态值，色块成段、噪声少。'
        + 'FALSE：直接显示平滑后的相对表达，过渡更连续但颗粒感重。'
        + '这里的 3 状态是简化模型，不是 inferCNV 的 6 状态。',
      options: [{ v: 'TRUE', t: 'TRUE' }, { v: 'FALSE', t: 'FALSE' }],
    }, S.params.hmm ? 'TRUE' : 'FALSE')
    + TK.field({
      key: 'params.refTypes', label: '参考细胞', type: 'text',
      ph: 'NULL，或 Monocyte,Macrophage',
      tip: '填细胞注释里的**细胞类型名**，多组用英文逗号分隔（如 Monocyte,Macrophage）。'
        + '这些细胞会单独画在上面的 Reference 块，并在计算时逐箱扣掉它们的平均表达；'
        + '留空或填 NULL 表示不做参考扣除，全部细胞进 Observations。',
    }, S.params.refTypes)
    + '<div class="tk-row" style="justify-content:flex-end">'
    + '<button class="btn sm" id="ic-rerun">重新分析</button>'
    + '<button class="btn sm primary" id="ic-next">下一步</button></div>'
    + '<div class="tk-hint">改完参考细胞或进阶参数后点「重新分析」；换数据文件用「下一步」到上传页。</div>'
    + '<details class="wsec" style="margin-top:10px"><summary>进阶参数<i>4</i></summary><div class="wsec-b">'
    + TK.field({
      key: 'params.minExpr', label: '最低平均表达', type: 'number', num: true, step: 0.01, min: 0, max: 20,
      tip: '细胞平均表达低于该值的基因不参与（平台口径 0.1，针对 10x 数据）。'
        + '矩阵已做过对数归一化时，0.1 可能筛掉一半基因，可降到 0.01。',
    }, S.params.minExpr)
    + TK.field({
      key: 'params.bins', label: '分箱数', type: 'number', num: true, step: 50, min: 100, max: 2000,
      tip: '整张图横向切多少列，按各染色体的基因数分配。列越多越细，但导出后每列不到 1 像素时看不出差别；600–900 最稳。',
    }, S.params.bins)
    + TK.field({
      key: 'params.smooth', label: '平滑窗口（箱）', type: 'number', num: true, step: 2, min: 1, max: 41,
      tip: '沿基因组对每行细胞做滑动平均，单位是列（箱）。窗口越大越平滑、段越粗；改成 1 等于不平滑。',
    }, S.params.smooth)
    + TK.field({
      key: 'params.denoise', label: '自动去噪', type: 'switch',
      tip: '再做一次 3 箱中值滤波，压掉单箱尖峰。',
    }, S.params.denoise)
    + '</div></details>');

  /* ---------------- 页签 2：上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-sec"><b>文件上传</b></div>'
    + '<div class="tk-drop" id="ic-drop1">表达矩阵：首列基因符号，首行细胞名（csv / tsv / xlsx / rds）</div>'
    + '<div class="tk-hint" id="ic-m1">还没载入矩阵</div>'
    + '<div class="tk-drop" id="ic-drop2" style="margin-top:8px">细胞注释（可选）：两列 cell + celltype，可再加 group</div>'
    + '<div class="tk-hint" id="ic-m2">没载入注释时，所有细胞归为「未注释」，Reference 块为空</div>'
    + '<div class="tk-row"><button class="btn sm primary" id="ic-run">开始分析</button>'
    + '<button class="btn sm" id="ic-demo">示例数据</button>'
    + '<button class="btn sm" id="ic-csv">导出分组表</button></div>'
    + '<div class="tk-hint">表达矩阵会先在浏览器里解析成数值矩阵再计算，数据不出本机。'
    + '细胞上限按 4000 × 4000 万的规模控制；超过时会提示先抽稀。</div>');

  /* ---------------- 页签 3：图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body) {
    return '<details class="wsec"' + (secSeq++ === 0 ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  ui.pane('图形设置',
    sec('文本样式',
      TK.field({
        key: 'style.font', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial / Helvetica' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas / 等宽' }],
      }, S.style.font)
      + TK.field({ key: 'style.labelSize', label: '注释字号', type: 'range', min: 8, max: 16, step: 1 }, S.style.labelSize)
      + TK.field({ key: 'style.fontSize', label: '坐标字号', type: 'range', min: 8, max: 16, step: 1 }, S.style.fontSize))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleSize', label: '标题字号', type: 'range', min: 10, max: 26, step: 1 }, S.style.titleSize))
    + sec('图形设置',
      TK.field({ key: 'style.maxRows', label: '观察细胞最多画', type: 'number', num: true, step: 50, min: 50, max: 2000 }, S.style.maxRows)
      + TK.field({ key: 'style.maxRefRows', label: '参考细胞最多画', type: 'number', num: true, step: 10, min: 10, max: 400 }, S.style.maxRefRows)
      + TK.field({ key: 'style.showDendro', label: '显示聚类树', type: 'switch' }, S.style.showDendro)
      + TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.scaleBar', label: '显示色标', type: 'switch' }, S.style.scaleBar)
      + TK.field({ key: 'style.chrLabel', label: '染色体编号', type: 'switch' }, S.style.chrLabel)
      + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 480 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 380 }, S.style.height))
    + sec('图形颜色',
      TK.field({ key: 'style.colorLow', label: '缺失（蓝）', type: 'color', tip: '拷贝数缺失端的颜色。' }, S.style.colorLow)
      + TK.field({ key: 'style.colorMid', label: '中性（白）', type: 'color', tip: '没有 CNV 时的底色。改成灰会让整体更柔和，但对比度下降。' }, S.style.colorMid)
      + TK.field({ key: 'style.colorHigh', label: '扩增（红）', type: 'color', tip: '拷贝数扩增端的颜色。国内期刊习惯红=扩增。' }, S.style.colorHigh)));

  /* ---------------- 页签 4：说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>算的是什么</b>：肿瘤单细胞里的大片段拷贝数变异，表现为整条或整段染色体上基因表达整体抬高/压低。'
    + '本页按基因组顺序排列基因，用相对表达（每个基因减去跨细胞均值）沿染色体做滑动平均，'
    + '再按需做 3 状态 HMM，颜色蓝=缺失、白=中性、红=扩增。</p>'
    + '<p><b>基因顺序</b>：本机没有 GTF / Biomart，只有 HGNC 的细胞遗传带（如 17q21.31）。'
    + '同一条染色体内按「p 臂由端粒向内、q 臂由内向外」排序，与 hg38 上 start 坐标的单调方向一致；'
    + '误差只可能出现在同一个带内部（那里本来也只有几十个基因）。所以横轴给的是**基因顺序**，不是碱基坐标。</p>'
    + '<p><b>参考细胞</b>：填入细胞类型名后，这些细胞单独成块画在上面，并在计算时逐箱扣掉它们的平均表达。'
    + '留空等于不做参考扣除——此时热图是「每个细胞相对全体细胞均值」的偏离，恶性细胞之间的一致性会差一些。</p>'
    + '<p><b>去噪</b>：滑动平均（窗口按箱计）+ 3 箱中值滤波，压掉单箱尖峰；'
    + 'HMM 打开后再用状态值替代原始值，得到成段的色块。</p>'
    + '<p><b>热图为什么是位图</b>：一行细胞常常不到 1 像素，用矢量矩形画要几十万个元素、浏览器会卡死。'
    + '所以热图主体按「细胞 × 箱」逐像素渲染成位图再嵌进 SVG，坐标、聚类树、注释条、图例仍是矢量，'
    + '导出 PNG / PDF / TIFF 时按 2 倍分辨率重采样。</p>'
    + '<p><b>与 R 版 inferCNV 的差别</b>（写方法段要照实写）：'
    + '① 基因顺序来自细胞遗传带而非 GTF 碱基坐标；'
    + '② HMM 是 3 状态简化模型（inferCNV 默认 6 状态 + i6 HMM）；'
    + '③ 没有做 subcluster 拆分与 denoise 的离群细胞剔除；'
    + '④ 分箱后按箱平滑，等效窗口宽度随基因密度变化。'
    + '结论方向（哪条染色体扩增、哪条缺失、恶性细胞与正常细胞的分离）通常一致，但不要把每段边界当碱基级断点。</p>'
    + '<p><b>输入</b>：表达矩阵（基因 × 细胞）+ 细胞注释（cell、celltype）。'
    + 'rds 只有在里面存的是 data.frame 时能直读；Seurat 的 S4 对象解不了，页面给 R 导出片段。</p>'
    + '</div>');

  /* ---------------- 解析 ---------------- */
  const MAX_NUM = 40e6;      // 基因 × 细胞 上限
  function toMatrix(tbl) {
    if (!tbl || tbl.length < 3) throw new Error('矩阵至少要 2 个基因 × 1 个细胞');
    const head = tbl[0];
    const nC = head.length - 1;
    const cells = [];
    for (let c = 1; c <= nC; c++) cells.push(String(head[c] || ('C' + c)).trim());
    const genes = [];
    for (let r = 1; r < tbl.length; r++) {
      const g = String(tbl[r][0] || '').trim();
      if (g) genes.push(g);
    }
    if (genes.length * nC > MAX_NUM) {
      throw new Error('矩阵太大（' + genes.length + ' 基因 × ' + nC + ' 细胞 = '
        + Math.round(genes.length * nC / 1e6) + ' 万格，上限 4000 万）：先抽稀细胞或只保留高变基因');
    }
    const mat = new Float32Array(genes.length * nC);
    for (let r = 1, gi = 0; r < tbl.length; r++) {
      const g = String(tbl[r][0] || '').trim();
      if (!g) continue;
      const row = tbl[r];
      const off = gi * nC;
      for (let c = 0; c < nC; c++) {
        const v = parseFloat(row[c + 1]);
        mat[off + c] = isFinite(v) ? v : 0;
      }
      gi++;
    }
    return { genes, cells, mat };
  }

  function toAnn(tbl) {
    const head = (tbl[0] || []).map((s) => String(s).toLowerCase().trim());
    let ci = head.findIndex((h) => /^(cell|cell_id|cellname|barcode|细胞|样本名)$/.test(h));
    let ti = head.findIndex((h) => /(celltype|cell_type|celltype_major|type|细胞类型|注释|group|亚群)/.test(h));
    if (ci < 0) ci = 0;
    if (ti < 0) ti = 1;
    const map = new Map();
    for (let r = 1; r < tbl.length; r++) {
      const c = String(tbl[r][ci] || '').trim();
      const t = String(tbl[r][ti] || '').trim();
      if (c) map.set(c, t || '未注释');
    }
    return map;
  }

  function applyAnn(m, annMap) {
    if (!annMap) return m.cells.map(() => '未注释');
    return m.cells.map((c) => annMap.get(c) || '未注释');
  }

  /* ---------------- 运行 ---------------- */
  async function run() {
    if (!S.pos) { Tools.toast('基因座注释还没加载完', true); return; }
    if (!S.matrix) { Tools.toast('先载入表达矩阵', true); return; }
    const types = applyAnn(S.matrix, S.ann);
    const refTypes = String(S.params.refTypes || '')
      .split(/[,，;；]/).map((s) => s.trim()).filter((s) => s && !/^null$/i.test(s));
    ui.setStatus('计算中：' + S.matrix.genes.length + ' 基因 × ' + S.matrix.cells.length + ' 细胞…');
    await new Promise((r) => setTimeout(r, 30));
    try {
      const t0 = performance.now();
      S.res = ICNV.compute({
        genes: S.matrix.genes, cells: S.matrix.cells, types, mat: S.matrix.mat,
      }, S.pos, {
        refTypes, minExpr: S.params.minExpr, bins: S.params.bins,
        smooth: S.params.smooth,
        /* select 给的是字符串 'TRUE' / 'FALSE'，'FALSE' 也是真值，必须显式比一次 */
        hmm: S.params.hmm === true || String(S.params.hmm).toUpperCase() === 'TRUE',
        denoise: S.params.denoise,
      });
      S.ms = Math.round(performance.now() - t0);
      paint();
      if (refTypes.length && !S.res.stats.refCells) {
        Tools.toast('参考细胞没匹配上任何细胞类型，检查名字是否与注释表一致', true);
      }
    } catch (err) {
      console.error(err);
      S.res = null;
      ui.setStatus('');
      ui.setPlot('<div class="tk-note" style="margin:20px">算不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  function paint() {
    if (!S.res) return;
    ui.setPlot(ICNV.figHeatmap(S.res, S.style));
    const s = S.res.stats;
    ui.setChips('<span class="chip ok">基因 <b>' + s.genesUsed + '</b>/' + s.genesIn + '</span>'
      + '<span class="chip">细胞 <b>' + s.cells + '</b></span>'
      + '<span class="chip">参考 <b>' + s.refCells + '</b></span>'
      + '<span class="chip">分箱 <b>' + s.bins + '</b></span>'
      + '<span class="chip">HMM <b>' + (s.hmm ? 'TRUE' : 'FALSE') + '</b></span>'
      + (S.ms ? '<span class="chip">' + S.ms + ' ms</span>' : ''));
    ui.setStatus('细胞按分组排在一起、组内做平均连接聚类；参考块在上、观察块在下；'
      + '颜色 −1 蓝（缺失）→ 0 白 → +1 红（扩增）');
    const tip = view.querySelector('#ic-tip');
    if (tip) {
      tip.innerHTML = '横轴是基因顺序（HGNC 细胞遗传带），不是碱基坐标；'
        + '悬停色块可看细胞名与分组。图例里的「（参考）」表示该类型被算进了参考细胞。';
    }
  }

  /* ---------------- 文件 ---------------- */
  function setMsg(id, html) {
    const el = view.querySelector('#' + id);
    if (el) el.innerHTML = html;
  }

  async function ingestMatrix(file) {
    const name = file.name || '';
    try {
      if (/\.(rds|rda|rdata)$/i.test(name)) {
        setMsg('ic-m1', '读取 rds…');
        const fd = new FormData();
        fd.append('file', file);
        const res = await fetch('/api/infercnv/rds', { method: 'POST', body: fd });
        const data = await res.json();
        if (!res.ok) {
          const d = data.detail || {};
          const msg = typeof d === 'string' ? d : (d.message || 'rds 读取失败');
          setMsg('ic-m1', '<b>' + TK.esc(msg) + '</b>');
          ui.setPlot('<div class="tk-note" style="margin:20px;line-height:1.9"><b>' + TK.esc(msg)
            + '</b><br>Seurat 对象本机解不了，在 R 里导两张表再分别上传：'
            + '<pre style="white-space:pre-wrap;font-size:12px;background:#f6f8fc;padding:8px;border-radius:6px">'
            + TK.esc((typeof d === 'object' && d.code) || '')
            + '</pre></div>');
          Tools.toast(msg, true);
          return;
        }
        S.matrix = toMatrix(data.rows);
        S.matrix.source = name;
      } else {
        const tbl = await XLSXRead(file);
        S.matrix = toMatrix(tbl);
        S.matrix.source = name;
      }
      setMsg('ic-m1', '已载入 <b>' + TK.esc(name) + '</b>：' + S.matrix.genes.length + ' 基因 × '
        + S.matrix.cells.length + ' 细胞');
      await run();
    } catch (err) {
      setMsg('ic-m1', '读取失败：' + TK.esc(err.message));
      Tools.toast('读取失败：' + err.message, true);
    }
  }

  async function ingestAnn(file) {
    try {
      const tbl = await XLSXRead(file);
      S.ann = toAnn(tbl);
      const types = {};
      S.ann.forEach((v) => { types[v] = (types[v] || 0) + 1; });
      setMsg('ic-m2', '已载入注释 <b>' + TK.esc(file.name) + '</b>：' + S.ann.size + ' 个细胞，'
        + Object.keys(types).map((k) => TK.esc(k) + '(' + types[k] + ')').join('、'));
      if (S.matrix) await run();
    } catch (err) {
      Tools.toast('注释读取失败：' + err.message, true);
    }
  }

  async function loadDemo() {
    try {
      if (!S.pos) S.pos = await (await fetch('/static/tools/infercnv/gene_pos_hsa.json')).json();
      S.matrix = ICNV.demo(S.pos);
      S.ann = null;
      const m = new Map();
      S.matrix.cells.forEach((c, i) => m.set(c, S.matrix.types[i]));
      S.ann = m;
      setMsg('ic-m1', '示例：' + S.matrix.genes.length + ' 基因 × ' + S.matrix.cells.length
        + ' 细胞（每 12 个基因取 1 个，覆盖 1–22/X/Y）');
      setMsg('ic-m2', '示例注释：2 组正常细胞 + 4 个恶性亚克隆，各带整段染色体扩增/缺失');
      S.params.refTypes = 'Monocyte/Macrophage,Oligodendrocyte (non-malignant)';
      const el = view.querySelector('#f_params_refTypes');
      if (el) el.value = S.params.refTypes;
      await run();
      Tools.toast('已用示例数据跑完（构造数据，只用于验证流程）');
    } catch (err) {
      Tools.toast('示例数据出错：' + err.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#ic-rerun').addEventListener('click', () => {
    if (S.matrix) run(); else Tools.toast('先到「上传数据」载入矩阵', true);
  });
  view.querySelector('#ic-next').addEventListener('click', () => {
    const tabs = view.querySelectorAll('.tk-tab');
    if (tabs[1]) tabs[1].click();
  });
  view.querySelector('#ic-run').addEventListener('click', run);
  view.querySelector('#ic-demo').addEventListener('click', loadDemo);
  view.querySelector('#ic-csv').addEventListener('click', () => {
    if (!S.res) { Tools.toast('还没有结果', true); return; }
    Tools.download(ICNV.tableCsv(S.res), 'infercnv_chr_mean_' + Tools.stamp() + '.csv');
  });
  Tools.dropzone(view.querySelector('#ic-drop1'), '.csv,.tsv,.txt,.xlsx,.rds,.rda', ingestMatrix);
  Tools.dropzone(view.querySelector('#ic-drop2'), '.csv,.tsv,.txt,.xlsx', ingestAnn);

  ui.bind(S, (path) => {
    /* HMM / 表达下限 / 分箱 / 平滑 / 去噪 要重算；样式只重画 */
    if (['params.hmm', 'params.minExpr', 'params.bins', 'params.smooth', 'params.denoise'].indexOf(path) >= 0) {
      run(); return;
    }
    paint();
  });

  ui.onExport(() => 'infercnv_' + Tools.stamp());

  (async function init() {
    try {
      S.pos = await (await fetch('/static/tools/infercnv/gene_pos_hsa.json')).json();
      ui.setStatus('已加载基因座注释：' + S.pos.n + ' 个基因 / ' + S.pos.chr.length + ' 条染色体（'
        + S.pos.genome + '）');
      await loadDemo();
    } catch (err) {
      console.warn(err);
      ui.setStatus('基因座注释加载失败：' + err.message + '（先跑 scripts/build_infercnv_gene_pos.py）');
    }
  })();
};
