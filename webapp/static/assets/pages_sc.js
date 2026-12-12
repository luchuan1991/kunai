/* 单细胞分析：图库 → 工作台
 *
 * 输入是一张「细胞宽表」：每行一个细胞，含 UMAP 坐标、样本、亚群，
 * 其余数值列当作基因表达。这样一次上传就能覆盖降维图 / 组成 / 点图 / 周期，
 * 不必让用户对齐两张表的 barcode。
 *
 * 边界：inferCNV / CIBERSORT / KEGG·GO 富集已有独立卡片（各自带上传入口，直接可算）；
 * 自动注释这类缺参考图谱的仍标「需后端」，并写清替代路径——不在前端伪造结果。
 */
'use strict';

const SC = {
  model: null,
  raw: '',
  src: '',
  cat: 'all',
  kw: '',
  busy: false,
};

function scItem(id) { return SC_ITEMS.find((x) => x.id === id); }
function scCatsOf(id) { return SC_ITEMS.filter((x) => x.cat === id); }
function scReady() { return SC_ITEMS.filter((x) => x.status === 'ready').length; }

function scDownload(name, text, mime) {
  const blob = new Blob([text], { type: mime || 'text/plain;charset=utf-8' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = name;
  document.body.appendChild(a);
  a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1500);
}

function scTableCsv(t) {
  const body = t.rows.map((r) => t.columns.map((c) => {
    const v = r[c];
    return typeof v === 'string' && /[",\n]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v;
  }).join(','));
  return '\ufeff' + [t.columns.join(',')].concat(body).join('\n');
}

function scTableHtml(t, maxRows) {
  const lim = maxRows || 160;
  return '<div class="tbl tbtbl"><table><thead><tr>'
    + t.columns.map((c) => '<th>' + esc(c) + '</th>').join('')
    + '</tr></thead><tbody>'
    + t.rows.slice(0, lim).map((r) => '<tr>' + t.columns.map((c) => '<td>'
      + esc(typeof r[c] === 'number' ? fmtNum(r[c]) : r[c]) + '</td>').join('') + '</tr>').join('')
    + '</tbody></table></div>'
    + (t.rows.length > lim ? '<div class="hint">仅显示前 ' + lim + ' 行，完整数据请下载 CSV。</div>' : '');
}

/** 默认基因：优先用常见标记，数据里没有就取前几个基因。 */
const SC_MARKER_PANEL = ['CD3D', 'CD3E', 'CD8A', 'MS4A1', 'LYZ', 'CD14', 'NKG7', 'EPCAM', 'MKI67', 'TOP2A'];
function scDefaultGenes(n) {
  if (!SC.model) return [];
  const hit = SC_MARKER_PANEL.filter((g) => SC.model.genes.indexOf(g) >= 0);
  const rest = SC.model.genes.filter((g) => hit.indexOf(g) < 0);
  return hit.concat(rest).slice(0, n || 6);
}

/* ============================ 缩略图 ============================ */
function scThumb(kind) {
  const C = ['#4C72B0', '#DD8452', '#55A868', '#C44E52', '#8172B3', '#937860'];
  const wrap = (inner) => '<svg viewBox="0 0 160 100" class="thumb" role="img">'
    + '<rect width="160" height="100" rx="6" fill="#fff"></rect>' + inner + '</svg>';
  const blob = (cx, cy, r, col, n, seed) => {
    let s = '';
    const rand = (k) => ((Math.sin((cx + cy + k + seed) * 12.9898) * 43758.5453) % 1 + 1) % 1;
    for (let i = 0; i < n; i++) {
      const a = rand(i) * Math.PI * 2, d = Math.sqrt(rand(i + 31)) * r;
      s += '<circle cx="' + (cx + Math.cos(a) * d) + '" cy="' + (cy + Math.sin(a) * d)
        + '" r="1.7" fill="' + col + '" fill-opacity="0.75"></circle>';
    }
    return s;
  };
  if (kind === 'umap' || kind === 'feature') {
    let s = '';
    const pts = [[46, 40], [86, 32], [116, 54], [62, 66], [104, 76]];
    pts.forEach((p, i) => { s += blob(p[0], p[1], 13, kind === 'feature' ? C[2] : C[i % 6], 22, i * 7); });
    return wrap(s);
  }
  if (kind === 'facet') {
    let s = '';
    for (let i = 0; i < 4; i++) {
      const x = 10 + (i % 2) * 72, y = 10 + Math.floor(i / 2) * 42;
      s += '<rect x="' + x + '" y="' + y + '" width="68" height="38" rx="4" fill="#fbfcfe" stroke="#eef1f7"></rect>'
        + blob(x + 34, y + 19, 12, C[i % 6], 14, i * 5);
    }
    return wrap(s);
  }
  if (kind === 'bubble') {
    let s = '';
    for (let r = 0; r < 5; r++) {
      for (let c = 0; c < 5; c++) {
        const v = ((r * 7 + c * 5) % 9) / 9;
        s += '<circle cx="' + (34 + c * 22) + '" cy="' + (18 + r * 16) + '" r="' + (2 + v * 7)
          + '" fill="' + C[r % 6] + '" fill-opacity="0.6"></circle>';
      }
    }
    return wrap(s);
  }
  if (kind === 'dot') {
    let s = '';
    for (let r = 0; r < 5; r++) {
      for (let c = 0; c < 5; c++) {
        const v = ((r * 3 + c * 4) % 7) / 7;
        s += '<circle cx="' + (36 + c * 22) + '" cy="' + (18 + r * 16) + '" r="' + (2 + v * 6)
          + '" fill="' + (v > 0.5 ? '#C44E52' : '#93a9d4') + '" fill-opacity="' + (0.35 + v * 0.6) + '"></circle>';
      }
    }
    return wrap(s);
  }
  if (kind === 'violin') {
    let s = '';
    for (let r = 0; r < 2; r++) {
      for (let c = 0; c < 4; c++) {
        const cx = 30 + c * 26, cy = 32 + r * 42;
        s += '<path d="M' + cx + ',' + (cy - 16) + ' C' + (cx + 9) + ',' + (cy - 8) + ' ' + (cx + 9) + ',' + (cy + 8)
          + ' ' + cx + ',' + (cy + 16) + ' C' + (cx - 9) + ',' + (cy + 8) + ' ' + (cx - 9) + ',' + (cy - 8)
          + ' ' + cx + ',' + (cy - 16) + 'Z" fill="' + C[(r * 4 + c) % 6] + '" fill-opacity="0.4" stroke="'
          + C[(r * 4 + c) % 6] + '"></path>';
      }
    }
    return wrap(s);
  }
  if (kind === 'cycle') {
    let s = '';
    s += blob(56, 46, 20, '#9AA4B5', 40, 3);
    s += blob(96, 42, 12, '#4C72B0', 18, 9);
    s += blob(104, 66, 10, '#C44E52', 14, 13);
    return wrap(s);
  }
  if (kind === 'cyclebar') {
    let s = '';
    for (let c = 0; c < 4; c++) {
      let y = 82;
      [[0.6, '#9AA4B5'], [0.25, '#4C72B0'], [0.15, '#C44E52']].forEach((seg) => {
        const h = seg[0] * 62;
        s += '<rect x="' + (26 + c * 30) + '" y="' + (y - h) + '" width="22" height="' + h + '" fill="' + seg[1] + '"></rect>';
        y -= h;
      });
    }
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
  return figThumb(kind, 17);
}

/* ============================ 图库页 ============================ */
Pages.sc = function (view) {
  setTitle('单细胞分析', '<a href="#/">概览</a> / <a href="#/figures/omics">科研作图</a> / 单细胞分析', 'cell');
  view.onclick = null;
  const items = SC_ITEMS;

  view.innerHTML = ''
    + '<div class="figbar"><div class="figbar-l">'
    + '  <input class="search" id="sc-search" placeholder="搜分析名，如 UMAP / 点图 / 细胞周期 / 组成…" value="' + esc(SC.kw) + '">'
    + '</div><div class="row" style="gap:6px">'
    + '  <span class="chip ok">可计算 ' + scReady() + '</span>'
    + '  <span class="chip warn">需后端 ' + (items.length - scReady()) + '</span>'
    + '  <span class="chip">' + (SC.model ? (SC.model.n + ' 细胞 / ' + SC.model.clusters.length + ' 亚群') : '未载入数据') + '</span>'
    + '</div></div>'
    + '<div class="figwrap"><aside class="figcats" id="sc-cats"></aside><div class="figmain" id="sc-main"></div></div>';

  $('#sc-cats').innerHTML = [{ id: 'all', cn: '全部分析' }].concat(SC_CATS)
    .map((c) => '<button class="figcat' + (SC.cat === c.id ? ' on' : '') + '" data-cat="' + c.id + '">'
      + '<b>' + esc(c.cn) + '</b><i>' + (scCatsOf(c.id).length || items.length) + '</i></button>').join('')
    + '<div class="figtip"><b>输入是一张细胞宽表</b>'
    + '<p>每行一个细胞：细胞 ID、样本、亚群、UMAP1、UMAP2，其余数值列当基因表达。</p>'
    + '<p>没有数据也能点「单细胞流程」看图；其余分析需要先载表。</p>'
    + '<p>inferCNV 与 KEGG / GO 富集已经能直接跑（各自带上传入口）；'
    + '自动注释、单细胞 CNV 的 R 版复核仍需后端或本地 R。</p></div>';

  const card = (it) => {
    const ready = it.status === 'ready';
    return '<div class="figcard' + (ready ? '' : ' off') + '" data-open="' + esc(it.id) + '">'
      + '<div class="figthumb">' + scThumb(it.thumb)
      + (ready ? '' : '<span class="figbadge off">需后端</span>') + '</div>'
      + '<div class="figmeta"><b>' + esc(it.name) + '</b><span class="en">' + esc(it.en) + '</span></div>'
      + '<div class="figdesc">' + esc(it.desc) + '</div>'
      + '<div class="figfoot"><span class="chip ' + (ready ? 'ok' : 'warn') + '">'
      + (ready ? '可计算' : '需后端') + '</span><span class="sub" style="font-size:10.5px">'
      + (it.noData ? '无需数据' : (it.foot || '细胞宽表')) + '</span></div></div>';
  };

  const paint = () => {
    const kw = SC.kw.trim().toLowerCase();
    const list = items.filter((it) => {
      if (SC.cat !== 'all' && it.cat !== SC.cat) return false;
      if (!kw) return true;
      return (it.name + it.en + it.desc + (it.note || '')).toLowerCase().includes(kw);
    });
    if (!list.length) {
      $('#sc-main').innerHTML = '<div class="empty">没有匹配的分析。</div>';
      return;
    }
    const byCat = {};
    list.forEach((it) => { (byCat[it.cat] = byCat[it.cat] || []).push(it); });
    const order = SC.cat === 'all' ? SC_CATS.map((c) => c.id) : [SC.cat];
    $('#sc-main').innerHTML = order.filter((k) => byCat[k]).map((k) => {
      const meta = SC_CATS.find((c) => c.id === k) || { cn: k, desc: '' };
      return '<section class="figsec"><div class="figsec-h"><b>' + esc(meta.cn) + '</b>'
        + '<span class="sub">' + esc(meta.desc || '') + '</span><i>' + byCat[k].length + '</i></div>'
        + '<div class="figgrid">' + byCat[k].map(card).join('') + '</div></section>';
    }).join('');
  };

  paint();
  $('#sc-search').addEventListener('input', (e) => { SC.kw = e.target.value; paint(); });
  $('#sc-cats').addEventListener('click', (e) => {
    const b = e.target.closest('[data-cat]');
    if (!b) return;
    SC.cat = b.dataset.cat;
    $$('.figcat').forEach((x) => x.classList.toggle('on', x === b));
    paint();
  });
  view.onclick = (e) => {
    const c = e.target.closest('[data-open]');
    if (c) location.hash = '#/sc/' + encodeURIComponent(c.dataset.open);
  };
};

/* ============================ 工作台 ============================ */
Pages.scItem = function (view, id) {
  const it = scItem(id);
  if (!it) {
    view.innerHTML = '<div class="empty">没有这个分析：' + esc(id) + '</div>';
    return;
  }
  setTitle(it.name, '<a href="#/">概览</a> / <a href="#/figures/omics">科研作图</a> / <a href="#/sc">单细胞分析</a> / ' + esc(it.name), 'cell');
  // 有 tool 的条目直接渲染工具页（左图右面板），与 om/tr/tumor 三个模块同一套写法
  if (window.OpenToolPage && OpenToolPage(view, it, function () { Pages.scItem(view, id); })) return;
  if (it.tool && Pages['tool_' + it.tool]) {
    Pages['tool_' + it.tool](view, it);
    return;
  }
  view.onclick = null;

  if (it.status !== 'ready') {
    view.innerHTML = '<div class="card"><div class="row spread"><h2 style="margin:0">' + esc(it.name) + '</h2>'
      + '<a class="btn sm" href="#/sc">← 返回</a></div>'
      + '<div class="note warn" style="margin-top:12px"><b>这项分析需要后端工具或额外输入，前端暂不接入</b>'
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
    + '      <a class="btn sm ghost" href="#/sc">换一项</a></div><div id="sc-data"></div></div>'
    + '    <div class="card tight"><b>② 参数</b>'
    + '      <div class="hint" style="margin:6px 0 10px">只问影响结论的那几个；其余按惯例预置</div>'
    + '      <div id="sc-fields"></div>'
    + '      <div class="row" style="margin-top:12px"><button class="btn primary" id="sc-run">生成结果</button>'
    + '      <button class="btn sm ghost" id="sc-reset">重置参数</button></div></div>'
    + '    <div class="card tight"><b>方法学口径</b>'
    + '      <div class="sub" style="margin-top:6px">' + esc(it.note || '') + '</div>'
    + '      <div class="hint" style="margin-top:8px">需要什么：' + esc(it.need) + '</div></div>'
    + '  </div>'
    + '  <div class="figout" id="sc-out"></div>'
    + '</div>';

  const out = $('#sc-out');
  const paintOut = (html) => { out.innerHTML = html; };

  /* ---------- 数据卡 ---------- */
  if (it.noData) {
    $('#sc-data').innerHTML = '<div class="tbdrop"><div class="sub">这项是流程对照图，不需要数据。</div>'
      + '<div class="hint" style="margin-top:6px">其余分析需要一张细胞宽表（见图库页左侧说明）。</div></div>';
  } else {
    $('#sc-data').innerHTML = '<div class="tbdrop" id="sc-drop">'
      + '<div class="sub" style="margin-bottom:8px">细胞宽表：每行一个细胞；必需列为细胞 ID、亚群、UMAP1、UMAP2，'
      + '样本与分组可选，其余数值列当基因表达。</div>'
      + '<div class="row" style="gap:8px">'
      + '<label class="btn sm primary" style="margin:0">上传 CSV / TSV'
      + '<input type="file" id="sc-file" accept=".csv,.tsv,.txt" hidden></label>'
      + '<button class="btn sm" id="sc-demo">用示例数据</button></div>'
      + '<div id="sc-datainfo"></div></div>';

    $('#sc-file').addEventListener('change', (e) => {
      const f = e.target.files && e.target.files[0];
      if (!f) return;
      const rd = new FileReader();
      rd.onload = () => { SC.raw = String(rd.result || ''); scLoad(f.name); };
      rd.readAsText(f);
    });
    $('#sc-demo').addEventListener('click', () => {
      SC.raw = SCEngine.demoCells();
      SC.model = SCEngine.parseCells(SC.raw);
      SC.src = '示例数据（4 样本 × 2 组，8 个亚群，约 1200 个细胞，46 个基因）';
      renderDataInfo();
      renderFields();
      toast('已载入示例：' + SC.model.n + ' 个细胞 / ' + SC.model.clusters.length + ' 个亚群');
    });
  }

  function scLoad(name) {
    try {
      SC.model = SCEngine.parseCells(SC.raw);
      SC.src = name;
      renderDataInfo();
      renderFields();
      toast('已解析：' + SC.model.n + ' 个细胞 / ' + SC.model.clusters.length + ' 个亚群 / ' + SC.model.genes.length + ' 个基因列');
    } catch (e) {
      const box = $('#sc-datainfo');
      if (box) box.innerHTML = '<div class="note err" style="margin-top:8px">解析失败：' + esc(e.message) + '</div>';
      toast('解析失败：' + e.message, true);
    }
  }

  function renderDataInfo() {
    const box = $('#sc-datainfo');
    if (!box) return;
    const m = SC.model;
    if (!m) {
      box.innerHTML = '<div class="hint" style="margin-top:8px">尚未载入数据。可先点「用示例数据」。</div>';
      return;
    }
    box.innerHTML = '<div class="tbstat">'
      + '<span class="chip ok">' + m.n + ' 细胞</span>'
      + '<span class="chip ok">' + m.clusters.length + ' 亚群</span>'
      + '<span class="chip">' + m.samples.length + ' 样本</span>'
      + '<span class="chip">' + m.genes.length + ' 基因列</span>'
      + '</div>'
      + '<div class="hint" style="margin-top:6px">' + esc(SC.src) + '</div>'
      + '<div class="hint">识别到：亚群=' + esc(m.columns.cluster) + '，坐标=' + esc(m.columns.umap1)
      + '/' + esc(m.columns.umap2) + '，样本=' + esc(m.columns.sample)
      + (m.columns.group !== '—' ? '，分组=' + esc(m.columns.group) : '') + '</div>'
      + '<div class="colchips">' + m.clusters.map((cl) => '<span class="colchip">' + esc(cl) + ' · '
        + m.counts.byCluster[cl] + '</span>').join('') + '</div>';
  }

  /* ---------- 参数 ---------- */
  function renderFields() {
    const host = $('#sc-fields');
    if (!host) return;
    if (!it.fields || !it.fields.length) {
      host.innerHTML = '<div class="hint">这项分析不需要额外参数。</div>';
      return;
    }
    host.innerHTML = it.fields.map((f) => {
      const id = 'sf-' + f.name;
      const hint = f.hint ? '<div class="hint">' + esc(f.hint) + '</div>' : '';
      let ctl;
      if (f.type === 'select') {
        ctl = '<select id="' + id + '">' + (f.options || []).map((o) =>
          '<option value="' + esc(o) + '"' + (String(o) === String(f.default) ? ' selected' : '') + '>'
          + esc(SC_SELECT_LABELS[o] || o) + '</option>').join('') + '</select>';
      } else if (f.type === 'gene') {
        const genes = SC.model ? SC.model.genes : [];
        if (!genes.length) {
          ctl = '<input type="text" id="' + id + '" value="" placeholder="先载入数据">';
        } else {
          const def = f.default && genes.indexOf(f.default) >= 0 ? f.default
            : (scDefaultGenes(1)[0] || genes[0]);
          ctl = '<select id="' + id + '">' + genes.map((g) =>
            '<option value="' + esc(g) + '"' + (g === def ? ' selected' : '') + '>' + esc(g) + '</option>').join('') + '</select>';
        }
      } else if (f.type === 'genes') {
        const def = scDefaultGenes(f.name === 'genes' ? 6 : 4);
        ctl = '<textarea id="' + id + '" class="tbta sm" placeholder="逗号或空格分隔">'
          + esc(def.join(', ')) + '</textarea>';
      } else {
        ctl = '<input type="text" id="' + id + '" value="' + esc(f.default || '') + '">';
      }
      return '<div class="wfield"><label for="' + id + '">' + esc(f.label) + '</label>' + ctl + hint + '</div>';
    }).join('');
  }

  function readParams() {
    const p = {};
    (it.fields || []).forEach((f) => {
      const el = $('#sf-' + f.name);
      if (!el) return;
      if (f.type === 'genes') {
        p[f.name] = el.value.split(/[\s,，]+/).map((s) => s.trim()).filter(Boolean);
      } else {
        p[f.name] = el.value;
      }
    });
    return p;
  }

  /* ---------- 运行 ---------- */
  $('#sc-run').addEventListener('click', () => {
    if (SC.busy) return;
    if (!it.noData && !SC.model) { toast('先载入细胞宽表（可点「用示例数据」）', true); return; }
    const params = readParams();
    SC.busy = true;
    paintOut('<div class="card"><div class="row spread"><b>正在计算…</b><span class="chip run">运行中</span></div>'
      + '<div class="hint" style="margin-top:8px">1200 个细胞的 UMAP 与点图在百毫秒量级；细胞数上万时会慢一些。</div>'
      + '<div class="progress"><i></i></div></div>');
    setTimeout(() => {
      try {
        const r = RUNNERS_SC[it.id](params);
        scShow(it, r, params);
      } catch (e) {
        paintOut('<div class="card"><div class="row spread"><b>没能算出来</b><span class="chip err">失败</span></div>'
          + '<div class="note err" style="margin-top:10px">' + esc(e.message) + '</div>'
          + '<div class="hint" style="margin-top:8px">常见原因：基因名不在表里、缺 UMAP 坐标列、'
          + '分组只有一个、细胞数太少。</div></div>');
      } finally {
        SC.busy = false;
      }
    }, 30);
  });

  $('#sc-reset').addEventListener('click', () => { renderFields(); toast('参数已重置'); });

  function scShow(item, res, params) {
    const parts = [];
    parts.push('<div class="card figresult"><div class="row spread"><b>' + esc(item.name) + '</b>'
      + '<span class="chip ok">已完成</span></div>'
      + (res.svg ? '<div class="figbig tbsvgb">' + res.svg + '</div>' : '')
      + '<div class="row" style="gap:8px;margin-top:10px;flex-wrap:wrap">'
      + (res.svg ? '<button class="btn sm primary" id="sc-dl-svg">下载 SVG</button>' : '')
      + (res.table ? '<button class="btn sm" id="sc-dl-csv">下载 CSV</button>' : '')
      + '<button class="btn sm ghost" id="sc-copy">复制图注</button></div>'
      + (res.caption ? '<div class="hint" style="margin-top:10px" id="sc-caption">' + esc(res.caption) + '</div>' : '')
      + '</div>');
    if (res.table) {
      parts.push('<div class="card tight"><div class="row spread"><b>结果表</b>'
        + '<span class="sub">' + res.table.rows.length + ' 行</span></div>'
        + scTableHtml(res.table, 100) + '</div>');
    }
    if (res.note) {
      parts.push('<div class="card tight"><b>怎么读 / 怎么写进方法</b>'
        + '<div class="sub" style="margin-top:6px;line-height:1.8">' + esc(res.note) + '</div></div>');
    }
    paintOut(parts.join(''));

    const svgBtn = $('#sc-dl-svg');
    if (svgBtn) svgBtn.addEventListener('click', () => scDownload('kunai_' + item.id + '.svg', res.svg, 'image/svg+xml'));
    const csvBtn = $('#sc-dl-csv');
    if (csvBtn) csvBtn.addEventListener('click', () => scDownload('kunai_' + item.id + '.csv', scTableCsv(res.table), 'text/csv;charset=utf-8'));
    const copyBtn = $('#sc-copy');
    if (copyBtn) copyBtn.addEventListener('click', () => {
      const txt = ($('#sc-caption') ? $('#sc-caption').textContent : item.name)
        + '。参数：' + Object.keys(params).map((k) => k + '=' + (Array.isArray(params[k]) ? params[k].join('/') : params[k])).join('，');
      if (navigator.clipboard) navigator.clipboard.writeText(txt).then(() => toast('图注已复制')).catch(() => toast('复制失败', true));
      else toast('当前浏览器不支持剪贴板', true);
    });
  }

  renderDataInfo();
  renderFields();
  paintOut('<div class="card figempty"><b>右侧出结果</b><div class="sub" style="margin-top:6px">'
    + (it.noData ? '点「生成结果」看流程图。' : '先载细胞宽表 → 选参数 → 点「生成结果」。没有数据时可先点「用示例数据」。')
    + '</div></div>');
};

const SC_SELECT_LABELS = {
  cluster: '按亚群着色', sample: '按样本着色', group: '按分组着色', gene: '按基因表达着色',
  percent: '按比例', count: '按细胞数',
};

/* ============================ 运行分派 ============================ */
const RUNNERS_SC = {
  'sc-pipeline'() {
    return {
      svg: SCEngine.figPipeline(),
      caption: '单细胞标准流程（质控 → 降维 → 聚类 → 注释 → 组成/状态），本页从第 4 步接起。',
      note: '这张图用来对齐概念，不是分析结果。若手上的表缺 UMAP 坐标，先在上游做降维；'
        + '本页不做质控与降维，所以方法段里的 n_neighbors、min_dist、分辨率都要写上游参数。',
    };
  },

  'sc-umap'(p) {
    const m = SC.model;
    const mode = p.colorBy || 'cluster';
    if (mode === 'gene' && !p.gene) throw new Error('选择「按基因表达着色」需要指定基因');
    return {
      svg: SCEngine.figUmap(m, { colorBy: mode, gene: p.gene }),
      caption: 'UMAP：' + m.n + ' 个细胞，' + m.clusters.length + ' 个亚群'
        + (mode === 'gene' ? '，着色为 ' + p.gene + ' 的表达'
          : '，按' + ({ cluster: '亚群', sample: '样本', group: '分组' }[mode] || mode) + '着色')
        + '。',
      note: '点的位置来自上游 UMAP，本页只换着色方式。亚群名标在质心，重叠时以颜色为准；'
        + '着色为基因表达时，颜色按本数据最大值归一，不同基因之间不能直接比深浅。',
    };
  },

  'sc-facet'(p) {
    const m = SC.model;
    const by = p.by === 'sample' ? 'sample' : 'group';
    const levels = by === 'sample' ? m.samples : m.groups;
    return {
      svg: SCEngine.figUmapFacet(m, { by }),
      caption: '分面 UMAP：按' + (by === 'sample' ? '样本' : '分组') + '拆成 ' + levels.length
        + ' 个面板，彩色为该面板的细胞，灰色为其余细胞。',
      note: '各面板共用同一坐标范围，便于比较。若某亚群只在单一分组出现，先排除批次效应'
        + '（同一 10x 通道、同一次建库）再解释为生物学差异。',
    };
  },

  'sc-bubble'(p) {
    const m = SC.model;
    const by = p.by === 'group' ? 'group' : 'sample';
    const comp = SCEngine.composition(m, by);
    return {
      svg: SCEngine.figBubble(m, { by }),
      table: {
        columns: ['亚群'].concat(comp.rows),
        rows: comp.clusters.map((cl, j) => {
          const o = { 亚群: cl };
          comp.rows.forEach((r, i) => { o[r] = (comp.frac[i][j] * 100).toFixed(1) + '%'; });
          return o;
        }),
      },
      caption: '亚群比例气泡图：' + comp.rows.length + ' 个' + (by === 'sample' ? '样本' : '分组')
        + ' × ' + comp.clusters.length + ' 个亚群，点大小为该列内占比。',
      note: '和堆叠柱状图看的是同一份数据，但更容易定位「某个亚群在哪些样本里缺失」。'
        + '点大小按占比平方根缩放：视觉面积不等于比例，具体数值看下载的表。',
    };
  },

  'sc-composition'(p) {
    const m = SC.model;
    const by = p.by === 'group' ? 'group' : 'sample';
    const comp = SCEngine.composition(m, by);
    return {
      svg: SCEngine.figComposition(m, { by }),
      caption: (by === 'group' ? '分组' : '样本') + '间细胞亚群组成（相对比例），共 '
        + comp.rows.length + ' 个' + (by === 'group' ? '组' : '样本') + '、' + m.n + ' 个细胞。',
      note: '分母是每根柱的全部细胞（柱下标了 n）。细胞数差异大时，比例图会掩盖绝对量差异，'
        + '正文最好同时给细胞总数；组间比较见「亚群比例比较」。',
    };
  },

  'sc-proportion'() {
    const m = SC.model;
    const r = SCEngine.figProportion(m);
    const st = r.stats;
    return {
      svg: r.svg,
      table: {
        columns: ['亚群'].concat(st.groups.map((g) => g + ' 均值')).concat(st.groups.map((g) => g + ' SE')),
        rows: st.rows.map((row) => {
          const o = { 亚群: row.cluster };
          row.byGroup.forEach((b) => { o[b.group + ' 均值'] = (b.mean * 100).toFixed(2) + '%'; });
          row.byGroup.forEach((b) => { o[b.group + ' SE'] = (b.se * 100).toFixed(2) + '%'; });
          return o;
        }),
      },
      caption: '亚群比例比较：' + st.groups.length + ' 组、' + st.rows.length + ' 个亚群（n = '
        + st.n + ' 个细胞）；整体构成 χ² = ' + st.chi2.toFixed(1) + '，df = ' + st.df
        + '，p = ' + (st.p < 0.001 ? '<0.001' : st.p.toFixed(3)) + '。',
      note: '卡方检验的是「亚群 × 分组」列联表的整体关联，不是逐个亚群的差异。'
        + '要逐亚群下结论，需要用比例回归（speckle / propeller）或置换检验，并校正多重比较。',
    };
  },

  'sc-feature'(p) {
    const m = SC.model;
    const gene = p.gene;
    if (!gene) throw new Error('先选一个基因');
    if (m.genes.indexOf(gene) < 0) throw new Error('基因 ' + gene + ' 不在表里');
    return {
      svg: SCEngine.figUmap(m, { colorBy: 'expr', gene }),
      caption: gene + ' 的表达分布（' + m.n + ' 个细胞），颜色按本数据最大值归一。',
      note: '灰→蓝→红表示低到高。这类图只能看「在哪个亚群高」，不能比较不同基因之间的颜色深浅；'
        + '定量结论请用点图（均值 + 表达比例）或小提琴图。',
    };
  },

  'sc-dot'(p) {
    const m = SC.model;
    const genes = (p.genes || []).slice(0, 12);
    if (!genes.length) throw new Error('至少填一个基因');
    const cm = SCEngine.clusterMeans(m, genes);
    return {
      svg: SCEngine.figDotplot(m, genes, {}),
      table: {
        columns: ['亚群'].concat(genes.map((g) => g + ' 均值')).concat(genes.map((g) => g + ' 表达比例')),
        rows: m.clusters.map((cl, j) => {
          const o = { 亚群: cl };
          genes.forEach((g) => { o[g + ' 均值'] = cm[j][g].mean.toFixed(2); });
          genes.forEach((g) => { o[g + ' 表达比例'] = (cm[j][g].frac * 100).toFixed(1) + '%'; });
          return o;
        }),
      },
      caption: '点图：' + genes.length + ' 个基因 × ' + m.clusters.length + ' 个亚群'
        + '（颜色为跨亚群 z 分数，点大小为表达比例）。',
      note: '颜色是每个基因在亚群间的 z 分数——同一列内可比，跨列不可比。'
        + '注释时优先看「又高又广」（z 高、比例高）的基因，单看均值容易被少数高表达细胞带偏。',
    };
  },

  'sc-violin'(p) {
    const m = SC.model;
    const genes = (p.genes || []).slice(0, 6);
    if (!genes.length) throw new Error('至少填一个基因');
    return {
      svg: SCEngine.figViolinGrid(m, genes, {}),
      caption: '多基因小提琴图：' + genes.length + ' 个基因（' + genes.join('、') + '），横轴为 '
        + m.clusters.length + ' 个亚群，黑点为中位数。',
      note: '密度用 12 个分位点近似，用于判断单峰/双峰/长尾；需要严格 KDE 或统计检验时请用 Seurat/Scanpy。'
        + '图为原始（或已 log 的）表达值，不是 z 分数。',
    };
  },

  'sc-abundance'(p) {
    const m = SC.model;
    const gene = p.gene;
    if (!gene) throw new Error('先选一个基因');
    const r = SCEngine.abundanceExpr(m, gene, {});
    return {
      svg: r.svg,
      table: {
        columns: ['样本', '亚群', '该亚群占比', gene + ' 平均表达', '细胞数'],
        rows: r.points.map((pt) => ({
          样本: pt.sample, 亚群: pt.cluster,
          该亚群占比: (pt.frac * 100).toFixed(1) + '%',
          [gene + ' 平均表达']: pt.expr.toFixed(2),
          细胞数: pt.n,
        })),
      },
      caption: gene + '：亚群丰度与该基因平均表达的 Spearman ρ = '
        + (isFinite(r.r) ? r.r.toFixed(3) : '—') + '（' + r.points.length + ' 个「样本 × 亚群」格子）。',
      note: '这是在「样本 × 亚群」层面，不是单细胞层面：每个点代表一群细胞。'
        + '格子少时 ρ 不稳；混入不同细胞数也会影响，点大小给了细胞数，读图时要一起看。',
    };
  },

  'sc-cycle'() {
    const m = SC.model;
    const cc = SCEngine.cellCycle(m);
    return {
      svg: SCEngine.figCellCycleUmap(m, cc),
      table: {
        columns: ['周期', '细胞数', '占比'],
        rows: ['G1', 'S', 'G2M'].map((ph) => ({
          周期: ph, 细胞数: cc.byPhase[ph],
          占比: ((cc.byPhase[ph] / m.n) * 100).toFixed(1) + '%',
        })),
      },
      caption: '细胞周期判定：G1 ' + cc.byPhase.G1 + '、S ' + cc.byPhase.S + '、G2M ' + cc.byPhase.G2M
        + '（S 基因 ' + cc.sGenes.length + ' 个，G2M 基因 ' + cc.g2mGenes.length + ' 个）。',
      note: '打分 = 标记基因均值 − 该细胞全体基因均值（AddModuleScore 的简化）；'
        + '判定同 Seurat：两者都 ≤0 记 G1，否则取较高者。标记基因不全时结论偏粗，'
        + '正式分析请用完整 cc.genes.2019 并在方法里写明。',
    };
  },

  /* sc-cycle-bar 已改成独立工具页（Pages.tool_cyclebar，按亚群出图 + 可选按分组/样本），
   * 这里的旧处理器会遮蔽新页面，所以删掉；按分组看的视角搬到了那张卡的「行分组依据」。 */
};
