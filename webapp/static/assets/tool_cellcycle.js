/* 细胞周期分析（Phase on tSNE/UMAP）页面
 *
 * 版式对齐平台卡片：右侧三页签「上传数据 / 图形设置 / 说明」，参数「降维方法」放在上传页里。
 * 画面就是一张按细胞周期着色的降维散点图，图例 G1 / G2M / S。
 *
 * 周期来源：表里有 phase 列（Seurat CellCycleScoring 的结果）就用它；
 * 没有才用 S/G2M 标记基因现算——两者都记在状态栏里，别让读者猜。
 */
Pages.tool_cellcycle = function (view, it) {
  const PH = ['G1', 'S', 'G2M'];
  const S = {
    model: null, phases: null, src: '', dim: 'umap',
    params: { dim: 'umap' },
    style: {
      width: 720, height: 560, title: 'Phase', font: 'Arial', titleColor: '#1c2230', titleSize: 15,
      axisFont: 'Arial', axisColor: '#3a4252', axisSize: 10, labelSize: 10,
      legendSize: 10, showLegend: true, pointR: 2.4, opacity: 0.85,
      cG1: '#b8973a', cS: '#4a9ea8', cG2M: '#3b6fb8',
    },
  };
  const ui = TK.shell(view, {
    title: it.name,
    sub: '按细胞周期（G1 / S / G2M）给降维图着色',
  });

  /* ---------------- 上传数据 ---------------- */
  ui.pane('上传数据',
    TK.field({
      key: 'params.dim', label: '降维方法', type: 'select',
      tip: '必须和输入数据里实际存在的坐标一致：表里是 UMAP_1/UMAP_2 就选 UMAP，'
        + '是 tSNE_1/tSNE_2 就选 tSNE。选错会直接报错——拿一套坐标冒充另一套，图看着没问题但轴是错的。',
      options: [{ v: 'tsne', t: 'tSNE' }, { v: 'umap', t: 'UMAP' }],
    }, S.params.dim)
    + '<div class="tk-sec"><b>文件上传</b></div>'
    + '<div class="tk-drop" id="cc-drop">拖入 / 点击选择：细胞宽表（含 UMAP/tSNE 坐标、phase 或 S·G2M 标记基因列）</div>'
    + '<div class="tk-hint" id="cc-msg">还没载入数据。rds 只有在里面存的是 data.frame 时能直读；'
    + 'Seurat 对象请在 R 里 <code>FetchData(obj, c("UMAP_1","UMAP_2","Phase", genes))</code> 导成 csv 再传。</div>'
    + '<div class="tk-row"><button class="btn sm primary" id="cc-run">开始做图</button>'
    + '<button class="btn sm" id="cc-demo">示例数据</button>'
    + '<button class="btn sm" id="cc-cur">用已载入的单细胞数据</button>'
    + '<button class="btn sm" id="cc-csv">导出周期表</button></div>'
    + '<div class="tk-hint">宽表要能认出坐标列（UMAP_1 / UMAP_2 或 tSNE_1 / tSNE_2）。'
    + '周期判定优先用表里的 phase 列；没有就用 S 期与 G2M 期标记基因现算。</div>');

  /* ---------------- 图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open || k === 1) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  ui.pane('图形设置',
    sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleColor', label: '字体颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 8, max: 26, step: 1 }, S.style.titleSize))
    + sec('坐标轴设置',
      TK.field({ key: 'style.axisFont', label: '文本样式·字体', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }] }, S.style.axisFont)
      + TK.field({ key: 'style.axisColor', label: '文本样式·字体颜色', type: 'color' }, S.style.axisColor)
      + TK.field({ key: 'style.axisSize', label: '文本样式·字号', type: 'range', min: 7, max: 16, step: 1 }, S.style.axisSize)
      + TK.field({ key: 'style.labelSize', label: '标签样式·字号', type: 'range', min: 7, max: 18, step: 1 }, S.style.labelSize))
    + sec('图例设置',
      TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 16, step: 1 }, S.style.legendSize))
    + sec('图形颜色',
      TK.field({ key: 'style.cG1', label: 'G1', type: 'color', tip: 'G1 期（未进入周期）的颜色。样本里通常占多数，用低饱和色。' }, S.style.cG1)
      + TK.field({ key: 'style.cS', label: 'S', type: 'color', tip: 'S 期（DNA 合成）的颜色。' }, S.style.cS)
      + TK.field({ key: 'style.cG2M', label: 'G2M', type: 'color', tip: 'G2/M 期（分裂准备与有丝分裂）的颜色。' }, S.style.cG2M))
    + sec('图形大小',
      TK.field({ key: 'style.pointR', label: '点大小', type: 'range', min: 1, max: 6, step: 0.2 }, S.style.pointR)
      + TK.field({ key: 'style.opacity', label: '点透明度', type: 'range', min: 0.3, max: 1, step: 0.05 }, S.style.opacity)
      + TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 420 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 320 }, S.style.height)));

  /* ---------------- 说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图画的是什么</b>：把每个细胞按细胞周期阶段上色，铺在 tSNE / UMAP 上。'
    + '看的是「增殖细胞集中在哪个亚群」——G2M/S 多的亚群通常是增殖活跃的那一群。</p>'
    + '<p><b>周期怎么来的</b>：表里有 <code>phase</code> 列（Seurat <code>CellCycleScoring</code> 的结果）就直接用；'
    + '没有就用 S 期与 G2M 期标记基因现算：score = 标记基因均值 − 该细胞全体基因均值，'
    + '两者都 ≤0 记 G1，否则取较高者。状态栏会写明这次是哪种来源。</p>'
    + '<p><b>降维方法必须对得上</b>：选 tSNE 但数据里是 UMAP 坐标时直接报错。'
    + '两套坐标长得都像「一团一团的点」，拿错一套不会有人看出来，但轴和距离全错。</p>'
    + '<p><b>怎么读</b>：这张图能说明「周期细胞在哪些亚群」，不能说明「细胞周期被谁调控」。'
    + '两组比较、看构成比变化，用「细胞周期比较」那张卡；真要统计差异得做比例检验并交代采样时间——'
    + '增殖比例随培养时间漂移很大。</p>'
    + '</div>');

  /* ---------------- 数据 ---------------- */
  function dimOf(model) {
    const c = [model.columns.umap1, model.columns.umap2].join(' ');
    if (/tsne/i.test(c)) return 'tsne';
    if (/umap/i.test(c)) return 'umap';
    if (/^[xy]$/i.test(String(model.columns.umap1).trim())) return 'generic';
    return 'unknown';
  }

  function setModel(model, label) {
    S.model = model;
    const d = dimOf(model);
    if (d === 'tsne' || d === 'umap') {
      S.params.dim = d;
      const sel = view.querySelector('#f_params_dim');
      if (sel) sel.value = d;
    }
    const el = view.querySelector('#cc-msg');
    if (el) {
      el.innerHTML = '已载入 <b>' + TK.esc(label) + '</b>：' + model.n + ' 个细胞 / '
        + model.clusters.length + ' 个亚群；坐标列 '
        + TK.esc(model.columns.umap1 + ' / ' + model.columns.umap2)
        + (model.cells[0] && model.cells[0].phase ? '；含 phase 列' : '；无 phase 列，将用标记基因现算');
    }
  }

  function run() {
    if (!S.model) { Tools.toast('先载入数据，或点「示例数据」', true); return; }
    const real = dimOf(S.model);
    if (real !== 'generic' && S.params.dim !== real) {
      const msg = '降维方法对不上：数据里是 ' + (real === 'tsne' ? 'tSNE' : 'UMAP') + ' 坐标（'
        + S.model.columns.umap1 + ' / ' + S.model.columns.umap2 + '），你选的是 '
        + (S.params.dim === 'tsne' ? 'tSNE' : 'UMAP') + '。改选另一项，或换一份带对应坐标的数据。';
      ui.setStatus('');
      ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">' + TK.esc(msg) + '</div>');
      Tools.toast(msg, true);
      return;
    }
    try {
      let phases = null, src = '';
      const hasPhase = S.model.cells.some((c) => c.phase && /^(G1|S|G2M)$/i.test(c.phase));
      if (hasPhase) {
        phases = S.model.cells.map((c) => {
          const v = String(c.phase || '').toUpperCase().replace('/', '');
          return v === 'G2M' || v === 'G2' || v === 'M' ? 'G2M' : (v === 'S' ? 'S' : 'G1');
        });
        src = '表里的 phase 列';
      } else {
        const cc = SCEngine.cellCycle(S.model);
        phases = cc.phases;
        src = '由 S/G2M 标记基因现算（S ' + cc.sGenes.length + ' 个、G2M ' + cc.g2mGenes.length + ' 个）';
      }
      S.phases = phases;
      S.src = src;
      paint();
    } catch (err) {
      console.error(err);
      ui.setStatus('');
      ui.setChips('');
      ui.setPlot('<div class="tk-note" style="margin:20px">做不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  function paint() {
    if (!S.phases) return;
    ui.setPlot(figPhase(S.model, S.phases, S.style, S.params.dim));
    const cnt = { G1: 0, S: 0, G2M: 0 };
    S.phases.forEach((p) => { cnt[p] = (cnt[p] || 0) + 1; });
    const n = S.phases.length;
    ui.setChips(PH.map((p) => '<span class="chip">' + p + ' <b>' + cnt[p] + '</b>（'
      + (n ? (cnt[p] / n * 100).toFixed(1) : '0') + '%）</span>').join('')
      + '<span class="chip ok">细胞 <b>' + n + '</b></span>'
      + '<span class="chip">' + (S.params.dim === 'tsne' ? 'tSNE' : 'UMAP') + '</span>');
    ui.setStatus('周期来源：' + S.src + '；坐标：' + S.model.columns.umap1 + ' / ' + S.model.columns.umap2);
  }

  /* ---------------- 出图 ---------------- */
  function figPhase(model, phases, st, dim) {
    const W = Math.round(st.width), H = Math.round(st.height);
    const esc = TK.esc;
    const fam = (f) => (f === 'Times' ? '"Times New Roman", "Songti SC", serif'
      : f === 'Consolas' ? '"Consolas", monospace'
        : '"Arial", "Helvetica Neue", "Microsoft YaHei", sans-serif');
    const T = (x, y, s, o) => '<text x="' + x.toFixed(1) + '" y="' + y.toFixed(1) + '" font-family="'
      + esc(fam(o.font)) + '" font-size="' + o.size + '" fill="' + esc(o.fill || '#333') + '"'
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.rotate ? ' transform="rotate(' + o.rotate + ' ' + x.toFixed(1) + ' ' + y.toFixed(1) + ')"' : '')
      + '>' + esc(s) + '</text>';

    const pad = { l: 60, r: st.showLegend ? 118 : 30, t: 44, b: 54 };
    const x0 = pad.l, x1 = W - pad.r, y0 = H - pad.b, y1 = pad.t;
    let bx0 = Infinity, bx1 = -Infinity, by0 = Infinity, by1 = -Infinity;
    model.cells.forEach((c) => {
      bx0 = Math.min(bx0, c.x); bx1 = Math.max(bx1, c.x);
      by0 = Math.min(by0, c.y); by1 = Math.max(by1, c.y);
    });
    const padX = (bx1 - bx0) * 0.05 || 1, padY = (by1 - by0) * 0.05 || 1;
    bx0 -= padX; bx1 += padX; by0 -= padY; by1 += padY;
    const X = (v) => x0 + (v - bx0) / (bx1 - bx0) * (x1 - x0);
    const Y = (v) => y0 - (v - by0) / (by1 - by0) * (y0 - y1);

    const color = { G1: st.cG1, S: st.cS, G2M: st.cG2M };
    const W1 = Math.round(W), H1 = Math.round(H);
    let s = '<svg xmlns="http://www.w3.org/2000/svg" width="' + W1 + '" height="' + H1
      + '" viewBox="0 0 ' + W1 + ' ' + H1 + '">'
      + '<rect width="' + W1 + '" height="' + H1 + '" fill="#FFFFFF"></rect>'
      + '<rect x="' + x0 + '" y="' + y1 + '" width="' + (x1 - x0) + '" height="' + (y0 - y1)
      + '" fill="#fbfcfe" stroke="#e6e9f0"></rect>';

    /* G1 先画（淡一点），周期细胞压在上面 */
    PH.forEach((p) => {
      model.cells.forEach((c, i) => {
        if (phases[i] !== p) return;
        s += '<circle cx="' + X(c.x).toFixed(1) + '" cy="' + Y(c.y).toFixed(1) + '" r="'
          + (p === 'G1' ? st.pointR * 0.92 : st.pointR) + '" fill="' + color[p]
          + '" fill-opacity="' + (p === 'G1' ? st.opacity * 0.75 : st.opacity) + '"><title>'
          + esc((c.id || 'cell') + ' | ' + p + ' | ' + c.cluster) + '</title></circle>';
      });
    });

    /* 坐标轴 */
    s += '<line x1="' + x0 + '" y1="' + y0 + '" x2="' + x1 + '" y2="' + y0 + '" stroke="#9aa3b2" stroke-width="1.1"></line>'
      + '<line x1="' + x0 + '" y1="' + y0 + '" x2="' + x0 + '" y2="' + y1 + '" stroke="#9aa3b2" stroke-width="1.1"></line>';
    const tick = (lo, hi) => {
      const raw = (hi - lo) / 4;
      const mag = Math.pow(10, Math.floor(Math.log10(raw || 1)));
      const k = raw / mag;
      const stepv = (k >= 7.5 ? 10 : k >= 3.5 ? 5 : k >= 1.5 ? 2 : 1) * mag;
      const out = [];
      for (let v = Math.ceil(lo / stepv) * stepv; v <= hi + stepv / 2; v += stepv) out.push(Math.abs(v) < 1e-9 ? 0 : v);
      return out;
    };
    tick(bx0, bx1).forEach((v) => {
      s += '<line x1="' + X(v).toFixed(1) + '" y1="' + y0 + '" x2="' + X(v).toFixed(1) + '" y2="' + (y0 + 4)
        + '" stroke="#9aa3b2"></line>'
        + T(X(v), y0 + st.axisSize + 7, String(+v.toFixed(2)), { size: st.axisSize, fill: st.axisColor, anchor: 'middle', font: st.axisFont });
    });
    tick(by0, by1).forEach((v) => {
      s += '<line x1="' + (x0 - 4) + '" y1="' + Y(v).toFixed(1) + '" x2="' + x0 + '" y2="' + Y(v).toFixed(1)
        + '" stroke="#9aa3b2"></line>'
        + T(x0 - 7, Y(v) + st.axisSize * 0.35, String(+v.toFixed(2)), { size: st.axisSize, fill: st.axisColor, anchor: 'end', font: st.axisFont });
    });
    const lab = dim === 'tsne' ? ['tSNE_1', 'tSNE_2'] : ['UMAP_1', 'UMAP_2'];
    s += T((x0 + x1) / 2, H - 14, lab[0], { size: st.labelSize, fill: st.axisColor, anchor: 'middle', font: st.axisFont })
      + T(16, (y0 + y1) / 2, lab[1], { size: st.labelSize, fill: st.axisColor, anchor: 'middle', font: st.axisFont, rotate: -90 });

    /* 图例 */
    if (st.showLegend) {
      const cnt = { G1: 0, S: 0, G2M: 0 };
      phases.forEach((p) => { cnt[p] += 1; });
      let ly = y1 + (y0 - y1) * 0.34;
      s += T(x1 + 14, ly - 14, 'Phase', { size: st.legendSize + 0.5, weight: 600, fill: '#26303f', font: st.axisFont });
      PH.forEach((p) => {
        s += '<circle cx="' + (x1 + 17) + '" cy="' + (ly - 3.5) + '" r="3.4" fill="' + color[p] + '"></circle>'
          + T(x1 + 26, ly, p + '  (' + (cnt[p] / phases.length * 100).toFixed(0) + '%)',
            { size: st.legendSize, fill: '#4a5262', font: st.axisFont });
        ly += st.legendSize + 9;
      });
    }

    if (st.title) s += T((x0 + x1) / 2, 28, st.title, { size: st.titleSize, weight: 600, fill: st.titleColor, anchor: 'middle', font: st.font });
    return s + '</svg>';
  }

  /* ---------------- 数据入口 ---------------- */
  function tableCsv() {
    const rows = [['cell', 'sample', 'cluster', 'phase', 'x', 'y']];
    S.model.cells.forEach((c, i) => {
      rows.push([c.id, c.sample, c.cluster, S.phases[i], c.x.toFixed(3), c.y.toFixed(3)]);
    });
    return '\ufeff' + rows.map((r) => r.join(',')).join('\n');
  }

  async function ingest(file) {
    try {
      const name = file.name || '';
      let text;
      if (/\.(rds|rda|rdata)$/i.test(name)) {
        const fd = new FormData();
        fd.append('file', file);
        const res = await fetch('/api/rds/read', { method: 'POST', body: fd });
        const data = await res.json();
        if (!res.ok) {
          const d = data.detail || {};
          const msg = typeof d === 'string' ? d : (d.message || 'rds 读取失败');
          view.querySelector('#cc-msg').innerHTML = '<b>' + TK.esc(msg) + '</b>';
          ui.setPlot('<div class="tk-note" style="margin:20px;line-height:1.9"><b>' + TK.esc(msg)
            + '</b><br>Seurat 对象本机解不了，在 R 里导出宽表再上传：'
            + '<pre style="white-space:pre-wrap;font-size:12px;background:#f6f8fc;padding:8px;border-radius:6px">'
            + TK.esc('library(Seurat)\nobj <- readRDS("seurat.rds")\n'
              + 'write.csv(FetchData(obj, c("UMAP_1","UMAP_2","Phase")), "cells.csv")')
            + '</pre></div>');
          Tools.toast(msg, true);
          return;
        }
        text = data.rows.map((r) => r.join('\t')).join('\n');
      } else {
        const rows = await XLSXRead(file);
        text = rows.map((r) => r.join('\t')).join('\n');
      }
      setModel(SCEngine.parseCells(text), name);
      S.model.source = name;
      run();
    } catch (err) {
      Tools.toast('读取失败：' + err.message, true);
    }
  }

  function loadDemo() {
    try {
      setModel(SCEngine.parseCells(SCEngine.demoCells()), '示例（构造数据，UMAP 坐标）');
      run();
    } catch (err) {
      Tools.toast('示例数据出错：' + err.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#cc-run').addEventListener('click', run);
  view.querySelector('#cc-demo').addEventListener('click', loadDemo);
  view.querySelector('#cc-cur').addEventListener('click', () => {
    if (typeof SC === 'undefined' || !SC.model) { Tools.toast('单细胞页还没有载入数据', true); return; }
    setModel(SC.model, '单细胞页已载入的数据');
    run();
  });
  view.querySelector('#cc-csv').addEventListener('click', () => {
    if (!S.phases) { Tools.toast('还没有结果', true); return; }
    Tools.download(tableCsv(), 'cell_phase_' + Tools.stamp() + '.csv');
  });
  Tools.dropzone(view.querySelector('#cc-drop'), '.csv,.tsv,.txt,.xlsx,.rds,.rda', ingest);

  ui.bind(S, (path) => {
    if (path === 'params.dim') { if (S.model) run(); return; }
    paint();
  });

  ui.onExport(() => 'cell_phase_' + Tools.stamp());

  (async function init() {
    if (typeof SC !== 'undefined' && SC.model) {
      setModel(SC.model, '单细胞页已载入的数据');
      run();
    } else {
      loadDemo();
    }
  })();
};
