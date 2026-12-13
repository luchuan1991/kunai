/* 微生物生信：图库（按分析目的选）→ 工作台（载表、设参、出图/出表）
 *
 * 与前端的其它页面共用 core.js 的 api/toast 与「数据作图」的卡片样式，
 * 但计算全部在浏览器里完成（mb_engine.js），不经过后端任务队列：
 * OTU 表通常只有几十个样本 × 几百个特征，PCoA 与 999 次置换在 100 ms 量级，
 * 传文件、排队、装 R 反而更慢。
 *
 * 三条产品判断
 * ------------
 * 1. **不装样子**：算不了的（NMDS、VPA、NCM/NST、3D PCoA）标「需后端」，
 *    写清为什么、现在能用什么替代，不放点了必报错的按钮。
 * 2. **分组要能被改**：真实数据的样本名很少规整，自动推断只是初值，
 *    界面上必须能直接改，否则用户只能回去改表。
 * 3. **产物可带走**：图给 SVG（投稿可编辑），表给 CSV，图注与方法口径一起给，
 *    方便直接写进 Methods。
 */
'use strict';

const MB = {
  table: null,          // {ids, taxa, samples, mat, ...}
  raw: '',              // 原始文本，改「转置」时重解析用
  src: '',              // 数据来源说明
  groups: null,         // {sample: group}
  levels: [],
  envText: '',
  env: null,
  newick: '',
  cat: 'all',
  kw: '',
  busy: false,
};

/* ============================ 小工具 ============================ */
function mbItem(id) { return MB_ITEMS.find((x) => x.id === id); }
function mbCatsOf(id) { return MB_ITEMS.filter((x) => x.cat === id); }
function mbReady() { return MB_ITEMS.filter((x) => x.status === 'ready').length; }

function mbSetGroups(map) {
  MB.groups = map;
  const levels = [];
  (MB.table ? MB.table.samples : []).forEach((s) => {
    const g = map[s] || 'NA';
    if (levels.indexOf(g) < 0) levels.push(g);
  });
  MB.levels = levels;
}

function mbDeriveGroups() {
  if (!MB.table) return;
  mbSetGroups(MBEngine.deriveGroups(MB.table.samples).groups);
}

function mbDownload(name, text, mime) {
  const blob = new Blob([text], { type: mime || 'text/plain;charset=utf-8' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = name;
  document.body.appendChild(a);
  a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1500);
}

/** 后端要吃的那份表：与内存里的 table 同构，省掉文件上传。 */
function mbPayload(extra) {
  return Object.assign({
    samples: MB.table.samples,
    ids: MB.table.ids,
    mat: MB.table.mat,
    taxa: MB.table.taxa,
    groups: MB.groups || {},
  }, extra || {});
}

/** 后端方法可用性：只在进入需要后端的那几页时探测一次。 */
let mbBackend = null;
async function mbBackendStatus() {
  if (mbBackend) return mbBackend;
  try {
    mbBackend = await api('/api/microbiome/status');
  } catch (e) {
    mbBackend = { ok: false, numpy: false, error: e.message };
  }
  return mbBackend;
}

function mbTableCsv(t) {
  const head = t.columns.join(',');
  const body = t.rows.map((r) => t.columns.map((c) => {
    const v = r[c];
    return typeof v === 'string' && /[",\n]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v;
  }).join(','));
  return '\ufeff' + [head].concat(body).join('\n');
}

function mbTableHtml(t, maxRows) {
  const lim = maxRows || 200;
  const rows = t.rows.slice(0, lim);
  return '<div class="tbl mbtbl"><table><thead><tr>'
    + t.columns.map((c) => '<th>' + esc(c) + '</th>').join('')
    + '</tr></thead><tbody>'
    + rows.map((r) => '<tr>' + t.columns.map((c) => {
      const v = r[c];
      return '<td>' + esc(typeof v === 'number' ? fmtNum(v) : v) + '</td>';
    }).join('') + '</tr>').join('')
    + '</tbody></table></div>'
    + (t.rows.length > lim ? '<div class="hint">仅显示前 ' + lim + ' 行，完整数据请下载 CSV。</div>' : '');
}

/* ============================ 缩略图 ============================ */
function mbThumb(kind, seed) {
  const W = 160, H = 100;
  const wrap = (inner) => '<svg viewBox="0 0 160 100" class="thumb" role="img">'
    + '<rect width="160" height="100" rx="6" fill="#fff"></rect>' + inner + '</svg>';
  if (kind === 'flower') {
    let s = '<circle cx="80" cy="50" r="17" fill="#eef3fb" stroke="#9fb3d6"></circle>';
    for (let i = 0; i < 5; i++) {
      const a = -Math.PI / 2 + i * Math.PI * 2 / 5;
      const x = 80 + Math.cos(a) * 38, y = 50 + Math.sin(a) * 34;
      s += '<ellipse cx="' + x + '" cy="' + y + '" rx="19" ry="11" fill="'
        + MBEngine.PAL[i] + '" fill-opacity="0.18" stroke="' + MBEngine.PAL[i] + '"'
        + ' transform="rotate(' + (a * 180 / Math.PI) + ' ' + x + ' ' + y + ')"></ellipse>'
        + '<circle cx="' + x + '" cy="' + y + '" r="2" fill="' + MBEngine.PAL[i] + '"></circle>';
    }
    return wrap(s);
  }
  if (kind === 'tree-circ') {
    let s = '';
    for (let i = 0; i < 22; i++) {
      const a = i / 22 * Math.PI * 2;
      s += '<line x1="80" y1="50" x2="' + (80 + Math.cos(a) * (26 + (i % 3) * 12)) + '" y2="'
        + (50 + Math.sin(a) * (26 + (i % 3) * 12)) + '" stroke="'
        + MBEngine.PAL[i % 3] + '" stroke-width="1"></line>';
    }
    s += '<circle cx="80" cy="50" r="22" fill="none" stroke="#c9d0dd"></circle>';
    return wrap(s);
  }
  if (kind === 'otu') {
    let s = '<rect x="18" y="16" width="56" height="68" rx="3" fill="#f7f9fd" stroke="#c9d0dd"></rect>'
      + '<rect x="86" y="16" width="56" height="68" rx="3" fill="#f7f9fd" stroke="#c9d0dd"></rect>';
    for (let r = 0; r < 7; r++) {
      for (let c = 0; c < 3; c++) {
        s += '<rect x="' + (24 + c * 16) + '" y="' + (22 + r * 8) + '" width="12" height="3" rx="1.5" fill="#c9d4e6"></rect>';
        s += '<rect x="' + (92 + c * 16) + '" y="' + (22 + r * 8) + '" width="12" height="3" rx="1.5" fill="'
          + (r < 5 ? '#a9c2e8' : '#e8edf6') + '"></rect>';
      }
    }
    s += '<path d="M76 50 L84 50 M80 46 L84 50 L80 54" stroke="' + MBEngine.PAL[0] + '" fill="none" stroke-width="1.6"></path>';
    return wrap(s);
  }
  if (kind === 'curve') {
    let s = '<line x1="18" y1="84" x2="146" y2="84" stroke="#c9d0dd"></line>'
      + '<line x1="18" y1="84" x2="18" y2="14" stroke="#c9d0dd"></line>';
    [0, 1, 2].forEach((g) => {
      let d = '';
      for (let i = 0; i < 10; i++) {
        const x = 22 + i * 13, y = 24 + g * 8 + Math.pow(i, 1.7) * 5.4 - 8;
        d += (i ? ' L' : 'M') + x + ',' + Math.min(y, 82);
      }
      s += '<path d="' + d + '" fill="none" stroke="' + MBEngine.PAL[g] + '" stroke-width="1.6"></path>';
    });
    return wrap(s);
  }
  if (kind === 'tangle') {
    let s = '<path d="M28 20 L28 46 M28 32 L48 32 M28 46 L48 46 M48 32 L64 26 M48 32 L64 38 M48 46 L64 58 M48 46 L64 76" stroke="#9aa4b5" fill="none"></path>'
      + '<path d="M132 20 L132 46 M132 32 L112 32 M132 46 L112 46 M112 32 L96 30 M112 32 L96 44 M112 46 L96 62 M112 46 L96 78" stroke="#9aa4b5" fill="none"></path>';
    s += '<line x1="64" y1="26" x2="96" y2="44" stroke="#C44E52" stroke-dasharray="3 2" opacity=".7"></line>'
      + '<line x1="64" y1="58" x2="96" y2="30" stroke="#4C72B0" stroke-dasharray="3 2" opacity=".7"></line>';
    return wrap(s);
  }
  if (kind === 'model') {
    let s = '<line x1="18" y1="84" x2="146" y2="84" stroke="#c9d0dd"></line>'
      + '<line x1="18" y1="84" x2="18" y2="14" stroke="#c9d0dd"></line>';
    const r = MBEngine.rng(7);
    for (let i = 0; i < 26; i++) {
      s += '<circle cx="' + (26 + r() * 112) + '" cy="' + (78 - r() * 50) + '" r="1.8" fill="'
        + MBEngine.PAL[0] + '" opacity="0.6"></circle>';
    }
    s += '<path d="M22 76 C60 66 100 40 142 22" fill="none" stroke="' + MBEngine.PAL[2]
      + '" stroke-width="1.8" stroke-dasharray="4 3"></path>';
    return wrap(s);
  }
  return figThumb(kind, seed || (kind.length * 11 + 3));
}

/* ============================ 图库页 ============================ */
Pages.microbiome = function (view) {
  setTitle('微生物生信', '<a href="#/">概览</a> / <a href="#/figures/omics">数据作图</a> / 微生物生信', 'omics');
  view.onclick = null;
  const items = MB_ITEMS;
  const cats = MB_CATS;

  view.innerHTML = ''
    + '<div class="figbar">'
    + '  <div class="figbar-l">'
    + '    <input class="search" id="mb-search" placeholder="搜分析名，如 PCoA / LEfSe / 抽平 / 花瓣图…" value="' + esc(MB.kw) + '">'
    + '  </div>'
    + '  <div class="row" style="gap:6px">'
    + '    <span class="chip ok">可计算 ' + mbReady() + '</span>'
    + '    <span class="chip warn">需后端 ' + (items.length - mbReady()) + '</span>'
    + '    <span class="chip" id="mb-datachip">' + (MB.table ? (MB.table.nF + ' × ' + MB.table.nS + ' 已载入') : '未载入数据') + '</span>'
    + '  </div>'
    + '</div>'
    + '<div class="figwrap">'
    + '  <aside class="figcats" id="mb-cats"></aside>'
    + '  <div class="figmain" id="mb-main"></div>'
    + '</div>';

  $('#mb-cats').innerHTML = [{ id: 'all', cn: '全部分析', count: items.length }].concat(cats)
    .map((c) => '<button class="figcat' + (MB.cat === c.id ? ' on' : '') + '" data-cat="' + c.id + '">'
      + '<b>' + esc(c.cn) + '</b><i>' + (mbCatsOf(c.id).length || items.length) + '</i></button>').join('')
    + '<div class="figtip">'
    + '  <b>先选分析，再载数据</b>'
    + '  <p>每张图只问 1–3 个影响结论的参数（距离指标、阈值、置换次数），其余按惯例预置。</p>'
    + '  <p>有一份示例 OTU 表（3 组 × 6 样本 × 72 OTU），点进去就能先看效果。</p>'
    + '  <p>算不了的（NMDS / VPA / NCM / NST）标注「需后端」并给出替代路径，不做假入口。</p>'
    + '</div>';

  const paint = () => {
    const kw = MB.kw.trim().toLowerCase();
    const list = items.filter((it) => {
      if (MB.cat !== 'all' && it.cat !== MB.cat) return false;
      if (!kw) return true;
      return (it.name + it.en + it.desc + (it.note || '')).toLowerCase().includes(kw);
    });
    if (!list.length) {
      $('#mb-main').innerHTML = '<div class="empty">没有匹配的分析。换个关键词，或点「全部分析」。</div>';
      return;
    }
    const byCat = {};
    list.forEach((it) => { (byCat[it.cat] = byCat[it.cat] || []).push(it); });
    const order = MB.cat === 'all' ? cats.map((c) => c.id) : [MB.cat];
    $('#mb-main').innerHTML = order.filter((k) => byCat[k]).map((k) => {
      const meta = cats.find((c) => c.id === k) || { cn: k, desc: '' };
      return '<section class="figsec"><div class="figsec-h"><b>' + esc(meta.cn) + '</b>'
        + '<span class="sub">' + esc(meta.desc || '') + '</span><i>' + byCat[k].length + '</i></div>'
        + '<div class="figgrid">' + byCat[k].map(card).join('') + '</div></section>';
    }).join('');
  };

  const card = (it) => {
    const ready = it.status === 'ready';
    return '<div class="figcard' + (ready ? '' : ' off') + '" data-open="' + esc(it.id) + '">'
      + '<div class="figthumb">' + mbThumb(it.thumb, it.id.length * 7)
      + (ready ? '' : '<span class="figbadge off">需后端</span>')
      + '</div>'
      + '<div class="figmeta"><b>' + esc(it.name) + '</b><span class="en">' + esc(it.en) + '</span></div>'
      + '<div class="figdesc">' + esc(it.desc) + '</div>'
      + '<div class="figfoot"><span class="chip ' + (ready ? 'ok' : 'warn') + '">'
      + (ready ? '可计算' : '需后端') + '</span>'
      + '<span class="sub" style="font-size:10.5px">'
      + (it.foot || (it.data === 'tree' ? 'Newick' : it.needsEnv ? '+ 环境表' : 'OTU 表')) + '</span>'
      + '</div></div>';
  };

  paint();
  $('#mb-search').addEventListener('input', (e) => { MB.kw = e.target.value; paint(); });
  $('#mb-cats').addEventListener('click', (e) => {
    const b = e.target.closest('[data-cat]');
    if (!b) return;
    MB.cat = b.dataset.cat;
    $$('.figcat').forEach((x) => x.classList.toggle('on', x === b));
    paint();
  });
  view.onclick = (e) => {
    const c = e.target.closest('[data-open]');
    if (c) location.hash = '#/microbiome/' + encodeURIComponent(c.dataset.open);
  };
};

/* ============================ 工作台 ============================ */
Pages.microbiomeItem = function (view, id) {
  const it = mbItem(id);
  if (!it) {
    view.innerHTML = '<div class="empty">没有这个分析：' + esc(id) + '</div>';
    return;
  }
  setTitle(it.name, '<a href="#/">概览</a> / <a href="#/figures/omics">数据作图</a> / <a href="#/microbiome">微生物生信</a> / ' + esc(it.name), 'omics');
  /* 有 tool 的条目交给独立工具页（左图右四页签），与 sc / tr / om 三个模块同一套写法 */
  if (window.OpenToolPage && OpenToolPage(view, it, function () { Pages.microbiomeItem(view, id); })) return;
  if (it.tool && Pages['tool_' + it.tool]) {
    Pages['tool_' + it.tool](view, it);
    return;
  }
  view.onclick = null;

  if (it.status !== 'ready') {
    view.innerHTML = ''
      + '<div class="card"><div class="row spread"><h2 style="margin:0">' + esc(it.name) + '</h2>'
      + '<a class="btn sm" href="#/microbiome">← 返回</a></div>'
      + '<div class="note warn" style="margin-top:12px"><b>这项分析需要后端 R / Bioconductor，前端暂不接入</b>'
      + '<div class="sub" style="margin-top:6px">' + esc(it.desc) + '</div></div>'
      + '<div class="kv" style="margin-top:12px">'
      + '<div class="k">需要什么</div><div>' + esc(it.need) + '</div>'
      + '<div class="k">为什么不在前端算</div><div>' + esc(it.why) + '</div>'
      + '<div class="k">现在可以</div><div>' + esc(it.alt) + '</div>'
      + '</div>'
      + '<div class="hint">我们宁可标「需后端」，也不放一个点进去必然报错的入口。</div></div>';
    return;
  }

  const isTree = it.data === 'tree';
  view.innerHTML = ''
    + '<div class="figwork">'
    + '  <div class="figcfg">'
    + '    <div class="card tight"><div class="row spread"><b>① ' + (isTree ? '树文件' : '数据') + '</b>'
    + '      <a class="btn sm ghost" href="#/microbiome">换一项</a></div>'
    + '      <div id="mb-data"></div>'
    + '    </div>'
    + (it.needsEnv ? '<div class="card tight"><b>② 环境因子表</b><div id="mb-env"></div></div>' : '')
    + '    <div class="card tight"><div class="row spread"><b>' + (it.needsEnv ? '③' : '②') + ' 参数</b>'
    + ((it.id === 'mb-net' || it.id === 'mb-lefse') ? '<span class="chip" id="mb-backend-chip">后端检测中…</span>' : '')
    + '</div>'
    + '      <div class="hint" style="margin:6px 0 10px">只问影响结论的那几个；其余按惯例预置</div>'
    + '      <div id="mb-fields"></div>'
    + '      <div class="row" style="margin-top:12px">'
    + '        <button class="btn primary" id="mb-run">生成结果</button>'
    + '        <button class="btn sm ghost" id="mb-reset">重置参数</button>'
    + '      </div>'
    + '    </div>'
    + '    <div class="card tight"><b>方法学口径</b>'
    + '      <div class="sub" style="margin-top:6px">' + esc(it.note || '') + '</div>'
    + '      <div class="hint" style="margin-top:8px">需要什么：' + esc(it.need) + '</div>'
    + '    </div>'
    + '  </div>'
    + '  <div class="figout" id="mb-out"></div>'
    + '</div>';

  /* ---------- 数据卡 ---------- */
  const dataHost = $('#mb-data');
  const out = $('#mb-out');

  function paintOut(html) { out.innerHTML = html; }

  if (isTree) {
    dataHost.innerHTML = '<div class="hint" style="margin:6px 0 8px">粘贴 Newick，或上传 .nwk / .tree 文件</div>'
      + '<textarea id="mb-newick" class="mbta" placeholder="((A1:0.1,A2:0.12):0.08,B1:0.1);">'
      + esc(MB.newick) + '</textarea>'
      + '<div class="row" style="gap:8px;margin-top:8px">'
      + '<label class="btn sm" style="margin:0">上传文件<input type="file" id="mb-tree-file" accept=".nwk,.tree,.txt,.newick" hidden></label>'
      + '<button class="btn sm ghost" id="mb-tree-demo">用示例树</button>'
      + '<span class="sub" id="mb-tree-info">' + (MB.newick ? mbTreeInfo() : '尚未载入') + '</span>'
      + '</div>';
    $('#mb-newick').addEventListener('input', (e) => { MB.newick = e.target.value; });
    $('#mb-tree-file').addEventListener('change', (e) => {
      const f = e.target.files && e.target.files[0];
      if (!f) return;
      const rd = new FileReader();
      rd.onload = () => {
        MB.newick = String(rd.result || '');
        $('#mb-newick').value = MB.newick;
        $('#mb-tree-info').textContent = mbTreeInfo();
      };
      rd.readAsText(f);
    });
    $('#mb-tree-demo').addEventListener('click', () => {
      MB.newick = MBEngine.demoNewick();
      $('#mb-newick').value = MB.newick;
      $('#mb-tree-info').textContent = mbTreeInfo();
    });
  } else {
    dataHost.innerHTML = '<div class="mbdrop" id="mb-drop">'
      + '<div class="sub" style="margin-bottom:8px">OTU/ASV 表：第一列特征 ID，可选第二列分类注释，其余列样本；'
      + '横竖两种摆法都能自动识别。</div>'
      + '<div class="row" style="gap:8px">'
      + '<label class="btn sm primary" style="margin:0">上传 CSV / TSV'
      + '<input type="file" id="mb-file" accept=".csv,.tsv,.txt" hidden></label>'
      + '<button class="btn sm" id="mb-demo">用示例数据</button>'
      + '</div>'
      + '<label class="switch" style="margin-top:8px"><input type="checkbox" id="mb-transpose">'
      + ' 强制按转置表解析（第一列是样本）</label>'
      + '<div id="mb-datainfo"></div>'
      + '</div>';

    const fileInput = $('#mb-file');
    fileInput.addEventListener('change', (e) => {
      const f = e.target.files && e.target.files[0];
      if (!f) return;
      const rd = new FileReader();
      rd.onload = () => {
        MB.raw = String(rd.result || '');
        mbLoadRaw(f.name);
      };
      rd.readAsText(f);
    });
    $('#mb-demo').addEventListener('click', () => {
      const t = MBEngine.demoOtu();
      MB.table = t;
      MB.src = '示例数据（3 组 × 6 样本 × 72 OTU）';
      MB.raw = mbTableToText(t);
      mbDeriveGroups();
      renderDataInfo();
      toast('已载入示例 OTU 表：' + t.nF + ' 个特征 × ' + t.nS + ' 个样本');
    });
    $('#mb-transpose').addEventListener('change', () => {
      if (!MB.raw) { toast('先上传或载入数据', true); return; }
      mbLoadRaw(MB.src || '上传数据');
    });
    renderDataInfo();
  }

  function mbTreeInfo() {
    try {
      const lay = MBEngine.treeLayout(MBEngine.parseNewick(MB.newick));
      return '叶节点 ' + lay.nLeaves + ' 个';
    } catch (e) { return '解析失败：' + e.message; }
  }

  function mbLoadRaw(name) {
    try {
      const t = MBEngine.parseOtu(MB.raw, { transpose: $('#mb-transpose') ? $('#mb-transpose').checked || null : null });
      MB.table = t;
      MB.src = name + (t.source || '');
      mbDeriveGroups();
      renderDataInfo();
      toast('已解析：' + t.nF + ' 个特征 × ' + t.nS + ' 个样本');
    } catch (e) {
      const box = $('#mb-datainfo');
      if (box) box.innerHTML = '<div class="note err" style="margin-top:8px">解析失败：' + esc(e.message) + '</div>';
      toast('解析失败：' + e.message, true);
    }
  }

  function renderDataInfo() {
    const box = $('#mb-datainfo');
    if (!box) return;
    if (!MB.table) {
      box.innerHTML = '<div class="hint" style="margin-top:8px">尚未载入数据。也可以先点「用示例数据」看效果。</div>';
      return;
    }
    const t = MB.table;
    const depth = t.depth.slice().sort((a, b) => a - b);
    box.innerHTML = ''
      + '<div class="mbstat">'
      + '<span class="chip ok">' + t.nF + ' 特征 × ' + t.nS + ' 样本</span>'
      + '<span class="chip">深度中位数 ' + Math.round(MBEngine.quantile(depth, 0.5)) + '</span>'
      + '<span class="chip">' + MB.levels.length + ' 组</span>'
      + '</div>'
      + '<div class="hint" style="margin-top:6px">' + esc(MB.src) + '</div>'
      + '<div class="colchips">' + MB.levels.map((g) => {
        const n = t.samples.filter((s) => (MB.groups[s] || 'NA') === g).length;
        return '<span class="colchip">' + esc(g) + ' · ' + n + '</span>';
      }).join('') + '</div>'
      + '<div class="row" style="gap:8px;margin-top:8px">'
      + '<button class="btn sm ghost" id="mb-edit-groups">改分组</button>'
      + '<label class="btn sm ghost" style="margin:0">上传分组表'
      + '<input type="file" id="mb-group-file" accept=".csv,.tsv,.txt" hidden></label>'
      + '</div>'
      + '<div id="mb-group-editor"></div>';

    $('#mb-edit-groups').addEventListener('click', () => {
      const host = $('#mb-group-editor');
      if (host.dataset.on === '1') { host.innerHTML = ''; host.dataset.on = '0'; return; }
      host.dataset.on = '1';
      host.innerHTML = '<div class="hint" style="margin-top:8px">每行「样本&lt;Tab 或逗号&gt;分组」；改完点保存</div>'
        + '<textarea id="mb-groups-ta" class="mbta sm">'
        + esc(MB.table.samples.map((s) => s + '\t' + (MB.groups[s] || 'NA')).join('\n')) + '</textarea>'
        + '<button class="btn sm" id="mb-groups-save" style="margin-top:6px">保存分组</button>';
      $('#mb-groups-save').addEventListener('click', () => {
        const map = {};
        $('#mb-groups-ta').value.split('\n').forEach((line) => {
          const parts = line.trim().split(/[\t,]/);
          if (parts.length >= 2 && parts[0]) map[parts[0].trim()] = parts[1].trim();
        });
        const missing = MB.table.samples.filter((s) => !map[s]);
        if (missing.length) { toast('这些样本没写分组：' + missing.slice(0, 4).join('、'), true); return; }
        mbSetGroups(map);
        host.innerHTML = ''; host.dataset.on = '0';
        renderDataInfo();
        toast('分组已更新：' + MB.levels.join(' / '));
      });
    });

    $('#mb-group-file').addEventListener('change', (e) => {
      const f = e.target.files && e.target.files[0];
      if (!f) return;
      const rd = new FileReader();
      rd.onload = () => {
        try {
          const tb = MBEngine.parseTable(String(rd.result || ''));
          const c0 = tb.columns[0], c1 = tb.columns[1];
          const map = {};
          tb.rows.forEach((r) => { map[String(r[c0]).trim()] = String(r[c1]).trim(); });
          const missing = MB.table.samples.filter((s) => !map[s]);
          if (missing.length) throw new Error('分组表缺样本：' + missing.slice(0, 4).join('、'));
          mbSetGroups(map);
          renderDataInfo();
          toast('分组表已套用：' + MB.levels.join(' / '));
        } catch (err) { toast(err.message, true); }
      };
      rd.readAsText(f);
    });
  }

  /* ---------- 环境因子卡 ---------- */
  if (it.needsEnv) {
    const envHost = $('#mb-env');
    envHost.innerHTML = '<div class="hint" style="margin:6px 0 8px">行=样本、列=因子，或反过来都行；样本名要与 OTU 表一致</div>'
      + '<div class="row" style="gap:8px">'
      + '<label class="btn sm" style="margin:0">上传环境表<input type="file" id="mb-env-file" accept=".csv,.tsv,.txt" hidden></label>'
      + '<button class="btn sm ghost" id="mb-env-demo">用示例环境表</button>'
      + '</div>'
      + '<div id="mb-env-info"></div>';

    const setEnv = (txt, src) => {
      MB.envText = txt;
      try {
        const env = MBEngine.envMatrix(txt, MB.table.samples);
        MB.env = env;
        $('#mb-env-info').innerHTML = '<div class="mbstat"><span class="chip ok">' + env.factors.length
          + ' 个因子</span><span class="chip">' + esc(env.factors.join(' / ')) + '</span></div>'
          + '<div class="hint" style="margin-top:6px">' + esc(src) + '</div>';
        const sel = $('#mf-env');
        if (sel) {
          sel.innerHTML = env.factors.map((f) => '<option value="' + esc(f) + '">' + esc(f) + '</option>').join('');
        }
      } catch (e) {
        $('#mb-env-info').innerHTML = '<div class="note err" style="margin-top:8px">' + esc(e.message) + '</div>';
        MB.env = null;
      }
    };
    $('#mb-env-file').addEventListener('change', (e) => {
      const f = e.target.files && e.target.files[0];
      if (!f) return;
      const rd = new FileReader();
      rd.onload = () => { if (!MB.table) { toast('先载入 OTU 表', true); return; } setEnv(String(rd.result || ''), f.name); };
      rd.readAsText(f);
    });
    $('#mb-env-demo').addEventListener('click', () => {
      if (!MB.table) { toast('先载入 OTU 表（可用示例数据）', true); return; }
      setEnv(MBEngine.demoEnv(MB.table.samples), '示例环境因子表');
    });
    if (MB.envText && MB.table) setEnv(MB.envText, '（已载入）');
  }

  /* ---------- 参数字段 ---------- */
  function renderFields() {
    const host = $('#mb-fields');
    if (!it.fields || !it.fields.length) {
      host.innerHTML = '<div class="hint">这项分析不需要额外参数。</div>';
      return;
    }
    host.innerHTML = it.fields.map((f) => {
      const id = 'mf-' + f.name;
      const hint = f.hint ? '<div class="hint">' + esc(f.hint) + '</div>' : '';
      let ctl;
      if (f.type === 'select') {
        ctl = '<select id="' + id + '">' + (f.options || []).map((o) => {
          const label = MB_SELECT_LABELS[o] || o;
          return '<option value="' + esc(o) + '"' + (String(o) === String(f.default) ? ' selected' : '') + '>'
            + esc(label) + '</option>';
        }).join('') + '</select>';
      } else if (f.type === 'textarea') {
        ctl = '<textarea id="' + id + '" class="mbta">' + esc(f.default || '') + '</textarea>';
      } else if (f.type === 'number') {
        ctl = '<input type="number" id="' + id + '" step="any" value="' + esc(f.default == null ? '' : f.default) + '">';
      } else {
        ctl = '<input type="text" id="' + id + '" value="' + esc(f.default || '') + '">';
      }
      return '<div class="wfield"><label for="' + id + '">' + esc(f.label) + '</label>' + ctl + hint + '</div>';
    }).join('');

    // 环境因子下拉：载入环境表后才有选项
    if (it.needsEnv && MB.env) {
      const sel = $('#mf-env');
      if (sel) sel.innerHTML = MB.env.factors.map((f) => '<option>' + esc(f) + '</option>').join('');
    }
  }

  function readParams() {
    const p = {};
    (it.fields || []).forEach((f) => {
      const el = $('#mf-' + f.name);
      if (!el) return;
      p[f.name] = f.type === 'number' ? (el.value === '' ? null : parseFloat(el.value)) : el.value;
    });
    return p;
  }

  /* ---------- 运行 ---------- */
  $('#mb-run').addEventListener('click', async () => {
    if (MB.busy) return;
    if (it.data === 'tree') {
      MB.newick = $('#mb-newick') ? $('#mb-newick').value : MB.newick;
      if (!MB.newick.trim()) { toast('先粘贴或载入 Newick', true); return; }
    } else if (!MB.table) {
      toast('先载入 OTU 表（可点「用示例数据」）', true); return;
    }
    if (it.needsEnv && !MB.env) { toast('这项分析需要环境因子表', true); return; }

    const params = readParams();
    MB.busy = true;
    paintOut('<div class="card"><div class="row spread"><b>正在计算…</b>'
      + '<span class="chip run">运行中</span></div>'
      + '<div class="hint" style="margin-top:8px">置换检验 999 次约 0.2–1 秒；样本多时会久一点。</div>'
      + '<div class="progress"><i></i></div></div>');

    try {
      await new Promise((r) => setTimeout(r, 30));
      // 前端分析返回对象，后端分析返回 Promise，这里统一 await
      const r = await RUNNERS[it.id](params);
      mbShow(it, r, params);
    } catch (e) {
        paintOut('<div class="card"><div class="row spread"><b>没能算出来</b>'
          + '<span class="chip err">失败</span></div>'
          + '<div class="note err" style="margin-top:10px">' + esc(e.message) + '</div>'
          + '<div class="hint" style="margin-top:8px">常见原因：分组只有 1 组、样本名与环境表对不上、'
        + '某个参数超出了数据范围。</div></div>');
    } finally {
      MB.busy = false;
    }
  });

  $('#mb-reset').addEventListener('click', () => { renderFields(); toast('参数已重置'); });

  function mbShow(item, res, params) {
    const parts = [];
    parts.push('<div class="card figresult"><div class="row spread"><b>' + esc(item.name) + '</b>'
      + '<span class="chip ok">已完成</span></div>'
      + (res.svg ? '<div class="figbig mbsvgb">' + res.svg + '</div>' : '')
      + '<div class="row" style="gap:8px;margin-top:10px;flex-wrap:wrap">'
      + (res.svg ? '<button class="btn sm primary" id="mb-dl-svg">下载 SVG</button>' : '')
      + (res.table ? '<button class="btn sm" id="mb-dl-csv">下载 CSV</button>' : '')
      + '<button class="btn sm ghost" id="mb-copy">复制图注</button>'
      + '</div>'
      + (res.caption ? '<div class="hint" style="margin-top:10px" id="mb-caption">' + esc(res.caption) + '</div>' : '')
      + '</div>');
    if (res.table) {
      parts.push('<div class="card tight"><div class="row spread"><b>结果表</b>'
        + '<span class="sub">' + res.table.rows.length + ' 行</span></div>'
        + mbTableHtml(res.table, 120) + '</div>');
    }
    if (res.note) parts.push('<div class="card tight"><b>怎么读 / 怎么写进方法</b>'
      + '<div class="sub" style="margin-top:6px;line-height:1.8">' + esc(res.note) + '</div></div>');
    paintOut(parts.join(''));

    const svgBtn = $('#mb-dl-svg');
    if (svgBtn) svgBtn.addEventListener('click', () => mbDownload('kunai_' + item.id + '.svg', res.svg, 'image/svg+xml'));
    const csvBtn = $('#mb-dl-csv');
    if (csvBtn) csvBtn.addEventListener('click', () => mbDownload('kunai_' + item.id + '.csv', mbTableCsv(res.table), 'text/csv;charset=utf-8'));
    const copyBtn = $('#mb-copy');
    if (copyBtn) copyBtn.addEventListener('click', () => {
      const txt = ($('#mb-caption') ? $('#mb-caption').textContent : item.name)
        + '。参数：' + Object.keys(params).map((k) => k + '=' + params[k]).join('，');
      if (navigator.clipboard) navigator.clipboard.writeText(txt).then(() => toast('图注已复制')).catch(() => toast('复制失败', true));
      else toast('当前浏览器不支持剪贴板', true);
    });
  }

  renderFields();
  if (it.id === 'mb-net' || it.id === 'mb-lefse') {
    mbBackendStatus().then((st) => {
      const chip = $('#mb-backend-chip');
      if (!chip) return;
      chip.className = 'chip ' + (st.numpy ? 'ok' : 'warn');
      chip.textContent = st.numpy ? '后端可用 · SPIEC-EASI / LinDA' : '后端未就绪（缺 numpy）';
      chip.title = (st.notes || []).join(' ');
    });
  }
  paintOut('<div class="card figempty"><b>右侧出结果</b><div class="sub" style="margin-top:6px">'
    + '先载数据 → 确认分组 → 点「生成结果」。首次可先点「用示例数据」确认图形样式，再换自己的表。</div></div>');
};

/* ============================ 参数中文名 ============================ */
const MB_SELECT_LABELS = {
  bray: 'Bray-Curtis（推荐）',
  jaccard: 'Jaccard（只看有无）',
  phylum: '门 Phylum',
  class: '纲 Class',
  order: '目 Order',
  family: '科 Family',
  genus: '属 Genus',
  otu: 'OTU / ASV',
  shannon: 'Shannon',
  simpson: 'Simpson',
  chao1: 'Chao1',
  observed: 'Observed（实测 OTU 数）',
  pielou: 'Pielou 均匀度',
  frontend: '前端 Spearman（快）',
  backend: '后端 SPIEC-EASI-MB（稳，推荐投稿）',
  linda: 'LinDA（后端，CLR + 线性模型）',
  lefse: 'LEfSe-like（前端，快速筛选）',
};

/* ============================ 后端方法 ============================ */
/* 两个后端调用都走 /api/microbiome：前端把内存表直接发过去，省一次上传；
 * 返回的是与前端同构的结果（图 + 表 + 图注），页面无需区分来源。 */
function mbBackendNetwork(p) {
  const body = mbPayload({
    topN: p.topN || 30,
    subsamples: 10,
    threshold: p.minR == null ? 0.6 : p.minR,
    lambda_scale: 0.3,
    seed: 2026,
    minPrev: 0.1,
  });
  return api('/api/microbiome/network', { method: 'POST', body: JSON.stringify(body) })
    .then((res) => {
      const nodes = res.nodes.map((n, i) => ({
        id: n.id, f: i, degree: n.degree, phylum: n.phylum, mean: n.mean_rel,
      }));
      // figNetwork 的边用节点的局部下标索引，这里必须与 nodes 的 f 对齐
      const edges = res.edges.map((e) => ({ a: e.a, b: e.b, r: e.weight }));
      const net = { nodes, edges, minR: res.params.threshold };
      const table = {
        columns: ['节点 A', '节点 B', '权重', '稳定性'],
        rows: res.edges.slice(0, 80).map((e) => ({
          '节点 A': nodes[e.a] ? nodes[e.a].id : e.a,
          '节点 B': nodes[e.b] ? nodes[e.b].id : e.b,
          权重: e.weight.toFixed(3),
          稳定性: e.stability.toFixed(2),
        })),
      };
      return {
        svg: MBEngine.figNetwork(net),
        table,
        caption: '共现网络（' + res.method + '）：Top ' + res.params.topN + ' 物种、稳定性阈值 '
          + res.params.threshold + '、λ 系数 ' + res.params.lambda_scale
          + '；节点 ' + nodes.length + '、边 ' + edges.length + '（n = ' + res.n_samples + '，耗时 '
          + res.elapsed + 's）。',
        note: '权重是标准化偏回归系数的双向均值；稳定性 = 半样本重抽中该边被同时选中的比例（'
          + res.stability + ' 为整图一致性）。' + (res.notes || []).join(' '),
      };
    })
    .catch((e) => {
      throw new Error('后端 SPIEC-EASI 失败：' + e.message + '（可在「计算方法」里切回前端 Spearman）');
    });
}

function mbBackendLinda(p) {
  const ref = (MB.levels && MB.levels[0]) || null;
  const body = mbPayload({
    reference: ref,
    minPrev: 0.1,
    minRel: p.minRel == null ? 0.001 : p.minRel,
  });
  return api('/api/microbiome/linda', { method: 'POST', body: JSON.stringify(body) })
    .then((res) => {
      const alpha = p.alpha == null ? 0.05 : p.alpha;
      const sig = res.rows.filter((r) => r.q <= alpha);
      const rows = sig.length ? sig : res.rows.slice(0, 20);
      const lf = {
        rows: rows.map((r) => ({ taxon: r.taxon, group: r.group, effect: r.log2fc, p: r.q })),
        levels: res.levels,
      };
      return {
        svg: MBEngine.figLefse(lf, { xlab: 'log2 倍数变化（相对参照组 ' + res.reference + '）' }),
        table: {
          columns: ['分类单元', '组', 'log2FC', 'p', 'q (FDR)', '平均相对丰度'],
          rows: rows.map((r) => ({
            分类单元: r.taxon,
            组: r.group,
            log2FC: r.log2fc.toFixed(2),
            p: r.p < 0.001 ? '<0.001' : r.p.toFixed(4),
            'q (FDR)': r.q < 0.001 ? '<0.001' : r.q.toFixed(4),
            平均相对丰度: (r.mean_rel * 100).toFixed(3) + '%',
          })),
        },
        caption: 'LinDA（参照组 ' + res.reference + '，CLR + 线性模型 + BH-FDR）：检验 '
          + res.n_features_tested + ' 个特征，q ≤ ' + alpha + ' 命中 ' + sig.length
          + ' 个分类单元（图显示前 ' + Math.min(rows.length, 20) + ' 个）。',
        note: (res.notes || []).join(' ') + ' 与官方 LinDA 的数值不会完全一致，'
          + '方法学描述请按「CLR + 线性模型 + BH」写，并同时报告效应量与 q 值。',
      };
    })
    .catch((e) => {
      throw new Error('后端 LinDA 失败：' + e.message + '（可在「方法」里切回 LEfSe-like）');
    });
}

/* ============================ 运行分派 ============================ */
/* 每个函数返回 {svg?, table?, caption, note}，页面只负责摆位与下载。 */
const RUNNERS = {
  'mb-filter'(p) {
    const t = MB.table;
    const r = MBEngine.filterFeatures(t, {
      minPrev: p.minPrev == null ? 0.2 : p.minPrev,
      minRel: p.minRel == null ? 0.0001 : p.minRel,
    });
    const table = {
      columns: ['项目', '特征数'],
      rows: [
        { 项目: '过滤前', 特征数: r.summary.before },
        { 项目: '保留', 特征数: r.summary.after },
        { 项目: '剔除', 特征数: r.summary.dropped },
        { 项目: '保留比例', 特征数: (r.summary.after / r.summary.before * 100).toFixed(1) + '%' },
      ],
    };
    return {
      svg: MBEngine.figBars([
        { label: '保留', value: r.summary.after, color: '#55A868' },
        { label: '剔除', value: r.summary.dropped, color: '#C44E52' },
      ], { ylab: 'OTU 数', w: 460, h: 300 }),
      table,
      caption: 'OTU 筛选：检出比例 ≥ ' + (p.minPrev == null ? 0.2 : p.minPrev)
        + '、平均相对丰度 ≥ ' + (p.minRel == null ? 0.0001 : p.minRel)
        + '；保留 ' + r.summary.after + ' / ' + r.summary.before + ' 个特征。',
      note: '过滤后的表不会覆盖原始数据，后续分析仍用完整表——需要「过滤 → 下游」串联时，'
        + '请把过滤后的表导出（CSV）再重新载入，这样每一步都可复现。',
    };
  },

  'mb-rarefy'(p) {
    const t = MB.table;
    const depth = p.depth == null || p.depth <= 0 ? 0 : Math.round(p.depth);
    const r = MBEngine.rarefy(t, { depth, seed: p.seed == null ? 42 : p.seed });
    const table = {
      columns: ['样本', '分组', '抽平前深度', '抽平后深度'],
      rows: t.samples.map((s, i) => ({
        样本: s, 分组: MB.groups[s] || 'NA',
        抽平前深度: Math.round(r.depthBefore[i]), 抽平后深度: r.target,
      })),
    };
    return {
      svg: MBEngine.figBars(t.samples.map((s, i) => ({
        label: s, value: Math.round(r.depthBefore[i]),
        color: r.depthBefore[i] === r.target ? '#C44E52' : '#4C72B0',
      })), { ylab: '测序深度（reads）', w: Math.max(520, t.samples.length * 34), h: 300 }),
      table,
      caption: '抽平至 ' + r.target + ' reads/样本（随机种子 ' + (p.seed == null ? 42 : p.seed)
        + '）；红色柱为深度最低、决定抽平深度的样本。',
      note: '抽平会丢弃深度高于阈值的序列。近年的建议是：α/β 多样性尽量用不抽平的稀释方法，'
        + '抽平结果作为敏感性分析一并报告。',
    };
  },

  'mb-sim'(p) {
    const d = MBEngine.distance(MB.table, p.metric);
    // 相似度 = 1 − 距离；画相似度更符合「相似丰度计算」的直觉
    const sim = d.D.map((row) => row.map((v) => 1 - v));
    return {
      svg: MBEngine.figBetaHeat({ D: sim, metric: '1 − ' + d.metric }, MB.table.samples, MB.groups,
        { levels: MB.levels, title: '1 − ' + d.metric + ' 相似度（UPGMA 排序）' }),
      caption: '样本间 ' + d.metric + ' 相似度矩阵（1 − 距离），UPGMA 排序，顶部色条为分组。',
      note: '颜色越深表示越相似。先看分组色条是否与聚类块对齐，再看组内是否有明显离群样本——'
        + '离群样本往往提示采样或测序批次问题。',
    };
  },

  'mb-tree-rect'(p) { return mbTreeResult(p, false, false); },
  'mb-tree-circ'(p) { return mbTreeResult(p, true, false); },
  'mb-tree-rect-group'(p) { return mbTreeResult(p, false, true); },
  'mb-tree-circ-group'(p) { return mbTreeResult(p, true, true); },

  'mb-stack'(p) {
    const comp = MBEngine.composition(MB.table, p.level || 'phylum', { topN: p.topN || 8 });
    const levelCn = { phylum: '门', class: '纲', order: '目', family: '科', genus: '属', otu: 'OTU' }[p.level || 'phylum'];
    return {
      svg: MBEngine.figComposition(comp, MB.table.samples, MB.groups),
      caption: '物种组成（' + levelCn + '水平，Top ' + (p.topN || 8) + ' + Other）；n = '
        + MB.table.nS + ' 个样本，按分组排列。',
      note: 'Other 的比例随 Top N 变化，写图注时要说明 N。若某组被 Other 主导，'
        + '说明该组存在未注释或低丰度菌群集中，需要回到注释表查原因。',
    };
  },

  'mb-rank'(p) {
    const r = MBEngine.rankAbundance(MB.table, MB.groups);
    return {
      svg: MBEngine.figRank(r),
      caption: '丰度等级曲线（组内均值，纵轴 log10 相对丰度 %），共 ' + r.curves.length + ' 组。',
      note: '曲线越平缓，群落越均匀；右端拖得越长，稀有 OTU 越多。组间比较时注意：'
        + '抽平与否会改变尾部形状。',
    };
  },

  'mb-flower'(p) {
    const f = MBEngine.flower(MB.table, MB.groups);
    const table = {
      columns: ['分组', '检出 OTU', '特有 OTU', '与其他组共享', '核心 OTU'],
      rows: f.perGroup.map((g) => ({
        分组: g.group, '检出 OTU': g.total, '特有 OTU': g.unique, 与其他组共享: g.shared, '核心 OTU': g.core,
      })),
    };
    return {
      svg: MBEngine.figFlower(f),
      table,
      caption: '花瓣图：核心 OTU ' + f.core + ' 个（' + f.levels.length + ' 组全部检出），'
        + '各组特有 ' + f.perGroup.map((g) => g.group + ' ' + g.unique).join('、') + ' 个。',
      note: '「检出」= 该组至少 1 个样本计数 > 0。若样本量差异大，特有 OTU 数会被样本多的组高估，'
        + '报告时建议同时给出检出率（%）。',
    };
  },

  'mb-core'(p) {
    const f = MBEngine.flower(MB.table, MB.groups);
    const rel = MBEngine.relAbund(MB.table);
    const rows = [];
    MB.table.ids.forEach((id, fi) => {
      const inAll = MB.table.samples.every((s, si) => MB.table.mat[fi][si] > 0);
      if (!inAll) return;
      rows.push({
        OTU: id,
        分类: MB.table.taxa[fi] || '—',
        平均相对丰度: MBEngine.mean(rel[fi]),
      });
    });
    rows.sort((a, b) => b.平均相对丰度 - a.平均相对丰度);
    const table = {
      columns: ['OTU', '分类', '平均相对丰度'],
      rows: rows.map((r) => ({
        OTU: r.OTU, 分类: r.分类, 平均相对丰度: (r.平均相对丰度 * 100).toFixed(3) + '%',
      })),
    };
    return {
      table,
      caption: '核心 OTU 清单：' + MB.table.nS + ' 个样本全部检出，共 ' + rows.length + ' 条。',
      note: '这是最严格的核心定义（100% 样本检出）。临床队列常放宽到 ≥80%，'
        + '若采用其它阈值，请在方法里写明并同时报告检出率。',
    };
  },

  'mb-alpha-table'(p) {
    const a = MBEngine.alpha(MB.table, MB.groups);
    const table = {
      columns: ['样本', '分组', '深度', 'Observed', 'Shannon', 'Simpson', 'Chao1', 'Pielou', "Good's coverage"],
      rows: a.map((r) => ({
        样本: r.sample, 分组: r.group, 深度: r.depth, Observed: r.observed,
        Shannon: r.shannon.toFixed(3), Simpson: r.simpson.toFixed(3), Chao1: Math.round(r.chao1),
        Pielou: r.pielou.toFixed(3), "Good's coverage": (r.goods * 100).toFixed(2) + '%',
      })),
    };
    return {
      table,
      caption: 'α 多样性指数（逐样本，Shannon 用自然对数），共 ' + a.length + ' 个样本。',
      note: 'Chao1 是丰富度估计，样本深度差异大时可比性差；Good’s coverage < 0.95 通常提示测序深度不足。'
        + '组间比较建议用秩和检验，不要把指数当正态变量直接 t 检验。',
    };
  },

  /* mb-alpha-box 已改成独立工具页（Pages.tool_alphabox：8 个指标的箱线 + 散点 +
   * 回归趋势 + 组间检验，吃的是指标表而不是 OTU 表），旧 runner 会遮蔽新页面，删掉。 */

  /* mb-beta-heat 已改成独立工具页（Pages.tool_betaheat：OTU × 样本丰度热图 + 两侧聚类 +
   * 三张表），这里的旧 runner 会遮蔽新页面，所以删掉。距离矩阵热图仍可在「相似丰度计算」里看。 */

  'mb-beta-bar'(p) {
    const d = MBEngine.distance(MB.table, p.metric);
    const rows = MB.levels.map((g) => {
      const idx = MB.table.samples.map((s, i) => (MB.groups[s] || 'NA') === g ? i : -1).filter((i) => i >= 0);
      const vals = [];
      for (let a = 0; a < idx.length; a++) {
        for (let b = a + 1; b < idx.length; b++) vals.push(d.D[idx[a]][idx[b]]);
      }
      return { group: g, n: idx.length, mean: vals.length ? MBEngine.mean(vals) : NaN };
    }).filter((r) => r.n >= 2);
    if (!rows.length) throw new Error('每组至少需要 2 个样本才能算组内距离');
    return {
      svg: MBEngine.figBars(rows.map((r) => ({ label: r.group + ' (n=' + r.n + ')', value: r.mean })),
        { ylab: '组内平均 ' + d.metric + ' 距离', w: 520, h: 320 }),
      table: {
        columns: ['分组', '样本数', '组内平均距离'],
        rows: rows.map((r) => ({ 分组: r.group, 样本数: r.n, 组内平均距离: r.mean.toFixed(4) })),
      },
      caption: '各组内样本两两 ' + d.metric + ' 距离的均值；数值越大表示组内个体差异越大。',
      note: '组内离散度差异本身会影响 PERMANOVA 的结论（方差不齐时 F 检验偏乐观）。'
        + '若某组明显更分散，建议补做 betadisper（后端）并在讨论里说明。',
    };
  },

  /* mb-pcoa 已改成独立工具页（Pages.tool_pcoa：丰度表 / 距离矩阵两种输入 +
   * 置信椭圆），旧 runner 会被遮蔽，删掉。 */
  /* mb-pcoa-perm 已改成独立工具页（Pages.tool_pcoacen：质心 PCoA + 置信椭圆 +
   * PERMANOVA，吃两张表），这里的旧 runner 会被遮蔽，删掉。 */

  'mb-anosim'(p) {
    const d = MBEngine.distance(MB.table, p.metric);
    const an = MBEngine.anosim(d.D, MB.groups, { samples: MB.table.samples, perms: p.perms || 999, seed: 11 });
    return {
      table: {
        columns: ['项目', '数值'],
        rows: [
          { 项目: 'R 统计量', 数值: an.R.toFixed(3) },
          { 项目: 'p 值', 数值: an.p.toFixed(3) },
          { 项目: '置换次数', 数值: an.perms },
          { 项目: '分组数', 数值: MB.levels.length },
        ],
      },
      caption: 'ANOSIM（' + d.metric + '）：R = ' + an.R.toFixed(3) + '，p = ' + an.p.toFixed(3)
        + '，' + an.perms + ' 次置换。',
      note: 'R > 0.5 通常认为组间分离明显，R < 0.25 表示几乎无区分。ANOSIM 对组内离散度差异敏感，'
        + 'PERMANOVA 更稳健；两者结论不一致时，先查组内方差是否齐。',
    };
  },

  'mb-adonis'(p) {
    const d = MBEngine.distance(MB.table, p.metric);
    const pm = MBEngine.permanova(d.D, MB.groups, { samples: MB.table.samples, perms: p.perms || 999, seed: 7 });
    return {
      table: {
        columns: ['来源', '自由度', '平方和', 'R²', '伪 F', 'p'],
        rows: [
          {
            来源: '分组', 自由度: pm.dfAmong, 平方和: pm.ssAmong.toFixed(3),
            'R²': pm.r2.toFixed(3), 伪F: pm.F.toFixed(3), p: pm.p.toFixed(3),
          },
          { 来源: '残差', 自由度: pm.dfWithin, 平方和: pm.ssWithin.toFixed(3), 'R²': (1 - pm.r2).toFixed(3), 伪F: '—', p: '—' },
          { 来源: '总计', 自由度: pm.dfAmong + pm.dfWithin, 平方和: pm.ssTotal.toFixed(3), 'R²': '1.000', 伪F: '—', p: '—' },
        ],
      },
      caption: 'PERMANOVA（' + d.metric + '）：F = ' + pm.F.toFixed(3) + '，R² = ' + pm.r2.toFixed(3)
        + '，p = ' + pm.p.toFixed(3) + '，' + pm.perms + ' 次置换。',
      note: '这是单因子设计。有多因子或需要协变量调整时，请用后端 adonis2 并报告边际检验（by="margin"）结果，'
        + '否则 R² 会因变量顺序不同而变化。',
    };
  },

  'mb-net'(p) {
    if (p.engine === 'backend') return mbBackendNetwork(p);

    const net = MBEngine.network(MB.table, MB.groups, {
      topN: p.topN || 30, minR: p.minR == null ? 0.6 : p.minR,
      alpha: p.alpha == null ? 0.05 : p.alpha, maxEdges: 150,
    });
    const table = {
      columns: ['节点 A', '节点 B', 'Spearman r', 'p'],
      rows: net.edges.slice(0, 60).map((e) => ({
        '节点 A': MB.table.ids[e.a], '节点 B': MB.table.ids[e.b],
        'Spearman r': e.r.toFixed(3), p: e.p < 0.001 ? '<0.001' : e.p.toFixed(4),
      })),
    };
    return {
      svg: MBEngine.figNetwork(net),
      table,
      caption: '共现网络（前端 Spearman）：Top ' + (p.topN || 30) + ' 物种、|r| ≥ '
        + (p.minR == null ? 0.6 : p.minR) + '、p < ' + (p.alpha == null ? 0.05 : p.alpha)
        + '；节点 ' + net.nodes.length + '、边 ' + net.edges.length + '（n = ' + MB.table.nS + ' 个样本）。',
      note: '红色边正相关、蓝色负相关；节点大小按连接度。样本数 < 15 时相关极不稳定，'
        + '投稿建议改用「后端 SPIEC-EASI-MB」：它做 CLR 变换与半样本稳定性筛选，'
        + '能压掉一部分假阳性。这里的边始终是关联，不是互作证据。',
    };
  },

  'mb-lefse'(p) {
    if (p.method === 'linda') return mbBackendLinda(p);

    const res = MBEngine.lefse(MB.table, MB.groups, {
      alpha: p.alpha == null ? 0.05 : p.alpha,
      minEffect: p.minEffect == null ? 1 : p.minEffect,
      minRel: p.minRel == null ? 0.001 : p.minRel,
    });
    const table = {
      columns: ['分类单元', '富集组', '效应量', 'KW p', '平均相对丰度'],
      rows: res.rows.map((r) => ({
        分类单元: r.taxon, 富集组: r.group, 效应量: r.effect.toFixed(2),
        'KW p': r.p < 0.001 ? '<0.001' : r.p.toFixed(3),
        平均相对丰度: (r.meanRel * 100).toFixed(3) + '%',
      })),
    };
    return {
      svg: MBEngine.figLefse(res),
      table,
      caption: 'LEfSe-like 分析：Kruskal-Wallis p ≤ ' + (p.alpha == null ? 0.05 : p.alpha)
        + ' 且 log10 均值比 ≥ ' + (p.minEffect == null ? 1 : p.minEffect) + '，命中 ' + res.rows.length + ' 个分类单元。',
      note: '这是简化实现（KW + 均值比效应量），不是官方 LEfSe 的 LDA 分数。方向可用于筛选候选菌，'
        + '但效应量数值不要与文献里的 LDA 分值直接比较；投稿建议切到「LinDA（后端）」。',
    };
  },

  'mb-mantel'(p) {
    if (!MB.env) throw new Error('先载入环境因子表');
    const fac = p.env || MB.env.factors[0];
    if (!fac) throw new Error('环境表里没有可用因子');
    const d = MBEngine.distance(MB.table, p.metric);
    const vals = MB.env.values[fac];
    const De = vals.map((a) => vals.map((b) => Math.abs(a - b)));
    if (vals.some((v) => !isFinite(v))) throw new Error('因子 ' + fac + ' 存在非数值');
    const mt = MBEngine.mantel(d.D, De, { perms: p.perms || 999, seed: 23 });

    // 距离-距离散点，便于判断关系是否单调
    const xs = [], ys = [];
    for (let i = 0; i < d.D.length; i++) {
      for (let j = i + 1; j < d.D.length; j++) { xs.push(De[i][j]); ys.push(d.D[i][j]); }
    }
    return {
      svg: MBEngine.figScatterFit(xs, ys, {
        xlab: '|Δ' + fac + '|（环境距离）', ylab: d.metric + ' 群落距离', p: mt.p.toFixed(3),
      }),
      table: {
        columns: ['项目', '数值'],
        rows: [
          { 项目: '环境因子', 数值: fac },
          { 项目: 'Mantel r', 数值: mt.r.toFixed(3) },
          { 项目: 'p 值', 数值: mt.p.toFixed(3) },
          { 项目: '置换次数', 数值: mt.perms },
          { 项目: '样本数', 数值: MB.table.nS },
        ],
      },
      caption: 'Mantel 检验：' + d.metric + ' 群落距离 vs |Δ' + fac + '|，r = ' + mt.r.toFixed(3)
        + '，p = ' + mt.p.toFixed(3) + '（' + mt.perms + ' 次置换）。',
      note: '单因子用欧氏距离，等价于 |Δ|。多因子建议先做 PCA 取前几轴再算距离，避免量纲主导。'
        + 'r 不大但 p 显著时，别过度解释——群落距离还受未测因子影响。',
    };
  },

  'mb-env-heat'(p) {
    if (!MB.env) throw new Error('先载入环境因子表');
    const ec = MBEngine.envCorrelation(MB.table, MB.env, { topN: p.topN || 12 });
    return {
      svg: MBEngine.figEnvHeat(ec),
      table: {
        columns: ['物种'].concat(ec.factors),
        rows: ec.rows.map((r) => {
          const o = { 物种: r.name };
          r.cells.forEach((c, i) => { o[ec.factors[i]] = c.r.toFixed(3) + (c.p < 0.05 ? '*' : ''); });
          return o;
        }),
      },
      caption: 'Top ' + (p.topN || 12) + ' 物种与环境因子的 Spearman 相关（* p < 0.05，Fisher z 近似）。',
      note: '红色正相关、蓝色负相关，颜色深浅表示强度。p 值用正态近似，小样本偏乐观；'
        + '多因子同时比较时建议 BH 校正后再标星。',
    };
  },

  /* mb-plsda 已改成独立工具页（Pages.tool_mbplsda：两张表 + 预处理选择 +
   * 得分图/解释率/R²Y/置换检验/VIP），旧 runner 会被遮蔽，删掉。 */
};

/* 树：矩形/环形 × 是否按分组着色，共用一套渲染 */
function mbTreeResult(p, circular, grouped) {
  const tree = MBEngine.parseNewick(MB.newick);
  const lay = MBEngine.treeLayout(tree);
  const names = lay.leaves.map((l) => l.name);
  // 树的分组只能从叶节点名推，不能借用 OTU 表的样本分组
  const derived = MBEngine.deriveGroups(names);
  const map = grouped ? derived.groups : {};
  const tLevels = grouped ? derived.levels : [];
  const colorOf = (name) => {
    if (!grouped) return '#4C72B0';
    const g = map[name] || 'NA';
    return MBEngine.PAL[Math.max(0, tLevels.indexOf(g)) % MBEngine.PAL.length];
  };
  return {
    svg: MBEngine.figTree(tree, { circular, colorOf, title: circular ? '环形系统发育树' : '矩形系统发育树' }),
    table: {
      columns: ['叶节点', '分组', '累计分支长度'],
      rows: lay.leaves.map((l) => ({
        叶节点: l.name, 分组: grouped ? (map[l.name] || 'NA') : '—', 累计分支长度: l.x.toFixed(4),
      })),
    },
    caption: (circular ? '环形' : '矩形') + '系统发育树：' + lay.nLeaves + ' 个叶节点，'
      + (grouped ? '按叶节点名前缀着色。' : '单色显示。'),
    note: grouped
      ? '分组来自叶节点名的前缀（去掉末尾数字）。颜色只表示命名归类，不代表分支支持度；'
        + '如需 bootstrap 值，请在 Newick 的内部节点名里保留并另做标注。'
      : '本页只做可视化，不做建树与枝长校正。树文件来自 IQ-TREE / FastTree / RAxML 等工具。',
  };
}

/* 示例表 → 文本：让「转置」开关和重新解析走同一条路径 */
function mbTableToText(t) {
  const lines = [['OTU ID', 'Taxonomy'].concat(t.samples).join('\t')];
  t.ids.forEach((id, i) => {
    lines.push([id, t.taxa[i] || ''].concat(t.mat[i]).join('\t'));
  });
  return lines.join('\n');
}
