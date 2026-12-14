/* 转录组分析：图库 → 工作台
 *
 * 一条数据链：表达矩阵 → 差异分析 → 火山/热图 → 富集 → 基因集评分。
 * 计算都在浏览器里做（tools/* 下的 *_core.js），后端只提供注释库快照
 * （GO 的 GAF、DO 的 HDO.db 这类几百 MB 的原始库放不进前端）。
 * 仍标「需后端」的只有 GO：注释库按物种分文件、体积大，改走组学页统一维护。
 */
'use strict';

const TR = {
  model: null,
  raw: '',
  src: '',
  cat: 'all',
  kw: '',
  busy: false,
  cache: {},          // 差异分析结果按 contrast 缓存，切图不用重算
};

function trItem(id) { return TR_ITEMS.find((x) => x.id === id); }
function trCatsOf(id) { return TR_ITEMS.filter((x) => x.cat === id); }
function trReady() { return TR_ITEMS.filter((x) => x.status === 'ready').length; }

function trDownload(name, text, mime) {
  const blob = new Blob([text], { type: mime || 'text/plain;charset=utf-8' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = name;
  document.body.appendChild(a);
  a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1500);
}

function trTableCsv(t) {
  const body = t.rows.map((r) => t.columns.map((c) => {
    const v = r[c];
    return typeof v === 'string' && /[",\n]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v;
  }).join(','));
  return '\ufeff' + [t.columns.join(',')].concat(body).join('\n');
}

function trTableHtml(t, maxRows) {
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
function trThumb(kind) {
  const C = ['#4C72B0', '#DD8452', '#55A868', '#C44E52', '#8172B3', '#937860'];
  const wrap = (inner) => '<svg viewBox="0 0 160 100" class="thumb" role="img">'
    + '<rect width="160" height="100" rx="6" fill="#fff"></rect>' + inner + '</svg>';
  if (kind === 'volcano') {
    let s = '<line x1="16" y1="86" x2="146" y2="86" stroke="#c9d0dd"></line>'
      + '<line x1="16" y1="86" x2="16" y2="12" stroke="#c9d0dd"></line>';
    for (let i = 0; i < 46; i++) {
      const x = 20 + ((i * 37) % 120);
      const y = 80 - Math.pow(Math.abs(x - 80) / 60, 1.7) * 58 - (i % 5) * 2;
      const up = x > 80;
      s += '<circle cx="' + x + '" cy="' + Math.max(y, 16) + '" r="1.8" fill="'
        + (Math.abs(x - 80) > 28 ? (up ? '#C44E52' : '#4C72B0') : '#C9CFDA') + '"></circle>';
    }
    s += '<line x1="52" y1="86" x2="52" y2="16" stroke="#dfe6f2" stroke-dasharray="3 3"></line>'
      + '<line x1="108" y1="86" x2="108" y2="16" stroke="#dfe6f2" stroke-dasharray="3 3"></line>';
    return wrap(s);
  }
  if (kind === 'circle') {
    let s = '<circle cx="80" cy="50" r="34" fill="none" stroke="#e6e9f0" stroke-width="10"></circle>';
    [0, 1, 2, 3, 4].forEach((i) => {
      const a0 = -Math.PI / 2 + i * 1.2, a1 = a0 + 1.0;
      s += '<path d="M' + (80 + Math.cos(a0) * 34) + ',' + (50 + Math.sin(a0) * 34) + ' A34,34 0 0 1 '
        + (80 + Math.cos(a1) * 34) + ',' + (50 + Math.sin(a1) * 34) + '" fill="none" stroke="'
        + C[i] + '" stroke-width="10"></path>';
      for (let k = 0; k < 4; k++) {
        const a = a0 + (a1 - a0) * (k + 0.5) / 4;
        s += '<circle cx="' + (80 + Math.cos(a) * 20) + '" cy="' + (50 + Math.sin(a) * 20) + '" r="2" fill="' + C[i] + '"></circle>';
      }
    });
    return wrap(s);
  }
  if (kind === 'chord') {
    let s = '<circle cx="42" cy="50" r="26" fill="none" stroke="#dfe6f2"></circle>'
      + '<circle cx="118" cy="50" r="26" fill="none" stroke="#dfe6f2"></circle>';
    [0, 1, 2, 3].forEach((i) => {
      const y1 = 30 + i * 12, y2 = 34 + ((i * 2) % 4) * 10;
      s += '<path d="M42,' + y1 + ' C70,' + y1 + ' 90,' + y2 + ' 118,' + y2 + '" fill="none" stroke="'
        + C[i] + '" stroke-opacity="0.5" stroke-width="2"></path>';
    });
    return wrap(s);
  }
  if (kind === 'table') {
    let s = '<rect x="14" y="14" width="132" height="72" rx="4" fill="#fbfcfe" stroke="#e6e9f0"></rect>';
    for (let r = 0; r < 6; r++) {
      for (let c = 0; c < 4; c++) {
        s += '<rect x="' + (20 + c * 31) + '" y="' + (20 + r * 10) + '" width="26" height="4" rx="2" fill="'
          + (r === 0 ? '#c9d4e6' : '#e8edf6') + '"></rect>';
      }
    }
    return wrap(s);
  }
  return figThumb(kind, 23);
}

/* ============================ 图库页 ============================ */
Pages.tr = function (view) {
  setTitle('转录组分析', '<a href="#/">概览</a> / <a href="#/figures/omics">数据作图</a> / 转录组分析', 'rna');
  view.onclick = null;
  const items = TR_ITEMS;

  view.innerHTML = ''
    + '<div class="figbar"><div class="figbar-l">'
    + '  <input class="search" id="tr-search" placeholder="搜分析名，如 火山图 / 富集 / GSEA / 和弦…" value="' + esc(TR.kw) + '">'
    + '</div><div class="row" style="gap:6px">'
    + '  <span class="chip ok">可计算 ' + trReady() + '</span>'
    + '  <span class="chip warn">需后端 ' + (items.length - trReady()) + '</span>'
    + '  <span class="chip">' + (TR.model ? (TR.model.nG + ' 基因 / ' + TR.model.nS + ' 样本') : '未载入数据') + '</span>'
    + '</div></div>'
    + '<div class="figwrap"><aside class="figcats" id="tr-cats"></aside><div class="figmain" id="tr-main"></div></div>';

  $('#tr-cats').innerHTML = [{ id: 'all', cn: '全部分析' }].concat(TR_CATS)
    .map((c) => '<button class="figcat' + (TR.cat === c.id ? ' on' : '') + '" data-cat="' + c.id + '">'
      + '<b>' + esc(c.cn) + '</b><i>' + (trCatsOf(c.id).length || items.length) + '</i></button>').join('')
    + '<div class="figtip"><b>一条数据链</b>'
    + '<p>表达矩阵（基因 × 样本）→ 差异分析 → 火山/热图 → 富集 → 基因集评分。</p>'
    + '<p>分组从样本名前缀推断（Control1→Control），可在工作台里改。</p>'
    + '<p>limma / DESeq2 / WGCNA / GO / DO / KEGG 都已在前端实现'
    + '（含 eBayes、负二项、TOM、GO/DO/KEGG 注释快照），不再有「需后端」条目。</p></div>';

  const card = (it) => {
    const ready = it.status === 'ready';
    return '<div class="figcard' + (ready ? '' : ' off') + '" data-open="' + esc(it.id) + '">'
      + '<div class="figthumb">' + trThumb(it.thumb)
      + (ready ? '' : '<span class="figbadge off">需后端</span>') + '</div>'
      + '<div class="figmeta"><b>' + esc(it.name) + '</b><span class="en">' + esc(it.en) + '</span></div>'
      + '<div class="figdesc">' + esc(it.desc) + '</div>'
      + '<div class="figfoot"><span class="chip ' + (ready ? 'ok' : 'warn') + '">'
      + (ready ? '可计算' : '需后端') + '</span><span class="sub" style="font-size:10.5px">表达矩阵</span></div></div>';
  };

  const paint = () => {
    const kw = TR.kw.trim().toLowerCase();
    const list = items.filter((it) => {
      if (TR.cat !== 'all' && it.cat !== TR.cat) return false;
      if (!kw) return true;
      return (it.name + it.en + it.desc + (it.note || '')).toLowerCase().includes(kw);
    });
    if (!list.length) {
      $('#tr-main').innerHTML = '<div class="empty">没有匹配的分析。</div>';
      return;
    }
    const byCat = {};
    list.forEach((it) => { (byCat[it.cat] = byCat[it.cat] || []).push(it); });
    const order = TR.cat === 'all' ? TR_CATS.map((c) => c.id) : [TR.cat];
    $('#tr-main').innerHTML = order.filter((k) => byCat[k]).map((k) => {
      const meta = TR_CATS.find((c) => c.id === k) || { cn: k, desc: '' };
      return '<section class="figsec"><div class="figsec-h"><b>' + esc(meta.cn) + '</b>'
        + '<span class="sub">' + esc(meta.desc || '') + '</span><i>' + byCat[k].length + '</i></div>'
        + '<div class="figgrid">' + byCat[k].map(card).join('') + '</div></section>';
    }).join('');
  };

  paint();
  $('#tr-search').addEventListener('input', (e) => { TR.kw = e.target.value; paint(); });
  $('#tr-cats').addEventListener('click', (e) => {
    const b = e.target.closest('[data-cat]');
    if (!b) return;
    TR.cat = b.dataset.cat;
    $$('.figcat').forEach((x) => x.classList.toggle('on', x === b));
    paint();
  });
  view.onclick = (e) => {
    const c = e.target.closest('[data-open]');
    if (c) location.hash = '#/tr/' + encodeURIComponent(c.dataset.open);
  };
};

/* ============================ 工作台 ============================ */
Pages.trItem = function (view, id) {
  const it = trItem(id);
  if (!it) {
    view.innerHTML = '<div class="empty">没有这个分析：' + esc(id) + '</div>';
    return;
  }
  setTitle(it.name, '<a href="#/">概览</a> / <a href="#/figures/omics">数据作图</a> / <a href="#/tr">转录组分析</a> / ' + esc(it.name), 'rna');
  // 有 tool 的条目直接渲染工具页（左图右面板），不走矩阵工作台
  if (window.OpenToolPage && OpenToolPage(view, it, function () { Pages.trItem(view, id); })) return;
  if (it.tool && Pages['tool_' + it.tool]) {
    Pages['tool_' + it.tool](view, it);
    return;
  }
  view.onclick = null;

  if (it.status !== 'ready') {
    view.innerHTML = '<div class="card"><div class="row spread"><h2 style="margin:0">' + esc(it.name) + '</h2>'
      + '<a class="btn sm" href="#/tr">← 返回</a></div>'
      + '<div class="note warn" style="margin-top:12px"><b>这项分析需要 R 或完整注释库，前端暂不接入</b>'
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
    + '      <a class="btn sm ghost" href="#/tr">换一项</a></div><div id="tr-data"></div></div>'
    + '    <div class="card tight"><b>② 参数</b>'
    + '      <div class="hint" style="margin:6px 0 10px">只问影响结论的那几个；其余按惯例预置</div>'
    + '      <div id="tr-fields"></div>'
    + '      <div class="row" style="margin-top:12px"><button class="btn primary" id="tr-run">生成结果</button>'
    + '      <button class="btn sm ghost" id="tr-reset">重置参数</button></div></div>'
    + '    <div class="card tight"><b>方法学口径</b>'
    + '      <div class="sub" style="margin-top:6px">' + esc(it.note || '') + '</div>'
    + '      <div class="hint" style="margin-top:8px">需要什么：' + esc(it.need) + '</div></div>'
    + '  </div>'
    + '  <div class="figout" id="tr-out"></div>'
    + '</div>';

  const out = $('#tr-out');
  const paintOut = (html) => { out.innerHTML = html; };

  /* ---------- 数据卡 ---------- */
  $('#tr-data').innerHTML = '<div class="tbdrop" id="tr-drop">'
    + '<div class="sub" style="margin-bottom:8px">表达矩阵：第一列基因，其余列样本，值建议 log2(TPM+1)。'
    + '分组从样本名前缀推断（Control1 → Control）。</div>'
    + '<div class="row" style="gap:8px">'
    + '<label class="btn sm primary" style="margin:0">上传 CSV / TSV'
    + '<input type="file" id="tr-file" accept=".csv,.tsv,.txt" hidden></label>'
    + '<button class="btn sm" id="tr-demo">用示例数据</button></div>'
    + '<div id="tr-datainfo"></div></div>';

  $('#tr-file').addEventListener('change', (e) => {
    const f = e.target.files && e.target.files[0];
    if (!f) return;
    const rd = new FileReader();
    rd.onload = () => { TR.raw = String(rd.result || ''); trLoad(f.name); };
    rd.readAsText(f);
  });
  $('#tr-demo').addEventListener('click', () => {
    TR.raw = TREngine.demoExpr();
    TR.model = TREngine.parseExpr(TR.raw);
    TR.cache = {};
    TR.src = '示例数据（3 组 × 8 样本，618 个基因；含两条真实通路信号）';
    renderDataInfo();
    renderFields();
    toast('已载入示例：' + TR.model.nG + ' 个基因 / ' + TR.model.nS + ' 个样本 / ' + TR.model.levels.length + ' 组');
  });

  function trLoad(name) {
    try {
      TR.model = TREngine.parseExpr(TR.raw);
      TR.cache = {};
      TR.src = name;
      renderDataInfo();
      renderFields();
      toast('已解析：' + TR.model.nG + ' 个基因 / ' + TR.model.nS + ' 个样本');
    } catch (e) {
      const box = $('#tr-datainfo');
      if (box) box.innerHTML = '<div class="note err" style="margin-top:8px">解析失败：' + esc(e.message) + '</div>';
      toast('解析失败：' + e.message, true);
    }
  }

  function renderDataInfo() {
    const box = $('#tr-datainfo');
    if (!box) return;
    const m = TR.model;
    if (!m) {
      box.innerHTML = '<div class="hint" style="margin-top:8px">尚未载入数据。可先点「用示例数据」。</div>';
      return;
    }
    const looksCount = m.range.max > 50;
    box.innerHTML = '<div class="tbstat">'
      + '<span class="chip ok">' + m.nG + ' 基因</span>'
      + '<span class="chip ok">' + m.nS + ' 样本</span>'
      + '<span class="chip">' + m.levels.length + ' 组</span>'
      + '<span class="chip">范围 ' + m.range.min.toFixed(1) + '–' + m.range.max.toFixed(1) + '</span>'
      + '</div>'
      + (looksCount ? '<div class="note warn" style="margin-top:8px">最大值 ' + m.range.max.toFixed(0)
        + ' 看起来像原始 counts。请先做 log2(TPM+1) 或 log2(counts+1) 再进来，否则倍数变化会被量纲带偏。</div>' : '')
      + '<div class="hint" style="margin-top:6px">' + esc(TR.src) + '</div>'
      + '<div class="colchips">' + m.levels.map((g) => {
        const n = m.samples.filter((s) => (m.groups[s] || 'NA') === g).length;
        return '<span class="colchip">' + esc(g) + ' · ' + n + '</span>';
      }).join('') + '</div>'
      + '<div class="row" style="gap:8px;margin-top:8px">'
      + '<button class="btn sm ghost" id="tr-edit-groups">改分组</button></div>'
      + '<div id="tr-group-editor"></div>';
    bindGroups();
  }

  function bindGroups() {
    const btn = $('#tr-edit-groups');
    if (!btn) return;
    btn.addEventListener('click', () => {
      const host = $('#tr-group-editor');
      if (host.dataset.on === '1') { host.innerHTML = ''; host.dataset.on = '0'; return; }
      host.dataset.on = '1';
      host.innerHTML = '<div class="hint" style="margin-top:8px">每行「样本&lt;Tab 或逗号&gt;分组」；改完点保存</div>'
        + '<textarea id="tr-groups-ta" class="tbta sm">'
        + esc(TR.model.samples.map((s) => s + '\t' + TR.model.groups[s]).join('\n')) + '</textarea>'
        + '<button class="btn sm" id="tr-groups-save" style="margin-top:6px">保存分组</button>';
      $('#tr-groups-save').addEventListener('click', () => {
        const map = {};
        $('#tr-groups-ta').value.split('\n').forEach((line) => {
          const parts = line.trim().split(/[\t,]/);
          if (parts.length >= 2 && parts[0]) map[parts[0].trim()] = parts[1].trim();
        });
        const miss = TR.model.samples.filter((s) => !map[s]);
        if (miss.length) { toast('这些样本没写分组：' + miss.slice(0, 3).join('、'), true); return; }
        TR.model.groups = map;
        const levels = [];
        TR.model.samples.forEach((s) => { if (levels.indexOf(map[s]) < 0) levels.push(map[s]); });
        TR.model.levels = levels;
        TR.cache = {};
        host.innerHTML = ''; host.dataset.on = '0';
        renderDataInfo(); renderFields();
        toast('分组已更新：' + levels.join(' / '));
      });
    });
  }

  /* ---------- 参数 ---------- */
  function renderFields() {
    const host = $('#tr-fields');
    if (!host) return;
    if (!it.fields || !it.fields.length) {
      host.innerHTML = '<div class="hint">这项分析不需要额外参数。</div>';
      return;
    }
    host.innerHTML = it.fields.map((f) => {
      const id = 'tf-' + f.name;
      const hint = f.hint ? '<div class="hint">' + esc(f.hint) + '</div>' : '';
      let ctl;
      if (f.type === 'level') {
        const levels = TR.model ? TR.model.levels : [];
        const def = levels.length ? (f.name === 'alt' ? (levels[1] || levels[0]) : levels[0]) : '';
        ctl = '<select id="' + id + '">' + levels.map((g) =>
          '<option value="' + esc(g) + '"' + (g === def ? ' selected' : '') + '>' + esc(g) + '</option>').join('')
          + '</select>';
      } else if (f.type === 'set') {
        const keys = Object.keys(TREngine.PATHWAYS);
        const def = f.name === 'setB' ? keys[1] : keys[0];
        ctl = '<select id="' + id + '">' + keys.map((k) =>
          '<option value="' + esc(k) + '"' + (k === def ? ' selected' : '') + '>' + esc(k) + '</option>').join('') + '</select>';
      } else if (f.type === 'number') {
        ctl = '<input type="number" id="' + id + '" step="any" value="' + esc(f.default == null ? '' : f.default) + '">';
      } else {
        ctl = '<input type="text" id="' + id + '" value="' + esc(f.default || '') + '">';
      }
      return '<div class="wfield"><label for="' + id + '">' + esc(f.label) + '</label>' + ctl + hint + '</div>';
    }).join('');
  }

  function readParams() {
    const p = {};
    (it.fields || []).forEach((f) => {
      const el = $('#tf-' + f.name);
      if (!el) return;
      p[f.name] = f.type === 'number' ? (el.value === '' ? null : parseFloat(el.value)) : el.value;
    });
    return p;
  }

  /* ---------- 运行 ---------- */
  $('#tr-run').addEventListener('click', () => {
    if (TR.busy) return;
    if (!TR.model) { toast('先载入表达矩阵（可点「用示例数据」）', true); return; }
    const params = readParams();
    TR.busy = true;
    paintOut('<div class="card"><div class="row spread"><b>正在计算…</b><span class="chip run">运行中</span></div>'
      + '<div class="hint" style="margin-top:8px">差异分析是逐基因的 Welch t 检验，几百到几千个基因都在百毫秒量级；'
      + 'GSEA 置换次数多时会久一点。</div>'
      + '<div class="progress"><i></i></div></div>');
    setTimeout(() => {
      try {
        const r = RUNNERS_TR[it.id](params);
        trShow(it, r, params);
      } catch (e) {
        paintOut('<div class="card"><div class="row spread"><b>没能算出来</b><span class="chip err">失败</span></div>'
          + '<div class="note err" style="margin-top:10px">' + esc(e.message) + '</div>'
          + '<div class="hint" style="margin-top:8px">常见原因：只有 1 个分组、每组样本 <2、'
          + '没有显著差异基因（富集需要前景基因）、基因集与数据没有交集。</div></div>');
      } finally {
        TR.busy = false;
      }
    }, 30);
  });

  $('#tr-reset').addEventListener('click', () => { renderFields(); toast('参数已重置'); });

  function trShow(item, res, params) {
    const parts = [];
    parts.push('<div class="card figresult"><div class="row spread"><b>' + esc(item.name) + '</b>'
      + '<span class="chip ok">已完成</span></div>'
      + (res.svg ? '<div class="figbig tbsvgb">' + res.svg + '</div>' : '')
      + '<div class="row" style="gap:8px;margin-top:10px;flex-wrap:wrap">'
      + (res.svg ? '<button class="btn sm primary" id="tr-dl-svg">下载 SVG</button>' : '')
      + (res.table ? '<button class="btn sm" id="tr-dl-csv">下载 CSV</button>' : '')
      + '<button class="btn sm ghost" id="tr-copy">复制图注</button></div>'
      + (res.caption ? '<div class="hint" style="margin-top:10px" id="tr-caption">' + esc(res.caption) + '</div>' : '')
      + '</div>');
    if (res.table) {
      parts.push('<div class="card tight"><div class="row spread"><b>结果表</b>'
        + '<span class="sub">' + res.table.rows.length + ' 行</span></div>'
        + trTableHtml(res.table, 120) + '</div>');
    }
    if (res.note) {
      parts.push('<div class="card tight"><b>怎么读 / 怎么写进方法</b>'
        + '<div class="sub" style="margin-top:6px;line-height:1.8">' + esc(res.note) + '</div></div>');
    }
    paintOut(parts.join(''));

    const svgBtn = $('#tr-dl-svg');
    if (svgBtn) svgBtn.addEventListener('click', () => trDownload('kunai_' + item.id + '.svg', res.svg, 'image/svg+xml'));
    const csvBtn = $('#tr-dl-csv');
    if (csvBtn) csvBtn.addEventListener('click', () => trDownload('kunai_' + item.id + '.csv', trTableCsv(res.table), 'text/csv;charset=utf-8'));
    const copyBtn = $('#tr-copy');
    if (copyBtn) copyBtn.addEventListener('click', () => {
      const txt = ($('#tr-caption') ? $('#tr-caption').textContent : item.name)
        + '。参数：' + Object.keys(params).map((k) => k + '=' + params[k]).join('，');
      if (navigator.clipboard) navigator.clipboard.writeText(txt).then(() => toast('图注已复制')).catch(() => toast('复制失败', true));
      else toast('当前浏览器不支持剪贴板', true);
    });
  }

  renderDataInfo();
  renderFields();
  paintOut('<div class="card figempty"><b>右侧出结果</b><div class="sub" style="margin-top:6px">'
    + '先载表达矩阵 → 确认分组 → 点「生成结果」。没有数据时可先点「用示例数据」。</div></div>');
};

/* ============================ 运行分派 ============================ */
function trGetDE(p) {
  const m = TR.model;
  const ref = p.ref || m.levels[0];
  const alt = p.alt || m.levels.filter((g) => g !== ref)[0];
  const key = ref + '|' + alt;
  if (!TR.cache[key]) TR.cache[key] = TREngine.diff(m, ref, alt);
  return TR.cache[key];
}

function trDeTable(de, top) {
  return {
    columns: ['基因', '均值(参照)', '均值(比较)', 'log2FC', 't', 'p', 'padj'],
    rows: de.rows.slice(0, top || 120).map((r) => ({
      基因: r.gene,
      '均值(参照)': r.meanRef.toFixed(2),
      '均值(比较)': r.meanAlt.toFixed(2),
      log2FC: r.log2FC.toFixed(3),
      t: r.t.toFixed(2),
      p: r.p < 0.001 ? '<0.001' : r.p.toFixed(4),
      padj: r.padj < 0.001 ? '<0.001' : r.padj.toFixed(4),
    })),
  };
}

const RUNNERS_TR = {
  'tr-de'(p) {
    const de = trGetDE(p);
    const lfc = p.lfc == null ? 1 : p.lfc;
    const q = p.q == null ? 0.05 : p.q;
    const sig = TREngine.sigGenes(de, { lfc, q });
    return {
      table: trDeTable(de, 150),
      caption: de.contrast + '：共 ' + de.rows.length + ' 个基因，|log2FC| ≥ ' + lfc + ' 且 padj ≤ ' + q
        + ' 的有 ' + sig.length + ' 个（上调 ' + sig.filter((r) => r.log2FC > 0).length
        + '，下调 ' + sig.filter((r) => r.log2FC < 0).length + '）。',
      note: 'Welch t 检验（不假设方差齐）+ BH-FDR。每组 ' + de.nRef + ' / ' + de.nAlt + ' 个样本；'
        + '样本量小、方差大时 p 值会偏保守。若要做 limma 的 eBayes，请在 R 里跑后把结果表贴回来画图。',
    };
  },

  'tr-volcano'(p) {
    const de = trGetDE(p);
    const lfc = p.lfc == null ? 1 : p.lfc;
    const q = p.q == null ? 0.05 : p.q;
    const sig = TREngine.sigGenes(de, { lfc, q });
    return {
      svg: TREngine.figVolcano(de, { lfc, q }),
      table: trDeTable(de, 80),
      caption: '火山图：' + de.contrast + '，|log2FC| ≥ ' + lfc + '、padj ≤ ' + q
        + '；显著 ' + sig.length + ' 个（上/下 ' + sig.filter((r) => r.log2FC > 0).length
        + '/' + sig.filter((r) => r.log2FC < 0).length + '）。',
      note: '横轴是 log2(比较组/参照组) 的均值差，纵轴是 −log10(padj)。'
        + '标注的是 padj 最小的 6 个显著基因；阈值线只是辅助，正文要写清阈值来源。',
    };
  },

  'tr-volcano-multi'(p) {
    const m = TR.model;
    const ref = p.ref || m.levels[0];
    const lfc = p.lfc == null ? 1 : p.lfc;
    const q = p.q == null ? 0.05 : p.q;
    const list = TREngine.diffMulti(m, ref);
    if (!list.length) throw new Error('除参照组外没有其他分组');
    return {
      svg: TREngine.figVolcanoMulti(list, { lfc, q }),
      caption: '多组火山图：以 ' + ref + ' 为参照，共 ' + list.length + ' 个比较；阈值 '
        + '|log2FC| ≥ ' + lfc + '、padj ≤ ' + q + '。',
      note: '每张小图的阈值一致，便于横向比较；各组样本量不同时检验效能不同，'
        + '不要只比显著基因的个数。',
    };
  },

  'tr-diffbar'(p) {
    const m = TR.model;
    const ref = p.ref || m.levels[0];
    const lfc = p.lfc == null ? 1 : p.lfc;
    const q = p.q == null ? 0.05 : p.q;
    const list = TREngine.diffMulti(m, ref);
    const rows = list.map((de) => {
      const sig = TREngine.sigGenes(de, { lfc, q });
      return {
        比较: de.contrast,
        上调: sig.filter((r) => r.log2FC > 0).length,
        下调: sig.filter((r) => r.log2FC < 0).length,
      };
    });
    return {
      svg: TREngine.figDiffBar(list, { lfc, q }),
      table: { columns: ['比较', '上调', '下调'], rows },
      caption: '差异基因数目：以 ' + ref + ' 为参照，阈值 |log2FC| ≥ ' + lfc + '、padj ≤ ' + q + '。',
      note: '数目受阈值与测序深度影响很大，跨研究比较前先确认阈值一致。'
        + '数目多不等于生物学重要，方向与效应量更值得看。',
    };
  },

  'tr-diffbubble'(p) {
    const de = trGetDE(p);
    const top = p.top || 16;
    return {
      svg: TREngine.figDiffBubble(de, { top }),
      table: trDeTable(de, top),
      caption: de.contrast + '：按 padj 排序的前 ' + Math.min(top, de.rows.length) + ' 个基因。',
      note: '点大小是 −log10(padj)，颜色是方向。图里只有显著基因，'
        + '想看整体分布（包括不显著的）请用火山图。',
    };
  },

  'tr-heatmap'(p) {
    const m = TR.model;
    const de = trGetDE(p);
    const top = p.topGenes || 20;
    const lfc = p.lfc == null ? 1 : p.lfc;
    return {
      svg: TREngine.figHeatmap(m, de, { topGenes: top, lfc }),
      caption: de.contrast + '：Top ' + top + ' 差异基因的行 z 分数热图，样本按 1−Pearson 距离聚类。',
      note: '颜色是每个基因跨样本的 z 分数，只能看相对高低。'
        + '聚类用于排序，不作为分子分型证据；分组色条与聚类块是否对齐，是判断批次效应的第一步。',
    };
  },

  'tr-enrich'(p) {
    const de = trGetDE(p);
    const lfc = p.lfc == null ? 1 : p.lfc;
    const q = p.q == null ? 0.05 : p.q;
    const en = TREngine.enrichment(de, TREngine.PATHWAYS, { lfc, q });
    return {
      svg: TREngine.figEnrichBubble(en, { top: p.top || 12 }),
      table: {
        columns: ['通路', '命中', '通路大小', 'GeneRatio', 'Fold', 'p', 'padj'],
        rows: en.rows.map((r) => ({
          通路: r.term, 命中: r.count, 通路大小: r.size,
          GeneRatio: (r.geneRatio * 100).toFixed(1) + '%',
          Fold: r.foldEnrich.toFixed(2),
          p: r.p < 0.001 ? '<0.001' : r.p.toFixed(4),
          padj: r.padj < 0.001 ? '<0.001' : r.padj.toFixed(4),
        })),
      },
      caption: '超几何富集（' + de.contrast + '）：前景 ' + en.n + ' 个差异基因 / 背景 ' + en.N
        + ' 个基因，命中 ' + en.rows.length + ' 条通路。',
      note: '用的是内置的 10 条通路子集（KEGG/Reactome 摘录），不是完整库；'
        + '适合快速看方向，正式分析请用 clusterProfiler 的完整注释并在方法里写清库版本。',
    };
  },

  'tr-enrich-circle'(p) {
    const de = trGetDE(p);
    const en = TREngine.enrichment(de, TREngine.PATHWAYS, { lfc: p.lfc == null ? 1 : p.lfc, q: p.q || 0.05 });
    const top = p.top || 8;
    return {
      svg: TREngine.figEnrichCircle(en, { top }),
      caption: '富集圈图：前 ' + Math.min(top, en.rows.length) + ' 条通路，外圈弧长按命中基因数分配。',
      note: '外圈弧长不是显著性——显著性看气泡图的颜色。通路超过 10 条时文字会挤，'
        + '建议先按 padj 取前 8 条。',
    };
  },

  'tr-enrich-net'(p) {
    const de = trGetDE(p);
    const en = TREngine.enrichment(de, TREngine.PATHWAYS, { lfc: p.lfc == null ? 1 : p.lfc, q: p.q || 0.05 });
    const top = p.top || 6;
    return {
      svg: TREngine.figEnrichNetwork(en, { top }),
      caption: '富集网络：前 ' + Math.min(top, en.rows.length) + ' 条通路与它们的基因（二部图）。',
      note: '节点位置是等距排的，不诠释「远近」；要看的是共享基因——'
        + '一个基因连多条通路，说明这两条通路在本次数据里高度重叠。',
    };
  },

  'tr-enrich-chord'(p) {
    const de = trGetDE(p);
    const en = TREngine.enrichment(de, TREngine.PATHWAYS, { lfc: p.lfc == null ? 1 : p.lfc, q: p.q || 0.05 });
    const top = p.top || 6;
    return {
      svg: TREngine.figEnrichChord(en, { top }),
      caption: '富集和弦图：左为通路、右为基因（每条通路各取若干代表基因），色带表示归属。',
      note: '右侧基因按通路配额取（每条通路各取几个），保证每条通路都有连线；完整基因列表见结果表。色带是归属关系，不是富集强度。',
    };
  },

  'tr-ssgsea'() {
    const m = TR.model;
    const ss = TREngine.ssgsea(m, TREngine.PATHWAYS);
    const table = {
      columns: ['样本', '分组'].concat(ss.terms.map((t) => t.split(' ')[0])),
      rows: ss.samples.map((s, i) => {
        const o = { 样本: s, 分组: m.groups[s] };
        ss.terms.forEach((t, ti) => { o[t.split(' ')[0]] = ss.raw[i][ti].toFixed(3); });
        return o;
      }),
    };
    return {
      svg: TREngine.figSsGsea(m, ss, {}),
      table,
      caption: 'ssGSEA：' + ss.samples.length + ' 个样本 × ' + ss.terms.length + ' 条通路，颜色为跨样本 z 分数。',
      note: '权重取秩的 0.75 次幂。分数反映「该通路基因是否集中在样本的高表达端」，'
        + '跨样本 z 标准化后只能看相对高低，不能跨通路比绝对值。',
    };
  },

  'tr-gsea-ranked'(p) {
    const de = trGetDE(p);
    const perms = p.perms || 200;
    const gs = TREngine.gsea(de, TREngine.PATHWAYS, { perms });
    return {
      svg: TREngine.figGsea(gs, {}),
      table: {
        columns: ['通路', '基因数', 'ES', 'NES', 'p', 'padj'],
        rows: gs.terms.map((t) => ({
          通路: t.term, 基因数: t.size, ES: t.es.toFixed(3), NES: t.nes.toFixed(2),
          p: t.p < 0.001 ? '<0.001' : t.p.toFixed(3),
          padj: t.padj < 0.001 ? '<0.001' : t.padj.toFixed(3),
        })),
      },
      caption: 'GSEA（' + de.contrast + '）：按 log2FC 排序，' + perms + ' 次基因集置换。',
      note: '置换的是「哪些位置算命中」，所以 p 的含义是「随机基因集能达到同样 ES 的概率」。'
        + perms + ' 次置换的 p 下限约 ' + (1 / (perms + 1)).toFixed(4)
        + '；需要更小的 p 请提高置换次数或换 fgsea。',
    };
  },

  'tr-corrchord'(p) {
    const m = TR.model;
    const A = TREngine.PATHWAYS[p.setA] || TREngine.PATHWAYS[Object.keys(TREngine.PATHWAYS)[0]];
    const B = TREngine.PATHWAYS[p.setB] || TREngine.PATHWAYS[Object.keys(TREngine.PATHWAYS)[1]];
    const r = TREngine.figCorrChord(m, A, B, {});
    return {
      svg: r.svg,
      table: {
        columns: ['基因 A', '基因 B', 'r'],
        rows: r.pairs.map((x) => ({ '基因 A': x.a, '基因 B': x.b, r: x.r.toFixed(3) })),
      },
      caption: '相关性弦图：' + (p.setA || '') + ' × ' + (p.setB || '')
        + '，|r| ≥ ' + (p.minR || 0.6) + ' 的基因对 ' + r.pairs.length + ' 条。',
      note: '只画 |r| ≥ 阈值的前 40 对，按 |r| 排序。样本少时相关不稳，'
        + '线多不代表通路之间有调控关系；阈值改小会迅速变乱，慎用。',
    };
  },
};
