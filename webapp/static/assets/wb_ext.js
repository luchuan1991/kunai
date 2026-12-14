/* 科研工作台扩展：分组与目录权限、资源抽屉、会话内搜索、只读分享、自定义模型。
 *
 * 为什么是独立文件而不是继续往 pages_chat.js 里塞
 * ------------------------------------------------
 * pages_chat.js 已经 1100 多行，管的是「会话怎么渲染、怎么流式」。
 * 这里管的是「工作台周边」：分组绑定哪个目录、资料放哪、分享给谁。
 * 两边共享同一个 Chat 状态对象，但改动的理由不同，分文件更好维护。
 *
 * 挂钩点只有四处（都在 pages_chat.js）：
 *   Pages.chat 里留 #wbx-groups / #wbx-rail 两个空位与两个顶栏按钮；
 *   chatRender 末尾调 WbExt.afterRender()；
 *   chatSend 的请求体里合并 WbExt.modelOverride()。
 */
'use strict';

window.WbExt = (function () {
  if (window.__wbx) return window.__wbx;
  /* pages_chat.js 用 const 声明 Chat，不会成为 window 属性，这里按词法作用域取 */
  const C = () => (typeof Chat !== 'undefined' ? Chat : null);

  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => Array.prototype.slice.call((r || document).querySelectorAll(s));
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const uid = (p) => p + Math.random().toString(36).slice(2, 8);

  const K = {
    g: 'kunai.wb.groups',
    m: 'kunai.wb.models',
    t: 'kunai.wb.tasks',
    a: 'kunai.wb.assets',
  };

  const PERM = {
    files: ['仅本次文件', '只读，回答完即失效'],
    folder: ['选定文件夹', '递归读写该目录'],
    full: ['完全访问', '主目录与已挂载盘可写，系统盘只读'],
  };

  /* 线性图标：统一 stroke=currentColor，尺寸随容器，避免用字符导致各平台字形不一致 */
  const IC = {
    user: '<circle cx="12" cy="8" r="3.4"/><path d="M5 20c1.2-3.6 3.8-5.4 7-5.4s5.8 1.8 7 5.4"/>',
    star: '<path d="M12 3.6l2.6 5.3 5.8.8-4.2 4.1 1 5.8-5.2-2.8-5.2 2.8 1-5.8L3.6 9.7l5.8-.8z"/>',
    skill: '<path d="M4 8h4V4h8v4h4v8h-4v4H8v-4H4z"/>',
    plug: '<path d="M9 3v6M15 3v6"/><path d="M6 9h12v3a6 6 0 0 1-12 0z"/><path d="M12 18v3"/>',
    clock: '<circle cx="12" cy="12" r="8"/><path d="M12 7.5V12l3 2"/>',
    folder: '<path d="M3 7h6l2 2h10v10H3z"/>',
    search: '<circle cx="11" cy="11" r="6"/><path d="M16 16l4 4"/>',
    share: '<path d="M14 4h6v6"/><path d="M20 4l-8 8"/><path d="M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/>',
    spark: '<path d="M12 3l1.6 5.4L19 10l-5.4 1.6L12 17l-1.6-5.4L5 10l5.4-1.6z"/>',
    down: '<path d="M12 4v10"/><path d="M8 11l4 4 4-4"/><path d="M5 20h14"/>',
    trash: '<path d="M5 7h14"/><path d="M9 7V4h6v3"/><path d="M7 7l1 13h8l1-13"/>',
    play: '<path d="M8 5l11 7-11 7z"/>',
    pause: '<path d="M9 5v14M15 5v14"/>',
    upload: '<path d="M12 20V8"/><path d="M8 11l4-4 4 4"/><path d="M5 4h14"/>',
    check: '<path d="M5 12l5 5L19 7"/>',
    tcm: '<path d="M3 13.4h3.2l1.9-5.8 2.6 10.2 2.4-7.4 1.7 3h5.2"/>',
    kb: '<path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H19v15H6.5A2.5 2.5 0 0 0 4 20.5z"/>'
      + '<path d="M8 7h7M8 10.5h7"/>',
  };
  function ico(name, size) {
    return '<svg width="' + (size || 15) + '" height="' + (size || 15) + '" viewBox="0 0 24 24" fill="none"'
      + ' stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"'
      + ' aria-hidden="true">' + (IC[name] || '') + '</svg>';
  }
  /* 图标按钮：说明统一走 data-jstip 悬停，不再占用版面 */
  function ib(name, tip, cls, attrs) {
    return '<button class="wbx-ib ' + (cls || '') + '" data-jstip="' + esc(tip) + '"'
      + (attrs || '') + '>' + ico(name) + '</button>';
  }

  const S = {
    gid: 'g_default',
    groups: [],
    models: [],
    model: '',          // 当前自定义模型 id
    tasks: [],
    assets: [],         // {id, kind:'assistant'|'expert', name, desc, prompt, uses}
    skills: [],
    search: { open: false, q: '', hits: [], cur: -1 },
    taskTimer: null,
  };

  /* ---------------- 存储 ---------------- */
  function read(key, dft) {
    try {
      const v = JSON.parse(localStorage.getItem(key) || 'null');
      return v == null ? dft : v;
    } catch (e) { return dft; }
  }
  function write(key, val) {
    try { localStorage.setItem(key, JSON.stringify(val)); } catch (e) { /* 满了就算了 */ }
  }

  // Legacy keys must not be reused across sessions or account changes.
  function modelMetadata(records) {
    if (!Array.isArray(records)) return [];
    return records.filter((m) => m && typeof m === 'object')
      .map(({ id, name, proto, base, model }) => ({ id, name, proto, base, model }));
  }
  {
    const legacyModels = read(K.m, null);
    if (legacyModels) {
      try {
        localStorage.removeItem(K.m);
        write(K.m, modelMetadata(legacyModels));
      } catch (e) { /* storage disabled */ }
    }
  }
  const temporaryKeys = new Map();
  window.addEventListener('pagehide', () => temporaryKeys.clear());

  function load() {
    const g = read(K.g, null) || {
      gid: 'g_default',
      list: [{ id: 'g_default', name: '科研工作台', dir: '', state: 'ready', perm: 'full' }],
    };
    S.groups = g.list || [];
    S.gid = g.gid || (S.groups[0] && S.groups[0].id) || 'g_default';
    if (!S.groups.length) {
      S.groups = [{ id: 'g_default', name: '科研工作台', dir: '', state: 'ready', perm: 'full' }];
    }
    S.models = modelMetadata(read(K.m, []));
    S.tasks = read(K.t, []);
    S.assets = read(K.a, [
      { id: 'a1', kind: 'assistant', name: '数据评审助理', desc: '检查表格口径与缺失，指出不可复现的步骤', prompt: '你是临床数据评审助理，先核对变量定义与缺失，再给结论。', uses: 12 },
      { id: 'a2', kind: 'expert', name: '岐黄 · 医学AI科学家', desc: '临床预测模型、证候客观化与标书撰写', prompt: '你是医工交叉科研助手，坚持临床问题驱动。', uses: 128 },
      { id: 'a3', kind: 'expert', name: '专业研报底稿助手', desc: '把结论写成人能看懂的三段式', prompt: '你是研报写作助手，先说结论再给证据。', uses: 46 },
    ]);
  }
  function saveGroups() { write(K.g, { gid: S.gid, list: S.groups }); }
  function group() { return S.groups.find((x) => x.id === S.gid) || S.groups[0]; }

  /* ---------------- 小工具 ---------------- */
  function toast(msg, bad) {
    if (window.toast) return window.toast(msg, bad);
    console.log('[wbx]', msg);
  }

  function pop(anchor, html, onPick) {
    closePop();
    const m = document.createElement('div');
    m.className = 'wbx-pop';
    m.id = 'wbx-pop';
    m.innerHTML = html;
    document.body.appendChild(m);
    const r = anchor.getBoundingClientRect();
    let x = r.left;
    let y = r.bottom + 6;
    if (x + m.offsetWidth > innerWidth - 8) x = innerWidth - m.offsetWidth - 8;
    if (y + m.offsetHeight > innerHeight - 8) y = Math.max(8, r.top - m.offsetHeight - 6);
    m.style.left = x + 'px';
    m.style.top = y + 'px';
    m.addEventListener('click', (e) => {
      const it = e.target.closest('[data-k]');
      if (!it) return;
      e.stopPropagation();
      closePop();
      if (onPick) onPick(it.dataset.k);
    });
    setTimeout(() => document.addEventListener('click', closePop, { once: true }), 0);
    return m;
  }
  function closePop() { const m = $('#wbx-pop'); if (m) m.remove(); }

  function modal(title, bodyHtml, opts) {
    const o = opts || {};
    let mask = $('#wbx-mask');
    if (mask) mask.remove();
    mask = document.createElement('div');
    mask.id = 'wbx-mask';
    mask.className = 'wbx-mask';
    mask.innerHTML = '<div class="wbx-modal"><h3>' + esc(title) + '</h3>'
      + '<div class="wbx-mbody">' + bodyHtml + '</div>'
      + '<div class="wbx-mfoot"><button class="wbx-btn" data-x>取消</button>'
      + '<button class="wbx-btn pri" data-ok>' + esc(o.ok || '确定') + '</button></div></div>';
    document.body.appendChild(mask);
    const close = () => mask.remove();
    mask.querySelector('[data-x]').onclick = close;
    mask.querySelector('[data-ok]').onclick = () => {
      if (o.onOk && o.onOk(mask) === false) return;
      close();
    };
    mask.addEventListener('click', (e) => { if (e.target === mask) close(); });
    const f = mask.querySelector('input,textarea,select');
    if (f) setTimeout(() => f.focus(), 30);
    return mask;
  }

  async function api(url, opt) {
    const res = await fetch(url, opt);
    const txt = await res.text();
    let d = {};
    try { d = JSON.parse(txt); } catch (e) { d = { detail: txt.slice(0, 200) }; }
    if (!res.ok) throw new Error(d.detail || d.error || res.statusText);
    return d;
  }

  /* ---------------- 分组与权限 ---------------- */
  function groupBarHtml() {
    const g = group();
    const dot = g.state === 'missing' ? 'bad' : g.state === 'readonly' ? 'warn' : 'ok';
    const perm = PERM[g.perm] ? PERM[g.perm][0] : '完全访问';
    return '<div class="wbx-gbar">'
      + '<button class="wbx-gsel" id="wbx-gsel" title="' + esc(g.dir || '未绑定目录')
      + '"><i class="wbx-dot ' + dot + '"></i><span>' + esc(g.name) + '</span><em>⌄</em></button>'
      + '<button class="wbx-gadd" id="wbx-gadd" title="新建分组（需绑定工作区目录）">＋</button>'
      + '</div>'
      + '<div class="wbx-gsub">'
      + '<button class="wbx-perm ' + (g.perm === 'full' ? 'full' : '') + '" id="wbx-perm" title="'
      + esc(PERM[g.perm] ? PERM[g.perm][1] : '') + '">⌾ ' + esc(perm) + '</button>'
      + '<span class="wbx-dir" title="' + esc(g.dir || '') + '">'
      + esc(g.dir || '未绑定目录') + '</span></div>';
  }

  function paintGroupBar() {
    const box = $('#wbx-groups');
    if (!box) return;
    box.innerHTML = groupBarHtml();
    const add = $('#wbx-gadd');
    if (add) add.onclick = (e) => { e.stopPropagation(); newGroup(); };
    const sel = $('#wbx-gsel');
    if (sel) sel.onclick = (e) => { e.stopPropagation(); groupMenu(sel); };
    const perm = $('#wbx-perm');
    if (perm) perm.onclick = (e) => { e.stopPropagation(); permMenu(perm); };
  }

  function groupMenu(anchor) {
    const rows = S.groups.map((g) => '<div class="wbx-mi" data-k="' + g.id + '">'
      + (g.id === S.gid ? '✓ ' : '　') + esc(g.name)
      + '<span class="r">' + esc((g.dir || '未绑定').split(/[\\/]/).pop()) + '</span></div>').join('');
    pop(anchor, '<div class="wbx-mh">选择分组</div>' + rows
      + '<div class="wbx-sep"></div><div class="wbx-mi" data-k="__new">＋ 新建分组</div>'
      + '<div class="wbx-mi" data-k="__relink">重新绑定当前分组目录</div>', (k) => {
      if (k === '__new') { newGroup(); return; }
      if (k === '__relink') { newGroup(true); return; }
      S.gid = k;
      saveGroups();
      paintGroupBar();
      afterRender();
      toast('已切换分组，上下文按分组隔离');
    });
  }

  function permMenu(anchor) {
    const rows = Object.keys(PERM).map((k) => '<div class="wbx-mi" data-k="' + k + '">'
      + (group().perm === k ? '✓ ' : '　') + esc(PERM[k][0])
      + '<span class="r">' + esc(PERM[k][1]) + '</span></div>').join('');
    pop(anchor, '<div class="wbx-mh">文件访问范围</div>' + rows, (k) => {
      group().perm = k;
      saveGroups();
      paintGroupBar();
      toast(k === 'full'
        ? '完全访问：主目录与已挂载盘可写，系统盘只读（由服务端目录校验执行）'
        : '访问范围已更新：' + PERM[k][0]);
    });
  }

  function newGroup(relink) {
    if (relink) {
      modal('重新绑定目录', '<div class="wbx-note">分组「' + esc(group().name)
        + '」原目录：' + esc(group().dir || '未绑定') + '</div>'
        + '<label class="wbx-f">工作区目录<input id="wbx-p-new" placeholder="D:/kunai 或 /Users/me/proj"></label>'
        + '<div class="wbx-note">服务端会校验存在性与写权限；系统目录只读。</div>', {
        ok: '校验并绑定',
        onOk(m) {
          const p = m.querySelector('#wbx-p-new').value.trim();
          if (!p) { toast('请填写目录', true); return false; }
          checkAndBind(p, group());
        },
      });
      return;
    }
    modal('新建分组', '<label class="wbx-f">分组名称<input id="wbx-g-name" maxlength="20" placeholder="例如：影像组学二期"></label>'
      + '<label class="wbx-f">工作区目录<input id="wbx-g-dir" placeholder="D:/work/imaging"></label>'
      + '<div class="wbx-note">一个目录只能属于一个分组；创建后会切到新分组。目录写权限由服务端校验。</div>', {
      ok: '创建',
      onOk(m) {
        const name = m.querySelector('#wbx-g-name').value.trim();
        const dir = m.querySelector('#wbx-g-dir').value.trim();
        if (!name) { toast('分组名必填', true); return false; }
        if (!dir) { toast('必须绑定工作区目录', true); return false; }
        if (S.groups.some((g) => g.dir && g.dir.replace(/\\/g, '/').toLowerCase() === dir.replace(/\\/g, '/').toLowerCase())) {
          toast('该目录已被其他分组占用', true);
          return false;
        }
        checkAndBind(dir, null, name);
        return false;
      },
    });
  }

  async function checkAndBind(dir, existing, name) {
    let d;
    try {
      d = await api('/api/wb/workspace/check', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ path: dir }),
      });
    } catch (e) {
      toast('目录校验失败：' + e.message, true);
      return;
    }
    if (d.state !== 'ready' && d.state !== 'readonly') {
      toast(d.note || '目录不可用', true);
      return;
    }
    const rec = existing || { id: uid('g'), name: name || '新分组', perm: 'folder' };
    rec.dir = d.path;
    rec.state = d.writable ? 'ready' : 'readonly';
    rec.readonly = d.readonly_reason || '';
    if (!existing) {
      S.groups.push(rec);
      S.gid = rec.id;
    }
    saveGroups();
    paintGroupBar();
    afterRender();
    toast(d.writable
      ? '已绑定：' + rec.name + (d.free_gb ? '（剩余 ' + d.free_gb + ' GB）' : '')
      : '已绑定（只读）：' + rec.readonly);
    const m = $('#wbx-mask');
    if (m) m.remove();
  }

  /* ---------------- 自定义模型 ---------------- */
  function modelMenuInto(sel) {
    if (!sel) return;
    const base = (C() && Chat.cfg && Chat.cfg.models) || [];
    const head = base.map((m) => '<option value="' + esc(m) + '">' + esc(m) + '</option>').join('');
    const mine = S.models.map((m) => '<option value="__wbx:' + m.id + '">'
      + esc(m.name) + '（' + (m.proto === 'anthropic' ? 'Anthropic' : 'OpenAI') + '）</option>').join('');
    sel.innerHTML = (base.length ? head : '<option value="">未连接模型</option>') + mine
      + '<option value="__cfg">＋ 配置自定义模型…</option>';
    if (S.model) sel.value = '__wbx:' + S.model;
    else if (C() && Chat.model) sel.value = Chat.model;
  }

  function bindModel() {
    const sel = $('#c-model');
    if (!sel) return;
    modelMenuInto(sel);
    if (sel.dataset.wbxBound) return;
    sel.dataset.wbxBound = '1';
    sel.addEventListener('change', () => {
      const v = sel.value;
      if (v === '__cfg') {
        modelMenuInto(sel);
        configModel();
        return;
      }
      if (v.indexOf('__wbx:') === 0) {
        S.model = v.slice(6);
        const m = S.models.find((x) => x.id === S.model);
        if (m && C()) Chat.model = m.model;
        write(K.m, S.models);
        toast('已切到自定义模型：' + (m ? m.name : ''));
      } else {
        S.model = '';
        if (C()) Chat.model = v;
      }
    });
  }

  function modelOverride() {
    if (!S.model) return {};
    const m = S.models.find((x) => x.id === S.model);
    if (!m) return {};
    return {
      model: m.model || undefined,
      base_url: m.base || undefined,
      api_key: temporaryKeys.get(m.id) || undefined,
      protocol: m.proto || 'openai',
    };
  }

  function configModel() {
    modal('配置自定义模型', ''
      + '<div class="wbx-row2"><label class="wbx-f">显示名称<input id="wbx-m-name" placeholder="我的 DeepSeek"></label>'
      + '<label class="wbx-f">协议<select id="wbx-m-proto">'
      + '<option value="openai">OpenAI 兼容</option><option value="anthropic">Anthropic</option></select></label></div>'
      + '<label class="wbx-f">Base URL<input id="wbx-m-base" placeholder="https://api.deepseek.com/v1"></label>'
      + '<div class="wbx-row2"><label class="wbx-f">模型 ID<input id="wbx-m-id" placeholder="deepseek-chat / claude-sonnet-4"></label>'
      + '<label class="wbx-f">API Key<input id="wbx-m-key" type="password" autocomplete="off" placeholder="sk-..."></label></div>'
      + '<div class="wbx-note">协议差异在服务端吸收：Anthropic 的 max_tokens 必填、system 在顶层、流式事件是 content_block_delta。'
      + '密钥仅本页有效。长期使用请在「模型接入」中保存。</div>'
      + '<div id="wbx-m-test" class="wbx-note"></div>', {
      ok: '保存',
      onOk(m) {
        const name = m.querySelector('#wbx-m-name').value.trim();
        const id = m.querySelector('#wbx-m-id').value.trim();
        if (!name || !id) { toast('名称与模型 ID 必填', true); return false; }
        const rec = {
          id: uid('m'), name,
          proto: m.querySelector('#wbx-m-proto').value,
          base: m.querySelector('#wbx-m-base').value.trim(),
          model: id,
        };
        const key = m.querySelector('#wbx-m-key').value.trim();
        if (key && !rec.base) { toast('请填写密钥对应的模型地址', true); return false; }
        if (key) temporaryKeys.set(rec.id, key);
        S.models.push(rec);
        S.model = rec.id;
        write(K.m, S.models);
        const sel = $('#c-model');
        if (sel) modelMenuInto(sel);
        toast('已保存自定义模型：' + name);
      },
    });
  }

  /* ---------------- 资源抽屉 ---------------- */
  function openDrawer(kind) {
    closeDrawer();
    const d = document.createElement('div');
    d.className = 'wbx-drawer';
    d.id = 'wbx-drawer';
    d.innerHTML = '<div class="wbx-dhead"><b id="wbx-dtitle"></b>'
      + '<button class="wbx-dx" id="wbx-dclose" title="关闭">×</button></div>'
      + '<div class="wbx-dbody" id="wbx-dbody"></div>';
    document.body.appendChild(d);
    $('#wbx-dclose').onclick = closeDrawer;
    renderDrawer(kind);
  }
  function closeDrawer() { const d = $('#wbx-drawer'); if (d) d.remove(); }

  function renderDrawer(kind) {
    const t = $('#wbx-dtitle');
    const b = $('#wbx-dbody');
    if (!b) return;
    if (kind === 'library') { t.textContent = '资料库'; renderLibrary(b); return; }
    if (kind === 'tasks') { t.textContent = '定时任务'; renderTasks(b); return; }
    if (kind === 'skills') { t.textContent = '技能'; renderSkills(b); return; }
    if (kind === 'connectors') { t.textContent = '连接器'; renderConnectors(b); return; }
    if (kind === 'tcm') { t.textContent = '中医药 · 专科工具'; renderTcmTools(b); return; }
    if (kind === 'assistant' || kind === 'experts') {
      t.textContent = kind === 'assistant' ? '助理' : '专家';
      renderAssets(b, kind === 'assistant' ? 'assistant' : 'expert');
      return;
    }
  }

  function renderAssets(b, kind) {
    const list = S.assets.filter((x) => x.kind === kind);
    b.innerHTML = '<div class="wbx-note">'
      + (kind === 'assistant'
        ? '助理是自建常驻角色，可绑定渠道；专家是可分发、只读的角色包。两者共用同一套运行时。'
        : '自建专家默认不授予技能与连接器，需显式勾选，避免权限过大。')
      + '</div>'
      + list.map((x) => '<div class="wbx-card"><b>' + esc(x.name) + '</b><p>' + esc(x.desc) + '</p>'
        + '<div class="wbx-cf"><span>使用 ' + x.uses + '</span><div style="flex:1"></div>'
        + ib('check', '按该角色执行下一轮对话', '', ' data-use="' + x.id + '"')
        + (kind === 'assistant'
          ? '<button class="wbx-ib" data-jstip="绑定微信：需小程序主体、code2session 与订阅消息模板，本轮未接">'
            + ico('share') + '</button>'
          : '<button class="wbx-ib" data-jstip="发布到市场：审核标准未定，本轮未接">'
            + ico('upload') + '</button>')
        + '</div></div>').join('')
      + '<button class="wbx-btn wide" id="wbx-add-asset">＋ 新建' + (kind === 'assistant' ? '助理' : '专家') + '</button>';
    $$('[data-use]', b).forEach((btn) => {
      btn.onclick = () => {
        const a = S.assets.find((x) => x.id === btn.dataset.use);
        if (!a) return;
        if (C()) {
          Chat.attach = { name: '角色：' + a.name, chars: a.prompt.length, text: a.prompt };
          if (window.chatRenderFootHint) chatRenderFootHint();
        }
        closeDrawer();
        toast('已把「' + a.name + '」的角色设定放入附件，下一轮回答按该角色执行');
      };
    });
    $('#wbx-add-asset').onclick = () => {
      modal('新建' + (kind === 'assistant' ? '助理' : '专家'), ''
        + '<label class="wbx-f">名称<input id="wbx-a-name"></label>'
        + '<label class="wbx-f">简介<input id="wbx-a-desc"></label>'
        + '<label class="wbx-f">系统提示<textarea id="wbx-a-prompt" rows="4"></textarea></label>', {
        ok: '创建',
        onOk(m) {
          const name = m.querySelector('#wbx-a-name').value.trim();
          if (!name) { toast('名称必填', true); return false; }
          S.assets.unshift({
            id: uid('a'), kind, name,
            desc: m.querySelector('#wbx-a-desc').value.trim() || '暂无简介',
            prompt: m.querySelector('#wbx-a-prompt').value.trim() || '你是科研助手。',
            uses: 0,
          });
          write(K.a, S.assets);
          renderDrawer(kind === 'assistant' ? 'assistant' : 'experts');
          toast('已创建：' + name);
        },
      });
    };
  }

  async function renderSkills(b) {
    b.innerHTML = '<div class="wbx-note">技能来自平台已安装目录；写入会话时以 /技能名 的形式插到输入框。</div>'
      + '<div id="wbx-skills">读取中…</div>';
    let items = [];
    try {
      const d = await api('/api/skills');
      items = (d.skills || d.items || (Array.isArray(d) ? d : []));
    } catch (e) {
      items = [];
    }
    const box = $('#wbx-skills');
    if (!box) return;
    if (!items.length) {
      box.innerHTML = '<div class="wbx-empty">没读到技能清单（接口 /api/skills 未返回条目）。</div>';
      return;
    }
    box.innerHTML = items.slice(0, 60).map((s) => {
      const name = s.name || s.id || s.skill || '未命名';
      let desc = s.desc_short || s.description || s.desc || s.summary || '';
      if (desc.length > 96) desc = desc.slice(0, 96) + '…';
      const cat = s.category_label || '';
      return '<div class="wbx-card"><b>' + esc(name) + '</b>'
        + (cat ? ' <span class="wbx-tag">' + esc(cat) + '</span>' : '')
        + '<p>' + esc(desc || '（无描述）') + '</p>'
        + '<div class="wbx-cf"><div style="flex:1"></div>'
        + ib('down', '写入输入框（/技能名）', '', ' data-skill="' + esc(name) + '"')
        + '</div></div>';    }).join('');
    $$('[data-skill]', box).forEach((btn) => {
      btn.onclick = () => {
        const inp = $('#c-input');
        if (!inp) return;
        inp.value = (inp.value ? inp.value + ' ' : '') + '/' + btn.dataset.skill;
        inp.focus();
        closeDrawer();
      };
    });
  }

  function renderConnectors(b) {
    b.innerHTML = '<div class="wbx-note">连接器需服务端注册表与密钥托管。当前平台的 MCP 注册表还没有对外接口，'
      + '这里只做本机清单，状态列如实标注。</div>'
      + '<div class="wbx-card"><b>腾讯文档</b><p>HTTP · docs.qq.com</p>'
      + '<div class="wbx-cf"><span class="wbx-tag ok">已连接</span></div></div>'
      + '<div class="wbx-card"><b>企业微信</b><p>stdio · wecom-cli</p>'
      + '<div class="wbx-cf"><span class="wbx-tag ok">已连接</span></div></div>'
      + '<div class="wbx-card"><b>PubMed</b><p>HTTP · eutils.ncbi.nlm.nih.gov</p>'
      + '<div class="wbx-cf"><span class="wbx-tag">未注册</span><div style="flex:1"></div>'
      + '<button class="wbx-ib" data-jstip="测试调用：需后端代理与密钥托管，未接">'
      + ico('plug') + '</button>'
      + '</div></div>';
  }

  /* ---------------- 中医药 · 专科工具 ----------------
   * 原来「中医药工作台」是左侧一级导航：点进去还要在 5 个页签里再找一层，
   * 才看到某个具体场景。现在拆成一张卡一个入口，工具清单来自 /api/tcm/tools。
   *
   * 关键约定：**能不能点开由后端 entry 决定，前端不自己猜**。
   * 没有 entry 的一律「待建」区，卡上写缺什么——把说明文字当工具，是最容易
   * 让用户白点一次的错。
   */
  let TCM_CACHE = null;

  function renderTcmTools(b) {
    b.innerHTML = '<div class="wbx-note">一个工具一张卡，点「打开」直达页面。'
      + '「规划中」的卡没有入口，卡上写明缺什么。</div>'
      + '<div id="wbx-tct"><div class="wbx-note">读取工具清单…</div></div>'
      + '<div id="wbx-kb"><div class="wbx-note">读取知识库…</div></div>';
    loadTcmTools($('#wbx-tct'));
    loadHdKb($('#wbx-kb'));
  }

  function tcmCard(x, openable) {
    const tag = { ready: 'ok', partial: 'warn', plan: '' }[x.status] || '';
    const needs = (x.needs || []).length
      ? '<p class="wbx-snip">缺：' + esc(x.needs.join('、')) + '</p>' : '';
    return '<div class="wbx-card"><b>' + esc(x.label)
      + ' <span class="wbx-tag ' + tag + '">' + esc(x.status_label || x.status) + '</span></b>'
      + '<p>' + esc(x.note || '') + '</p>' + (openable ? '' : needs)
      + (openable ? '<div class="wbx-cf"><a class="wbx-mini" href="' + esc(x.entry)
        + '" data-go="1">打开</a></div>' : '')
      + '</div>';
  }

  function loadTcmTools(host) {
    if (!host) return;
    if (TCM_CACHE) { paintTcmTools(host, TCM_CACHE); return; }
    fetch('/api/tcm/tools').then((r) => (r.ok ? r.json() : null)).then((d) => {
      if (!d || !d.ok) throw new Error('bad payload');
      TCM_CACHE = d;
      paintTcmTools(host, d);
    }).catch(() => {
      host.innerHTML = '<div class="wbx-note">工具清单读取失败（后端未启动？）。'
        + '<a href="#/tcm" data-go="1">中医药能力总览</a> 仍可直接打开。</div>';
      $$('[data-go]', host).forEach((a) => { a.onclick = closeDrawer; });
    });
  }

  function paintTcmTools(host, d) {
    const c = d.counts || {};
    let html = '<div class="wbx-grp">可启动工具 · ' + (c.runnable || 0) + '</div>';
    (d.groups || []).forEach((g) => {
      if (!g.tools || !g.tools.length) return;
      html += '<div class="wbx-gsub">' + esc(g.label) + '</div>'
        + g.tools.map((x) => tcmCard(x, true)).join('');
    });
    if ((d.pending || []).length) {
      html += '<div class="wbx-grp">待建 · ' + d.pending.length + '</div>'
        + d.pending.map((x) => tcmCard(x, false)).join('');
    }
    host.innerHTML = html;
    $$('[data-go]', host).forEach((a) => { a.onclick = closeDrawer; });
  }

  function loadHdKb(host) {
    if (!host) return;
    const fallback = (msg) => {
      host.innerHTML = '<div class="wbx-grp">专科知识库</div>'
        + '<div class="wbx-card"><b>透析通路知识库</b><p>' + esc(msg) + '</p>'
        + '<div class="wbx-cf"><a class="wbx-mini" href="#/hd" data-go="1">打开</a></div></div>';
      $$('[data-go]', host).forEach((a) => { a.onclick = closeDrawer; });
    };
    fetch('/api/hd/overview').then((r) => (r.ok ? r.json() : null)).then((d) => {
      if (!d || !d.ok) throw new Error('bad payload');
      const s = d.stats || {};
      const v = d.verification || {};
      // 规模与核对进度都摆出来：只说「知识库」三个字，用户不知道里面有多少、
      // 更不知道这些条目的结论还没对上原文。
      host.innerHTML = '<div class="wbx-grp">专科知识库</div>'
        + '<div class="wbx-card"><b>透析通路知识库 '
        + '<span class="wbx-tag">' + (s.nodes || 0) + ' 实体</span></b>'
        + '<p>' + (s.edges || 0) + ' 条关系 · ' + (s.sources || 0) + ' 个来源。'
        + '书目已核 ' + (v.bib_verified || 0) + '/' + (v.literature_sources || 0)
        + ' · 逐条已核 ' + (v.checked_edges || 0) + '/' + (v.edges_total || 0)
        + '。核对未完成前，引用只能算候选。</p>'
        + '<div class="wbx-cf"><a class="wbx-mini" href="#/hd" data-go="1">打开</a></div></div>';
      $$('[data-go]', host).forEach((a) => { a.onclick = closeDrawer; });
    }).catch(() => fallback('概览读取失败（后端未启动？）。页面本身仍可打开。'));
  }

  function renderLibrary(b) {
    b.innerHTML = '<div class="wbx-libtop"><input id="wbx-lib-q" placeholder="搜索资料">'
      + '<label class="wbx-ib" for="wbx-lib-file" data-jstip="上传资料（PDF / Word / Excel / 文本，≤40MB）" style="cursor:pointer">'
      + ico('upload') + '</label>'
      + '<input type="file" id="wbx-lib-file" hidden></div>'
      + '<div id="wbx-lib-list">读取中…</div>';
    const inp = $('#wbx-lib-file');
    inp.onchange = async () => {
      const f = inp.files && inp.files[0];
      if (!f) return;
      const fd = new FormData();
      fd.append('file', f);
      try {
        await api('/api/wb/library/upload', { method: 'POST', body: fd });
        toast('已入库：' + f.name);
        loadLib('');
      } catch (e) { toast('上传失败：' + e.message, true); }
      inp.value = '';
    };
    let timer = null;
    $('#wbx-lib-q').addEventListener('input', (e) => {
      clearTimeout(timer);
      const q = e.target.value;
      timer = setTimeout(() => loadLib(q), 200);
    });
    loadLib('');
  }

  async function loadLib(q) {
    const box = $('#wbx-lib-list');
    if (!box) return;
    let d;
    try {
      d = await api('/api/wb/library/list?q=' + encodeURIComponent(q || ''));
    } catch (e) {
      box.innerHTML = '<div class="wbx-empty">资料库读取失败：' + esc(e.message) + '</div>';
      return;
    }
    if (!d.items.length) {
      box.innerHTML = '<div class="wbx-empty">' + (q ? '没有匹配的资料' : '还没有资料，点上传') + '</div>';
      return;
    }
    box.innerHTML = d.items.map((it) => '<div class="wbx-card"><b>' + esc(it.name) + '</b>'
      + '<p>' + (it.size / 1024).toFixed(1) + ' KB · ' + (it.chars || 0) + ' 字 · '
      + new Date(it.ts).toLocaleDateString('zh-CN') + '</p>'
      + (it.snippet ? '<p class="wbx-snip">…' + esc(it.snippet) + '…</p>' : '')
      + '<div class="wbx-cf"><div style="flex:1"></div>'
      + ib('down', '引用到会话（作为附件）', '', ' data-ref="' + it.id + '"')
      + ib('trash', '删除这条资料', 'danger', ' data-del="' + it.id + '"')
      + '</div></div>').join('');
    $$('[data-ref]', box).forEach((btn) => {
      btn.onclick = async () => {
        try {
          const r = await api('/api/wb/library/item/' + btn.dataset.ref);
          if (C()) {
            Chat.attach = { name: r.item.name, chars: (r.text || '').length, text: r.text || '' };
            if (window.chatRenderFootHint) chatRenderFootHint();
          }
          closeDrawer();
          toast('已引用「' + r.item.name + '」到当前对话的附件');
        } catch (e) { toast('引用失败：' + e.message, true); }
      };
    });
    $$('[data-del]', box).forEach((btn) => {
      btn.onclick = async () => {
        try {
          await api('/api/wb/library/delete', {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ id: btn.dataset.del }),
          });
          loadLib($('#wbx-lib-q') ? $('#wbx-lib-q').value : '');
          toast('已删除');
        } catch (e) { toast('删除失败：' + e.message, true); }
      };
    });
  }

  /* ---------------- 定时任务 ---------------- */
  function renderTasks(b) {
    b.innerHTML = '<div class="wbx-note">浏览器的定时器只在页面打开时生效；真正的无人值守需要桌面端常驻进程，'
      + '这一版到点会给提醒并一键装载提示词，不会静默运行。</div>'
      + S.tasks.map((t) => '<div class="wbx-card"><b>' + esc(t.name) + '</b>'
        + '<p>' + esc(t.prompt.slice(0, 70)) + '…</p>'
        + '<div class="wbx-cf"><span class="wbx-tag ' + (t.on ? 'ok' : '') + '">'
        + (t.on ? t.time + ' 每天' : '已暂停') + '</span><div style="flex:1"></div>'
        + ib('play', '把提示词装载到输入框', '', ' data-run="' + t.id + '"')
        + ib(t.on ? 'pause' : 'play', t.on ? '暂停' : '启用', '', ' data-tg="' + t.id + '"')
        + ib('trash', '删除任务', 'danger', ' data-td="' + t.id + '"')
        + '</div></div>').join('')
      + '<button class="wbx-btn wide" id="wbx-add-task">＋ 新建定时任务</button>';
    $$('[data-run]', b).forEach((btn) => {
      btn.onclick = () => {
        const t = S.tasks.find((x) => x.id === btn.dataset.run);
        if (!t) return;
        closeDrawer();
        if (window.chatNewSession) chatNewSession(true);
        const inp = $('#c-input');
        if (inp) { inp.value = t.prompt; if (window.chatGrow) chatGrow(); inp.focus(); }
        toast('已装载提示词，确认后点发送');
      };
    });
    $$('[data-tg]', b).forEach((btn) => {
      btn.onclick = () => {
        const t = S.tasks.find((x) => x.id === btn.dataset.tg);
        t.on = !t.on;
        write(K.t, S.tasks);
        renderTasks(b);
      };
    });
    $$('[data-td]', b).forEach((btn) => {
      btn.onclick = () => {
        S.tasks = S.tasks.filter((x) => x.id !== btn.dataset.td);
        write(K.t, S.tasks);
        renderTasks(b);
      };
    });
    $('#wbx-add-task').onclick = () => {
      modal('新建定时任务', ''
        + '<label class="wbx-f">名称<input id="wbx-t-name" placeholder="每日文献速递"></label>'
        + '<label class="wbx-f">提示词（自包含）<textarea id="wbx-t-prompt" rows="3"></textarea></label>'
        + '<label class="wbx-f">每天几点<input id="wbx-t-time" type="time" value="07:30"></label>', {
        ok: '创建',
        onOk(m) {
          const name = m.querySelector('#wbx-t-name').value.trim();
          const prompt = m.querySelector('#wbx-t-prompt').value.trim();
          if (!name || !prompt) { toast('名称与提示词必填', true); return false; }
          S.tasks.push({ id: uid('t'), name, prompt, time: m.querySelector('#wbx-t-time').value || '07:30', on: true, last: '' });
          write(K.t, S.tasks);
          renderTasks(b);
        },
      });
    };
  }

  function tickTasks() {
    const now = new Date();
    const hm = String(now.getHours()).padStart(2, '0') + ':' + String(now.getMinutes()).padStart(2, '0');
    const day = now.toDateString();
    S.tasks.forEach((t) => {
      if (!t.on || t.time !== hm || t.last === day) return;
      t.last = day;
      write(K.t, S.tasks);
      toast('定时任务到点：' + t.name + '（点开「定时任务」可一键装载）');
    });
  }

  /* ---------------- 会话内搜索 ---------------- */
  function ensureSearchBar() {
    let bar = $('#wbx-search');
    if (bar) return bar;
    const host = $('.chatmain');
    if (!host) return null;
    bar = document.createElement('div');
    bar.id = 'wbx-search';
    bar.className = 'wbx-search';
    bar.hidden = true;
    bar.innerHTML = '<span class="i">⌕</span><input id="wbx-s-input" placeholder="搜索对话内容">'
      + '<span class="cnt" id="wbx-s-cnt">0/0</span>'
      + '<button class="b" id="wbx-s-prev" title="上一个 (Shift+Enter)">↑</button>'
      + '<button class="b" id="wbx-s-next" title="下一个 (Enter)">↓</button>'
      + '<button class="b" id="wbx-s-close" title="关闭 (Esc)">✕</button>';
    const scroll = $('#c-scroll');
    host.insertBefore(bar, scroll);
    $('#wbx-s-close').onclick = closeSearch;
    $('#wbx-s-next').onclick = () => jump(1);
    $('#wbx-s-prev').onclick = () => jump(-1);
    let timer = null;
    $('#wbx-s-input').addEventListener('input', (e) => {
      clearTimeout(timer);
      const q = e.target.value;
      timer = setTimeout(() => runSearch(q), 180);
    });
    $('#wbx-s-input').addEventListener('keydown', (e) => {
      if (e.key === 'Enter') { e.preventDefault(); jump(e.shiftKey ? -1 : 1); }
      if (e.key === 'Escape') closeSearch();
    });
    return bar;
  }

  function openSearch() {
    const bar = ensureSearchBar();
    if (!bar) return;
    bar.hidden = false;
    S.search.open = true;
    $('#wbx-s-input').focus();
  }
  function closeSearch() {
    const bar = $('#wbx-search');
    if (bar) bar.hidden = true;
    S.search.open = false;
    clearHits();
    const c = $('#wbx-s-cnt');
    if (c) c.textContent = '0/0';
  }
  function clearHits() {
    $$('#c-scroll mark.wbx-hit').forEach((m) => {
      const p = m.parentNode;
      p.replaceChild(document.createTextNode(m.textContent), m);
      p.normalize();
    });
    S.search.hits = [];
    S.search.cur = -1;
  }
  function runSearch(q) {
    clearHits();
    S.search.q = q;
    const ql = String(q || '').toLowerCase();
    if (!ql) { $('#wbx-s-cnt').textContent = '0/0'; return; }
    let idx = 0;
    $$('#c-scroll .bubble').forEach((bubble) => {
      const walker = document.createTreeWalker(bubble, NodeFilter.SHOW_TEXT);
      const nodes = [];
      while (walker.nextNode()) nodes.push(walker.currentNode);
      nodes.forEach((node) => {
        const text = node.nodeValue;
        const lower = text.toLowerCase();
        if (lower.indexOf(ql) < 0) return;
        let pos = 0;
        let html = '';
        let found = false;
        for (;;) {
          const i = lower.indexOf(ql, pos);
          if (i < 0) break;
          found = true;
          html += esc(text.slice(pos, i)) + '<mark class="wbx-hit" data-i="' + (idx++) + '">'
            + esc(text.slice(i, i + q.length)) + '</mark>';
          pos = i + q.length;
        }
        if (!found) return;
        html += esc(text.slice(pos));
        const span = document.createElement('span');
        span.innerHTML = html;
        node.parentNode.replaceChild(span, node);
      });
    });
    S.search.hits = $$('#c-scroll mark.wbx-hit');
    const cnt = $('#wbx-s-cnt');
    if (!S.search.hits.length) { if (cnt) cnt.textContent = '0/0'; return; }
    S.search.cur = 0;
    paintHit();
  }
  function paintHit() {
    const h = S.search.hits[S.search.cur];
    if (!h) return;
    S.search.hits.forEach((x) => x.classList.remove('act'));
    h.classList.add('act');
    h.scrollIntoView({ block: 'center', behavior: 'smooth' });
    const cnt = $('#wbx-s-cnt');
    if (cnt) cnt.textContent = (S.search.cur + 1) + '/' + S.search.hits.length;
  }
  function jump(d) {
    if (!S.search.hits.length) return;
    S.search.cur = (S.search.cur + d + S.search.hits.length) % S.search.hits.length;
    paintHit();
  }

  /* ---------------- 分享 ---------------- */
  function openShare() {
    if (!C() || !Chat.msgs.length) { toast('当前没有可分享的内容', true); return; }
    modal('分享对话', ''
      + '<div class="wbx-row2"><label class="wbx-f">有效期<select id="wbx-sh-days">'
      + '<option value="1">1 天</option><option value="7" selected>7 天</option>'
      + '<option value="30">30 天</option><option value="0">永久</option></select></label>'
      + '<label class="wbx-f">访问方式<select id="wbx-sh-mode">'
      + '<option value="public">公开链接</option><option value="login" selected>需登录</option>'
      + '<option value="code">提取码</option></select></label></div>'
      + '<label class="wbx-chk"><input type="checkbox" id="wbx-sh-wm" checked>叠加访问者水印</label>'
      + '<label class="wbx-chk"><input type="checkbox" id="wbx-sh-dl">允许下载产物</label>'
      + '<div class="wbx-note">分享前自动脱敏：本地绝对路径替换为文件名，密钥与身份证 / 手机号形态的字符串打码。'
      + '微信卡片与长图需要域名备案，本轮未接。</div>'
      + '<div class="wbx-cf" style="margin-top:8px"><button class="wbx-mini ph" data-tip="微信卡片需业务域名备案与 JS 安全域名，未实现">微信</button>'
      + '<button class="wbx-mini ph" data-tip="长图导出需 canvas 排版，未实现">长图</button></div>', {
      ok: '生成只读链接',
      onOk(m) {
        const days = parseInt(m.querySelector('#wbx-sh-days').value, 10);
        const mode = m.querySelector('#wbx-sh-mode').value;
        const wm = m.querySelector('#wbx-sh-wm').checked;
        const dl = m.querySelector('#wbx-sh-dl').checked;
        const msgs = Chat.msgs.filter((x) => !x.streaming)
          .map((x) => ({ role: x.role, content: redact(x.content) }));
        api('/api/wb/share/create', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            title: (Chat.sessions.find((s) => s.id === Chat.sid) || {}).title || '科研工作台对话',
            msgs, days, mode, watermark: wm, download: dl,
          }),
        }).then((d) => {
          const url = location.origin + d.url;
          showLink(url, mode);
        }).catch((e) => toast('创建分享失败：' + e.message, true));
        return false;
      },
    });
  }

  function redact(txt) {
    return String(txt || '')
      .replace(/[A-Za-z]:[\\/][^\s，。]+/g, (m) => m.split(/[\\/]/).pop() + '（路径已隐藏）')
      .replace(/(sk-|ghp_|xoxb-)[A-Za-z0-9_\-]{6,}/g, '••••••••')
      .replace(/\b\d{17}[\dXx]\b/g, '••••••••••••••••')
      .replace(/\b1[3-9]\d{9}\b/g, '•••••••••••');
  }

  function showLink(url, mode) {
    const m = modal('链接已生成', '<label class="wbx-f">只读链接<input id="wbx-lk" readonly value="'
      + esc(url) + '"></label>'
      + '<div class="wbx-note">访问方式：' + (mode === 'public' ? '公开链接' : mode === 'code' ? '提取码' : '需登录')
      + '；撤销后立即失效。</div>', { ok: '完成' });
    const lk = m.querySelector('#wbx-lk');
    lk.select();
    try { document.execCommand('copy'); toast('链接已复制，可在浏览器打开'); }
    catch (e) { toast('请手动复制链接'); }
  }

  /* ---------------- 增强提示词 ---------------- */
  async function enhance() {
    const inp = $('#c-input');
    if (!inp || !inp.value.trim()) return;
    const src = inp.value.trim();
    const btn = $('#wbx-enh');
    if (btn) { btn.disabled = true; btn.dataset.jstip = '改写中…'; }
    try {
      const d = await api('/api/wb/enhance', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text: src }),
      });
      if (d.ok && d.text) {
        inp.value = d.text;
        toast('已用模型改写（' + d.text.length + ' 字）');
      } else {
        inp.value = localEnhance(src);
        toast('模型不可用，已按模板补齐要素：' + (d.reason || ''));
      }
    } catch (e) {
      inp.value = localEnhance(src);
      toast('改写失败，已按模板补齐：' + e.message, true);
    }
    if (window.chatGrow) chatGrow();
    syncEnh();
  }

  function localEnhance(src) {
    const bits = [];
    if (!/人群|患者|受试|样本/.test(src)) bits.push('研究对象与纳排标准');
    if (!/结局|终点|指标/.test(src)) bits.push('主要结局与次要结局');
    if (!/对照|比较|组/.test(src)) bits.push('对照组设置');
    if (!/时间|随访|窗口/.test(src)) bits.push('时间窗与随访时长');
    return src + '\n\n请补充并明确：' + bits.join('、') + '；若数据不足请标注「待确认」而不是假设。';
  }

  function syncEnh() {
    const inp = $('#c-input');
    const btn = $('#wbx-enh');
    if (!inp || !btn) return;
    const has = inp.value.trim().length > 0;
    btn.hidden = !has;
    btn.disabled = false;
    btn.dataset.jstip = '增强提示词：模型改写，失败时按模板补齐要素';
  }

  /* ---------------- 挂载 ---------------- */
  function mount(view) {
    load();
    // 老会话补分组标记，避免切换分组后历史串台
    if (C() && Chat.sessions) {
      let touched = false;
      Chat.sessions.forEach((s) => { if (!s.gid) { s.gid = 'g_default'; touched = true; } });
      if (touched && window.chatSave) { /* 下一次保存时落盘 */ }
    }
    paintGroupBar();
    paintRail();
    paintTopButtons();
    paintPlus();
    composeEnhButton();
    bindModel();
    ensureSearchBar();

    document.addEventListener('keydown', (e) => {
      if ((e.ctrlKey || e.metaKey) && (e.key === 'f' || e.key === 'F')) {
        const page = location.hash.indexOf('assistant') >= 0;
        if (!page) return;
        e.preventDefault();
        openSearch();
      }
      if (e.key === 'Escape' && S.search.open) closeSearch();
    });

    if (!S.taskTimer) S.taskTimer = setInterval(tickTasks, 30000);
    afterRender();
  }

  function paintRail() {
    const box = $('#wbx-rail');
    if (!box) return;
    const items = [
      ['assistant', 'user', '助理'], ['experts', 'star', '专家'], ['skills', 'skill', '技能'],
      ['connectors', 'plug', '连接器'], ['tasks', 'clock', '定时任务'], ['library', 'folder', '资料库'],
      // 中医药与专科知识库原来占着左侧一级导航两个位置，现在收进这里：
      // 它们都是「要用时才去找」的工具，不是每天都点的入口。
      ['tcm', 'tcm', '中医药工具'],
    ];
    // 空会话时 .chattop 是隐藏的，搜索与分享必须另给常驻入口，否则用户根本点不到
    box.innerHTML = '<div class="wbx-quick">'
      + ib('search', '搜索对话内容（Ctrl+F）', '', ' id="wbx-q-search"')
      + ib('share', '生成只读链接，可在浏览器打开', '', ' id="wbx-q-share"')
      + '</div><div class="wbx-railh">资源</div><div class="wbx-railg">'
      + items.map(([k, ic, n]) => '<button data-d="' + k + '" data-jstip="' + n + '">' + ico(ic) + '</button>').join('')
      + '</div>';
    $$('[data-d]', box).forEach((b) => { b.onclick = () => openDrawer(b.dataset.d); });
    $('#wbx-q-search').onclick = openSearch;
    $('#wbx-q-share').onclick = openShare;
  }

  function paintTopButtons() {
    const host = document.querySelector('.chattop .row:last-child') || $('.chattop');
    if (!host || $('#wbx-share-btn')) return;
    const b1 = document.createElement('button');
    b1.className = 'wbx-ib';
    b1.id = 'wbx-search-btn';
    b1.innerHTML = ico('search');
    b1.dataset.jstip = '搜索对话内容（Ctrl+F）';
    b1.onclick = openSearch;
    const b2 = document.createElement('button');
    b2.className = 'wbx-ib';
    b2.id = 'wbx-share-btn';
    b2.innerHTML = ico('share');
    b2.dataset.jstip = '生成只读链接，可在浏览器打开';
    b2.onclick = openShare;
    host.insertBefore(b2, host.firstChild);
    host.insertBefore(b1, host.firstChild);
  }

  function paintPlus() {
    const host = $('.chatbox-acts');
    if (!host) return;
    let old = $('#wbx-plus');
    if (old) return;
    const btn = document.createElement('button');
    btn.className = 'iconbtn plus';
    btn.id = 'wbx-plus';
    btn.title = '添加文件、技能、专家、连接器';
    btn.innerHTML = '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor"'
      + ' stroke-width="2.1" stroke-linecap="round"><path d="M12 5v14M5 12h14"></path></svg>';
    btn.onclick = (e) => {
      e.stopPropagation();
      pop(btn, '<div class="wbx-mh">添加内容</div>'
        + '<div class="wbx-mi" data-k="file">▤ 文件<span class="r">本地读取</span></div>'
        + '<div class="wbx-mi" data-k="skill">⌘ 技能<span class="r"></span></div>'
        + '<div class="wbx-mi" data-k="expert">▣ 专家<span class="r"></span></div>'
        + '<div class="wbx-mi" data-k="connector">⛓ 连接器<span class="r"></span></div>'
        + '<div class="wbx-sep"></div>'
        + '<div class="wbx-mi ph" title="需要客户端麦克风权限，浏览器版未实现">语音输入<span class="r">未接</span></div>',
      (k) => {
        if (k === 'file') { const f = $('#c-file'); if (f) f.click(); return; }
        if (k === 'skill') { openDrawer('skills'); return; }
        if (k === 'expert') { openDrawer('experts'); return; }
        if (k === 'connector') { openDrawer('connectors'); return; }
      });
    };
    // 原来的 label.plus 只触发文件选择，这里换成菜单，文件入口移到菜单里
    const oldLabel = host.querySelector('label.plus');
    if (oldLabel) oldLabel.style.display = 'none';
    host.insertBefore(btn, host.firstChild);
  }

  function composeEnhButton() {
    const row = document.querySelector('.chatbox-acts');
    if (!row || $('#wbx-enh')) return;
    const b = document.createElement('button');
    b.className = 'wbx-enh';
    b.id = 'wbx-enh';
    b.hidden = true;
    b.innerHTML = ico('spark', 14);
    b.dataset.jstip = '增强提示词：模型改写，失败时按模板补齐要素';
    b.onclick = enhance;
    row.insertBefore(b, row.querySelector('.sendbtn'));
    const inp = $('#c-input');
    if (inp) {
      inp.addEventListener('input', syncEnh);
      syncEnh();
    }
  }

  /* 每次重绘后：分组条、模型下拉、会话按分组过滤、搜索条状态 */
  function afterRender() {
    if (location.hash.indexOf('assistant') < 0) return;
    paintGroupBar();
    paintRail();
    paintTopButtons();
    paintPlus();
    composeEnhButton();
    bindModel();
    // 会话归属：新会话带上当前分组，旧会话补默认分组
    if (C() && Chat.sessions) {
      const cur = Chat.sessions.find((s) => s.id === Chat.sid);
      if (cur && !cur.gid) cur.gid = S.gid;
      $$('#c-list .chatitem').forEach((el) => {
        const s = Chat.sessions.find((x) => x.id === el.dataset.sid);
        if (s && s.gid && s.gid !== S.gid) el.style.display = 'none';
      });
    }
    if (S.search.open && S.search.q) runSearch(S.search.q);
    else syncEnh();
  }

  const apiObj = {
    mount,
    afterRender,
    modelOverride,
    openSearch,
    openShare,
    openDrawer,
    seq: 0,
  };
  window.__wbx = apiObj;
  return apiObj;
})();
