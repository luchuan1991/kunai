/* 运行器：数据选择 → 参数表单 → 运行 → 日志 → 结果。caps 与 gaps 共用。
 * 设计原则：所有状态都挂在这个对象上，切换页面时显式 stop()，避免后台轮询泄漏。
 */
'use strict';

function Runner(opts) {
  this.kind = opts.kind || 'cap';        // cap | gap
  this.stats = opts.stats || null;
  this.target = opts.target;             // entry 或 gap id
  this.name = opts.name || '';
  this.desc = opts.desc || '';
  this.params = opts.params || [];       // [{name,label,type,role,default,required,help,advanced,choices}]
  this.needsData = !!opts.needsData;
  // 两表合并类命令需要第二份数据；前端必须有独立的上传位，否则命令永远缺参数
  this.needsData2 = !!opts.needsData2;
  this.data2 = { ref: null, name: '', columns: [], rows: 0 };
  this.onDone = opts.onDone || null;
  this.runExample = opts.runExample;
  this.example = opts.example || null;   // {data, data2, params}：内置示例，点开即用
  this.data = { ref: opts.dataRef || null, columns: [], rows: 0, name: '' };
  this.initParams = opts.initParams || null;
  this.job = null;
  this.lines = 0;
  this._poll = null;
  this._timer = null;
  this._t0 = 0;
}

Runner.prototype.applyParams = function (vals) {
  if (!this.el.isConnected) return;
  Object.keys(vals || {}).forEach((k) => {
    const el = document.getElementById('f-' + k);
    if (!el) return;
    if (el.type === 'checkbox') el.checked = !!vals[k];
    else if (el.classList.contains('columns-picker')) {
      $$('input', el).forEach((x) => { x.checked = (vals[k] || []).includes(x.value); });
      if (this.stats && Array.isArray(vals[k])) {
        const labels = new Map($$('input', el).map((x) => [x.value, x.parentElement]));
        el.prepend(...vals[k].map((name) => labels.get(name)).filter(Boolean));
        el.dispatchEvent(new Event('change'));
      }
    } else el.value = vals[k];
  });
  if (this.applyFilter) this.applyFilter();
};

Runner.prototype.apiBase = function () {
  return this.kind === 'gap' ? '/api/gaps' : '/api/caps';
};

Runner.prototype.mount = function (el) {
  this.el = el;
  el.innerHTML = this.html();
  if (this.stats) this.setupStats();
  this.bind();
  if (this.needsData) {
    const demo = this.example && this.example.data;
    // 有内置示例就直接载入它；服务器表下拉只在没配示例时出现，要扫 data/ 下几百张表，
    // 不能挡在示例前面（早先串行等它，页面前两分钟一直显示"未选择数据"）
    const initialRef = this.data.ref || demo;
    if (initialRef) {
      $('#r-run', this.el).disabled = true;
      this.setData({ ref: initialRef, name: String(initialRef).split('/').pop() })
        .then((loaded) => {
          if (!loaded) return;
          if (initialRef === demo) this.applyExample();
          this.applyParams(this.initParams);
          if (this.runExample) this.run();
        });
    }
    if ($('#r-demo', this.el) || $('#r-demo2', this.el)) {
      this.loadDemoFiles().then(() => {
        if (!this.data.ref && this.data.columns.length === 0 && this.demoSingle) {
          this.markSource('', 'server');
          this.setData({ ref: this.demoSingle, name: String(this.demoSingle).split('/').pop() })
            .then(() => this.applyExample());
        }
      });
    }
  } else {
    this.applyExample();
  }
  // 第二份数据（合并 / 外部验证）：示例里给了就一起填好，否则还得手工再选一次
  if (this.needsData2 && this.example && this.example.data2) {
    this.data2 = { ref: this.example.data2, name: String(this.example.data2).split('/').pop(),
                   columns: [], rows: 0 };
    const meta = $('#r-dataset2', this.el);
    if (meta) meta.innerHTML = '<span class="rd-ok"></span>已载入 <b>' + esc(this.data2.name) + '</b>（内置示例）';
  }
  if (this.initParams) this.applyParams(this.initParams);
  if (this.runExample && !this.needsData) this.run();
};

/** 回填内置示例的参数；没有示例就保持表单默认值。 */
Runner.prototype.applyExample = function () {
  if (!this.example || !this.example.params) return;
  this.applyParams(this.example.params);
  const hint = $('#r-hint', this.el);
  if (hint && !hint.textContent) {
    hint.textContent = this.needsData ? '已载入示例数据与参数' : '已载入示例参数';
  }
};

Runner.prototype.html = function () {
  const basic = [], advanced = [];
  this.params.forEach((p) => (p.advanced ? advanced : basic).push(p));
  return ''
    + '<div class="card">'
    + '  <div class="row spread" style="margin-bottom:10px">'
    + '    <div><b>' + esc(this.name) + '</b>'
    + (this.desc ? '<div class="sub">' + esc(this.desc) + '</div>' : '')
    + '    </div>'
    + '    <span class="chip" id="r-status">未运行</span>'
    + '  </div>'
    + ((this.needsData || this.needsData2) ? this.dataHtml() : '')
    + '  <div class="form-section"><div class="form-grid" id="r-basic">'
    + basic.map((p) => renderField(this.norm(p), this.data.columns)).join('') + '</div></div>'
    + (advanced.length
      ? '<details class="form-section"><summary class="sub" style="cursor:pointer">进阶参数（'
        + advanced.length + ' 项：模型结构 / 优化器 / 输出）</summary>'
        + '<div class="form-grid" style="margin-top:12px" id="r-adv">'
        + advanced.map((p) => renderField(this.norm(p), this.data.columns)).join('')
        + '</div></details>'
      : '')
    + '  <div class="row" style="margin-top:16px">'
    + '    <button class="btn primary" id="r-run">开始运行</button>'
    + (this.gridCapable() ? '<button class="btn" id="r-grid">网格搜索</button>' : '')
    + '    <button class="btn" id="r-reset">恢复默认</button>'
    + '    <span class="sub" id="r-hint"></span>'
    + '  </div>'
    + '</div>'
    + '<div class="card" id="r-console-card" hidden>'
    + '  <div class="console-wrap">'
    + '    <div class="console-bar"><span id="r-log-status">运行中</span><span class="grow"></span>'
    + '      <label class="sub" style="display:flex;gap:6px;align-items:center;color:#9aa6b8">'
    + '        <input type="checkbox" id="r-autoscroll" checked> 自动滚动</label>'
    + '      <button class="btn sm ghost" id="r-stop" style="color:#9aa6b8">停止</button>'
    + '    </div>'
    + '    <pre class="console" id="r-console"></pre>'
    + '  </div>'
    + '</div>'
    + '<div id="r-result"></div>';
};

/* 数据区：一张内置示例卡 + 一个上传区，二选一。
 * 原来是一个下拉框列出 data/ 下几百张表，医生要在里面找哪张能跑这个方法；
 * 每个方法其实只配了一份示例（cap.example.data），这里只给这一份。
 * 没配示例的命令（其他能力线）才退回「从服务器数据里选」的下拉。 */
const RD_ICO_TABLE = '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor"'
  + ' stroke-width="1.6" stroke-linecap="round" aria-hidden="true"><rect x="4" y="5" width="16" height="14" rx="2"/>'
  + '<path d="M4 10h16M10 10v9"/></svg>';
const RD_ICO_UP = '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor"'
  + ' stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
  + '<path d="M12 15V5M8 9l4-4 4 4"/><path d="M5 15v3a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1v-3"/></svg>';

Runner.prototype.dataSlotHtml = function (n) {
  const sfx = n === 2 ? '2' : '';
  const ex = this.example && (n === 2 ? this.example.data2 : this.example.data);
  const exName = ex ? String(ex).split('/').pop() : '';
  return '<div class="rd-opts">'
    + (ex ? '<button type="button" class="rd-opt on" id="r-ex' + sfx + '" aria-pressed="true">'
      + '<span class="rd-ico">' + RD_ICO_TABLE + '</span>'
      + '<span class="rd-tx"><b>用示例数据</b><small>' + esc(exName) + '</small></span>'
      + '<span class="rd-tag">内置</span></button>' : '')
    + '<label class="rd-opt rd-up" id="r-drop' + sfx + '">'
    + '<input type="file" class="rd-file" id="r-file' + sfx + '" accept=".csv,.xlsx,.xls">'
    + '<span class="rd-ico">' + RD_ICO_UP + '</span>'
    + '<span class="rd-tx"><b>上传自己的数据</b><small>拖到这里，或点击选择 CSV / Excel</small></span></label>'
    + '</div>'
    + (ex ? '' : '<div class="field rd-srv"><label for="r-demo' + sfx + '">或从服务器上的数据表里选</label>'
      + '<select id="r-demo' + sfx + '"><option value="">（选择数据表）</option></select></div>')
    + '<div class="rd-meta" id="r-dataset' + sfx + '">' + (n === 2 ? '未选择第二份数据' : '未选择数据') + '</div>';
};

Runner.prototype.dataHtml = function () {
  return ''
    + '<div class="form-section rd"><div class="rd-h"><h3>数据</h3>'
    + '<span class="sub">先用示例跑通，再换成自己的表</span></div>'
    + this.dataSlotHtml(1) + '</div>'
    + (this.needsData2 ? '<div class="form-section rd"><div class="rd-h"><h3>第二份数据</h3>'
      + '<span class="sub">合并类方法必填；模型验证留空则按比例拆分当前数据</span></div>'
      + this.dataSlotHtml(2) + '</div>' : '');
};

/** 两份数据共用的上传：成功后返回 {ref, columns, rows, name}。 */
Runner.prototype.uploadFile = async function (file, metaId) {
  const meta = document.getElementById(metaId);
  const fd = new FormData();
  fd.append('file', file);
  if (meta) meta.textContent = '正在上传 ' + file.name + '…';
  const res = await fetch('/api/caps/upload', { method: 'POST', body: fd });
  const d = await res.json();
  if (!res.ok || d.ok === false) throw new Error(d.error || res.status);
  return { ref: d.file_id, columns: d.columns || [], rows: d.rows, name: d.filename };
};

/** 上传区：点击、键盘和拖放都走 onFile。 */
Runner.prototype.bindDrop = function (sfx, onFile) {
  const drop = $('#r-drop' + sfx, this.el);
  const file = $('#r-file' + sfx, this.el);
  if (!drop || !file) return;
  file.addEventListener('change', () => { if (file.files.length) onFile(file.files[0]); file.value = ''; });
  ['dragenter', 'dragover'].forEach((t) => drop.addEventListener(t, (e) => {
    e.preventDefault(); drop.classList.add('drag');
  }));
  ['dragleave', 'drop'].forEach((t) => drop.addEventListener(t, () => drop.classList.remove('drag')));
  drop.addEventListener('drop', (e) => {
    e.preventDefault();
    const f = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
    if (!f) return;
    if (!/\.(csv|xlsx|xls)$/i.test(f.name)) { toast('只支持 CSV 或 Excel 文件', true); return; }
    onFile(f);
  });
};

/** 标出当前用的是示例还是上传：sfx '' 为第一份，'2' 为第二份。 */
Runner.prototype.markSource = function (sfx, src) {
  const ex = $('#r-ex' + sfx, this.el);
  const up = $('#r-drop' + sfx, this.el);
  if (ex) { ex.classList.toggle('on', src === 'example'); ex.setAttribute('aria-pressed', String(src === 'example')); }
  if (up) up.classList.toggle('on', src === 'upload');
};

Runner.prototype.norm = function (p) {
  // gap_catalog 用 key/advanced，cap_catalog 用 name/required；统一到 name 语义
  return {
    name: p.name || p.key,
    label: p.label || p.name || p.key,
    type: p.type || 'text',
    role: p.role || 'value',
    default: p.default,
    required: !!p.required,
    help: p.help || '',
    placeholder: p.placeholder || '',
    advanced: !!p.advanced,
    choices: p.choices,
    choice_labels: p.choice_labels || null,   // 英文 key 的中文说明（数据操作/标准化方法）
    step: p.step,
    _src: p,
  };
};

Runner.prototype.gridCapable = function () {
  return this.kind === 'cap' && /train_classifier$/.test(this.target);
};

// 一个入口挂多种动作的页面（数据操作：概览/频数/联表/分箱/重编码…），
// 参数框按当前动作只留相关的几个。13 个框全摆出来，医生不知道哪几个该填，
// 更容易把 bins 填进频数表里然后对着报错猜。
Runner.prototype.bindActionFilter = function () {
  const boxed = this.params.filter((p) => Array.isArray(p.show_for));
  if (!boxed.length) return;
  // 驱动参数：数据操作用 action，样本量用 kind —— 不写死名字，
  // 而是找"选项覆盖 show_for 取值最多"的那个下拉，改一个入口就不用再改前端
  const sels = this.params.filter((p) => (p.type || '') === 'select');
  const need = new Set([].concat(...boxed.map((p) => p.show_for)));
  let driver = sels.find((p) => p.name === 'action');
  if (!driver) {
    let best = 0;
    sels.forEach((p) => {
      const hit = (p.choices || []).filter((c) => need.has(c)).length;
      if (hit > best) { best = hit; driver = p; }
    });
  }
  if (!driver) return;
  const action = document.getElementById('f-' + driver.name);
  if (!action) return;
  const apply = () => {
    const cur = action.value;
    boxed.forEach((p) => {
      const el = document.getElementById('f-' + p.name);
      if (!el) return;
      const field = el.closest('.field') || el;
      const show = !cur || p.show_for.includes(cur);
      field.style.display = show ? '' : 'none';
      if (show) return;
      // 隐藏的框如果还留着上次填的值，会被一起提交给后端（例如切到"频数表"
      // 仍带着上一轮的 bins），有的函数看到多余参数会直接抛错
      if (el.type === 'checkbox') el.checked = false;
      else if (el.classList.contains('columns-picker')) {
        $$('input:checked', el).forEach((x) => { x.checked = false; });
      } else el.value = '';
    });
  };
  this.applyFilter = apply;
  action.addEventListener('change', apply);
  apply();
};

Runner.prototype.bind = function () {
  const self = this;
  $('#r-run', this.el).addEventListener('click', () => self.run());
  this.bindActionFilter();
  const g = $('#r-grid', this.el);
  if (g) g.addEventListener('click', () => self.runGrid());
  $('#r-reset', this.el).addEventListener('click', () => {
    if (self.stats?.name === 'samplesize') return;
    self.job = null;
    self.mount(self.el);
  });
  const stop = $('#r-stop', this.el);
  if (stop) stop.addEventListener('click', () => self.stop());
  if (this.needsData2) this.bindData2();
  if (this.needsData) {
    const ex = $('#r-ex', this.el);
    if (ex) ex.addEventListener('click', () => {
      const ref = self.example.data;
      self.markSource('', 'example');
      self.setData({ ref, name: String(ref).split('/').pop() })
        .then((loaded) => { if (loaded) self.applyExample(); });
    });
    const demo = $('#r-demo', this.el);
    if (demo) demo.addEventListener('change', () => {
      if (!demo.value) return;
      self.markSource('', 'server');
      self.setData({ ref: demo.value, name: demo.value.split('/').pop() });
    });
    this.bindDrop('', async (f) => {
      try {
        const data = await self.uploadFile(f, 'r-dataset');
        if (!self.el.isConnected) return;
        self.data = data;
        if (self.stats) {
          $('#r-run', self.el).disabled = false;
          $('#r-hint', self.el).textContent = '请核对上传数据的变量与编码';
        }
        self.markSource('', 'upload');
        self.refreshDataUi();
        self.pruneInvalidColumns();
        toast('已载入 ' + self.data.rows + ' 行 × ' + self.data.columns.length + ' 列');
      } catch (e) {
        $('#r-dataset', self.el).textContent = '上传失败：' + e.message + '。检查文件是否为 CSV / Excel，首行是否为列名。';
      }
    });
  }
};

Runner.prototype.bindData2 = function () {
  const self = this;
  const meta = () => $('#r-dataset2', this.el);
  const ex = $('#r-ex2', this.el);
  if (ex) ex.addEventListener('click', () => {
    const ref = self.example.data2;
    self.data2 = { ref, name: String(ref).split('/').pop(), columns: [], rows: 0 };
    self.markSource('2', 'example');
    meta().innerHTML = '<span class="rd-ok"></span>已载入 <b>' + esc(self.data2.name) + '</b>（内置示例）';
  });
  const demo = $('#r-demo2', this.el);
  if (demo) {
    demo.addEventListener('change', () => {
      if (!demo.value) return;
      self.data2 = { ref: demo.value, name: demo.value.split('/').pop(), columns: [], rows: 0 };
      self.markSource('2', 'server');
      meta().innerHTML = '<span class="rd-ok"></span>已选 <b>' + esc(self.data2.name) + '</b>';
    });
  }
  this.bindDrop('2', async (f) => {
    try {
      self.data2 = await self.uploadFile(f, 'r-dataset2');
      self.markSource('2', 'upload');
      meta().innerHTML = '<span class="rd-ok"></span>已载入 <b>' + esc(self.data2.name) + '</b>，'
        + self.data2.rows + ' 行';
      toast('第二份数据已载入 ' + self.data2.rows + ' 行');
    } catch (e) {
      meta().textContent = '上传失败：' + e.message;
    }
  });
};

Runner.prototype.loadDemoFiles = async function () {
  try {
    const d = await api('/api/caps/demo-files');
    const sel = $('#r-demo', this.el);
    const sel2only = !sel && $('#r-demo2', this.el);
    if (!sel && !sel2only) return;
    // 按来源分组：内置示例 / 已整理的外部数据 / 外部原始表，避免同名表混在一起
    const groups = {};
    (d.files || []).forEach((f) => { (groups[f.source || '数据'] = groups[f.source || '数据'] || []).push(f); });
    const opts = '<option value="">（上传或选择数据表）</option>'
      + Object.keys(groups).map((g) => '<optgroup label="' + esc(g) + '">'
        + groups[g].map((f) => '<option value="' + esc(f.ref) + '">' + esc(f.name)
          + '（' + f.rows + ' 行）</option>').join('') + '</optgroup>').join('');
    // 第一份有内置示例时没有 #r-demo，只有第二份要下拉：不能无条件写 sel
    if (sel) sel.innerHTML = opts;
    const sel2 = $('#r-demo2', this.el);
    if (sel2) sel2.innerHTML = opts.replace('（上传或选择数据表）', '（上传或选择第二份表）');
    // 只有一份数据时自动选上；实际 setData 交给 mount（它要保证"示例优先"的次序）
    if (sel && (d.files || []).length === 1) {
      this.demoSingle = d.files[0].ref;
      sel.value = d.files[0].ref;
    }
  } catch (e) { /* 示例数据不是必需 */ }
};

Runner.prototype.setData = async function (d) {
  this.data = { ref: d.ref, columns: [], rows: 0, name: d.name || '' };
  const current = this.data;
  const meta = $('#r-dataset', this.el);
  const run = $('#r-run', this.el);
  if (this.stats) run.disabled = true;
  meta.textContent = '读取列名…';
  try {
    const r = await api('/api/harness/profile?data=' + encodeURIComponent(d.ref));
    if (current !== this.data || !meta.isConnected) return false;
    this.data.columns = r.columns;
    this.data.rows = r.n;
    this.refreshDataUi();
    this.pruneInvalidColumns();
    run.disabled = false;
    return true;
  } catch (e) {
    if (current !== this.data || !meta.isConnected) return false;
    meta.textContent = d.name + ' 读取失败，请重新选择数据。' + e.message;
    return false;
  }
};

/** 换数据后把"新表里没有的列"清掉。
 *  不清的话，从 A 表切到 B 表仍带着 A 的列名，提交后报「列不存在」，
 *  用户以为是方法坏了，其实是上一张表的残留。 */
Runner.prototype.pruneInvalidColumns = function () {
  const cols = new Set(this.data.columns || []);
  if (!cols.size) return;
  let dropped = 0;
  this.params.forEach((p) => {
    const n = this.norm(p);
    if (n.type !== 'column' && n.type !== 'columns') return;
    const el = document.getElementById('f-' + n.name);
    if (!el) return;
    if (n.type === 'column') {
      if (el.value && !cols.has(el.value)) { el.value = ''; dropped += 1; }
    } else {
      $$('input:checked', el).forEach((x) => {
        if (!cols.has(x.value)) { x.checked = false; dropped += 1; }
      });
    }
  });
  if (dropped) toast('已清除 ' + dropped + ' 个不在当前数据里的列选择', true);
};

Runner.prototype.refreshDataUi = function () {
  const d = this.data;
  $('#r-dataset', this.el).innerHTML = d.ref
    ? '<span class="rd-ok"></span>已载入 <b>' + esc(d.name || d.ref) + '</b>'
      + (d.rows ? '，' + d.rows + ' 行' : '') + (d.columns.length ? ' × ' + d.columns.length + ' 列' : '')
      + (d.columns.length ? '<span class="rd-cols">' + d.columns.slice(0, 12).map(esc).join('、')
        + (d.columns.length > 12 ? ' 等' : '') + '</span>' : '')
    : '未选择数据';
  // 重建带列名选项的字段（保留已填值）
  const keep = this.collect();
  this.params.forEach((p) => {
    const n = this.norm(p);
    if (n.type !== 'column' && n.type !== 'columns') return;
    const holder = document.getElementById('f-' + n.name);
    if (!holder) return;
    // getElementById 拿到的是控件本身（select / columns-picker div），
    // 直接 replaceWith 会把它换成「又一层 .field」，而外层的旧 .field 连同旧 label 还在，
    // 界面上就变成「treat、treat」两行标签。要替换的是控件所在的整个 .field。
    const box = holder.closest('.field') || holder;
    const tmp = document.createElement('div');
    tmp.innerHTML = renderField(n, d.columns);
    if (this.stats && n.type === 'columns') this.setupColumnSearch(tmp.firstElementChild, n.label);
    box.replaceWith(tmp.firstElementChild);
  });
  Object.keys(keep).forEach((k) => {
    const el = document.getElementById('f-' + k);
    if (!el) return;
    if (el.type === 'checkbox') el.checked = !!keep[k];
    else if (Array.isArray(keep[k])) {
      $$('input', el).forEach((x) => { x.checked = keep[k].includes(x.value); });
      if (this.stats) el.dispatchEvent(new Event('change'));
    } else el.value = keep[k];
  });
  if (this.applyFilter) this.applyFilter();
};

Runner.prototype.collect = function () {
  const out = collectFields(this.params.map((p) => this.norm(p)), this.el);
  // 分组列不能同时当分析变量：勾进去就是把字符串列当连续变量检验，必报错或算出无意义的 H。
  // 这里静默剔除并提示一次，比让用户对着报错猜原因好。
  const g = out.group || out.by;
  const listKeys = ['vars', 'features', 'columns', 'outcomes', 'baseline', 'followup',
                    'covariates', 'confounders', 'candidates'];
  if (g) {
    listKeys.forEach((k) => {
      if (Array.isArray(out[k]) && out[k].includes(g)) {
        out[k] = out[k].filter((x) => x !== g);
        toast('已自动排除分组变量「' + g + '」，它不能同时作为分析变量', true);
      }
    });
  }
  // 随访时间与事件指示是结局的组成部分，不能同时当自变量：
  // event 勾进模型等于用结局预测结局（完全分离，HR 会炸到无穷）
  ['time', 'event', 'treat'].forEach((k) => {
    const v = out[k];
    if (!v || typeof v !== 'string') return;
    [...listKeys, 'categorical'].forEach((lk) => {
      if (Array.isArray(out[lk]) && out[lk].includes(v)) {
        out[lk] = out[lk].filter((x) => x !== v);
        toast('已排除「' + v + '」：它是分组或结局的一部分，不能重复当自变量', true);
      }
    });
  });
  // 基线与随访不能是同一列：同一列相减恒为 0，差值检验必然 P=1，看着"没问题"
  if (Array.isArray(out.baseline) && Array.isArray(out.followup)) {
    const overlap = out.baseline.filter((x) => out.followup.includes(x));
    if (overlap.length) {
      out.baseline = out.baseline.filter((x) => !overlap.includes(x));
      toast('基线与随访列不能相同，已从基线移除「' + overlap.join('、') + '」', true);
    }
  }
  return out;
};

Runner.prototype.payload = function (extra) {
  const params = Object.assign(this.collect(), extra || {});
  if (this.kind === 'gap') return { gap: this.target, params };
  const body = { entry: this.target, params };
  if (this.data.ref) body.data = this.data.ref;
  if (this.data2 && this.data2.ref) body.data2 = this.data2.ref;
  return body;
};

Runner.prototype.setupColumnSearch = function (field, label) {
  const picker = $('.columns-picker', field);
  const labels = $$('label', picker);
  const tools = document.createElement('div');
  tools.className = 'sx-columns';
  tools.append(field.firstElementChild);
  const count = document.createElement('span');
  tools.append(count);
  const update = () => {
    count.textContent = '已选 ' + $$('input:checked', picker).length + ' / ' + labels.length;
  };
  picker.onchange = update;
  update();
  if (labels.length > 10) {
    const search = document.createElement('input');
    search.type = 'search';
    search.placeholder = '搜索变量';
    search.setAttribute('aria-label', '搜索' + label);
    search.oninput = (e) => {
      e.stopPropagation();
      const term = search.value.trim().toLowerCase();
      labels.forEach((item) => { item.hidden = !item.textContent.toLowerCase().includes(term); });
      picker.scrollTop = 0;
    };
    tools.append(search);
  }
  field.prepend(tools);
};

// 各设计分别载入完整假设，切换时清掉上个设计的 JSON、α 和其他参数。
Runner.prototype.bindSampleSizeExamples = function () {
  const examples = {
    means: { delta: 5, sd: 12, ratio: 1 },
    proportions: { p1: 0.4, p2: 0.25, ratio: 1 },
    one_proportion: { p: 0.3, precision: 0.04 },
    one_mean: { sd: 12, precision: 2 },
    correlation: { params: { r: 0.3 } },
    case_control: { ratio: 1, params: { p0: 0.2, odds_ratio: 2 } },
    noninferiority: { p1: 0.85, p2: 0.88, margin: 0.07, alpha: 0.025, ratio: 1 },
    survival: { hr: 0.7 },
    diagnostic: { sensitivity: 0.9, specificity: 0.85, precision: 0.05 },
    one_proportion_test: { p1: 0.4, params: { p0: 0.25 } },
    one_mean_test: { sd: 12, params: { mu0: 50, mu1: 55 } },
    cox_total: { hr: 0.7, event_rate: 0.35, ratio: 1 },
    prediction: { params: { n_candidates: 10, prevalence: 0.2, r2: 0.15, shrinkage: 0.9 } },
    epv: { event_rate: 0.2, params: { n_candidates: 10, epv: 10, train_ratio: 0.7 } },
  };
  const root = this.el;
  const selector = $('#f-kind', root);
  const reset = $('#r-reset', root);
  reset.textContent = '载入当前设计示例';
  const load = () => {
    const kind = selector.value;
    const example = examples[kind];
    if (!example) return;
    const values = { alpha: 0.05, power: 0.8, ...example, params: example.params ? JSON.stringify(example.params) : '' };
    const result = $('#r-result', root);
    const log = $('#r-console-card', root);
    if (log && result.contains(log)) root.insertBefore(log, result);
    result.replaceChildren();
    this.applyParams(values);
    $('#r-hint', root).textContent = '已载入本地示例 · ' + selector.selectedOptions[0].textContent;
    $('#sx-output', root).disabled = true;
    this.setStatus('idle', '未运行');
  };
  selector.addEventListener('change', load);
  reset.onclick = load;
};

Runner.prototype.setupStats = function () {
  const root = this.el;
  const form = $('.card', root);
  const header = form.firstElementChild;
  const actions = $('#r-run', root).parentElement;
  header.className = 'sx-title';
  header.firstElementChild.innerHTML = '<h2>' + esc(titleOf(this.stats)) + '</h2>'
    + '<div class="sub">' + esc(this.name) + '</div>';
  actions.className = 'sx-actions';
  actions.removeAttribute('style');
  const hint = $('#r-hint', root);
  hint.setAttribute('role', 'status');
  actions.prepend(hint);
  $('#r-reset', root).textContent = '恢复示例';
  if (this.stats.name === 'samplesize') this.bindSampleSizeExamples();
  const run = $('#r-run', root);
  run.innerHTML = ic('stats', 17) + '运行分析';
  actions.append(run);
  const basic = $('#r-basic', root);
  if (basic.childElementCount && this.needsData) {
    basic.insertAdjacentHTML('beforebegin', '<h3>' + ic('tune', 16) + '分析参数</h3>');
  } else if (!basic.childElementCount) basic.parentElement.hidden = true;
  const advanced = $('#r-adv', root);
  if (advanced) $('summary', form).textContent = '高级参数（' + advanced.childElementCount + ' 项）';
  header.insertAdjacentHTML('afterend', '<div class="sx-tabs">'
    + '<button type="button" aria-pressed="true" id="sx-edit">' + ic('tune', 15) + '分析设置</button>'
    + '<button type="button" aria-pressed="false" id="sx-output" disabled>' + ic('chartGrid', 15) + '分析结果</button></div>');
  const config = document.createElement('fieldset');
  config.className = 'sx-config';
  $$('.form-section', form).forEach((section) => config.append(section));
  form.insertBefore(config, actions);
  const result = $('#r-result', root);
  const output = $('#sx-output', root);
  const edit = $('#sx-edit', root);
  const show = (results) => {
    config.hidden = actions.hidden = results;
    result.hidden = !results;
    edit.setAttribute('aria-pressed', String(!results));
    output.setAttribute('aria-pressed', String(results));
    if (header.getBoundingClientRect().top < 0) header.scrollIntoView?.({block: 'start'});
  };
  edit.onclick = () => show(false);
  output.onclick = () => show(true);
  result.hidden = true;
  config.oninput = () => {
    hint.textContent = '';
    if (this.stats.name === 'samplesize' && !output.disabled) {
      const log = $('#r-console-card', root);
      if (log && result.contains(log)) root.insertBefore(log, result);
      result.replaceChildren();
      output.disabled = true;
      $('#r-status', root).textContent = '设置已修改';
    } else if (!output.disabled) $('#r-status', root).textContent = '设置已修改';
  };
};

Runner.prototype.validateStats = function (params) {
  const fail = (key, message) => {
    const el = $('#f-' + key, this.el);
    const details = el.closest('details');
    if (details) details.open = true;
    (el.querySelector('input') || el).focus();
    $('#r-hint', this.el).textContent = message;
    toast(message, true);
    return false;
  };
  for (const p of this.params) {
    const el = $('#f-' + p.name, this.el);
    if (el.closest('.field').style.display === 'none') continue;
    if (p.required && params[p.name] == null) return fail(p.name, '请填写' + (p.label || p.name));
    if (el.validity?.badInput || (p.type === 'int' && el.value && !Number.isInteger(+el.value))) {
      return fail(p.name, '请检查数值格式');
    }
  }
  if (params.time && params.time === params.event) return fail('event', '随访时间和事件必须使用不同列');
  if (this.stats.name === 'samplesize') {
    for (const key of ['alpha', 'power', 'p', 'p1', 'p2', 'sensitivity', 'specificity', 'margin', 'event_rate']) {
      if (key in params && !(params[key] > 0 && params[key] < 1)) return fail(key, '请输入大于 0 且小于 1 的值');
    }
    for (const key of ['ratio', 'sd', 'hr', 'precision']) {
      if (key in params && params[key] <= 0) return fail(key, '请输入正数');
    }
  }
  return true;
};

Runner.prototype.statsBusy = function (busy) {
  for (const el of $$('.sx-config, #r-reset, #r-run', this.el)) el.disabled = busy;
  if (busy) {
    $('#sx-output', this.el).disabled = true;
    $('#r-result', this.el).replaceChildren();
    $('#r-console-card', this.el).hidden = true;
    this.setStatus('running', '提交中');
  }
};

Runner.prototype.statsResult = function () {
  const output = $('#sx-output', this.el);
  const result = $('#r-result', this.el);
  const log = $('#r-console-card', this.el);
  const details = document.createElement('details');
  details.className = 'sx-record';
  details.innerHTML = '<summary>本次数据、参数与运行日志</summary>' + this.statsRecord;
  const directory = $('.kv', result);
  if (directory) details.append(directory);
  $('#r-stop', log).hidden = true;
  details.append(log);
  result.append(details);
  output.disabled = false;
  output.click();
};

Runner.prototype.run = async function (entryOverride) {
  const btn = $('#r-run', this.el);
  if (btn && btn.disabled) return;
  const body = this.payload();
  if (this.stats && !this.validateStats(body.params)) return;
  if (btn) btn.disabled = true;
  $('#r-hint', this.el).textContent = '';
  if (this.stats) {
    const labels = new Map(this.params.map((p) => [p.name, p.label || p.name]));
    this.statsRecord = '<dl>' + Object.entries(body).filter(([k]) => k.startsWith('data'))
      .map(([k, v]) => '<dt>' + (k === 'data' ? '数据' : '第二份数据') + '</dt><dd>' + esc(v) + '</dd>').join('')
      + Object.entries(body.params).map(([k, v]) => '<dt>' + esc(labels.get(k)) + '</dt><dd>'
        + esc(Array.isArray(v) ? v.join('、') : String(v)) + '</dd>').join('') + '</dl>';
    this.el.insertBefore($('#r-console-card', this.el), $('#r-result', this.el));
    $('#r-stop', this.el).hidden = false;
    this.statsBusy(true);
  }
  if (entryOverride) body.entry = entryOverride;
  try {
    const d = await api(this.apiBase() + '/run', { method: 'POST', body: JSON.stringify(body) });
    if (!this.el.isConnected) return;
    this.job = d.job;
    this.lines = 0;
    this.showConsole();
    this.setStatus('running', '运行中');
    this.startTimer();
    this.poll();
  } catch (e) {
    if (!this.el.isConnected) return;
    if (this.stats) this.statsBusy(false);
    $('#r-hint', this.el).textContent = '启动失败：' + e.message;
    this.setStatus('failed', '启动失败');
    toast(e.message, true);
  } finally {
    if (btn && !this.stats) btn.disabled = false;
  }
};

Runner.prototype.runGrid = async function () {
  const base = this.collect();
  if (!base.outcome || !base.features || !base.features.length) {
    toast('先选结局变量与自变量，再网格搜索', true);
    return;
  }
  const grid = { model: ['logit_np', 'logistic', 'random_forest'], C: [0.1, 1.0],
                 n_estimators: [200] };
  const params = {
    outcome: base.outcome, features: base.features,
    cv: base.cv || 5, test_size: base.test_size || 0.3,
    seed: base.seed || 42, param_grid: JSON.stringify(grid),
  };
  this.target = 'kunai_std.ml.grid:grid_search';
  this.name = '网格搜索（自动选型）';
  await this.run();
};

Runner.prototype.showConsole = function () {
  const card = $('#r-console-card', this.el);
  if (!card) return;
  card.hidden = false;
  if (this.lines === 0) $('#r-console', this.el).innerHTML = '';
};

Runner.prototype.setStatus = function (st, text) {
  const el = $('#r-status', this.el);
  if (el) { el.className = 'chip ' + (st === 'succeeded' ? 'ok' : st === 'failed' ? 'err'
    : st === 'running' ? 'run' : ''); el.textContent = text; }
  const ls = $('#r-log-status', this.el);
  if (ls) ls.textContent = text;
};

Runner.prototype.startTimer = function () {
  this._t0 = Date.now();
  clearInterval(this._timer);
  this._timer = setInterval(() => {
    const el = $('#r-hint', this.el);
    if (el) el.textContent = '已运行 ' + fmtDur((Date.now() - this._t0) / 1000);
  }, 500);
};

Runner.prototype.stop = async function () {
  if (!this.job) return;
  try {
    await api(this.apiBase() + '/jobs/' + encodeURIComponent(this.job.id) + '/stop',
      { method: 'POST', body: '{}' });
  } catch (e) { toast('停止失败：' + e.message, true); }
};

Runner.prototype.poll = async function () {
  if (!this.job) return;
  const self = this;
  try {
    const d = await api(this.apiBase() + '/jobs/' + encodeURIComponent(this.job.id));
    if (!this.el.isConnected) return;
    const job = d.job;
    this.job = job;
    this.appendLines(job.lines || [], job.line_offset || 0);
    if (['queued', 'running', 'finishing'].includes(job.status)) {
      this._poll = setTimeout(() => self.poll(), 700);
      return;
    }
    clearInterval(this._timer);
    clearTimeout(this._poll);
    const ok = job.status === 'succeeded';
    if (this.stats) this.statsBusy(false);
    this.setStatus(job.status, ok ? '已完成' : job.status === 'stopped' ? '已停止' : '失败');
    if (job.error) this.pushLine('err', job.error);
    if (job.result) this.renderResult(job.result, job);
    if (this.stats && ok && job.result) this.statsResult();
    if (ok && this.onDone) this.onDone(job);
    const hint = $('#r-hint', this.el);
    if (hint && job.elapsed) hint.textContent = '用时 ' + fmtDur(job.elapsed);
    if (!ok) toast(job.error || '运行失败', true);
  } catch (e) {
    if (this.el.isConnected) this._poll = setTimeout(() => self.poll(), 1500);
  }
};

Runner.prototype.appendLines = function (lines, offset) {
  if (!lines.length) return;
  const box = $('#r-console', this.el);
  if (!box) return;
  const fresh = lines.slice(Math.max(0, this.lines - offset));
  fresh.forEach((l) => {
    const ln = document.createElement('span');
    ln.className = 'ln ' + (l.kind || 'log');
    ln.innerHTML = '<span class="tm">' + esc(l.t || '') + '</span>' + esc(l.text || '');
    box.appendChild(ln);
  });
  this.lines = offset + lines.length;
  if (($('#r-autoscroll', this.el) || {}).checked) box.scrollTop = box.scrollHeight;
};

Runner.prototype.pushLine = function (kind, text) {
  const box = $('#r-console', this.el);
  if (!box) return;
  const ln = document.createElement('span');
  ln.className = 'ln ' + kind;
  ln.textContent = text;
  box.appendChild(ln);
  box.scrollTop = box.scrollHeight;
};

Runner.prototype.fileUrl = function (rel) {
  return this.apiBase() + '/jobs/' + encodeURIComponent(this.job.id)
    + '/file?rel=' + encodeURIComponent(rel);
};

Runner.prototype.renderResult = function (m, job) {
  const box = $('#r-result', this.el);
  if (!box) return;
  const metrics = m.metrics || {};
  // files 是一串绝对路径，放进指标卡会把版面撑破，单独渲染成下载区
  const outFiles = Array.isArray(metrics.files) ? metrics.files : [];
  const keys = Object.keys(metrics).filter((k) => k !== 'files');
  const tables = m.tables || {};
  const figs = m.figures || [];
  const warns = (m.warnings || []).slice(0, 6);
  const terms = {
    n_rows: '数据行数', n_total: '总样本量', n_groups: '组数', group: '分组变量',
    group_sizes: '各组样本量', n: '样本量', n_train: '训练集例数', n_valid: '验证集例数',
    n_test: '测试集例数', n_events: '事件数', outcome: '结局变量', exposure: '暴露变量',
    n_missing: '缺失数', family: '模型族', engine: '计算引擎', method: '统计方法',
    table1: '基线特征表', normality: '正态性检验', coefficients: '回归系数',
    preview_train: '训练集预览', preview_valid: '验证集预览', preview_test: '测试集预览',
    roc_points: 'ROC 曲线坐标', interaction: '交互作用检验', distribution: '分布',
  };
  const term = (key) => this.stats && Object.hasOwn(terms, key)
    ? '<span title="' + esc(key) + '">' + terms[key] + '</span>' : esc(key);

  const reportBase = this.apiBase() + '/jobs/' + encodeURIComponent(this.job.id) + '/report';
  let html = '<div class="card"><div class="row spread"><h2 style="margin:0">结果</h2>'
    + '<span class="row" style="gap:8px;align-items:center;flex-wrap:wrap">'
    + '<a class="btn sm primary" href="' + reportBase + '?format=docx" download title="下载包含指标、图表和结果表的 Word 报告">下载报告（Word）</a>'
    + '<a class="btn sm" href="' + reportBase + '?format=html" download title="下载可离线打开、可打印为 PDF 的 HTML 报告">下载 HTML</a>'
    + '<span class="sub">run_id ' + esc(m.run_id || (job && job.id) || '') + ' · '
    + fmtDur(m.elapsed || 0) + '</span></span></div>';
  // 指标值可能是嵌套对象（样本量的"主要结果"、MR 的估计块），直接 esc 会显示 [object Object]
  const fmtMetric = (v) => {
    if (v === null || v === undefined) return '—';
    if (typeof v === 'number') return fmtNum(v);
    if (typeof v !== 'object') return String(v);
    const parts = Object.entries(v)
      .filter(([, x]) => x === null || typeof x !== 'object' || Array.isArray(x))
      .map(([k2, x2]) => k2 + ' ' + (typeof x2 === 'number' ? fmtNum(x2)
        : Array.isArray(x2) ? x2.join('/') : String(x2)));
    return parts.length ? parts.join('；') : '';
  };
  html += '<div class="metrics" style="margin-top:12px">'
    + (keys.length ? keys.map((k) => '<div class="metric"><div class="k">' + term(k)
      + '</div><div class="v">' + esc(fmtMetric(metrics[k]))
      + '</div></div>').join('') : '<div class="empty" style="grid-column:1/-1">无指标</div>')
    + '</div>';
  if (warns.length) {
    html += '<div class="note warn" style="margin-top:12px"><b>提示</b><ul class="list-plain">'
      + warns.map((w) => '<li>' + esc(w) + '</li>').join('') + '</ul></div>';
  }
  html += '</div>';

  if (figs.length) {
    html += '<div class="card"><h2>图表</h2><div class="figs">'
      + figs.map((f) => {
        const url = this.fileUrl(f.rel);
        return '<div class="fig"><img src="' + url + '" data-zoom="' + url + '" data-name="'
          + esc(f.name) + '" alt="' + esc(f.name) + '"><div class="cap"><span class="ellip">'
          + esc(f.name) + '</span><span class="row" style="gap:6px">'
          + '<button class="btn sm" data-zoom="' + url + '" data-name="' + esc(f.name) + '">查看</button>'
          + '<a class="btn sm" href="' + url + '&download=1" download="' + esc(f.name) + '">下载</a>'
          + '</span></div></div>';
      }).join('') + '</div></div>';
  }

  const tkeys = Object.keys(tables);
  if (tkeys.length) {
    html += '<div class="card"><h2>数据表</h2>'
      + tkeys.map((name) => {
        const t = tables[name];
        const cols = t.columns || [];
        const rows = t.preview || [];
        return '<div style="margin-bottom:16px"><div class="row spread" style="margin-bottom:6px">'
          + '<b>' + term(name) + '</b><span class="sub">' + t.rows + ' 行 × ' + t.cols + ' 列 '
          + '<a href="' + this.fileUrl(t.csv) + '&download=1" download>下载 CSV</a></span></div>'
          + '<div class="tbl"><table><thead><tr>' + cols.map((c) => '<th>' + esc(c) + '</th>').join('')
          + '</tr></thead><tbody>' + rows.map((r) => '<tr>' + cols.map((c) =>
            '<td>' + esc(typeof r[c] === 'number' ? fmtNum(r[c]) : r[c]) + '</td>').join('') + '</tr>').join('')
          + '</tbody></table></div></div>';
      }).join('') + '</div>';
  }

  const docFiles = outFiles.filter((f) => /\.(docx|html|xlsx|xls|pdf)$/i.test(f));
  if (docFiles.length) {
    const runDir = String(m.run_dir || '').replace(/\\/g, '/');
    html += '<div class="card"><h2>生成文件</h2><div class="row" style="gap:8px;flex-wrap:wrap">'
      + docFiles.map((abs) => {
        const full = String(abs).replace(/\\/g, '/');
        const rel = runDir && full.startsWith(runDir) ? full.slice(runDir.length + 1) : full;
        const name = rel.split('/').pop();
        const url = this.fileUrl(rel) + '&download=1';
        const ext = (name.split('.').pop() || '').toLowerCase();
        const label = ext === 'docx' ? '下载 Word（三线表）' : ('下载 ' + name);
        return '<a class="btn sm primary" href="' + url + '" download="' + esc(name) + '">'
          + esc(label) + '</a>';
      }).join('') + '</div>'
      + '<div class="hint" style="margin-top:8px">Word 里只有三条横线（顶线/表头线/底线 1.5-0.75 pt），'
      + '可直接粘贴进投稿稿件。</div></div>';
  }

  if (m.run_dir) {
    html += '<div class="card tight"><div class="kv"><div class="k">产物目录</div><div class="mono">'
      + esc(m.run_dir) + '</div></div><div class="row" style="margin-top:10px;gap:8px;flex-wrap:wrap">'
      + '<a class="btn sm primary" href="' + reportBase + '?format=docx" download>下载报告（Word）</a>'
      + '<a class="btn sm" href="' + reportBase + '?format=html" download>下载 HTML 报告</a>'
      + '<a class="btn sm" href="' + this.apiBase() + '/jobs/' + encodeURIComponent(this.job.id)
      + '/zip">打包下载</a></div></div>';
  }
  box.innerHTML = html;
};

Runner.prototype.destroy = function () {
  clearTimeout(this._poll);
  clearInterval(this._timer);
};
