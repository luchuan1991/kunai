/* UMAP 细胞亚群比对（两个分组并排，共享坐标系与配色）
 *
 * 输入四列：UMAP_1 / UMAP_2 / 亚群 / 分组。分组超过两个时只取前两个（平台口径）。
 * 两个面板并排、共用同一坐标范围，各自只画本组的细胞——这样两组之间的细胞组成差异一眼能比。
 * 配色可以逐个亚群改（图形颜色），这是这张图的核心可控项。
 */
Pages.tool_umapcompare = function (view, it) {
  const LSKEY = 'kunai.umapcompare.params';
  const PAL = ['#8c1c13', '#d94f2b', '#3b6fb8', '#6a51a3', '#c2427a', '#7b2f8b',
    '#f2a1c0', '#c2185b', '#2f8f9d', '#c99a2e', '#5b8c3a', '#8c6d4f'];
  const S = {
    data: null, text: '', types: [], groups: [], colors: {},
    style: {
      width: 760, height: 560, pointR: 2.2, opacity: 0.88, panelGap: 18,
      title: '', titleFont: 'Arial', titleColor: '#1c2230', titleSize: 16,
      subtitle: '', subSize: 11,
      axisTitleX: '', axisTitleY: '', axisSize: 11, axisFont: 'Arial', axisColor: '#3a4252',
      groupNames: '', showCount: true,
      showLegend: true, legendTitle: 'celltype', legendSize: 9.5,
    },
  };
  const ui = TK.shell(view, {
    title: it.name,
    sub: 'UMAP / tSNE 结果按分组并排，共享坐标系与亚群配色',
  });

  /* ---------------- 上传数据 ---------------- */
  ui.pane('上传数据',
    '<div class="tk-sec"><b>粘贴降维结果</b></div>'
    + '<textarea class="tk-input tk-area" id="uc-text" spellcheck="false" wrap="off" style="height:150px" '
    + 'placeholder="UMAP_1&#9;UMAP_2&#9;DefineTypes&#9;Tissues&#10;-6.03&#9;3.17&#9;FGFR2+ fibroblasts&#9;N&#10;-0.83&#9;-11.38&#9;ICAM1- telocytes&#9;N"></textarea>'
    + '<div class="tk-drop" id="uc-drop" style="margin-top:6px">或拖入 / 点击选择文件（csv、txt、xlsx）</div>'
    + '<div class="tk-row"><button class="btn sm primary" id="uc-run">开始做图</button>'
    + '<button class="btn sm" id="uc-demo">示例数据</button>'
    + '<button class="btn sm" id="uc-cur">用已载入的单细胞数据</button>'
    + '<button class="btn sm" id="uc-csv">导出坐标表</button></div>'
    + '<div class="tk-hint" id="uc-msg">四列：第 1 列 UMAP_1 / tSNE_1，第 2 列 UMAP_2 / tSNE_2，'
    + '第 3 列亚群名，第 4 列分组名。分组多于两个时只画前两个；列名认不出就按这四列的顺序读。</div>');

  /* ---------------- 图形设置 ---------------- */
  let secSeq = 0;
  function sec(title, body, open) {
    const k = secSeq++;
    return '<details class="wsec"' + ((open != null ? open : k === 5) ? ' open' : '') + '><summary>'
      + TK.esc(title) + '</summary><div class="wsec-b">' + body + '</div></details>';
  }
  ui.pane('图形设置',
    sec('图表设置',
      TK.field({ key: 'style.pointR', label: '点大小', type: 'range', min: 1, max: 6, step: 0.2 }, S.style.pointR)
      + TK.field({ key: 'style.opacity', label: '点透明度', type: 'range', min: 0.3, max: 1, step: 0.05 }, S.style.opacity)
      + TK.field({ key: 'style.panelGap', label: '面板间距', type: 'range', min: 0, max: 60, step: 2 }, S.style.panelGap))
    + sec('标题设置',
      TK.field({ key: 'style.title', label: '标题', type: 'text', ph: '留空则不画标题' }, S.style.title)
      + TK.field({ key: 'style.titleFont', label: '字体选择', type: 'select',
        options: [{ v: 'Arial', t: 'Arial' }, { v: 'Times', t: 'Times / 宋体' }, { v: 'Consolas', t: 'Consolas' }] }, S.style.titleFont)
      + TK.field({ key: 'style.titleColor', label: '字体颜色', type: 'color' }, S.style.titleColor)
      + TK.field({ key: 'style.titleSize', label: '字号选择', type: 'range', min: 8, max: 26, step: 1 }, S.style.titleSize))
    + sec('副标题设置',
      TK.field({ key: 'style.subtitle', label: '副标题', type: 'text', ph: '如 Cell types in adjacent tissues' }, S.style.subtitle)
      + TK.field({ key: 'style.subSize', label: '副标题字号', type: 'range', min: 7, max: 18, step: 1 }, S.style.subSize))
    + sec('坐标轴设置',
      TK.field({ key: 'style.axisTitleX', label: '横轴标题', type: 'text', ph: '留空用表里的列名' }, S.style.axisTitleX)
      + TK.field({ key: 'style.axisTitleY', label: '纵轴标题', type: 'text', ph: '留空用表里的列名' }, S.style.axisTitleY)
      + TK.field({ key: 'style.axisSize', label: '坐标字号', type: 'range', min: 7, max: 16, step: 1 }, S.style.axisSize)
      + TK.field({ key: 'style.axisColor', label: '字体颜色', type: 'color' }, S.style.axisColor))
    + sec('标签设置',
      TK.field({ key: 'style.groupNames', label: '分组显示名', type: 'text', ph: 'N=Normal,T=Tumor',
        tip: '把数据里的分组代号换成图上要显示的名字，写成「代号=显示名」，多组用逗号分隔。留空就原样显示。' }, S.style.groupNames)
      + TK.field({ key: 'style.showCount', label: '标题带细胞数', type: 'switch',
        tip: '在面板标题后面加「n=细胞数」。两组细胞数差很多时，这一条能避免读者把密度差异当成组成差异。' }, S.style.showCount))
    + sec('图例设置',
      TK.field({ key: 'style.showLegend', label: '显示图例', type: 'switch' }, S.style.showLegend)
      + TK.field({ key: 'style.legendTitle', label: '图例标题', type: 'text', ph: 'celltype' }, S.style.legendTitle)
      + TK.field({ key: 'style.legendSize', label: '图例字号', type: 'range', min: 7, max: 14, step: 0.5 }, S.style.legendSize))
    + sec('图形颜色', '<div id="uc-colors"><div class="tk-hint">载入数据后，这里会按亚群列出颜色。</div></div>')
    + sec('图形大小',
      TK.field({ key: 'style.width', label: '宽', type: 'number', num: true, step: 20, min: 520 }, S.style.width)
      + TK.field({ key: 'style.height', label: '高', type: 'number', num: true, step: 20, min: 340 }, S.style.height))
    + '<div class="tk-row" style="justify-content:flex-end">'
    + '<button class="btn sm" id="uc-reset">参数复原</button>'
    + '<button class="btn sm primary" id="uc-save">参数保存</button></div>'
    + '<div class="tk-hint">参数保存会记住配色与样式（含每个亚群的颜色），下次打开自动套用。</div>');

  /* ---------------- 说明 ---------------- */
  ui.pane('说明',
    '<div class="tk-doc">'
    + '<p><b>这张图在说什么</b>：同一套降维坐标下，把两个分组各画一个面板。'
    + '两面板共用坐标范围、共用亚群配色，所以「某个亚群在 Tumor 里变多/变少、甚至消失」可以直接看出来。</p>'
    + '<p><b>不做什么</b>：本页不做降维。坐标必须是你在 Seurat / Scanpy 里算好的结果——'
    + '在这里重算一遍没有任何意义，还会和你论文里的图对不上。</p>'
    + '<p><b>分组只取前两个</b>：平台口径是三组以上只分析前两组。'
    + '真要三组对比，做两次图，或在 Seurat 里按分组分面。</p>'
    + '<p><b>配色可逐群改</b>：图形颜色里每个亚群一个色板，保存参数后会记住。'
    + '同一篇文章里的多张 UMAP 建议沿用同一套配色，读者不用每次重新对图例。</p>'
    + '<p><b>别过度解读</b>：两组的细胞数常常差很多（本例 N 5118 / T 2333），'
    + '面板看起来「密」不等于该亚群比例高。要比较组成，用「亚群比例比较」卡片算比例与检验。</p>'
    + '</div>');

  /* ---------------- 解析 ---------------- */
  function parse4(rows) {
    const clean = (rows || []).filter((r) => r && r.some((v) => String(v == null ? '' : v).trim() !== ''));
    if (clean.length < 3) throw new Error('数据太少：至少要表头 + 2 行细胞');
    const head = clean[0].map((v) => String(v == null ? '' : v).trim());
    const norm = head.map((h) => h.toLowerCase().replace(/[\s_\-.]/g, ''));
    const find = (list) => {
      for (const k of list) {
        const i = norm.indexOf(k);
        if (i >= 0) return i;
      }
      return -1;
    };
    let ix = find(['umap1', 'tsne1', 'x']), iy = find(['umap2', 'tsne2', 'y']);
    let it = find(['definetypes', 'celltype', 'celltypename', 'cluster', '亚群', '细胞类型']);
    let ig = find(['tissues', 'tissue', 'group', 'sample', '分组', '组别']);
    let body = clean.slice(1);
    if (ix < 0 || iy < 0 || it < 0 || ig < 0) {
      const numeric = isFinite(parseFloat(String(clean[0][0]))) && isFinite(parseFloat(String(clean[0][1])));
      if (!numeric) {
        throw new Error('认不出列：需要四列「UMAP_1 / UMAP_2 / 亚群 / 分组」。现在读到的是「'
          + head.slice(0, 6).join('、') + '」');
      }
      ix = 0; iy = 1; it = 2; ig = 3; body = clean;
    }
    const types = [], groups = [], x = [], y = [], t = [], g = [];
    body.forEach((r) => {
      const a = parseFloat(String(r[ix] == null ? '' : r[ix])), b = parseFloat(String(r[iy] == null ? '' : r[iy]));
      const tt = String(r[it] == null ? '' : r[it]).trim();
      const gg = String(r[ig] == null ? '' : r[ig]).trim();
      if (!isFinite(a) || !isFinite(b) || !tt || !gg) return;
      if (types.indexOf(tt) < 0) types.push(tt);
      if (groups.indexOf(gg) < 0) groups.push(gg);
      x.push(a); y.push(b); t.push(types.indexOf(tt)); g.push(groups.indexOf(gg));
    });
    if (!x.length) throw new Error('一行有效细胞都没读到：检查坐标列是不是数字');
    const used = groups.slice(0, 2);
    const keep = [];
    for (let i = 0; i < x.length; i++) if (g[i] < 2) keep.push(i);
    return {
      types, groups: used, allGroups: groups,
      x: keep.map((i) => x[i]), y: keep.map((i) => y[i]),
      t: keep.map((i) => t[i]), g: keep.map((i) => g[i]),
      dropped: groups.length - used.length,
      xlab: head[ix] || 'UMAP_1', ylab: head[iy] || 'UMAP_2',
    };
  }

  function colorOf(i) {
    const key = 'c' + i;
    return S.colors[key] || PAL[i % PAL.length];
  }

  function renderColorPickers() {
    const host = view.querySelector('#uc-colors');
    if (!host) return;
    if (!S.types.length) { host.innerHTML = '<div class="tk-hint">载入数据后，这里会按亚群列出颜色。</div>'; return; }
    host.innerHTML = S.types.map((t, i) => '<div class="tk-field"><span><label for="uc-c' + i + '">'
      + TK.esc(t) + '</label></span><input id="uc-c' + i + '" class="tk-color" type="color" data-bind="colors.c'
      + i + '" value="' + colorOf(i) + '"></div>').join('');
  }

  function syncColorInputs() {
    S.types.forEach((t, i) => {
      const el = view.querySelector('#uc-c' + i);
      if (el) el.value = colorOf(i);
    });
  }

  /* ---------------- 出图 ---------------- */
  function fig(d, st) {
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

    /* 分组显示名 */
    const rename = {};
    String(st.groupNames || '').split(/[,，;；]/).forEach((kv) => {
      const m = /^\s*([^=＝:：]+)[=＝:：]\s*(.+?)\s*$/.exec(kv);
      if (m) rename[m[1].trim()] = m[2].trim();
    });
    const gName = (i) => rename[d.groups[i]] || d.groups[i];

    const legendW = st.showLegend
      ? Math.min(W * 0.34, Math.max(110, Math.max.apply(null, d.types.map((t) => t.length * st.legendSize * 0.56)) + 26))
      : 12;
    const padT = (st.title ? 44 : 26) + (st.subtitle ? st.subSize + 10 : 0);
    const pad = { l: 64, r: legendW, t: padT, b: 54 };
    const x0 = pad.l, x1 = W - pad.r, y0 = H - pad.b, y1 = pad.t;
    const gap = st.panelGap;
    const nPanel = Math.max(1, Math.min(2, d.groups.length));
    const pw = (x1 - x0 - gap * (nPanel - 1)) / nPanel;

    let bx0 = Infinity, bx1 = -Infinity, by0 = Infinity, by1 = -Infinity;
    for (let i = 0; i < d.x.length; i++) {
      bx0 = Math.min(bx0, d.x[i]); bx1 = Math.max(bx1, d.x[i]);
      by0 = Math.min(by0, d.y[i]); by1 = Math.max(by1, d.y[i]);
    }
    const padX = (bx1 - bx0) * 0.04 || 1, padY = (by1 - by0) * 0.04 || 1;
    bx0 -= padX; bx1 += padX; by0 -= padY; by1 += padY;
    const X = (v, px) => px + (v - bx0) / (bx1 - bx0) * pw;
    const Y = (v) => y0 - (v - by0) / (by1 - by0) * (y0 - y1);

    let s = '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '"><rect width="' + W + '" height="' + H + '" fill="#FFFFFF"></rect>';

    const counts = [0, 0];
    d.g.forEach((gi) => { counts[gi] += 1; });

    for (let k = 0; k < nPanel; k++) {
      const px0 = x0 + k * (pw + gap);
      s += '<rect x="' + px0 + '" y="' + y1 + '" width="' + pw + '" height="' + (y0 - y1)
        + '" fill="#fbfcfe" stroke="#e6e9f0"></rect>';
      /* 面板标题 */
      s += T(px0 + pw / 2, y1 - 9, gName(k) + (st.showCount ? '（n=' + counts[k] + '）' : ''),
        { size: st.subSize + 1, weight: 600, fill: st.titleColor, anchor: 'middle', font: st.titleFont });
      /* 点 */
      for (let i = 0; i < d.x.length; i++) {
        if (d.g[i] !== k) continue;
        s += '<circle cx="' + X(d.x[i], px0).toFixed(1) + '" cy="' + Y(d.y[i]).toFixed(1)
          + '" r="' + st.pointR + '" fill="' + colorOf(d.t[i]) + '" fill-opacity="' + st.opacity
          + '"><title>' + esc(d.types[d.t[i]] + ' · ' + gName(k)) + '</title></circle>';
      }
      /* 轴：只在左图给 y 刻度，两图都给 x 刻度 */
      const tk = (lo, hi) => {
        const raw = (hi - lo) / 4;
        const mag = Math.pow(10, Math.floor(Math.log10(raw || 1)));
        const kk = raw / mag;
        const stepv = (kk >= 7.5 ? 10 : kk >= 3.5 ? 5 : kk >= 1.5 ? 2 : 1) * mag;
        const out = [];
        for (let v = Math.ceil(lo / stepv) * stepv; v <= hi + stepv / 2; v += stepv) out.push(Math.abs(v) < 1e-9 ? 0 : v);
        return out;
      };
      tk(bx0, bx1).forEach((v) => {
        const xx = X(v, px0);
        if (xx < px0 - 0.5 || xx > px0 + pw + 0.5) return;
        s += '<line x1="' + xx.toFixed(1) + '" y1="' + y0 + '" x2="' + xx.toFixed(1) + '" y2="' + (y0 + 4)
          + '" stroke="#9aa3b2"></line>'
          + T(xx, y0 + st.axisSize + 7, String(+v.toFixed(1)), { size: st.axisSize, fill: st.axisColor, anchor: 'middle', font: st.axisFont });
      });
      if (k === 0) {
        tk(by0, by1).forEach((v) => {
          s += '<line x1="' + (px0 - 4) + '" y1="' + Y(v).toFixed(1) + '" x2="' + px0 + '" y2="' + Y(v).toFixed(1)
            + '" stroke="#9aa3b2"></line>'
            + T(px0 - 7, Y(v) + st.axisSize * 0.35, String(+v.toFixed(1)), { size: st.axisSize, fill: st.axisColor, anchor: 'end', font: st.axisFont });
        });
        s += T(16, (y0 + y1) / 2, st.axisTitleY || d.ylab, {
          size: st.axisSize + 1, fill: st.axisColor, anchor: 'middle', font: st.axisFont, rotate: -90,
        });
      }
      s += '<line x1="' + px0 + '" y1="' + y0 + '" x2="' + (px0 + pw) + '" y2="' + y0 + '" stroke="#9aa3b2" stroke-width="1"></line>'
        + '<line x1="' + px0 + '" y1="' + y0 + '" x2="' + px0 + '" y2="' + y1 + '" stroke="#9aa3b2" stroke-width="1"></line>';
    }
    s += T((x0 + x1) / 2, H - 12, st.axisTitleX || d.xlab,
      { size: st.axisSize + 1, fill: st.axisColor, anchor: 'middle', font: st.axisFont });

    /* 图例 */
    if (st.showLegend) {
      const lx = x1 + 14;
      let ly = y1 + 16;
      s += T(lx, ly - 12, st.legendTitle || 'celltype', { size: st.legendSize + 1, weight: 600, fill: '#26303f', font: st.axisFont });
      const tip = [];
      d.types.forEach((t, i) => {
        const n = d.t.filter((x) => x === i).length;
        tip.push(t + ' ' + n);
        s += '<circle cx="' + (lx + 3.6) + '" cy="' + (ly - 3.6) + '" r="3.6" fill="' + colorOf(i) + '"></circle>'
          + T(lx + 12, ly, t.length > 26 ? t.slice(0, 25) + '…' : t,
            { size: st.legendSize, fill: '#4a5262', font: st.axisFont });
        ly += st.legendSize + 9;
      });
    }

    if (st.title) s += T(W / 2, 24, st.title, { size: st.titleSize, weight: 600, fill: st.titleColor, anchor: 'middle', font: st.titleFont });
    if (st.subtitle) s += T(W / 2, (st.title ? 24 : 18) + st.subSize + 6, st.subtitle,
      { size: st.subSize, fill: '#6b7484', anchor: 'middle', font: st.titleFont });
    return s + '</svg>';
  }

  /* ---------------- 运行 ---------------- */
  function run() {
    let d = S.data;
    const rows = S.text && S.text.trim() ? Tools.parseCsv(S.text) : null;
    if (rows) {
      try {
        d = parse4(rows);
        S.data = d;
      } catch (err) {
        ui.setStatus('');
        ui.setChips('');
        ui.setPlot('<div class="tk-note" style="margin:20px">读不出来：' + TK.esc(err.message) + '</div>');
        Tools.toast(err.message, true);
        return;
      }
    }
    if (!d) { Tools.toast('先粘贴数据，或点「示例数据」', true); return; }
    S.types = d.types;
    renderColorPickers();
    try {
      ui.setPlot(fig(d, S.style));
      const c = [0, 0];
      d.g.forEach((gi) => { c[gi] += 1; });
      ui.setChips('<span class="chip ok">细胞 <b>' + d.x.length + '</b></span>'
        + '<span class="chip">亚群 <b>' + d.types.length + '</b></span>'
        + '<span class="chip">' + TK.esc(d.groups[0]) + ' <b>' + c[0] + '</b></span>'
        + '<span class="chip">' + TK.esc(d.groups[1] || '—') + ' <b>' + c[1] + '</b></span>'
        + (d.dropped ? '<span class="chip warn">忽略 ' + d.dropped + ' 个分组</span>' : ''));
      ui.setStatus('两个面板共用同一坐标范围与同一套亚群配色；坐标来自 ' + d.xlab + ' / ' + d.ylab
        + (d.dropped ? '；分组多于两个，只画前两个' : ''));
    } catch (err) {
      console.error(err);
      ui.setPlot('<div class="tk-note" style="margin:20px">画不出来：' + TK.esc(err.message) + '</div>');
      Tools.toast(err.message, true);
    }
  }

  function repaint() {
    if (!S.data) return;
    ui.setPlot(fig(S.data, S.style));
  }

  /* ---------------- 数据入口 ---------------- */
  async function loadDemo() {
    try {
      const d = await (await fetch('/static/tools/umapcompare/demo_data.json')).json();
      const lines = [['UMAP_1', 'UMAP_2', 'DefineTypes', 'Tissues'].join('\t')];
      for (let i = 0; i < d.x.length; i++) {
        lines.push(d.x[i] + '\t' + d.y[i] + '\t' + d.types[d.t[i]] + '\t' + d.groups[d.g[i]]);
      }
      S.text = lines.join('\n');
      const ta = view.querySelector('#uc-text');
      if (ta) ta.value = S.text;
      S.data = null;
      run();
      Tools.toast('示例：' + d.x.length + ' 细胞 / ' + d.types.length + ' 亚群 / ' + d.groups.length + ' 分组（真实数据）');
    } catch (err) {
      Tools.toast('示例数据取不到：' + err.message, true);
    }
  }

  async function ingest(file) {
    try {
      const rows = await XLSXRead(file);
      if (!rows || !rows.length) throw new Error('文件是空的');
      S.text = rows.map((r) => r.join('\t')).join('\n');
      const ta = view.querySelector('#uc-text');
      if (ta) ta.value = S.text;
      S.data = null;
      run();
    } catch (err) {
      Tools.toast('读取失败：' + err.message, true);
    }
  }

  /* ---------------- 交互 ---------------- */
  view.querySelector('#uc-run').addEventListener('click', () => {
    S.text = view.querySelector('#uc-text').value;
    run();
  });
  view.querySelector('#uc-demo').addEventListener('click', loadDemo);
  view.querySelector('#uc-cur').addEventListener('click', () => {
    if (typeof SC === 'undefined' || !SC.model) { Tools.toast('单细胞页还没有载入数据', true); return; }
    const m = SC.model;
    const lines = [['UMAP_1', 'UMAP_2', '细胞亚群', '分组'].join('\t')];
    m.cells.forEach((c) => lines.push([c.x, c.y, c.cluster, c.group].join('\t')));
    S.text = lines.join('\n');
    const ta = view.querySelector('#uc-text');
    if (ta) ta.value = S.text;
    S.data = null;
    run();
  });
  view.querySelector('#uc-csv').addEventListener('click', () => {
    if (!S.data) { Tools.toast('还没有结果', true); return; }
    const d = S.data;
    const rows = [['UMAP_1', 'UMAP_2', '亚群', '分组']];
    for (let i = 0; i < d.x.length; i++) rows.push([d.x[i], d.y[i], d.types[d.t[i]], d.groups[d.g[i]]]);
    Tools.download('\ufeff' + rows.map((r) => r.join(',')).join('\n'), 'umap_compare_' + Tools.stamp() + '.csv');
  });
  Tools.dropzone(view.querySelector('#uc-drop'), '.csv,.tsv,.txt,.xlsx', ingest);

  function saveParams() {
    try {
      localStorage.setItem(LSKEY, JSON.stringify({ style: S.style, colors: S.colors }));
      Tools.toast('参数已保存（含每个亚群的颜色）');
    } catch (e) { Tools.toast('保存失败：' + e.message, true); }
  }
  view.querySelector('#uc-save').addEventListener('click', saveParams);
  view.querySelector('#uc-reset').addEventListener('click', () => {
    S.style = Object.assign({}, S.style, {
      pointR: 2.2, opacity: 0.88, panelGap: 18, title: '', titleColor: '#1c2230', titleSize: 16,
      subtitle: '', subSize: 11, axisTitleX: '', axisTitleY: '', axisSize: 11, axisColor: '#3a4252',
      groupNames: '', showCount: true, showLegend: true, legendTitle: 'celltype', legendSize: 9.5,
      width: 760, height: 560,
    });
    S.colors = {};
    try { localStorage.removeItem(LSKEY); } catch (e) { /* 忽略 */ }
    view.querySelectorAll('[data-bind]').forEach((el) => {
      const v = TK.getPath(S, el.dataset.bind);
      if (el.type === 'checkbox') el.checked = !!v;
      else if (v != null) el.value = v;
    });
    syncColorInputs();
    repaint();
    Tools.toast('已复原默认参数');
  });

  ui.bind(S, (path) => repaint());

  ui.onExport(() => 'umap_compare_' + Tools.stamp());

  (async function init() {
    try {
      const saved = JSON.parse(localStorage.getItem(LSKEY) || 'null');
      if (saved) {
        if (saved.style) S.style = Object.assign(S.style, saved.style);
        if (saved.colors) S.colors = saved.colors;
        view.querySelectorAll('[data-bind]').forEach((el) => {
          const v = TK.getPath(S, el.dataset.bind);
          if (el.type === 'checkbox') el.checked = !!v;
          else if (v != null) el.value = v;
        });
      }
    } catch (e) { /* localStorage 不可用就跳过 */ }
    await loadDemo();
  })();
};
