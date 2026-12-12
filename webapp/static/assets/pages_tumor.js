/* 肿瘤生信：图库（按分析目的选）→ 工作台（载 MAF、设参、出图/出表）
 *
 * 与微生物模块同构，但数据只有一种：MAF / 长表。
 * 计算全部在前端（tb_engine.js）：几百到几千条突变、几十个样本，
 * 瀑布图与聚类都在 100 ms 量级；只有 CNV / NMF / 克隆演化这类要额外输入或迭代的
 * 分析标了「需后端」，写清缺什么与替代路径。
 */
'use strict';

const TB = {
  model: null,
  raw: '',
  src: '',
  cat: 'all',
  kw: '',
  busy: false,
};

function tbItem(id) { return TB_ITEMS.find((x) => x.id === id); }
function tbCatsOf(id) { return TB_ITEMS.filter((x) => x.cat === id); }
function tbReady() { return TB_ITEMS.filter((x) => x.status === 'ready').length; }

function tbDownload(name, text, mime) {
  const blob = new Blob([text], { type: mime || 'text/plain;charset=utf-8' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = name;
  document.body.appendChild(a);
  a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1500);
}

function tbTableCsv(t) {
  const head = t.columns.join(',');
  const body = t.rows.map((r) => t.columns.map((c) => {
    const v = r[c];
    return typeof v === 'string' && /[",\n]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v;
  }).join(','));
  return '\ufeff' + [head].concat(body).join('\n');
}

function tbTableHtml(t, maxRows) {
  const lim = maxRows || 200;
  return '<div class="tbl tbtbl"><table><thead><tr>'
    + t.columns.map((c) => '<th>' + esc(c) + '</th>').join('')
    + '</tr></thead><tbody>'
    + t.rows.slice(0, lim).map((r) => '<tr>' + t.columns.map((c) => {
      const v = r[c];
      return '<td>' + esc(typeof v === 'number' ? fmtNum(v) : v) + '</td>';
    }).join('') + '</tr>').join('')
    + '</tbody></table></div>'
    + (t.rows.length > lim ? '<div class="hint">仅显示前 ' + lim + ' 行，完整数据请下载 CSV。</div>' : '');
}

/* ============================ 缩略图 ============================ */
function tbThumb(kind) {
  const wrap = (inner) => '<svg viewBox="0 0 160 100" class="thumb" role="img">'
    + '<rect width="160" height="100" rx="6" fill="#fff"></rect>' + inner + '</svg>';
  const C = ['#4C72B0', '#C44E52', '#DD8452', '#8172B3', '#55A868', '#C3CAD5'];
  if (kind === 'oncoplot') {
    let s = '<rect x="14" y="10" width="132" height="6" fill="#dfe6f2"></rect>';
    for (let c = 0; c < 14; c++) {
      if (c % 3 !== 1) s += '<rect x="' + (18 + c * 9) + '" y="' + (10 - 3 - (c % 4) * 2) + '" width="6" height="' + (5 + (c % 4) * 2) + '" fill="#4C72B0"></rect>';
    }
    for (let r = 0; r < 6; r++) {
      for (let c = 0; c < 14; c++) {
        const on = (r * 7 + c * 3) % 5 < 2;
        s += '<rect x="' + (18 + c * 9) + '" y="' + (24 + r * 10) + '" width="7.5" height="8" fill="'
          + (on ? C[(r + c) % 5] : '#f2f5fa') + '"></rect>';
      }
    }
    return wrap(s);
  }
  if (kind === 'swimlane') {
    let s = '';
    for (let r = 0; r < 9; r++) {
      s += '<line x1="26" y1="' + (12 + r * 9) + '" x2="150" y2="' + (12 + r * 9) + '" stroke="#eef1f7"></line>';
      for (let c = 0; c < 12; c++) {
        if ((r * 5 + c * 7) % 4 === 0) {
          s += '<rect x="' + (28 + c * 10) + '" y="' + (7 + r * 9) + '" width="2.4" height="8" rx="1" fill="' + C[(r + c) % 5] + '"></rect>';
        }
      }
    }
    return wrap(s);
  }
  if (kind === 'lollipop') {
    let s = '<line x1="18" y1="84" x2="146" y2="84" stroke="#c9d0dd"></line>'
      + '<rect x="18" y="76" width="128" height="5" rx="2.5" fill="#dfe6f2"></rect>';
    const pts = [[38, 40], [52, 22], [70, 52], [92, 34], [118, 62], [134, 48]];
    pts.forEach((p, i) => {
      s += '<line x1="' + p[0] + '" y1="76" x2="' + p[0] + '" y2="' + p[1] + '" stroke="' + C[i % 5] + '" stroke-opacity=".5"></line>'
        + '<circle cx="' + p[0] + '" cy="' + p[1] + '" r="' + (4 + (i % 3)) + '" fill="' + C[i % 5] + '" fill-opacity=".85"></circle>';
    });
    return wrap(s);
  }
  if (kind === 'spectrum') {
    let s = '<line x1="18" y1="84" x2="146" y2="84" stroke="#c9d0dd"></line>';
    const cols = ['#03BCEE', '#010101', '#E4312B', '#CECECE', '#4ABE5A', '#EEC6C8'];
    [38, 26, 58, 20, 34, 30].forEach((h, i) => {
      s += '<rect x="' + (24 + i * 20) + '" y="' + (84 - h) + '" width="13" height="' + h + '" fill="' + cols[i] + '"></rect>';
    });
    return wrap(s);
  }
  if (kind === 'heatlane') {
    let s = '';
    for (let r = 0; r < 8; r++) {
      s += '<rect x="26" y="' + (16 + r * 9) + '" width="4" height="8" fill="' + C[r % 3] + '"></rect>';
      for (let c = 0; c < 6; c++) {
        s += '<rect x="' + (38 + c * 17) + '" y="' + (16 + r * 9) + '" width="14" height="7" fill="' + C[c % 5]
          + '" fill-opacity="' + (0.12 + ((r + c) % 5) * 0.18) + '"></rect>';
      }
    }
    return wrap(s);
  }
  if (kind === 'genefreq') {
    let s = '';
    for (let r = 0; r < 7; r++) {
      const w = 100 - r * 11;
      s += '<rect x="24" y="' + (14 + r * 10) + '" width="' + w + '" height="7" rx="2" fill="'
        + C[r % 5] + '" fill-opacity="0.85"></rect>';
    }
    return wrap(s);
  }
  if (kind === 'cooccur') {
    let s = '';
    for (let r = 0; r < 7; r++) {
      for (let c = r + 1; c < 7; c++) {
        const t = ((r * 3 + c * 5) % 10) / 10;
        s += '<rect x="' + (34 + c * 12) + '" y="' + (18 + r * 12) + '" width="10" height="10" rx="2" fill="'
          + (t > 0.5 ? 'rgba(196,78,82,' + t + ')' : 'rgba(76,114,176,' + (1 - t) + ')') + '"></rect>';
      }
    }
    return wrap(s);
  }
  return figThumb(kind, 11);
}

/* ============================ 图库页 ============================ */
Pages.tumor = function (view) {
  setTitle('肿瘤生信', '<a href="#/">概览</a> / <a href="#/figures/omics">科研作图</a> / 肿瘤生信', 'pathology');
  view.onclick = null;
  const items = TB_ITEMS;

  view.innerHTML = ''
    + '<div class="figbar"><div class="figbar-l">'
    + '  <input class="search" id="tb-search" placeholder="搜分析名，如 瀑布图 / TMB / 棒棒糖 / 共突变…" value="' + esc(TB.kw) + '">'
    + '</div><div class="row" style="gap:6px">'
    + '  <span class="chip ok">可计算 ' + tbReady() + '</span>'
    + '  <span class="chip warn">需后端 ' + (items.length - tbReady()) + '</span>'
    + '  <span class="chip">' + (TB.model ? (TB.model.nS + ' 样本 / ' + TB.model.nMutations + ' 条突变') : '未载入数据') + '</span>'
    + '</div></div>'
    + '<div class="figwrap"><aside class="figcats" id="tb-cats"></aside><div class="figmain" id="tb-main"></div></div>';

  $('#tb-cats').innerHTML = [{ id: 'all', cn: '全部分析' }].concat(TB_CATS)
    .map((c) => '<button class="figcat' + (TB.cat === c.id ? ' on' : '') + '" data-cat="' + c.id + '">'
      + '<b>' + esc(c.cn) + '</b><i>' + (tbCatsOf(c.id).length || items.length) + '</i></button>').join('')
    + '<div class="figtip"><b>三分钟看懂队列</b>'
    + '<p>先看瀑布图：哪些基因反复出现、哪些样本突变多。</p>'
    + '<p>再看 TMB 与频谱：负荷是否分层、有没有明显的过程偏好。</p>'
    + '<p>共突变/互斥是筛选线索，不是通路结论。</p></div>';

  const card = (it) => {
    const ready = it.status === 'ready';
    return '<div class="figcard' + (ready ? '' : ' off') + '" data-open="' + esc(it.id) + '">'
      + '<div class="figthumb">' + tbThumb(it.thumb)
      + (ready ? '' : '<span class="figbadge off">需后端</span>') + '</div>'
      + '<div class="figmeta"><b>' + esc(it.name) + '</b><span class="en">' + esc(it.en) + '</span></div>'
      + '<div class="figdesc">' + esc(it.desc) + '</div>'
      + '<div class="figfoot"><span class="chip ' + (ready ? 'ok' : 'warn') + '">'
      + (ready ? '可计算' : '需后端') + '</span><span class="sub" style="font-size:10.5px">MAF</span></div></div>';
  };

  const paint = () => {
    const kw = TB.kw.trim().toLowerCase();
    const list = items.filter((it) => {
      if (TB.cat !== 'all' && it.cat !== TB.cat) return false;
      if (!kw) return true;
      return (it.name + it.en + it.desc + (it.note || '')).toLowerCase().includes(kw);
    });
    if (!list.length) {
      $('#tb-main').innerHTML = '<div class="empty">没有匹配的分析。</div>';
      return;
    }
    const byCat = {};
    list.forEach((it) => { (byCat[it.cat] = byCat[it.cat] || []).push(it); });
    const order = TB.cat === 'all' ? TB_CATS.map((c) => c.id) : [TB.cat];
    $('#tb-main').innerHTML = order.filter((k) => byCat[k]).map((k) => {
      const meta = TB_CATS.find((c) => c.id === k) || { cn: k, desc: '' };
      return '<section class="figsec"><div class="figsec-h"><b>' + esc(meta.cn) + '</b>'
        + '<span class="sub">' + esc(meta.desc || '') + '</span><i>' + byCat[k].length + '</i></div>'
        + '<div class="figgrid">' + byCat[k].map(card).join('') + '</div></section>';
    }).join('');
  };

  paint();
  $('#tb-search').addEventListener('input', (e) => { TB.kw = e.target.value; paint(); });
  $('#tb-cats').addEventListener('click', (e) => {
    const b = e.target.closest('[data-cat]');
    if (!b) return;
    TB.cat = b.dataset.cat;
    $$('.figcat').forEach((x) => x.classList.toggle('on', x === b));
    paint();
  });
  view.onclick = (e) => {
    const c = e.target.closest('[data-open]');
    if (c) location.hash = '#/tumor/' + encodeURIComponent(c.dataset.open);
  };
};

/* ============================ 工作台 ============================ */
Pages.tumorItem = function (view, id) {
  const it = tbItem(id);
  if (!it) {
    view.innerHTML = '<div class="empty">没有这个分析：' + esc(id) + '</div>';
    return;
  }
  setTitle(it.name, '<a href="#/">概览</a> / <a href="#/figures/omics">科研作图</a> / <a href="#/tumor">肿瘤生信</a> / ' + esc(it.name), 'pathology');
  // 有 tool 的条目直接渲染工具页（左图右面板），不走 MAF 工作台
  if (window.OpenToolPage && OpenToolPage(view, it, function () { Pages.tumorItem(view, id); })) return;
  if (it.tool && Pages['tool_' + it.tool]) {
    Pages['tool_' + it.tool](view, it);
    return;
  }
  view.onclick = null;

  if (it.status !== 'ready') {
    view.innerHTML = '<div class="card"><div class="row spread"><h2 style="margin:0">' + esc(it.name) + '</h2>'
      + '<a class="btn sm" href="#/tumor">← 返回</a></div>'
      + '<div class="note warn" style="margin-top:12px"><b>这项分析需要后端工具或额外输入，前端暂不接入</b>'
      + '<div class="sub" style="margin-top:6px">' + esc(it.desc) + '</div></div>'
      + '<div class="kv" style="margin-top:12px">'
      + '<div class="k">需要什么</div><div>' + esc(it.need) + '</div>'
      + '<div class="k">为什么不在前端算</div><div>' + esc(it.why) + '</div>'
      + '<div class="k">现在可以</div><div>' + esc(it.alt) + '</div></div>'
      + '<div class="hint">宁可标「需后端」，也不放点进去必然报错的入口。</div></div>';
    return;
  }

  view.innerHTML = ''
    + '<div class="figwork">'
    + '  <div class="figcfg">'
    + '    <div class="card tight"><div class="row spread"><b>① 数据</b>'
    + '      <a class="btn sm ghost" href="#/tumor">换一项</a></div><div id="tb-data"></div></div>'
    + '    <div class="card tight"><b>② 参数</b>'
    + '      <div class="hint" style="margin:6px 0 10px">只问影响结论的那几个；其余按惯例预置</div>'
    + '      <div id="tb-fields"></div>'
    + '      <div class="row" style="margin-top:12px"><button class="btn primary" id="tb-run">生成结果</button>'
    + '      <button class="btn sm ghost" id="tb-reset">重置参数</button></div></div>'
    + '    <div class="card tight"><b>方法学口径</b>'
    + '      <div class="sub" style="margin-top:6px">' + esc(it.note || '') + '</div>'
    + '      <div class="hint" style="margin-top:8px">需要什么：' + esc(it.need) + '</div></div>'
    + '  </div>'
    + '  <div class="figout" id="tb-out"></div>'
    + '</div>';

  const out = $('#tb-out');
  const paintOut = (html) => { out.innerHTML = html; };

  /* ---------- 数据卡 ---------- */
  $('#tb-data').innerHTML = '<div class="tbdrop" id="tb-drop">'
    + '<div class="sub" style="margin-bottom:8px">MAF / 长表：每行一个突变；列名认常见同义词'
    + '（Tumor_Sample_Barcode / Hugo_Symbol / Variant_Classification / HGVSp_Short）。</div>'
    + '<div class="row" style="gap:8px">'
    + '<label class="btn sm primary" style="margin:0">上传 MAF / TSV'
    + '<input type="file" id="tb-file" accept=".maf,.tsv,.txt,.csv" hidden></label>'
    + '<button class="btn sm" id="tb-demo">用示例数据</button>'
    + '</div><div id="tb-datainfo"></div></div>';

  $('#tb-file').addEventListener('change', (e) => {
    const f = e.target.files && e.target.files[0];
    if (!f) return;
    const rd = new FileReader();
    rd.onload = () => { TB.raw = String(rd.result || ''); tbLoad(f.name); };
    rd.readAsText(f);
  });
  $('#tb-demo').addEventListener('click', () => {
    TB.raw = TBEngine.demoMafText();
    TB.model = TBEngine.parseMaf(TB.raw);
    TB.src = '示例队列（3 亚型 × 15 例，20 个驱动基因 + 59 个伴随基因）';
    renderDataInfo();
    renderFields();
    toast('已载入示例 MAF：' + TB.model.nS + ' 例 / ' + TB.model.nMutations + ' 条突变');
  });

  function tbLoad(name) {
    try {
      TB.model = TBEngine.parseMaf(TB.raw);
      TB.src = name;
      renderDataInfo();
      renderFields();
      toast('已解析：' + TB.model.nS + ' 例 / ' + TB.model.nMutations + ' 条突变 / ' + TB.model.nG + ' 个基因');
    } catch (e) {
      const box = $('#tb-datainfo');
      if (box) box.innerHTML = '<div class="note err" style="margin-top:8px">解析失败：' + esc(e.message) + '</div>';
      toast('解析失败：' + e.message, true);
    }
  }

  function renderDataInfo() {
    const box = $('#tb-datainfo');
    if (!box) return;
    const m = TB.model;
    if (!m) {
      box.innerHTML = '<div class="hint" style="margin-top:8px">尚未载入数据。可先点「用示例数据」。</div>';
      return;
    }
    const tmb = TBEngine.tmb(m, 30);
    box.innerHTML = '<div class="tbstat">'
      + '<span class="chip ok">' + m.nS + ' 样本</span>'
      + '<span class="chip ok">' + m.nMutations + ' 条突变</span>'
      + '<span class="chip">' + m.nG + ' 基因</span>'
      + '<span class="chip">中位 TMB ' + TBEngine.median(tmb.map((x) => x.tmb)).toFixed(2) + '/Mb</span>'
      + '</div>'
      + '<div class="hint" style="margin-top:6px">' + esc(TB.src) + '</div>'
      + '<div class="hint">识别到：样本=' + esc(m.columns.sample) + '，基因=' + esc(m.columns.gene)
      + '，类型=' + esc(m.columns.cls) + '，蛋白=' + esc(m.columns.protein)
      + (m.columns.group !== '—' ? '，分组=' + esc(m.columns.group) : '') + '</div>'
      + '<div class="colchips">' + m.levels.map((g) => {
        const n = m.samples.filter((s) => (m.groups[s] || 'NA') === g).length;
        return '<span class="colchip">' + esc(g) + ' · ' + n + '</span>';
      }).join('') + '</div>'
      + '<div class="row" style="gap:8px;margin-top:8px">'
      + '<button class="btn sm ghost" id="tb-edit-groups">改分组</button>'
      + '<label class="btn sm ghost" style="margin:0">上传分组表'
      + '<input type="file" id="tb-group-file" accept=".csv,.tsv,.txt" hidden></label></div>'
      + '<div id="tb-group-editor"></div>';
    bindGroupTools();
  }

  function tbSetGroups(map) {
    const m = TB.model;
    m.samples.forEach((s) => { if (map[s]) m.groups[s] = map[s]; });
    m.levels = [];
    m.samples.forEach((s) => { if (m.levels.indexOf(m.groups[s]) < 0) m.levels.push(m.groups[s]); });
  }

  function bindGroupTools() {
    const edit = $('#tb-edit-groups');
    if (edit) {
      edit.addEventListener('click', () => {
        const host = $('#tb-group-editor');
        if (host.dataset.on === '1') { host.innerHTML = ''; host.dataset.on = '0'; return; }
        host.dataset.on = '1';
        host.innerHTML = '<div class="hint" style="margin-top:8px">每行「样本&lt;Tab 或逗号&gt;分组」；改完点保存</div>'
          + '<textarea id="tb-groups-ta" class="tbta sm">'
          + esc(TB.model.samples.map((s) => s + '\t' + TB.model.groups[s]).join('\n')) + '</textarea>'
          + '<button class="btn sm" id="tb-groups-save" style="margin-top:6px">保存分组</button>';
        $('#tb-groups-save').addEventListener('click', () => {
          const map = {};
          $('#tb-groups-ta').value.split('\n').forEach((line) => {
            const p = line.trim().split(/[\t,]/);
            if (p.length >= 2 && p[0]) map[p[0].trim()] = p[1].trim();
          });
          const miss = TB.model.samples.filter((s) => !map[s]);
          if (miss.length) { toast('这些样本没写分组：' + miss.slice(0, 3).join('、'), true); return; }
          tbSetGroups(map);
          host.innerHTML = ''; host.dataset.on = '0';
          renderDataInfo(); renderFields();
          toast('分组已更新：' + TB.model.levels.join(' / '));
        });
      });
    }
    const gf = $('#tb-group-file');
    if (gf) {
      gf.addEventListener('change', (e) => {
        const f = e.target.files && e.target.files[0];
        if (!f) return;
        const rd = new FileReader();
        rd.onload = () => {
          try {
            const lines = String(rd.result || '').replace(/\r/g, '').split('\n').filter((l) => l.trim());
            const map = {};
            lines.slice(1).forEach((l) => {
              const p = l.split(/[\t,]/);
              if (p.length >= 2) map[p[0].trim()] = p[1].trim();
            });
            const miss = TB.model.samples.filter((s) => !map[s]);
            if (miss.length) throw new Error('分组表缺样本：' + miss.slice(0, 3).join('、'));
            tbSetGroups(map); renderDataInfo(); renderFields();
            toast('分组表已套用：' + TB.model.levels.join(' / '));
          } catch (err) { toast(err.message, true); }
        };
        rd.readAsText(f);
      });
    }
  }

  /* ---------- 参数 ---------- */
  function renderFields() {
    const host = $('#tb-fields');
    if (!host) return;
    if (!it.fields || !it.fields.length) {
      host.innerHTML = '<div class="hint">这项分析不需要额外参数。</div>';
      return;
    }
    host.innerHTML = it.fields.map((f) => {
      const id = 'tf-' + f.name;
      const hint = f.hint ? '<div class="hint">' + esc(f.hint) + '</div>' : '';
      let ctl;
      if (f.type === 'select') {
        ctl = '<select id="' + id + '">' + (f.options || []).map((o) =>
          '<option value="' + esc(o) + '"' + (String(o) === String(f.default) ? ' selected' : '') + '>'
          + esc(TB_SELECT_LABELS[o] || o) + '</option>').join('') + '</select>';
      } else if (f.type === 'gene') {
        const genes = TB.model ? TB.model.stats.geneRows.map((r) => r.gene) : ['TP53'];
        const def = genes.indexOf(f.default) >= 0 ? f.default : genes[0];
        ctl = '<select id="' + id + '">' + genes.map((g) =>
          '<option value="' + esc(g) + '"' + (g === def ? ' selected' : '') + '>' + esc(g) + '</option>').join('') + '</select>';
      } else {
        ctl = '<input type="number" id="' + id + '" step="any" value="' + esc(f.default == null ? '' : f.default) + '">';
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
  $('#tb-run').addEventListener('click', () => {
    if (TB.busy) return;
    if (!TB.model) { toast('先载入 MAF（可点「用示例数据」）', true); return; }
    const params = readParams();
    TB.busy = true;
    paintOut('<div class="card"><div class="row spread"><b>正在计算…</b><span class="chip run">运行中</span></div>'
      + '<div class="hint" style="margin-top:8px">瀑布图与聚类在几十毫秒内完成；共现检验随基因数平方增长。</div>'
      + '<div class="progress"><i></i></div></div>');
    setTimeout(() => {
      try {
        const r = RUNNERS_TB[it.id](params);
        tbShow(it, r, params);
      } catch (e) {
        paintOut('<div class="card"><div class="row spread"><b>没能算出来</b><span class="chip err">失败</span></div>'
          + '<div class="note err" style="margin-top:10px">' + esc(e.message) + '</div>'
          + '<div class="hint" style="margin-top:8px">常见原因：MAF 缺蛋白注释（棒棒糖图）、'
          + '基因名不在队列里、参数超出数据范围。</div></div>');
      } finally {
        TB.busy = false;
      }
    }, 30);
  });

  $('#tb-reset').addEventListener('click', () => { renderFields(); toast('参数已重置'); });

  function tbShow(item, res, params) {
    const parts = [];
    parts.push('<div class="card figresult"><div class="row spread"><b>' + esc(item.name) + '</b>'
      + '<span class="chip ok">已完成</span></div>'
      + (res.svg ? '<div class="figbig tbsvgb">' + res.svg + '</div>' : '')
      + '<div class="row" style="gap:8px;margin-top:10px;flex-wrap:wrap">'
      + (res.svg ? '<button class="btn sm primary" id="tb-dl-svg">下载 SVG</button>' : '')
      + (res.table ? '<button class="btn sm" id="tb-dl-csv">下载 CSV</button>' : '')
      + '<button class="btn sm ghost" id="tb-copy">复制图注</button></div>'
      + (res.caption ? '<div class="hint" style="margin-top:10px" id="tb-caption">' + esc(res.caption) + '</div>' : '')
      + '</div>');
    if (res.table) {
      parts.push('<div class="card tight"><div class="row spread"><b>结果表</b>'
        + '<span class="sub">' + res.table.rows.length + ' 行</span></div>'
        + tbTableHtml(res.table, 120) + '</div>');
    }
    if (res.note) {
      parts.push('<div class="card tight"><b>怎么读 / 怎么写进方法</b>'
        + '<div class="sub" style="margin-top:6px;line-height:1.8">' + esc(res.note) + '</div></div>');
    }
    paintOut(parts.join(''));

    const svgBtn = $('#tb-dl-svg');
    if (svgBtn) svgBtn.addEventListener('click', () => tbDownload('kunai_' + item.id + '.svg', res.svg, 'image/svg+xml'));
    const csvBtn = $('#tb-dl-csv');
    if (csvBtn) csvBtn.addEventListener('click', () => tbDownload('kunai_' + item.id + '.csv', tbTableCsv(res.table), 'text/csv;charset=utf-8'));
    const copyBtn = $('#tb-copy');
    if (copyBtn) copyBtn.addEventListener('click', () => {
      const txt = ($('#tb-caption') ? $('#tb-caption').textContent : item.name)
        + '。参数：' + Object.keys(params).map((k) => k + '=' + params[k]).join('，');
      if (navigator.clipboard) navigator.clipboard.writeText(txt).then(() => toast('图注已复制')).catch(() => toast('复制失败', true));
      else toast('当前浏览器不支持剪贴板', true);
    });
  }

  renderDataInfo();
  renderFields();
  paintOut('<div class="card figempty"><b>右侧出结果</b><div class="sub" style="margin-top:6px">'
    + '先载 MAF → 确认分组 → 点「生成结果」。没有数据时可先点「用示例数据」确认图形样式。</div></div>');
};

const TB_SELECT_LABELS = {};

/* ============================ 运行分派 ============================ */
const RUNNERS_TB = {
  'tb-onco'(p) {
    const m = TB.model;
    const genes = TBEngine.topGenes(m, p.topGenes || 20);
    return {
      svg: TBEngine.figOncoplot(m, { genes }),
      note: '格色为突变类型（同格多条取主类型，数字为条数）；顶部柱子是每样本突变数，'
        + '右侧是「该基因突变的样本占比」。样本按突变数降序，便于看负荷与基因的组合。',
      caption: '突变瀑布图：前 ' + genes.length + ' 个基因 × ' + m.nS + ' 个样本，'
        + '共 ' + m.nMutations + ' 条突变（MAF）。',
    };
  },

  'tb-swimlane'(p) {
    const m = TB.model;
    const genes = TBEngine.topGenes(m, p.topGenes || 18);
    return {
      svg: TBEngine.figSwimlane(m, { genes }),
      note: '每条泳道是一个样本，竖线是突变落点，颜色是突变类型。'
        + '同一基因同一格子里多条突变用叠线高度表示（最多 3 条）。',
      caption: '泳道图：' + m.nS + ' 个样本 × 前 ' + genes.length + ' 个基因，按突变负荷排序。',
    };
  },

  'tb-genefreq'(p) {
    const m = TB.model;
    const n = p.topGenes || 15;
    const rows = m.stats.geneRows.slice(0, n);
    return {
      svg: TBEngine.figGeneFreq(m, { topGenes: n }),
      table: {
        columns: ['基因', '突变样本数', '样本占比', '突变条数'],
        rows: rows.map((r) => ({
          基因: r.gene, 突变样本数: r.samples,
          样本占比: (r.freq * 100).toFixed(1) + '%', 突变条数: r.n,
        })),
      },
      note: '占比的分母是队列样本数（' + m.nS + '），含未突变样本。'
        + '条形按突变类型堆叠，长度 = 突变样本占比，因此格内条数多于样本数时长度不会超过 100%。',
      caption: '驱动基因突变频率：前 ' + rows.length + ' 个基因，n = ' + m.nS + ' 例。',
    };
  },

  'tb-tmb'(p) {
    const m = TB.model;
    const mb = p.panelMb || 30;
    const rows = TBEngine.tmb(m, mb);
    const byGroup = m.levels.map((g) => {
      const v = rows.filter((r) => r.group === g).map((r) => r.tmb);
      return { g, n: v.length, med: TBEngine.median(v) };
    });
    return {
      svg: TBEngine.figTMB(m, { panelMb: mb }),
      table: {
        columns: ['样本', '分组', '突变数', 'TMB（突变/Mb）'],
        rows: rows.map((r) => ({ 样本: r.sample, 分组: r.group, 突变数: r.n, 'TMB（突变/Mb）': r.tmb.toFixed(2) })),
      },
      note: '按 ' + mb + ' Mb 折算。各组中位 TMB：'
        + byGroup.map((x) => x.g + ' ' + x.med.toFixed(2)).join('，')
        + '。组间比较别直接看图，做秩和检验并说明是否校正年龄/吸烟等混杂。',
      caption: 'TMB 分布（' + mb + ' Mb 区间，n = ' + m.nS + '），红色虚线为队列中位数。',
    };
  },

  'tb-mutheat'(p) {
    const m = TB.model;
    const genes = TBEngine.topGenes(m, p.topGenes || 20);
    return {
      svg: TBEngine.figMutHeat(m, { genes }),
      note: '样本按「携带哪些基因突变」的 Jaccard 距离做 UPGMA 聚类，顶部是聚类树与分组泳道。'
        + '簇只是突变谱相似，不等于分子亚型。',
      caption: '基因突变热图：' + genes.length + ' 个基因 × ' + m.nS + ' 个样本，样本按 Jaccard 聚类。',
    };
  },

  'tb-heatlane'(p) {
    const m = TB.model;
    const mb = p.panelMb || 30;
    return {
      svg: TBEngine.figHeatLane(m, { panelMb: mb }),
      note: '颜色深浅 = 该样本该突变类型的条数（相对全队列最大值），右侧灰条为 TMB（' + mb + ' Mb）。'
        + '高负荷样本整行偏深，比较组间构成请用「突变频谱」。',
      caption: '热图泳道：' + m.nS + ' 个样本 × 突变类型，右侧为 TMB。',
    };
  },

  'tb-spectrum'(p) {
    const m = TB.model;
    if (!m.hasSubs) throw new Error('MAF 里没有可用的 Reference_Allele / Tumor_Seq_Allele2，无法计算替换谱');
    const spec = TBEngine.spectrum(m);
    return {
      svg: TBEngine.figSpectrum(spec),
      table: {
        columns: ['分组', '总数'].concat(TBEngine.SUBS),
        rows: spec.rows.map((r) => {
          const o = { 分组: r.group, 总数: r.total };
          TBEngine.SUBS.forEach((k) => { o[k] = (r[k] * 100).toFixed(1) + '%'; });
          return o;
        }),
      },
      note: '以嘧啶为参照把 A/G 替换互补成 C/T 类，得到 6 类构成比。'
        + '这是 6 通道，不是 96 通道 SBS；C>T 偏高常见于年龄/UV 相关，但确认需要 signature 分解。',
      caption: '突变频谱（6 类替换，按组构成比），共 ' + spec.used + ' 条可归类替换。',
    };
  },

  'tb-lollipop'(p) {
    const m = TB.model;
    const gene = p.gene || TBEngine.topGenes(m, 1)[0];
    const recs = m.records.filter((r) => r.gene === gene);
    if (!recs.length) throw new Error('队列里没有 ' + gene + ' 的突变');
    return {
      svg: TBEngine.figLollipop(m, gene),
      table: {
        columns: ['位点', '例数', '类型'],
        rows: (function () {
          const by = {};
          recs.forEach((r) => {
            if (!isFinite(r.pos)) return;
            const k = Math.round(r.pos);
            by[k] = by[k] || { n: 0, cls: {} };
            by[k].n++;
            by[k].cls[r.cls] = (by[k].cls[r.cls] || 0) + 1;
          });
          return Object.keys(by).map(Number).sort((a, b) => a - b).map((k) => ({
            位点: 'p.' + k, 例数: by[k].n,
            类型: Object.keys(by[k].cls).map((c) => (TBEngine.CLS_CN[c] || c) + '×' + by[k].cls[c]).join(' '),
          }));
        })(),
      },
      note: '横轴为氨基酸位置（来自 HGVSp_Short），圆点大小表示该位点例数，颜色表示突变类型。'
        + '热点只代表本队列反复出现；跨队列热点需对照 COSMIC 注释。',
      caption: gene + ' 突变棒棒糖图：' + recs.length + ' 条突变，'
        + new Set(recs.map((r) => Math.round(r.pos))).size + ' 个位点（n = ' + m.nS + '）。',
    };
  },

  'tb-cooccur'(p) {
    const m = TB.model;
    const res = TBEngine.cooccur(m, { topGenes: p.topGenes || 12 });
    const pairs = [];
    for (let i = 0; i < res.genes.length; i++) {
      for (let j = i + 1; j < res.genes.length; j++) {
        if (!isFinite(res.OR[i][j])) continue;
        pairs.push({ a: res.genes[i], b: res.genes[j], or: res.OR[i][j], p: res.P[i][j] });
      }
    }
    pairs.sort((x, y) => x.p - y.p);
    return {
      svg: TBEngine.figCooccur(res),
      table: {
        columns: ['基因 A', '基因 B', 'log2 优势比', 'p'],
        rows: pairs.slice(0, 40).map((x) => ({
          '基因 A': x.a, '基因 B': x.b,
          'log2 优势比': x.or.toFixed(2),
          p: x.p < 0.001 ? '<0.001' : x.p.toFixed(4),
        })),
      },
      note: '优势比 >1 同现、<1 互斥；p 为双侧 Fisher，未做多重校正（' + res.genes.length
        + ' 个基因共 ' + (res.genes.length * (res.genes.length - 1) / 2) + ' 对）。'
        + '星号只作筛选；样本 <30 时格子稀疏，结论不稳。',
      caption: '共突变/互斥：前 ' + res.genes.length + ' 个基因两两 Fisher 检验'
        + '（n = ' + m.nS + '，上三角为 log2 优势比，* p<0.05）。',
    };
  },
};
