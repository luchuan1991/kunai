/* 组学分析（蛋白组 / 代谢组 / 基因组 / 机器学习）：图库 → 工作台
 *
 * 四块共用一个「特征 × 样本矩阵」输入，靠数据类型（domain）区分阈值含义：
 * 蛋白/代谢是 log2 强度差，甲基化是 Δβ（0–1 的比例差）。
 * 载入数据时选错类型会给出明确提示，而不是算出看起来正常的错结果。
 */
'use strict';

const OM = {
  model: null,
  domain: 'prot',     // prot | meta | genome
  raw: '',
  src: '',
  cat: 'all',
  kw: '',
  busy: false,
  cache: {},
};

function omItem(id) { return OM_ITEMS.find((x) => x.id === id); }
function omCatsOf(id) { return OM_ITEMS.filter((x) => x.cat === id); }
function omReady() { return OM_ITEMS.filter((x) => x.status === 'ready').length; }
const OM_DOMAIN_CN = { prot: '蛋白组（log2 强度）', meta: '代谢组（log2 峰面积）', genome: '甲基化 β（0–1）' };

function omDownload(name, text, mime) {
  const blob = new Blob([text], { type: mime || 'text/plain;charset=utf-8' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = name;
  document.body.appendChild(a);
  a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1500);
}

function omSvgToPng(svg, name, scale) {
  const k = scale || 3;
  const m = /viewBox="([0-9.]+) ([0-9.]+) ([0-9.]+) ([0-9.]+)"/.exec(svg);
  const w = m ? +m[3] : 680, h = m ? +m[4] : 520;
  const url = URL.createObjectURL(new Blob([svg], { type: 'image/svg+xml;charset=utf-8' }));
  const img = new Image();
  img.onload = () => {
    const cv = document.createElement('canvas');
    cv.width = Math.round(w * k);
    cv.height = Math.round(h * k);
    const ctx = cv.getContext('2d');
    ctx.fillStyle = '#fff';
    ctx.fillRect(0, 0, cv.width, cv.height);
    ctx.drawImage(img, 0, 0, cv.width, cv.height);
    URL.revokeObjectURL(url);
    cv.toBlob((b) => {
      if (!b) { toast('PNG 导出失败，请改用 SVG', true); return; }
      const a = document.createElement('a');
      a.href = URL.createObjectURL(b);
      a.download = name;
      document.body.appendChild(a);
      a.click();
      setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1500);
    }, 'image/png');
  };
  img.onerror = () => { URL.revokeObjectURL(url); toast('PNG 导出失败，请改用 SVG', true); };
  img.src = url;
}

function omTableCsv(t) {
  const body = t.rows.map((r) => t.columns.map((c) => {
    const v = r[c];
    return typeof v === 'string' && /[",\n]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v;
  }).join(','));
  return '\ufeff' + [t.columns.join(',')].concat(body).join('\n');
}

function omTableHtml(t, maxRows) {
  const lim = maxRows || 150;
  return '<div class="tbl tbtbl"><table><thead><tr>'
    + t.columns.map((c) => '<th>' + esc(c) + '</th>').join('')
    + '</tr></thead><tbody>'
    + t.rows.slice(0, lim).map((r) => '<tr>' + t.columns.map((c) => '<td>'
      + esc(typeof r[c] === 'number' ? fmtNum(r[c]) : r[c]) + '</td>').join('') + '</tr>').join('')
    + '</tbody></table></div>'
    + (t.rows.length > lim ? '<div class="hint">仅显示前 ' + lim + ' 行，完整数据请下载 CSV。</div>' : '');
}

/* ============================ 缩略图 ============================ */
function omThumb(kind) {
  const C = ['#4C72B0', '#DD8452', '#55A868', '#C44E52', '#8172B3', '#937860'];
  const wrap = (inner) => '<svg viewBox="0 0 160 100" class="thumb" role="img">'
    + '<rect width="160" height="100" rx="6" fill="#fff"></rect>' + inner + '</svg>';
  if (kind === 'volcano') {
    let s = '<line x1="16" y1="86" x2="146" y2="86" stroke="#c9d0dd"></line>'
      + '<line x1="16" y1="86" x2="16" y2="12" stroke="#c9d0dd"></line>';
    for (let i = 0; i < 48; i++) {
      const x = 20 + ((i * 31) % 120);
      const y = 80 - Math.pow(Math.abs(x - 80) / 60, 1.8) * 56 - (i % 4) * 2;
      const sig = Math.abs(x - 80) > 30;
      s += '<circle cx="' + x + '" cy="' + Math.max(y, 16) + '" r="1.8" fill="'
        + (sig ? (x > 80 ? '#C44E52' : '#4C72B0') : '#C9CFDA') + '"></circle>';
    }
    return wrap(s);
  }
  if (kind === 'network') {
    let s = '';
    const pts = [[60, 44], [86, 34], [104, 56], [74, 66], [46, 62], [118, 40], [98, 76]];
    pts.forEach((p, i) => {
      if (i) s += '<line x1="60" y1="44" x2="' + p[0] + '" y2="' + p[1] + '" stroke="#9fb0c9" stroke-opacity=".5"></line>';
    });
    pts.forEach((p, i) => {
      s += '<circle cx="' + p[0] + '" cy="' + p[1] + '" r="' + (4 + (i % 3) * 2) + '" fill="' + C[i % 6] + '" fill-opacity=".8"></circle>';
    });
    return wrap(s);
  }
  if (kind === 'pipeline') {
    let s = '';
    [0, 1, 2, 3].forEach((i) => {
      s += '<rect x="' + (12 + i * 36) + '" y="34" width="30" height="32" rx="4" fill="' + C[i] + '" fill-opacity="0.25" stroke="' + C[i] + '"></rect>';
      if (i < 3) s += '<path d="M' + (44 + i * 36) + ',50 L' + (46 + i * 36) + ',50" stroke="#9aa4b5"></path>';
    });
    return wrap(s);
  }
  return figThumb(kind, 29);
}

/* ============================ 图库页 ============================ */
Pages.om = function (view) {
  setTitle('蛋白·代谢·基因组', '<a href="#/">概览</a> / <a href="#/figures/omics">数据作图</a> / 蛋白·代谢·基因组', 'spectra');
  view.onclick = null;
  const items = OM_ITEMS;

  view.innerHTML = ''
    + '<div class="figbar"><div class="figbar-l">'
    + '  <input class="search" id="om-search" placeholder="搜分析名，如 火山 / PLS-DA / 甲基化 / PPI…" value="' + esc(OM.kw) + '">'
    + '</div><div class="row" style="gap:6px">'
    + '  <span class="chip ok">可计算 ' + omReady() + '</span>'
    + '  <span class="chip">' + (OM.model ? (OM.model.nF + ' 特征 / ' + OM.model.nS + ' 样本 · ' + (OM_DOMAIN_CN[OM.domain] || '').split('（')[0]) : '未载入数据') + '</span>'
    + '</div></div>'
    + '<div class="figwrap"><aside class="figcats" id="om-cats"></aside><div class="figmain" id="om-main"></div></div>';

  $('#om-cats').innerHTML = [{ id: 'all', cn: '全部分析' }].concat(OM_CATS)
    .map((c) => '<button class="figcat' + (OM.cat === c.id ? ' on' : '') + '" data-cat="' + c.id + '">'
      + '<b>' + esc(c.cn) + '</b><i>' + (omCatsOf(c.id).length || items.length) + '</i></button>').join('')
    + '<div class="figtip"><b>一个矩阵，四种读法</b>'
    + '<p>蛋白强度、代谢物峰面积、甲基化 β 都按「特征 × 样本」上传，进页面先选数据类型。</p>'
    + '<p>选错类型不会报错但阈值含义会错，所以载入时会提示。</p>'
    + '<p>染色体密度使用位点坐标表。'
    + 'KSEA 已接入本地底物库（PSP + NetworKIN），可直接出图。</p></div>';

  /* 卡片：点进去就是工具页（页面内渲染，不再跳独立 html）。
   * 带 tool 的卡片右上角标「出图工具」，其余照旧进矩阵工作台。 */
  const card = (it) => {
    const ready = it.status === 'ready';
    const isTool = !!it.tool;
    let badge = '';
    if (isTool) badge = '<span class="figbadge edit">出图工具</span>';
    else if (!ready) badge = '<span class="figbadge off">需后端</span>';
    const foot = isTool
      ? '<span class="chip run">进工具</span><span class="sub" style="font-size:10.5px">'
        + (it.hint || '') + '</span>'
      : '<span class="chip ' + (ready ? 'ok' : 'warn') + '">' + (ready ? '可计算' : '需后端') + '</span>'
        + '<span class="sub" style="font-size:10.5px">'
        + (it.analysis ? '位点表' : it.noData ? '无需数据' : it.id === 'prot-ppi' ? '互作表' : '矩阵') + '</span>';
    return '<div class="figcard' + (ready ? '' : ' off') + '" data-open="' + esc(it.id) + '">'
      + '<div class="figthumb">' + omThumb(it.thumb) + badge + '</div>'
      + '<div class="figmeta"><b>' + esc(it.name) + '</b><span class="en">' + esc(it.en) + '</span></div>'
      + '<div class="figdesc">' + esc(it.desc) + '</div>'
      + '<div class="figfoot">' + foot + '</div></div>';
  };

  const paint = () => {
    const kw = OM.kw.trim().toLowerCase();
    const list = items.filter((it) => {
      if (OM.cat !== 'all' && it.cat !== OM.cat) return false;
      if (!kw) return true;
      return (it.name + it.en + it.desc + (it.note || '')).toLowerCase().includes(kw);
    });
    if (!list.length) {
      $('#om-main').innerHTML = '<div class="empty">没有匹配的分析。</div>';
      return;
    }
    const byCat = {};
    list.forEach((it) => { (byCat[it.cat] = byCat[it.cat] || []).push(it); });
    const order = OM.cat === 'all' ? OM_CATS.map((c) => c.id) : [OM.cat];
    $('#om-main').innerHTML = order.filter((k) => byCat[k]).map((k) => {
      const meta = OM_CATS.find((c) => c.id === k) || { cn: k, desc: '' };
      return '<section class="figsec"><div class="figsec-h"><b>' + esc(meta.cn) + '</b>'
        + '<span class="sub">' + esc(meta.desc || '') + '</span><i>' + byCat[k].length + '</i></div>'
        + '<div class="figgrid">' + byCat[k].map(card).join('') + '</div></section>';
    }).join('');
  };

  paint();
  $('#om-search').addEventListener('input', (e) => { OM.kw = e.target.value; paint(); });
  $('#om-cats').addEventListener('click', (e) => {
    const b = e.target.closest('[data-cat]');
    if (!b) return;
    OM.cat = b.dataset.cat;
    $$('.figcat').forEach((x) => x.classList.toggle('on', x === b));
    paint();
  });
  view.onclick = (e) => {
    const c = e.target.closest('[data-open]');
    if (c) location.hash = '#/om/' + encodeURIComponent(c.dataset.open);
  };
};

/* ============================ 工作台 ============================ */
Pages.omItem = function (view, id) {
  const it = omItem(id);
  if (it?.analysis) return openOmicsAnalysis(it);
  if (it?.chart) {
    location.replace(figLink({ id: it.chart }, parseHash().query.get('demo') === '1'));
    return;
  }
  // 有 tool 的条目直接渲染工具页（同一页面内，左图右面板），不再走矩阵工作台
  if (window.OpenToolPage && OpenToolPage(view, it, function () { Pages.omItem(view, id); })) return;
  if (it && it.tool && Pages['tool_' + it.tool]) {
    setTitle(it.name, '<a href="#/">概览</a> / <a href="#/figures/omics">数据作图</a> / '
      + '<a href="#/om">蛋白·代谢·基因组</a> / ' + esc(it.name), 'spectra');
    Pages['tool_' + it.tool](view, it);
    return;
  }
  if (!it) {
    view.innerHTML = '<div class="empty">没有这个分析：' + esc(id) + '</div>';
    return;
  }
  setTitle(it.name, '<a href="#/">概览</a> / <a href="#/figures/omics">数据作图</a> / <a href="#/om">蛋白·代谢·基因组</a> / ' + esc(it.name), 'spectra');
  view.onclick = null;
  if (it.omics && it.omics !== 'none') OM.domain = OM.model ? OM.domain : it.omics;

  if (it.status !== 'ready') {
    view.innerHTML = '<div class="card"><div class="row spread"><h2 style="margin:0">' + esc(it.name) + '</h2>'
      + '<a class="btn sm" href="#/om">← 返回</a></div>'
      + '<div class="note warn" style="margin-top:12px"><b>这项分析需要外部库或专门算法，前端暂不接入</b>'
      + '<div class="sub" style="margin-top:6px">' + esc(it.desc) + '</div></div>'
      + '<div class="kv" style="margin-top:12px">'
      + '<div class="k">需要什么</div><div>' + esc(it.need) + '</div>'
      + '<div class="k">为什么不在前端算</div><div>' + esc(it.why) + '</div>'
      + '<div class="k">现在可以</div><div>' + esc(it.alt) + '</div></div>'
      + '<div class="hint">宁可标「需后端」，也不放一个点进去必然报错的入口。</div></div>';
    return;
  }

  view.innerHTML = ''
    + '<div class="figwork">'
    + '  <div class="figcfg">'
    + '    <div class="card tight"><div class="row spread"><b>① 数据</b>'
    + '      <a class="btn sm ghost" href="#/om">换一项</a></div><div id="om-data"></div></div>'
    + '    <div class="card tight"><b>② 参数</b>'
    + '      <div class="hint" style="margin:6px 0 10px">只问影响结论的那几个；其余按惯例预置</div>'
    + '      <div id="om-fields"></div>'
    + '      <div class="row" style="margin-top:12px"><button class="btn primary" id="om-run">生成结果</button>'
    + '      <button class="btn sm ghost" id="om-reset">重置参数</button></div></div>'
    + '    <div class="card tight"><b>方法学口径</b>'
    + '      <div class="sub" style="margin-top:6px">' + esc(it.note || '') + '</div>'
    + '      <div class="hint" style="margin-top:8px">需要什么：' + esc(it.need) + '</div></div>'
    + '  </div>'
    + '  <div class="figout" id="om-out"></div>'
    + '</div>';

  const out = $('#om-out');
  const paintOut = (html) => { out.innerHTML = html; };

  /* ---------- 数据卡 ---------- */
  if (it.noData) {
    $('#om-data').innerHTML = '<div class="tbdrop"><div class="sub">'
      + (it && it.id === 'ml-flow'
        ? '这项不需要上传数据：右侧已直接打开机器学习工具，数据在工具里选。'
        : '这项是流程对照图，不需要数据。') + '</div>'
      + (it && it.id === 'ml-flow'
        ? '<div class="hint" style="margin-top:6px">工具内选 CSV → 定结局与特征 → 训练 → 看结果图。</div>'
        : '<div class="hint" style="margin-top:6px">建模执行请去 <a href="#/ml">机器学习</a>。</div>')
      + '</div>';
  } else if (it.id === 'prot-ppi') {
    $('#om-data').innerHTML = '<div class="tbdrop"><div class="sub">这项只需要互作边表，'
      + '在右侧「参数」里粘贴即可（两列或三列：A、B、score）。</div>'
      + '<div class="hint" style="margin-top:6px">STRING 导出选「tab-separated」，去掉表头也行。</div></div>';
  } else {
    $('#om-data').innerHTML = '<div class="tbdrop" id="om-drop">'
      + '<div class="sub" style="margin-bottom:8px">矩阵：第一列特征，其余列样本。'
      + '蛋白用 log2 强度、代谢用 log 峰面积、甲基化用 0–1 的 β 值。</div>'
      + '<div class="wfield" style="margin-top:4px"><label for="om-domain">数据类型</label>'
      + '<select id="om-domain">'
      + ['prot', 'meta', 'genome'].map((d) => '<option value="' + d + '"'
        + (d === (it.omics || OM.domain) ? ' selected' : '') + '>' + OM_DOMAIN_CN[d] + '</option>').join('')
      + '</select></div>'
      + '<div class="row" style="gap:8px">'
      + '<label class="btn sm primary" style="margin:0">上传 CSV / TSV'
      + '<input type="file" id="om-file" accept=".csv,.tsv,.txt" hidden></label>'
      + '<button class="btn sm" id="om-demo">用示例数据</button></div>'
      + '<div id="om-datainfo"></div></div>';

    $('#om-file').addEventListener('change', (e) => {
      const f = e.target.files && e.target.files[0];
      if (!f) return;
      const rd = new FileReader();
      rd.onload = () => { OM.raw = String(rd.result || ''); omLoad(f.name); };
      rd.readAsText(f);
    });
    $('#om-demo').addEventListener('click', () => {
      const d = $('#om-domain').value;
      OM.domain = d;
      OM.raw = omDemoText(d);
      OM.model = OMEngine.parseMatrix(OM.raw);
      OM.cache = {};
      OM.src = { prot: '示例蛋白组（2 组 × 6 样本，200 个蛋白）',
        meta: '示例代谢组（3 组 × 6 样本，137 个代谢物）',
        genome: '示例甲基化（2 组 × 6 样本，400 个 CpG）' }[d];
      renderDataInfo();
      renderFields();
      toast('已载入' + OM_DOMAIN_CN[d] + '：' + OM.model.nF + ' 个特征 / ' + OM.model.nS + ' 个样本');
    });
  }

  function omDemoText(d) {
    if (d === 'meta') return OMEngine.demoMeta();
    if (d === 'genome') return OMEngine.demoMethyl();
    return OMEngine.demoProt();
  }

  function omLoad(name) {
    try {
      OM.domain = $('#om-domain').value;
      OM.model = OMEngine.parseMatrix(OM.raw);
      OM.cache = {};
      OM.src = name;
      renderDataInfo();
      renderFields();
      toast('已解析：' + OM.model.nF + ' 个特征 / ' + OM.model.nS + ' 个样本');
    } catch (e) {
      const box = $('#om-datainfo');
      if (box) box.innerHTML = '<div class="note err" style="margin-top:8px">解析失败：' + esc(e.message) + '</div>';
      toast('解析失败：' + e.message, true);
    }
  }

  function renderDataInfo() {
    const box = $('#om-datainfo');
    if (!box) return;
    const m = OM.model;
    if (!m) {
      box.innerHTML = '<div class="hint" style="margin-top:8px">尚未载入数据。可先点「用示例数据」。</div>';
      return;
    }
    const mismatch = it.omics && OM.domain !== it.omics;
    box.innerHTML = '<div class="tbstat">'
      + '<span class="chip ok">' + m.nF + ' 特征</span>'
      + '<span class="chip ok">' + m.nS + ' 样本</span>'
      + '<span class="chip">' + m.levels.length + ' 组</span>'
      + '<span class="chip">' + (OM_DOMAIN_CN[OM.domain] || '').split('（')[0] + '</span>'
      + '</div>'
      + (mismatch ? '<div class="note warn" style="margin-top:8px">当前载入的是「'
        + (OM_DOMAIN_CN[OM.domain] || '').split('（')[0] + '」数据，而这项分析针对「'
        + (OM_DOMAIN_CN[it.omics] || '').split('（')[0] + '」。请切到对应类型后重新载入示例或上传对应矩阵。</div>' : '')
      + '<div class="hint" style="margin-top:6px">' + esc(OM.src) + '</div>'
      + '<div class="colchips">' + m.levels.map((g) => {
        const n = m.samples.filter((s) => (m.groups[s] || 'NA') === g).length;
        return '<span class="colchip">' + esc(g) + ' · ' + n + '</span>';
      }).join('') + '</div>'
      + '<div class="row" style="gap:8px;margin-top:8px">'
      + '<button class="btn sm ghost" id="om-edit-groups">改分组</button></div>'
      + '<div id="om-group-editor"></div>';
    bindGroups();
  }

  function bindGroups() {
    const btn = $('#om-edit-groups');
    if (!btn) return;
    btn.addEventListener('click', () => {
      const host = $('#om-group-editor');
      if (host.dataset.on === '1') { host.innerHTML = ''; host.dataset.on = '0'; return; }
      host.dataset.on = '1';
      host.innerHTML = '<div class="hint" style="margin-top:8px">每行「样本&lt;Tab 或逗号&gt;分组」</div>'
        + '<textarea id="om-groups-ta" class="tbta sm">'
        + esc(OM.model.samples.map((s) => s + '\t' + OM.model.groups[s]).join('\n')) + '</textarea>'
        + '<button class="btn sm" id="om-groups-save" style="margin-top:6px">保存分组</button>';
      $('#om-groups-save').addEventListener('click', () => {
        const map = {};
        $('#om-groups-ta').value.split('\n').forEach((line) => {
          const p = line.trim().split(/[\t,]/);
          if (p.length >= 2 && p[0]) map[p[0].trim()] = p[1].trim();
        });
        const miss = OM.model.samples.filter((s) => !map[s]);
        if (miss.length) { toast('这些样本没写分组：' + miss.slice(0, 3).join('、'), true); return; }
        OM.model.groups = map;
        const levels = [];
        OM.model.samples.forEach((s) => { if (levels.indexOf(map[s]) < 0) levels.push(map[s]); });
        OM.model.levels = levels;
        OM.cache = {};
        host.innerHTML = ''; host.dataset.on = '0';
        renderDataInfo(); renderFields();
        toast('分组已更新：' + levels.join(' / '));
      });
    });
  }

  /* ---------- 参数 ---------- */
  /* 参数分组：截图里那套「文本样式 / 标题 / XY 轴 / 图形 / 图例 / 尺寸 / 配色」折叠面板 */
  const OM_SECS = [
    ['stat', '统计阈值'], ['text', '文本样式'], ['title', '标题设置'], ['axes', 'XY 轴设置'],
    ['plot', '图形设置'], ['legend', '图例'], ['colors', '配色'], ['size', '图形大小'],
  ];

  function omFieldCtl(f, id) {
    if (f.type === 'level') {
      const levels = OM.model ? OM.model.levels : [];
      const def = levels.length ? (f.name === 'alt' ? (levels[1] || levels[0]) : levels[0]) : '';
      return '<select id="' + id + '">' + levels.map((g) =>
        '<option value="' + esc(g) + '"' + (g === def ? ' selected' : '') + '>' + esc(g) + '</option>').join('') + '</select>';
    }
    if (f.type === 'select') {
      return '<select id="' + id + '">' + (f.options || []).map((op) =>
        '<option value="' + esc(op[0]) + '"' + (String(op[0]) === String(f.default) ? ' selected' : '') + '>'
        + esc(op[1]) + '</option>').join('') + '</select>';
    }
    if (f.type === 'textarea') {
      return '<textarea id="' + id + '" class="tbta sm">'
        + esc(f.default || (id === 'of-edges' ? OMEngine.demoEdges() : '')) + '</textarea>';
    }
    if (f.type === 'number') {
      return '<input type="number" id="' + id + '" step="any" value="'
        + esc(f.default == null ? '' : f.default) + '">';
    }
    if (f.type === 'color') {
      return '<input type="color" id="' + id + '" value="' + esc(f.default || '#000000')
        + '" style="width:56px;height:30px;padding:2px;border:1px solid var(--line-2);border-radius:7px;background:#fff">';
    }
    return '<input type="text" id="' + id + '" value="' + esc(f.default || '') + '">';
  }

  function omFieldHtml(f) {
    const id = 'of-' + f.name;
    const hint = f.hint ? '<div class="hint">' + esc(f.hint) + '</div>' : '';
    return '<div class="wfield"><label for="' + id + '">' + esc(f.label) + '</label>'
      + omFieldCtl(f, id) + hint + '</div>';
  }

  function renderFields() {
    const host = $('#om-fields');
    if (!host) return;
    if (!it.fields || !it.fields.length) {
      host.innerHTML = '<div class="hint">这项分析不需要额外参数。</div>';
      return;
    }
    const grouped = it.fields.some((f) => f.sec);
    if (!grouped) {   // 其他分析保持原来的平铺形态，不为了这一页改全站
      host.innerHTML = it.fields.map(omFieldHtml).join('');
      return;
    }
    host.innerHTML = OM_SECS.map((sec, si) => {
      const fs = it.fields.filter((f) => (f.sec || 'stat') === sec[0]);
      if (!fs.length) return '';
      return '<details class="wsec"' + (si === 0 ? ' open' : '') + '>'
        + '<summary>' + esc(sec[1]) + '<i>' + fs.length + '</i></summary>'
        + '<div class="wsec-b">' + fs.map(omFieldHtml).join('') + '</div></details>';
    }).join('');
  }

  function readParams() {
    const p = {};
    (it.fields || []).forEach((f) => {
      const el = $('#of-' + f.name);
      if (!el) return;
      p[f.name] = f.type === 'number' ? (el.value === '' ? null : parseFloat(el.value)) : el.value;
    });
    return p;
  }

  /* ---------- 运行 ---------- */
  $('#om-run').addEventListener('click', () => {
    if (OM.busy) return;
    if (!it.noData && it.id !== 'prot-ppi' && !OM.model) { toast('先载入矩阵（可点「用示例数据」）', true); return; }
    if (it.omics && OM.model && OM.domain !== it.omics) {
      toast('数据类型不匹配：这项要' + (OM_DOMAIN_CN[it.omics] || '').split('（')[0] + '，当前是'
        + (OM_DOMAIN_CN[OM.domain] || '').split('（')[0], true);
      return;
    }
    const params = readParams();
    OM.busy = true;
    paintOut('<div class="card"><div class="row spread"><b>正在计算…</b><span class="chip run">运行中</span></div>'
      + '<div class="hint" style="margin-top:8px">几百个特征的 t 检验与降维都在几十毫秒量级。</div>'
      + '<div class="progress"><i></i></div></div>');
    setTimeout(() => {
      try {
        const r = RUNNERS_OM[it.id](params);
        omShow(it, r, params);
      } catch (e) {
        paintOut('<div class="card"><div class="row spread"><b>没能算出来</b><span class="chip err">失败</span></div>'
          + '<div class="note err" style="margin-top:10px">' + esc(e.message) + '</div>'
          + '<div class="hint" style="margin-top:8px">常见原因：只有一个分组、每组样本 <2、'
          + '没有显著差异特征、数据类型选错。</div></div>');
      } finally {
        OM.busy = false;
      }
    }, 30);
  });

  $('#om-reset').addEventListener('click', () => { renderFields(); toast('参数已重置'); });

  function omShow(item, res, params) {
    const parts = [];
    parts.push('<div class="card figresult"><div class="row spread"><b>' + esc(item.name) + '</b>'
      + '<span class="chip ok">已完成</span></div>'
      + (res.frame ? '<div class="figbig figframe">' + res.frame + '</div>' : '')
      + (res.svg ? '<div class="figbig tbsvgb">' + res.svg + '</div>' : '')
      + '<div class="row" style="gap:8px;margin-top:10px;flex-wrap:wrap">'
      + (res.svg ? '<button class="btn sm primary" id="om-dl-png">下载 PNG（300 dpi）</button>' : '')
      + (res.svg ? '<button class="btn sm" id="om-dl-svg">下载 SVG</button>' : '')
      + (res.table ? '<button class="btn sm" id="om-dl-csv">下载 CSV</button>' : '')
      + (res.links ? res.links.map((l) => '<a class="btn sm" href="' + l[0] + '">' + esc(l[1]) + '</a>').join('') : '')
      + '<button class="btn sm ghost" id="om-copy">复制图注</button></div>'
      + (res.caption ? '<div class="hint" style="margin-top:10px" id="om-caption">' + esc(res.caption) + '</div>' : '')
      + '</div>');
    if (res.table) {
      parts.push('<div class="card tight"><div class="row spread"><b>结果表</b>'
        + '<span class="sub">' + res.table.rows.length + ' 行</span></div>'
        + omTableHtml(res.table, 120) + '</div>');
    }
    if (res.note) {
      parts.push('<div class="card tight"><b>怎么读 / 怎么写进方法</b>'
        + '<div class="sub" style="margin-top:6px;line-height:1.8">' + esc(res.note) + '</div></div>');
    }
    paintOut(parts.join(''));

    const pngBtn = $('#om-dl-png');
    if (pngBtn) pngBtn.addEventListener('click', () => omSvgToPng(res.svg, 'kunai_' + item.id + '.png', 3));
    const svgBtn = $('#om-dl-svg');
    if (svgBtn) svgBtn.addEventListener('click', () => omDownload('kunai_' + item.id + '.svg', res.svg, 'image/svg+xml'));
    const csvBtn = $('#om-dl-csv');
    if (csvBtn) csvBtn.addEventListener('click', () => omDownload('kunai_' + item.id + '.csv', omTableCsv(res.table), 'text/csv;charset=utf-8'));
    const copyBtn = $('#om-copy');
    if (copyBtn) copyBtn.addEventListener('click', () => {
      const txt = ($('#om-caption') ? $('#om-caption').textContent : item.name)
        + '。参数：' + Object.keys(params).map((k) => k + '=' + String(params[k]).slice(0, 40)).join('，');
      if (navigator.clipboard) navigator.clipboard.writeText(txt).then(() => toast('图注已复制')).catch(() => toast('复制失败', true));
      else toast('当前浏览器不支持剪贴板', true);
    });
  }

  renderDataInfo();
  renderFields();
  paintOut('<div class="card figempty"><b>右侧出结果</b><div class="sub" style="margin-top:6px">'
    + (it.noData
      ? (it.id === 'ml-flow' ? '本页直接打开机器学习工具，请在工具内选择数据。' : '点「生成结果」看流程图。')
      : '先选数据类型并载入矩阵 → 设参 → 点「生成结果」。')
    + '</div></div>');

  // 机器学习条目进页面就出工具，不让医生先点一次按钮：它本身就是"入口"，不是一张待生成的图
  if (it.id === 'ml-flow') setTimeout(() => { const b = $('#om-run'); if (b) b.click(); }, 30);
};

/* ============================ 运行分派 ============================ */
function omGetDiff(p, item) {
  const m = OM.model;
  const ref = p.ref || m.levels[0];
  const alt = p.alt || m.levels.filter((g) => g !== ref)[0];
  const scale = item.omics === 'genome' ? 'beta' : 'log2';
  const key = ref + '|' + alt + '|' + scale;
  if (!OM.cache[key]) OM.cache[key] = OMEngine.diff(m, ref, alt, { scale });
  return OM.cache[key];
}

function omNumVal(v, def) {
  const x = typeof v === 'number' ? v : parseFloat(v);
  return isFinite(x) ? x : def;
}

/** 收集成图样式：字段名 → OMEngine.figVolcano 的 style 对象。 */
function omVolcanoStyle(p) {
  return {
    width: omNumVal(p.width, 680), height: omNumVal(p.height, 520),
    padT: omNumVal(p.padT, 16), padB: omNumVal(p.padB, 16),
    padL: omNumVal(p.padL, 16), padR: omNumVal(p.padR, 20),
    font: p.font || 'Arial',
    title: p.title || '', titleSize: omNumVal(p.titleSize, 12), titleColor: p.titleColor || '#1c2230',
    axisSize: omNumVal(p.axisSize, 10.5), tickSize: omNumVal(p.tickSize, 9.5),
    legendSize: omNumVal(p.legendSize, 9.5),
    xlab: p.xlab || '', ylab: p.ylab || '-log10(FDR)',
    xmin: p.xmin == null ? null : p.xmin, xmax: p.xmax == null ? null : p.xmax,
    ymax: p.ymax == null ? null : p.ymax,
    pointSize: omNumVal(p.pointSize, 0),
    gridX: p.gridX === '1', gridY: p.gridY !== '0',
    legend: true, legendLoc: p.legendLoc || 'right', legendFrame: p.legendFrame === '1',
    legendCounts: true, xtickAngle: omNumVal(p.xtickAngle, 0), annotate: omNumVal(p.annotate, 0),
    colors: {
      ns: p.cNs || '#bdbdbd', down: p.cDown || '#2f6fbf', lightblue: p.cLightblue || '#9dc3e6',
      lightred: p.cLightred || '#f2a679', up: p.cUp || '#d43a1e',
    },
  };
}

function omDeTable(de, item, top) {
  const isBeta = de.scale === 'beta';
  return {
    columns: [isBeta ? 'CpG' : '特征', '均值(参照)', '均值(比较)', isBeta ? 'Δβ' : '差值', 'p', 'padj'],
    rows: de.rows.slice(0, top || 120).map((r) => ({
      [isBeta ? 'CpG' : '特征']: r.feature,
      '均值(参照)': r.meanRef.toFixed(isBeta ? 3 : 2),
      '均值(比较)': r.meanAlt.toFixed(isBeta ? 3 : 2),
      [isBeta ? 'Δβ' : '差值']: r.delta.toFixed(isBeta ? 3 : 2),
      p: r.p < 0.001 ? '<0.001' : r.p.toFixed(4),
      padj: r.padj < 0.001 ? '<0.001' : r.padj.toFixed(4),
    })),
  };
}

const RUNNERS_OM = {
  'prot-volcano'(p) { return omVolcano(p, omItem('prot-volcano')); },
  'meta-volcano'(p) { return omVolcano(p, omItem('meta-volcano')); },
  'genome-dmp'(p) { return omVolcano(p, omItem('genome-dmp')); },

  'prot-heat'(p) {
    const it = omItem('prot-heat');
    const de = omGetDiff(p, it);
    const sig = OMEngine.sigRows(de, { delta: p.delta == null ? 1 : p.delta, q: 0.05 });
    const rows = sig.length >= 5 ? sig : de.rows.slice(0, 20);
    return {
      svg: OMEngine.figHeatmap(OM.model, rows, { top: p.top || 24 }),
      caption: '差异蛋白热图：Top ' + Math.min(p.top || 24, rows.length) + ' 个蛋白（' + de.contrast + '）。',
      note: '颜色是每个蛋白跨样本的 z 分数；聚类只用于排序。若分组色条与聚类块明显交叉，先查批次与上样顺序。',
    };
  },

  'prot-pca'(p) {
    const m = OM.model;
    const pc = OMEngine.pca(m);
    return {
      svg: OMEngine.figScores(pc.coords, pc.explained, m, {
        title: '样本 PCA（全体特征）',
        sub: '前两轴解释 ' + (pc.explained[0] * 100).toFixed(1) + '% + ' + (pc.explained[1] * 100).toFixed(1) + '%',
      }),
      caption: 'PCA：' + m.nS + ' 个样本 × ' + m.nF + ' 个特征，PC1/PC2 解释 '
        + (pc.explained[0] * 100).toFixed(1) + '% / ' + (pc.explained[1] * 100).toFixed(1) + '%。',
      note: '用样本间 Pearson 相关矩阵做特征分解。前两轴解释率低时不要过度解读分离；'
        + '离群样本（远离所有组）通常提示上样或归一化问题。',
      table: {
        columns: ['样本', '分组', 'PC1', 'PC2'],
        rows: m.samples.map((s, i) => ({
          样本: s, 分组: m.groups[s], PC1: pc.coords[i][0].toFixed(3), PC2: pc.coords[i][1].toFixed(3),
        })),
      },
    };
  },

  'prot-ppi'(p) {
    const edges = OMEngine.parseEdges(p.edges || '');
    const svg = OMEngine.figPpi(edges, {});
    const deg = {};
    edges.forEach((e) => { deg[e.a] = (deg[e.a] || 0) + 1; deg[e.b] = (deg[e.b] || 0) + 1; });
    const rows = Object.keys(deg).sort((a, b) => deg[b] - deg[a]).slice(0, 30)
      .map((n) => ({ 蛋白: n, 连接度: deg[n] }));
    return {
      svg,
      table: { columns: ['蛋白', '连接度'], rows },
      caption: '蛋白互作网络：' + edges.length + ' 条边，' + Object.keys(deg).length + ' 个节点（按连接度排序）。',
      note: '边来自你提供的互作表（STRING / BioGRID）。本页只做布局与着色，'
        + '不计算互作分数，也不把表达相关当作互作证据。',
    };
  },

  'meta-plsda'(p) {
    const m = OM.model;
    const pl = OMEngine.plsda(m);
    return {
      svg: OMEngine.figScores(pl.scores, pl.explained, m, {
        title: 'PLS-DA（两个成分）',
        xlab: 'PLS1 (' + (pl.explained[0] * 100).toFixed(1) + '%)',
        ylab: 'PLS2 (' + (pl.explained[1] * 100).toFixed(1) + '%)',
        sub: '有监督方法：分离是被优化出来的，需配交叉验证 Q² 才能下结论',
      }),
      caption: 'PLS-DA：' + m.nS + ' 个样本 × ' + m.nF + ' 个代谢物，' + pl.levels.length + ' 个分组。',
      note: '这是 PLS-DA，不是 OPLS-DA。有监督降维容易过拟合，'
        + '样本少时得分图「分得很开」不代表可预测；正式结论需要 Q² 与置换检验（R: ropls）。',
    };
  },

  'meta-zscore'(p) {
    const m = OM.model;
    const sd = m.features.map((f, fi) => [Math.sqrt(OMEngine.variance(m.mat[fi])), f]);
    sd.sort((a, b) => b[0] - a[0]);
    const rows = sd.slice(0, p.top || 24).map((x) => ({ feature: x[1] }));
    return {
      svg: OMEngine.figHeatmap(m, rows, { top: p.top || 24, title: 'Z-score 热图（按跨样本变异取前 N 个代谢物）' }),
      caption: 'Z-score 热图：变异最大的 ' + Math.min(p.top || 24, m.nF) + ' 个代谢物，行 z 分数 + 样本聚类。',
      note: '按标准差取前 N 个，不是按差异显著性。适合看整体模式；'
        + '哪个代谢物真的有差异，请看火山图或 KEGG 富集。',
    };
  },

  'meta-kegg'(p) {
    const it = omItem('meta-kegg');
    const de = omGetDiff(p, it);
    const delta = p.delta == null ? 1 : p.delta;
    const q = p.q == null ? 0.05 : p.q;
    const en = OMEngine.enrichment(de, OMEngine.META_PATHWAYS, { delta, q });
    return {
      svg: OMEngine.figEnrich(en, {}),
      table: {
        columns: ['通路', '命中', '通路大小', 'GeneRatio', 'Fold', 'p', 'padj'],
        rows: en.rows.map((r) => ({
          通路: r.term, 命中: r.count, 通路大小: r.size,
          GeneRatio: (r.geneRatio * 100).toFixed(1) + '%', Fold: r.fold.toFixed(2),
          p: r.p < 0.001 ? '<0.001' : r.p.toFixed(4),
          padj: r.padj < 0.001 ? '<0.001' : r.padj.toFixed(4),
        })),
      },
      caption: '代谢通路富集（' + de.contrast + '）：前景 ' + en.n + ' 个差异代谢物 / 背景 ' + en.N
        + ' 个，命中 ' + en.rows.length + ' 条通路。',
      note: '内置 8 条代谢通路（糖酵解、TCA、嘌呤、嘧啶、脂肪酸、氨基酸、胆汁酸、花生四烯酸），'
        + '代谢物名真实但条目有限；正式分析请用 KEGG 全库或 MetaboAnalyst。',
    };
  },

  'genome-dmpheat'(p) {
    const it = omItem('genome-dmpheat');
    const de = omGetDiff(p, it);
    const sig = OMEngine.sigRows(de, { delta: p.delta == null ? 0.1 : p.delta, q: 0.05 });
    const rows = sig.length >= 5 ? sig : de.rows.slice(0, 20);
    return {
      svg: OMEngine.figHeatmap(OM.model, rows, { top: p.top || 24, title: '差异甲基化热图（行 z 分数）' }),
      caption: '差异甲基化热图：Top ' + Math.min(p.top || 24, rows.length) + ' 个 CpG（' + de.contrast + '）。',
      note: 'β 值经行 z 分数后只表示相对高低；高/低甲基化的方向请看火山图或结果表。'
        + 'CpG 之间不做聚类（行序按显著性），避免把不相关的位点凑成「模块」。',
    };
  },

  'ml-flow'() {
    // 直接嵌入平台自己的机器学习页（?embed=1 去掉侧栏与顶栏），
    // 不再另画一张"流程对照图"——同一个流程出现两套图，AUC 对不上时没人说得清哪个是真的
    const src = location.pathname + '?embed=1#/ml';
    return {
      frame: '<iframe src="' + src + '" title="机器学习" '
        + 'style="width:100%;height:1010px;border:0;display:block;background:#fff"></iframe>',
      caption: '机器学习：数据准备 → 三法特征筛选 → 模型训练 → 进阶分析（对比 / ROC / 重要性 / SHAP）。',
      note: '这里嵌的是平台真实执行的机器学习页，训练、交叉验证与校准都在同一处完成；'
        + '换数据或改参数后结果会重新计算，不会出现第二套 AUC。',
      links: [['#/ml', '在新页面打开机器学习'], ['#/papers', '看论文复现']],
    };
  },
};

function omVolcano(p, it) {
  const de = omGetDiff(p, it);
  const isBeta = de.scale === 'beta';
  const delta = p.delta == null ? (isBeta ? 0.1 : 1) : p.delta;
  const q = p.q == null ? 0.05 : p.q;
  const sig = OMEngine.sigRows(de, { delta, q });
  const up = sig.filter((r) => r.delta > 0).length;
  const down = sig.filter((r) => r.delta < 0).length;
  return {
    svg: OMEngine.figVolcano(de, { delta, q, style: omVolcanoStyle(p) }),
    table: omDeTable(de, it, 100),
    caption: (isBeta ? '差异甲基化（DMP）' : '差异特征') + '：' + de.contrast + '，'
      + (isBeta ? '|Δβ| ≥ ' + delta : '|差值| ≥ ' + delta) + '、padj ≤ ' + q
      + '；' + (isBeta ? '高/低甲基化 ' : '上/下调 ') + up + '/' + down + ' 个。',
    note: (isBeta
      ? 'β 值是 0–1 的比例，组间差 Δβ 常以 0.1 为阈值。t 检验对比例数据是近似，'
      + '更严格的做法是 M 值转换后检验或 beta 回归（后端）；建议同时报告两种阈值下的 DMP 数。'
      : 'Welch t + BH。若输入不是 log 尺度，差值阈值的生物学含义会不同；'
      + '缺失值按 0 处理，缺得多的特征请先过滤。'),
  };
}
