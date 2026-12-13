/* 受控导出的通用入口：一行按钮 + 一个格式选择 + 一次确认。
 *
 * 为什么做成共享组件而不是各页面自己写：
 *   - "导出当前筛选"和"导出选中"的**语义**必须一致（选中优先于筛选），
 *     各写一遍迟早出现"医案页导的是筛选结果、方剂页导的是全部"；
 *   - 预览里的行数与列提示是防误操作的关键，只能有一处实现。
 *
 * 这个文件不依赖任何页面的内部状态，只要求调用方给：
 *   resource  资源名（formula / case / target）
 *   query     与列表页**完全相同**的筛选条件（保证"导出=我看到的那批"）
 *   selected  选中的记录 ID 列表（空数组表示按筛选导出）
 *   mount     挂载点 DOM
 */
(function () {
  if (window.Exporter) return;

  const R = { formula: '方剂', case: '医案', target: '靶点' };

  function esc(s) {
    return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }

  function toast(msg, bad) {
    if (window.toast) return window.toast(msg, bad);
    const t = document.createElement('div');
    t.textContent = msg;
    t.style.cssText = 'position:fixed;left:50%;bottom:32px;transform:translateX(-50%);'
      + 'background:' + (bad ? '#c93b3b' : '#1f2937') + ';color:#fff;padding:9px 16px;'
      + 'border-radius:8px;font-size:13px;z-index:9999';
    document.body.appendChild(t);
    setTimeout(() => t.remove(), 2600);
  }

  async function post(url, body) {
    const r = await fetch(url, {
      method: 'POST', credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    if (!r.ok) {
      let msg = '导出失败（' + r.status + '）';
      try {
        const d = await r.json();
        const det = d.detail;
        msg = (det && det.message) || (typeof det === 'string' ? det : msg);
        const advice = det && det.advice;
        if (advice) msg += '｜' + advice;
      } catch (e) { /* 非 JSON 响应 */ }
      throw new Error(msg);
    }
    return r;
  }

  /* 渲染按钮组。state 由调用方持有，每次列表刷新后重挂一次即可。 */
  function mount(host, state) {
    if (!host) return;
    const n = (state.selected || []).length;
    host.innerHTML = ''
      + '<div class="xp">'
      + '  <span class="xp-lb">导出</span>'
      + (n
        ? '<button class="btn sm primary" data-x="sel">选中 ' + n + ' 条</button>'
        : '<button class="btn sm" data-x="cur">当前筛选结果</button>')
      + (n ? '<button class="btn sm" data-x="cur">按筛选导出</button>' : '')
      + '  <select class="xp-fmt" title="导出格式">'
      + '    <option value="csv">CSV</option>'
      + '    <option value="xlsx">XLSX</option>'
      + '  </select>'
      + '  <span class="xp-hint"></span>'
      + '</div>';
    const fmt = host.querySelector('.xp-fmt');

    // 记住上次选的格式：有人只做 R 分析（要 CSV），每次重选很烦
    try {
      const last = localStorage.getItem('kunai.export.fmt');
      if (last) fmt.value = last;
    } catch (e) { /* 隐私模式 */ }
    fmt.onchange = () => {
      try { localStorage.setItem('kunai.export.fmt', fmt.value); } catch (e) { /* ignore */ }
    };

    const go = async (useSel) => {
      const ids = useSel ? (state.selected || []) : [];
      const body = {
        resources: [state.resource], format: fmt.value, ids: ids,
        query: state.query || {},
      };
      const hint = host.querySelector('.xp-hint');
      hint.textContent = '正在统计…';
      let prev;
      try {
        const response = await post('/api/export/preview', body);
        prev = await response.json();
      } catch (e) {
        hint.textContent = '';
        toast(e.message, true);
        return;
      }
      const it = (prev.resources || [])[0];
      if (!it || !it.count) { hint.textContent = ''; toast('没有可导出的数据', true); return; }
      // 用后端给的真实命中数（hit_total）判断截断：
      // 取数时已按上限截过，拿 count 去比永远不成立。
      const capNote = it.truncated
        ? '（实际命中 ' + it.hit_total + ' 行，超出上限将只导出前 ' + it.count + ' 行）' : '';
      // 源数据稀疏的列先提醒：用户看到导出表大片空白时才知道不是导出坏了
      const sparse = Object.entries(it.fill || {})
        .filter(([, v]) => v < 60).map(([k, v]) => k + ' ' + v + '%');
      const ok = window.confirm(
        '将导出「' + (R[it.resource] || it.resource) + '」' + it.count + ' 行'
        + capNote + '。\n格式：' + body.format.toUpperCase()
        + '\n列：' + it.headers.join('、')
        + (sparse.length ? '\n\n注意：以下列源数据本身有空缺 —— ' + sparse.join('，') : '')
        + '\n\n继续？');
      if (!ok) { hint.textContent = ''; return; }
      hint.textContent = '正在生成…';
      try {
        const res = await post('/api/export', body);
        const blob = await res.blob();
        // 文件名从响应头取（后端做过 RFC 5987 编码），取不到就自己起一个
        let name = 'kunai_' + (R[it.resource] || 'export') + '.' + body.format;
        const cd = res.headers.get('content-disposition') || '';
        const m = /filename\*=UTF-8''([^;]+)/i.exec(cd);
        if (m) { try { name = decodeURIComponent(m[1]); } catch (e) { /* 保留默认 */ } }
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url; a.download = name;
        document.body.appendChild(a); a.click(); a.remove();
        setTimeout(() => URL.revokeObjectURL(url), 4000);
        hint.textContent = '已导出 ' + it.count + ' 行';
        toast('已导出 ' + name);
      } catch (e) {
        hint.textContent = '';
        toast(e.message, true);
      }
    };

    host.querySelector('[data-x="sel"]')?.addEventListener('click', () => go(true));
    host.querySelector('[data-x="cur"]')?.addEventListener('click', () => go(false));
    if (state.resource !== 'formula' && fmt.value === 'csv' && n === 0) {
      host.querySelector('.xp-hint').textContent = 'CSV 单表；多资源请用 XLSX';
    }
  }

  window.Exporter = { mount: mount };
})();
