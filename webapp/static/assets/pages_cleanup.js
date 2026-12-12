/* 存储清理：把 var/ 里过期的东西按规则移进回收站，控制体积不再无限涨。
 *
 * 这一页的设计原则是「先看清、再动手」：
 * 默认只扫描不删除，列出每一条将被移动的内容、多大、多久没动过、按哪条规则命中；
 * 用户确认后才执行，执行结果进回收站，随时能整批恢复。
 */
'use strict';

const CleanState = { status: null, preview: null, busy: false };

/* FastAPI 的错误放在 detail 里，全局 api() 只读 error，会退化成 "500 Internal Server Error"。
 * 存盘清理的报错必须说人话（"需要先预览确认"、"批次 ID 非法"），所以这里单独包一层。 */
async function clApi(path, opts) {
  const res = await fetch(path, Object.assign({ headers: { 'Content-Type': 'application/json' } }, opts));
  let data = {};
  try { data = await res.json(); } catch (e) { data = {}; }
  if (!res.ok || data.ok === false) {
    throw new Error(data.detail || data.error || (res.status + ' ' + res.statusText));
  }
  return data;
}

function fmtVol(mb) {
  if (mb >= 1024) return (mb / 1024).toFixed(2) + ' GB';
  if (mb >= 1) return mb.toFixed(1) + ' MB';
  return Math.round(mb * 1024) + ' KB';
}

function fmtTime(sec) {
  if (!sec) return '—';
  const d = new Date(sec * 1000);
  const pad = (n) => String(n).padStart(2, '0');
  return `${d.getMonth() + 1}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function fmtAgo(sec) {
  if (!sec) return '未运行';
  const diff = Math.max(0, Date.now() / 1000 - sec);
  if (diff < 3600) return Math.round(diff / 60) + ' 分钟前';
  if (diff < 86400) return Math.round(diff / 3600) + ' 小时前';
  return Math.round(diff / 86400) + ' 天前';
}

Pages.cleanup = function (view) {
  setTitle('存储清理', '<a href="#/">科研工作台</a> / 存储清理', null);
  view.onclick = null;
  view.innerHTML = '<div class="empty">正在读取体积…</div>';
  CleanState.preview = null;
  loadCleanStatus(view);
};

async function loadCleanStatus(view) {
  let data;
  try {
    data = await clApi('/api/cleanup/status');
  } catch (e) {
    view.innerHTML = '<div class="empty">读取失败：' + esc(e.message) + '</div>';
    return;
  }
  CleanState.status = data;
  const cfg = data.config || {};
  const ov = data.overview || {};
  const targets = data.targets || [];

  const rows = (ov.top || []).map((r) => ''
    + '<tr><td><b>' + esc(r.name) + '</b>' + (r.file ? ' <span class="muted">文件</span>' : '') + '</td>'
    + '<td style="text-align:right">' + fmtVol(r.mb) + '</td>'
    + '<td>' + (r.protected
      ? '<span class="chip ok">受保护</span>'
      : '<span class="chip">可清理</span>') + '</td></tr>').join('');

  const targetRows = targets.map((t) => ''
    + '<tr>'
    + '<td><b>' + esc(t.label) + '</b>' + (t.risky ? ' <span class="chip err">高风险</span>' : '')
    + '<div class="muted" style="font-size:12px">' + esc(t.hint) + '</div></td>'
    + '<td style="text-align:center"><input type="checkbox" data-tt="' + esc(t.id) + '"'
    + (t.enabled ? ' checked' : '') + '></td>'
    + '<td style="text-align:center;white-space:nowrap">'
    + '<input type="number" min="1" max="3650" value="' + (t.keep_days || 7) + '"'
    + ' data-tk="' + esc(t.id) + '" style="width:72px"></td>'
    + '<td class="muted" style="font-size:12px">' + esc((t.patterns || []).join('  ')) + '</td>'
    + '</tr>').join('');

  view.innerHTML = ''
    + '<div class="card">'
    + '  <div class="row" style="justify-content:space-between">'
    + '    <div><h2 style="margin:0">当前占用 ' + fmtVol(ov.var_mb || 0) + '</h2>'
    + '      <div class="sub">回收站 ' + fmtVol((ov.top || []).filter((r) => r.name === '_trash')
      .reduce((s, r) => s + r.mb, 0)) + ' · 下次自动清理 ' + fmtTime(data.next_run_at)
    + ' · 上次 ' + fmtAgo(data.next_run_at ? data.next_run_at - (cfg.interval_hours || 24) * 3600 : 0)
    + '</div></div>'
    + '    <div class="row">'
    + '      <button class="btn sm ghost" id="cl-scan">扫描预览</button>'
    + '      <button class="btn sm" id="cl-run">执行清理</button>'
    + '    </div>'
    + '  </div>'
    + '</div>'
    + '<div class="card"><h3 style="margin-top:0">占用构成</h3>'
    + '  <table class="grid"><thead><tr><th>目录</th><th style="text-align:right">占用</th><th>状态</th></tr></thead>'
    + '  <tbody>' + rows + '</tbody></table>'
    + '  <div class="sub" style="margin-top:8px">受保护目录（'
    + esc((data.protected || []).join(' / ')) + '）永远不会被清理，配置里也改不了。</div>'
    + '</div>'
    + '<div class="card"><h3 style="margin-top:0">清理规则</h3>'
    + '  <div class="row" style="margin-bottom:12px">'
    + '    <label class="row" style="gap:6px"><input type="checkbox" id="cl-enabled"'
    + (cfg.enabled ? ' checked' : '') + '> 启用定时清理</label>'
    + '    <label>周期 <input type="number" id="cl-interval" min="1" max="720" value="'
    + (cfg.interval_hours || 24) + '" style="width:74px"> 小时</label>'
    + '    <label>回收站保留 <input type="number" id="cl-trashdays" min="1" max="365" value="'
    + (cfg.trash_keep_days || 15) + '" style="width:70px"> 天</label>'
    + '  </div>'
    + '  <table class="grid"><thead><tr><th>清理范围</th><th>启用</th><th>保留天数</th><th>匹配</th></tr></thead>'
    + '  <tbody>' + targetRows + '</tbody></table>'
    + '  <div style="margin-top:12px">'
    + '    <label>排除规则（每行一条，相对 var 的路径，支持 * 通配；命中的永不清理）</label>'
    + '    <textarea id="cl-exclude" rows="3" style="width:100%" placeholder="uploads/重要数据*.xlsx">'
    + esc((cfg.exclude || []).join('\n')) + '</textarea>'
    + '  </div>'
    + '  <div class="row" style="margin-top:10px">'
    + '    <button class="btn sm" id="cl-save">保存规则</button>'
    + '    <span class="sub" id="cl-save-msg"></span>'
    + '  </div>'
    + '</div>'
    + '<div id="cl-expiring"></div>'
    + '<div id="cl-preview"></div>'
    + '<div class="card" id="cl-purges"><h3 style="margin-top:0">销毁记录</h3><div class="empty">读取中…</div></div>'
    + '<div class="card" id="cl-trash"><h3 style="margin-top:0">回收站</h3><div class="empty">读取中…</div></div>'
    + '<div class="card" id="cl-history"><h3 style="margin-top:0">执行日志</h3><div class="empty">读取中…</div></div>';

  $('#cl-scan').onclick = () => cleanPreview();
  $('#cl-run').onclick = () => cleanRun();
  $('#cl-save').onclick = () => cleanSave();
  loadExpiring();
  loadPurges();
  loadTrash();
  loadHistory();
}

/* 销毁记录：谁在什么时候把什么永久删掉了。
 *
 * 回收站只管「还能捞回来」的那部分；真正删掉的需要另给一个视角，
 * 否则用户永远不知道自己的数据是「还在回收站」还是「已经没了」。 */
async function loadPurges() {
  const box = $('#cl-purges');
  if (!box) return;
  let d;
  try {
    d = await clApi('/api/cleanup/purges?limit=50');
  } catch (e) {
    box.innerHTML = '<h3 style="margin-top:0">销毁记录</h3>'
      + '<div class="sub">读不到：' + esc(e.message) + '</div>';
    return;
  }
  const rows = d.rows || [];
  if (!rows.length) {
    box.innerHTML = '<h3 style="margin-top:0">销毁记录</h3>'
      + '<div class="sub">没有销毁记录。数据到期先先进回收站，留 15 天可恢复；'
      + '含未处理准标识的文件不进回收站，会直接销毁并记在这里。</div>'
      + '<div class="sub" style="margin-top:6px">销毁不可撤销——到期前 3 天会在上方'
      + '「即将超期的上传」里列出，想保住某份就把它写进排除规则。</div>';
    return;
  }
  const body = rows.map((r) => ''
    + '<tr><td style="white-space:nowrap">' + esc((r.ts || '').replace('T', ' ')) + '</td>'
    + '<td><b>' + esc(r.file_id || r.batch || '—') + '</b>'
    + (r.run_id ? '<div class="muted" style="font-size:12px">run ' + esc(r.run_id) + '</div>' : '')
    + (r.batch ? '<div class="muted" style="font-size:12px">批次 ' + esc(r.batch) + '</div>' : '')
    + '</td>'
    + '<td style="text-align:right">' + (r.n_entries != null ? r.n_entries : '—') + '</td>'
    + '<td class="muted" style="font-size:12px">' + esc(r.reason || r.summary || '') + '</td></tr>')
    .join('');
  const first = rows[0] || {};
  box.innerHTML = '<h3 style="margin-top:0">销毁记录（最近 ' + rows.length + ' 条）</h3>'
    + '<div class="sub">只读，来自审计流水。销毁不可撤销——这一栏是用来回答'
    + '「我的数据还在不在」的。</div>'
    + '<div class="tbl" style="margin-top:10px"><table><thead><tr><th>时间</th>'
    + '<th>对象</th><th style="text-align:right">条目</th><th>原因</th></tr></thead>'
    + '<tbody>' + body + '</tbody></table></div>'
    + (first.file_id
      ? '<div style="margin-top:10px"><button class="btn sm ghost" id="cl-pg-export">'
        + '导出「' + esc(first.file_id) + '」的处理记录</button>'
        + '<span class="sub" id="cl-pg-msg"></span></div>' : '');
  const btn = $('#cl-pg-export');
  if (btn) {
    btn.onclick = async () => {
      const msg = $('#cl-pg-msg');
      try {
        const r = await clApi('/api/workbench/audit/export?file_id='
          + encodeURIComponent(first.file_id));
        const blob = new Blob([r.markdown || ''], { type: 'text/markdown;charset=utf-8' });
        const a = document.createElement('a');
        a.href = URL.createObjectURL(blob);
        a.download = r.filename || '数据处理记录.md';
        document.body.appendChild(a); a.click();
        setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 0);
      } catch (e) { if (msg) msg.textContent = '导出失败：' + e.message; }
    };
  }
}

/* 即将超期的上传。
 *
 * 留期写在策略里，用户看不到；带残留准标识的那批更是连回收站都不进。
 * 不提前说一声，数据没了才问「我的表呢」——所以这里连处置方式一起标出来。 */
async function loadExpiring() {
  const box = $('#cl-expiring');
  if (!box) return;
  let d;
  try {
    d = await clApi('/api/cleanup/expiring?within_days=3');
  } catch (e) {
    box.innerHTML = '<div class="card"><h3 style="margin-top:0">即将超期的上传</h3>'
      + '<div class="sub">读不到预警：' + esc(e.message) + '</div></div>';
    return;
  }
  const items = d.items || [];
  const c = d.counts || {};
  if (!items.length) {
    box.innerHTML = '<div class="card"><h3 style="margin-top:0">即将超期的上传</h3>'
      + '<div class="sub">未来 3 天内没有上传到期（留期 ' + (d.retention_days || 14)
      + ' 天）。到期的会先进回收站，留 15 天可恢复。</div></div>';
    return;
  }
  const rows = items.map((it) => ''
    + '<tr><td><b>' + esc(it.filename) + '</b>'
    + '<div class="muted" style="font-size:12px">file_id ' + esc(it.file_id) + '</div></td>'
    + '<td style="text-align:right">' + fmtVol(it.size_mb) + '</td>'
    + '<td style="text-align:right">' + it.age_days + ' 天</td>'
    + '<td style="text-align:right"><b>' + (it.overdue ? '已到期' : it.left_days + ' 天') + '</b></td>'
    + '<td>' + (it.action === 'purge'
      ? '<span class="chip err">直接销毁</span>'
        + '<div class="muted" style="font-size:12px">检出准标识但未自动处理（'
        + esc(it.level) + '），不进回收站</div>'
      : '<span class="chip">进回收站</span>'
        + '<div class="muted" style="font-size:12px">可整批恢复</div>') + '</td></tr>').join('');
  box.innerHTML = '<div class="card"><h3 style="margin-top:0">即将超期的上传（'
    + items.length + '）</h3>'
    + '<div class="sub">' + (c.purge ? '<b>' + c.purge + '</b> 份到期直接销毁、' : '')
    + (c.trash || 0) + ' 份进回收站（留 15 天可恢复）。留期 ' + (d.retention_days || 14)
    + ' 天，从上传时间算。想保住某份，在「排除规则」里写下它的路径。</div>'
    + '<div class="tbl" style="margin-top:10px"><table><thead><tr><th>文件</th>'
    + '<th style="text-align:right">大小</th><th style="text-align:right">已存</th>'
    + '<th style="text-align:right">剩余</th><th>到期处置</th></tr></thead>'
    + '<tbody>' + rows + '</tbody></table></div></div>';
}

function cleanCollectConfig() {
  const targets = {};
  $$('#view [data-tt]').forEach((box) => {
    targets[box.dataset.tt] = {
      enabled: box.checked,
      keep_days: parseInt(($(`#view [data-tk="${box.dataset.tt}"]`) || {}).value, 10) || 7,
    };
  });
  return {
    enabled: $('#cl-enabled').checked,
    interval_hours: parseFloat($('#cl-interval').value) || 24,
    trash_keep_days: parseInt($('#cl-trashdays').value, 10) || 15,
    exclude: $('#cl-exclude').value.split('\n').map((s) => s.trim()).filter(Boolean),
    targets,
  };
}

async function cleanSave() {
  const btn = $('#cl-save');
  btn.disabled = true;
  try {
    const res = await clApi('/api/cleanup/config', {
      method: 'PUT', body: JSON.stringify(cleanCollectConfig()),
    });
    $('#cl-save-msg').textContent = '已保存，下次定时按新规则执行';
    cleanLoadedConfig(res.config);
    toast('规则已保存');
  } catch (e) {
    $('#cl-save-msg').textContent = '保存失败：' + e.message;
  } finally {
    btn.disabled = false;
  }
}

function cleanLoadedConfig(cfg) {
  if (!cfg) return;
  if ($('#cl-enabled')) $('#cl-enabled').checked = !!cfg.enabled;
  if ($('#cl-interval')) $('#cl-interval').value = cfg.interval_hours;
  if ($('#cl-trashdays')) $('#cl-trashdays').value = cfg.trash_keep_days;
}

async function cleanPreview() {
  const box = $('#cl-preview');
  box.innerHTML = '<div class="card"><div class="empty">正在扫描…</div></div>';
  try {
    const data = await clApi('/api/cleanup/preview', { method: 'POST' });
    CleanState.preview = data;
    renderCleanPreview(data);
  } catch (e) {
    box.innerHTML = '<div class="card"><div class="empty">扫描失败：' + esc(e.message) + '</div></div>';
  }
}

function renderCleanPreview(data) {
  const box = $('#cl-preview');
  const pendingNote = data.pending_count
    ? '<div class="sub" style="margin-top:10px">另有 ' + data.pending_count + ' 项共 '
      + fmtVol(data.pending_mb) + ' 在清理范围内但还没到期（'
      + (data.pending || []).slice(0, 3).map((p) => esc(p.rel) + ' ' + p.left_days + ' 天')
        .join('、')
      + (data.pending_count > 3 ? ' 等' : '') + '）。要提前清，把对应范围的保留天数调小再试。</div>'
    : '';

  if (!data.count) {
    box.innerHTML = '<div class="card"><h3 style="margin-top:0">扫描结果</h3>'
      + '<div class="sub">没有到期内容，所有数据都在保留期内。</div>'
      + pendingNote + '</div>';
    return;
  }
  const byTarget = data.by_target || {};
  const head = Object.keys(byTarget).map((k) =>
    `<span class="chip">${esc(k)} · ${byTarget[k].files} 项 · ${fmtVol(byTarget[k].mb)}</span>`).join(' ');
  const rows = (data.items || []).map((it) => ''
    + '<tr><td class="mono" style="font-size:12px">' + esc(it.rel) + '</td>'
    + '<td style="text-align:right">' + fmtVol(it.size_mb) + '</td>'
    + '<td style="text-align:right">' + it.age_days + ' 天</td>'
    + '<td style="text-align:right">' + it.keep_days + ' 天</td></tr>').join('');

  box.innerHTML = '<div class="card">'
    + '<div class="row" style="justify-content:space-between">'
    + '  <h3 style="margin:0">扫描结果：' + data.count + ' 项，共 ' + fmtVol(data.total_mb) + '</h3>'
    + '  <button class="btn sm" id="cl-run2">确认清理这 ' + data.count + ' 项</button>'
    + '</div>'
    + '<div class="row" style="margin:10px 0">' + head + '</div>'
    + '<div class="tbl"><table><thead><tr><th>路径</th><th style="text-align:right">大小</th>'
    + '<th style="text-align:right">已放置</th><th style="text-align:right">保留期</th></tr></thead>'
    + '<tbody>' + rows + '</tbody></table></div>'
    + '<div class="sub" style="margin-top:8px">执行后全部移入回收站，'
    + (CleanState.status ? CleanState.status.config.trash_keep_days : 15)
    + ' 天内可整批恢复。</div>'
    + pendingNote
    + '</div>';
  const btn = $('#cl-run2');
  if (btn) btn.onclick = () => cleanRun();
}

async function cleanRun() {
  if (CleanState.busy) return;
  const n = CleanState.preview ? CleanState.preview.count : 0;
  const msg = n
    ? `将把 ${n} 项内容移入回收站（可在回收站恢复）。继续？`
    : '还没有预览结果。将按当前规则扫描并清理，内容会移入回收站。继续？';
  if (!confirm(msg)) return;

  CleanState.busy = true;
  try {
    const res = await clApi('/api/cleanup/run', {
      method: 'POST', body: JSON.stringify({ confirm: true }),
    });
    const r = res.report || {};
    toast(`已清理 ${r.moved} 项，释放 ${fmtVol(r.mb_moved)}`);
    CleanState.preview = null;
    await loadCleanStatus($('#view'));
    loadTrash();
    loadHistory();
  } catch (e) {
    toast('清理失败：' + e.message, true);
  } finally {
    CleanState.busy = false;
  }
}

async function loadTrash() {
  const box = $('#cl-trash');
  if (!box) return;
  let data;
  try { data = await clApi('/api/cleanup/trash'); }
  catch (e) { box.innerHTML = '<h3 style="margin-top:0">回收站</h3><div class="empty">读取失败</div>'; return; }

  const items = data.items || [];
  if (!items.length) {
    box.innerHTML = '<h3 style="margin-top:0">回收站</h3><div class="sub">空。清理过的内容会先放这里，到期才真正删除。</div>';
    return;
  }
  const rows = items.map((b) => ''
    + '<tr><td class="mono" style="font-size:12px">' + esc(b.run_id) + '</td>'
    + '<td>' + fmtTime(b.at) + '</td>'
    + '<td style="text-align:right">' + b.files + ' 项</td>'
    + '<td style="text-align:right">' + fmtVol(b.mb) + '</td>'
    + '<td class="muted" style="font-size:12px">' + esc((b.preview || []).join('、')) + '</td>'
    + '<td><button class="btn sm ghost" data-restore="' + esc(b.run_id) + '">恢复</button></td></tr>').join('');

  box.innerHTML = '<h3 style="margin-top:0">回收站 <span class="sub">' + items.length + ' 批</span></h3>'
    + '<div class="tbl"><table><thead><tr><th>批次</th><th>时间</th><th style="text-align:right">条目</th>'
    + '<th style="text-align:right">大小</th><th>内容</th><th></th></tr></thead><tbody>'
    + rows + '</tbody></table></div>';

  $$('#cl-trash [data-restore]').forEach((btn) => {
    btn.onclick = async () => {
      if (!confirm('把这一批内容放回原位置？已存在同名文件时不会覆盖。')) return;
      btn.disabled = true;
      try {
        const r = await clApi('/api/cleanup/restore/' + encodeURIComponent(btn.dataset.restore),
          { method: 'POST' });
        toast(`已恢复 ${r.restored} 项` + (r.conflicts && r.conflicts.length
          ? `，${r.conflicts.length} 项跳过` : ''));
        loadTrash();
        loadCleanStatus($('#view'));
      } catch (e) {
        toast('恢复失败：' + e.message, true);
        btn.disabled = false;
      }
    };
  });
}

async function loadHistory() {
  const box = $('#cl-history');
  if (!box) return;
  let data;
  try { data = await clApi('/api/cleanup/history?limit=12'); }
  catch (e) { box.innerHTML = '<h3 style="margin-top:0">执行日志</h3><div class="empty">读取失败</div>'; return; }

  const items = data.items || [];
  if (!items.length) {
    box.innerHTML = '<h3 style="margin-top:0">执行日志</h3><div class="sub">还没有执行记录。</div>';
    return;
  }
  box.innerHTML = '<h3 style="margin-top:0">执行日志</h3><div class="tbl"><table><thead><tr>'
    + '<th>时间</th><th>批次</th><th style="text-align:right">清理</th>'
    + '<th style="text-align:right">释放</th><th>范围</th></tr></thead><tbody>'
    + items.map((it) => '<tr><td>' + esc(it.at || '') + '</td>'
      + '<td class="mono" style="font-size:12px">' + esc(it.run_id || '') + '</td>'
      + '<td style="text-align:right">' + (it.moved || 0) + ' 项</td>'
      + '<td style="text-align:right">' + fmtVol(it.mb || 0) + '</td>'
      + '<td class="muted" style="font-size:12px">' + esc((it.targets || []).join('、')) + '</td></tr>')
      .join('')
    + '</tbody></table></div>';
}
