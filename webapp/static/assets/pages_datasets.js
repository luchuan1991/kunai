/* 公开数据集：条目骨架 + 磁盘落位状态。
 *
 * 这一页现在展示的是**目录**而不是数据本身：条目、来源、访问方式都齐，
 * 但文件还没进来。状态由后端扫描 `_data/datasets/` 与 `_data/external/` 得出，
 * 用户把 `nhanes.csv` 放进去、刷新，这条就从「待补充」变「已接入」——不需要改代码。
 *
 * 为什么不做假数据预览：这批库动辄几 GB，网页里塞"示例曲线"只会让人误以为已有数据。
 * 占位就老实写占位，并说清放哪、叫什么名。
 */
'use strict';

const DS = { cat: null, kind: 'all', kw: '' };

Pages.datasets = function (view) {
  setTitle('公开数据集', '<a href="#/">概览</a> / 公开数据集', 'library');
  view.onclick = null;
  view.innerHTML = '<div class="empty">载入数据集目录…</div>';
  loadDsCatalog().then((c) => { DS.cat = c; renderDs(view); renderMyData(view); })
    .catch((e) => {
      view.innerHTML = '<div class="card"><b>目录载入失败</b><div class="sub">' + esc(e.message) + '</div></div>';
    });
};

async function loadDsCatalog(force) {
  if (DS.cat && !force) return DS.cat;
  DS.cat = await api('/api/datasets/catalog');
  return DS.cat;
}

function renderDs(view) {
  const c = DS.cat;
  const kinds = c.kinds || [];
  const items = c.items || [];
  const portals = c.portals || [];

  view.innerHTML = ''
    + '<div class="card tight dshead">'
    + '  <div class="row spread" style="align-items:flex-start;gap:14px">'
    + '    <div style="min-width:0">'
    + '      <b>这批数据先做目录占位，文件随用随接</b>'
    + '      <div class="sub" style="margin-top:4px">条目、来源与访问方式已就位；'
    + '数据本体还没进来，所以统一标「待补充」。把文件按命名放到落位目录，刷新即成「已接入」，'
    + '不用改任何代码。</div>'
    + '      <div class="row" style="gap:6px;margin-top:10px;flex-wrap:wrap">'
    + '        <span class="chip">' + c.n_total + ' 个条目</span>'
    + '        <span class="chip ok">' + c.n_ready + ' 已接入</span>'
    + '        <span class="chip warn">' + (c.n_total - c.n_ready) + ' 待补充</span>'
    + '      </div>'
    + '    </div>'
    + '    <button class="btn sm" id="ds-refresh">刷新状态</button>'
    + '  </div>'
    + (portals.length
      ? '  <div class="ds-portals"><span class="dsp-label">外部导航</span>'
        + portals.map((p) => '<a class="dsp" href="' + esc(p.url) + '" target="_blank"'
          + ' rel="noopener noreferrer" title="' + esc(p.note || p.desc) + '">'
          + '<span class="pico">' + ic(p.icon || 'data', 15) + '</span>'
          + '<span class="pname">' + esc(p.name) + '</span>'
          + '<span class="pgo">↗</span></a>').join('')
        + '<span class="sub">站外链接，数据不在本站托管</span></div>'
      : '')
    + '  <div class="ds-dirs">落位目录：'
    + (c.data_dirs || []).map((d) => '<span class="mono chip">' + esc(d) + '/&lt;id&gt;.csv</span>').join('')
    + '  </div>'
    + '</div>'
    + '<div id="ds-mine" style="margin:0 0 10px"></div>'
    + '<div class="dsbar">'
    + '  <div class="row" style="gap:6px;flex-wrap:wrap" id="ds-tabs"></div>'
    + '  <input class="search" id="ds-search" placeholder="搜数据集、指标或来源，如 NHANES / 肌少症 / eGFR…">'
    + '</div>'
    + '<div id="ds-main"></div>'
    + '<div class="card tight" style="margin-top:6px">'
    + '  <div class="row spread" style="gap:12px;align-items:flex-start">'
    + '    <div class="sub" style="min-width:0">后续加数据：在 <span class="mono">webapp/app/datasets_catalog.py</span> '
    + '的列表里加一条（id/名称/来源/访问方式/说明），文件放落位目录即可；'
    + '衍生变量建议连同计算脚本一起放，否则口径无法复现。</div>'
    + '    <a class="btn sm ghost" href="#/stats">看能做哪些分析 →</a>'
    + '  </div>'
    + '</div>';

  const tabs = [{ id: 'all', cn: '全部', count: c.n_total }].concat(kinds);
  $('#ds-tabs').innerHTML = tabs.map((k) =>
    '<button class="tab' + (DS.kind === k.id ? ' on' : '') + '" data-dkind="' + esc(k.id) + '">'
    + esc(k.cn) + '<i>' + (k.count || 0) + '</i></button>').join('');

  paintDs();
  bindDs(view);
}

function paintDs() {
  const c = DS.cat;
  const kw = DS.kw.trim().toLowerCase();
  const list = (c.items || []).filter((it) => {
    if (DS.kind !== 'all' && it.kind !== DS.kind) return false;
    if (!kw) return true;
    return [it.name, it.en, it.desc, it.source, (it.tags || []).join(' '), it.note]
      .join(' ').toLowerCase().includes(kw);
  });
  const host = $('#ds-main');
  if (!host) return;
  if (!list.length) {
    host.innerHTML = '<div class="empty">没有匹配的条目。换个关键词，或切回「全部」。</div>';
    return;
  }
  // 数据库按来源分组展示更贴合查数据的习惯；衍生变量与工具平铺
  const order = ['database', 'derived', 'tool'];
  const groups = {};
  list.forEach((it) => { (groups[it.kind] = groups[it.kind] || []).push(it); });
  host.innerHTML = order.filter((k) => groups[k]).map((k) => {
    const meta = (c.kinds || []).find((x) => x.id === k) || { cn: k, desc: '' };
    return '<section class="dssec"><div class="dssec-h"><b>' + esc(meta.cn) + '</b>'
      + '<span class="sub">' + esc(meta.desc) + '</span><i>' + groups[k].length + '</i></div>'
      + '<div class="dsgrid">' + groups[k].map(dsCard).join('') + '</div></section>';
  }).join('');
}

function dsCard(it) {
  const ready = it.status === 'ready';
  const parent = it.parent ? (DS.cat.items.find((x) => x.id === it.parent) || {}).name : '';
  return '<div class="dscard" data-ds="' + esc(it.id) + '">'
    + '<div class="dstop"><span class="badge ' + (ready ? 'ok' : 'warn') + '">'
    + (ready ? '已接入' : '待补充') + '</span>'
    + (parent ? '<span class="sub">来自 ' + esc(parent) + '</span>' : '')
    + '</div>'
    + '<b>' + esc(it.name) + '</b>'
    + '<span class="en">' + esc(it.en || '') + '</span>'
    + '<div class="dsdesc">' + esc(it.desc) + '</div>'
    + '<div class="dsmeta">'
    + '<span>' + esc(it.source) + '</span><span>' + esc(it.access) + '</span>'
    + (ready && it.data && it.data.rows != null
      ? '<span class="ok">' + it.data.rows + ' 行 × ' + it.data.cols + ' 列</span>' : '')
    + '</div></div>';
}

function bindDs(view) {
  const refresh = $('#ds-refresh');
  if (refresh) refresh.onclick = async () => {
    refresh.disabled = true;
    try {
      await loadDsCatalog(true);
      renderDs(view);
      toast(DS.cat.n_ready + ' 条已接入');
    } catch (e) { toast('刷新失败：' + e.message, true); }
    refresh.disabled = false;
  };

  const search = $('#ds-search');
  if (search) search.oninput = () => { DS.kw = search.value; paintDs(); };

  view.onclick = (e) => {
    const tab = e.target.closest('[data-dkind]');
    if (tab) {
      DS.kind = tab.dataset.dkind;
      $$('#ds-tabs .tab').forEach((x) => x.classList.toggle('on', x === tab));
      paintDs();
      return;
    }
    const card = e.target.closest('[data-ds]');
    if (card) dsDetail(card.dataset.ds);
  };
}

function dsDetail(id) {
  const it = (DS.cat.items || []).find((x) => x.id === id);
  if (!it) return;
  const ready = it.status === 'ready';
  const d = it.data || {};
  const rows = [
    ['类型', (DS.cat.kinds.find((k) => k.id === it.kind) || {}).cn || it.kind],
    ['英文名', it.en || '—'],
    ['来源', it.source],
    ['时间跨度', it.period],
    ['规模', it.scale],
    ['获取方式', it.access],
    ['状态', ready ? '已接入' : '待补充'],
  ];
  if (ready) {
    rows.push(['数据文件', d.path || '—']);
    if (d.rows != null) rows.push(['形状', d.rows + ' 行 × ' + d.cols + ' 列']);
    if (d.n_files) rows.push(['文件数', String(d.n_files)]);
  }
  const html = ''
    + '<div style="padding-right:22px"><b>' + esc(it.name) + '</b>'
    + '<div class="sub mono" style="margin-top:2px">' + esc(it.en || '') + '</div>'
    + '<div class="sub" style="margin-top:10px;line-height:1.85">' + esc(it.desc) + '</div></div>'
    + '<div class="kv" style="margin-top:14px">'
    + rows.map(([k, v]) => '<div class="k">' + esc(k) + '</div><div>' + esc(v) + '</div>').join('')
    + (it.tags && it.tags.length
      ? '<div class="k">标签</div><div>' + it.tags.map((t) => '<span class="chip">' + esc(t) + '</span>').join(' ') + '</div>'
      : '')
    + '</div>'
    + (it.note ? '<div class="note" style="margin-top:12px"><b>使用注意</b>'
      + '<div class="sub" style="margin-top:4px">' + esc(it.note) + '</div></div>' : '')
    + (ready ? '' : '<div class="note warn" style="margin-top:12px"><b>还没有数据文件</b>'
      + '<div class="sub" style="margin-top:4px">把 <span class="mono">' + esc(it.id)
      + '.csv</span> 放到 <span class="mono">_data/datasets/</span>（或 <span class="mono">_data/external/</span>），'
      + '回到本页点「刷新状态」即变为已接入。</div></div>')
    + '<div class="row" style="margin-top:14px;gap:8px;flex-wrap:wrap">'
    + (it.official ? '<a class="btn sm" href="' + it.official + '" target="_blank" rel="noopener noreferrer">官方页面 ↗</a>' : '')
    + (ready ? '<a class="btn sm" href="#/stats">用它的数据做统计 →</a>'
      + '<a class="btn sm ghost" href="#/figures">去作图 →</a>' : '')
    + '</div>';

  let mask = $('#ds-modal');
  if (!mask) {
    mask = document.createElement('div');
    mask.id = 'ds-modal';
    mask.className = 'cmodal';
    document.body.appendChild(mask);
    mask.addEventListener('click', (e) => { if (e.target === mask) mask.remove(); });
  }
  mask.innerHTML = '<div class="cmodal-box"><button class="cmodal-x" id="ds-modal-x">×</button>'
    + html + '</div>';
  $('#ds-modal-x').onclick = () => mask.remove();
}

/* ===================== 我的数据 =====================
 * 公开数据集是「别人给的目录」，这里放「自己传进来的表」：文件名、大小、时间，
 * 带预览与删除。工具页点「存为数据集」的产物也落在这张表里，任何卡片的
 * 「最近上传」都能直接选到，所以这个区块兼作数据台账。
 */
async function renderMyData(view) {
  const host = view.querySelector('#ds-mine');
  if (!host) return;
  host.innerHTML = '<div class="card tight"><div class="sub">载入上传记录…</div></div>';
  let files = [];
  try {
    const r = await fetch('/api/caps/uploads?limit=30');
    const d = await r.json();
    files = d.files || [];
  } catch (e) {
    host.innerHTML = '<div class="card tight"><b>我的数据</b><div class="sub">读取失败：'
      + esc(e.message) + '</div></div>';
    return;
  }
  if (!files.length) {
    host.innerHTML = '<div class="card tight"><b>我的数据</b>'
      + '<div class="sub" style="margin-top:4px">还没有上传记录。在任意卡片上传一次文件，'
      + '或工具页点「存为数据集」，这里就会列出来。</div></div>';
    return;
  }
  const size = (n) => (n > 1048576 ? (n / 1048576).toFixed(1) + ' MB'
    : Math.max(1, Math.round(n / 1024)) + ' KB');
  const when = (t) => new Date(t * 1000).toLocaleString('zh-CN',
    { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' });
  const trs = files.map((f) => '<tr>'
    + '<td class="mono" title="' + esc(f.file_id) + '" style="padding:4px 8px;border-bottom:1px solid #f2f4f8;'
    + 'max-width:420px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">'
    + esc(f.filename) + '</td>'
    + '<td style="padding:4px 8px;border-bottom:1px solid #f2f4f8;color:#6b7280">' + size(f.size) + '</td>'
    + '<td style="padding:4px 8px;border-bottom:1px solid #f2f4f8;color:#6b7280">' + when(f.mtime) + '</td>'
    + '<td style="padding:4px 8px;border-bottom:1px solid #f2f4f8">'
    + '<button class="btn sm ghost" data-peek="' + esc(f.file_id) + '">预览</button> '
    + '<button class="btn sm ghost" data-del="' + esc(f.file_id) + '">删除</button></td></tr>').join('');

  host.innerHTML = '<div class="card tight">'
    + '<div class="row spread"><b>我的数据</b><span class="sub">' + files.length
    + ' 份，最近上传在前</span></div>'
    + '<div class="sub" style="margin:4px 0 8px">平台上所有上传过的表。工具页「存为数据集」的产物也在这里，'
    + '任何卡片的「最近上传」都能直接选。</div>'
    + '<div style="max-height:260px;overflow:auto;border:1px solid #e6e9f0;border-radius:6px">'
    + '<table style="width:100%;border-collapse:collapse;font-size:11.5px">'
    + '<thead><tr style="background:#f5f7fb;color:#3a4252;text-align:left">'
    + '<th style="padding:5px 8px;border-bottom:1px solid #e6e9f0">文件名</th>'
    + '<th style="padding:5px 8px;border-bottom:1px solid #e6e9f0;width:70px">大小</th>'
    + '<th style="padding:5px 8px;border-bottom:1px solid #e6e9f0;width:96px">上传时间</th>'
    + '<th style="padding:5px 8px;border-bottom:1px solid #e6e9f0;width:124px">操作</th>'
    + '</tr></thead><tbody>' + trs + '</tbody></table></div>'
    + '<div id="ds-peek" style="margin-top:8px"></div></div>';

  host.onclick = async (e) => {
    const pk = e.target.closest('[data-peek]');
    const dl = e.target.closest('[data-del]');
    if (pk) {
      const box = view.querySelector('#ds-peek');
      box.innerHTML = '<div class="sub">读取中…</div>';
      try {
        const r = await fetch('/api/caps/raw?ref=' + encodeURIComponent(pk.dataset.peek));
        const d = await r.json();
        if (!r.ok || d.ok === false) throw new Error(d.detail || d.error || r.statusText);
        const lines = String(d.text || '').split(/\r?\n/).filter((l) => l.trim() !== '').slice(0, 7);
        box.innerHTML = '<div class="sub" style="margin-bottom:4px">' + esc(d.filename)
          + ' · ' + d.rows + ' 行 × ' + (d.columns || []).length + ' 列（预览前 '
          + Math.max(0, lines.length - 1) + ' 行）</div>'
          + '<div style="max-height:200px;overflow:auto;border:1px solid #eceff5;border-radius:5px">'
          + '<table style="border-collapse:collapse;font-size:11px;font-family:Consolas,monospace">'
          + lines.map((line, i) => '<tr>' + line.split(',').map((c) => '<td style="border:1px solid #eceff5;'
            + 'padding:2px 6px;white-space:nowrap;' + (i === 0 ? 'background:#f5f7fb;font-weight:600;' : '')
            + '">' + esc(c.replace(/^"|"$/g, '')) + '</td>').join('') + '</tr>').join('')
          + '</table></div>';
      } catch (err) {
        box.innerHTML = '<div class="sub">预览失败：' + esc(err.message) + '</div>';
      }
      return;
    }
    if (dl) {
      const ref = dl.dataset.del;
      if (!confirm('删除这份上传数据？\n' + ref + '\n\n已跑完的任务结果不受影响，但重新运行时找不到这份文件。')) return;
      try {
        const r = await fetch('/api/caps/uploads?ref=' + encodeURIComponent(ref), { method: 'DELETE' });
        const d = await r.json();
        if (!r.ok || d.ok === false) throw new Error(d.detail || d.error || r.statusText);
        toast('已删除：' + d.deleted);
        renderMyData(view);
      } catch (err) {
        toast('删除失败：' + err.message, true);
      }
    }
  };
}
