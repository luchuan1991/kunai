/* 单细胞分析：10x / h5ad → QC → HVG → PCA → UMAP → 聚类 → 标记基因 → 四张图。
 *
 * 三个页签对应面板上的三个：单细胞（跑流程）、人工注释（改簇名重画图）、Seurat（R 路径说明）。
 * 算法差异写在页面里，不藏在代码注释里：聚类是 KMeans 不是 Leiden，降维是 TruncatedSVD 不是 Scanpy 的 PCA。
 */
Pages.scrna = function (view) {
  setTitle('单细胞分析', '<a href="#/">概览</a> / <a href="#/market?sec=analysis">技能市场</a> / 单细胞', 'tools');

  const S = { tab: 'run', man: null, res: null, busy: false, labels: {} };

  view.innerHTML = ''
    + '<div class="card tight">'
    + '  <div class="row spread" style="gap:12px">'
    + '    <div class="row" style="gap:8px"><b style="font-size:17px">单细胞分析</b>'
    + '      <span class="badge" style="background:#EAF1FF;color:#2F80ED">本地执行 · 以结果所示降维方法为准</span></div>'
    + '    <button class="btn sm ghost" id="scn-back">← 返回分析工具</button>'
    + '  </div>'
    + '  <div class="sub" style="margin-top:10px;line-height:1.8">'
    + '    加载 10x 三件套或 h5ad，做质控、归一化、高变基因筛选、降维、聚类与标记基因分析，'
    + '输出降维图、DotPlot、Violin 和 Heatmap。人工注释后可重画降维图。'
    + '  </div>'
    + '  <div class="cs-tabs">'
    + '    <button class="cs-tab on" data-t="run"><b>单细胞</b><small>跑流程出四图</small></button>'
    + '    <button class="cs-tab" data-t="anno"><b>人工注释</b><small>改簇名重画 UMAP</small></button>'
    + '    <button class="cs-tab" data-t="seurat"><b>Seurat</b><small>R 路径说明</small></button>'
    + '  </div>'
    + '</div>'
    + '<div id="scn-body"></div>';

  $('#scn-back').onclick = () => { location.hash = '#/market?sec=analysis'; };
  view.querySelectorAll('.cs-tab').forEach((b) => {
    b.onclick = () => {
      S.tab = b.dataset.t;
      view.querySelectorAll('.cs-tab').forEach((x) => x.classList.toggle('on', x === b));
      paint();
    };
  });

  /* ---------------------------------------------------------- 单细胞 */

  const paintRun = () => {
    const man = S.man || { datasets: { items: [] } };
    const items = man.datasets.items || [];
    $('#scn-body').innerHTML = ''
      + '<div class="card tight" style="margin-top:12px">'
      + '  <div class="row spread"><b>选择数据集</b><span class="sub">'
      + (items.length ? items.length + ' 个可用' : '无') + '</span></div>'
      + '<div class="scn-ds">' + items.map((d, i) => '<label class="scn-item">'
        + '<input type="radio" name="scn-src" value="' + esc(d.id) + '"'
        + (i === 0 ? ' checked' : '') + ' data-kind="' + esc(d.kind) + '">'
        + '<span><b>' + esc(d.name) + '</b><small>' + esc(d.detail) + '</small></span></label>').join('')
        + '</div>'
      + (items.length ? '<div class="scn-samples" id="scn-samples"></div>' : '')
      + '  <div class="row" style="gap:10px;margin-top:12px;align-items:center">'
      + '    <label class="btn sm ghost" style="cursor:pointer">新建数据集（上传 .h5ad）'
      + '      <input type="file" id="scn-up" accept=".h5ad" hidden></label>'
      + '    <span class="sub" id="scn-up-msg">上传后自动出现在上面的列表里；10x 三件套请放到 data/ 下再由我登记</span>'
      + '  </div>'
      + '</div>'
      + '<div class="card tight" style="margin-top:12px">'
      + '  <b>运行参数</b>'
      + '  <div class="scn-params">'
      + [['max_cells', '最大细胞数', 6000], ['n_clusters', '聚类数 k', 8],
        ['n_hvg', '高变基因', 2000], ['n_pcs', 'PC 数', 30],
        ['n_neighbors', '近邻数', 15], ['min_dist', 'min_dist', 0.3]]
        .map(([k, cn, v]) => '<label class="scn-p"><span>' + cn + '</span>'
          + '<input id="scn-' + k + '" class="cs-num" value="' + v + '"></label>').join('')
      + '  </div>'
      + '  <div class="am-note" style="margin-top:10px" id="scn-steps"></div>'
      + '</div>'
      + '<div class="row spread" style="margin:14px 2px">'
      + '<span class="sub" id="scn-status"></span>'
      + '<button class="btn" id="scn-go">立即开始</button></div>'
      + '<div id="scn-result"></div>';

    paintSamples();
    const up = $('#scn-up');
    if (up) {
      up.onchange = async (e) => {
        const f = e.target.files && e.target.files[0];
        if (!f) return;
        $('#scn-up-msg').textContent = '上传中：' + f.name;
        try {
          const fd = new FormData();
          fd.append('file', f);
          // 不能用 api()：它固定发 Content-Type: application/json，multipart 会被拒
          const resp = await fetch('/api/tools/scrna/upload', { method: 'POST', body: fd });
          const r = await resp.json();
          if (!resp.ok) throw new Error(r.detail || '上传失败');
          $('#scn-up-msg').textContent = '已上传 ' + (r.bytes / 1048576).toFixed(1) + ' MB，正在刷新列表…';
          S.man = await api('/api/tools/scrna/datasets');
          paint();
        } catch (err) { $('#scn-up-msg').textContent = err.message; }
      };
    }
    view.querySelectorAll('input[name="scn-src"]').forEach((r) => {
      r.onchange = paintSamples;
    });
    const steps = (man.steps || []).map((s) => '<b>' + s[0] + '</b>：' + s[1]).join('　·　');
    $('#scn-steps').innerHTML = steps || '流程：QC → 归一化 → HVG → PCA → UMAP → 聚类 → 标记基因';
    $('#scn-go').onclick = runIt;
    if (S.res) paintResult(S.res);
  };

  const currentDs = () => {
    const r = view.querySelector('input[name="scn-src"]:checked');
    if (!r) return null;
    const items = (S.man && S.man.datasets.items) || [];
    return items.find((x) => x.id === r.value) || null;
  };

  const paintSamples = () => {
    const d = currentDs();
    const host = $('#scn-samples');
    if (!host) return;
    if (!d || d.kind !== '10x' || !(d.samples || []).length) { host.innerHTML = ''; return; }
    host.innerHTML = '<div class="sub" style="margin-top:8px">选择样本（默认全选，细胞数多的样本会先被抽稀）</div>'
      + '<div class="scn-chips">' + d.samples.map((s) => '<label class="scn-chip">'
        + '<input type="checkbox" value="' + esc(s) + '" checked>' + esc(s) + '</label>').join('')
      + '</div>';
  };

  // 单细胞一次要跑 30–90 秒，用户这时切走页面很常见；回调里再碰 #scn-status / #scn-result
  // 就是 null.textContent，整页脚本会崩（实测在冒烟里炸过两次）。统一走这两个 helper。
  const setStatus = (t) => {
    const el = $('#scn-status');
    if (el) el.textContent = t;
  };

  const runIt = async () => {
    if (S.busy) return;
    const d = currentDs();
    if (!d) { toast('请先选数据集', true); return; }
    const samples = [...view.querySelectorAll('#scn-samples input:checked')].map((x) => x.value);
    if ($('#scn-samples input') && !samples.length) {
      toast('请至少选择一个样本', true);
      return;
    }
    const num = (id, dflt) => {
      const el = $('#scn-' + id);
      const v = el ? parseFloat(el.value) : NaN;
      return Number.isFinite(v) ? v : dflt;
    };
    S.busy = true;
    const b = $('#scn-go');
    if (b) { b.disabled = true; b.textContent = '运行中…（首次约 60–90 秒）'; }
    setStatus('正在进行质控、降维与聚类，请勿刷新');
    try {
      const r = await api('/api/tools/scrna/run', {
        method: 'POST',
        body: JSON.stringify({
          source: d.id, samples,
          max_cells: num('max_cells', 6000), n_clusters: num('n_clusters', 8),
          n_hvg: num('n_hvg', 2000), n_pcs: num('n_pcs', 30),
          n_neighbors: num('n_neighbors', 15), min_dist: num('min_dist', 0.3),
        }),
      });
      S.res = r; S.labels = {};
      (r.clusters || []).forEach((c) => { S.labels[c.id] = c.label; });
      paintResult(r);
      setStatus('');
    } catch (e) {
      toast(e.message, true);
      setStatus(e.message);
    } finally {
      S.busy = false;
      if (b) { b.disabled = false; b.textContent = '立即开始'; }
    }
  };

  const paintResult = (r) => {
    const host = $('#scn-result');
    if (!host) return;                 // 页面已切走，结果丢掉即可
    const figs = r.figures || {};
    const figBox = (key, title, note) => figs[key]
      ? '<div class="scn-fig"><div class="scn-fig-h">' + title + '</div>'
        + '<img src="' + esc(figs[key]) + '?t=' + Date.now() + '" alt="' + key + '">'
        + (note ? '<div class="sub" style="margin-top:4px">' + note + '</div>' : '') + '</div>'
      : '';
    host.innerHTML = ''
      + '<div class="card tight" style="margin-top:4px">'
      + '  <div class="cs-kpi">'
      + [['细胞', r.n_cells], ['基因', r.n_genes], ['高变基因', r.n_hvg],
        ['聚类', r.n_clusters], ['耗时', r.seconds + 's']]
        .map((x) => '<div class="cs-k"><b>' + x[1] + '</b><span>' + x[0] + '</span></div>').join('')
      + '  </div>'
      + '  <div class="sub">数据：' + esc(r.title) + ' · 样本 ' + esc((r.samples || []).join('、'))
      + ' · 方法 ' + esc(r.method) + '</div>'
      + figBox('umap', '图 1 ' + r.method + '：细胞按簇分布', '')
      + figBox('dotplot', '图 2 DotPlot：标记基因在各簇的表达比例与平均表达', '')
      + figBox('violin', '图 3 Violin：标记基因在各簇的表达分布', '')
      + figBox('heatmap', '图 4 Heatmap：各簇标记基因平均表达（z 标准化）', '')
      + '  <div class="cs-h" style="margin-top:14px">标记基因（每簇前 5）</div>'
      + '  <div class="am-wrap" style="max-height:36vh"><table class="am-tab-tbl"><thead><tr>'
      + '<th><b>簇</b></th><th><b>基因</b></th><th><b>log2FC</b></th>'
      + '<th><b>p</b></th><th><b>BH FDR</b></th><th><b>本簇表达%</b></th><th><b>其余簇表达%</b></th>'
      + '</tr></thead><tbody>'
      + (r.markers || []).map((m) => '<tr>'
        + '<td class="am-sticky">C' + (m.cluster + 1) + '</td>'
        + '<td><b style="font-style:italic">' + esc(m.gene) + '</b></td>'
        + '<td>' + m.log2fc + '</td><td>' + m.p + '</td><td>' + Number(m.fdr).toPrecision(3) + '</td>'
        + '<td>' + m.pct_in + '</td><td>' + m.pct_out + '</td></tr>').join('')
      + '</tbody></table></div>'
      + '  <div class="am-src">' + esc(r.note) + '</div></div>';
  };

  /* ---------------------------------------------------------- 人工注释 */

  const paintAnno = () => {
    if (!S.res) {
      $('#scn-body').innerHTML = '<div class="card tight" style="margin-top:12px">'
        + '<div class="am-warn">还没有分析结果，先到「单细胞」页签跑一次。</div></div>';
      return;
    }
    const r = S.res;
    $('#scn-body').innerHTML = ''
      + '<div class="card tight" style="margin-top:12px">'
      + '  <b>把 cluster 改成细胞类型</b>'
      + '  <div class="sub">命名后点「应用」，用同一套坐标重画 UMAP；不重跑流程。'
      + '标记基因表仍按原簇号（C1、C2…）对应。</div>'
      + '<div class="scn-anno">' + (r.clusters || []).map((c) => '<label class="scn-a">'
        + '<span>C' + (c.id + 1) + ' <i>n=' + c.n + '</i></span>'
        + '<input data-cid="' + c.id + '" value="' + esc(S.labels[c.id] || c.label) + '"></label>').join('')
        + '</div>'
      + '  <div class="row" style="gap:10px;margin-top:10px">'
      + '    <button class="btn" id="scn-apply">应用注释并重画</button>'
      + '    <button class="btn sm ghost" id="scn-reset">还原为 C1…Cn</button>'
      + '    <div style="flex:1"></div><span class="sub" id="scn-anno-msg"></span></div>'
      + '</div>'
      + '<div id="scn-annofig"></div>';

    $('#scn-apply').onclick = async () => {
      const mapping = {};
      view.querySelectorAll('.scn-a input').forEach((i) => {
        mapping[i.dataset.cid] = (i.value || '').trim();
      });
      try {
        const res = await api('/api/tools/scrna/annotate', {
          method: 'POST', body: JSON.stringify({ job: r.job, mapping }),
        });
        S.labels = mapping;
        $('#scn-annofig').innerHTML = '<div class="scn-fig">'
          + '<div class="scn-fig-h">图 1（人工注释后）' + esc(r.method) + '：按细胞类型着色</div>'
          + '<img src="' + esc(res.figure) + '?t=' + Date.now() + '" alt="umap"></div>';
        $('#scn-anno-msg').textContent = '已重画';
      } catch (e) { toast(e.message, true); }
    };
    $('#scn-reset').onclick = () => {
      view.querySelectorAll('.scn-a input').forEach((i) => {
        i.value = 'C' + (Number(i.dataset.cid) + 1);
      });
    };
  };

  /* ---------------------------------------------------------- Seurat */

  const paintSeurat = () => {
    $('#scn-body').innerHTML = '<div class="card tight" style="margin-top:12px">'
      + '<b>Seurat（R）路径</b>'
      + '<div class="am-warn" style="margin-top:8px">本机没有 R 环境，Seurat 跑不了。'
      + '这条不做假接口——下面是等价的 Python 步骤，结果口径一致，只是函数名不同。</div>'
      + '<div class="am-wrap" style="margin-top:10px"><table class="am-tab-tbl"><thead><tr>'
      + '<th><b>Seurat</b></th><th><b>本平台对应</b></th></tr></thead><tbody>'
      + [['Read10X + CreateSeuratObject', '读 barcodes / features / matrix.mtx（内置数据直接解压读取）'],
        ['PercentageFeatureSet + subset', 'QC：细胞 ≥200 基因、基因 ≥3 细胞'],
        ['NormalizeData', '每细胞 1e4 计数 + log1p'],
        ['FindVariableFeatures(2000)', '按方差取前 2000 个高变基因'],
        ['RunPCA', 'TruncatedSVD（稀疏矩阵，不做中心化）'],
        ['RunUMAP', 'umap-learn，n_neighbors=15 / min_dist=0.3'],
        ['FindNeighbors + FindClusters', 'KMeans（Leiden 需 igraph，本机未装）'],
        ['FindAllMarkers(wilcox)', 'Wilcoxon 秩和（cluster vs 其余）+ log2FC'],
        ['RenameIdents + DimPlot', '「人工注释」页签：改簇名后重画 UMAP']]
        .map((x) => '<tr><td class="am-sticky">' + esc(x[0]) + '</td>'
          + '<td style="white-space:normal;color:#475569">' + esc(x[1]) + '</td></tr>').join('')
      + '</tbody></table></div>'
      + '<div class="am-src">要真跑 Seurat，把 R 装到 PATH 里再由后端调用即可，接口位置留在这里说明，'
      + '不预先编造命令输出。</div></div>';
  };

  const paint = () => {
    if (S.tab === 'run') paintRun();
    else if (S.tab === 'anno') paintAnno();
    else paintSeurat();
  };

  api('/api/tools/scrna/datasets').then((m) => {
    S.man = m;
    paint();
    analysisExample('scn', 'scrna', (data) => {
      const ds = m.datasets.items.find((item) => item.id === data.dataset);
      if (!ds) throw new Error('请检查内置 10x 示例数据');
      S.res = null;
      S.labels = {};
      view.querySelector('.cs-tab[data-t="run"]').click();
      const radio = [...view.querySelectorAll('[name="scn-src"]')].find((el) => el.value === ds.id);
      radio.checked = true;
      paintSamples();
      $('#scn-max_cells').value = 1500;
      $('#scn-n_clusters').value = 6;
      $('#scn-n_hvg').value = 1000;
      $('#scn-n_pcs').value = 20;
      $('#scn-n_neighbors').value = 10;
    });
  }).catch((e) => {
    $('#scn-body').innerHTML = '<div class="card tight" style="margin-top:12px">'
      + '<div class="am-warn">' + esc(e.message) + '</div></div>';
  });
};
