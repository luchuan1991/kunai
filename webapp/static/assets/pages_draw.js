/* 插图排版 · 页面（v2：多画布 + 矢量基础图形 + 中英切换）
 *
 * 路由
 * ----
 *   #/figlab          我的插图（卡片列表）
 *   #/figlab/e/<id>   编辑器
 *
 * 编辑器三栏：左（画布尺寸 + 选中属性）、中（插入工具条 + 画布）、右（缩放 + 图层）。
 * 顶栏：作品名 / 语言 / 上次保存 / 预览 / 保存 / 导出 / 退出。
 *
 * 为什么所有对象都能任意拉伸
 * --------------------------
 * 科研图里 90% 的线是横线、竖线、细长箭头，锁等比会让这些操作没法做。
 * 所以八向手柄自由改宽高，按住 Shift 才锁比例。
 */
'use strict';

/* ============================== 文案 ============================== */

const DrawI18N = {
  zh: {
    listTitle: '我的插图', listSub: '每个画布独立保存，随时改', newDoc: '新建画布',
    newPoster: '新建海报',
    open: '打开', rename: '重命名', del: '删除', dup: '复制', empty: '还没有画布，点「新建画布」开始',
    back: '返回列表', namePh: '未命名画布', lang: '界面语言', preview: '预览', save: '保存',
    export: '导出', exit: '退出', savedAt: '上次保存',
    canvas: '画布', ratio: '宽高比', unit: '单位', bg: '背景', bgTransparent: '透明背景',
    insert: '插入', line: '线段', shape: '形状', arrow: '箭头', bracket: '括号',
    freehand: '自由手绘', image: '本地图片',
    straight: '直线', step: '折线', arc: '曲线', dashed: '虚线',
    rect: '矩形', round: '圆角矩形', ellipse: '椭圆', circle: '圆形', diamond: '菱形',
    triangle: '三角形', parallelogram: '平行四边形', trapezoid: '梯形', hexagon: '六边形',
    cylinder: '圆柱', squareBracket: '方括号', brace: '大括号',
    semicircle: '半圆', sector: '扇形', ring: '环形', polygon: '多边形', star: '星形', fatArrow: '箭头块',
    props: '属性', pos: '位置与尺寸', fill: '填充', stroke: '描边', strokeW: '粗细',
    dashOn: '虚线', opacity: '不透明度', rotate: '旋转角', text: '文字', fontSize: '字号',
    table: '表格', rows: '行', cols: '列', cell: '单元格', cellText: '单元格文字',
    clearCell: '清空本格', border: '边框色', dashGap: '虚线间隔', headRow: '首行表头',
    addRow: '加一行', addCol: '加一列', textColor: '文字色', grid: '网格与字号',
    layersTree: '图层', stamp: '样式预设', cancel: '取消', apply: '应用',
    lock: '锁定', unlock: '解锁', front: '置顶', back: '置底',
    upOne: '上移一层', downOne: '下移一层', dupOne: '复制一份',
    align: '对齐', alignL: '左对齐', alignC: '水平居中', alignR: '右对齐',
    alignT: '顶部对齐', alignM: '垂直居中', alignB: '底部对齐',
    flipH: '水平翻转', flipV: '垂直翻转', grey: '置灰', group: '编组', ungroup: '解组',
    zoomIn: '放大', zoomOut: '缩小', zoomReset: '重置缩放', fit: '适应窗口',
    snap: '吸附对齐', grid: '网格', layers: '图层',
    stateObjs: '个对象', noSel: '未选中对象（点画布里的图形）',
    saved: '已保存', previewHint: 'Esc 关闭', confirmDel: '删除这张画布？不可撤销',
    undo: '撤销', redo: '重做', curve: '线型', ends: '端点',
    version: '版本历史', gallery: '返回画廊',
    noName: '先给画布起个名字', imported: '已导入',
  },
  en: {
    listTitle: 'My figures', listSub: 'Each canvas is saved separately', newDoc: 'New canvas',
    newPoster: 'New poster',
    open: 'Open', rename: 'Rename', del: 'Delete', dup: 'Duplicate', empty: 'No canvas yet',
    back: 'Back to list', namePh: 'Untitled', lang: 'Language', preview: 'Preview', save: 'Save',
    export: 'Export', exit: 'Exit', savedAt: 'Saved',
    canvas: 'Canvas', ratio: 'Ratio', unit: 'Unit', bg: 'Background', bgTransparent: 'Transparent',
    insert: 'Insert', line: 'Line', shape: 'Shape', arrow: 'Arrow', bracket: 'Bracket',
    freehand: 'Freehand', image: 'Image',
    straight: 'Straight', step: 'Elbow', arc: 'Curve', dashed: 'Dashed',
    rect: 'Rectangle', round: 'Rounded', ellipse: 'Ellipse', circle: 'Circle', diamond: 'Diamond',
    triangle: 'Triangle', parallelogram: 'Parallelogram', trapezoid: 'Trapezoid', hexagon: 'Hexagon',
    cylinder: 'Cylinder', squareBracket: 'Square bracket', brace: 'Brace',
    semicircle: 'Half circle', sector: 'Sector', ring: 'Ring', polygon: 'Polygon', star: 'Star', fatArrow: 'Arrow block',
    props: 'Properties', pos: 'Position & size', fill: 'Fill', stroke: 'Stroke', strokeW: 'Width',
    dashOn: 'Dashed', opacity: 'Opacity', rotate: 'Rotate', text: 'Text', fontSize: 'Size',
    table: 'Table', rows: 'Rows', cols: 'Cols', cell: 'Cell', cellText: 'Cell text',
    clearCell: 'Clear cell', border: 'Border', dashGap: 'Dash gap', headRow: 'Header row',
    addRow: 'Add row', addCol: 'Add column', textColor: 'Text color', grid: 'Grid & size',
    layersTree: 'Layers', stamp: 'Style presets', cancel: 'Cancel', apply: 'Apply',
    lock: 'Lock', unlock: 'Unlock', front: 'Bring to front', back: 'Send to back',
    upOne: 'Move up', downOne: 'Move down', dupOne: 'Duplicate',
    align: 'Align', alignL: 'Align left', alignC: 'Center H', alignR: 'Align right',
    alignT: 'Align top', alignM: 'Center V', alignB: 'Align bottom',
    flipH: 'Flip horizontally', flipV: 'Flip vertically', grey: 'Grey out',
    group: 'Group', ungroup: 'Ungroup',
    zoomIn: 'Zoom in', zoomOut: 'Zoom out', zoomReset: 'Reset zoom', fit: 'Fit',
    snap: 'Snap', grid: 'Grid', layers: 'Layers',
    stateObjs: 'objects', noSel: 'Nothing selected',
    saved: 'Saved', previewHint: 'Esc to close', confirmDel: 'Delete this canvas? Cannot be undone',
    undo: 'Undo', redo: 'Redo', curve: 'Curve', ends: 'Ends',
    version: 'Version history', gallery: 'Gallery',
    noName: 'Name the canvas first', imported: 'Imported',
  },
};

let DLang = 'zh';
function T(k) { return (DrawI18N[DLang] && DrawI18N[DLang][k]) || DrawI18N.zh[k] || k; }

/* ============================== 文档仓库 ============================== */

const DrawStore = {
  KEY: 'kunai.draw.docs',
  data: null,

  read() {
    if (this.data) return this.data;
    let d = null;
    try { d = JSON.parse(localStorage.getItem(this.KEY) || 'null'); } catch (e) { d = null; }
    if (!d || !Array.isArray(d.docs)) {
      let old = null;
      try { old = JSON.parse(localStorage.getItem('kunai.draw.scene') || 'null'); } catch (e) { old = null; }
      d = { docs: [] };
      if (old && old.objects) d.docs.push({ id: 'd' + Date.now(), name: '画布 1', scene: old, updated: Date.now() });
    }
    this.data = d;
    return d;
  },

  flush() {
    try { localStorage.setItem(this.KEY, JSON.stringify(this.data)); } catch (e) { /* 隐私模式 */ }
  },

  list() { return this.read().docs.slice().sort((a, b) => (b.updated || 0) - (a.updated || 0)); },
  get(id) { return this.read().docs.find((d) => d.id === id) || null; },

  create(name, scene) {
    const d = this.read();
    const doc = {
      id: 'd' + Date.now().toString(36) + Math.random().toString(36).slice(2, 5),
      name: name || (DLang === 'zh' ? '画布 ' : 'Canvas ') + (d.docs.length + 1),
      scene: scene || DrawCore.blank(),
      updated: Date.now(),
    };
    d.docs.push(doc);
    this.flush();
    return doc;
  },

  save(id, scene, name) {
    const doc = this.get(id);
    if (!doc) return;
    doc.scene = scene;
    if (name) doc.name = name;
    doc.updated = Date.now();
    this.flush();
  },

  rename(id, name) {
    const doc = this.get(id);
    if (!doc) return;
    doc.name = name;
    doc.updated = Date.now();
    this.flush();
  },

  remove(id) {
    const d = this.read();
    d.docs = d.docs.filter((x) => x.id !== id);
    this.flush();
  },

  duplicate(id) {
    const src = this.get(id);
    if (!src) return null;
    const d = this.read();
    const doc = {
      id: 'd' + Date.now().toString(36) + Math.random().toString(36).slice(2, 5),
      name: src.name + (DLang === 'zh' ? ' 副本' : ' copy'),
      scene: DrawCore.clone(src.scene),
      updated: Date.now(),
    };
    d.docs.push(doc);
    this.flush();
    return doc;
  },
};

/* ============================== 素材库（用户自建，矢量优先） ==============================
 * 旧的位图包已清空：ML Visuals 与 Servier 的切片在放大、换色、投稿转 EPS 时都吃亏。
 * 这里改成「谁用谁导入」——SVG 优先，PNG/JPEG 也收，但界面上标注清楚。
 * 存在 localStorage，换机器用导出 JSON 带走（scene 里存的是 dataURL，不依赖本机文件）。
 */
const DrawLib = {
  KEY: 'kunai.draw.lib',
  data: null,

  read() {
    if (this.data) return this.data;
    let d = null;
    try { d = JSON.parse(localStorage.getItem(this.KEY) || 'null'); } catch (e) { d = null; }
    this.data = Array.isArray(d) ? d : [];
    return this.data;
  },
  flush() {
    try { localStorage.setItem(this.KEY, JSON.stringify(this.data)); } catch (e) { /* 隐私模式 */ }
  },
  list() { return this.read(); },
  add(item) {
    this.read().push(Object.assign({ id: 'a' + Date.now().toString(36) }, item));
    this.flush();
  },
  remove(id) {
    this.data = this.read().filter((x) => x.id !== id);
    this.flush();
  },
};

/* 从 SVG 文本里取宽高比：先看 width/height，再看 viewBox。取不到就按 4:3 */
function dSvgSize(text) {
  const head = text.slice(0, 2000);
  const m = head.match(/viewBox\s*=\s*["']([-\d.\s]+)["']/i);
  if (m) {
    const p = m[1].trim().split(/[\s,]+/).map(Number);
    if (p.length === 4 && p[2] > 0 && p[3] > 0) return { w: p[2], h: p[3] };
  }
  const wm = head.match(/\swidth\s*=\s*["']([\d.]+)/i);
  const hm = head.match(/\sheight\s*=\s*["']([\d.]+)/i);
  if (wm && hm) return { w: +wm[1], h: +hm[1] };
  return { w: 160, h: 120 };
}

/* ============================== 状态 ============================== */

const DrawState = {
  docId: null, scene: null, sel: [], tool: null,
  snapOn: true, gridOn: false, zoom: 1,
  rulerOn: false, grayView: false, guideOn: true,
  history: [], future: [],
};

function dSel() { return DrawState.sel.length ? DrawState.scene.objects.find((o) => o.id === DrawState.sel[0]) || null : null; }
function dSelObjs() { return DrawState.sel.map((id) => DrawState.scene.objects.find((o) => o.id === id)).filter(Boolean); }

/* 编组用 group 字段：选中一个成员就整组选中，拖动/删除自然一起走 */
function dExpandGroup(ids) {
  const gids = new Set();
  ids.forEach((id) => {
    const o = DrawState.scene.objects.find((x) => x.id === id);
    if (o && o.group) gids.add(o.group);
  });
  if (!gids.size) return ids.slice();
  const all = DrawState.scene.objects.filter((o) => o.group && gids.has(o.group)).map((o) => o.id);
  return Array.from(new Set(ids.concat(all)));
}

/* ============================== 小工具 ============================== */

/* 预设色板：Okabe-Ito 色盲友好配色 + 灰阶。
 * 科研图最常被要求"改成黑白/灰度"，所以灰阶单独给一排，别让人自己调。 */
const D_PALETTE = ['#1c2230', '#4a5468', '#8b94a5', '#c7ccd6', '#ffffff',
  '#0072B2', '#56B4E9', '#009E73', '#F0E442', '#E69F00',
  '#D55E00', '#CC79A7', '#5B21B6', '#A32D2D'];

/* 文字样式预设：截图里 Shape 面板顶部那排 Aa。
 * 值固定成「期刊常用层级」，因为医生调字号没有参照，给一组起点比给滑杆有用。 */
const D_TEXT_PRESETS = [
  { id: 'h1', aa: 22, size: 26, bold: true, color: '#1c2230' },
  { id: 'h2', aa: 18, size: 19, bold: true, color: '#37405a' },
  { id: 'body', aa: 15, size: 14, bold: false, color: '#1c2230' },
  { id: 'note', aa: 12, size: 11, bold: false, color: '#4a5468' },
  { id: 'sub', aa: 10, size: 9.5, bold: false, color: '#6b7484' },
  { id: 'emph', aa: 15, size: 14, bold: true, color: '#b3261e' },
];

/* 配色方案：成对的「填充 + 描边」。单给填充色会得到没有轮廓的色块，
 * 而医学插图里色块几乎都有描边；成对给能保证改完立刻可用。 */
const D_SCHEMES = [
  { id: 'blue', fill: '#E8F0FE', stroke: '#2F6BFF' },
  { id: 'teal', fill: '#E4F6F8', stroke: '#0E7490' },
  { id: 'green', fill: '#E6F4EA', stroke: '#1E8E3E' },
  { id: 'orange', fill: '#FEF0E1', stroke: '#E8710A' },
  { id: 'red', fill: '#FDE8EC', stroke: '#C5221F' },
  { id: 'purple', fill: '#F0EAFE', stroke: '#6A3FD1' },
  { id: 'grey', fill: '#F1F3F5', stroke: '#5F6368' },
  { id: 'deep', fill: '#1F4C8C', stroke: '#16325E' },
  { id: 'wine', fill: '#8C2F39', stroke: '#6B222B' },
  { id: 'plain', fill: '#FFFFFF', stroke: '#1C2230' },
];

function dTextPresets(o) {
  return '<div class="d-sec"><div class="d-sec-h">' + T('stamp') + '</div><div class="d-aas">' +
    D_TEXT_PRESETS.map((p) =>
      '<button class="d-aa' + ((o.size === p.size && !!o.bold === p.bold) ? ' on' : '') +
      '" data-aap="' + p.id + '"' + tip(p.id === 'h1' ? (DLang === 'zh' ? '一级标题' : 'Heading 1')
        : p.id === 'h2' ? (DLang === 'zh' ? '二级标题' : 'Heading 2')
        : p.id === 'body' ? (DLang === 'zh' ? '正文' : 'Body')
        : p.id === 'note' ? (DLang === 'zh' ? '图注' : 'Caption')
        : p.id === 'sub' ? (DLang === 'zh' ? '小标签' : 'Small label')
        : (DLang === 'zh' ? '强调' : 'Emphasis')) +
      '><span style="font-size:' + p.aa + 'px' + (p.bold ? ';font-weight:700' : '') + '">Aa</span></button>').join('') +
    '</div></div>';
}

function dSchemePresets(o) {
  const hit = D_SCHEMES.find((x) => String(o.fill || '').toUpperCase() === x.fill.toUpperCase());
  const a = (o.type === 'icon' && o.asset && o.asset !== '__image__') ? DrawAssets.byId(o.asset) : null;
  /* 图标用「真身缩略图」而不是纯色块：同一对色在细胞和线粒体上的观感差很多，
   * 只给色块等于让人闭眼选。截图里 BioRender 也是这么做的。 */
  const cell = (x) => a
    ? '<button class="d-th' + (hit && hit.id === x.id ? ' on' : '') + '" data-sch="' + x.id +
      '" style="background:' + x.fill + '"' + tip(x.id) + '>' + dAssetSvg(a, 34, x.fill, x.stroke) + '</button>'
    : '<button class="d-sch' + (hit && hit.id === x.id ? ' on' : '') + '" data-sch="' + x.id +
      '" style="background:' + x.fill + ';border-color:' + x.stroke + '"' + tip(x.id) + '></button>';
  return '<div class="d-sec"><div class="d-sec-h">' + (DLang === 'zh' ? '配色预设' : 'Presets') +
    '<button class="d-editbtn" data-see="1">' + (DLang === 'zh' ? '重置' : 'Reset') + '</button></div>' +
    '<div class="' + (a ? 'd-thumbs' : 'd-schemes') + '">' + D_SCHEMES.map(cell).join('') + '</div>' +
    '<div class="d-sec-h" style="margin-top:8px">' + (DLang === 'zh' ? '整块换色' : 'Color overlay') + '</div>' +
    '<div class="d-sw">' + D_PALETTE.slice(5).map((c) =>
      '<button data-ovl="' + c + '" style="background:' + c + '"></button>').join('') + '</div></div>';
}

/* 把颜色按比例压暗，用做描边（同一个色相，比手调 HSL 稳） */
function dDarken(hex, k) {
  const h = String(hex || '#888888').replace('#', '');
  const n = h.length === 3 ? h.split('').map((c) => c + c).join('') : h;
  const num = parseInt(n.slice(0, 6), 16);
  const r = Math.round((num >> 16) * k), g = Math.round(((num >> 8) & 255) * k), b = Math.round((num & 255) * k);
  return '#' + [r, g, b].map((v) => Math.max(0, Math.min(255, v)).toString(16).padStart(2, '0')).join('');
}

function dSwatches(target, cur) {
  const c0 = String(cur || '').toLowerCase();
  return '<div class="d-sw" data-target="' + target + '">' + D_PALETTE.map((c) =>
    '<button data-c="' + c + '" style="background:' + c + '"' +
    (c0 === c.toLowerCase() ? ' class="on"' : '') + '></button>').join('') + '</div>';
}

const $d = (s, r) => (r || document).querySelector(s);
const $$d = (s, r) => Array.from((r || document).querySelectorAll(s));

function dEsc(s) {
  return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
    .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}
function dStamp() {
  const d = new Date(), p = (n) => String(n).padStart(2, '0');
  return d.getFullYear() + p(d.getMonth() + 1) + p(d.getDate()) + '-' + p(d.getHours()) + p(d.getMinutes());
}
function dTime(ts) {
  if (!ts) return '—';
  const d = new Date(ts), p = (n) => String(n).padStart(2, '0');
  return (d.getMonth() + 1) + '-' + p(d.getDate()) + ' ' + p(d.getHours()) + ':' + p(d.getMinutes());
}
function dDownload(name, blob) {
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = name;
  document.body.appendChild(a);
  a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 500);
}
/* 悬停提示只留 CSS 的 data-jstip。不要再加 title 或 aria-label：
 * Edge 会把 title 和 aria-label 都当成原生提示弹出来，与自定义黑框叠成两个。
 * 无障碍名由按钮内的可见文字/图标承担，不再重复声明。 */
function tip(k) { const s = dEsc(T(k)); return ' data-jstip="' + s + '" aria-label="' + s + '"'; }
/* 兜底：任何模块/旧缓存再给 [data-jstip] 元素加 title，都定期摘掉，
 * 保证浏览器最多只弹一个提示。 */
if (typeof document !== 'undefined') {
  const stripTipTitles = () => {
    /* 旧缓存/第三方如果还在用 data-tip，迁移到浏览器不认识的自定义属性，
     * 否则 Edge 会把它当原生提示再弹一个。
     * 只处理 插图排版内部的元素：工具页的 tk-tip 仍靠 data-tip 定位。 */
    document.querySelectorAll('.dapp, .d-libdlg, .d-inmenu').forEach((root) => {
      const list = root.matches('[data-tip]') ? [root] : [];
      root.querySelectorAll('[data-tip]').forEach((el) => list.push(el));
      list.forEach((el) => {
        el.setAttribute('data-jstip', el.getAttribute('data-tip'));
        el.removeAttribute('data-tip');
      });
    });
    document.querySelectorAll('[data-jstip][title]').forEach((el) => el.removeAttribute('title'));

  };
  stripTipTitles();
  setInterval(stripTipTitles, 1500);
}
function dNextZ() { return DrawState.scene.objects.reduce((m, o) => Math.max(m, o.z || 0), 0) + 1; }

/* ============================== 渲染 ============================== */

function dCommit() {
  DrawState.history.push(JSON.stringify(DrawState.scene));
  if (DrawState.history.length > 80) DrawState.history.shift();
  DrawState.future.length = 0;
  dPaint();
  dRefreshProps();
  dRefreshLayers();
  dMarkDirty();
}

function dPaint() {
  const svg = $d('#d-svg');
  if (!svg || !DrawState.scene) return;
  const c = DrawState.scene.canvas;
  const viewBox = '0 0 ' + c.w + ' ' + c.h;
  if (svg.getAttribute('viewBox') !== viewBox) {
    svg.setAttribute('viewBox', viewBox);
    dZoom(null);
  }
  dStageBg();
  const box = document.createElement('div');
  box.innerHTML = DrawCore.sceneToSvg(DrawState.scene, { background: false, editor: true });
  svg.innerHTML = box.firstChild.innerHTML;
  dDrawHandles(svg);
  dDrawCellBox(svg);
  dUpdateFloat();
  dUpdateStatus();
}

function dUpdateStatus() {
  const el = $d('#d-status');
  if (!el) return;
  const c = DrawState.scene.canvas;
  const n = DrawState.scene.objects.length;
  const selN = DrawState.sel.length;
  $d('#d-undo').disabled = DrawState.history.length < 2;
  $d('#d-redo').disabled = !DrawState.future.length;
  $d('#d-del').disabled = !selN;
  const cnt = $d('#d-st-count');
  if (cnt) {
    cnt.textContent = (selN ? selN + ' / ' : '') + n + ' ' + T('stateObjs') +
      ' · ' + c.w + '×' + c.h + ' px';
  }
  const zl = $d('#d-zlabel');
  if (zl) zl.textContent = Math.round(DrawState.zoom * 100) + '%';
  const zs = $d('#d-zslider');
  if (zs) zs.value = Math.round(DrawState.zoom * 100);
  const dot = $d('#d-st-bgdot');
  if (dot) dot.style.background = (c.bg && c.bg !== 'transparent') ? c.bg : 'transparent';
  const g = $d('#d-grid2');
  if (g) g.classList.toggle('on', !!DrawState.gridOn);
  const r = $d('#d-ruler2');
  if (r) r.classList.toggle('on', !!DrawState.rulerOn);
}

/* 八向手柄 + 旋转 */
const HANDLES = [['nw', 0, 0], ['n', .5, 0], ['ne', 1, 0], ['e', 1, .5], ['se', 1, 1], ['s', .5, 1], ['sw', 0, 1], ['w', 0, .5]];
const CUR = { nw: 'nwse-resize', n: 'ns-resize', ne: 'nesw-resize', e: 'ew-resize',
  se: 'nwse-resize', s: 'ns-resize', sw: 'nesw-resize', w: 'ew-resize' };

function dDrawHandles(svg) {
  const objs = dSelObjs();
  if (!objs.length) return;
  const b = objs.length === 1 ? DrawCore.bboxOf(objs[0]) : DrawCore.unionBox(objs);
  if (!b) return;
  const NS = 'http://www.w3.org/2000/svg';
  const g = document.createElementNS(NS, 'g');
  g.setAttribute('pointer-events', 'none');

  const frame = document.createElementNS(NS, 'rect');
  frame.setAttribute('x', b.x - 2); frame.setAttribute('y', b.y - 2);
  frame.setAttribute('width', b.w + 4); frame.setAttribute('height', b.h + 4);
  frame.setAttribute('fill', 'none'); frame.setAttribute('stroke', '#2f6bff');
  frame.setAttribute('stroke-width', '1.2'); frame.setAttribute('stroke-dasharray', '4 3');
  g.appendChild(frame);

  /* 多选/编组也画八向手柄：模板插入后是一组，用户可以整组缩放。
   * 含箭头时不画旋转手柄（箭头由 from/to 决定，没有独立旋转中心）。 */
  if (objs.length > 1 || objs[0].type !== 'arrow') {
    HANDLES.forEach(([key, fx, fy]) => {
      const r = document.createElementNS(NS, 'rect');
      r.setAttribute('x', b.x + b.w * fx - 4); r.setAttribute('y', b.y + b.h * fy - 4);
      r.setAttribute('width', 8); r.setAttribute('height', 8); r.setAttribute('rx', 1.5);
      r.setAttribute('fill', '#fff'); r.setAttribute('stroke', '#2f6bff'); r.setAttribute('stroke-width', '1.3');
      r.setAttribute('pointer-events', 'all'); r.setAttribute('data-handle', key);
      r.setAttribute('style', 'cursor:' + CUR[key]);
      g.appendChild(r);
    });
    if (objs.length === 1 && (objs[0].type === 'icon' || objs[0].type === 'shape')) {
      const cx = b.x + b.w / 2;
      const ln = document.createElementNS(NS, 'line');
      ln.setAttribute('x1', cx); ln.setAttribute('y1', b.y - 2);
      ln.setAttribute('x2', cx); ln.setAttribute('y2', b.y - 13);
      ln.setAttribute('stroke', '#2f6bff'); ln.setAttribute('stroke-width', '1.2');
      g.appendChild(ln);
      const knob = document.createElementNS(NS, 'circle');
      knob.setAttribute('cx', cx); knob.setAttribute('cy', b.y - 18); knob.setAttribute('r', 5);
      knob.setAttribute('fill', '#fff'); knob.setAttribute('stroke', '#2f6bff'); knob.setAttribute('stroke-width', '1.3');
      knob.setAttribute('pointer-events', 'all'); knob.setAttribute('data-handle', 'rot');
      knob.setAttribute('style', 'cursor:grab');
      g.appendChild(knob);
    }
  }
  svg.appendChild(g);
}

/* ============================== 画布交互 ============================== */

function dWireCanvas() {
  const svg = $d('#d-svg');
  const stage = $d('#d-stage');
  if (!svg) return;

  const toLocal = (ev) => {
    const p = svg.createSVGPoint();
    p.x = ev.clientX; p.y = ev.clientY;
    const m = svg.getScreenCTM();
    if (!m) return { x: 0, y: 0 };
    const q = p.matrixTransform(m.inverse());
    return { x: q.x, y: q.y };
  };

  let drag = null;

  svg.addEventListener('pointerdown', (ev) => {
    const hEl = ev.target.closest('[data-handle]');
    const host = ev.target.closest('[data-oid]');
    const p = toLocal(ev);

    if (hEl) {
      const key = hEl.getAttribute('data-handle');
      const objs = dSelObjs();
      if (!objs.length) return;
      const b = objs.length === 1 ? DrawCore.bboxOf(objs[0]) : DrawCore.unionBox(objs);
      if (!b) return;
      drag = { mode: key === 'rot' ? 'rotate' : 'resize', key, id: objs[0].id,
        members: objs.map(o => ({ o, original: DrawCore.clone(o) })),
        x0: p.x, y0: p.y, b0: { x: b.x, y: b.y, w: b.w, h: b.h }, cx: b.cx, cy: b.cy };
      svg.setPointerCapture(ev.pointerId);
      ev.preventDefault();
      return;
    }

    if (DrawState.tool) {
      if (DrawState.tool.kind === 'path') { dStartFreehand(ev); ev.preventDefault(); return; }
      drag = { mode: 'draw', tool: Object.assign({}, DrawState.tool), x0: p.x, y0: p.y };
      svg.setPointerCapture(ev.pointerId);
      dPreviewDraw({ x: p.x, y: p.y }, { x: p.x, y: p.y });
      ev.preventDefault();
      return;
    }

    if (host) {
      const id = host.getAttribute('data-oid');
      const o = DrawState.scene.objects.find((it) => it.id === id);
      if (!o) return;
      if (o.locked) {
        toast(DLang === 'zh' ? '已锁定，先在属性里解锁' : 'Locked — unlock in properties', true);
        DrawState.sel = [id];
        dPaint(); dRefreshProps();
        return;
      }
      /* 表格：先判边框（拖列宽/行高），再判单元格 */
      if (o.type === 'table') {
        const cws = DrawCore.colWidths(o);
        const rhs = DrawCore.rowHeights(o);
        let acc = o.x;
        for (let i = 0; i < cws.length - 1; i++) {
          acc += cws[i];
          if (Math.abs(p.x - acc) <= 5) {
            drag = { mode: 'colresize', id: o.id, idx: i, x0: p.x, w0: cws.slice() };
            try { svg.setPointerCapture(ev.pointerId); } catch (e2) { /* 忽略 */ }
            dPaint(); dRefreshProps();
            return;
          }
        }
        let accY = o.y;
        for (let i = 0; i < rhs.length - 1; i++) {
          accY += rhs[i];
          if (Math.abs(p.y - accY) <= 5) {
            drag = { mode: 'rowresize', id: o.id, idx: i, y0: p.y, h0: rhs.slice() };
            try { svg.setPointerCapture(ev.pointerId); } catch (e2) { /* 忽略 */ }
            dPaint(); dRefreshProps();
            return;
          }
        }
        const at = DrawCore.cellAt(o, p.x, p.y);
        if (ev.shiftKey && o.cellRange) {
          const r0 = Math.min(o.cellRange[0], at[0]), c0 = Math.min(o.cellRange[1], at[1]);
          const r1 = Math.max(o.cellRange[0], at[0]), c1 = Math.max(o.cellRange[1], at[1]);
          o.cellRange = [r0, c0, r1, c1];
        } else {
          o.cellRange = [at[0], at[1], at[0], at[1]];
        }
        o.cellSel = [at[0], at[1]];
      }
      const ids = dExpandGroup([id]);
      const wantCopy = ev.ctrlKey || ev.metaKey || ev.altKey;
      if (wantCopy) {
        /* Ctrl 拖拽时 Shift 表示「沿路径阵列」，不表示加选；
         * 否则第一次按下会把点中的对象追加进选区，一拖复制出两份。 */
        if (DrawState.sel.indexOf(id) < 0) DrawState.sel = ids;
      } else if (ev.shiftKey) {
        /* Shift 点选：已选中的再点一次是取消（和图层列表、资源管理器一致）。
         * 之前只会往上加，选错了只能点空白重来。 */
        const allIn = ids.every((x) => DrawState.sel.indexOf(x) >= 0);
        if (allIn) DrawState.sel = DrawState.sel.filter((x) => ids.indexOf(x) < 0);
        else DrawState.sel = DrawState.sel.concat(ids.filter((x) => DrawState.sel.indexOf(x) < 0));
        if (!DrawState.sel.length) {
          drag = null;
          dPaint(); dRefreshProps(); dRefreshLayers();
          return;
        }
      } else if (DrawState.sel.indexOf(id) < 0) {
        DrawState.sel = ids;
      }

      /* Ctrl / Alt + 拖拽 = 拖出副本：原件留在原地，副本跟着指针走。
       * Ctrl + Shift + 拖拽 = 沿路径落副本（每 56px 一个），排膜蛋白、排细胞用得上。 */
      const trail = wantCopy && ev.shiftKey;
      let copyIds = null;
      if (wantCopy) {
        const base = dNextZ();
        const copies = dSelObjs().map((it, i) => {
          const c = DrawCore.clone(it);
          c.id = DrawCore.uid();
          c.z = base + i;
          delete c.group;          // 副本不再和原件同组，否则拖动会互相牵连
          return c;
        });
        DrawState.scene.objects.push(...copies);
        DrawState.sel = copies.map((c) => c.id);
        copyIds = copies.map((c) => c.id);
      }
      drag = { mode: 'move', x0: p.x, y0: p.y, trail, copyIds, last: { x: p.x, y: p.y },
        start: dSelObjs().map((it) => ({ id: it.id, snap: JSON.parse(JSON.stringify(it)) })) };
      svg.setPointerCapture(ev.pointerId);
      dPaint(); dRefreshProps(); dRefreshLayers();
      return;
    }

    /* 空白处按下 = 开始框选。之前这里直接清空选区，所以永远框不出东西。 */
    drag = { mode: 'marquee', x0: p.x, y0: p.y, x1: p.x, y1: p.y,
      add: ev.shiftKey, base: ev.shiftKey ? DrawState.sel.slice() : [] };
    if (!ev.shiftKey) { DrawState.sel = []; dPaint(); dRefreshProps(); dRefreshLayers(); }
    try { svg.setPointerCapture(ev.pointerId); } catch (e) { /* 旧浏览器 */ }
    dMarquee(drag, true);
  });

  svg.addEventListener('pointermove', (ev) => {
    if (!drag) return;
    const p = toLocal(ev);

    if (drag.mode === 'draw') {
      drag.p1 = p;
      dPreviewDraw({ x: drag.x0, y: drag.y0 }, p);
      return;
    }

    if (drag.mode === 'marquee') {
      drag.x1 = p.x; drag.y1 = p.y;
      dMarquee(drag, true);
      return;
    }

    if (drag.mode === 'move') {
      let dx = p.x - drag.x0, dy = p.y - drag.y0;
      if (Math.abs(dx) + Math.abs(dy) > 2) drag.moved = true;
      if (DrawState.snapOn && drag.start.length === 1) {
        const base = DrawCore.bboxOf(drag.start[0].snap);
        if (base) {
          const others = DrawState.scene.objects
            .filter((it) => DrawState.sel.indexOf(it.id) < 0 && it.type !== 'arrow')
            .map((it) => DrawCore.bboxOf(it)).filter(Boolean);
          const s = DrawCore.snap({ x: base.x + dx, y: base.y + dy, w: base.w, h: base.h }, others, 6);
          dx += s.dx; dy += s.dy;
          dGuides(s.lines);
        }
      }
      drag.start.forEach((rec) => {
        const o = DrawState.scene.objects.find((x) => x.id === rec.id);
        if (o) dApplyMove(o, rec.snap, dx, dy);
      });
      /* 沿路径阵列：走够间距就落一份「冻结的」副本。
       * 冻结的副本不进 drag.start，所以它留在原地，只有原件继续跟着指针走。 */
      if (drag.trail) {
        const dist = Math.hypot(p.x - drag.last.x, p.y - drag.last.y);
        if (dist >= 56) {
          drag.last = { x: p.x, y: p.y };
          const base = dNextZ();
          const stamps = drag.start.map((rec, i) => {
            const src = DrawState.scene.objects.find((x) => x.id === rec.id);
            if (!src) return null;
            const c = DrawCore.clone(src);
            c.id = DrawCore.uid();
            c.z = base + i;
            return c;
          }).filter(Boolean);
          DrawState.scene.objects.push(...stamps);
        }
      }
      dPaint();
      return;
    }

    if (drag.mode === 'colresize' || drag.mode === 'rowresize') {
      const o = DrawState.scene.objects.find((x) => x.id === drag.id);
      if (!o) return;
      const horiz = drag.mode === 'colresize';
      const d0 = horiz ? (p.x - drag.x0) : (p.y - drag.y0);
      const base = horiz ? drag.w0 : drag.h0;
      const i = drag.idx;
      const min = 24;
      let a = base[i] + d0, b2 = base[i + 1] - d0;
      if (a < min) { b2 -= (min - a); a = min; }
      if (b2 < min) { a -= (min - b2); b2 = min; }
      const arr = base.slice();
      arr[i] = Math.max(min, a);
      arr[i + 1] = Math.max(min, b2);
      if (horiz) o.colW = arr; else o.rowH = arr;
      dPaint(); dRefreshProps();
      return;
    }

    if (drag.mode === 'resize') {
      if (drag.members.length > 1) {
        dApplyGroupResize(drag, p, ev.shiftKey);
      } else {
        const o = DrawState.scene.objects.find((x) => x.id === drag.id);
        if (!o) return;
        dApplyResize(o, drag, p, ev.shiftKey);
      }
      dPaint(); dRefreshProps();
      return;
    }

    if (drag.mode === 'rotate') {
      const o = DrawState.scene.objects.find((x) => x.id === drag.id);
      if (!o) return;
      let deg = Math.atan2(p.y - drag.cy, p.x - drag.cx) * 180 / Math.PI + 90;
      if (ev.shiftKey) deg = Math.round(deg / 15) * 15;
      o.rotate = Math.round(deg);
      dPaint(); dRefreshProps();
    }
  });

  const end = (ev) => {
    if (!drag) { dClearGuides(); return; }
    if (drag.mode === 'marquee') {
      dMarqueeEnd(drag);
    } else if (drag.mode === 'draw') {
      dFinishDraw(drag.tool, { x: drag.x0, y: drag.y0 }, drag.p1 || { x: drag.x0, y: drag.y0 });
      dClearPreview();
      DrawState.tool = null;
      dToolbarState();
    } else if (drag.mode === 'move' && !drag.moved) {
      /* 只点了一下没拖：Ctrl 单击不应该凭空冒出个副本，也不该产生一条撤销记录 */
      if (drag.copyIds) {
        const ids = drag.copyIds;
        DrawState.scene.objects = DrawState.scene.objects.filter((x) => ids.indexOf(x.id) < 0);
        DrawState.sel = [];
        dPaint(); dRefreshProps(); dRefreshLayers();
      }
    } else {
      dCommit();
    }
    dClearGuides();
    drag = null;
    try { svg.releasePointerCapture(ev.pointerId); } catch (e) { /* 忽略 */ }
  };
  svg.addEventListener('pointerup', end);
  svg.addEventListener('pointercancel', end);

  svg.addEventListener('dblclick', (ev) => {
    const host = ev.target.closest('[data-oid]');
    if (!host) return;
    const o = DrawState.scene.objects.find((x) => x.id === host.getAttribute('data-oid'));
    if (!o) return;
    /* 双击组内成员 = 进入组，只选这一层（BioRender 的「Double-click icon to edit」）。
     * 否则改子层颜色时会连整组一起改。 */
    if (o.group && DrawState.sel.length > 1) {
      DrawState.sel = [o.id];
      dPaint(); dRefreshProps(); dRefreshLayers();
      return;
    }
    if (o.type === 'text' || o.type === 'shape' || o.type === 'icon') {
      DrawState.sel = [o.id];
      dRefreshProps();
      const ta = $d('#d-text');
      if (ta) { ta.focus(); ta.select(); }
    }
  });

  svg.addEventListener('contextmenu', (ev) => {
    ev.preventDefault();
    const host = ev.target.closest('[data-oid]');
    if (host) {
      const id = host.getAttribute('data-oid');
      if (DrawState.sel.indexOf(id) < 0) {
        DrawState.sel = dExpandGroup([id]);
        dPaint(); dRefreshProps(); dRefreshLayers();
      }
      dContextMenu(ev.clientX, ev.clientY, false);
    } else {
      DrawState.sel = [];
      dPaint(); dRefreshProps(); dRefreshLayers();
      dContextMenu(ev.clientX, ev.clientY, true);
    }
  });

  stage.addEventListener('dragover', (ev) => ev.preventDefault());
  stage.addEventListener('drop', (ev) => {
    ev.preventDefault();
    const assetId = ev.dataTransfer.getData('application/x-kunai-icon');
    if (assetId) { dInsertAsset(assetId, toLocal(ev)); return; }
    const layoutId = ev.dataTransfer.getData('application/x-kunai-layout');
    if (layoutId) {
      const template = DrawCore.TEMPLATES.find(t => t.id === layoutId);
      if (template) dInsertTemplate(template.build(), toLocal(ev));
      return;
    }
    const f = ev.dataTransfer.files && ev.dataTransfer.files[0];
    if (!f || !/^image\//.test(f.type)) return;
    const p = toLocal(ev);
    const fr = new FileReader();
    fr.onload = () => {
      DrawState.scene.objects.push({ id: DrawCore.uid(), type: 'icon', asset: '__image__', src: fr.result,
        x: Math.round(p.x - 90), y: Math.round(p.y - 60), w: 180, h: 120, z: dNextZ() });
      dCommit();
    };
    fr.readAsDataURL(f);
  });
}

function dApplyMove(o, base, dx, dy) {
  if (o.type === 'arrow') return;
  if (o.type === 'line') {
    o.x1 = base.x1 + dx; o.y1 = base.y1 + dy;
    o.x2 = base.x2 + dx; o.y2 = base.y2 + dy;
    delete o.x; delete o.y; delete o.w; delete o.h;
  } else if (o.type === 'path') {
    o.points = base.points.map((q) => [q[0] + dx, q[1] + dy]);
  } else {
    o.x = Math.round(base.x + dx);
    o.y = Math.round(base.y + dy);
  }
}

/* 八向缩放：角点改两维，边改一维；Shift 才锁比例 */
function dApplyResize(o, drag, p, shift) {
  const b0 = drag.b0, k = drag.key, MIN = 6;
  let x = b0.x, y = b0.y, w = b0.w, h = b0.h;

  if (k.indexOf('e') >= 0) w = Math.max(MIN, p.x - b0.x);
  if (k.indexOf('s') >= 0) h = Math.max(MIN, p.y - b0.y);
  if (k.indexOf('w') >= 0) { const nx = Math.min(p.x, b0.x + b0.w - MIN); w = b0.x + b0.w - nx; x = nx; }
  if (k.indexOf('n') >= 0) { const ny = Math.min(p.y, b0.y + b0.h - MIN); h = b0.y + b0.h - ny; y = ny; }

  if (shift && k.length === 2) {
    const r = b0.w / (b0.h || 1);
    if (w / h > r) w = h * r; else h = w / r;
    if (k.indexOf('w') >= 0) x = b0.x + b0.w - w;
    if (k.indexOf('n') >= 0) y = b0.y + b0.h - h;
  }

  if (o.type === 'line') {
    const sx = w / (b0.w || 1), sy = h / (b0.h || 1);
    o.x1 = x + (o.x1 - b0.x) * sx; o.y1 = y + (o.y1 - b0.y) * sy;
    o.x2 = x + (o.x2 - b0.x) * sx; o.y2 = y + (o.y2 - b0.y) * sy;
    return;
  }
  if (o.type === 'path') {
    const sx = w / (b0.w || 1), sy = h / (b0.h || 1);
    o.points = o.points.map((q) => [x + (q[0] - b0.x) * sx, y + (q[1] - b0.y) * sy]);
    return;
  }
  o.x = x; o.y = y; o.w = w; o.h = h;
}

/* 多选/模板编组缩放：以整组包围盒为基准，每个成员的位置和尺寸按比例走。
 * 文字同时缩放字号，否则拉大版面后字还是原来那么小。 */
function dApplyGroupResize(drag, p, shift) {
  const b0 = drag.b0, k = drag.key, MIN = 6;
  let x = b0.x, y = b0.y, w = b0.w, h = b0.h;
  if (k.indexOf('e') >= 0) w = Math.max(MIN, p.x - b0.x);
  if (k.indexOf('s') >= 0) h = Math.max(MIN, p.y - b0.y);
  if (k.indexOf('w') >= 0) { const nx = Math.min(p.x, b0.x + b0.w - MIN); w = b0.x + b0.w - nx; x = nx; }
  if (k.indexOf('n') >= 0) { const ny = Math.min(p.y, b0.y + b0.h - MIN); h = b0.y + b0.h - ny; y = ny; }
  if (shift && k.length === 2) {
    const r = b0.w / (b0.h || 1);
    if (w / h > r) w = h * r; else h = w / r;
    if (k.indexOf('w') >= 0) x = b0.x + b0.w - w;
    if (k.indexOf('n') >= 0) y = b0.y + b0.h - h;
  }
  const sx = w / (b0.w || 1), sy = h / (b0.h || 1);
  for (const {o, original} of drag.members) dPlaceMember(o, original, b0, x, y, sx, sy);
}

// 拖动每一帧都以初始坐标为准。文字按自身锚点变换，连线保留节点引用。
function dPlaceMember(o, original, bounds, x, y, sx, sy) {
  const tx = n => x + (n - bounds.x) * sx;
  const ty = n => y + (n - bounds.y) * sy;
  const scale = Math.min(sx, sy);
  if (o.type === 'line') {
    o.x1 = tx(original.x1); o.y1 = ty(original.y1);
    o.x2 = tx(original.x2); o.y2 = ty(original.y2);
  } else if (o.type === 'path') {
    o.points = original.points.map(([px, py]) => [tx(px), ty(py)]);
  } else if (o.type === 'arrow') {
    if (original.viaTop) o.viaTop = original.viaTop * sy;
  } else {
    o.x = tx(original.x);
    o.y = ty(original.y);
    if (original.w) o.w = Math.max(1, original.w * sx);
    if (original.h) o.h = Math.max(1, original.h * sy);
  }
  if (original.size) o.size = original.size * scale;
  if (original.width) o.width = original.width * scale;
  if (original.radius) o.radius = original.radius * scale;
}

function dPreviewDraw(a, b) {
  const svg = $d('#d-svg');
  if (!svg) return;
  dClearPreview();
  const NS = 'http://www.w3.org/2000/svg';
  const g = document.createElementNS(NS, 'g');
  g.setAttribute('id', 'd-drawing-preview');
  g.setAttribute('pointer-events', 'none');
  const isLine = DrawState.tool && DrawState.tool.kind === 'line';
  const el = document.createElementNS(NS, isLine ? 'line' : 'rect');
  if (isLine) {
    el.setAttribute('x1', a.x); el.setAttribute('y1', a.y);
    el.setAttribute('x2', b.x); el.setAttribute('y2', b.y);
  } else {
    el.setAttribute('x', Math.min(a.x, b.x)); el.setAttribute('y', Math.min(a.y, b.y));
    el.setAttribute('width', Math.abs(b.x - a.x)); el.setAttribute('height', Math.abs(b.y - a.y));
  }
  el.setAttribute('fill', 'none');
  el.setAttribute('stroke', '#2f6bff');
  el.setAttribute('stroke-width', '1.4');
  el.setAttribute('stroke-dasharray', '5 4');
  g.appendChild(el);
  svg.appendChild(g);
}

function dClearPreview() {
  const g = $d('#d-drawing-preview');
  if (g) g.remove();
}

function dFinishDraw(tool, a, b) {
  const x = Math.min(a.x, b.x), y = Math.min(a.y, b.y);
  let w = Math.abs(b.x - a.x), h = Math.abs(b.y - a.y);
  const tiny = w < 6 && h < 6;
  if (tiny) { w = 160; h = 90; }
  const z = dNextZ();
  let obj = null;

  if (tool.kind === 'line') {
    obj = { id: DrawCore.uid(), type: 'line', x1: a.x, y1: a.y,
      x2: tiny ? a.x + 160 : b.x, y2: tiny ? a.y : b.y,
      stroke: '#262626', width: 2, curve: tool.curve || 'straight',
      arrowStart: 'none', arrowEnd: tool.arrow ? 'arrow' : 'none', dash: !!tool.dash, z };
  } else if (tool.kind === 'shape') {
    obj = { id: DrawCore.uid(), type: 'shape', shape: tool.shape || 'rect',
      x: Math.round(x), y: Math.round(y), w: Math.max(8, Math.round(w)), h: Math.max(8, Math.round(h)),
      fill: tool.shape === 'circle' || tool.shape === 'ellipse' ? '#ffffff' : '#ffffff',
      stroke: '#2b3245', width: 1.6, radius: 10, z };
  } else if (tool.kind === 'bracket') {
    obj = { id: DrawCore.uid(), type: 'bracket', shape: tool.shape || 'bracket',
      x: Math.round(x), y: Math.round(y), w: Math.max(24, Math.round(w)), h: Math.max(60, Math.round(h)),
      flipX: !!tool.flipX, stroke: '#2b3245', width: 1.8, z };
  }
  if (!obj) return;
  DrawState.scene.objects.push(obj);
  DrawState.sel = [obj.id];
  dCommit();
}

function dStartFreehand(ev) {
  const svg = $d('#d-svg');
  if (!svg) return;
  const toLocal = (e) => {
    const p = svg.createSVGPoint();
    p.x = e.clientX; p.y = e.clientY;
    const q = p.matrixTransform(svg.getScreenCTM().inverse());
    return [q.x, q.y];
  };
  const pts = [toLocal(ev)];
  const move = (e) => { pts.push(toLocal(e)); dFakePath(pts); };
  const up = () => {
    document.removeEventListener('pointermove', move);
    document.removeEventListener('pointerup', up);
    dClearPreview();
    if (pts.length > 2) {
      DrawState.scene.objects.push({ id: DrawCore.uid(), type: 'path',
        points: pts.map((p) => [Math.round(p[0]), Math.round(p[1])]),
        stroke: '#262626', width: 2, z: dNextZ() });
      DrawState.sel = [DrawState.scene.objects[DrawState.scene.objects.length - 1].id];
      dCommit();
    }
    DrawState.tool = null;
    dToolbarState();
  };
  document.addEventListener('pointermove', move);
  document.addEventListener('pointerup', up);
}

function dFakePath(pts) {
  const svg = $d('#d-svg');
  if (!svg) return;
  dClearPreview();
  const NS = 'http://www.w3.org/2000/svg';
  const path = document.createElementNS(NS, 'path');
  path.setAttribute('id', 'd-drawing-preview');
  path.setAttribute('d', pts.map((p, i) => (i ? 'L' : 'M') + p[0] + ',' + p[1]).join(' '));
  path.setAttribute('fill', 'none');
  path.setAttribute('stroke', '#2f6bff');
  path.setAttribute('stroke-width', '2');
  path.setAttribute('pointer-events', 'none');
  svg.appendChild(path);
}

function dGuides(lines) {
  const svg = $d('#d-svg');
  if (!svg) return;
  dClearGuides();
  if (DrawState.guideOn === false) return;   // 视图菜单里可以关掉对齐参考线
  if (!lines || !lines.length) return;
  const NS = 'http://www.w3.org/2000/svg';
  const g = document.createElementNS(NS, 'g');
  g.setAttribute('id', 'd-guides');
  lines.forEach((l) => {
    const ln = document.createElementNS(NS, 'line');
    ln.setAttribute('x1', l.x1); ln.setAttribute('y1', l.y1);
    ln.setAttribute('x2', l.x2); ln.setAttribute('y2', l.y2);
    ln.setAttribute('stroke', '#f59e0b');
    ln.setAttribute('stroke-width', '1');
    ln.setAttribute('stroke-dasharray', '5 4');
    ln.setAttribute('pointer-events', 'none');
    g.appendChild(ln);
  });
  svg.appendChild(g);
}

function dClearGuides() {
  const g = $d('#d-guides');
  if (g) g.remove();
}

/* ============================== 属性面板 ============================== */

function dMatchingLabel(icon, asset) {
  const bounds = DrawCore.bboxOf(icon);
  const names = [asset.zh, asset.en, asset.zh + '\n' + asset.en].filter(Boolean);
  const labels = DrawState.scene.objects.filter(o => o.type === 'text' && names.includes(o.text) &&
    !o.hidden && !o.locked && o.group === icon.group && Math.abs(o.x - bounds.cx) < 3 &&
    o.y >= bounds.y + bounds.h && o.y <= bounds.y + bounds.h + 90);
  return labels.length === 1 ? labels[0] : null;
}

function dLabelIcon(icon, text, existing) {
  if (existing) {
    if (existing.text === text) return;
    existing.text = text;
    if (text.includes('\n')) {
      existing.size = Math.min(existing.size || 16, 16);
      existing.y = Math.min(existing.y, DrawState.scene.canvas.h - existing.size * 1.38);
    }
    DrawState.sel = [existing.id];
    dCommit();
    return;
  }
  const canvas = DrawState.scene.canvas;
  const bounds = DrawCore.bboxOf(icon);
  const label = { id: DrawCore.uid(), type: 'text', x: bounds.cx, y: 0, text,
    size: 16, stroke: '#183a4b', z: dNextZ() };
  const initial = DrawCore.bboxOf(label);
  label.size = Math.min(label.size, label.size * (canvas.w - 12) / initial.w);
  const { w, h } = DrawCore.bboxOf(label);
  const halfWidth = w / 2 + 5, halfHeight = h / 2 + 5;
  const candidates = [
    [bounds.cx, bounds.y + bounds.h + halfHeight],
    [bounds.cx, bounds.y - halfHeight],
    [bounds.x + bounds.w + halfWidth, bounds.cy],
    [bounds.x - halfWidth, bounds.cy],
  ];
  const obstacles = DrawState.scene.objects.filter(o => !o.hidden && o !== icon).map(DrawCore.bboxOf).filter(Boolean);
  // 版式里常有包住图标的底色和边框，优先沿外框放标注。
  for (const box of obstacles) {
    if (box.x > bounds.x || box.y > bounds.y || box.x + box.w < bounds.x + bounds.w ||
        box.y + box.h < bounds.y + bounds.h) continue;
    candidates.push([box.cx, box.y + box.h + halfHeight], [box.cx, box.y - halfHeight],
      [box.x + box.w + halfWidth, box.cy], [box.x - halfWidth, box.cy]);
  }
  for (const side of [-1, 1]) {
    const x = bounds.cx + side * (bounds.w / 2 + halfWidth);
    candidates.push([x, bounds.y + bounds.h + halfHeight], [x, bounds.y - halfHeight]);
  }
  const options = candidates.map(([x, y]) => [
    Math.max(halfWidth, Math.min(canvas.w - halfWidth, x)),
    Math.max(halfHeight, Math.min(canvas.h - halfHeight, y)),
  ]);
  const free = ([x, y], box) => Math.abs(box.cx - x) >= halfWidth + box.w / 2 - 0.01 ||
    Math.abs(box.cy - y) >= halfHeight + box.h / 2 - 0.01;
  const available = options.filter(pos => free(pos, bounds));
  [label.x, label.y] = available.find(pos => obstacles.every(box => free(pos, box))) || available[0] || options[0];
  DrawState.scene.objects.push(label);
  DrawState.sel = [label.id];
  dCommit();
}

function dRefreshProps() {
  const box = $d('#d-props');
  if (!box) return;
  const objs = dSelObjs();
  $d('#d-canvas-options').hidden = !!objs.length;
  if (!objs.length) {
    box.innerHTML = '';
    const c = DrawState.scene.canvas;
    $d('#d-cw').value = c.w;
    $d('#d-ch').value = c.h;
    $d('#d-bg').value = c.bg && c.bg !== 'transparent' ? c.bg : '#ffffff';
    $d('#d-bgclear').classList.toggle('on', c.bg === 'transparent');
    const ratio = $d('#d-ratio');
    ratio.value = Array.from(ratio.options).find(opt => {
      const [w, h] = opt.value.split(':').map(Number);
      return Math.round(c.w * h / w) === c.h;
    })?.value || 'custom';
    return;
  }
  const o = objs[0];
  const b = objs.length === 1 ? DrawCore.bboxOf(o) : DrawCore.unionBox(objs);
  let h = '';

  /* 多选时不该显示「第一个对象的填充色」，那会让人以为改的是全部。
   * 只留对所有对象都成立的：位置、对齐、编组、透明度、删除。 */
  if (objs.length > 1) {
    const inGroup = objs.every((x) => x.group && x.group === o.group);
    h = '<div class="d-sec"><div class="d-sec-h">' + (DLang === 'zh' ? '已选' : 'Selected') +
      ' ' + objs.length + ' ' + (DLang === 'zh' ? '个对象' : 'objects') + '</div>' +
      '<div class="d-aisel">' + (DLang === 'zh'
        ? '拖动可整体移动；按 Ctrl 拖拽复制一份；双击画布上的对象进入组内单层。'
        : 'Drag to move; Ctrl-drag to copy; double-click to edit a single layer.') + '</div>' +
      '<div class="d-actions" style="margin-top:8px">' +
      '<button data-mact="group">' + T('group') + '</button>' +
      '<button data-mact="ungroup">' + T('ungroup') + '</button>' +
      '<button data-mact="align">' + T('align') + '</button></div>' +
      '<div class="d-actions" style="margin-top:5px">' +
      '<button data-mact="dup">' + T('dupOne') + '</button>' +
      '<button data-mact="grey">' + T('grey') + '</button>' +
      '<button class="danger" data-mact="del">' + T('del') + '</button></div>' +
      (inGroup ? '<div class="d-note">' + (DLang === 'zh' ? '这些对象已在同一组内' : 'These objects are grouped') + '</div>' : '') +
      '</div>' +
      '<div class="d-sec"><div class="d-sec-h">' + T('align') + '</div>' +
      '<div class="d-actions">' +
      [['l', '⇤'], ['c', '⇔'], ['r', '⇥'], ['t', '⤒'], ['m', '⇕'], ['b', '⤓']]
        .map((x) => '<button data-malign="' + x[0] + '">' + x[1] + '</button>').join('') +
      '</div></div>' +
      '<div class="d-sec"><div class="d-sec-h">' + T('opacity') + '</div>' +
      '<div class="d-row"><input id="p-op" type="range" min="10" max="100" value="' +
      Math.round((o.opacity == null ? 1 : o.opacity) * 100) + '"></div></div>';
    box.innerHTML = h;
    $$d('[data-mact]', box).forEach((btn) => {
      btn.onclick = () => {
        const act = btn.getAttribute('data-mact');
        if (act === 'group') dGroup();
        else if (act === 'ungroup') dUngroup();
        else if (act === 'align') dAlignMenu(btn);
        else dObjAction(act);
      };
    });
    $$d('[data-malign]', box).forEach((btn) => {
      btn.onclick = () => dAlign(btn.getAttribute('data-malign'));
    });
    const op = $d('#p-op', box);
    if (op) {
      op.oninput = (e) => {
        const v = Math.max(0.1, (parseInt(e.target.value, 10) || 100) / 100);
        objs.forEach((x) => { x.opacity = v; });
        dPaint();
      };
      op.onchange = () => dCommit();
    }
    return;
  }

  const asset = o.type === 'icon' && !o.src && DrawAssets.byId(o.asset);
  const existing = asset && dMatchingLabel(o, asset);
  if (asset) {
    const zh = DLang === 'zh';
    const action = existing ? (zh ? '切换标注' : 'Change label') : (zh ? '添加标注' : 'Label');
    h += '<div class="d-sec d-annotation"><div class="d-ident">' + dAssetSvg(asset, 43) +
      '<div><b>' + dEsc(asset.zh) + '</b><small>' + dEsc(asset.en) + '</small></div></div>' +
      '<div class="d-label-actions"><span>' + action + '</span>' +
      '<button data-label="zh">中文</button>' +
      (asset.en ? '<button data-label="en">EN</button><button data-label="both">' +
        (zh ? '双语' : 'Both') + '</button>' : '') + '</div></div>';
  }
  if (b) {
    h += '<div class="d-sec"><div class="d-sec-h">' + T('pos') + '</div><div class="d-grid2">' +
      '<label>X<input id="p-x" type="number" value="' + Math.round(b.x) + '"></label>' +
      '<label>Y<input id="p-y" type="number" value="' + Math.round(b.y) + '"></label>' +
      '<label>W<input id="p-w" type="number" value="' + Math.round(b.w) + '"></label>' +
      '<label>H<input id="p-h" type="number" value="' + Math.round(b.h) + '"></label></div></div>';
  }

  if (o.type === 'text') {
    h += '<div class="d-sec"><div class="d-sec-h">' + T('text') + '</div>' +
      '<textarea id="d-text" rows="2">' + dEsc(o.text || '') + '</textarea>' +
      '<div class="d-row"><label>' + T('fontSize') + '</label>' +
      '<input id="p-size" type="number" min="6" max="96" value="' + (o.size || 14) + '"></div>' +
      '<div class="d-row"><button class="d-mini' + (o.bold ? ' on' : '') + '" data-toggle="bold"><b>B</b></button>' +
      '<button class="d-mini' + (o.italic ? ' on' : '') + '" data-toggle="italic"><i>I</i></button></div></div>';
  }

  if (o.type === 'text' || o.type === 'shape') h += dTextPresets(o);

  if (o.type === 'shape' || o.type === 'icon' || o.type === 'bracket') {
    h += dSchemePresets(o);
    h += '<div class="d-sec"><div class="d-sec-h">' + T('fill') + '</div>' +
      dSwatches('fill', o.fill) +
      '<div class="d-row"><label>' + T('stroke') + '</label>' +
      '<input id="p-stroke" type="color" value="' + (o.stroke || '#2b3245') + '"></div>' +
      dSwatches('stroke', o.stroke) +
      '<div class="d-row"><label>' + T('strokeW') + '</label>' +
      '<input id="p-sw" type="range" min="0.5" max="8" step="0.5" value="' + (o.width || 1.6) + '">' +
      '<input id="p-swn" type="number" min="0.5" max="12" step="0.5" value="' + (o.width || 1.6) + '" class="d-num">' +
      '</div>' +
      '<div class="d-row"><label>' + T('dashOn') + '</label><input id="p-dash" type="checkbox"' +
      (o.dash ? ' checked' : '') + '>' +
      '<input id="p-dashgap" type="number" min="1" max="24" value="' + (o.dashGap || 4) + '" class="d-num" title="' +
      (DLang === 'zh' ? '虚线间隔' : 'Dash gap') + '"></div></div>';
  }

  if (o.type === 'shape') {
    h += '<div class="d-sec"><div class="d-sec-h">' + T('text') + '</div>' +
      '<textarea id="d-shape-text" rows="2" placeholder="' +
      (DLang === 'zh' ? '在形状里写字，可换行' : 'Text inside shape') + '">' + dEsc(o.text || '') + '</textarea>' +
      '<div class="d-row"><label>' + T('fontSize') + '</label>' +
      '<input id="p-size" type="number" min="6" max="160" value="' + (o.size || 14) + '" class="d-num">' +
      '<input id="p-tcolor" type="color" value="' + (o.textColor || '#1c2230') + '"></div>' +
      '<div class="d-row d-btnrow">' +
      '<button class="d-mini' + (o.align === 'left' ? ' on' : '') + '" data-align="left">⯇</button>' +
      '<button class="d-mini' + ((o.align || 'center') === 'center' ? ' on' : '') + '" data-align="center">≡</button>' +
      '<button class="d-mini' + (o.align === 'right' ? ' on' : '') + '" data-align="right">⯈</button>' +
      '<span class="d-sep"></span>' +
      '<button class="d-mini' + (o.bold ? ' on' : '') + '" data-toggle="bold"><b>B</b></button>' +
      '<button class="d-mini' + (o.italic ? ' on' : '') + '" data-toggle="italic"><i>I</i></button>' +
      '<button class="d-mini' + (o.underline ? ' on' : '') + '" data-toggle="underline"><u>U</u></button>' +
      '</div></div>';
  }

  /* 自由手绘线是 path，不是 line：以前属性面板只认 line，
   * 选中手绘线时没有描边颜色/粗细，用户以为不能改色。 */
  if (o.type === 'path') {
    h += '<div class="d-sec"><div class="d-sec-h">' + T('line') + '</div>' +
      dSwatches('stroke', o.stroke) +
      '<div class="d-row"><label>' + T('stroke') + '</label>' +
      '<input id="p-stroke" type="color" value="' + (o.stroke || '#262626') + '"></div>' +
      '<div class="d-row"><label>' + T('strokeW') + '</label>' +
      '<input id="p-sw" type="range" min="0.5" max="10" step="0.5" value="' + (o.width || 2) + '">' +
      '<input id="p-swn" type="number" min="0.5" max="16" step="0.5" value="' + (o.width || 2) + '" class="d-num">' +
      '</div>' +
      '<div class="d-row"><label>' + T('dashOn') + '</label><input id="p-dash" type="checkbox"' +
      (o.dash ? ' checked' : '') + '>' +
      '<input id="p-dashgap" type="number" min="1" max="24" value="' + (o.dashGap || 4) + '" class="d-num"></div></div>';
  }

  if (o.type === 'line') {
    const ends = ['none', 'arrow', 'open', 'dot', 'bar'];
    h += '<div class="d-sec"><div class="d-sec-h">' + T('line') + '</div>' +
      dSwatches('stroke', o.stroke) +
      '<div class="d-row"><label>' + T('stroke') + '</label>' +
      '<input id="p-stroke" type="color" value="' + (o.stroke || '#262626') + '"></div>' +
      '<div class="d-row"><label>' + T('strokeW') + '</label>' +
      '<input id="p-sw" type="range" min="0.5" max="10" step="0.5" value="' + (o.width || 2) + '">' +
      '<input id="p-swn" type="number" min="0.5" max="16" step="0.5" value="' + (o.width || 2) + '" class="d-num">' +
      '</div>' +
      '<div class="d-row"><label>' + T('dashOn') + '</label><input id="p-dash" type="checkbox"' +
      (o.dash ? ' checked' : '') + '>' +
      '<input id="p-dashgap" type="number" min="1" max="24" value="' + (o.dashGap || 4) + '" class="d-num"></div>' +
      '<div class="d-row"><label>' + T('curve') + '</label><select id="p-curve">' +
      ['straight', 'step', 'arc'].map((v) => '<option value="' + v + '"' + (o.curve === v ? ' selected' : '') + '>' +
        (v === 'straight' ? T('straight') : v === 'step' ? T('step') : T('arc')) + '</option>').join('') + '</select></div>' +
      '<div class="d-row"><label>' + T('ends') + '</label>' +
      '<select id="p-as">' + ends.map((v) => '<option value="' + v + '"' +
        ((o.arrowStart || 'none') === v ? ' selected' : '') + '>' + v + '</option>').join('') + '</select>' +
      '<select id="p-ae">' + ends.map((v) => '<option value="' + v + '"' +
        ((o.arrowEnd || 'none') === v ? ' selected' : '') + '>' + v + '</option>').join('') + '</select></div></div>';
  }

  if (o.type === 'chart') {
    h += '<div class="d-sec"><div class="d-sec-h">' + (DLang === 'zh' ? '数据图' : 'Chart') + '</div>' +
      '<select id="p-ctype">' +
      [['bar', DLang === 'zh' ? '柱状图' : 'Bar'], ['line', DLang === 'zh' ? '折线图' : 'Line'],
       ['scatter', DLang === 'zh' ? '散点图' : 'Scatter'], ['box', DLang === 'zh' ? '箱线图' : 'Box'],
       ['pie', DLang === 'zh' ? '饼图' : 'Pie']]
        .map((x) => '<option value="' + x[0] + '"' + (o.chart === x[0] ? ' selected' : '') + '>' + x[1] + '</option>').join('') +
      '</select>' +
      '<div class="d-row"><label>' + (DLang === 'zh' ? '标题' : 'Title') + '</label>' +
      '<input id="p-ctitle" type="text" value="' + dEsc(o.title || '') + '"></div></div>';
  }

  if (o.type === 'table') {
    const sel = o.cellSel || [0, 0];
    const cell = DrawCore.cellOf(o, sel[0], sel[1]);
    h += '<div class="d-sec"><div class="d-sec-h">' + T('table') + '</div>' +
      '<div class="d-row"><label>' + T('rows') + '</label>' +
      '<input id="p-trows" type="number" min="1" max="40" value="' + o.rows + '" class="d-num">' +
      '<label>' + T('cols') + '</label>' +
      '<input id="p-tcols" type="number" min="1" max="20" value="' + o.cols + '" class="d-num">' +
      '<button class="d-mini" data-tact="addRow"' + tip('addRow') + '>+行</button>' +
      '<button class="d-mini" data-tact="addCol"' + tip('addCol') + '>+列</button></div>' +
      '<div class="d-row"><button class="d-mini" data-tact="delRow">−行</button>' +
      '<button class="d-mini" data-tact="delCol">−列</button>' +
      '<button class="d-mini" data-tact="clearCell">' + T('clearCell') + '</button></div>' +
      '<div class="d-row"><button class="d-mini" id="p-tcsv" style="flex:1">' +
      (DLang === 'zh' ? '导入 CSV / TSV' : 'Import CSV / TSV') + '</button></div></div>';

    h += '<div class="d-sec"><div class="d-sec-h">' + T('cell') + ' ' + (sel[0] + 1) + '-' + (sel[1] + 1) + '</div>' +
      '<textarea id="t-cell-text" rows="2" placeholder="' + T('cellText') + '">' + dEsc(cell.text || '') + '</textarea>' +
      '<div class="d-row"><label>' + T('fill') + '</label><input id="t-cell-fill" type="color" value="' +
      (cell.fill || '#ffffff') + '">' +
      '<label>' + T('textColor') + '</label><input id="t-cell-color" type="color" value="' +
      (cell.color || o.textColor || '#1c2230') + '"></div>' +
      '<div class="d-row d-btnrow">' +
      '<button class="d-mini' + (cell.bold ? ' on' : '') + '" data-tcell="bold"><b>B</b></button>' +
      '<button class="d-mini' + (cell.italic ? ' on' : '') + '" data-tcell="italic"><i>I</i></button>' +
      '<span class="d-sep"></span>' +
      ['left', 'center', 'right'].map((v) => '<button class="d-mini' +
        (((cell.align || o.align || 'center') === v) ? ' on' : '') + '" data-talign="' + v + '">' +
        (v === 'left' ? '⯇' : v === 'center' ? '≡' : '⯈') + '</button>').join('') +
      '</div></div>';

    h += '<div class="d-sec"><div class="d-sec-h">' + T('grid') + '</div>' +
      '<div class="d-row"><label>' + T('border') + '</label>' +
      '<input id="t-border" type="color" value="' + (o.border || '#8b949e') + '">' +
      '<input id="t-bw" type="number" min="0" max="6" step="0.5" value="' + (o.borderWidth == null ? 1 : o.borderWidth) + '" class="d-num"></div>' +
      '<div class="d-row"><label>' + T('dashGap') + '</label>' +
      '<input id="t-bdash" type="number" min="0" max="16" value="' + (o.borderDash || 0) + '" class="d-num">' +
      '<label>' + T('fontSize') + '</label>' +
      '<input id="t-fs" type="number" min="6" max="48" value="' + (o.fontSize || 13) + '" class="d-num"></div>' +
      '<div class="d-row"><label>' + T('headRow') + '</label><input id="t-head" type="checkbox"' +
      (o.headerRow ? ' checked' : '') + '>' +
      '<input id="t-headfill" type="color" value="' + (o.headFill || '#f1f4f9') + '"></div></div>';
  }

  if (o.type === 'icon' || o.type === 'shape' || o.type === 'table' || o.type === 'chart') {
    h += '<div class="d-sec"><div class="d-sec-h">' + (DLang === 'zh' ? '图注' : 'Caption') +
      '<button class="d-editbtn" id="p-capclear">' + (DLang === 'zh' ? '清除' : 'Clear') + '</button></div>' +
      '<textarea id="p-caption" rows="2" placeholder="' + (DLang === 'zh'
        ? '图注跟着对象走，拖动时不会掉队' : 'Caption follows the object') + '">' +
      dEsc(o.caption || '') + '</textarea>' +
      '<div class="d-row"><label>' + (DLang === 'zh' ? '字号' : 'Size') + '</label>' +
      '<input id="p-capsize" type="number" min="6" max="32" value="' + (o.captionSize || 11) + '" class="d-num">' +
      '<input id="p-capcolor" type="color" value="' + (o.captionColor || '#4a5468') + '"></div></div>';
  }

  if (o.type === 'arrow') {
    h += '<div class="d-sec"><div class="d-sec-h">' + T('arrow') + '</div><select id="p-sem">' +
      [['stimulate', '激活 →'], ['inhibit', '抑制 ⊣'], ['indirect', '间接 ⇢'], ['translocate', '转位 ⇢']]
        .map((x) => '<option value="' + x[0] + '"' + (o.semantics === x[0] ? ' selected' : '') + '>' + x[1] + '</option>').join('') +
      '</select></div>';
  }

  h += '<div class="d-sec"><div class="d-sec-h">' + (DLang === 'zh' ? '改图助手' : 'Editing assistant') + '</div>' +
    '<div class="d-airow">' +
    '<button data-ai="custom">✎ ' + (DLang === 'zh' ? '自然语言改图' : 'Custom edit') + '</button>' +
    '<button data-ai="restyle">✦ ' + (DLang === 'zh' ? '一键换风格' : 'Restyle') + '</button>' +
    '</div><div class="d-note">' + (DLang === 'zh'
      ? '改的是矢量属性（颜色/线宽/虚线/圆角），不重画整图，投稿放大不糊。'
      : 'Edits vector properties; no re-render, stays sharp.') + '</div></div>';

  h += '<div class="d-sec"><div class="d-sec-h">' + T('opacity') + ' / ' + T('rotate') + '</div>' +
    '<div class="d-row"><input id="p-op" type="range" min="10" max="100" value="' +
    Math.round((o.opacity == null ? 1 : o.opacity) * 100) + '"></div>' +
    '<div class="d-row"><input id="p-rot" type="number" step="15" value="' + (o.rotate || 0) + '"></div>' +
    '<div class="d-row"><label>' + (DLang === 'zh' ? '饱和度' : 'Saturation') + '</label>' +
    '<input id="p-sat" type="range" min="0" max="100" value="' + (o.sat == null ? 100 : o.sat) + '">' +
    '<input id="p-satn" type="number" min="0" max="100" value="' + (o.sat == null ? 100 : o.sat) + '" class="d-num"></div>' +
    '<div class="d-row"><label>' + (DLang === 'zh' ? '发光' : 'Glow') + '</label>' +
    '<input id="p-glow" type="range" min="0" max="12" value="' + (o.glow || 0) + '">' +
    '<input id="p-glown" type="number" min="0" max="12" value="' + (o.glow || 0) + '" class="d-num"></div></div>';

  h += '<div class="d-sec d-actions">' +
    '<button' + tip('dupOne') + ' data-act="dup">' + T('dupOne') + '</button>' +
    '<button' + tip('upOne') + ' data-act="up">↑</button>' +
    '<button' + tip('downOne') + ' data-act="down">↓</button>' +
    '<button' + tip(o.locked ? 'unlock' : 'lock') + ' data-act="lock">' + (o.locked ? T('unlock') : T('lock')) + '</button>' +
    '<button class="danger"' + tip('del') + ' data-act="del">' + T('del') + '</button></div>';

  box.innerHTML = h;
  if (asset) {
    $$d('[data-label]', box).forEach(button => {
      button.onclick = () => {
        const lang = button.dataset.label;
        dLabelIcon(o, lang === 'both' ? asset.zh + '\n' + asset.en : asset[lang], existing);
        $d('.d-inspector').scrollTop = 0;
      };
    });
  }
  dWireProps();
}

function dWireProps() {
  const g = (id) => $d('#' + id);
  const set = (fn, commit) => { const o = dSel(); if (!o) return; fn(o); dPaint(); if (commit) dCommit(); };

  if (g('p-x')) g('p-x').onchange = (e) => set((o) => {
    const b = DrawCore.bboxOf(o); dShift(o, (parseFloat(e.target.value) || 0) - b.x, 0);
  }, true);
  if (g('p-y')) g('p-y').onchange = (e) => set((o) => {
    const b = DrawCore.bboxOf(o); dShift(o, 0, (parseFloat(e.target.value) || 0) - b.y);
  }, true);
  if (g('p-w')) g('p-w').onchange = (e) => set((o) => { o.w = Math.max(6, parseFloat(e.target.value) || o.w); }, true);
  if (g('p-h')) g('p-h').onchange = (e) => set((o) => { o.h = Math.max(6, parseFloat(e.target.value) || o.h); }, true);
  if (g('d-text')) {
    g('d-text').oninput = (e) => set((o) => { o.text = e.target.value; });
    g('d-text').onchange = () => dCommit();
  }
  if (g('p-size')) g('p-size').onchange = (e) => set((o) => { o.size = parseInt(e.target.value, 10) || 14; }, true);
  if (g('p-swn')) g('p-swn').onchange = (e) => set((o) => { o.width = Math.max(0.5, parseFloat(e.target.value) || 1.5); }, true);
  if (g('p-caption')) {
    g('p-caption').oninput = (e) => set((o) => { o.caption = e.target.value; });
    g('p-caption').onchange = () => dCommit();
  }
  if (g('p-capclear')) g('p-capclear').onclick = () => set((o) => { delete o.caption; }, true) || dRefreshProps();
  if (g('p-capsize')) g('p-capsize').onchange = (e) => set((o) => { o.captionSize = parseInt(e.target.value, 10) || 11; }, true);
  if (g('p-capcolor')) {
    g('p-capcolor').oninput = (e) => set((o) => { o.captionColor = e.target.value; });
    g('p-capcolor').onchange = () => dCommit();
  }

  if (g('p-sat')) {
    g('p-sat').oninput = (e) => { set((o) => { o.sat = parseInt(e.target.value, 10); }); if (g('p-satn')) g('p-satn').value = e.target.value; };
    g('p-sat').onchange = () => dCommit();
  }
  if (g('p-satn')) g('p-satn').onchange = (e) => {
    const v = Math.max(0, Math.min(100, parseInt(e.target.value, 10) || 0));
    set((o) => { o.sat = v; }, true);
  };
  if (g('p-glow')) {
    g('p-glow').oninput = (e) => { set((o) => { o.glow = parseInt(e.target.value, 10); }); if (g('p-glown')) g('p-glown').value = e.target.value; };
    g('p-glow').onchange = () => dCommit();
  }
  if (g('p-glown')) g('p-glown').onchange = (e) => {
    const v = Math.max(0, Math.min(12, parseInt(e.target.value, 10) || 0));
    set((o) => { o.glow = v; }, true);
  };
  if (g('p-dashgap')) g('p-dashgap').onchange = (e) => set((o) => {
    o.dashGap = Math.max(1, parseInt(e.target.value, 10) || 4);
    o.dashLen = Math.max(2, Math.round(o.dashGap * 1.5));
  }, true);
  if (g('d-shape-text')) {
    g('d-shape-text').oninput = (e) => set((o) => { o.text = e.target.value; });
    g('d-shape-text').onchange = () => dCommit();
  }
  if (g('p-tcolor')) { g('p-tcolor').oninput = (e) => set((o) => { o.textColor = e.target.value; }); g('p-tcolor').onchange = () => dCommit(); }
  if (g('p-as')) g('p-as').onchange = (e) => set((o) => { o.arrowStart = e.target.value; }, true);
  $$d('[data-ai]').forEach((b) => {
    b.onclick = () => {
      if (b.getAttribute('data-ai') === 'custom') dCustomEditDialog();
      else dRestyleMenu(b);
    };
  });

  $$d('[data-aap]').forEach((b) => {
    b.onclick = () => {
      const p = D_TEXT_PRESETS.find((x) => x.id === b.getAttribute('data-aap'));
      if (!p) return;
      set((o) => {
        o.size = p.size; o.bold = p.bold;
        if (o.type === 'text') o.stroke = p.color; else o.textColor = p.color;
      }, true);
      dRefreshProps();
    };
  });
  $$d('[data-sch]').forEach((b) => {
    b.onclick = () => {
      const x = D_SCHEMES.find((y) => y.id === b.getAttribute('data-sch'));
      if (!x) return;
      set((o) => {
        o.fill = x.fill; o.stroke = x.stroke;
        if (o.type === 'icon' && (DrawAssets.byId(o.asset) || {}).file) o.tint = 1;
      }, true);
      dRefreshProps();
    };
  });
  $$d('[data-ovl]').forEach((b) => {
    b.onclick = () => {
      const c = b.getAttribute('data-ovl');
      set((o) => {
        o.fill = c; o.stroke = dDarken(c, 0.62);
        if (o.type === 'icon' && (DrawAssets.byId(o.asset) || {}).file) o.tint = 1;
      }, true);
      dRefreshProps();
    };
  });
  $$d('[data-see]').forEach((b) => {
    b.onclick = () => {
      set((o) => { o.fill = '#ffffff'; o.stroke = '#2b3245'; delete o.tint; }, true);
      dRefreshProps();
    };
  });

  $$d('#d-props .d-sw[data-target]').forEach((box) => {
    const target = box.getAttribute('data-target');
    $$d('button', box).forEach((b) => {
      b.onclick = () => set((o) => {
        if (target === 'fill') o.fill = b.dataset.c; else o.stroke = b.dataset.c;
      }, true);
    });
  });
  $$d('#d-props [data-align]').forEach((b) => {
    b.onclick = () => set((o) => { o.align = b.getAttribute('data-align'); }, true);
  });
  if (g('p-stroke')) { g('p-stroke').oninput = (e) => set((o) => { o.stroke = e.target.value; }); g('p-stroke').onchange = () => dCommit(); }
  if (g('p-sw')) { g('p-sw').oninput = (e) => set((o) => { o.width = parseFloat(e.target.value); }); g('p-sw').onchange = () => dCommit(); }
  if (g('p-op')) { g('p-op').oninput = (e) => set((o) => { o.opacity = parseInt(e.target.value, 10) / 100; }); g('p-op').onchange = () => dCommit(); }
  if (g('p-rot')) g('p-rot').onchange = (e) => set((o) => { o.rotate = parseInt(e.target.value, 10) || 0; }, true);
  if (g('p-dash')) g('p-dash').onchange = (e) => set((o) => { o.dash = e.target.checked; }, true);
  if (g('p-curve')) g('p-curve').onchange = (e) => set((o) => { o.curve = e.target.value; }, true);
  if (g('p-ae')) g('p-ae').onchange = (e) => set((o) => { o.arrowEnd = e.target.value; }, true);
  if (g('p-sem')) g('p-sem').onchange = (e) => set((o) => { o.semantics = e.target.value; }, true);
  /* 表格：单元格级编辑。cells 是稀疏对象，写当前格的键即可 */
  const cellSet = (fn, commit) => set((o) => {
    const sel = o.cellSel || [0, 0];
    const k = sel[0] + ',' + sel[1];
    if (!o.cells) o.cells = {};
    if (!o.cells[k]) o.cells[k] = {};
    fn(o.cells[k], o);
  }, commit);
  if (g('t-cell-text')) {
    g('t-cell-text').oninput = (e) => cellSet((c2) => { c2.text = e.target.value; });
    g('t-cell-text').onchange = () => dCommit();
  }
  if (g('t-cell-fill')) { g('t-cell-fill').oninput = (e) => cellSet((c2) => { c2.fill = e.target.value; }); g('t-cell-fill').onchange = () => dCommit(); }
  if (g('t-cell-color')) { g('t-cell-color').oninput = (e) => cellSet((c2) => { c2.color = e.target.value; }); g('t-cell-color').onchange = () => dCommit(); }
  $$d('[data-tcell]').forEach((b) => {
    b.onclick = () => { const k = b.getAttribute('data-tcell'); cellSet((c2) => { c2[k] = !c2[k]; }, true); dRefreshProps(); };
  });
  $$d('[data-talign]').forEach((b) => {
    b.onclick = () => { cellSet((c2) => { c2.align = b.getAttribute('data-talign'); }, true); dRefreshProps(); };
  });
  $$d('[data-tact]').forEach((b) => { b.onclick = () => dTableAction(b.getAttribute('data-tact')); });
  if (g('p-tcsv')) g('p-tcsv').onclick = () => dTableCsv();
  if (g('p-trows')) g('p-trows').onchange = (e) => set((o) => { o.rows = Math.max(1, parseInt(e.target.value, 10) || 1); }, true);
  if (g('p-tcols')) g('p-tcols').onchange = (e) => set((o) => { o.cols = Math.max(1, parseInt(e.target.value, 10) || 1); }, true);
  if (g('t-border')) { g('t-border').oninput = (e) => set((o) => { o.border = e.target.value; }); g('t-border').onchange = () => dCommit(); }
  if (g('t-bw')) g('t-bw').onchange = (e) => set((o) => { o.borderWidth = Math.max(0, parseFloat(e.target.value) || 0); }, true);
  if (g('t-bdash')) g('t-bdash').onchange = (e) => set((o) => { o.borderDash = Math.max(0, parseInt(e.target.value, 10) || 0); }, true);
  if (g('t-fs')) g('t-fs').onchange = (e) => set((o) => { o.fontSize = Math.max(6, parseInt(e.target.value, 10) || 13); }, true);
  if (g('t-head')) g('t-head').onchange = (e) => set((o) => { o.headerRow = e.target.checked; }, true);
  if (g('t-headfill')) { g('t-headfill').oninput = (e) => set((o) => { o.headFill = e.target.value; }); g('t-headfill').onchange = () => dCommit(); }

  if (g('p-ctype')) g('p-ctype').onchange = (e) => set((o) => { o.chart = e.target.value; }, true);
  if (g('p-ctitle')) { g('p-ctitle').oninput = (e) => set((o) => { o.title = e.target.value; }); g('p-ctitle').onchange = () => dCommit(); }
  if (g('p-ps')) { g('p-ps').oninput = (e) => set((o) => { o.pointSize = parseFloat(e.target.value); }); g('p-ps').onchange = () => dCommit(); }
  if (g('p-lw')) { g('p-lw').oninput = (e) => set((o) => { o.lineWidth = parseFloat(e.target.value); }); g('p-lw').onchange = () => dCommit(); }
  if (g('p-dg')) { g('p-dg').oninput = (e) => set((o) => { o.digits = parseInt(e.target.value, 10) || 0; }); g('p-dg').onchange = () => dCommit(); }

  $$d('[data-toggle]').forEach((btn) => {
    btn.onclick = () => { const k = btn.getAttribute('data-toggle'); set((o) => { o[k] = !o[k]; }, true); };
  });
  $$d('#d-props [data-act]').forEach((btn) => {
    btn.onclick = () => dObjAction(btn.getAttribute('data-act'));
  });
}

function dShift(o, dx, dy) {
  if (o.type === 'arrow') return;
  if (o.type === 'line') { o.x1 += dx; o.y1 += dy; o.x2 += dx; o.y2 += dy; return; }
  if (o.type === 'path') { o.points = o.points.map((p) => [p[0] + dx, p[1] + dy]); return; }
  o.x = (o.x || 0) + dx; o.y = (o.y || 0) + dy;
}

function dObjAction(act) {
  const objs = dSelObjs();
  if (!objs.length) return;
  const o = objs[0];
  if (act === 'del') {
    const ids = objs.map((x) => x.id);
    DrawState.scene.objects = DrawState.scene.objects.filter((it) => ids.indexOf(it.id) < 0);
    DrawState.scene.objects = DrawState.scene.objects.filter((it) =>
      !(it.type === 'arrow' && (ids.indexOf(it.from) >= 0 || ids.indexOf(it.to) >= 0)));
    DrawState.sel = [];
    dCommit();
  } else if (act === 'dup') {
    dDuplicate(objs);
  } else if (act === 'up') { o.z = dNextZ(); dCommit(); }
  else if (act === 'down') { o.z = Math.min(...DrawState.scene.objects.map((x) => x.z || 0)) - 1; dCommit(); }
  else if (act === 'lock') { objs.forEach((x) => { x.locked = !x.locked; }); dCommit(); }
}

/* ============================== AI 对话面板 ============================== */

/* 为什么是「增量」而不是让模型画一整张图
 * ------------------------------------
 * ① 整张图生成错一个坐标就全废，改一处要重来；增量可以逐条核对、逐条撤销。
 * ② 用户常在已有草图上改（「把第三步换成透析」），全量重画会丢掉他的手工调整。
 * ③ 增量是结构化数据，落到场景里仍是矢量对象，还能继续手调。
 */
const VALID_PATCH = ['fill', 'stroke', 'text', 'x', 'y', 'w', 'h', 'size', 'opacity', 'rotate',
  'color', 'textColor', 'semantics', 'width', 'dash', 'shape', 'anchor'];
const VALID_SHAPE = ['rect', 'round', 'ellipse', 'circle', 'diamond', 'triangle', 'hexagon',
  'parallelogram', 'trapezoid', 'cylinder', 'star', 'fatArrow'];

function dClampNum(v, lo, hi, dft) {
  const n = Number(v);
  if (!Number.isFinite(n)) return dft;
  return Math.max(lo, Math.min(hi, n));
}

/* 把模型给的 ops 落到场景里。返回 {added, updated, deleted}，失败项静默跳过——
 * 一条坏 op 不该让整批改动作废，用户还能看到其余部分。 */
function dApplyOps(ops, scene = DrawState.scene) {
  const c = scene.canvas;
  const tmp = Object.create(null);
  const color = (value, fallback) => /^(#[0-9a-f]{6}|none)$/i.test(value) ? value : fallback;
  const objects = scene.objects;
  let base = objects.reduce((z, obj) => Math.max(z, obj.z || 0), 0) + 1;
  const stat = { added: 0, updated: 0, deleted: 0 };
  (ops || []).forEach((op) => {
    if (!op || typeof op !== 'object') return;
    if (op.op === 'add') {
      if (op.type === 'arrow') {
        const from = tmp[op.from] || op.from;
        const to = tmp[op.to] || op.to;
        /* 必须两边都能在场景里找到：模型偶尔会引用不存在的 id，
         * 直接落进去会得到一条永远画不出来的箭头（from 为空时 arrowMarkup 返回空串）。 */
        const has = (id) => objects.some((x) => x.id === id && x.type !== 'arrow');
        if (!from || !to || !has(from) || !has(to)) return;
        objects.push({ id: DrawCore.uid(), type: 'arrow', from, to,
          semantics: ['stimulate', 'inhibit', 'indirect', 'translocate'].indexOf(op.semantics) >= 0
            ? op.semantics : 'stimulate',
          width: 1.6, text: String(op.text || '').slice(0, 20), z: base++ });
        stat.added += 1;
        return;
      }
      const id = DrawCore.uid();
      if (op.type === 'icon') {
        const asset = DrawAssets.byId(op.asset);
        if (!asset) return;
        const size = dClampNum(op.w || op.h, 16, Math.min(c.w, c.h), 90);
        objects.push({id, type: 'icon', asset: asset.style ? asset.id : 'aig_schematic_' + asset.id,
          x: dClampNum(op.x, 0, c.w - size, 0), y: dClampNum(op.y, 0, c.h - size, 0),
          w: size, h: size, z: base++});
      } else if (op.type === 'text') {
        objects.push({ id, type: 'text',
          x: dClampNum(op.x, 0, c.w, 60), y: dClampNum(op.y, 0, c.h, 60),
          text: String(op.text || '').slice(0, 200), size: dClampNum(op.size, 8, 48, 14),
          anchor: ['start', 'middle', 'end'].indexOf(op.anchor) >= 0 ? op.anchor : 'middle',
          stroke: color(op.color || op.stroke, '#1c2230'), z: base++ });
      } else if (op.type === 'shape') {
        const w = dClampNum(op.w, 40, Math.max(60, c.w * 0.7), 180);
        const h = dClampNum(op.h, 30, Math.max(40, c.h * 0.6), 80);
        objects.push({ id, type: 'shape',
          shape: VALID_SHAPE.indexOf(op.shape) >= 0 ? op.shape : 'round',
          radius: 10,
          x: dClampNum(op.x, 0, c.w - w, 60), y: dClampNum(op.y, 0, c.h - h, 60),
          w, h, text: String(op.text || '').slice(0, 60),
          fill: color(op.fill, '#FFFFFF'), stroke: color(op.stroke, '#2b3245'), width: 1.5,
          size: dClampNum(op.size, 8, 40, 14), z: base++ });
      } else return;
      if (op.tmp) tmp[op.tmp] = id;
      stat.added += 1;
      return;
    }
    if (op.op === 'update') {
      const o = objects.find(x => x.id === op.id);
      if (!o || !op.patch || o.locked) return;
      const ranges = { x: [0, c.w], y: [0, c.h], w: [1, c.w], h: [1, c.h],
        size: [6, 120], opacity: [0, 1], rotate: [-360, 360], width: [.2, 32] };
      const before = JSON.stringify(o);
      for (const key of VALID_PATCH) {
        const v = op.patch[key];
        if (v == null) continue;
        if (ranges[key]) o[key] = dClampNum(v, ...ranges[key], o[key]);
        if (['fill', 'stroke', 'textColor', 'color'].includes(key)) {
          const field = key === 'color' ? 'stroke' : key;
          o[field] = color(v, o[field]);
        }
        if (key === 'text') o.text = String(v).slice(0, 400);
        if (key === 'shape' && VALID_SHAPE.includes(v)) o.shape = v;
        if (key === 'dash') o.dash = !!v;
        if (key === 'anchor' && ['start', 'middle', 'end'].includes(v)) o.anchor = v;
        if (key === 'semantics' && ['stimulate', 'inhibit', 'indirect', 'translocate'].includes(v)) o.semantics = v;
      }
      if (JSON.stringify(o) !== before) stat.updated++;
      return;
    }
    if (op.op === 'delete') {
      const index = objects.findIndex(x => x.id === op.id && !x.locked);
      if (index < 0) return;
      objects.splice(index, 1);
      for (let i = objects.length - 1; i >= 0; i--) {
        const x = objects[i];
        if (x.type === 'arrow' && (x.from === op.id || x.to === op.id)) objects.splice(i, 1);
      }
      stat.deleted++;
    }
  });
  if (scene === DrawState.scene) {
    DrawState.sel = DrawState.sel.filter(id => objects.some(x => x.id === id));
    dCommit();
  }
  return stat;
}

/* 图片只在点击生成时随本条提示发给模型。 */
function dReferenceControls() {
  const zh = DLang === 'zh';
  return '<input type="file" accept="image/png,image/jpeg,image/webp" hidden data-file>' +
    '<button type="button" class="fl-ref-btn" data-attach data-jstip="' + (zh ? '可直接粘贴截图，或拖放 PNG、JPG、WebP' : 'Paste or drop a screenshot') + '">' +
    ic('scan', 17) + (zh ? '添加参考图' : 'Screenshot') + '</button>' +
    '<button type="button" class="fl-ref-btn" data-clear hidden><img alt="">' +
    (zh ? '移除截图' : 'Remove') + ' ×</button>';
}

function dBindReference(host, state) {
  const input = host.querySelector('[data-file]');
  const add = host.querySelector('[data-attach]');
  const clear = host.querySelector('[data-clear]');
  const send = host.querySelector('[data-send]');
  const render = () => {
    add.hidden = !!state.screenshot;
    clear.hidden = !state.screenshot;
    const thumb = clear.querySelector('img');
    if (state.screenshot) thumb.src = state.screenshot;
    else thumb.removeAttribute('src');
  };
  const attach = async file => {
    if (!file || state.busy || send.disabled) return;
    if (!/^image\/(png|jpeg|webp)$/.test(file.type) || file.size > 16 * 1024 * 1024) {
      toast('请选择 16 MB 以内的 PNG、JPEG 或 WebP 截图', true);
      return;
    }
    send.disabled = true;
    try {
      const image = await createImageBitmap(file);
      const scale = Math.min(1, 1792 / Math.max(image.width, image.height));
      const canvas = document.createElement('canvas');
      canvas.width = Math.max(1, Math.round(image.width * scale));
      canvas.height = Math.max(1, Math.round(image.height * scale));
      const ctx = canvas.getContext('2d');
      ctx.fillStyle = '#fff';
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.drawImage(image, 0, 0, canvas.width, canvas.height);
      image.close();
      const png = canvas.toDataURL('image/png');
      state.screenshot = png.length < 4100000 ? png : canvas.toDataURL('image/jpeg', .83);
      render();
      host.querySelector('textarea').focus();
    } catch (e) {
      toast('截图读取失败，请换一张图片', true);
    } finally {
      send.disabled = false;
    }
  };
  add.onclick = () => input.click();
  input.onchange = () => { attach(input.files[0]); input.value = ''; };
  clear.onclick = () => { state.screenshot = ''; render(); };
  host.onpaste = ev => {
    const file = ev.clipboardData.files[0];
    if (file) { ev.preventDefault(); ev.stopPropagation(); attach(file); }
  };
  host.ondragover = ev => ev.preventDefault();
  host.ondrop = ev => { ev.preventDefault(); ev.stopPropagation(); attach(ev.dataTransfer.files[0]); };
  render();
  return render;
}

function dAiPanelToggle() {
  const old = $d('#d-aipanel');
  if (old) { old.remove(); return; }
  const zh = DLang === 'zh';
  const ai = DrawState.ai;
  const panel = document.createElement('div');
  panel.id = 'd-aipanel';
  panel.className = 'd-aipanel';
  panel.innerHTML =
    '<div class="d-aip-head"><b>' + ic('studio', 16) + (zh ? 'AI 插图' : 'AI figure') + '</b>' +
    '<button class="d-aip-engine" id="aip-engine" data-jstip="模型设置">…</button>' +
    '<button class="d-dlg-x" id="aip-x" aria-label="关闭">×</button></div>' +
    '<div class="d-aip-msgs" id="aip-msgs" aria-live="polite"></div>' +
    '<div class="d-aip-chips">' + (zh ? ['画临床研究流程', '把选中对象改成蓝色', '按截图重绘，保留原有标签'] :
      ['Clinical workflow', 'Make selection blue', 'Redraw the screenshot']).map(q =>
      '<button data-q="' + dEsc(q) + '">' + dEsc(q) + '</button>').join('') + '</div>' +
    '<div class="d-aip-input"><textarea id="aip-in" rows="3" aria-label="绘图提示词" placeholder="' +
      (zh ? '描述所需插图或修改，可粘贴截图…' : 'Describe or paste a reference…') + '"></textarea>' +
    '<div class="fl-send">' + dReferenceControls() + '<button class="btn primary" id="aip-send" data-send>' +
      (zh ? '生成预览' : 'Generate') + '</button></div></div>';
  const dock = $d('#d-aihost');
  if (dock && !$d('#d-body').classList.contains('no-l')) dock.appendChild(panel);
  else {
    panel.classList.add('float');
    $d('.dapp-mid').appendChild(panel);
  }
  ai.renderRef = dBindReference(panel, ai);
  const input = $d('#aip-in');
  input.value = ai.draft || '';
  input.oninput = () => { ai.draft = input.value; };
  $d('#aip-x').onclick = () => panel.remove();
  $d('#aip-engine').onclick = () => {
    if (typeof chatShowConfig === 'function') chatShowConfig();
  };
  $$d('[data-q]', panel).forEach(b => {
    b.onclick = () => { ai.draft = input.value = b.dataset.q; input.focus(); };
  });
  $d('#aip-send').onclick = dAiSend;
  input.onkeydown = e => {
    if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); dAiSend(); }
  };
  dAiRender();
  input.focus();
  fetch('/api/draw/chat/status').then(r => r.json()).then(status => {
    const el = panel.querySelector('#aip-engine');
    el.textContent = status.configured ? status.model_label : (zh ? '配置模型' : 'Configure');
    el.title = el.textContent;
    if (ai.screenshot && status.screenshot_enabled === false) {
      el.textContent = zh ? '配置视觉模型' : 'Vision settings';
    }
  }).catch(() => { panel.querySelector('#aip-engine').textContent = '模型设置'; });
}

function dAiRender() {
  const box = $d('#aip-msgs');
  if (!box) return;
  const ai = DrawState.ai;
  const zh = DLang === 'zh';
  $d('#aip-send').disabled = !!ai.busy;
  box.innerHTML = ai.msgs.map((m, i) => {
    if (m.role === 'user') return '<div class="d-aip-u">' + (m.image ? ic('scan', 15) : '') + dEsc(m.text) + '</div>';
    return '<div class="d-aip-a">' + dEsc(m.text) +
      (m.preview ? '<img class="fl-ai-preview" alt="预览" src="' + m.preview + '">' : '') +
      (m.ops?.length ? '<div class="d-aip-ops">' +
        (m.applied ? '<span class="ok">✓ ' + (zh ? '已应用' : 'Applied') + '</span>' :
          '<button data-apply="' + i + '">' + (zh ? '应用到画布' : 'Apply to canvas') + '</button>') + '</div>' : '') +
      (m.err ? '<div class="d-aip-err">' + dEsc(m.err) + '</div>' : '') + '</div>';
  }).join('') || '<div class="d-aip-empty">' + (zh ? '描述要生成的图，或选中图元后说明修改。截图需使用已配置的个人或本地视觉模型。' :
    'Describe a figure or edit the selection. Screenshots need a personal or local vision model.') + '</div>';
  if (ai.busy) box.insertAdjacentHTML('beforeend', '<div class="d-aip-a d-aip-wait">生成预览中…</div>');
  $$d('[data-apply]', box).forEach(button => {
    button.onclick = () => {
      const m = ai.msgs[Number(button.dataset.apply)];
      if (m.applied) return;
      if (m.source !== JSON.stringify(DrawState.scene)) {
        toast('画布已变更，请按最新画布重新生成预览', true);
        return;
      }
      dApplyOps(m.ops);
      m.applied = true;
      delete m.source;
      dAiRender();
    };
  });
  box.scrollTop = box.scrollHeight;
}

async function dAiSend() {
  const ai = DrawState.ai;
  const input = $d('#aip-in');
  if (!input || ai.busy || $d('#aip-send').disabled) return;
  const text = input.value.trim() || (ai.screenshot ? '按截图重绘为可编辑矢量示意图' : '');
  if (!text) { input.focus(); return; }
  const screenshot = ai.screenshot || '';
  const scene = DrawState.scene;
  const source = JSON.stringify(scene);
  const selection = DrawState.sel.slice();
  ai.msgs.push({ role: 'user', text, image: !!screenshot });
  ai.busy = true;
  ai.draft = input.value = '';
  dAiRender();
  try {
    const messages = ai.msgs.filter(m => !m.err).slice(-6).map(m => ({ role: m.role, content: m.text }));
    const objects = scene.objects.map(({src, svg, rows, ...fields}) => fields);
    const response = await fetch('/api/draw/chat', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ messages, scene: { canvas: scene.canvas, objects }, selection, screenshot }),
    });
    const data = await response.json();
    if (!data.ok) {
      if (data.purchase && typeof window.openPurchase === 'function') window.openPurchase(data.error || '');
      throw new Error([data.error || data.detail || '生成失败', data.hint].filter(Boolean).join(' · '));
    }
    const ops = data.ops || [];
    const draft = JSON.parse(source);
    const changes = dApplyOps(ops, draft);
    const message = { role: 'assistant', text: data.reply || '请核对文字、数据和连接方向。' };
    if (changes.added + changes.updated + changes.deleted) {
      for (const previous of ai.msgs) {
        if (previous.source) { delete previous.ops; delete previous.source; delete previous.preview; }
      }
      Object.assign(message, { ops, source, preview: DrawCore.thumbSvg(draft) });
      ai.screenshot = '';
      ai.renderRef();
    }
    ai.msgs.push(message);
  } catch (err) {
    ai.msgs.push({ role: 'assistant', text: '生成失败', err: err.message });
    if (!ai.draft) ai.draft = text;
  } finally {
    ai.busy = false;
    if (ai === DrawState.ai && $d('#aip-in')) {
      $d('#aip-in').value = ai.draft;
      dAiRender();
    }
  }
}

/* ============================== 视图：标尺 / 网格 / 视图菜单 ============================== */

/* 标尺：16px 的细条贴在画布上下左右边缘，刻度按缩放选「整数级」步长，
 * 免得 100% 时满屏 1px 线、10% 时一个数字都没有。 */
function dRulers() {
  const stage = $d('#d-stage'), svg = $d('#d-svg');
  const t = $d('#d-ruler-t'), l = $d('#d-ruler-l');
  if (!stage || !svg || !t || !l) return;
  if (!DrawState.rulerOn) { t.hidden = true; l.hidden = true; return; }
  const sr = stage.getBoundingClientRect();
  const r = svg.getBoundingClientRect();
  if (!r.width || !r.height) { t.hidden = true; l.hidden = true; return; }

  t.hidden = false; l.hidden = false;
  const c = DrawState.scene.canvas;
  const k = r.width / c.w;
  /* 绝对定位在滚动容器里：要补上 scroll 偏移，否则滚一下刻度就错位 */
  const left = r.left - sr.left + stage.scrollLeft;
  const top = r.top - sr.top + stage.scrollTop;
  t.style.left = Math.max(0, left) + 'px';
  t.style.top = Math.max(0, top - 17) + 'px';
  t.style.width = r.width + 'px';
  l.style.left = Math.max(0, left - 17) + 'px';
  l.style.top = Math.max(0, top) + 'px';
  l.style.height = r.height + 'px';

  const step = [5, 10, 20, 25, 50, 100, 200, 250, 500, 1000].find((v) => v * k >= 46) || 1000;
  let ht = '';
  for (let v = 0; v <= c.w - 1; v += step) ht += '<span style="left:' + (v * k) + 'px">' + v + '</span>';
  t.innerHTML = ht;
  let hl = '';
  for (let v = 0; v <= c.h - 1; v += step) hl += '<span style="top:' + (v * k) + 'px">' + v + '</span>';
  l.innerHTML = hl;
}

/* 画布底部那个「⋯」：视图相关开关全收在这里，和 BioRender 一致。
 * 放右栏也能放，但右栏已经堆了缩放/图层，越加越乱。 */
function dViewMenu(anchor) {
  const on = (b) => (b ? ' ✓' : '');
  const pop = dPop(anchor,
    '<button data-vm="gray">◐ ' + (DLang === 'zh' ? '黑白视图' : 'View in grayscale') +
      (DrawState.grayView ? ' ✓' : '') + '<i>Alt+G</i></button>' +
    '<button data-vm="preview">▣ ' + T('preview') + '</button>' +
    '<div class="d-ctx-sep"></div>' +
    '<button data-vm="zin">＋ ' + (DLang === 'zh' ? '放大' : 'Zoom in') + '</button>' +
    '<button data-vm="zout">－ ' + (DLang === 'zh' ? '缩小' : 'Zoom out') + '</button>' +
    '<button data-vm="zreset">⤢ ' + (DLang === 'zh' ? '重置缩放' : 'Reset zoom') + '</button>' +
    '<button data-vm="keys">⌨ ' + (DLang === 'zh' ? '快捷键' : 'Keyboard shortcuts') + '</button>' +
    '<div class="d-ctx-sep"></div>' +
    '<button data-vm="ruler">📏 ' + (DLang === 'zh' ? '显示标尺' : 'Show rulers') + (DrawState.rulerOn ? ' ✓' : '') + '</button>' +
    '<button data-vm="grid">▦ ' + (DLang === 'zh' ? '网格线' : 'Grid lines') + (DrawState.gridOn ? ' ✓' : '') + '</button>' +
    '<button data-vm="guide">╱ ' + (DLang === 'zh' ? '显示参考线' : 'Show guides') + (DrawState.guideOn === false ? '' : ' ✓') + '</button>' +
    '<button data-vm="snap">⊹ ' + (DLang === 'zh' ? '禁用对齐' : 'Disable alignment') + (DrawState.snapOn ? '' : ' ✓') + '</button>');
  pop.classList.add('d-vmenu');
  pop.addEventListener('click', (ev) => {
    const b = ev.target.closest('button');
    if (!b) return;
    const v = b.getAttribute('data-vm');
    pop.remove();
    if (v === 'gray') { dGrayView(!DrawState.grayView); }
    else if (v === 'preview') dPreview();
    else if (v === 'zin') dZoom(DrawState.zoom * 1.15);
    else if (v === 'zout') dZoom(DrawState.zoom / 1.15);
    else if (v === 'zreset') dZoom(null);
    else if (v === 'keys') dShortcuts();
    else if (v === 'ruler') { DrawState.rulerOn = !DrawState.rulerOn; dRulers(); dUpdateStatus(); }
    else if (v === 'grid') { DrawState.gridOn = !DrawState.gridOn; dStageBg(); dUpdateStatus(); }
    else if (v === 'guide') {
      DrawState.guideOn = DrawState.guideOn === false;
      if (!DrawState.guideOn) dClearGuides();
      dUpdateStatus();
    } else if (v === 'snap') {
      DrawState.snapOn = !DrawState.snapOn;
      const tg = $d('#d-snap');
      if (tg) tg.classList.toggle('on', DrawState.snapOn);
    }
  });
}

/* 黑白预览：只影响屏幕，不影响导出。审稿人常问「黑白打印能分清吗」，
 * 点一下就知道，不用真去导图。 */
function dGrayView(on) {
  DrawState.grayView = !!on;
  const svg = $d('#d-svg');
  if (svg) svg.style.filter = DrawState.grayView ? 'grayscale(1)' : '';
  toast(DLang === 'zh'
    ? (DrawState.grayView ? '黑白预览已开（不影响导出）' : '已恢复正常视图')
    : (DrawState.grayView ? 'Grayscale preview on' : 'Normal view'), false, 1200);
}

/* ============================== 画布尺寸内联条 ============================== */


function dCanvasBar() {
  const bar = $d('#d-cvbar');
  if (!bar) return;
  if (!bar.hidden) { bar.hidden = true; return; }
  bar.hidden = false;
  const c = DrawState.scene.canvas;
  const unit = DrawState.cvUnit || 'in';
  const k = D_UNITS[unit];
  $d('#cb-unit').value = unit;
  $d('#cb-w').value = Math.round((c.w / k) * 100) / 100;
  $d('#cb-h').value = Math.round((c.h / k) * 100) / 100;
  const dot = $d('#cb-bgdot');
  if (dot) dot.style.background = (c.bg && c.bg !== 'transparent') ? c.bg : 'transparent';

  const q = (id) => $d('#' + id);
  q('cb-unit').onchange = () => {
    DrawState.cvUnit = q('cb-unit').value;
    const k2 = D_UNITS[DrawState.cvUnit];
    q('cb-w').value = Math.round((c.w / k2) * 100) / 100;
    q('cb-h').value = Math.round((c.h / k2) * 100) / 100;
  };
  q('cb-preset').onchange = () => {
    const v = q('cb-preset').value;
    if (v === 'custom') return;
    const p = v.split(':').map(Number);
    const w = c.w;
    const h = Math.round(w * p[1] / p[0]);
    const k2 = D_UNITS[q('cb-unit').value];
    q('cb-h').value = Math.round((h / k2) * 100) / 100;
  };
  q('cb-bg').onclick = (e) => dPickColor(e.currentTarget,
    c.bg === 'transparent' || !c.bg ? 'none' : c.bg,
    (val) => {
      c.bg = (val === 'none' ? 'transparent' : val);
      dStageBg(); dUpdateStatus();
      if (dot) dot.style.background = (val === 'none' ? 'transparent' : val);
    }, { allowNone: true });
  q('cb-apply').onclick = () => {
    const k2 = D_UNITS[q('cb-unit').value];
    c.w = Math.max(20, Math.round((parseFloat(q('cb-w').value) || 0) * k2));
    c.h = Math.max(20, Math.round((parseFloat(q('cb-h').value) || 0) * k2));
    bar.hidden = true;
    const svg = $d('#d-svg');
    if (svg) { svg.setAttribute('viewBox', '0 0 ' + c.w + ' ' + c.h); dZoom(null); }
    const cw = $d('#d-cw'), ch = $d('#d-ch');
    if (cw) cw.value = c.w;
    if (ch) ch.value = c.h;
    dCommit();
    dRulers();
  };
  q('cb-cancel').onclick = () => { bar.hidden = true; };
}

/* ============================== 拾色器 ============================== */

function dHexToRgb(hex) {
  let h = String(hex || '#000000').replace('#', '').trim();
  if (h.length === 3) h = h.split('').map((c2) => c2 + c2).join('');
  const n = parseInt(h.slice(0, 6), 16);
  if (isNaN(n)) return [0, 0, 0];
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

function dRgbToHex(r, g, b) {
  const f = (v) => Math.max(0, Math.min(255, Math.round(v))).toString(16).padStart(2, '0');
  return ('#' + f(r) + f(g) + f(b)).toUpperCase();
}

function dRgbToHsv(r, g, b) {
  r /= 255; g /= 255; b /= 255;
  const mx = Math.max(r, g, b), mn = Math.min(r, g, b);
  const d = mx - mn;
  let hh = 0;
  if (d) {
    if (mx === r) hh = ((g - b) / d) % 6;
    else if (mx === g) hh = (b - r) / d + 2;
    else hh = (r - g) / d + 4;
    hh *= 60;
    if (hh < 0) hh += 360;
  }
  return [hh, mx ? d / mx : 0, mx];
}

function dHsvToRgb(hh, s, v) {
  const c2 = v * s;
  const x = c2 * (1 - Math.abs(((hh / 60) % 2) - 1));
  const m = v - c2;
  let rgb;
  if (hh < 60) rgb = [c2, x, 0];
  else if (hh < 120) rgb = [x, c2, 0];
  else if (hh < 180) rgb = [0, c2, x];
  else if (hh < 240) rgb = [0, x, c2];
  else if (hh < 300) rgb = [x, 0, c2];
  else rgb = [c2, 0, x];
  return rgb.map((q) => (q + m) * 255);
}

/* 自绘拾色器：原生 input[type=color] 在三个地方不够用——
 * ① 没有「透明」这个选项（画布背景要它）；② 取色面板在部分浏览器里只有系统色板；
 * ③ 我们要给「科研常用色」一排快捷块。所以只在需要这些的地方用它。 */
function dPickColor(anchor, current, onPick, opts) {
  const o = opts || {};
  $$d('.d-pk').forEach((x) => x.remove());
  let hex = (current && current !== 'none' && current !== 'transparent') ? current : '#FFFFFF';
  let [hh, ss, vv] = dRgbToHsv.apply(null, dHexToRgb(hex));

  const pop = document.createElement('div');
  pop.className = 'd-pop d-pk';
  pop.innerHTML =
    '<div class="d-pk-head">✎ ' + (DLang === 'zh' ? '拾色器' : 'Color picker') + '</div>' +
    '<div class="d-pk-sv" id="pk-sv"><i id="pk-dot"></i></div>' +
    '<div class="d-pk-hue" id="pk-hue"><i id="pk-hdot"></i></div>' +
    '<div class="d-pk-row">' +
      '<button class="d-pk-none' + (o.allowNone ? '' : ' off') + '" id="pk-none">' +
      (DLang === 'zh' ? '透明' : 'TRANSPARENT') + '</button>' +
      '<label>Hex<input id="pk-hex" maxlength="7" value="' + hex + '"></label>' +
    '</div>' +
    '<div class="d-pk-row d-pk-rgb">' +
      '<label>R<input id="pk-r" maxlength="3"></label>' +
      '<label>G<input id="pk-g" maxlength="3"></label>' +
      '<label>B<input id="pk-b" maxlength="3"></label>' +
    '</div>' +
    '<div class="d-pk-sw" id="pk-sw">' + D_PALETTE.map((c2) =>
      '<button data-sw="' + c2 + '" style="background:' + c2 + '"></button>').join('') + '</div>';
  document.body.appendChild(pop);
  const q = (id) => $d('#' + id, pop);

  const paint = () => {
    const svEl = q('pk-sv');
    svEl.style.background =
      'linear-gradient(to top, #000, rgba(0,0,0,0)), linear-gradient(to right, #fff, hsl(' + hh + ',100%,50%))';
    q('pk-hdot').style.left = (hh / 360 * 100) + '%';
    q('pk-dot').style.left = (ss * 100) + '%';
    q('pk-dot').style.top = ((1 - vv) * 100) + '%';
    const rgb = dHsvToRgb(hh, ss, vv);
    hex = dRgbToHex(rgb[0], rgb[1], rgb[2]);
    q('pk-hex').value = hex;
    q('pk-r').value = Math.round(rgb[0]);
    q('pk-g').value = Math.round(rgb[1]);
    q('pk-b').value = Math.round(rgb[2]);
  };
  const apply = (v) => { onPick(v); };
  paint();

  /* SV 方块与色相条：按下即取，拖动持续取（pointer capture 保证移出也不断） */
  const track = (el, fn) => {
    let dragging = false;
    const upd = (ev) => {
      const r = el.getBoundingClientRect();
      if (!r.width) return;
      fn(Math.max(0, Math.min(1, (ev.clientX - r.left) / r.width)),
         Math.max(0, Math.min(1, (ev.clientY - r.top) / r.height)));
    };
    el.addEventListener('pointerdown', (ev) => {
      dragging = true;
      try { el.setPointerCapture(ev.pointerId); } catch (e2) { /* 忽略 */ }
      upd(ev); paint(); ev.preventDefault();
    });
    el.addEventListener('pointermove', (ev) => { if (dragging) { upd(ev); paint(); } });
    el.addEventListener('pointerup', () => { dragging = false; apply(hex); });
  };
  track(q('pk-sv'), (x, y) => { ss = x; vv = 1 - y; });
  track(q('pk-hue'), (x) => { hh = x * 360; });

  q('pk-hex').oninput = (e) => {
    const v = e.target.value.trim();
    if (/^#[0-9a-fA-F]{6}$/.test(v)) { [hh, ss, vv] = dRgbToHsv.apply(null, dHexToRgb(v)); paint(); apply(v); }
  };
  ['r', 'g', 'b'].forEach((ch) => {
    q('pk-' + ch).onchange = () => {
      const rgb = [parseInt(q('pk-r').value, 10) || 0, parseInt(q('pk-g').value, 10) || 0,
        parseInt(q('pk-b').value, 10) || 0];
      [hh, ss, vv] = dRgbToHsv(rgb[0], rgb[1], rgb[2]);
      paint(); apply(hex);
    };
  });
  if (o.allowNone) q('pk-none').onclick = () => { apply('none'); pop.remove(); };
  $$d('[data-sw]', pop).forEach((b) => {
    b.onclick = () => {
      const v = b.getAttribute('data-sw');
      [hh, ss, vv] = dRgbToHsv.apply(null, dHexToRgb(v));
      paint(); apply(v);
    };
  });

  const r0 = anchor ? anchor.getBoundingClientRect() : { left: 200, top: 200, bottom: 220 };
  const pw = pop.offsetWidth || 230, ph = pop.offsetHeight || 300;
  pop.style.left = Math.max(6, Math.min(window.innerWidth - pw - 6, r0.left)) + 'px';
  pop.style.top = Math.max(6, r0.top - ph - 8) + 'px';

  const close = (ev) => {
    if (ev && (pop.contains(ev.target) || (anchor && anchor.contains(ev.target)))) return;
    pop.remove();
    document.removeEventListener('pointerdown', close, true);
  };
  setTimeout(() => document.addEventListener('pointerdown', close, true), 0);
}

/* ============================== 框选 ============================== */

/* 框选的叠加层直接建在实时 DOM 上，不进场景：
 * 每帧 dPaint 会重写 svg.innerHTML，所以重绘后再补一次即可，导出也自然不含它。 */
function dMarquee(d, create) {
  const svg = $d('#d-svg');
  if (!svg) return;
  let r = $d('#d-marquee');
  if (!r && create) {
    const NS = 'http://www.w3.org/2000/svg';
    r = document.createElementNS(NS, 'rect');
    r.setAttribute('id', 'd-marquee');
    r.setAttribute('pointer-events', 'none');
    r.setAttribute('fill', 'rgba(47,107,255,.07)');
    r.setAttribute('stroke', '#2f6bff');
    r.setAttribute('stroke-width', '1');
    r.setAttribute('stroke-dasharray', '4 3');
    svg.appendChild(r);
  }
  if (!r) return;
  const x = Math.min(d.x0, d.x1), y = Math.min(d.y0, d.y1);
  r.setAttribute('x', x);
  r.setAttribute('y', y);
  r.setAttribute('width', Math.abs(d.x1 - d.x0));
  r.setAttribute('height', Math.abs(d.y1 - d.y0));
}

function dMarqueeEnd(drag) {
  const svg = $d('#d-svg');
  if (svg) { const r = $d('#d-marquee'); if (r) r.remove(); }
  const x0 = Math.min(drag.x0, drag.x1), x1 = Math.max(drag.x0, drag.x1);
  const y0 = Math.min(drag.y0, drag.y1), y1 = Math.max(drag.y0, drag.y1);
  /* 位移太小当作「点空白」：只清空，不做交集判断 */
  if (x1 - x0 < 4 && y1 - y0 < 4) {
    DrawState.sel = drag.base.slice();
    dPaint(); dRefreshProps(); dRefreshLayers();
    return;
  }
  /* 相交即选中（不是「完全包含」）：画图时人习惯从物体边缘擦过去，
   * 要求框住整个对象会很别扭，BioRender 也是相交判定。 */
  const hits = [];
  DrawState.scene.objects.forEach((o) => {
    if (o.hidden) return;
    const b = DrawCore.bboxOf(o);
    if (!b) return;
    if (b.x > x1 || b.x + b.w < x0 || b.y > y1 || b.y + b.h < y0) return;
    dExpandGroup([o.id]).forEach((id) => { if (hits.indexOf(id) < 0) hits.push(id); });
  });
  const base = drag.add ? drag.base : [];
  DrawState.sel = base.concat(hits.filter((id) => base.indexOf(id) < 0));
  dPaint(); dRefreshProps(); dRefreshLayers();
  if (DrawState.sel.length) {
    toast((DLang === 'zh' ? '已框选 ' : 'Selected ') + DrawState.sel.length +
      (DLang === 'zh' ? ' 个对象' : ' objects'), false, 1100);
  }
}

/* ============================== 剪贴板 ============================== */
/* 只存在内存里：跨标签页传对象价值不大，写 localStorage 反而会把 5MB 配额吃掉。 */
const DClip = { objs: [] };

function dCopySel() {
  const objs = dSelObjs();
  if (!objs.length) return;
  DClip.objs = objs.map((o) => DrawCore.clone(o));
  toast((DLang === 'zh' ? '已复制 ' : 'Copied ') + objs.length +
    (DLang === 'zh' ? ' 个对象' : ' objects'), false, 1100);
}

function dCutSel() {
  if (!dSelObjs().length) return;
  dCopySel();
  dObjAction('del');
}

function dPaste() {
  if (!DClip.objs.length) {
    toast(DLang === 'zh' ? '剪贴板是空的' : 'Clipboard is empty', true);
    return;
  }
  dDuplicate(DClip.objs);
}

function dDuplicate(objects) {
  const base = dNextZ();
  const ids = new Map(objects.map(o => [o.id, DrawCore.uid()]));
  const groups = new Map();
  const copies = objects.map((o, i) => {
    const c = DrawCore.clone(o);
    c.id = ids.get(o.id);
    c.z = base + i;
    if (c.group) {
      if (!groups.has(c.group)) groups.set(c.group, DrawCore.uid());
      c.group = groups.get(c.group);
    }
    if (c.type === 'arrow') {
      c.from = ids.get(c.from) || c.from;
      c.to = ids.get(c.to) || c.to;
    }
    dShift(c, 16, 16);   // 错开一点，否则看不出多了一个
    return c;
  });
  DrawState.scene.objects.push(...copies);
  DrawState.sel = copies.map((c) => c.id);
  dCommit();
}

function dSelectAll() {
  const ids = [];
  DrawState.scene.objects.forEach((o) => {
    if (o.hidden || o.locked) return;
    dExpandGroup([o.id]).forEach((id) => { if (ids.indexOf(id) < 0) ids.push(id); });
  });
  DrawState.sel = ids;
  dPaint(); dRefreshProps(); dRefreshLayers();
  toast((DLang === 'zh' ? '已全选 ' : 'Selected ') + ids.length +
    (DLang === 'zh' ? ' 个对象' : ' objects'), false, 1100);
}

/* 选择同类：按素材 id 聚，做「所有 T 细胞一起改色」这种批量操作 */
function dSelectSame() {
  const o = dSel();
  if (!o || !o.asset) { toast(DLang === 'zh' ? '先选一个图标' : 'Select an icon first', true); return; }
  const ids = DrawState.scene.objects
    .filter((x) => x.type === 'icon' && x.asset === o.asset).map((x) => x.id);
  DrawState.sel = ids;
  dPaint(); dRefreshProps(); dRefreshLayers();
  toast((DLang === 'zh' ? '同类图标 ' : 'Same icons: ') + ids.length, false, 1200);
}

/* ── 右键菜单 ───────────────────────────────────────────────────── */
function dContextMenu(x, y, empty) {
  $$d('.d-ctx').forEach((m) => m.remove());
  const has = DrawState.sel.length > 0;
  const o = dSel();
  const isImg = o && o.type === 'icon' && o.asset === '__image__';
  const inGroup = o && o.group;

  const row = (act, label, hint, cls, disabled) =>
    '<button data-cx="' + act + '"' + (disabled ? ' disabled' : '') + (cls ? ' class="' + cls + '"' : '') + '>' +
    '<span>' + label + '</span>' + (hint ? '<i>' + hint + '</i>' : '') + '</button>';

  const menu = document.createElement('div');
  menu.className = 'd-pop d-ctx';
  menu.innerHTML =
    (empty
      ? row('paste', (DLang === 'zh' ? '粘贴' : 'Paste'), 'Ctrl+V', '', !DClip.objs.length) +
        row('all', (DLang === 'zh' ? '全选' : 'Select all'), 'Ctrl+A')
      : row('cut', (DLang === 'zh' ? '剪切' : 'Cut'), 'Ctrl+X', '', !has) +
        row('copy', (DLang === 'zh' ? '复制' : 'Copy'), 'Ctrl+C', '', !has) +
        row('dup', (DLang === 'zh' ? '复制一份' : 'Duplicate'), 'Ctrl+D', '', !has) +
        row('paste', (DLang === 'zh' ? '粘贴' : 'Paste'), 'Ctrl+V', '', !DClip.objs.length) +
        row('del', (DLang === 'zh' ? '删除' : 'Delete'), 'Del', 'danger', !has) +
        '<div class="d-ctx-sep"></div>' +
        row('fliph', DLang === 'zh' ? '水平翻转' : 'Flip horizontal') +
        row('flipv', DLang === 'zh' ? '垂直翻转' : 'Flip vertical') +
        row('front', DLang === 'zh' ? '置于顶层' : 'Bring to front') +
        row('back', DLang === 'zh' ? '置于底层' : 'Send to back') +
        (isImg ? row('crop', DLang === 'zh' ? '裁剪' : 'Crop') : '') +
        '<div class="d-ctx-sep"></div>' +
        row('all', DLang === 'zh' ? '全选' : 'Select all', 'Ctrl+A') +
        row('same', DLang === 'zh' ? '选择同类图标' : 'Select all same icons', '', '', !o || !o.asset) +
        (inGroup ? row('ungroup', DLang === 'zh' ? '解组' : 'Ungroup') : '') +
        row('replace', DLang === 'zh' ? '替换…' : 'Replace…', '', '', !o || o.type !== 'icon') +
        '<div class="d-ctx-sep"></div>' +
        row('lock', o && o.locked ? (DLang === 'zh' ? '解锁' : 'Unlock') : (DLang === 'zh' ? '锁定' : 'Lock'),
          'Ctrl+L', '', !has));
  document.body.appendChild(menu);

  /* 贴边翻转，别让菜单跑到屏幕外 */
  const mw = menu.offsetWidth || 200, mh = menu.offsetHeight || 300;
  menu.style.left = Math.max(6, Math.min(window.innerWidth - mw - 6, x)) + 'px';
  menu.style.top = Math.max(6, Math.min(window.innerHeight - mh - 6, y)) + 'px';

  menu.addEventListener('click', (ev) => {
    const b = ev.target.closest('button[data-cx]');
    if (!b || b.disabled) return;
    const act = b.getAttribute('data-cx');
    menu.remove();
    if (act === 'cut') dCutSel();
    else if (act === 'copy') dCopySel();
    else if (act === 'paste') dPaste();
    else if (act === 'dup') dObjAction('dup');
    else if (act === 'del') dObjAction('del');
    else if (act === 'fliph') dFlip('h');
    else if (act === 'flipv') dFlip('v');
    else if (act === 'front') dObjAction('up');
    else if (act === 'back') dObjAction('down');
    else if (act === 'crop') dCropDialog();
    else if (act === 'all') dSelectAll();
    else if (act === 'same') dSelectSame();
    else if (act === 'ungroup') dUngroup();
    else if (act === 'replace') dReplaceMenu(b);
    else if (act === 'lock') dObjAction('lock');
  });

  const close = (ev) => {
    if (ev && menu.contains(ev.target)) return;
    menu.remove();
    document.removeEventListener('pointerdown', close, true);
  };
  setTimeout(() => document.addEventListener('pointerdown', close, true), 0);
}

/* ============================== 浮动工具条 ============================== */

/* 选中对象后贴在包围盒上方的浮动条。BioRender 把它放在选区上沿，
 * 好处是手不用离开画布就能改层级/翻转/对齐——左栏按钮离得太远，改图时会来回找。 */
function dUpdateFloat() {
  const objs = dSelObjs();
  const svg = $d('#d-svg');
  const old = $d('#d-float');
  /* 拖动时每帧都会重绘，这里不重建 DOM——只挪位置。
   * 否则按钮的 hover 状态每帧丢失，看起来像闪。 */
  const sig = objs.map((o) => [o.id, o.group, o.type, o.asset, o.locked].join(':')).join(',');
  if (old && old.getAttribute('data-sig') === sig) return;
  if (old) old.remove();
  if (!objs.length || !svg) return;
  const bb = objs.length === 1 ? DrawCore.bboxOf(objs[0]) : DrawCore.unionBox(objs);
  if (!bb) return;
  const o = objs[0];
  const one = objs.length === 1;
  const isTable = one && o.type === 'table';
  const isImg = one && o.type === 'icon' && o.asset === '__image__';

  const bar = document.createElement('div');
  bar.id = 'd-float';
  bar.className = 'd-floatbar' + (isTable ? ' with-cell' : '');
  const btn = (act, icon, label, on) =>
    '<button data-fa="' + act + '"' + tip(label) + (on ? ' class="on"' : '') + '>' +
    '<i>' + icon + '</i><span>' + label + '</span></button>';

  const isIcon = one && o.type === 'icon';
  bar.innerHTML =
    btn('arrange', '⧉', DLang === 'zh' ? '层级' : 'Arrange') +
    '<button class="d-fsep"></button>' +
    btn('align', '⫼', T('align')) +
    (objs.length > 1 || o.group ? btn('group', '⧉', T(o.group ? 'ungroup' : 'group')) : '') +
    btn('flip', '⇋', DLang === 'zh' ? '翻转' : 'Flip') +
    (isImg ? btn('crop', '⛶', DLang === 'zh' ? '裁剪' : 'Crop') : '') +
    btn('transform', '⛶', DLang === 'zh' ? '变换' : 'Transform') +
    (isIcon ? btn('replace', '⧉', DLang === 'zh' ? '替换' : 'Replace') : '') +
    btn('ai', '✦', 'AI') +
    '<button class="d-fsep"></button>' +
    btn('lock', flIco(o.locked ? 'lock' : 'unlock'), o.locked ? T('unlock') : T('lock'), o.locked) +
    btn('more', '⋮', DLang === 'zh' ? '更多' : 'More') +
    (isTable
      ? '<button class="d-fsep"></button>' +
        btn('addRow', '＋行', T('addRow')) + btn('addCol', '＋列', T('addCol')) + btn('outline', '▤', T('border'))
      : '');

  bar.setAttribute('data-sig', sig);
  $d('.dapp-tools').appendChild(bar);

  bar.addEventListener('mousedown', (ev) => ev.stopPropagation());
  bar.addEventListener('click', (ev) => {
    const bEl = ev.target.closest('[data-fa]');
    if (!bEl) return;
    ev.stopPropagation();
    const act = bEl.getAttribute('data-fa');
    if (act === 'align') dAlignMenu(bEl);
    else if (act === 'arrange') dArrangeMenu(bEl);
    else if (act === 'group') { if (o.group) dUngroup(); else dGroup(); }
    else if (act === 'flip') dFlipMenu(bEl);
    else if (act === 'transform') dTransformMenu(bEl);
    else if (act === 'replace') dReplaceMenu(bEl);
    else if (act === 'ai') dAiMenu(bEl);
    else if (act === 'crop') dCropDialog();
    else if (act === 'lock') dObjAction('lock');
    else if (act === 'more') dMoreMenu(bEl);
    else if (act === 'addRow' || act === 'addCol' || act === 'outline') {
      if (act === 'outline') dOutlineDialog();
      else { dTableAction(act); dRefreshProps(); }
    }
  });
}

/* 层级菜单：置顶/置底/上移/下移。浮动条上只给一个入口，四个动作收进二级菜单，
 * 否则一排按钮里全是箭头，认不出来。 */
function dArrangeMenu(anchor) {
  const pop = dPop(anchor,
    '<button data-fm3="up">⤒ ' + T('front') + '</button>' +
    '<button data-fm3="down">⤓ ' + T('back') + '</button>');
  pop.addEventListener('click', (ev) => {
    const b = ev.target.closest('button');
    if (!b) return;
    const v = b.dataset.fm3;
    pop.remove();
    dObjAction(v);
  });
}

function dFlipMenu(anchor) {
  const pop = dPop(anchor,
    '<button data-fm4="h">⇋ ' + (DLang === 'zh' ? '水平翻转' : 'Flip horizontal') + '</button>' +
    '<button data-fm4="v">⇵ ' + (DLang === 'zh' ? '垂直翻转' : 'Flip vertical') + '</button>');
  pop.addEventListener('click', (ev) => {
    const b = ev.target.closest('button');
    if (!b) return;
    const v = b.dataset.fm4;
    pop.remove();
    dFlip(v);
  });
}

function dAiMenu(anchor) {
  const pop = dPop(anchor,
    '<button data-fm5="custom">✎ ' + (DLang === 'zh' ? '自然语言改图' : 'Custom edit') + '</button>' +
    '<button data-fm5="restyle">✦ ' + (DLang === 'zh' ? '一键换风格' : 'Restyle') + '</button>');
  pop.addEventListener('click', (ev) => {
    const b = ev.target.closest('button');
    if (!b) return;
    const v = b.dataset.fm5;
    const a = b;
    if (v === 'custom') { pop.remove(); dCustomEditDialog(); }
    else { pop.remove(); dRestyleMenu(a); }
  });
}

/* ── Transform 浮层：旋转 / 单位 / 宽高 ────────────────────────────────
 * 尺寸必须能按物理单位给：期刊只认 mm/inch，画布内部是 px，换算错一位
 * 印出来就超版心。这里统一用 96 px = 1 in。
 */
const D_UNITS = { in: 96, cm: 96 / 2.54, mm: 96 / 25.4, px: 1 };

function dTransformMenu(anchor) {
  const o = dSel();
  if (!o) return;
  const b = DrawCore.bboxOf(o);
  if (!b) return;
  const unit = DrawState.unit || 'px';
  const k = D_UNITS[unit];
  const toU = (px) => Math.round((px / k) * 100) / 100;

  const pop = dPop(anchor,
    '<div class="d-trf">' +
      '<div class="d-trf-row"><label>' + (DLang === 'zh' ? '旋转' : 'Rotation') + '</label>' +
        '<input id="tf-rot" type="number" step="1" value="' + (o.rotate || 0) + '" class="d-num">' +
        '<input id="tf-rot-r" type="range" min="-180" max="360" value="' + (o.rotate || 0) + '"></div>' +
      '<div class="d-trf-row"><label>' + (DLang === 'zh' ? '单位' : 'Units') + '</label>' +
        '<select id="tf-unit">' +
        [['px', 'px'], ['in', DLang === 'zh' ? 'in（英寸）' : 'in (inches)'],
         ['cm', DLang === 'zh' ? 'cm（厘米）' : 'cm'], ['mm', 'mm']]
          .map((u) => '<option value="' + u[0] + '"' + (unit === u[0] ? ' selected' : '') + '>' + u[1] + '</option>').join('') +
        '</select></div>' +
      '<div class="d-trf-row"><label>' + (DLang === 'zh' ? '尺寸' : 'Dimensions') + '</label>' +
        '<input id="tf-w" type="number" step="0.01" value="' + toU(b.w) + '" class="d-num">' +
        '<span class="d-trf-u">W</span>' +
        '<input id="tf-h" type="number" step="0.01" value="' + toU(b.h) + '" class="d-num">' +
        '<span class="d-trf-u">H</span>' +
        '<button class="d-mini' + (DrawState.ratioLock ? ' on' : '') + '" id="tf-lock"' +
        tip(DLang === 'zh' ? '锁定宽高比' : 'Lock ratio') + '>' + (DrawState.ratioLock ? '🔒' : '🔓') + '</button>' +
      '</div>' +
    '</div>');

  const q = (id) => $d('#' + id, pop);
  q('tf-rot').oninput = () => {
    o.rotate = parseInt(q('tf-rot').value, 10) || 0;
    q('tf-rot-r').value = o.rotate;
    dPaint();
  };
  q('tf-rot').onchange = () => dCommit();
  q('tf-rot-r').oninput = () => {
    o.rotate = parseInt(q('tf-rot-r').value, 10) || 0;
    q('tf-rot').value = o.rotate;
    dPaint();
  };
  q('tf-rot-r').onchange = () => dCommit();
  q('tf-unit').onchange = () => {
    DrawState.unit = q('tf-unit').value;
    const k2 = D_UNITS[DrawState.unit];
    const bb = DrawCore.bboxOf(o);
    q('tf-w').value = Math.round((bb.w / k2) * 100) / 100;
    q('tf-h').value = Math.round((bb.h / k2) * 100) / 100;
  };
  const applySize = (changed) => {
    const k2 = D_UNITS[q('tf-unit').value];
    const bb = DrawCore.bboxOf(o);
    let w = Math.max(4, (parseFloat(q('tf-w').value) || 0) * k2);
    let h = Math.max(4, (parseFloat(q('tf-h').value) || 0) * k2);
    if (DrawState.ratioLock) {
      const r = bb.w / bb.h;
      if (changed === 'w') { h = w / r; q('tf-h').value = Math.round((h / k2) * 100) / 100; }
      else { w = h * r; q('tf-w').value = Math.round((w / k2) * 100) / 100; }
    }
    const sx = w / bb.w, sy = h / bb.h;
    if (o.type === 'line') {
      o.x1 = bb.x + (o.x1 - bb.x) * sx; o.x2 = bb.x + (o.x2 - bb.x) * sx;
      o.y1 = bb.y + (o.y1 - bb.y) * sy; o.y2 = bb.y + (o.y2 - bb.y) * sy;
    } else if (o.type === 'path') {
      o.points = o.points.map((pt) => [bb.x + (pt[0] - bb.x) * sx, bb.y + (pt[1] - bb.y) * sy]);
    } else {
      o.x = bb.x; o.y = bb.y;
      o.w = Math.round(w); o.h = Math.round(h);
    }
    dPaint();
  };
  q('tf-w').oninput = () => applySize('w');
  q('tf-h').oninput = () => applySize('h');
  q('tf-w').onchange = () => dCommit();
  q('tf-h').onchange = () => dCommit();
  q('tf-lock').onclick = () => {
    DrawState.ratioLock = !DrawState.ratioLock;
    q('tf-lock').classList.toggle('on', DrawState.ratioLock);
    q('tf-lock').textContent = DrawState.ratioLock ? '🔒' : '🔓';
  };
}

/* ── 替换图元 ────────────────────────────────────────────────────────
 * 「全部同类」是为批量改图准备的：一张图里十几个 T 细胞，逐个换要命。
 */
function dReplaceMenu(anchor) {
  const o = dSel();
  if (!o) return;
  const sameCount = o.asset
    ? DrawState.scene.objects.filter((x) => x.asset === o.asset && x.type === 'icon').length : 1;
  const pop = dPop(anchor,
    '<button data-rp="one">◈ ' + (DLang === 'zh' ? '替换选中图元' : 'Replace selected icon') + '</button>' +
    '<button data-rp="all"' + (sameCount > 1 ? '' : ' disabled style="opacity:.45"') + '>⧉ ' +
    (DLang === 'zh' ? '替换全部同类' : 'Replace all same icons') +
    (sameCount > 1 ? ' (' + sameCount + ')' : '') + '</button>');
  pop.addEventListener('click', (ev) => {
    const b = ev.target.closest('button');
    if (!b || b.disabled) return;
    const v = b.dataset.rp;
    pop.remove();
    dLibraryDialog({ mode: v === 'all' ? 'replaceAll' : 'replace', targetId: o.id });
  });
}

/* 单个对象的预览 SVG：对话框里展示「改之前长什么样」 */
function dObjSvg(o) {
  const b = DrawCore.bboxOf(o) || { x: 0, y: 0, w: 120, h: 80 };
  const pad = 12;
  const vx = b.x - pad, vy = b.y - pad, vw = b.w + pad * 2, vh = b.h + pad * 2;
  const inner = DrawCore.objectMarkup(o, {});
  return '<svg xmlns="http://www.w3.org/2000/svg" width="' + Math.round(vw) + '" height="' + Math.round(vh) +
    '" viewBox="' + vx + ' ' + vy + ' ' + vw + ' ' + vh + '">' +
    '<rect x="' + vx + '" y="' + vy + '" width="' + vw + '" height="' + vh + '" fill="#fff"/>' +
    '<text x="' + (vx + 6) + '" y="' + (vy + 12) + '" font-size="9" fill="#b6bfcd">' +
    (DLang === 'zh' ? '原图' : 'ORIGINAL') + '</text>' + inner + '</svg>';
}

/* 自然语言改图：输入一句话 → 后端翻译成属性补丁 → 应用到选中对象 */
function dCustomEditDialog() {
  const o = dSel();
  if (!o) return;
  const mask = document.createElement('div');
  mask.className = 'd-modal';
  mask.innerHTML = '<div class="d-dialog d-dlg-sm">' +
    '<div class="d-dlg-h"><b>← ' + (DLang === 'zh' ? '自然语言改图' : 'Custom edit') + '</b>' +
    '<button class="d-dlg-x">✕</button></div>' +
    '<div class="d-dlg-body"><div class="d-dlg-form">' +
    '<div class="d-aiprev">' + dObjSvg(o) + '</div>' +
    '<div class="d-fl">' + (DLang === 'zh' ? '请描述要怎么改' : 'Modify this image in the following way') + '</div>' +
    '<textarea id="ai-prompt" rows="3" placeholder="' + (DLang === 'zh'
      ? '例：改成蓝色；深一点；转灰阶；描边加粗；改虚线；圆角'
      : 'e.g. make it blue; darker; grayscale; thicker border; dashed') + '"></textarea>' +
    '<label class="d-chk"><input id="ai-nobg" type="checkbox"> ' +
    (DLang === 'zh' ? '去掉背景（形状→无填充）' : 'Remove background') + '</label>' +
    '<div class="d-note" id="ai-note">' + (DLang === 'zh'
      ? '只改本对象，可 Ctrl+Z 撤销。位图抠图需要分割模型，本地未开放。'
      : 'Applies to this object only; undoable.') + '</div>' +
    '</div></div>' +
    '<div class="d-dlg-f"><button class="btn" id="ai-cancel">' + T('cancel') + '</button>' +
    '<button class="btn primary" id="ai-go">' + (DLang === 'zh' ? '应用' : 'Apply') + '</button></div></div>';
  document.body.appendChild(mask);
  const close = () => mask.remove();
  mask.addEventListener('click', (e) => { if (e.target === mask || e.target.classList.contains('d-dlg-x')) close(); });
  $d('#ai-cancel', mask).onclick = close;
  const ta = $d('#ai-prompt', mask);
  ta.focus();
  const run = async () => {
    let prompt = (ta.value || '').trim();
    if ($d('#ai-nobg', mask).checked) prompt += (prompt ? '；' : '') + '去背景';
    if (!prompt) { toast(DLang === 'zh' ? '先写一句要改什么' : 'Describe the change first', true); return; }
    const btn = $d('#ai-go', mask);
    btn.disabled = true; btn.textContent = DLang === 'zh' ? '处理中…' : 'Working…';
    try {
      const res = await fetch('/api/draw/restyle', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ prompt, obj: o }),
      });
      const data = await res.json();
      if (!data.ok) throw new Error(data.error || 'failed');
      Object.keys(data.patch || {}).forEach((k) => {
        if (k === 'note') return;
        o[k] = data.patch[k];
      });
      close();
      dCommit();
      toast((DLang === 'zh' ? '已改：' : 'Applied: ') + (data.note || ''));
    } catch (e) {
      btn.disabled = false; btn.textContent = DLang === 'zh' ? '应用' : 'Apply';
      $d('#ai-note', mask).textContent = (DLang === 'zh' ? '失败：' : 'Failed: ') + e.message;
    }
  };
  $d('#ai-go', mask).onclick = run;
  ta.addEventListener('keydown', (e) => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) run(); });
}

/* 一键换风格：给几个成品配色，比让人自己想 RGB 快得多 */
function dRestyleMenu(anchor) {
  const pop = dPop(anchor,
    '<div class="d-pt">' + (DLang === 'zh' ? '配色' : 'Palette') + '</div>' +
    D_SCHEMES.map((x) => '<button data-rs="' + x.id + '">' +
      '<span style="display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:6px;background:' +
      x.fill + ';border:1px solid ' + x.stroke + '"></span>' + x.id + '</button>').join('') +
    '<div class="d-pt">' + (DLang === 'zh' ? '风格' : 'Style') + '</div>' +
    '<button data-rs="mono">' + (DLang === 'zh' ? '单色线稿' : 'Mono line') + '</button>' +
    '<button data-rs="soft">' + (DLang === 'zh' ? '柔和填充' : 'Soft fill') + '</button>' +
    '<button data-rs="bold">' + (DLang === 'zh' ? '加粗描边' : 'Bold outline') + '</button>');
  pop.addEventListener('click', (ev) => {
    const b = ev.target.closest('button[data-rs]');
    if (!b) return;
    const v = b.getAttribute('data-rs');
    pop.remove();
    dSelObjs().forEach((o) => {
      const sch = D_SCHEMES.find((x) => x.id === v);
      if (sch) { o.fill = sch.fill; o.stroke = sch.stroke; }
      else if (v === 'mono') { o.fill = 'none'; o.stroke = '#1c2230'; o.width = 1.6; }
      else if (v === 'soft') { o.fill = dDarken(o.stroke || '#2F6BFF', 1.7); o.opacity = 1; }
      else if (v === 'bold') { o.width = Math.min(6, (o.width || 1.6) * 1.8); }
    });
    dCommit(); dRefreshProps();
  });
}

function dRotate90() {
  dSelObjs().forEach((o) => { o.rotate = ((o.rotate || 0) + 90) % 360; });
  dCommit();
}

function dMoreMenu(anchor) {
  const pop = dPop(anchor,
    '<button data-fm2="dup">⧉ ' + T('dupOne') + '</button>' +
    '<button data-fm2="grey">◐ ' + T('grey') + '</button>' +
    '<button data-fm2="del">🗑 ' + T('del') + '</button>');
  pop.addEventListener('click', (ev) => {
    const b = ev.target.closest('button');
    if (!b) return;
    const v = b.dataset.fm2;
    pop.remove();
    if (v === 'grey') dGrey(); else dObjAction(v);
  });
}

/* 图片裁剪：用归一化裁切框做，不动原图数据，随时可还原 */
function dCropDialog() {
  const o = dSel();
  if (!o || o.asset !== '__image__') return;
  const c0 = o.crop || [0, 0, 1, 1];
  const mask = document.createElement('div');
  mask.className = 'd-modal';
  mask.innerHTML = '<div class="d-dialog d-dlg-sm">' +
    '<div class="d-dlg-h"><b>' + (DLang === 'zh' ? '裁剪图片' : 'Crop image') + '</b>' +
    '<button class="d-dlg-x">✕</button></div>' +
    '<div class="d-dlg-body"><div class="d-dlg-form">' +
    '<div class="d-fl">' + (DLang === 'zh' ? '左 / 右' : 'Left / right') + '</div>' +
    '<div class="d-dims"><input id="cr-l" type="number" min="0" max="95" step="5" value="' + Math.round(c0[0] * 100) + '">' +
    '<input id="cr-r" type="number" min="0" max="95" step="5" value="' + Math.round((1 - c0[2]) * 100) + '"></div>' +
    '<div class="d-fl">' + (DLang === 'zh' ? '上 / 下' : 'Top / bottom') + '</div>' +
    '<div class="d-dims"><input id="cr-t" type="number" min="0" max="95" step="5" value="' + Math.round(c0[1] * 100) + '">' +
    '<input id="cr-b" type="number" min="0" max="95" step="5" value="' + Math.round((1 - c0[3]) * 100) + '"></div>' +
    '<div class="d-note">' + (DLang === 'zh'
      ? '裁切是「显示哪一块」，原图数据保留，填 0 即还原。'
      : 'Crop only changes the visible region; set 0 to restore.') + '</div>' +
    '</div></div>' +
    '<div class="d-dlg-f"><button class="btn" id="cr-reset">' + (DLang === 'zh' ? '还原' : 'Reset') + '</button>' +
    '<button class="btn" id="cr-cancel">' + T('cancel') + '</button>' +
    '<button class="btn primary" id="cr-ok">' + T('apply') + '</button></div></div>';
  document.body.appendChild(mask);
  const q = (id) => $d('#' + id, mask);
  const close = () => mask.remove();
  mask.addEventListener('click', (e) => { if (e.target === mask || e.target.classList.contains('d-dlg-x')) close(); });
  q('cr-cancel').onclick = close;
  q('cr-reset').onclick = () => { delete o.crop; close(); dCommit(); };
  q('cr-ok').onclick = () => {
    const l = Math.min(95, Math.max(0, parseFloat(q('cr-l').value) || 0)) / 100;
    const r = Math.min(95, Math.max(0, parseFloat(q('cr-r').value) || 0)) / 100;
    const t = Math.min(95, Math.max(0, parseFloat(q('cr-t').value) || 0)) / 100;
    const b2 = Math.min(95, Math.max(0, parseFloat(q('cr-b').value) || 0)) / 100;
    if (l + r >= 0.95 || t + b2 >= 0.95) { toast(DLang === 'zh' ? '裁得太狠了' : 'Crop too large', true); return; }
    o.crop = [l, t, 1 - r, 1 - b2];
    close(); dCommit();
  };
}

/* 表格描边：一次改整表（单元格级底色另有入口） */
function dOutlineDialog() {
  const o = dSel();
  if (!o || o.type !== 'table') return;
  const mask = document.createElement('div');
  mask.className = 'd-modal';
  mask.innerHTML = '<div class="d-dialog d-dlg-sm">' +
    '<div class="d-dlg-h"><b>' + T('border') + '</b><button class="d-dlg-x">✕</button></div>' +
    '<div class="d-dlg-body"><div class="d-dlg-form">' +
    '<div class="d-row"><label>' + T('border') + '</label><input id="ol-c" type="color" value="' + (o.border || '#8b949e') + '"></div>' +
    '<div class="d-row"><label>' + T('strokeW') + '</label><input id="ol-w" type="number" min="0" max="6" step="0.5" value="' +
    (o.borderWidth == null ? 1 : o.borderWidth) + '" class="d-num"></div>' +
    '<div class="d-row"><label>' + T('dashGap') + '</label><input id="ol-d" type="number" min="0" max="16" value="' +
    (o.borderDash || 0) + '" class="d-num"></div>' +
    '</div></div><div class="d-dlg-f"><button class="btn" id="ol-cancel">' + T('cancel') + '</button>' +
    '<button class="btn primary" id="ol-ok">' + T('apply') + '</button></div></div>';
  document.body.appendChild(mask);
  const close = () => mask.remove();
  mask.addEventListener('click', (e) => { if (e.target === mask || e.target.classList.contains('d-dlg-x')) close(); });
  $d('#ol-cancel', mask).onclick = close;
  $d('#ol-ok', mask).onclick = () => {
    o.border = $d('#ol-c', mask).value;
    o.borderWidth = Math.max(0, parseFloat($d('#ol-w', mask).value) || 0);
    o.borderDash = Math.max(0, parseInt($d('#ol-d', mask).value, 10) || 0);
    close(); dCommit(); dRefreshProps();
  };
}

/* ============================== 图层 ============================== */

function dRefreshLayers() {
  const box = $d('#d-layers');
  if (!box) return;
  $d('#d-library')?.dispatchEvent(new Event('layerschange'));
  if (!DrawState.collapsed) DrawState.collapsed = {};
  const all = DrawState.scene.objects.slice().sort((a, b) => (b.z || 0) - (a.z || 0));
  const label = (o) => {
    if (o.type === 'text') return 'T  ' + (o.text || '').slice(0, 12);
    if (o.type === 'icon') {
      if (o.src) return '▣  ' + (o.name || T('image'));
      const a = DrawAssets.byId(o.asset);
      return a ? (DLang === 'zh' ? a.zh : a.en || a.zh) : o.asset;
    }
    if (o.type === 'table') return '▤  ' + T('table') + ' ' + (o.rows || 0) + '×' + (o.cols || 0);
    if (o.type === 'line') return '╱  ' + T('line');
    if (o.type === 'shape') return '▢  ' + (o.text || T(o.shape) || o.shape).split('\n')[0];
    if (o.type === 'arrow') return '→  ' + T('arrow');
    if (o.type === 'bracket') return '{  ' + T('bracket');
    if (o.type === 'path') return '✎  ' + T('freehand');
    if (o.type === 'chart') return '▦  ' + (DLang === 'zh' ? '数据图' : 'Chart');
    return o.type;
  };

  /* 按 group 聚合：BioRender 的图层面板是树（T-cell → cell → nucleus），
   * 这里同样把成员收进一个可折叠的组节点，点组头选整组、点成员只选那一层。 */
  const groups = {};
  all.forEach((o) => { if (o.group) (groups[o.group] = groups[o.group] || []).push(o); });

  const row = (o, depth) => {
    const sel = DrawState.sel.indexOf(o.id) >= 0;
    const asset = o.type === 'icon' && !o.src && DrawAssets.byId(o.asset);
    return '<div class="d-layer' + (sel ? ' on' : '') + '" data-lid="' + o.id + '" draggable="true" style="padding-left:' +
      (6 + depth * 14) + 'px">' +
      (asset ? '<span class="d-layer-icon">' + dAssetSvg(asset, 23) + '</span>' : '') +
      '<span class="d-lb" title="' + dEsc(label(o)) + '">' + dEsc(label(o)) + '</span>' +
      '<button class="d-eye" data-eye="' + o.id + '" aria-label="' + (o.hidden ? T('show') : T('hide')) + '">' +
        ic(o.hidden ? 'eyeOff' : 'eye', 15) + '</button>' +
      '<button class="d-lk" data-lk="' + o.id + '" aria-label="' + T(o.locked ? 'unlock' : 'lock') + '">' +
        flIco(o.locked ? 'lock' : 'unlock') + '</button></div>';
  };

  let html = '<div class="d-sec-h">' + ic('layers', 16) + T('layers') + '<small>' + all.length + '</small></div>';
  const loose = all.filter((o) => !o.group);
  const emitted = {};

  all.forEach((o) => {
    if (!o.group) return;
    if (emitted[o.group]) return;
    emitted[o.group] = true;
    const kids = groups[o.group];
    const open = !DrawState.collapsed[o.group];
    const gsel = kids.every((k) => DrawState.sel.indexOf(k.id) >= 0);
    html += '<div class="d-layer d-grp' + (gsel ? ' on' : '') + '" data-gid="' + o.group + '">' +
      '<span class="d-caret" data-toggle-g="' + o.group + '">' + (open ? '▾' : '▸') + '</span>' +
      '<span class="d-lb">▤ ' + (DLang === 'zh' ? '编组' : 'Group') + ' · ' + kids.length + '</span></div>';
    if (open) html += kids.map((k) => row(k, 1)).join('');
  });
  html += loose.map((o) => row(o, 0)).join('');
  box.innerHTML = html + (all.length ? '' : '<div class="d-empty">' + (DLang === 'zh' ? '添加素材后可在这里调整图层顺序' : 'Add items to manage layers here') + '</div>');

  $$d('[data-lid]', box).forEach((el) => {
    el.onclick = (ev) => {
      const id = el.getAttribute('data-lid');
      const o = DrawState.scene.objects.find((x) => x.id === id);
      /* 组内成员：单独选中（改这一层），按住 Alt 才选整组 */
      DrawState.sel = (o && o.group && !ev.altKey) ? [id] : dExpandGroup([id]);
      dPaint(); dRefreshProps(); dRefreshLayers();
    };
  });
  $$d('[data-gid]', box).forEach((el) => {
    el.onclick = () => {
      const g = el.getAttribute('data-gid');
      DrawState.sel = DrawState.scene.objects.filter((x) => x.group === g).map((x) => x.id);
      dPaint(); dRefreshProps(); dRefreshLayers();
    };
  });
  $$d('[data-toggle-g]', box).forEach((el) => {
    el.onclick = (ev) => {
      ev.stopPropagation();
      const g = el.getAttribute('data-toggle-g');
      DrawState.collapsed[g] = !DrawState.collapsed[g];
      dRefreshLayers();
    };
  });
  /* 拖拽调序：列表是 z 倒序，把拖动项插到目标项的 z 上，再整体归一化，
   * 否则反复拖会出现 12.5 这种半整数 z，久了会乱。 */
  $$d('[data-lid]', box).forEach((el) => {
    el.addEventListener('dragstart', (ev) => {
      ev.dataTransfer.setData('text/plain', el.getAttribute('data-lid'));
      el.classList.add('dragging');
    });
    el.addEventListener('dragend', () => el.classList.remove('dragging'));
    el.addEventListener('dragover', (ev) => { ev.preventDefault(); el.classList.add('drop-hi'); });
    el.addEventListener('dragleave', () => el.classList.remove('drop-hi'));
    el.addEventListener('drop', (ev) => {
      ev.preventDefault();
      el.classList.remove('drop-hi');
      const from = ev.dataTransfer.getData('text/plain');
      dReorderLayer(from, el.getAttribute('data-lid'));
    });
  });

  $$d('[data-eye]', box).forEach((el) => {
    el.onclick = (ev) => {
      ev.stopPropagation();
      const o = DrawState.scene.objects.find((x) => x.id === el.getAttribute('data-eye'));
      if (!o) return;
      o.hidden = !o.hidden;
      dCommit();
    };
  });
  $$d('[data-lk]', box).forEach((el) => {
    el.onclick = (ev) => {
      ev.stopPropagation();
      const o = DrawState.scene.objects.find((x) => x.id === el.getAttribute('data-lk'));
      if (!o) return;
      o.locked = !o.locked;
      dCommit();
    };
  });
}

/* 图层调序：把 from 放到 to 的位置 */
function dReorderLayer(fromId, toId) {
  if (!fromId || fromId === toId) return;
  const objs = DrawState.scene.objects;
  const a = objs.find((o) => o.id === fromId);
  const b = objs.find((o) => o.id === toId);
  if (!a || !b) return;
  const za = a.z || 0, zb = b.z || 0;
  /* 列表顶行 = z 最大。往下拖（za>zb）就落到目标下方一点，反之落到上方一点 */
  a.z = zb + (za > zb ? -0.5 : 0.5);
  objs.slice().sort((x, y) => (x.z || 0) - (y.z || 0)).forEach((o, i) => { o.z = i + 1; });
  dCommit();
}

/* ============================== 对齐 / 翻转 / 组合 ============================== */

function dAlign(kind) {
  const objs = dSelObjs();
  if (!objs.length) return;
  const c = DrawState.scene.canvas;
  const ref = objs.length > 1 ? DrawCore.unionBox(objs) : { x: 0, y: 0, w: c.w, h: c.h };
  objs.forEach((o) => {
    const b = DrawCore.bboxOf(o);
    if (!b) return;
    let dx = 0, dy = 0;
    if (kind === 'l') dx = ref.x - b.x;
    if (kind === 'c') dx = (ref.x + ref.w / 2) - b.cx;
    if (kind === 'r') dx = (ref.x + ref.w) - (b.x + b.w);
    if (kind === 't') dy = ref.y - b.y;
    if (kind === 'm') dy = (ref.y + ref.h / 2) - b.cy;
    if (kind === 'b') dy = (ref.y + ref.h) - (b.y + b.h);
    dShift(o, Math.round(dx), Math.round(dy));
  });
  dCommit();
}

function dFlip(axis) {
  dSelObjs().forEach((o) => {
    if (o.type === 'line') {
      if (axis === 'h') { const t = o.x1; o.x1 = o.x2; o.x2 = t; }
      else { const t = o.y1; o.y1 = o.y2; o.y2 = t; }
    } else if (o.type === 'path') {
      const b = DrawCore.bboxOf(o);
      o.points = o.points.map((p) => axis === 'h'
        ? [b.x + (b.x + b.w - p[0]), p[1]]
        : [p[0], b.y + (b.y + b.h - p[1])]);
    } else {
      const key = axis === 'h' ? 'flipX' : 'flipY';
      o[key] = !o[key];
    }
  });
  dCommit();
}

function dGrey() {
  dSelObjs().forEach((o) => { o.opacity = Math.abs((o.opacity == null ? 1 : o.opacity) - 0.35) < 0.01 ? 1 : 0.35; });
  dCommit();
}

function dGroup() {
  if (DrawState.sel.length < 2) {
    toast(DLang === 'zh' ? '先选两个以上对象（按住 Shift 点选）' : 'Select 2+ objects (Shift-click)', true);
    return;
  }
  const gid = 'g' + Date.now().toString(36);
  dSelObjs().forEach((o) => { o.group = gid; });
  dCommit();
}

function dUngroup() {
  dSelObjs().forEach((o) => { delete o.group; });
  dCommit();
}

/* ============================== 顶栏动作 ============================== */

/* 版本历史：每次保存留一份快照。
 * 只留 15 份且去重——localStorage 只有 5 MB，图表和导入图带着 dataURL，很快就满。
 * 真正的长期版本控制不在这里，导出 JSON 存档才是。 */
function dPushVersion() {
  const doc = DrawStore.get(DrawState.docId);
  if (!doc) return;
  if (!doc.versions) doc.versions = [];
  const cur = JSON.stringify(DrawState.scene);
  const last = doc.versions[doc.versions.length - 1];
  if (last && JSON.stringify(last.scene) === cur) return;
  doc.versions.push({ ts: Date.now(), n: (DrawState.scene.objects || []).length, scene: DrawState.scene });
  while (doc.versions.length > 15) doc.versions.shift();
  DrawStore.flush();
}

function dVersionDialog() {
  const doc = DrawStore.get(DrawState.docId);
  const vers = (doc && doc.versions) ? doc.versions.slice().reverse() : [];
  const mask = document.createElement('div');
  mask.className = 'd-modal';
  mask.innerHTML = '<div class="d-dialog d-dlg-sm">' +
    '<div class="d-dlg-h"><b>' + (DLang === 'zh' ? '版本历史' : 'Version history') + '</b>' +
    '<button class="d-dlg-x">✕</button></div>' +
    '<div class="d-dlg-body"><div class="d-dlg-form">' +
    (vers.length ? vers.map((v, i) =>
      '<div class="d-ver"><div><b>' + dTime(v.ts) + '</b><span>' + v.n + ' ' + T('stateObjs') + '</span></div>' +
      '<button class="btn sm" data-v="' + i + '">' + (DLang === 'zh' ? '恢复' : 'Restore') + '</button></div>').join('')
      : '<div class="d-empty">' + (DLang === 'zh' ? '还没有历史版本，编辑后会自动记录' : 'No versions yet') + '</div>') +
    '</div></div>' +
    '<div class="d-dlg-f"><button class="btn" id="dv-close">' + (DLang === 'zh' ? '关闭' : 'Close') + '</button></div></div>';
  document.body.appendChild(mask);
  const close = () => mask.remove();
  mask.addEventListener('click', (e) => { if (e.target === mask || e.target.classList.contains('d-dlg-x')) close(); });
  $d('#dv-close').onclick = close;
  $$d('[data-v]', mask).forEach((b) => {
    b.onclick = () => {
      const idx = vers.length - 1 - parseInt(b.getAttribute('data-v'), 10);
      DrawState.scene = DrawCore.clone(vers[idx].scene);
      DrawState.sel = [];
      close();
      dCommit();
      toast(DLang === 'zh' ? '已恢复到该版本' : 'Restored');
    };
  });
}

/* 海报设置：页边距 / 栏间距 / 标题带高度 / 三栏宽度。
 * 生成的是普通对象，所以重排只能是「重新生成一整版」——因此给两个出口：
 * 新建一张（默认，不动现有内容）或覆盖当前（会丢自绘内容，二次确认）。 */
function dPosterDialog() {
  const meta = (DrawState.scene.meta && DrawState.scene.meta.poster) || {};
  const d = Object.assign({}, DrawCore.POSTER_DEFAULTS, meta);
  const mask = document.createElement('div');
  mask.className = 'd-modal';
  mask.innerHTML = '<div class="d-dialog d-dlg-sm">' +
    '<div class="d-dlg-h"><b>' + (DLang === 'zh' ? '海报设置' : 'Poster settings') + '</b>' +
    '<button class="d-dlg-x">✕</button></div>' +
    '<div class="d-dlg-body"><div class="d-dlg-form">' +
    '<div class="d-fl">' + (DLang === 'zh' ? '页边距（px）' : 'Margin (px)') + '</div>' +
    '<input id="ps-m" type="number" min="0" max="120" value="' + d.margin + '">' +
    '<div class="d-fl">' + (DLang === 'zh' ? '栏间距（px）' : 'Gutter (px)') + '</div>' +
    '<input id="ps-g" type="number" min="0" max="120" value="' + d.gap + '">' +
    '<div class="d-fl">' + (DLang === 'zh' ? '标题带高度（px）' : 'Header height (px)') + '</div>' +
    '<input id="ps-h" type="number" min="60" max="300" value="' + d.headerH + '">' +
    '<div class="d-fl">' + (DLang === 'zh' ? '三栏宽度比' : 'Column weights') + '</div>' +
    '<div class="d-dims">' +
    [0, 1, 2].map((i) => '<input id="ps-w' + i + '" type="number" step="0.1" min="0.3" max="4" value="' +
      (d.colWeights[i] || 1) + '">').join('<span>:</span>') + '</div>' +
    '<div class="d-note">' + (DLang === 'zh'
      ? '重排会重新生成整版骨架：自绘的图片、文字不会被保留。'
      : 'Rebuilding regenerates the skeleton; your own content is not carried over.') + '</div>' +
    '</div></div>' +
    '<div class="d-dlg-f"><button class="btn" id="ps-cancel">' + T('cancel') + '</button>' +
    '<button class="btn" id="ps-cur">' + (DLang === 'zh' ? '覆盖当前' : 'Replace current') + '</button>' +
    '<button class="btn primary" id="ps-new">' + (DLang === 'zh' ? '新建一张' : 'New poster') + '</button></div></div>';
  document.body.appendChild(mask);
  const q = (id) => $d('#' + id, mask);
  const close = () => mask.remove();
  mask.addEventListener('click', (e) => { if (e.target === mask || e.target.classList.contains('d-dlg-x')) close(); });
  q('ps-cancel').onclick = close;
  const opts = () => ({
    margin: Math.max(0, parseFloat(q('ps-m').value) || 0),
    gap: Math.max(0, parseFloat(q('ps-g').value) || 0),
    headerH: Math.max(60, parseFloat(q('ps-h').value) || 132),
    colWeights: [0, 1, 2].map((i) => Math.max(0.3, parseFloat(q('ps-w' + i).value) || 1)),
    title: (DrawState.scene.meta && DrawState.scene.meta.poster && DrawState.scene.meta.poster.title) || undefined,
  });
  q('ps-new').onclick = () => {
    const o = { ...opts(), lang: DLang };
    const nd = DrawStore.create((DLang === 'zh' ? '海报 ' : 'Poster ') + (DrawStore.list().length + 1),
      DrawCore.buildPoster(o));
    close();
    location.hash = '#/figlab/e/' + nd.id;
  };
  q('ps-cur').onclick = () => {
    if (!confirm(DLang === 'zh'
      ? '会用新排版覆盖当前画布，自绘的内容会丢失。继续？'
      : 'This replaces the current canvas and drops your own content. Continue?')) return;
    DrawState.scene = DrawCore.buildPoster({ ...opts(), lang: DLang });
    DrawState.sel = [];
    close();
    const c = DrawState.scene.canvas;
    const svg = $d('#d-svg');
    if (svg) { svg.setAttribute('viewBox', '0 0 ' + c.w + ' ' + c.h); dZoom(null); }
    const cw = $d('#d-cw'), ch = $d('#d-ch');
    if (cw) cw.value = c.w;
    if (ch) ch.value = c.h;
    dCommit();
    dSave(false);
    toast(DLang === 'zh' ? '海报已按新参数重排' : 'Poster rebuilt', false, 1600);
  };
}

function dShortcuts() {
  const rows = [
    ['Ctrl + S', DLang === 'zh' ? '保存' : 'Save'],
    ['Ctrl + Z / Shift+Z', DLang === 'zh' ? '撤销 / 重做' : 'Undo / Redo'],
    ['Ctrl + D', DLang === 'zh' ? '复制选中对象' : 'Duplicate'],
    ['Ctrl + A', DLang === 'zh' ? '全选' : 'Select all'],
    ['Ctrl + C / X / V', DLang === 'zh' ? '复制 / 剪切 / 粘贴' : 'Copy / cut / paste'],
    [DLang === 'zh' ? '空白处拖拽' : 'Drag on empty canvas', DLang === 'zh' ? '框选（Shift 追加）' : 'Marquee select (Shift to add)'],
    ['Delete', DLang === 'zh' ? '删除选中对象' : 'Delete'],
    [DLang === 'zh' ? '方向键 / Shift+方向键' : 'Arrows / Shift+Arrows', DLang === 'zh' ? '微调 1px / 10px' : 'Nudge 1px / 10px'],
    ['Shift + 拖手柄', DLang === 'zh' ? '等比缩放' : 'Keep ratio'],
    ['Shift + 点击', DLang === 'zh' ? '加选 / 减选对象' : 'Add / remove from selection'],
    ['Ctrl / Alt + 拖拽', DLang === 'zh' ? '拖出副本（原件留在原地）' : 'Drag a copy (original stays)'],
    ['Ctrl + Shift + 拖拽', DLang === 'zh' ? '沿路径连续复制（每 56px 一个）' : 'Stamp copies along the path'],
    ['Esc', DLang === 'zh' ? '取消工具 / 取消选择' : 'Cancel tool/selection'],
  ];
  const mask = document.createElement('div');
  mask.className = 'd-modal';
  mask.innerHTML = '<div class="d-dialog d-dlg-sm">' +
    '<div class="d-dlg-h"><b>' + (DLang === 'zh' ? '快捷键' : 'Keyboard shortcuts') + '</b>' +
    '<button class="d-dlg-x">✕</button></div>' +
    '<div class="d-dlg-body"><div class="d-dlg-form">' +
    rows.map((r) => '<div class="d-kb"><kbd>' + r[0] + '</kbd><span>' + r[1] + '</span></div>').join('') +
    '</div></div><div class="d-dlg-f"><button class="btn" id="dk-close">' +
    (DLang === 'zh' ? '关闭' : 'Close') + '</button></div></div>';
  document.body.appendChild(mask);
  const close = () => mask.remove();
  mask.addEventListener('click', (e) => { if (e.target === mask || e.target.classList.contains('d-dlg-x')) close(); });
  $d('#dk-close').onclick = close;
}

/* 文件菜单：对齐 BioRender 那个下拉（画廊 / 保存 / 版本 / 副本 / 快捷键 / 关于） */
function dFileMenu(anchor) {
  const pop = dPop(anchor,
    '<button data-fm="gallery">⌂ ' + (DLang === 'zh' ? '返回画廊' : 'Gallery') + '</button>' +
    '<button data-fm="save">↓ ' + T('save') + '</button>' +
    '<button data-fm="poster">▦ ' + (DLang === 'zh' ? '海报设置…' : 'Poster settings…') + '</button>' +
    '<button data-fm="ver">⟲ ' + (DLang === 'zh' ? '版本历史' : 'Version history') + '</button>' +
    '<button data-fm="copy">⧉ ' + (DLang === 'zh' ? '制作副本' : 'Make a copy') + '</button>' +
    '<button data-fm="export">⇪ ' + (DLang === 'zh' ? '下载工程 JSON' : 'Download JSON') + '</button>' +
    '<button data-fm="keys">⌨ ' + (DLang === 'zh' ? '快捷键' : 'Keyboard shortcuts') + '</button>' +
    '<button data-fm="about">ⓘ ' + (DLang === 'zh' ? '关于' : 'About') + '</button>');
  pop.addEventListener('click', (e) => {
    const b = e.target.closest('button');
    if (!b) return;
    const v = b.dataset.fm;
    pop.remove();
    if (v === 'gallery') { dSave(true); location.hash = '#/figlab'; }
    else if (v === 'save') dSave(false);
    else if (v === 'poster') dPosterDialog();
    else if (v === 'ver') dVersionDialog();
    else if (v === 'copy') {
      dSave(true);
      const d = DrawStore.duplicate(DrawState.docId);
      if (d) location.hash = '#/figlab/e/' + d.id;
    } else if (v === 'export') {
      dDownload(dName() + '.json', new Blob([JSON.stringify(DrawState.scene, null, 1)], { type: 'application/json' }));
    } else if (v === 'keys') dShortcuts();
    else if (v === 'about') {
      toast(DLang === 'zh' ? 'kunai 插图排版 · 矢量示意与数据图' : 'kunai Figure layout');
    }
  });
}

function dSave(silent) {
  clearTimeout(dMarkDirty._t);
  const el = $d('#d-name');
  const name = el ? el.value.trim() || T('namePh') : DrawStore.get(DrawState.docId)?.name;
  DrawStore.save(DrawState.docId, DrawState.scene, name);
  dPushVersion();
  const s = $d('#d-saved');
  if (s) s.textContent = T('savedAt') + ' ' + dTime(Date.now());
  const dot = $d('#d-dot');
  if (dot) dot.classList.remove('on');
  if (!silent) toast(T('saved'));
}

function dMarkDirty() {
  const dot = $d('#d-dot');
  if (dot) dot.classList.add('on');
  clearTimeout(dMarkDirty._t);
  const status = $d('#d-saved');
  if (status) status.textContent = DLang === 'zh' ? '等待保存…' : 'Unsaved changes';
  dMarkDirty._t = setTimeout(() => dSave(true), 1600);
}

async function dInlineImages(svgStr) {
  const urls = Array.from(new Set(Array.from(svgStr.matchAll(/href="(\/static\/[^"]+)"/g)).map((m) => m[1])));
  for (const u of urls) {
    try {
      const res = await fetch(u);
      const blob = await res.blob();
      const data = await new Promise((resolve, reject) => {
        const fr = new FileReader();
        fr.onload = () => resolve(fr.result);
        fr.onerror = reject;
        fr.readAsDataURL(blob);
      });
      svgStr = svgStr.split(u).join(data);
    } catch (e) { /* 单张失败不阻断 */ }
  }
  return svgStr;
}

function dName() { const el = $d('#d-name'); return (el && el.value.trim()) || 'figure'; }

async function dExportSvg(box, widthIn, transparent = false) {
  let s = await dInlineImages(DrawCore.sceneToSvg(DrawState.scene, { transparent, box }));
  if (widthIn) {
    const area = box || DrawState.scene.canvas;
    const mm = widthIn * 25.4;
    s = s.replace(/width="[^"]+" height="[^"]+"/,
      'width="' + mm.toFixed(3) + 'mm" height="' + (mm * area.h / area.w).toFixed(3) + 'mm"');
  }
  dDownload(dName() + '-' + dStamp() + '.svg', new Blob([s], { type: 'image/svg+xml;charset=utf-8' }));
  toast('SVG');
}

async function dExportPng(width) {
  const s = await dInlineImages(DrawCore.sceneToSvg(DrawState.scene, { background: true }));
  const url = URL.createObjectURL(new Blob([s], { type: 'image/svg+xml;charset=utf-8' }));
  const img = new Image();
  img.onload = () => {
    const c = DrawState.scene.canvas;
    const k = (width || 2400) / c.w;
    const cv = document.createElement('canvas');
    cv.width = Math.round(c.w * k);
    cv.height = Math.round(c.h * k);
    const ctx = cv.getContext('2d');
    ctx.fillStyle = '#fff';
    ctx.fillRect(0, 0, cv.width, cv.height);
    ctx.drawImage(img, 0, 0, cv.width, cv.height);
    cv.toBlob((b) => dDownload(dName() + '-' + dStamp() + '.png', b));
    URL.revokeObjectURL(url);
  };
  img.onerror = () => toast('PNG failed', true);
  img.src = url;
}

function dPreview() {
  const wrap = document.createElement('div');
  wrap.className = 'd-pmask';
  wrap.innerHTML = '<div class="d-pbox"><div class="d-pbar"><span>' + dEsc(dName()) + ' · ' + T('previewHint') +
    '</span><button class="d-px">✕</button></div>' +
    '<img src="' + DrawCore.thumbSvg(DrawState.scene) + '" alt="preview"></div>';
  document.body.appendChild(wrap);
  const close = () => { wrap.remove(); document.removeEventListener('keydown', esc); };
  const esc = (e) => { if (e.key === 'Escape') close(); };
  wrap.addEventListener('click', (e) => { if (e.target === wrap || e.target.classList.contains('d-px')) close(); });
  document.addEventListener('keydown', esc);
}

/* ============================== 视图：列表 ============================== */

Pages.figlab = function (view, sub, id) {
  const m = (location.hash || '').match(/#\/figlab\/e\/([\w-]+)/);
  const docId = id || (m && m[1]);
  setTitle(DLang === 'zh' ? '插图排版' : 'Figure layout',
    '<a href="#/">' + (DLang === 'zh' ? '概览' : 'Home') + '</a> / Figure', 'figures');
  if (docId) { renderEditor(view, docId); return; }
  /* 从「数据作图」点拼版过来：新建一张画布，把缩略图作为可缩放的 SVG 对象放进去。 */
  const handoffRaw = sessionStorage.getItem('kunai.figlab.handoff');
  if (handoffRaw) {
    try {
      const h = JSON.parse(handoffRaw);
      const s = DrawCore.blank('combo');
      s.objects.push({ id: DrawCore.uid(), type: 'svg', x: 60, y: 70, w: 460, h: 288,
        svg: h.svg, viewBox: '0 0 160 100', z: 10 });
      s.objects.push({ id: DrawCore.uid(), type: 'text', x: 420, y: 400, text: h.name || '统计图',
        size: 14, stroke: '#233249', z: 20 });
      const nd = DrawStore.create(DLang === 'zh' ? '拼版 · ' + (h.name || '统计图') : 'Combo · ' + (h.name || 'chart'), s);
      sessionStorage.removeItem('kunai.figlab.handoff');
      location.hash = '#/figlab/e/' + nd.id;
      return;
    } catch (e) { sessionStorage.removeItem('kunai.figlab.handoff'); }
  }
  renderList(view);
};

/* 列表页图标：线稿，跟随 currentColor。不用 emoji，emoji 在不同系统上大小和颜色都不一样。 */
const FL_ICO = {
  star: '<path d="m12 3 2.8 5.8 6.4.9-4.6 4.5 1.1 6.4-5.7-3-5.7 3 1.1-6.4-4.6-4.5 6.4-.9z"/>',
  focus: '<path d="M3 9V4h5m8 0h5v5M3 15v5h5m8 0h5v-5"/>',
  restore: '<path d="M8 4v5H3m18 0h-5V4M8 20v-5H3m18 0h-5v5"/>',
  list: '<path d="M9 6h12M9 12h12M9 18h12M3 6h1m-1 6h1m-1 6h1"/>',
  grid: '<path d="M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z"/>',
  lock: '<rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3M12 14v3"/>',
  unlock: '<rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0M12 14v3"/>',
  shapes: '<path d="M3 3h12v12H3z"/><circle cx="15" cy="15" r="6"/>',
  arrow: '<path d="M4 20 20 4M9 4h11v11"/>',
  save: '<path d="M4 3h13l4 4v14H3V3zM8 3v6h8V3M7 21v-8h10v8"/>',
  export: '<path d="M12 3v13m-5-5 5 5 5-5M4 16v5h16v-5"/>',
  history: '<path d="M3 5v5h5M3 10a9 9 0 1 1 2 8M12 7v5l3 2"/>',
  ruler: '<path d="M2 16 16 2l6 6L8 22zM6 12l3 3m1-7 3 3m1-7 3 3"/>',
  text: '<path d="M4 7V4h16v3M12 4v16M8 20h8"/>',
  undo: '<path d="m8 5-5 5 5 5M3 10h11a6 6 0 0 1 6 6v3"/>',
  redo: '<path d="m16 5 5 5-5 5M21 10H10a6 6 0 0 0-6 6v3"/>',
  align: '<path d="M3 3v18M7 5h13v5H7zM7 14h8v5H7z"/>',
  flipH: '<path d="M12 3v18M9 5 2 19h7zM15 5l7 14h-7z"/>',
  flipV: '<path d="M3 12h18M5 9l14-7v7zM5 15l14 7v-7z"/>',
  grey: '<circle cx="12" cy="12" r="9"/><path fill="currentColor" d="M12 3a9 9 0 0 0 0 18Z"/>',
  group: '<path d="M3 3h11v11H3zM10 14v7h11V10h-7"/>',
  ungroup: '<path d="M2 2h8v8H2zM14 14h8v8h-8zM15 5h4v4M5 15v4h4"/>',
  del: '<path d="M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7"/>',
  upload: '<path d="M12 16V3m-5 5 5-5 5 5M4 15v6h16v-6"/>',
  blank: '<rect x="4" y="5" width="16" height="14" rx="1.5"/><path d="M12 9.5v5M9.5 12h5"/>',
  tpl: '<rect x="4" y="4" width="7" height="7" rx="1"/><rect x="13" y="4" width="7" height="7" rx="1"/>' +
    '<rect x="4" y="13" width="16" height="7" rx="1"/>',
  combo: '<rect x="3.5" y="4" width="8" height="7" rx="1"/><rect x="12.5" y="4" width="8" height="7" rx="1"/>' +
    '<rect x="3.5" y="13" width="8" height="7" rx="1"/><rect x="12.5" y="13" width="8" height="7" rx="1"/>' +
    '<path d="M5.5 9.5l2-2.5 2 1.5M14.5 9.5v-2M16.5 9.5V6M18.5 9.5V8"/>',
  poster: '<rect x="5" y="3" width="14" height="18" rx="1"/><path d="M8 6.5h8M8 10h3.5M12.5 10H16M8 13.5h3.5M12.5 13.5H16M8 17h3.5"/>',
  check: '<path d="M5 12.5l4 4 10-10"/><rect x="3" y="3" width="18" height="18" rx="2" opacity=".35"/>',
};
function flIco(k) {
  return '<svg class="fl-ico" viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" ' +
    'stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + FL_ICO[k] + '</svg>';
}

/* 模板缩略图构建一次就够：build() 每次都会生成新 uid，但缩略图只看形状 */
let _flThumbs = null;
function flTplThumbs() {
  if (_flThumbs) return _flThumbs;
  _flThumbs = {};
  DrawCore.TEMPLATES.forEach((t) => {
    try { _flThumbs[t.id] = (DrawCore.contentThumbSvg || DrawCore.thumbSvg)(t.build()); } catch (e) { _flThumbs[t.id] = ''; }
  });
  return _flThumbs;
}
let flCat = 'all';
let flPending = null;

function flTemplateCard(template, card) {
  const label = (DLang === 'zh' ? '预览 ' : 'Preview ') + template.zh;
  return '<div class="fl-template">' + card +
    '<button type="button" data-preview-template="' + template.id + '" aria-label="' + dEsc(label) + '">' +
    ic('eye', 16) + '</button></div>';
}

function flPreviewTemplate(id, apply) {
  const template = DrawCore.TEMPLATES.find(t => t.id === id);
  if (!template) return;
  const scene = template.build();
  const zh = DLang === 'zh';
  const inserting = !!$d('#d-svg');
  const action = inserting ? (zh ? '插入当前画布' : 'Insert into canvas') : (zh ? '用此模板新建' : 'Create figure');
  const dialog = document.createElement('dialog');
  dialog.className = 'fl-preview';
  dialog.setAttribute('aria-labelledby', 'fl-preview-title');
  dialog.innerHTML = '<header><strong id="fl-preview-title">' + dEsc(template.zh) + '</strong>' +
    '<button aria-label="' + (zh ? '关闭' : 'Close') + '" data-close>×</button></header>' +
    '<div class="fl-sheet"><img alt="" src="' + DrawCore.thumbSvg(scene) + '"></div>' +
    '<footer><div><b>' + dEsc(template.note) + '</b><small>' + scene.canvas.w + ' × ' + scene.canvas.h +
    ' px · ' + scene.objects.length + ' ' + T('stateObjs') + '</small></div>' +
    '<button data-use>' + action + '</button></footer>';
  $d('#view').appendChild(dialog);
  dialog.onkeydown = e => e.stopPropagation();
  dialog.onclose = () => dialog.remove();
  dialog.onclick = e => {
    if (e.target === dialog || e.target.closest('[data-close]')) dialog.close();
    if (e.target.closest('[data-use]')) {
      dialog.close();
      apply(template, scene);
    }
  };
  dialog.showModal();
}

function renderList(view) {
  const zh = DLang === 'zh';
  const docs = DrawStore.list();
  const nTpl = DrawCore.TEMPLATES.length;
  const sizeOf = (d) => {
    const c = (d.scene && d.scene.canvas) || {};
    return (c.w || DrawCore.W) + '×' + (c.h || DrawCore.H);
  };
  const cards = docs.map((d) =>
    '<div class="d-card" data-id="' + d.id + '" tabindex="0" role="button" aria-label="' +
      dEsc((zh ? '打开 ' : 'Open ') + d.name) + '">' +
    '<div class="d-card-thumb"><img loading="lazy" src="' + DrawCore.thumbSvg(d.scene) + '" alt=""></div>' +
    '<div class="d-card-meta"><b>' + dEsc(d.name) + '</b><span class="d-card-sub">' +
      '<span>' + (d.scene.objects || []).length + ' ' + T('stateObjs') + '</span>' +
      '<span>' + sizeOf(d) + '</span>' +
      '<span>' + dTime(d.updated) + '</span></span></div>' +
    '<div class="d-card-ops">' +
    '<button data-op="submit" title="' + (zh ? '投稿' : 'Submit') + '" aria-label="' + (zh ? '投稿' : 'Submit') + '">' + ic('upload', 15) + '</button>' +
    '<button data-op="rename"' + tip('rename') + ' aria-label="' + T('rename') + '">✎</button>' +
    '<button data-op="dup"' + tip('dup') + ' aria-label="' + T('dup') + '">⧉</button>' +
    '<button data-op="del"' + tip('del') + ' aria-label="' + T('del') + '">✕</button></div></div>').join('');

  const mode = (id, ico, title, desc, extra) =>
    '<button class="fl-mode' + (extra || '') + '" id="' + id + '" type="button">' +
    '<span class="fl-mode-ico">' + flIco(ico) + '</span>' +
    '<span class="fl-mode-t">' + title + '</span>' +
    '<span class="fl-mode-d">' + desc + '</span></button>';

  view.innerHTML =
  '<div class="fl-page">' +
    '<section class="fl-start" aria-labelledby="fl-start-h">' +
      '<div class="fl-hero"><div class="fl-start-copy">' +
        '<h2 id="fl-start-h">' + (zh ? 'AI 科研绘图' : 'Create a scientific figure') + '</h2>' +
        '<form id="fl-compose"><textarea rows="2" maxlength="4000" aria-label="绘图提示词" placeholder="' +
        (zh ? '描述研究主题和图中元素，或粘贴参考图。例如，绘制从研究对象到结果报告的流程图。' : 'Describe a diagram, or paste a screenshot to redraw…') + '"></textarea>' +
        '<div class="fl-send">' + dReferenceControls() +
        '<button class="fl-generate" type="submit" data-send>' + ic('studio', 17) +
        (zh ? '生成可编辑草稿' : 'Generate draft') + '</button></div></form></div>' +
        '</div>' +
      '<div class="fl-modes">' +
        mode('d-new', 'blank', zh ? '空白画布' : 'Blank canvas', zh ? '自由绘制和标注' : 'Draw and annotate') +
        mode('d-from-tpl', 'tpl', zh ? '科研素材库' : 'Asset library',
          zh ? DrawAssets.items.length.toLocaleString() + ' 个图标 · ' + nTpl + ' 个模板' : 'Browse vectors and layouts') +
        mode('d-combo', 'combo', zh ? '数据图拼版' : 'Combine charts', zh ? '从数据作图选图' : 'Choose charts') +
        mode('d-new-poster', 'poster', zh ? '学术海报' : T('newPoster'), zh ? '三栏布局与结果图位' : 'Three-column poster') +
      '</div>' +
    '</section>' +
    '<nav class="fl-sections"><button data-section="mine">' + T('listTitle') + ' · ' + docs.length +
      '</button><button data-section="shelf">' + (zh ? '科研模板' : 'Templates') +
      '</button><button class="d-lang" id="d-lang2"' + tip('lang') + '>' + (zh ? '中文 / EN' : 'EN / 中文') + '</button></nav>' +

    '<section class="fl-shelf" aria-labelledby="fl-shelf-h">' +
      '<div class="fl-sec-head"><h3 id="fl-shelf-h">' + (zh ? '按用途选择' : 'Select by purpose') + '</h3>' +
        '<div class="fl-chips" role="tablist" id="fl-chips"></div>' +
        '<label class="fl-search">' + ic('search', 16) + '<input type="search" id="fl-tpl-find" placeholder="' +
          (zh ? '搜索模板、用途或模型' : 'Search templates') + '"></label></div>' +
      '<div class="fl-tpls" id="fl-tpls"></div>' +
    '</section>' +

    '<section class="fl-mine" hidden aria-labelledby="fl-mine-h">' +
      '<div class="fl-sec-head"><h3 id="fl-mine-h">' + (zh ? '最近编辑' : 'Recent') + '</h3>' +
        '<span class="fl-store">' + (zh ? '保存在此浏览器' : 'In this browser') + '</span>' +
        '<label class="fl-search">' + ic('search', 16) + '<input type="search" id="fl-find" placeholder="' +
          (zh ? '搜索插图名称' : 'Find a figure') + '"></label>' +
        '<select id="fl-order" aria-label="排序"><option value="recent">' + (zh ? '按修改时间' : 'Last edited') +
          '</option><option value="name">' + (zh ? '按名称' : 'Name') + '</option></select>' +
        '<div class="fl-views"><button data-view="grid" aria-label="' + (zh ? '网格视图' : 'Grid view') + '">' +
          flIco('grid') + '</button><button data-view="list" aria-label="' + (zh ? '列表视图' : 'List view') + '">' +
          flIco('list') + '</button></div></div>' +
      '<div id="fl-none" hidden>' + (zh ? '没有匹配的插图' : 'No matching figures') + '</div>' +
      '<div class="d-grid">' + cards +
        '<button class="d-card d-new" id="d-new2" type="button"><span class="d-plus">' + flIco('blank') + '</span>' +
        '<span class="d-new-t">' + (docs.length ? T('newDoc') : (zh ? '还没有插图，从空白画布开始' : 'No figures yet. Start with a blank canvas')) +
        '</span></button></div>' +
    '</section>' +

    '<a class="fl-next" href="#/figspec">' + flIco('check') +
      '<span><b>' + (zh ? '导出前做一次投稿体检' : 'Check before you submit') + '</b>' +
      '<span>' + (zh ? '换算栏宽与字号、检查配色在黑白打印下能否分清、实测导出图的 dpi。'
        : 'Column width and font size, grayscale legibility, measured export dpi.') + '</span></span></a>' +
  '</div>';

  const go = (d) => { location.hash = '#/figlab/e/' + d.id; };
  const form = $d('#fl-compose');
  const reference = {};
  const promptField = form.querySelector('textarea');
  dBindReference(form, reference);
  promptField.onkeydown = ev => {
    if ((ev.ctrlKey || ev.metaKey) && ev.key === 'Enter') form.requestSubmit();
  };
  form.onsubmit = ev => {
    ev.preventDefault();
    const draft = promptField.value.trim();
    if (form.querySelector('[data-send]').disabled) return;
    if (!draft && !reference.screenshot) { promptField.focus(); return; }
    const doc = DrawStore.create(draft.slice(0, 32) || (zh ? '截图重绘' : 'Redraw'));
    flPending = { docId: doc.id, draft, screenshot: reference.screenshot || '' };
    go(doc);
  };
  const selectSection = tab => {
    view.dataset.figSection = tab;
    $$d('.fl-sections [data-section]').forEach(b => b.classList.toggle('on', b.dataset.section === tab));
    $d('.fl-shelf').hidden = tab !== 'shelf';
    $d('.fl-mine').hidden = tab !== 'mine';
  };
  $$d('.fl-sections [data-section]').forEach(b => { b.onclick = () => selectSection(b.dataset.section); });
  selectSection(view.dataset.figSection || (docs.length ? 'mine' : 'shelf'));
  const updateFiles = () => {
    const keyword = $d('#fl-find').value.trim().toLowerCase();
    const ordered = $d('#fl-order').value === 'name' ?
      docs.slice().sort((a, b) => a.name.localeCompare(b.name, DLang)) : docs;
    const rows = $$d('.d-card[data-id]', view);
    const order = new Map(ordered.map((doc, i) => [doc.id, i]));
    rows.forEach(row => {
      row.hidden = !row.querySelector('b').textContent.toLowerCase().includes(keyword);
      row.style.order = order.get(row.dataset.id);
    });
    $d('#fl-none').hidden = !keyword || rows.some(row => !row.hidden);
    $d('#d-new2').hidden = !!keyword;
    $d('#d-new2').style.order = rows.length;
  };
  $d('#fl-find').oninput = updateFiles;
  $d('#fl-order').onchange = updateFiles;
  const setView = mode => {
    view.dataset.figView = mode;
    $d('.fl-mine .d-grid').classList.toggle('fl-list', mode === 'list');
    $$d('.fl-views button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.view === mode)));
  };
  setView(view.dataset.figView || 'grid');
  $$d('.fl-views button').forEach(b => { b.onclick = () => setView(b.dataset.view); });
  $d('#d-new').onclick = () => go(DrawStore.create());
  const tplBtn = $d('#d-from-tpl');
  if (tplBtn) tplBtn.onclick = () => dLibraryDialog({ mode: 'newdoc', tab: 'all' });
  const comboBtn = $d('#d-combo');
  if (comboBtn) comboBtn.onclick = () => { location.hash = '#/figures'; };
  const posterBtn = $d('#d-new-poster');
  if (posterBtn) posterBtn.onclick = () => {
    const n = (DLang === 'zh' ? '海报 ' : 'Poster ') + (DrawStore.list().length + 1);
    go(DrawStore.create(n, DrawCore.buildPoster({ lang: DLang })));
  };
  $d('#d-new2').onclick = () => go(DrawStore.create());
  $d('#d-lang2').onclick = () => { DLang = DLang === 'zh' ? 'en' : 'zh'; localStorage.setItem('kunai.draw.lang', DLang); renderList(view); };

  /* 模板货架：分类就地筛选，点缩略图直接新建 */
  const paintShelf = () => {
    const chips = $d('#fl-chips'), box = $d('#fl-tpls');
    if (!chips || !box) return;
    chips.innerHTML = D_TPL_CATS.map((c2) => {
      const n = c2.id === 'all' ? nTpl : DrawCore.TEMPLATES.filter((t) => t.cat === c2.id).length;
      return '<button type="button" role="tab" data-flcat="' + c2.id + '" aria-selected="' + (flCat === c2.id) + '"' +
        (flCat === c2.id ? ' class="on"' : '') + '>' + c2.zh + '<i>' + n + '</i></button>';
    }).join('');
    const th = flTplThumbs();
    const keyword = $d('#fl-tpl-find').value.trim().toLowerCase();
    const list = DrawCore.TEMPLATES.filter(t => (flCat === 'all' || t.cat === flCat) &&
      (t.zh + t.note + t.id).toLowerCase().includes(keyword));
    box.innerHTML = list.map((t) => {
      const parts = String(t.zh).split(' · ');
      return flTemplateCard(t, '<button type="button" class="fl-tpl" data-fltpl="' + t.id + '" title="' + dEsc(t.note || '') + '">' +
        '<span class="fl-tpl-img"><img src="' + th[t.id] + '" alt="" loading="lazy"></span>' +
        '<span class="fl-tpl-t">' + dEsc(parts[1] || parts[0]) + '</span>' +
        '<span class="fl-tpl-c">' + dEsc(t.note) + '</span></button>');
    }).join('') || '<p class="fl-no-match">' + (zh ? '当前分类没有匹配的模板' : 'No matching templates') + '</p>';
  };
  $d('#fl-tpl-find').oninput = paintShelf;
  paintShelf();
  const shelf = $d('.fl-shelf');
  if (shelf) shelf.onclick = (ev) => {
    const preview = ev.target.closest('[data-preview-template]');
    if (preview) {
      flPreviewTemplate(preview.dataset.previewTemplate, (t, scene) => go(DrawStore.create(t.zh, scene)));
      return;
    }
    const c = ev.target.closest('[data-flcat]');
    if (c) { flCat = c.getAttribute('data-flcat'); paintShelf(); return; }
    const b = ev.target.closest('[data-fltpl]');
    if (!b) return;
    const t = DrawCore.TEMPLATES.find((x) => x.id === b.getAttribute('data-fltpl'));
    if (t) go(DrawStore.create(t.zh, t.build()));
  };

  $$d('.d-card[data-id]').forEach((card) => {
    const id = card.getAttribute('data-id');
    card.onkeydown = (e) => {
      if ((e.key === 'Enter' || e.key === ' ') && e.target === card) { e.preventDefault(); go(DrawStore.get(id)); }
    };
    card.onclick = (e) => {
      const op = e.target.closest('[data-op]');
      if (!op) { go(DrawStore.get(id)); return; }
      e.stopPropagation();
      const act = op.getAttribute('data-op');
      const doc = DrawStore.get(id);
      if (act === 'submit') { submitFigure(id); return; }
      if (act === 'rename') {
        const n = prompt(T('rename'), doc.name);
        if (n && n.trim()) { DrawStore.rename(id, n.trim()); renderList(view); }
      } else if (act === 'dup') {
        DrawStore.duplicate(id); renderList(view);
      } else if (act === 'del') {
        if (confirm(T('confirmDel'))) { DrawStore.remove(id); renderList(view); }
      }
    };
  });
}

/* ============================== 视图：编辑器 ============================== */

function submitFigure(id) {
  location.hash = '#/opentools?kind=figlab&submit=1&doc=' + encodeURIComponent(id);
}

function dStarredAssets() {
  try {
    const ids = JSON.parse(localStorage.getItem('kunai.draw.stars') || '[]');
    if (Array.isArray(ids)) return new Set(ids.filter(id => typeof id === 'string'));
  } catch (e) { /* 浏览器禁用存储 */ }
  return new Set();
}

function dStarCard(asset, card, stars) {
  const name = DLang === 'zh' ? asset.zh : asset.en || asset.zh;
  return '<div class="d-asset-card">' + card +
    '<button class="d-star" data-star="' + dEsc(asset.id) + '" aria-pressed="' + stars.has(asset.id) +
    '" aria-label="' + (DLang === 'zh' ? '收藏 ' : 'Favorite ') + dEsc(name) + '">' + flIco('star') + '</button></div>';
}

function dToggleStar(button) {
  const id = button.dataset.star;
  const stars = dStarredAssets();
  if (stars.has(id)) stars.delete(id);
  else stars.add(id);
  try {
    localStorage.setItem('kunai.draw.stars', JSON.stringify([...stars]));
  } catch (e) {
    toast(DLang === 'zh' ? '浏览器无法保存收藏' : 'Unable to save favorites', true);
    return;
  }
  $$d('.d-star').filter(b => b.dataset.star === id).forEach(b => b.setAttribute('aria-pressed', String(stars.has(id))));
  $d('#d-library')?.dispatchEvent(new Event('starschange'));
}

function dWireShelf(openSide, closeOverlay) {
  const zh = DLang === 'zh';
  const input = $d('#d-search');
  const filters = $d('#d-filters');
  const results = $d('#d-results');
  const library = $d('#d-library');
  const sets = [
    [zh ? '细胞与细胞器' : 'Cells', ['cell_generic', 'mitochondrion', 'nucleus', 'x_celltype_neuron', 'x_celltype_macrophage', 'rbc']],
    [zh ? '人体与组织' : 'Anatomy', ['kidney', 'x_anatomy_heart', 'x_anatomy_lung', 'glomerulus', 'podocyte', 'x_anatomy_brain']],
    [zh ? '免疫细胞' : 'Immune cells', ['x_celltype_tcell', 'x_celltype_bcell', 'x_celltype_neutrophil']],
    [zh ? '实验器皿' : 'Labware', ['x_labobj_beaker', 'x_labobj_flask', 'x_labobj_testtube']],
    [zh ? '分子与结构' : 'Molecules', ['dna', 'antibody', 'cell_membrane', 'protein', 'mrna', 'channel']],
    [zh ? '研究流程' : 'Study', ['flow_patient', 'flow_sample', 'flow_assay', 'flow_model', 'flow_validate', 'flow_report']],
  ];
  const styles = [['schematic', zh ? '淡彩' : 'Soft'], ['line', zh ? '线稿' : 'Line'], ['contrast', zh ? '高对比' : 'Bold']];
  const categories = D_TPL_CATS.map(cat => [cat.id, cat.zh]);
  const state = {
    assets: { filter: 'schematic', query: '', source: 'browse', category: 'all' },
    templates: { filter: 'all', query: '' },
  };
  let tab = 'assets';
  let limit = 36;
  const sources = $d('#d-sources');
  const category = $d('#d-category');
  category.innerHTML = '<option value="all">' + (zh ? '全部分类' : 'All categories') + '</option>' +
    DrawAssets.cats.map(c => '<option value="' + dEsc(c.id) + '">' + dEsc(zh ? c.zh : c.en || c.zh) + '</option>').join('');
  const canvasIds = () => [...new Set(DrawState.scene.objects.filter(o => o.type === 'icon' && !o.src).map(o => o.asset))];
  let canvasKey = '';
  let stars = dStarredAssets();
  const grid = assets => '<div class="d-gallery">' + assets.map(a => {
    const title = dEsc(zh ? a.zh : a.en || a.zh);
    return dStarCard(a, '<button type="button" draggable="true" data-icon="' + a.id + '" title="' + title + '">' +
      dAssetSvg(a, 66) + '<span>' + title + '</span></button>', stars);
  }).join('') + '</div>';

  function render(reset = true) {
    if (reset) { limit = 36; results.scrollTop = 0; }
    const { query, filter } = state[tab];
    const keyword = query.trim().toLowerCase();
    const templates = tab === 'templates';
    const browse = state.assets.source === 'browse';
    sources.hidden = templates;
    filters.hidden = !templates && !browse;
    category.hidden = templates || !browse;
    $$d('[data-source]', sources).forEach(b => b.setAttribute('aria-pressed', String(b.dataset.source === state.assets.source)));
    filters.innerHTML = (templates ? categories : styles).map(([id, name]) =>
      '<button data-filter="' + id + '" aria-pressed="' + (id === filter) + '">' + name + '</button>').join('');
    let html = '';
    if (templates) {
      const thumbs = flTplThumbs();
      html = DrawCore.TEMPLATES.filter(t => (filter === 'all' || filter === t.cat) &&
        (t.zh + t.note + t.id).toLowerCase().includes(keyword)).map(t =>
        flTemplateCard(t, '<button class="d-layout-card" draggable="true" data-layout="' + t.id + '"><img draggable="false" loading="lazy" src="' + thumbs[t.id] +
        '" alt=""><span>' + dEsc(t.zh) + '</span></button>')).join('');
    } else if (!browse || keyword || state.assets.category !== 'all') {
      let matches;
      if (browse) {
        matches = DrawAssets.search(keyword, state.assets.category).filter(a => (a.style || 'line') === filter);
      } else {
        const onCanvas = state.assets.source === 'canvas';
        const ids = onCanvas ? canvasIds() : [...stars].reverse();
        if (onCanvas) canvasKey = ids.join(',');
        const known = new Map(DrawAssets.search(keyword, 'all').map(a => [a.id, a]));
        matches = ids.map(id => known.get(id)).filter(Boolean);
        if (!keyword && !matches.length) {
          const hint = onCanvas ? (zh ? '插入图标后，可在这里重复使用。' : 'Icons on the canvas appear here.') :
            (zh ? '点击素材角上的星标，即可在这里找到它。' : 'Star an icon to save it here.');
          html = '<p class="d-empty">' + hint + '</p>';
        }
      }
      if (matches.length) html = '<h4>' + (zh ? matches.length + ' 个素材' : matches.length + ' icons') + '</h4>' + grid(matches.slice(0, limit));
      if (matches.length > limit) html += '<button id="d-more-icons">' + (zh ? '显示更多' : 'Load more') + '</button>';
    } else {
      const prefix = filter === 'line' ? '' : 'aig_' + filter + '_';
      html = sets.map(([title, ids]) => '<h4>' + title + '</h4>' +
        grid(ids.map(id => DrawAssets.byId(prefix + id)).filter(Boolean))).join('');
    }
    results.innerHTML = html || '<div class="d-empty">' + (zh ? '没有匹配项，试试其他关键词' : 'No matches') + '</div>';
  }

  function show(name) {
    $d('#d-aipanel')?.remove();
    tab = name;
    $d('#d-left').dataset.tab = tab;
    for (const key of ['assets', 'templates', 'imports']) {
      $d('#d-' + key).setAttribute('aria-pressed', String(key === tab));
    }
    library.hidden = tab === 'imports';
    $d('#d-uploads').hidden = !library.hidden;
    if (library.hidden) return;
    const templates = tab === 'templates';
    $d('#d-shelf-title').textContent = templates ? (zh ? '插入模板' : 'Layouts') : (zh ? '科研素材' : 'Illustrations');
    $d('#d-tplopen').hidden = !templates;
    $d('#d-libopen').hidden = templates;
    input.placeholder = templates ? (zh ? '搜索流程、机制、拼版' : 'Find a template') :
      (zh ? '搜索细胞、器官、分子…' : 'Search scientific icons');
    input.value = state[tab].query;
    render();
  }
  show(tab);
  sources.onclick = e => {
    const btn = e.target.closest('[data-source]');
    if (!btn || btn.dataset.source === state.assets.source) return;
    state.assets.source = btn.dataset.source;
    state.assets.query = input.value = '';
    render();
  };
  category.onchange = () => { state.assets.category = category.value; render(); };
  library.addEventListener('starschange', () => {
    stars = dStarredAssets();
    if (tab === 'assets' && state.assets.source === 'stars') render(false);
  });
  library.addEventListener('layerschange', () => {
    if (tab === 'assets' && state.assets.source === 'canvas' && canvasIds().join(',') !== canvasKey) render(false);
  });
  for (const name of ['assets', 'templates', 'imports']) {
    $d('#d-' + name).onclick = () => {
      if (name === tab && !$d('#d-aipanel') && !$d('#d-body').classList.contains('no-l')) {
        $d('#d-hide-l').click();
        return;
      }
      openSide();
      show(name);
    };
  }
  $d('#d-ai').onclick = () => {
    openSide();
    dAiPanelToggle();
  };
  filters.onclick = ev => {
    const btn = ev.target.closest('[data-filter]');
    if (!btn) return;
    state[tab].filter = btn.dataset.filter;
    render();
  };
  input.oninput = () => { state[tab].query = input.value; render(); };
  results.ondragstart = ev => {
    const btn = ev.target.closest('[data-icon], [data-layout]');
    if (!btn) { ev.preventDefault(); return; }
    if (btn.dataset.layout) ev.dataTransfer.setData('application/x-kunai-layout', btn.dataset.layout);
    else ev.dataTransfer.setData('application/x-kunai-icon', btn.dataset.icon);
    ev.dataTransfer.effectAllowed = 'copy';
  };
  results.onclick = ev => {
    const btn = ev.target.closest('button');
    if (!btn) return;
    if (btn.id === 'd-more-icons') { limit += 36; render(false); return; }
    if (btn.dataset.star) return dToggleStar(btn);
    if (btn.dataset.previewTemplate) {
      flPreviewTemplate(btn.dataset.previewTemplate, (t, scene) => {
        closeOverlay();
        dInsertTemplate(scene);
      });
      return;
    }
    closeOverlay();
    if (btn.dataset.icon) dInsertAsset(btn.dataset.icon);
    if (btn.dataset.layout) {
      const t = DrawCore.TEMPLATES.find(item => item.id === btn.dataset.layout);
      if (t) dInsertTemplate(t.build());
    }
  };
}

function renderEditor(view, docId) {
  const doc = DrawStore.get(docId);
  if (!doc) { location.hash = '#/figlab'; return; }
  if (DrawState.docId !== docId || !DrawState.ai) {
    DrawState.ai = { msgs: [], busy: false, draft: '', screenshot: '' };
  }
  DrawState.docId = docId;
  DrawState.scene = DrawCore.clone(doc.scene);
  if (!DrawState.scene.canvas) DrawState.scene.canvas = { w: DrawCore.W, h: DrawCore.H, bg: '#ffffff' };
  DrawState.sel = [];
  DrawState.tool = null;
  DrawState.history = [JSON.stringify(DrawState.scene)];
  DrawState.future = [];
  view.dataset.figSection = 'mine';
  const zh = DLang === 'zh';
  const c = DrawState.scene.canvas;
  const rail = (id, icon, name) => '<button id="d-' + id + '" title="' + name + '">' + icon +
    '<span>' + name + '</span></button>';
  const action = (id, icon, name) => '<button class="d-tool" id="d-' + id + '"' + tip(name) + '>' +
    icon + '<span>' + name + '</span></button>';
  view.innerHTML =
  '<div class="dapp">' +
    '<header class="dapp-top">' +
      '<a class="dapp-back" id="d-exit" href="#/figlab"' + tip('back') + '>' +
        ic('arrowRight', 17) + '<b>kunai</b><span>' + (zh ? '我的插图' : 'My figures') + '</span></a>' +
      '<input id="d-name" class="dapp-name" aria-label="' + T('namePh') + '" value="' + dEsc(doc.name) +
        '" placeholder="' + T('namePh') + '">' +
      '<button class="dapp-more" id="d-more" aria-label="菜单 / Menu">⋯</button>' +
      '<span class="d-dot" id="d-dot"></span>' +
      '<span class="dapp-saved" id="d-saved">' + T('savedAt') + ' ' + dTime(doc.updated) + '</span>' +
      '<span class="dapp-grow"></span>' +
      '<button class="dapp-lang" id="d-lang"' + tip('lang') + '>' + (zh ? '中文 / EN' : 'EN / 中文') + '</button>' +
      '<button class="dapp-btn" id="d-history"' + tip(zh ? '版本历史' : 'Version history') + '>' + flIco('history') + '</button>' +
      '<button class="dapp-btn" id="d-focus" aria-pressed="false">' + flIco('focus') + (zh ? '专注' : 'Focus') + '</button>' +
      '<button class="dapp-btn" id="d-preview"' + tip('preview') + '>' + ic('eye', 17) + T('preview') + '</button>' +
      '<button class="dapp-btn" id="d-save"' + tip('save') + '>' + flIco('save') + T('save') + '</button>' +
      '<button class="dapp-btn" id="d-submit">' + ic('upload', 16) + (zh ? '投稿' : 'Submit') + '</button>' +
      '<button class="dapp-btn primary" id="d-export"' + tip('export') + '>' + flIco('export') + T('export') + '</button>' +
    '</header>' +
    '<div class="dapp-body" id="d-body">' +
      '<nav class="d-dock" aria-label="' + (zh ? '创作工具' : 'Create') + '">' +
        rail('assets', ic('cell', 21), zh ? '素材' : 'Icons') +
        rail('templates', flIco('tpl'), zh ? '模板' : 'Layouts') +
        rail('imports', flIco('upload'), zh ? '上传' : 'Upload') +
        rail('ai', ic('studio', 21), zh ? 'AI 绘图' : 'AI') +
        rail('chart', ic('figures', 21), zh ? '图表' : 'Chart') +
        rail('table', ic('chartGrid', 21), T('table')) +
      '</nav>' +
      '<aside class="dapp-left" id="d-left">' +
        '<div class="d-leftmain">' +
          '<section id="d-library"><div class="d-panel-title"><b id="d-shelf-title"></b>' +
            '<button id="d-libopen">' + (zh ? '全部素材' : 'Browse all') + ic('arrowUpRight', 14) + '</button>' +
            '<button id="d-tplopen" hidden>' + (zh ? '全部模板' : 'Browse all') + ic('arrowUpRight', 14) + '</button></div>' +
            '<label class="fl-search">' + ic('search', 16) + '<input id="d-search" type="search"></label>' +
            '<div id="d-sources">' +
              '<button data-source="browse">' + (zh ? '浏览' : 'Browse') + '</button>' +
              '<button data-source="canvas">' + (zh ? '本图素材' : 'In use') + '</button>' +
              '<button data-source="stars">' + flIco('star') + (zh ? '收藏' : 'Saved') + '</button></div>' +
            '<select id="d-category" aria-label="' + (zh ? '素材分类' : 'Category') + '"></select>' +
            '<div id="d-filters"></div><div id="d-results"></div></section>' +
          '<section id="d-uploads" hidden><div class="d-panel-title"><b>' + (zh ? '我的素材' : 'Uploads') + '</b></div>' +
            '<button class="d-import" id="d-libadd">' + flIco('upload') + (zh ? '导入 SVG / PNG' : 'Import SVG / PNG') + '</button>' +
            '<p class="d-note">' + (zh ? '素材保存在本机浏览器，点击即可插入画布。' : 'Stored in this browser. Click to insert.') +
            '</p><div id="d-lib"></div></section>' +
        '</div><div class="d-aislot" id="d-aihost"></div>' +
      '</aside>' +
      '<button class="d-handle d-handle-l" id="d-hide-l" type="button"></button>' +
      '<main class="dapp-mid">' +
        '<div class="dapp-tools">' +
          ['undo', 'redo'].map(k => '<button class="d-tool" id="d-' + k + '"' + tip(k) + '>' + flIco(k) + '</button>').join('') +
          '<span class="d-sep"></span>' +
          action('tool-text', flIco('text'), zh ? '文字' : 'Text') +
          action('arrow', flIco('arrow'), zh ? '箭头' : 'Arrow') +
          action('insert', flIco('shapes'), zh ? '形状与线条' : 'Shapes & lines') +
          '<span class="d-sep"></span>' +
          ['align', 'flipH', 'flipV', 'grey', 'group', 'ungroup', 'del'].map(k =>
            '<button class="d-tool selection" id="d-' + k + '"' + tip(k) + '>' + flIco(k) + '</button>').join('') +
        '</div>' +
        '<div class="dapp-stage" id="d-stage">' +
          '<div class="d-ruler d-ruler-t" id="d-ruler-t" hidden></div>' +
          '<div class="d-ruler d-ruler-l" id="d-ruler-l" hidden></div>' +
          '<svg id="d-svg" xmlns="http://www.w3.org/2000/svg"></svg></div>' +
        '<div class="dapp-status" id="d-status">' +
          '<div class="dstat-l">' +
            '<span class="dstat-txt" id="d-st-count">0</span>' +
            '<button class="dstat-btn" id="d-st-size" data-jstip="' +
              (DLang === 'zh' ? '画布尺寸 / 单位 / 背景' : 'Canvas size, units, background') + '">▭ ' +
              (DLang === 'zh' ? '画布尺寸' : 'Canvas size') + '</button>' +
            '<button class="dstat-btn" id="d-st-bg" data-jstip="' +
              (DLang === 'zh' ? '画布颜色' : 'Canvas color') + '"><i class="d-dotc" id="d-st-bgdot"></i>' +
              (DLang === 'zh' ? '画布颜色' : 'Canvas color') + '</button>' +
          '</div>' +
          '<div class="dstat-r">' +
            '<button class="dstat-ico" id="d-zout2" data-jstip="' + (DLang === 'zh' ? '缩小' : 'Zoom out') + '">−</button>' +
            '<input id="d-zslider" type="range" min="10" max="400" step="1" value="100">' +
            '<button class="dstat-ico" id="d-zin2" data-jstip="' + (DLang === 'zh' ? '放大' : 'Zoom in') + '">+</button>' +
            '<span class="dstat-txt" id="d-zlabel">100%</span>' +
            '<button class="dstat-ico" id="d-zfit2" data-jstip="' + (DLang === 'zh' ? '适应窗口' : 'Reset zoom') + '">⤢</button>' +
            '<button class="dstat-ico" id="d-grid2" data-jstip="' + (DLang === 'zh' ? '网格' : 'Show Grid') + '">▦</button>' +
            '<button class="dstat-ico" id="d-ruler2" data-jstip="' + (DLang === 'zh' ? '标尺' : 'Show Rulers') + '">' + flIco('ruler') + '</button>' +
            '<button class="dstat-ico" id="d-viewmenu" data-jstip="' + (DLang === 'zh' ? '更多视图选项' : 'More') + '">⋯</button>' +
          '</div>' +
        '</div>' +
        '<div class="d-cvbar" id="d-cvbar" hidden>' +
          '<span class="d-cvb-t">' + (DLang === 'zh' ? '画布' : 'Canvas') + '</span>' +
          '<select id="cb-preset"><option value="custom">' + (DLang === 'zh' ? '自定义' : 'Custom') + '</option>' +
            '<option value="16:9">16:9</option><option value="4:3">4:3</option>' +
            '<option value="1:1">1:1</option><option value="3:2">3:2</option></select>' +
          '<input id="cb-w" type="number" step="0.01" min="0.2">' +
          '<span class="d-cvb-u">W</span>' +
          '<input id="cb-h" type="number" step="0.01" min="0.2">' +
          '<span class="d-cvb-u">H</span>' +
          '<select id="cb-unit"><option value="in">in</option><option value="cm">cm</option>' +
            '<option value="mm">mm</option><option value="px">px</option></select>' +
          '<button class="dstat-btn" id="cb-bg"><i class="d-dotc" id="cb-bgdot"></i>' +
            (DLang === 'zh' ? '画布颜色' : 'Canvas color') + '</button>' +
          '<button class="d-cvb-ok" id="cb-apply">✓</button>' +
          '<button class="d-cvb-x" id="cb-cancel">✕</button>' +
        '</div>' +
      '</main>' +
      '<aside class="dapp-right">' +
        '<div class="d-inspector">' +
        '<div class="d-sec" id="d-canvas-options"><div class="d-sec-h">' + T('canvas') +
          ' <button class="d-editbtn" id="d-canvas-edit"' + tip('canvas') + '>' + ic('tune', 16) + '</button></div>' +
          '<div class="d-row"><label>' + T('ratio') + '</label><select id="d-ratio">' +
            '<option value="custom">' + (zh ? '自定义' : 'Custom') + '</option><option value="16:9">16:9</option>' +
            '<option value="4:3" selected>4:3</option><option value="1:1">1:1</option><option value="3:2">3:2</option></select></div>' +
          '<div class="d-grid2"><label>' + (zh ? '宽度 (px)' : 'Width (px)') + '<input id="d-cw" type="number" min="100" max="4000" value="' + c.w + '"></label>' +
          '<label>' + (zh ? '高度 (px)' : 'Height (px)') + '<input id="d-ch" type="number" min="100" max="4000" value="' + c.h + '"></label></div>' +
          '<div class="d-row"><label>' + T('bg') + '</label><input id="d-bg" type="color" value="' +
            (c.bg && c.bg !== 'transparent' ? c.bg : '#ffffff') + '">' +
            '<button class="d-mini" id="d-bgclear"' + tip('bgTransparent') + '>∅</button></div></div>' +
        '<div id="d-props"></div></div>' +
        '<div class="d-layers" id="d-layers"></div>' +
      '</aside>' +
      '<button class="d-handle d-handle-r" id="d-hide-r" type="button">▶</button>' +
    '</div>' +
  '</div>';

  const svg = $d('#d-svg');
  const applySize = () => {
    const c = DrawState.scene.canvas;
    svg.setAttribute('viewBox', '0 0 ' + c.w + ' ' + c.h);
    dZoom(null);
  };
  applySize();

  for (const dim of ['w', 'h']) {
    $d('#d-c' + dim).onchange = e => {
      const canvas = DrawState.scene.canvas;
      canvas[dim] = dClampNum(parseInt(e.target.value, 10), 100, 4000, canvas[dim]);
      applySize();
      dCommit();
    };
  }
  $d('#d-ratio').onchange = e => {
    if (e.target.value === 'custom') return;
    const [w, h] = e.target.value.split(':').map(Number);
    const canvas = DrawState.scene.canvas;
    canvas.h = Math.round(canvas.w * h / w);
    applySize();
    dCommit();
  };
  $d('#d-bg').oninput = e => { DrawState.scene.canvas.bg = e.target.value; dStageBg(); };
  $d('#d-bg').onchange = () => dCommit();
  $d('#d-bgclear').onclick = () => { DrawState.scene.canvas.bg = 'transparent'; dStageBg(); dCommit(); };
  $d('#d-name').onchange = () => dSave(true);

  $d('#d-lang').onclick = () => {
    dSave(true);   // 先落盘：切语言会重建界面，未保存的改动会被丢掉
    DLang = DLang === 'zh' ? 'en' : 'zh';
    localStorage.setItem('kunai.draw.lang', DLang);
    renderEditor(view, docId);
  };
  $d('#d-more').onclick = (e) => dFileMenu(e.currentTarget);
  $d('#d-history').onclick = dVersionDialog;
  $d('#d-preview').onclick = dPreview;
  $d('#d-save').onclick = () => dSave(false);
  $d('#d-submit').onclick = () => { dSave(true); submitFigure(DrawState.docId); };
  $d('#d-export').onclick = dExportDialog;
  $d('#d-exit').onclick = () => dSave(true);

  $d('#d-insert').onclick = (e) => dInsertMenu(e.currentTarget);
  $d('#d-chart').onclick = dChartDialog;
  $d('#d-table').onclick = dAddTable;
  $d('#d-arrow').onclick = () => {
    DrawState.tool = DrawState.tool?.arrow ? null : { kind: 'line', arrow: true };
    dToolbarState();
  };
  $d('#d-tool-text').onclick = dAddText;
  const toolbar = $d('.dapp-tools', view);
  const tooltip = document.createElement('div');
  tooltip.className = 'fl-tooltip';
  const hideTip = () => tooltip.remove();
  const showTip = e => {
    const target = e.target.closest('[data-jstip]');
    if (!target) return;
    const rect = target.getBoundingClientRect();
    tooltip.textContent = target.dataset.jstip;
    view.appendChild(tooltip);
    const left = rect.left + (rect.width - tooltip.offsetWidth) / 2;
    tooltip.style.left = Math.max(8, Math.min(left, innerWidth - tooltip.offsetWidth - 8)) + 'px';
    tooltip.style.top = rect.bottom + 7 + 'px';
  };
  for (const event of ['pointerover', 'focusin']) toolbar.addEventListener(event, showTip);
  for (const event of ['pointerout', 'focusout', 'scroll', 'click']) toolbar.addEventListener(event, hideTip);
  $d('#d-undo').onclick = dUndo;
  $d('#d-redo').onclick = dRedo;
  $d('#d-align').onclick = (e) => dAlignMenu(e.currentTarget);
  $d('#d-flipH').onclick = () => dFlip('h');
  $d('#d-flipV').onclick = () => dFlip('v');
  $d('#d-grey').onclick = dGrey;
  $d('#d-group').onclick = dGroup;
  $d('#d-ungroup').onclick = dUngroup;
  $d('#d-del').onclick = () => dObjAction('del');
  $d('#d-zin2').onclick = () => dZoom(DrawState.zoom * 1.15);
  $d('#d-zout2').onclick = () => dZoom(DrawState.zoom / 1.15);
  $d('#d-zfit2').onclick = () => dZoom(null);
  $d('#d-zslider').oninput = (e) => dZoom((parseInt(e.target.value, 10) || 100) / 100);
  $d('#d-grid2').onclick = () => { DrawState.gridOn = !DrawState.gridOn; dStageBg(); dUpdateStatus(); };
  $d('#d-ruler2').onclick = () => { DrawState.rulerOn = !DrawState.rulerOn; dRulers(); dUpdateStatus(); };
  $d('#d-viewmenu').onclick = (e) => dViewMenu(e.currentTarget);
  $d('#d-st-size').onclick = dCanvasBar;
  $d('#d-st-bg').onclick = (e) => dPickColor(e.currentTarget, DrawState.scene.canvas.bg === 'transparent'
    ? 'none' : (DrawState.scene.canvas.bg || '#ffffff'), (v) => {
      DrawState.scene.canvas.bg = (v === 'none' ? 'transparent' : v);
      dStageBg(); dUpdateStatus(); dCommit();
    }, { allowNone: true });

  /* 左右栏可收：留一个贴边把手，收起后画布立刻多出 250 / 176 px；状态记在本机 */
  const bodyEl = $d('#d-body');
  const SIDE_KEY = 'kunai.draw.sides';
  const sides = (() => {
    try { return Object.assign({ l: true, r: true }, JSON.parse(localStorage.getItem(SIDE_KEY) || '{}')); }
    catch (e) { return { l: true, r: true }; }
  })();
  const compact = window.matchMedia?.('(max-width: 1040px)');
  const narrow = window.matchMedia?.('(max-width: 760px)');
  if (compact?.matches) sides.r = false;
  if (narrow?.matches) sides.l = false;
  const applySides = (refit) => {
    if (!bodyEl) return;
    bodyEl.classList.toggle('no-l', !sides.l);
    bodyEl.classList.toggle('no-r', !sides.r);
    const bl = $d('#d-hide-l'), br = $d('#d-hide-r');
    const zh = DLang === 'zh';
    if (bl) {
      bl.textContent = sides.l ? '◀' : '▶';
      bl.title = sides.l ? (zh ? '收起左栏（画布更大）' : 'Hide left panel')
        : (zh ? '展开左栏' : 'Show left panel');
    }
    if (br) {
      br.textContent = sides.r ? '▶' : '◀';
      br.title = sides.r ? (zh ? '收起右栏（画布更大）' : 'Hide right panel')
        : (zh ? '展开右栏' : 'Show right panel');
    }
    if (!compact?.matches && refit) {
      try { localStorage.setItem(SIDE_KEY, JSON.stringify(sides)); } catch (e) { /* 隐私模式 */ }
    }
    /* AI 面板跟着左栏走：左栏收起时它挪到浮层，展开时再吸回栏底 */
    const panel = $d('#d-aipanel');
    if (panel) {
      const host = $d('#d-aihost');
      if (host && sides.l && panel.parentElement !== host) {
        panel.classList.remove('float');
        host.appendChild(panel);
      } else if (host && !sides.l && panel.parentElement === host) {
        panel.classList.add('float');
        ($d('.dapp-mid') || document.body).appendChild(panel);
      }
    }
    if (refit && DrawState.autoFit !== false) dZoom(null);
  };
  const focus = $d('#d-focus');
  let previousSides;
  focus.onclick = () => {
    const active = bodyEl.classList.toggle('d-focus');
    if (active) {
      previousSides = { ...sides };
      sides.l = sides.r = false;
    } else {
      sides.l = previousSides.l && !narrow?.matches;
      sides.r = previousSides.r && !compact?.matches;
    }
    focus.setAttribute('aria-pressed', String(active));
    focus.innerHTML = active ? flIco('restore') + (zh ? '恢复布局' : 'Restore') :
      flIco('focus') + (zh ? '专注' : 'Focus');
    applySides(false);
    if (DrawState.autoFit !== false) dZoom(null);
  };
  const openSide = () => {
    sides.l = true;
    if (narrow?.matches) sides.r = false;
    applySides(true);
  };
  const closeOverlay = () => {
    if (narrow?.matches) sides.l = false;
    if (compact?.matches) sides.r = false;
    applySides(false);
  };
  $d('#d-hide-l').onclick = () => {
    if (!sides.l) return openSide();
    sides.l = false;
    applySides(true);
  };
  $d('#d-hide-r').onclick = () => {
    sides.r = !sides.r;
    if (sides.r && narrow?.matches) sides.l = false;
    applySides(true);
  };
  $d('#d-stage').addEventListener('pointerdown', () => {
    if (compact?.matches && (sides.r || (narrow?.matches && sides.l))) closeOverlay();
  });
  dWireShelf(openSide, closeOverlay);
  applySides(false);
  window.__dRO?.disconnect();
  if (window.ResizeObserver) {
    let width = bodyEl.clientWidth;
    window.__dRO = new ResizeObserver(() => {
      if (!bodyEl.isConnected) return;
      if (bodyEl.clientWidth !== width) {
        if (bodyEl.clientWidth <= 1040 && width > 1040) sides.r = false;
        if (bodyEl.clientWidth <= 760 && width > 760) sides.l = false;
        width = bodyEl.clientWidth;
        applySides(false);
      }
      if (DrawState.autoFit !== false) dZoom(null);
    });
    window.__dRO.observe(bodyEl);
    window.__dRO.observe($d('#d-stage'));
  }

  dRenderLib();
  if ($d('#d-libadd')) $d('#d-libadd').onclick = dImportAsset;
  if ($d('#d-libopen')) $d('#d-libopen').onclick = () => dLibraryDialog({ mode: 'insert' });
  if ($d('#d-tplopen')) $d('#d-tplopen').onclick = () => dLibraryDialog({ mode: 'insert', tab: 'tpl' });
  if ($d('#d-canvas-edit')) $d('#d-canvas-edit').onclick = dCanvasDialog;

  dStageBg();
  dPaint();
  dRefreshProps();
  dRefreshLayers();
  dWireCanvas();
  dWireKeys();
  dRulers();
  if (flPending?.docId === docId) {
    const { draft, screenshot } = flPending;
    flPending = null;
    Object.assign(DrawState.ai, { draft, screenshot });
    dAiPanelToggle();
    dAiSend();
  }
  const stg = $d('#d-stage');
  if (stg && !stg.dataset.bound) {
    stg.dataset.bound = '1';
    stg.addEventListener('scroll', () => dRulers(), { passive: true });
  }
  if (!window.__dRulerResize) {
    window.__dRulerResize = true;
    window.addEventListener('resize', () => { try { dRulers(); } catch (e) { /* 不在编辑器 */ } });
  }
}

function dStageBg() {
  const svg = $d('#d-svg');
  const c = DrawState.scene.canvas;
  if (!svg) return;
  svg.style.background = (c.bg && c.bg !== 'transparent') ? c.bg : 'transparent';
  svg.style.backgroundImage = DrawState.gridOn
    ? 'linear-gradient(#e6eaf2 1px, transparent 1px),linear-gradient(90deg,#e6eaf2 1px,transparent 1px)'
    : 'none';
  svg.style.backgroundSize = '20px 20px';
}

function dZoom(z) {
  const stage = $d('#d-stage');
  const svg = $d('#d-svg');
  if (!svg || !stage) return;
  const c = DrawState.scene.canvas;
  /* 传 null = 适应窗口，并把画布交回「自动适配」状态：之后窗口缩放、左右栏收起都会重算。
   * 手动给倍数则退出自动适配，免得用户好不容易调的比例被一次 resize 冲掉。 */
  DrawState.autoFit = (z == null);
  const fitK = () => {
    /* clientWidth 含 padding，所以要自己扣掉，否则算出来的画布比可视区大一圈，
     * 右边和下边就会冒出滚动条，看上去像「画布超出去了」。 */
    const cs = window.getComputedStyle(stage);
    const pw = (parseFloat(cs.paddingLeft) || 0) + (parseFloat(cs.paddingRight) || 0);
    const ph = (parseFloat(cs.paddingTop) || 0) + (parseFloat(cs.paddingBottom) || 0);
    const aw = Math.max(40, stage.clientWidth - pw - 2);
    const ah = Math.max(40, stage.clientHeight - ph - 2);
    return Math.max(0.1, Math.min(Math.min(aw / c.w, ah / c.h), 4));
  };
  const paint = (kk) => {
    DrawState.zoom = kk;
    svg.style.width = Math.round(c.w * kk) + 'px';
    svg.style.height = Math.round(c.h * kk) + 'px';
  };
  paint(z == null ? fitK() : Math.max(0.1, Math.min(z, 4)));
  /* 以实测溢出为准再收敛几步：clientWidth 会受滚动条、字体落定、布局时序影响，
   * scrollWidth 不会。缩到不出现滚动条为止（最多 3 次，每次只减不增，不会来回跳）。 */
  if (z == null) {
    for (let i = 0; i < 3; i++) {
      const ow = stage.scrollWidth - stage.clientWidth;
      const oh = stage.scrollHeight - stage.clientHeight;
      if (ow <= 1 && oh <= 1) break;
      paint(Math.max(0.1, Math.min(DrawState.zoom * Math.min(
        (stage.clientWidth - 2) / Math.max(1, stage.scrollWidth),
        (stage.clientHeight - 2) / Math.max(1, stage.scrollHeight)), 4)));
    }
  }
  const zv = $d('#d-zv');
  if (zv) zv.textContent = Math.round(DrawState.zoom * 100) + '%';
  dUpdateStatus();
  dRulers();
}

/* ============================== 菜单 ============================== */

function dPop(anchor, html, wide) {
  $$d('.d-pop').forEach((p) => p.remove());
  const r = anchor.getBoundingClientRect();
  const pop = document.createElement('div');
  pop.className = 'd-pop' + (wide ? ' wide' : '');
  pop.style.left = Math.round(r.left) + 'px';
  pop.style.top = Math.round(r.bottom + 6) + 'px';
  pop.innerHTML = html;
  document.body.appendChild(pop);
  const off = (e) => {
    if (!pop.contains(e.target) && e.target !== anchor) {
      pop.remove();
      document.removeEventListener('pointerdown', off);
    }
  };
  setTimeout(() => document.addEventListener('pointerdown', off), 0);
  return pop;
}

/* 插入菜单的图标：用真实几何画，而不是「▢ + 文字」——
 * 同一个方框符号套在 16 个形状上，等于每次都要读字才知道点哪个。 */
function dGlyphShape(shape) {
  const body = DrawCore.shapePath({ x: 3, y: 5, w: 18, h: 14, shape, radius: 3 });
  return '<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" ' +
    'stroke-width="1.4" stroke-linejoin="round">' + body + '/></svg>';
}

function dGlyphLine(kind) {
  let d = 'M3 12 H21';
  if (kind === 'step') d = 'M3 17 H9 V7 H21';
  if (kind === 'arc') d = 'M3 17 Q12 3 21 17';
  const dash = kind === 'dashed' ? ' stroke-dasharray="3 2.5"' : '';
  return '<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" ' +
    'stroke-width="1.5" stroke-linecap="round"><path d="' + d + '"' + dash + '/></svg>';
}

function dGlyphArrow(dir) {
  const rot = { right: 0, left: 180, up: 270, down: 90 }[dir] || 0;
  return '<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" ' +
    'stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">' +
    '<g transform="rotate(' + rot + ' 12 12)"><path d="M3 12 H20"/><path d="M16 8 L20 12 L16 16"/></g></svg>';
}

function dGlyphBracket(kind, right) {
  /* 方括号画成单个「[」，跟画布上的真实对象一致（bracketMarkup 就是一个 C 形），
   * 画成「‖」会让人以为插入的是分隔线。右侧版本整体镜像。 */
  const d = kind === 'brace' ? 'M9 4 Q5 4 5 8 V10 Q5 12 3 12 Q5 12 5 14 V16 Q5 20 9 20'
    : 'M16 4 H7 V20 H16';
  const body = '<path d="' + d + '"/>';
  return '<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" ' +
    'stroke-width="1.5" stroke-linecap="round">' +
    (right ? '<g transform="translate(24,0) scale(-1,1)">' + body + '</g>' : body) + '</svg>';
}

/* 底部五个动作也用图形画：Unicode 符号（✎ ▣ ▦）在不同系统里字形差别很大，
 * 在 Windows 上是细线、在 Mac 上会变成彩色 emoji。 */
function dGlyphIcon(kind) {
  const wrap = (inner) => '<svg viewBox="0 0 24 24" width="22" height="22" fill="none" ' +
    'stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round">' + inner + '</svg>';
  if (kind === 'pen') return wrap('<path d="M4 20l1-4 10-10 3 3-10 10-4 1z"/><path d="M14 6l3 3"/>');
  if (kind === 'image') return wrap('<rect x="3" y="5" width="18" height="14" rx="2"/>' +
    '<circle cx="8.5" cy="10" r="1.6"/><path d="M5 17l4.5-4.5 3 3L16 12l3 3"/>');
  if (kind === 'chart') return wrap('<path d="M4 20V4"/><path d="M4 20h16"/>' +
    '<rect x="7" y="12" width="3" height="5"/><rect x="12" y="9" width="3" height="8"/>' +
    '<rect x="17" y="6" width="3" height="11"/>');
  if (kind === 'table') return wrap('<rect x="3" y="5" width="18" height="14" rx="1.5"/>' +
    '<path d="M3 10h18M9 10v9M15 10v9"/>');
  return wrap('<circle cx="12" cy="12" r="3.2"/><path d="M12 3v3M12 18v3M3 12h3M18 12h3"/>');
}

/* 插入菜单：两栏。左栏「线段 / 箭头 / 括号」各占一行横排，右栏「形状」4×4，
 * 中间一条竖分隔线；底部五个动作等分成 5 格满宽。
 * 旧版是三列 34 / 128 / 34 的宽度，两侧被挤成细条、中间是个大方块，
 * 而且「括号」塞在箭头那一列里，右列比左列高两行、底下空出一块，
 * 底部五个动作又只靠左排，跟上面的网格完全不共轴。 */
function dInsertMenu(anchor) {
  const cell = (attr, glyph, label) =>
    '<button class="d-gl" ' + attr + tip(label) + '>' + glyph + '</button>';

  /* 一个「小标题 + 一行图标」的组；行内按钮等距横排 */
  const grp = (label, cls, cells) =>
    '<div class="d-igrp">' +
      '<div class="d-pt">' + label + '</div>' +
      '<div class="' + cls + '">' + cells + '</div>' +
    '</div>';

  const lineGrp = grp(T('line'), 'd-irow',
    [['straight', T('straight')], ['step', T('step')], ['arc', T('arc')], ['dashed', T('dashed')]]
      .map((x) => cell('data-l="' + x[0] + '"', dGlyphLine(x[0]), x[1])).join(''));

  const arrowGrp = grp(T('arrow'), 'd-irow',
    [['right', '→'], ['left', '←'], ['up', '↑'], ['down', '↓']]
      .map((x) => cell('data-a="' + x[0] + '"', dGlyphArrow(x[0]),
        DLang === 'zh' ? '箭头 ' + { right: '向右', left: '向左', up: '向上', down: '向下' }[x[0]]
          : 'Arrow ' + x[0])).join(''));

  /* 括号左右成对：右侧不是新类型，而是同一形状镜像（flipX），
   * 画布上的 bracketMarkup 只有一个 C 形，靠翻转就能出另一半。 */
  const bracketGrp = grp(T('bracket'), 'd-irow',
    cell('data-b="bracket"', dGlyphBracket('bracket'), T('squareBracket')) +
    cell('data-b="bracket" data-fx="1"', dGlyphBracket('bracket', true),
      (DLang === 'zh' ? '方括号（右）' : 'Square bracket (right)')) +
    cell('data-b="brace"', dGlyphBracket('brace'), T('brace')) +
    cell('data-b="brace" data-fx="1"', dGlyphBracket('brace', true),
      (DLang === 'zh' ? '大括号（右）' : 'Brace (right)')));

  const shapeGrp = grp(T('shape'), 'd-ingrid',
    [['rect', T('rect')], ['round', T('round')], ['ellipse', T('ellipse')], ['circle', T('circle')],
     ['semicircle', T('semicircle')], ['sector', T('sector')], ['ring', T('ring')],
     ['diamond', T('diamond')], ['triangle', T('triangle')], ['trapezoid', T('trapezoid')],
     ['parallelogram', T('parallelogram')], ['hexagon', T('hexagon')], ['polygon', T('polygon')],
     ['star', T('star')], ['fatArrow', T('fatArrow')], ['cylinder', T('cylinder')]]
      .map((x) => cell('data-s="' + x[0] + '"', dGlyphShape(x[0]), x[1])).join(''));

  const pop = dPop(anchor,
    '<div class="d-insec">' + lineGrp + arrowGrp + bracketGrp + '</div>' +
    '<div class="d-insec">' + shapeGrp + '</div>' +
    '<div class="d-infoot">' +
      cell('data-f="1"', dGlyphIcon('pen'), T('freehand')) +
      cell('data-i="1"', dGlyphIcon('image'), T('image')) +
      cell('data-c="1"', dGlyphIcon('chart'), DLang === 'zh' ? '数据图' : 'Data chart') +
      cell('data-tb="1"', dGlyphIcon('table'), DLang === 'zh' ? '表格' : 'Table') +
      cell('data-lib="1"', dGlyphIcon('icons'), DLang === 'zh' ? '图标与模板' : 'Icons & templates') +
    '</div>', false);
  pop.classList.add('d-inmenu');

  /* 变宽后要防出屏：工具栏按钮常贴右边，弹出层按右边界回夹一次 */
  const r = pop.getBoundingClientRect();
  const gap = 8;
  if (r.right > window.innerWidth - gap) {
    pop.style.left = Math.max(gap, Math.round(window.innerWidth - gap - r.width)) + 'px';
  }

  pop.addEventListener('click', (e) => {
    const b = e.target.closest('button');
    if (!b) return;
    const d = b.dataset;
    if (d.l) {
      DrawState.tool = { kind: 'line', curve: d.l === 'dashed' ? 'straight' : d.l, dash: d.l === 'dashed' };
    } else if (d.s) {
      DrawState.tool = { kind: 'shape', shape: d.s };
    } else if (d.a) {
      const c = DrawState.scene.canvas;
      const cx = c.w / 2, cy = c.h / 2, L = 130;
      const vec = { right: [L, 0], left: [-L, 0], up: [0, -L], down: [0, L] }[d.a];
      DrawState.scene.objects.push({ id: DrawCore.uid(), type: 'line', x1: cx, y1: cy,
        x2: cx + vec[0], y2: cy + vec[1], stroke: '#262626', width: 2, curve: 'straight',
        arrowStart: 'none', arrowEnd: 'arrow', z: dNextZ() });
      DrawState.sel = [DrawState.scene.objects[DrawState.scene.objects.length - 1].id];
      DrawState.tool = null;
      dCommit();
    } else if (d.b) {
      DrawState.tool = { kind: 'bracket', shape: d.b, flipX: !!d.fx };
    } else if (d.f) {
      DrawState.tool = { kind: 'path' };
      toast(DLang === 'zh' ? '在画布上按住拖动手绘' : 'Drag on canvas to draw');
    } else if (d.i) {
      dPickImage();
    } else if (d.c) {
      dChartDialog();
    } else if (d.tb) {
      dAddTable();
    } else if (d.lib) {
      dLibraryDialog({ mode: 'insert' });
    }
    dToolbarState();
    pop.remove();
  });
}

function dAlignMenu(anchor) {
  const pop = dPop(anchor,
    [['l', T('alignL')], ['c', T('alignC')], ['r', T('alignR')],
     ['t', T('alignT')], ['m', T('alignM')], ['b', T('alignB')]]
      .map((x) => '<button data-al="' + x[0] + '">' + x[1] + '</button>').join(''));
  pop.addEventListener('click', (e) => {
    const b = e.target.closest('button');
    if (!b) return;
    dAlign(b.dataset.al);
    pop.remove();
  });
}

/* 以英寸保存实际宽度，单位切换只改显示。高度跟随画布或选区比例。 */
function dExportDialog() {
  const c = DrawState.scene.canvas;
  const PX = 96;                       // 逻辑像素基准：1 in = 96 px
  const inW = (c.w / PX).toFixed(2);
  const inH = (c.h / PX).toFixed(2);
  const mask = document.createElement('div');
  mask.className = 'd-modal';
  mask.innerHTML =
    '<div class="d-dialog">' +
      '<div class="d-dlg-h"><b>' + T('export') + '</b><button class="d-dlg-x">✕</button></div>' +
      '<div class="d-dlg-body">' +
        '<div class="d-dlg-prevwrap">' +
          '<div class="d-dlg-prev"><img id="dx-prev" src="' + DrawCore.thumbSvg(DrawState.scene) + '"></div>' +
          '<div class="d-prevbar"><label class="d-chk"><input id="dx-gray" type="checkbox"> ' +
            (DLang === 'zh' ? '灰阶预览' : 'Preview in grayscale') + '</label>' +
            '<span id="dx-size" class="d-note"></span></div>' +
        '</div>' +
        '<div class="d-dlg-form">' +
          '<label class="d-fl">' + (DLang === 'zh' ? '目标期刊（自动套用栏宽与 dpi）' : 'Journal preset') + '</label>' +
          '<select id="dx-journal"><option value="">' + (DLang === 'zh' ? '自定义' : 'Custom') + '</option>' +
            DrawCore.JOURNAL_PRESETS.map((j) => '<option value="' + j.id + '">' + j.name + '</option>').join('') +
          '</select>' +
          '<div class="d-dims" id="dx-jrow" hidden>' +
            '<select id="dx-col" style="flex:1"><option value="0">' + (DLang === 'zh' ? '1 栏' : '1 column') + '</option>' +
            '<option value="1">' + (DLang === 'zh' ? '1.5 栏' : '1.5 column') + '</option>' +
            '<option value="2" selected>' + (DLang === 'zh' ? '2 栏' : '2 columns') + '</option></select>' +
          '</div>' +
          '<div class="d-note" id="dx-jnote" hidden></div>' +
          '<label class="d-fl">' + (DLang === 'zh' ? '导出范围' : 'Scope') + '</label>' +
          '<select id="dx-scope">' +
            '<option value="all">' + (DLang === 'zh' ? '整张画布' : 'Whole canvas') + '</option>' +
            '<option value="sel"' + (dSelObjs().length ? '' : ' disabled') + '>' +
            (DLang === 'zh' ? '仅选中对象' : 'Selection') + '</option></select>' +
          '<label class="d-fl">' + (DLang === 'zh' ? '文件类型' : 'File type') + '</label>' +
          '<select id="dx-fmt"><option value="svg">SVG · ' + (DLang === 'zh' ? '矢量' : 'Vector') + '</option>' +
          '<option value="pdf">PDF · 300 DPI</option><option value="png">PNG</option><option value="jpg">JPG</option></select>' +
          '<label class="d-chk"><input id="dx-trans" type="checkbox"> ' + T('bgTransparent') + '</label>' +
          '<label class="d-fl">' + (DLang === 'zh' ? '尺寸' : 'Dimensions') + '</label>' +
          '<div class="d-dims"><input id="dx-w" type="number" step="0.1" value="' + inW + '">' +
          '<span>×</span><input id="dx-h" type="number" readonly value="' + inH + '">' +
          '<select id="dx-unit"><option value="mm">mm</option><option value="in">in</option><option value="cm">cm</option><option value="px">px</option></select></div>' +
          '<label class="d-fl">' + (DLang === 'zh' ? '分辨率' : 'Resolution') + '</label>' +
          '<select id="dx-dpi"><option value="72">72 DPI（网页）</option><option value="150">150 DPI</option>' +
          '<option value="300" selected>300 DPI（投稿）</option><option value="600">600 DPI</option></select>' +
          '<div class="d-note" id="dx-hint"></div>' +
        '</div>' +
      '</div>' +
      '<div class="d-dlg-f"><button class="btn" id="dx-cancel">' + (DLang === 'zh' ? '取消' : 'Cancel') + '</button>' +
      '<button class="btn primary" id="dx-go">' + T('export') + '</button></div>' +
    '</div>';
  document.body.appendChild(mask);

  const close = () => mask.remove();
  mask.addEventListener('click', (e) => { if (e.target === mask || e.target.classList.contains('d-dlg-x')) close(); });
  $d('#dx-cancel').onclick = close;

  const fmt = $d('#dx-fmt');
  const hint = $d('#dx-hint');

  /* 期刊预设只负责三件事：栏宽、dpi、该刊的硬性提示。
   * 字体/格式不自动改——画布里已经画好的字不会因为我们换个下拉就变。 */
  const jSel = $d('#dx-journal');
  const jRow = $d('#dx-jrow');
  const jCol = $d('#dx-col');
  const jNote = $d('#dx-jnote');
  const applyJournal = () => {
    const j = DrawCore.JOURNAL_PRESETS.find((x) => x.id === jSel.value);
    if (!j) {
      jRow.hidden = true; jNote.hidden = true;
      return;
    }
    jNote.hidden = false;
    Array.from(jCol.options).forEach((opt, i) => { opt.disabled = !j.colsMm[i]; });
    if (!j.colsMm[jCol.selectedIndex]) jCol.selectedIndex = j.colsMm.findIndex(Boolean);
    const mm = j.colsMm[jCol.selectedIndex];
    jRow.hidden = !mm;
    if (mm) widthIn = mm / 25.4;
    const dpiSel = $d('#dx-dpi');
    const want = String(j.dpi.color);
    if (!Array.from(dpiSel.options).some((o) => o.value === want)) {
      const opt = document.createElement('option');
      opt.value = want; opt.textContent = want + ' DPI';
      dpiSel.appendChild(opt);
    }
    dpiSel.value = want;
    syncSize();
    jNote.textContent = (mm
      ? (DLang === 'zh' ? '栏宽 ' + mm + ' mm · ' : 'Width ' + mm + ' mm · ') + j.note
      : j.note) + (j.checked ? ' · ' + (DLang === 'zh' ? '已核对 ' : 'checked ') + j.checked : '');
  };
  jSel.onchange = applyJournal;
  jCol.onchange = applyJournal;
  fmt.onchange = () => {
    const v = fmt.value;
    $d('#dx-dpi').disabled = v === 'svg' || v === 'pdf';
    $d('#dx-trans').disabled = v === 'pdf' || v === 'jpg';
    if ($d('#dx-trans').disabled) $d('#dx-trans').checked = false;
    updatePreview();
    syncSize();
    hint.textContent = v === 'pdf'
      ? (DLang === 'zh' ? 'PDF 使用 300 DPI 位图。保留矢量路径请选择 SVG。' : 'PDF embeds a 300 DPI image. Choose SVG for vector paths.')
      : v === 'svg'
        ? (DLang === 'zh' ? '保留矢量路径与文本，导入的位图保留原分辨率。' : 'Keeps paths, text and original raster images.')
        : (DLang === 'zh' ? '按所选 DPI 计算像素宽度，长边不会被裁。' : 'Pixel size follows the chosen DPI.');
  };

  /* 灰阶预览：贴一层 CSS 滤镜，只影响观感，不影响导出 */
  $d('#dx-gray').onchange = (e) => {
    $d('#dx-prev').style.filter = e.target.checked ? 'grayscale(1)' : 'none';
  };
  const updatePreview = () => {
    const transparent = $d('#dx-trans').checked;
    $d('#dx-prev').src = 'data:image/svg+xml;charset=utf-8,' +
      encodeURIComponent(DrawCore.sceneToSvg(DrawState.scene, {box: boxOf(), transparent}));
    $d('#dx-prev').style.background = transparent
      ? 'repeating-conic-gradient(#eee 0 25%, #fff 0 50%) 50% / 12px 12px' : '#fff';
  };
  $d('#dx-trans').onchange = updatePreview;

  const boxOf = () => {
    const sc = $d('#dx-scope');
    if (sc && sc.value === 'sel') {
      const b = DrawCore.unionBox(dSelObjs());
      if (b) return { x: Math.max(0, b.x - 8), y: Math.max(0, b.y - 8), w: b.w + 16, h: b.h + 16 };
    }
    return null;
  };

  let widthIn = c.w / PX;
  const unitScale = () => PX / D_UNITS[$d('#dx-unit').value];
  const syncSize = (keepInput = false) => {
    const area = boxOf() || c;
    const heightIn = widthIn * area.h / area.w;
    if (!keepInput) $d('#dx-w').value = (widthIn * unitScale()).toFixed(2);
    $d('#dx-h').value = (heightIn * unitScale()).toFixed(2);
    const vector = fmt.value === 'svg';
    const factor = vector ? 25.4 : fmt.value === 'pdf' ? 300 : Number($d('#dx-dpi').value);
    const format = v => (v * factor).toFixed(vector ? 2 : 0);
    $d('#dx-size').textContent = format(widthIn) + ' × ' + format(heightIn) + (vector ? ' mm' : ' px');
  };
  $d('#dx-w').oninput = e => {
    widthIn = Number(e.target.value) / unitScale();
    if (jSel.value) { jSel.value = ''; applyJournal(); }
    syncSize(true);
  };
  $d('#dx-unit').onchange = $d('#dx-dpi').onchange = () => syncSize();
  $d('#dx-scope').onchange = () => {
    const box = boxOf();
    if (!jSel.value) widthIn = (box || c).w / PX;
    updatePreview();
    syncSize();
  };
  fmt.onchange();

  $d('#dx-go').onclick = async () => {
    const v = fmt.value;
    const box = boxOf();
    const area = box || c;
    const heightIn = widthIn * area.h / area.w;
    const dpi = v === 'pdf' ? 300 : Number($d('#dx-dpi').value);
    if (!(widthIn > 0) || !Number.isFinite(heightIn)) return toast('请输入有效宽度', true);
    if (v !== 'svg' && (Math.min(widthIn, heightIn) * dpi < 1 ||
        Math.max(widthIn, heightIn) * dpi > 32767 || widthIn * heightIn * dpi * dpi > 64000000)) {
      return toast('像素尺寸超出渲染范围，请调整宽度或分辨率', true);
    }
    if (v === 'svg') await dExportSvg(box, widthIn, $d('#dx-trans').checked);
    else if (v === 'pdf') await dExportPdf(widthIn, heightIn, box);
    else await dExportRaster(v, Math.round(widthIn * dpi), $d('#dx-trans').checked, false, box);
    close();
  };
}

/* 渲染成 PNG Blob：位图导出与 PDF 导出共用同一条渲染链 */
function dRenderPngBlob(pxWidth, transparent, gray, box, mime) {
  return new Promise(async (resolve, reject) => {
    let s;
    try {
      s = await dInlineImages(DrawCore.sceneToSvg(DrawState.scene,
        { background: !transparent, transparent, box }));
    } catch (e) { reject(e); return; }
    const url = URL.createObjectURL(new Blob([s], { type: 'image/svg+xml;charset=utf-8' }));
    const img = new Image();
    img.onload = () => {
      const c = DrawState.scene.canvas;
      const bw = box ? box.w : c.w, bh = box ? box.h : c.h;
      const k = pxWidth / bw;
      const cv = document.createElement('canvas');
      cv.width = Math.round(bw * k);
      cv.height = Math.round(bh * k);
      const ctx = cv.getContext('2d');
      if (!transparent) { ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, cv.width, cv.height); }
      ctx.drawImage(img, 0, 0, cv.width, cv.height);
      if (gray) {
        const d = ctx.getImageData(0, 0, cv.width, cv.height);
        const p = d.data;
        for (let i = 0; i < p.length; i += 4) {
          const g = 0.299 * p[i] + 0.587 * p[i + 1] + 0.114 * p[i + 2];
          p[i] = p[i + 1] = p[i + 2] = g;
        }
        ctx.putImageData(d, 0, 0);
      }
      cv.toBlob((b) => { URL.revokeObjectURL(url); b ? resolve(b) : reject(new Error('toBlob failed')); },
        mime || 'image/png', 0.95);
    };
    img.onerror = () => { URL.revokeObjectURL(url); reject(new Error('svg render failed')); };
    img.src = url;
  });
}

async function dExportRaster(kind, pxWidth, transparent, gray, box) {
  try {
    const b = await dRenderPngBlob(pxWidth, transparent, gray, box,
      kind === 'jpg' ? 'image/jpeg' : 'image/png');
    dDownload(dName() + '-' + dStamp() + '.' + kind, b);
  } catch (e) { toast('Export failed: ' + e.message, true); }
}

/* PDF 沿用浏览器字体渲染，按 300 dpi 嵌入。 */
async function dExportPdf(widthIn, heightIn, box) {
  try {
    const dpi = 300;
    const blob = await dRenderPngBlob(Math.round(widthIn * dpi), false, false, box, 'image/png');
    const b64 = await new Promise((resolve, reject) => {
      const fr = new FileReader();
      fr.onload = () => resolve(fr.result);
      fr.onerror = reject;
      fr.readAsDataURL(blob);
    });
    const res = await fetch('/api/draw/pdf', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ png_base64: b64, width_in: widthIn, height_in: heightIn, title: dName() }),
    });
    if (!res.ok) throw new Error('HTTP ' + res.status);
    const pdf = await res.blob();
    dDownload(dName() + '-' + dStamp() + '.pdf', pdf);
    toast(DLang === 'zh' ? '已导出 PDF（' + Math.round(widthIn) + '×' + Math.round(heightIn) + ' in, 300 dpi）'
      : 'PDF exported');
  } catch (e) {
    toast((DLang === 'zh' ? 'PDF 导出失败：' : 'PDF failed: ') + e.message, true);
  }
}

/* 画布设置浮层：宽高比预设 + 单位换算 + 取色器 + Apply/Cancel */
function dCanvasDialog() {
  const c = DrawState.scene.canvas;
  const PX = 96;
  const mask = document.createElement('div');
  mask.className = 'd-modal';
  mask.innerHTML =
    '<div class="d-dialog d-dlg-sm">' +
      '<div class="d-dlg-h"><b>' + T('canvas') + '</b><button class="d-dlg-x">✕</button></div>' +
      '<div class="d-dlg-body"><div class="d-dlg-form">' +
        '<label class="d-fl">' + T('ratio') + '</label>' +
        '<select id="cx-ratio"><option value="custom">Custom</option><option value="16:9">16:9</option>' +
        '<option value="10:7">10:7</option><option value="4:3">4:3</option><option value="1:1">1:1</option>' +
        '<option value="2:3">2:3</option></select>' +
        '<label class="d-fl">' + (DLang === 'zh' ? '尺寸' : 'Size') + '</label>' +
        '<div class="d-dims"><input id="cx-w" type="number" step="0.1" value="' + (c.w / PX).toFixed(2) + '">' +
        '<span>×</span><input id="cx-h" type="number" step="0.1" value="' + (c.h / PX).toFixed(2) + '">' +
        '<select id="cx-unit"><option value="in">in</option><option value="cm">cm</option><option value="px">px</option></select></div>' +
        '<label class="d-fl">' + T('bg') + '</label>' +
        '<div class="d-row2"><input id="cx-color" type="color" value="' +
          (c.bg && c.bg !== 'transparent' ? c.bg : '#ffffff') + '">' +
          '<button class="btn sm" id="cx-trans">' + T('bgTransparent') + '</button></div>' +
      '</div></div>' +
      '<div class="d-dlg-f"><button class="btn" id="cx-cancel">' + (DLang === 'zh' ? '取消' : 'Cancel') + '</button>' +
      '<button class="btn primary" id="cx-apply">' + (DLang === 'zh' ? '应用' : 'Apply') + '</button></div>' +
    '</div>';
  document.body.appendChild(mask);
  const close = () => mask.remove();
  mask.addEventListener('click', (e) => { if (e.target === mask || e.target.classList.contains('d-dlg-x')) close(); });
  $d('#cx-cancel').onclick = close;

  const toPx = (v, unit) => unit === 'px' ? v : unit === 'cm' ? v / 2.54 * PX : v * PX;
  const ratio = $d('#cx-ratio');
  ratio.onchange = () => {
    const v = ratio.value;
    if (v === 'custom') return;
    const p = v.split(':').map(Number);
    const unit = $d('#cx-unit').value;
    const wPx = toPx(parseFloat($d('#cx-w').value) || c.w / PX, unit);
    const hPx = wPx * p[1] / p[0];
    $d('#cx-h').value = (unit === 'px' ? hPx : unit === 'cm' ? hPx / PX * 2.54 : hPx / PX).toFixed(2);
  };
  $d('#cx-unit').onchange = () => {
    const unit = $d('#cx-unit').value;
    const wIn = c.w / PX, hIn = c.h / PX;
    $d('#cx-w').value = unit === 'px' ? Math.round(c.w) : unit === 'cm' ? (wIn * 2.54).toFixed(2) : wIn.toFixed(2);
    $d('#cx-h').value = unit === 'px' ? Math.round(c.h) : unit === 'cm' ? (hIn * 2.54).toFixed(2) : hIn.toFixed(2);
  };
  $d('#cx-trans').onclick = () => { $d('#cx-color').value = '#ffffff'; $d('#cx-color').dataset.trans = '1'; };
  $d('#cx-apply').onclick = () => {
    const unit = $d('#cx-unit').value;
    c.w = Math.max(100, Math.round(toPx(parseFloat($d('#cx-w').value) || 8.75, unit)));
    c.h = Math.max(100, Math.round(toPx(parseFloat($d('#cx-h').value) || 6.56, unit)));
    c.bg = $d('#cx-color').dataset.trans ? 'transparent' : $d('#cx-color').value;
    $d('#d-cw').value = c.w;
    $d('#d-ch').value = c.h;
    $d('#d-svg').setAttribute('viewBox', '0 0 ' + c.w + ' ' + c.h);
    dStageBg();
    dZoom(null);
    close();
    dCommit();
  };
}

/* 数据图：粘贴表格 → 选图型 → 插入画布。
 * 对应 BioRender 的 Graphing，但不做它的 Analysis（统计检验留在 #/figures 那套 medstat 里，
 * 两边分工：这边负责「图能进版面」，那边负责「统计口径正确」。） */


/* 分组拟合散点图：前三列固定为 X / Y / group，group 可以是文字 */
function dParseFitTable(text) {
  const lines = String(text || '').trim().split(/\r?\n/).filter((l) => l.trim() && !l.startsWith('##'));
  if (lines.length < 2) return null;
  const sep = lines[0].indexOf('\t') >= 0 ? '\t' : (lines[0].indexOf(',') >= 0 ? ',' : /\s+/);
  const cells = lines.map((l) => l.split(sep).map((s) => s.trim().replace(/^"|"$/g, '')));
  const header = cells[0];
  const rows = [];
  cells.slice(1).forEach((r) => {
    const x = Number(r[0]), y = Number(r[1]);
    if (!Number.isFinite(x) || !Number.isFinite(y)) return;
    rows.push([x, y, (r[2] == null || r[2] === '') ? 'All' : String(r[2])]);
  });
  return rows.length ? { header, rows } : null;
}

/* 表格行/列增删：重排 cells 的键，否则加点后整表文字会串位 */
function dTableAction(act) {
  const o = dSel();
  if (!o || o.type !== 'table') return;
  const sel = o.cellSel || [0, 0];
  if (!o.merges) o.merges = [];
  if (act === 'merge' || act === 'unmerge') {
    const r = o.cellRange || [sel[0], sel[1], sel[0], sel[1]];
    if (act === 'unmerge') {
      const before = o.merges.length;
      o.merges = o.merges.filter((m) => !(sel[0] >= m[0] && sel[0] <= m[2] && sel[1] >= m[1] && sel[1] <= m[3]));
      if (o.merges.length === before) { toast(DLang === 'zh' ? '这一格没有合并' : 'Not merged', true); return; }
    } else {
      if (r[0] === r[2] && r[1] === r[3]) {
        toast(DLang === 'zh' ? '先 Shift 点选一片区域再合并' : 'Shift-click a range first', true);
        return;
      }
      /* 把范围内的文字汇总到左上格，否则合并后其余格的字会被藏起来 */
      const texts = [];
      for (let i = r[0]; i <= r[2]; i++) {
        for (let j = r[1]; j <= r[3]; j++) {
          const cell = (o.cells || {})[i + ',' + j];
          if (cell && cell.text) texts.push(cell.text);
        }
      }
      o.merges = o.merges.filter((m) => !(m[0] >= r[0] && m[2] <= r[2] && m[1] >= r[1] && m[3] <= r[3]));
      o.merges.push([r[0], r[1], r[2], r[3]]);
      if (!o.cells) o.cells = {};
      o.cells[r[0] + ',' + r[1]] = Object.assign({}, o.cells[r[0] + ',' + r[1]] || {}, { text: texts.join(' ') });
      for (let i = r[0]; i <= r[2]; i++) {
        for (let j = r[1]; j <= r[3]; j++) {
          if (i === r[0] && j === r[1]) continue;
          delete o.cells[i + ',' + j];
        }
      }
      o.cellSel = [r[0], r[1]];
      o.cellRange = [r[0], r[1], r[0], r[1]];
    }
    dCommit(); dRefreshProps();
    return;
  }
  if (act === 'addRow') {
    o.rows += 1;
    if (!o.rowH || o.rowH.length !== o.rows - 1) o.rowH = new Array(o.rows - 1).fill(1);
    o.rowH.push(o.rowH[o.rowH.length - 1] || 1);
    if (!o.cells) o.cells = {};
    /* 新行首列给个占位标签，否则加出来是一条空白行，用户还得自己判断该填哪 */
    const k = (o.rows - 1) + ',0';
    if (!o.cells[k]) o.cells[k] = { text: (DLang === 'zh' ? '组 ' : 'Group ') + (o.rows - 1), align: 'left' };
  } else if (act === 'addCol') {
    o.cols += 1;
    if (!o.colW || o.colW.length !== o.cols - 1) o.colW = new Array(o.cols - 1).fill(1);
    o.colW.push(o.colW[o.colW.length - 1] || 1);
    if (!o.cells) o.cells = {};
    const k = '0,' + (o.cols - 1);
    if (!o.cells[k]) o.cells[k] = { text: (DLang === 'zh' ? '列 ' : 'Col ') + o.cols };
  }
  else if (act === 'delRow') {
    if (o.rows <= 1) return;
    const cut = sel[0];
    const next = {};
    Object.keys(o.cells || {}).forEach((k) => {
      const [r, c] = k.split(',').map(Number);
      if (r === cut) return;
      next[(r > cut ? r - 1 : r) + ',' + c] = o.cells[k];
    });
    o.cells = next; o.rows -= 1;
    if (o.rowH) o.rowH.splice(Math.min(cut, o.rowH.length - 1), 1);
    o.merges = o.merges
      .filter((m) => !(m[0] <= cut && cut <= m[2]))
      .map((m) => (m[0] > cut ? [m[0] - 1, m[1], m[2] - 1, m[3]] : m));
    o.cellSel = [Math.min(sel[0], o.rows - 1), sel[1]];
    o.cellRange = [o.cellSel[0], o.cellSel[1], o.cellSel[0], o.cellSel[1]];
  } else if (act === 'delCol') {
    if (o.cols <= 1) return;
    const cut = sel[1];
    const next = {};
    Object.keys(o.cells || {}).forEach((k) => {
      const [r, c] = k.split(',').map(Number);
      if (c === cut) return;
      next[r + ',' + (c > cut ? c - 1 : c)] = o.cells[k];
    });
    o.cells = next; o.cols -= 1;
    if (o.colW) o.colW.splice(Math.min(cut, o.colW.length - 1), 1);
    o.merges = o.merges
      .filter((m) => !(m[1] <= cut && cut <= m[3]))
      .map((m) => (m[1] > cut ? [m[0], m[1] - 1, m[2], m[3] - 1] : m));
    o.cellSel = [sel[0], Math.min(sel[1], o.cols - 1)];
    o.cellRange = [o.cellSel[0], o.cellSel[1], o.cellSel[0], o.cellSel[1]];
  } else if (act === 'clearCell') {
    const k = sel[0] + ',' + sel[1];
    if (o.cells) delete o.cells[k];
  }
  dCommit();
  dRefreshProps();
}

/* 解析 CSV / TSV：分隔符按首行自动判断（Excel 复制出来是 \t，文件多是 ,） */
function dParseCsv(text) {
  const clean = String(text || '').replace(/^\uFEFF/, '').replace(/\r/g, '');
  const lines = clean.split('\n').filter((l) => l.trim() !== '');
  if (!lines.length) return null;
  const tab = (lines[0].split('\t').length > lines[0].split(',').length);
  const grid = lines.map((l) => (tab ? l.split('\t') : l.split(',')));
  const cols = Math.max.apply(null, grid.map((r) => r.length));
  const rows = grid.length;
  const cells = {};
  grid.slice(0, 40).forEach((r, i) => {
    r.slice(0, 20).forEach((v, j) => {
      const t = String(v).trim().replace(/^"|"$/g, '');
      if (t) cells[i + ',' + j] = { text: t };
    });
  });
  return { rows: Math.min(40, Math.max(1, rows)), cols: Math.min(20, Math.max(1, cols)), cells };
}

/* CSV/TSV 灌表：首行当表头。数字不转格式，原样保留——
 * 表格里 "58.2 (12.4)" 这种「均值(标准差)」写法转成数字就毁了。 */
function dTableCsv() {
  const o = dSel();
  if (!o || o.type !== 'table') return;
  const inp = document.createElement('input');
  inp.type = 'file';
  inp.accept = '.csv,.tsv,.txt,text/csv';
  inp.onchange = () => {
    const f = inp.files && inp.files[0];
    if (!f) return;
    const fr = new FileReader();
    fr.onload = () => {
      const parsed = dParseCsv(String(fr.result || ''));
      if (!parsed) { toast(DLang === 'zh' ? '文件是空的' : 'Empty file', true); return; }
      o.rows = parsed.rows;
      o.cols = parsed.cols;
      o.cells = parsed.cells;
      o.headerRow = true;
      o.cellSel = [0, 0];
      dCommit(); dRefreshProps();
      toast((DLang === 'zh' ? '已导入 ' : 'Imported ') + o.rows + '×' + o.cols);
    };
    fr.readAsText(f, 'utf-8');
  };
  inp.click();
}

/* 表格当前单元格的高亮：只画在编辑态，不进导出 */
function dDrawCellBox(svg) {
  const objs = dSelObjs();
  if (objs.length !== 1 || objs[0].type !== 'table') return;
  const o = objs[0];
  const sel = o.cellRange || (o.cellSel ? [o.cellSel[0], o.cellSel[1], o.cellSel[0], o.cellSel[1]] : null);
  if (!sel) return;
  const b0 = DrawCore.cellRect(o, sel[0], sel[1]);
  const b1 = DrawCore.cellRect(o, sel[2], sel[3]);
  const b = { x: b0.x, y: b0.y,
    w: (b1.x + b1.w) - b0.x, h: (b1.y + b1.h) - b0.y };
  const NS = 'http://www.w3.org/2000/svg';
  const r = document.createElementNS(NS, 'rect');
  r.setAttribute('x', b.x + 0.5); r.setAttribute('y', b.y + 0.5);
  r.setAttribute('width', Math.max(1, b.w - 1)); r.setAttribute('height', Math.max(1, b.h - 1));
  r.setAttribute('fill', 'rgba(47,107,255,.08)');
  r.setAttribute('stroke', '#2f6bff'); r.setAttribute('stroke-width', '1.6');
  r.setAttribute('pointer-events', 'none');
  svg.appendChild(r);
}

/* ══════════════════════════════════════════════════════════════
 * 图标与模板库
 * --------------------------------------------------------------
 * 之前素材只能在左栏「矢量素材」里看到用户自己导入的东西，内置 58 个矢量图标
 * 等于藏起来了。这里做成 BioRender 那种抽屉：搜索 + 分类列表 + 点开看格子，
 * 顺带把「替换同类」接上（一张图里十几个 T 细胞，逐个换要命）。
 * ══════════════════════════════════════════════════════════════ */

/* 分类图形：线稿小图标，跟随文字色。
 * 之前用 emoji：不同系统的字形、大小、颜色都不一样，和面板里的矢量图标不是一套语言。 */
const D_CAT_GLYPH = {
  cell: '<circle cx="12" cy="12" r="7.2"/><circle cx="12" cy="12" r="2.4"/>',
  protein: '<path d="M6 4l6 7 6-7M12 11v10M6 4v3M18 4v3"/>',
  dna: '<path d="M7 3c10 4 0 8 10 12M17 3c-10 4 0 8-10 12M8 7h8M8 13h8"/>',
  flask: '<path d="M10 3v6L4.6 19a1 1 0 0 0 .9 1.5h13a1 1 0 0 0 .9-1.5L14 9V3M9 3h6M7.4 15h9.2"/>',
  nodes: '<circle cx="6" cy="6" r="2.2"/><circle cx="6" cy="18" r="2.2"/><circle cx="18" cy="12" r="2.2"/><path d="M8 7l8 4M8 17l8-4"/>',
  flow: '<rect x="3" y="3" width="6" height="6" rx="1.5"/><rect x="15" y="15" width="6" height="6" rx="1.5"/><path d="M9 6h4a2 2 0 0 1 2 2v7"/>',
  leaf: '<path d="M20 4c0 9-6 13-13 13C7 9 12 4 20 4Z"/><path d="M4 20c3-6 7-9 12-11"/>',
  kidney: '<path d="M14 3C8 3 5 7 6 12c1 5 5 9 9 8 3-1 3-4 1-6-2-2-2-4 0-6 2-2 1-5-2-5Z"/>',
  body: '<circle cx="12" cy="5" r="2.5"/><path d="M12 8v7M12 9l-4 3M12 9l4 3M12 15l-3 5M12 15l3 5"/>',
  paw: '<circle cx="7" cy="9" r="1.8"/><circle cx="12" cy="6.5" r="1.8"/><circle cx="17" cy="9" r="1.8"/><path d="M8 17c0-3 2-5 4-5s4 2 4 5c0 2-2 2-4 2s-4 0-4-2Z"/>',
  membrane: '<path d="M4 8h16M4 16h16"/><circle cx="8" cy="8" r="1.2"/><circle cx="16" cy="8" r="1.2"/><circle cx="8" cy="16" r="1.2"/><circle cx="16" cy="16" r="1.2"/>',
  mito: '<ellipse cx="12" cy="12" rx="9" ry="5.5"/><path d="M6 12c2-3 4 3 6 0s4 3 6 0"/>',
  hex: '<path d="M12 3l7 4v10l-7 4-7-4V7Z"/>',
  shapes: '<rect x="3.5" y="3.5" width="7" height="7" rx="1"/><circle cx="17" cy="7" r="3.5"/><path d="M7 14l4 7H3Z"/>',
  arrow: '<path d="M3 12h14M13 7l5 5-5 5"/>',
  cube: '<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9Z"/><path d="M4 7.5l8 4.5 8-4.5M12 12v9"/>',
  callout: '<path d="M4 5h16v10H9l-5 4Z"/>',
  chart: '<path d="M4 20V10M10 20V4M16 20v-7M2 20h20"/>',
  list: '<path d="M8 6h13M8 12h13M8 18h13"/><circle cx="4" cy="6" r="1"/><circle cx="4" cy="12" r="1"/><circle cx="4" cy="18" r="1"/>',
  micro: '<path d="M6 20h12M9 20v-6a3 3 0 0 1 6 0v2M9 9a3 3 0 0 1 6 0v2M12 11l4 4"/>',
  box: '<path d="M4 7l8-4 8 4v10l-8 4-8-4Z"/><path d="M4 7l8 4 8-4M12 11v10"/>',
  dots: '<circle cx="8" cy="9" r="2"/><circle cx="16" cy="7" r="1.6"/><circle cx="15" cy="15" r="2.2"/><circle cx="7" cy="17" r="1.6"/>',
  _default: '<rect x="4" y="4" width="7" height="7" rx="1.5"/><rect x="13" y="4" width="7" height="7" rx="1.5"/><rect x="4" y="13" width="7" height="7" rx="1.5"/><rect x="13" y="13" width="7" height="7" rx="1.5"/>',
};

/* 分类 id → 图形。素材包新增分类时没登记也有默认格子图标，不会空着。 */
const D_CAT_GLYPH_OF = {
  cell: 'cell', celltype: 'cell', biomed: 'cell', cellstruct: 'cell', subcell: 'mito',
  membrane: 'membrane', bactmem: 'membrane', neuralmem: 'membrane', epithelia: 'membrane',
  mol: 'protein', protein: 'protein', soluble: 'protein', intercell: 'protein',
  pathwayp: 'protein', stromal: 'protein', mapk: 'protein',
  nucleic: 'dna', nucleic2: 'dna',
  lipid: 'hex', lipid2: 'hex', carb: 'hex', glycan2: 'hex', biochem: 'hex',
  compound: 'hex', chemstruct: 'hex', modelkit: 'hex',
  lab: 'flask', labobj: 'flask', tools: 'flask', machinery: 'flask',
  optics: 'micro', medequip: 'micro',
  ml: 'nodes', mlx: 'nodes', llm: 'nodes', topic: 'nodes',
  flow: 'flow',
  tcm: 'leaf', ecology: 'leaf', agriplant: 'leaf', produce: 'leaf', plantanat: 'leaf',
  plantpath: 'leaf', landscape: 'leaf', agriequip: 'leaf', agrisym: 'leaf', food: 'leaf',
  renal: 'kidney',
  anatomy: 'body', repro: 'body',
  species: 'paw', husbandry: 'paw', anagri: 'paw',
  symbol: 'shapes', shape2d: 'shapes', arrowshape: 'arrow', shape3d: 'cube',
  callout: 'callout', graphicon: 'chart', listnum: 'list', nano: 'dots', otheritem: 'box',
};

function dCatGlyph(id, size) {
  const s = size || 18;
  const body = D_CAT_GLYPH[D_CAT_GLYPH_OF[id]] || D_CAT_GLYPH._default;
  return '<svg class="d-catglyph" viewBox="0 0 24 24" width="' + s + '" height="' + s +
    '" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
    body + '</svg>';
}

/* 模板分类：书里第 2 章是流程、第 9 章是版式，另按机制图与模型结构各归一档 */
const D_TPL_CATS = [
  { id: 'all', zh: '全部' }, { id: 'flow', zh: '流程' }, { id: 'pathway', zh: '机制' },
  { id: 'layout', zh: '版式' }, { id: 'ml', zh: '模型结构' },
];

/* 单个内置图标的预览 SVG（可指定配色，用于预设缩略图） */
let _dPrevUid = 0;
function dAssetSvg(a, size, fill, stroke) {
  if (a.file) {
    /* 位图式 SVG 也要在配色缩略图里演示换色，否则用户点色块看不出反馈。 */
    const sz = size || 40;
    if (!fill && !stroke) {
      /* 懒加载 + 异步解码：描摹素材单张 100–170 KB，图标页一次铺 1143 张，
       * 不懒加载会把渲染进程拖死（实测弹窗打开后截图、脚本全部超时）。 */
      return '<img src="/static/' + dEsc(a.file) + '" width="' + sz +
        '" height="' + sz + '" alt="' + dEsc(a.zh || '') + '" loading="lazy" decoding="async">';
    }
    const rgb = (h) => {
      const s = String(h || '#888888').replace('#', '');
      const n = s.length === 3 ? s.split('').map((c) => c + c).join('') : s;
      const v = parseInt(n.slice(0, 6), 16);
      return [((v >> 16) & 255) / 255, ((v >> 8) & 255) / 255, (v & 255) / 255];
    };
    const lo = rgb(stroke || '#2b3245').map((v) => v * 0.35);
    const hi = rgb(fill || '#ffffff').map((v) => v + (1 - v) * 0.55);
    const fid = 'pv' + (++_dPrevUid);
    return '<svg viewBox="0 0 100 100" width="' + sz + '" height="' + sz + '">' +
      '<defs><filter id="' + fid + '" color-interpolation-filters="sRGB">' +
      '<feColorMatrix type="matrix" values="0.33 0.33 0.33 0 0 0.33 0.33 0.33 0 0 0.33 0.33 0.33 0 0 0 0 0 1 0"/>' +
      '<feComponentTransfer>' +
      '<feFuncR type="table" tableValues="' + lo[0].toFixed(3) + ' ' + hi[0].toFixed(3) + '"/>' +
      '<feFuncG type="table" tableValues="' + lo[1].toFixed(3) + ' ' + hi[1].toFixed(3) + '"/>' +
      '<feFuncB type="table" tableValues="' + lo[2].toFixed(3) + ' ' + hi[2].toFixed(3) + '"/>' +
      '</feComponentTransfer></filter></defs>' +
      '<image href="/static/' + dEsc(a.file) + '" width="100" height="100" filter="url(#' + fid + ')"/></svg>';
  }
  const ink = stroke || '#2b3245';
  const f = fill || '#ffffff';
  const body = DrawAssets.paint ? DrawAssets.paint(a, fill, stroke) : String(a.svg || '')
    .replace(/class="s"/g, 'fill="none" stroke="' + ink + '" stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round"')
    .replace(/class="f"/g, 'fill="' + f + '" stroke="' + ink + '" stroke-width="1.7" stroke-linejoin="round"');
  return '<svg viewBox="0 0 100 100" width="' + (size || 40) + '" height="' + (size || 40) + '">' + body + '</svg>';
}

function dInsertAsset(assetId, point) {
  const a = DrawAssets.byId(assetId);
  if (!a) return;
  const c = DrawState.scene.canvas;
  const size = 110;
  /* 落点取「当前可视区域中心」，不是画布几何中心。
   * 大画布/海报滚到局部时，几何中心在屏幕外，用户会以为没插进去。 */
  let cx = c.w / 2, cy = c.h / 2;
  try {
    const stage = $d('#d-stage'), svg = $d('#d-svg');
    if (stage && svg && svg.getScreenCTM && svg.createSVGPoint) {
      const r = stage.getBoundingClientRect();
      const pt = svg.createSVGPoint();
      pt.x = r.left + r.width / 2; pt.y = r.top + r.height / 2;
      const q = pt.matrixTransform(svg.getScreenCTM().inverse());
      cx = q.x; cy = q.y;
    }
  } catch (e) { /* 保留几何中心 */ }
  if (point) { cx = point.x; cy = point.y; }
  const o = { id: DrawCore.uid(), type: 'icon', asset: assetId,
    x: Math.round(Math.max(0, Math.min(c.w - size, cx - size / 2))),
    y: Math.round(Math.max(0, Math.min(c.h - size, cy - size / 2))),
    w: size, h: size, z: dNextZ(), fill: '#ffffff', stroke: '#2b3245' };
  DrawState.scene.objects.push(o);
  DrawState.sel = [o.id];
  dCommit();
}

function dInsertTemplate(sc, point) {
  const objs = (sc.objects || []).map((x) => Object.assign({}, x));
  const tb = DrawCore.unionBox(objs);
  if (tb) {
    /* 模板按当前可视区域居中，避免插到画布外围看不见。 */
    let cx = DrawState.scene.canvas.w / 2, cy = DrawState.scene.canvas.h / 2;
    try {
      const stage = $d('#d-stage'), svg = $d('#d-svg');
      if (stage && svg && svg.getScreenCTM && svg.createSVGPoint) {
        const r = stage.getBoundingClientRect();
        const pt = svg.createSVGPoint();
        pt.x = r.left + r.width / 2; pt.y = r.top + r.height / 2;
        const q = pt.matrixTransform(svg.getScreenCTM().inverse());
        cx = q.x; cy = q.y;
      }
    } catch (e) { /* 用几何中心 */ }
    const canvas = DrawState.scene.canvas;
    // 在已有内容的画布上拖入模板时，预留相邻分图的空间。
    const fraction = point && DrawState.scene.objects.length ? 0.48 : 1;
    if (point) { cx = point.x; cy = point.y; }
    const scale = Math.min(1, (canvas.w - 20) * fraction / tb.w, (canvas.h - 20) * fraction / tb.h);
    const w = tb.w * scale, h = tb.h * scale;
    const x = Math.max(10, Math.min(cx - w / 2, canvas.w - w - 10));
    const y = Math.max(10, Math.min(cy - h / 2, canvas.h - h - 10));
    objs.forEach(o => dPlaceMember(o, o, tb, x, y, scale, scale));
  }
  const gid = 'tpl' + Date.now().toString(36);
  const base = dNextZ();
  objs.forEach((x, i) => { x.group = gid; x.z = base + i; });
  DrawState.scene.objects = DrawState.scene.objects.concat(objs);
  DrawState.sel = objs.map((x) => x.id);
  dCommit();
}

function dLibraryDialog(opt) {
  const opt2 = opt || {};
  const mode = opt2.mode || 'insert';
  const st = { tab: opt2.tab || (mode === 'insert' ? 'all' : 'icons'), cat: null, tcat: 'all', q: '',
    style: opt2.style || 'all', more: false, catsAll: false, limit: 240 };
  const old = $d('#d-libdlg');
  if (old) old.remove();

  /* 模板只在「插入 / 新建」里出现。替换模式下点模板会往画布里加一组对象，
   * 和「替换选中图元」这个动作不是一回事，干脆不给入口。 */
  const canTpl = mode === 'insert' || mode === 'newdoc';
  const mask = document.createElement('div');
  mask.id = 'd-libdlg';
  mask.className = 'd-libmask';
  mask.innerHTML = '<div class="d-libpanel">' +
    '<div class="d-libhead" data-jstip="' + (DLang === 'zh' ? '按住拖动窗口' : 'Drag to move') + '">' +
    '<b>' + flIco('tpl') + (DLang === 'zh' ? '图标与模板' : 'Icons and templates') + '</b>' +
    '<button class="d-dlg-x" id="lb-x">✕</button></div>' +
    '<div class="d-libsearch"><svg class="d-libmag" viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5L21 21"/></svg><input id="lb-q" placeholder="' +
    (DLang === 'zh' ? '搜索：细胞 线粒体 T 细胞 卷积' : 'Search icons') + '"></div>' +
    '<div class="d-libtabs">' +
      '<button data-tab="all">' + (DLang === 'zh' ? '全部' : 'All') + '</button>' +
      '<button data-tab="icons">' + (DLang === 'zh' ? '图标' : 'Icons') + ' <span id="lb-ni"></span></button>' +
      (canTpl ? '<button data-tab="tpl">' + (DLang === 'zh' ? '模板' : 'Templates') + ' <span id="lb-nt"></span></button>' : '') +
    '</div>' +
    '<div class="d-libstyles" id="lb-styles">' +
      '<button data-style="all"' + (st.style === 'all' ? ' class="on"' : '') + '>' +
      (DLang === 'zh' ? '全部风格' : 'All styles') + '</button>' +
      (DrawAssets.styles || [{ id: 'line', zh: '线稿' }]).map((s) =>
        '<button data-style="' + s.id + '"' + (s.id === st.style ? ' class="on"' : '') + '>' +
        dEsc(s.zh) + '</button>').join('') +
    '</div>' +
    '<div class="d-libbody" id="lb-body"></div>' +
    '<div class="d-libfoot" id="lb-foot">' +
      (mode === 'insert'
        ? (DLang === 'zh' ? '点图标插入画布，可继续点多个' : 'Click to insert; panel stays open')
        : mode === 'newdoc'
          ? (DLang === 'zh' ? '选择图标或模板新建画布' : 'Select an icon or template to start')
          : (DLang === 'zh' ? '点图标替换选中对象' : 'Click to replace the selection')) +
    '</div></div>';
  document.body.appendChild(mask);

  const body = $d('#lb-body', mask);
  const q = (id) => $d('#' + id, mask);

  /* 图标库浮窗自由拖动：按住标题栏移动，位置 clamp 在视口内。
   * 面板原本是 mask 的 flex 子项，拖之前先转成 fixed，避免被 flex 拉回原位。 */
  const panel = $d('.d-libpanel', mask);
  const head = $d('.d-libhead', mask);
  let ldrag = null;
  head.addEventListener('pointerdown', (ev) => {
    if (ev.target.closest('button')) return;
    const r = panel.getBoundingClientRect();
    panel.style.position = 'fixed';
    panel.style.left = r.left + 'px';
    panel.style.top = r.top + 'px';
    panel.style.margin = '0';
    ldrag = { dx: ev.clientX - r.left, dy: ev.clientY - r.top };
    try { head.setPointerCapture(ev.pointerId); } catch (e) { /* 忽略 */ }
    ev.preventDefault();
  });
  head.addEventListener('pointermove', (ev) => {
    if (!ldrag) return;
    const w = panel.offsetWidth || 352;
    panel.style.left = Math.max(4, Math.min(window.innerWidth - w - 4, ev.clientX - ldrag.dx)) + 'px';
    panel.style.top = Math.max(4, Math.min(window.innerHeight - 80, ev.clientY - ldrag.dy)) + 'px';
  });
  head.addEventListener('pointerup', () => { ldrag = null; });
  head.addEventListener('pointercancel', () => { ldrag = null; });

  /* 风格筛选：全部（默认，和 BioRender 一样混合展示）；线稿 = 平台原有矢量；
   * 淡彩/高对比 = DeepSeek 重绘的单文件 SVG。 */
  const searchItems = (kw, cat) => DrawAssets.search(kw, cat).filter((a) => {
    if (!st.style || st.style === 'all') return true;
    return st.style === 'line' ? !a.style : a.style === st.style;
  });
  const countItems = () => searchItems('', st.cat && st.cat !== 'all' ? st.cat : 'all').length;

  /* 热门分类：先放临床最常用的一组，再按素材量补足；不足 4 个的分类不进热门。 */
  const POP_ORDER = ['cell', 'celltype', 'labobj', 'anatomy', 'protein', 'nucleic', 'species',
    'subcell', 'membrane', 'cellstruct', 'lipid', 'mlx', 'flow', 'tcm', 'renal', 'lab', 'mol', 'ml'];
  const popCats = () => {
    const rank = (id) => { const i = POP_ORDER.indexOf(id); return i < 0 ? 99 : i; };
    return DrawAssets.cats
      .map((c) => ({ c, n: searchItems('', c.id).length }))
      .filter((x) => x.n >= 4)
      .sort((a, b) => (rank(a.c.id) - rank(b.c.id)) || (b.n - a.n))
      .map((x) => x.c);
  };

  /* 四联预览的取图：彩色示意优先（观感接近 BioRender 的插画），不够再用线稿补位。 */
  const pickThumbs = (catId, n) => {
    const list = searchItems('', catId);
    const out = [];
    const push = (a) => { if (a && out.length < n && out.indexOf(a) < 0) out.push(a); };
    if (catId === 'celltype') {
      for (const key of ['tcell', 'bcell', 'macrophage', 'neutrophil']) {
        push(list.find(a => a.featured && a.id.endsWith('_' + key)));
      }
    }
    list.filter(a => a.featured).forEach(push);
    list.filter(a => a.style === 'schematic').forEach(push);
    list.forEach(push);
    return out;
  };

  const popRow = (c) => {
    const items = pickThumbs(c.id, 4);
    const stars = dStarredAssets();
    return '<div class="d-libpop">' +
      '<div class="d-libpoph"><b>' + dEsc(c.zh) + '</b>' +
      '<button class="d-libpopmore" data-cat="' + c.id + '">' +
      (DLang === 'zh' ? '查看全部' : 'View all') + ' ›</button></div>' +
      '<div class="d-libpopthumbs">' + items.map((a) =>
        dStarCard(a, '<button type="button" class="d-libpopcell" data-asset="' + a.id + '" title="' + dEsc(a.zh + ' / ' + (a.en || '')) + '">' +
        dAssetSvg(a, 72) + '<span>' + dEsc(DLang === 'zh' ? a.zh : a.en) + '</span></button>', stars)).join('') +
      '</div></div>';
  };

  const apply = (assetId) => {
    if (mode === 'newdoc') {
      const s = DrawCore.blank();
      s.objects.push({ id: DrawCore.uid(), type: 'icon', asset: assetId, x: 320, y: 215, w: 200, h: 200, z: 1 });
      const doc = DrawStore.create(DrawAssets.byId(assetId).zh, s);
      mask.remove();
      location.hash = '#/figlab/e/' + doc.id;
      return;
    }
    const a = DrawAssets.byId(assetId);
    if (!a) return;
    if (mode === 'insert') {
      dInsertAsset(assetId);
      toast((DLang === 'zh' ? '已插入：' : 'Inserted: ') + a.zh, false);
      return;
    }
    const tgt = DrawState.scene.objects.find((x) => x.id === opt2.targetId);
    if (!tgt) { toast(DLang === 'zh' ? '对象已不在画布上' : 'Object missing', true); return; }
    const from = tgt.asset;
    if (mode === 'replaceAll') {
      let n = 0;
      DrawState.scene.objects.forEach((x) => {
        if (x.type === 'icon' && x.asset === from) {
          x.asset = assetId; delete x.src; delete x.crop; n += 1;
        }
      });
      dCommit();
      toast((DLang === 'zh' ? '已替换 ' : 'Replaced ') + n + (DLang === 'zh' ? ' 个同类图元' : ' icons'));
    } else {
      tgt.asset = assetId; delete tgt.src; delete tgt.crop;
      dCommit();
      toast((DLang === 'zh' ? '已替换为：' : 'Replaced with: ') + a.zh);
    }
    mask.remove();
  };

  const grid = (items) => {
    if (!items.length) return '<div class="d-libnone">' + (DLang === 'zh' ? '没有匹配的素材' : 'Nothing found') + '</div>';
    /* 分批铺：全部风格下素材 3000+，一次插完会卡住渲染进程。
     * 先给 240 个，剩下的点「显示更多」按需追加。 */
    const rank = a => a.featured ? 2 : a.style === 'schematic' ? 1 : 0;
    const vis = [...items].sort((a, b) => rank(b) - rank(a)).slice(0, st.limit || 240);
    const stars = dStarredAssets();
    return '<div class="d-libgrid2">' + vis.map((a) => dStarCard(a,
      '<button type="button" class="d-libcell" data-asset="' + a.id + '" title="' +
      dEsc(a.zh + (a.symbol ? ' · 分类符号' : ' / ' + (a.en || ''))) + '">' +
      dAssetSvg(a, 64) + '<span>' + dEsc(a.zh) + '</span></button>', stars)).join('') + '</div>' +
      (items.length > vis.length
        ? '<button class="d-showmore" data-libmore="1">' +
          (DLang === 'zh'
            ? '显示更多 · 剩余 ' + (items.length - vis.length)
            : 'Show more · ' + (items.length - vis.length) + ' left') + '</button>'
        : '');
  };

  const render = () => {
    /* 「显示更多」是往下追加，重渲染后停在原地才有意义；换页签/分类则回到顶部。 */
    const keepTop = st.keepScroll ? body.scrollTop : 0;
    st.keepScroll = false;
    $$d('[data-tab]', mask).forEach((b) => b.classList.toggle('on', b.getAttribute('data-tab') === st.tab));
    /* 替换模式没有模板页签，计数元素可能不存在；不能直接写 textContent。 */
    q('lb-styles').hidden = st.tab === 'tpl';
    q('lb-q').placeholder = st.tab === 'tpl' ? (DLang === 'zh' ? '搜索模板、用途或模型名称' : 'Search templates') :
      (DLang === 'zh' ? '搜索图标，例如 线粒体、肾脏、T 细胞' : 'Search icons');
    body.classList.toggle('templates', st.tab === 'tpl');
    const niEl = q('lb-ni');
    if (niEl) niEl.textContent = searchItems('', 'all').length;
    const ntEl = q('lb-nt');
    if (ntEl) ntEl.textContent = DrawCore.TEMPLATES.length;

    if (st.q) {
      const list = st.tab === 'tpl' ? [] : searchItems(st.q, st.cat || 'all');
      body.innerHTML = (st.tab === 'tpl' ? '' : '<div class="d-libsec">' + (DLang === 'zh' ? '搜索结果' : 'Results') +
        ' · ' + list.length + '</div>' + grid(list)) +
        (st.tab !== 'icons' && canTpl ? '<div class="d-libsec">' + (DLang === 'zh' ? '模板' : 'Templates') + '</div>' + tplGrid(st.q) : '');
    } else if (st.cat) {
      const list = searchItems('', st.cat);
      body.innerHTML = '<div class="d-libback" id="lb-back">‹ ' +
        ((DrawAssets.cats.find((c) => c.id === st.cat) || {}).zh || st.cat) + '</div>' + grid(list);
      if ($d('#lb-back', mask)) $d('#lb-back', mask).onclick = () => { st.cat = null; st.limit = 240; render(); };
    } else if (st.tab === 'tpl') {
      body.innerHTML = '<div class="d-tplchips">' + D_TPL_CATS.map((c2) =>
        '<button data-tcat="' + c2.id + '"' + ((st.tcat || 'all') === c2.id ? ' class="on"' : '') + '>' +
        c2.zh + '</button>').join('') + '</div>' + tplGrid('', st.tcat || 'all');
    } else if (st.tab === 'icons') {
      /* 图标页签直接铺全部图标：替换图元时人只想快点找一张，
       * 再点一次分类只是多一步。分类仍在「全部」页签里。 */
      const all = searchItems('', 'all');
      body.innerHTML = '<div class="d-libsec">' + (DLang === 'zh' ? '全部图标' : 'All icons') +
        ' · ' + all.length + '</div>' + grid(all);
    } else {
      /* BioRender 式首屏：热门四联预览 → 显示更多 → 常用模板 → 浏览分类（默认折叠）。
       * 模板放在分类前面：20 张卡片是「马上能改的东西」，71 行分类是目录，目录永远排后面。 */
      const pop = popCats();
      const shown = st.more ? pop : pop.slice(0, 3);
      const cats = DrawAssets.cats.filter((c) => searchItems('', c.id).length);
      const catsShown = st.catsAll ? cats : cats.slice(0, 16);
      body.innerHTML = '<div class="d-libsec">' + (DLang === 'zh' ? '热门素材' : 'Popular') + '</div>' +
        '<div class="d-featured">' + shown.map(popRow).join('') + '</div>' +
        (pop.length > 3
          ? '<button class="d-showmore" id="lb-more">' +
            (st.more ? (DLang === 'zh' ? '收起' : 'Show less') : (DLang === 'zh' ? '显示更多' : 'Show more')) +
            '</button>'
          : '') +
        (canTpl ? '<div class="d-libsec d-libsec-row">' + (DLang === 'zh' ? '常用模板' : 'Templates') +
          '<button class="d-libpopmore" data-libtplall="1">' +
          (DLang === 'zh' ? '全部 ' : 'All ') + DrawCore.TEMPLATES.length + ' ›</button></div>' +
          tplGrid('', 'all', 3) : '') +
        '<div class="d-libsec d-libsec-row" style="margin-top:8px">' +
          (DLang === 'zh' ? '浏览分类' : 'Browse categories') +
          '<button class="d-libpopmore" data-libcats="1">' +
          (st.catsAll
            ? (DLang === 'zh' ? '收起' : 'Collapse')
            : (DLang === 'zh' ? '全部 ' + cats.length : 'All ' + cats.length) + ' ›') + '</button></div>' +
        catsShown.map((c) => {
          const n = searchItems('', c.id).length;
          return '<div class="d-catrow" data-cat="' + c.id + '">' +
            '<span class="d-catico">' + dCatGlyph(c.id) + '</span>' +
            '<span class="d-catname">' + dEsc(c.zh) + '</span>' +
            '<span class="d-catn">' + n + '</span><span class="d-catgo">›</span></div>';
        }).join('');
      const moreBtn = $d('#lb-more', mask);
      if (moreBtn) moreBtn.onclick = () => { st.more = !st.more; render(); };
    }

    if (keepTop) body.scrollTop = keepTop;

    /* 事件委托：素材格里是 <img>，模板格里有 <img>+文字，
     * 逐个子元素绑 onclick 一旦重渲染或点中图片边缘就会丢。
     * 统一挂在 body 上，点整格任意位置都算。 */
    body.onclick = (ev) => {
      const star = ev.target.closest('[data-star]');
      if (star) return dToggleStar(star);
      const preview = ev.target.closest('[data-preview-template]');
      if (preview) return flPreviewTemplate(preview.dataset.previewTemplate, useTemplate);
      const more = ev.target.closest('[data-libmore]');
      if (more) { st.keepScroll = true; st.limit = (st.limit || 240) + 240; render(); return; }
      if (ev.target.closest('[data-libtplall]')) { st.tab = 'tpl'; st.cat = null; render(); return; }
      if (ev.target.closest('[data-libcats]')) { st.catsAll = !st.catsAll; render(); return; }
      const asset = ev.target.closest('[data-asset]');
      if (asset) { apply(asset.getAttribute('data-asset')); return; }
      const cat = ev.target.closest('[data-cat]');
      if (cat) { st.limit = 240; st.cat = cat.getAttribute('data-cat'); render(); return; }
      const tcat = ev.target.closest('[data-tcat]');
      if (tcat) { st.tcat = tcat.getAttribute('data-tcat'); render(); return; }
      const el = ev.target.closest('[data-tpl]');
      if (!el) return;
      const t = DrawCore.TEMPLATES.find((x) => x.id === el.getAttribute('data-tpl'));
      if (!t) return;
      useTemplate(t, t.build());
    };
  };

  function useTemplate(t, scene) {
    mask.remove();
    if (mode === 'newdoc') {
      location.hash = '#/figlab/e/' + DrawStore.create(t.zh, scene).id;
      return;
    }
    dInsertTemplate(scene);
    toast((DLang === 'zh' ? '已加入模板（整组可缩放）：' : 'Template added (group resizable): ') + t.zh);
  }

  const tplGrid = (kw, cat, limit) => {
    const list = DrawCore.TEMPLATES.filter((t) => {
      if (cat && cat !== 'all' && t.cat !== cat) return false;
      if (!kw) return true;
      return (t.zh + t.id + (t.note || '')).toLowerCase().indexOf(kw.toLowerCase()) >= 0;
    });
    if (!list.length) return '<div class="d-libnone">' +
      (DLang === 'zh' ? '没有匹配的模板' : 'No templates') + '</div>';
    const vis = limit ? list.slice(0, limit) : list;
    return '<div class="d-tplgrid">' + vis.map((t) => flTemplateCard(t,
      '<button type="button" class="d-tplcell" data-tpl="' + t.id + '" title="' + dEsc(t.note || '') + '">' +
      '<img src="' + (flTplThumbs()[t.id] || DrawCore.thumbSvg(t.build())) + '" alt="" loading="lazy">' +
      '<div class="d-tplmeta"><b>' + dEsc(t.zh) + '</b>' +
      '<i>' + dEsc(t.note || '') + '</i></div></button>')).join('') + '</div>';
  };

  q('lb-x').onclick = () => mask.remove();
  mask.addEventListener('click', (ev) => { if (ev.target === mask) mask.remove(); });
  $$d('[data-tab]', mask).forEach((b) => {
    b.onclick = () => { st.tab = b.getAttribute('data-tab'); st.cat = null; st.limit = 240; render(); };
  });
  $$d('[data-style]', mask).forEach((b) => {
    b.onclick = () => {
      st.style = b.getAttribute('data-style');
      st.cat = null;
      st.limit = 240;
      $$d('[data-style]', mask).forEach((x) => x.classList.toggle('on', x === b));
      render();
    };
  });
  q('lb-q').oninput = (ev) => { st.q = ev.target.value.trim(); st.limit = 240; render(); };
  mask.addEventListener('keydown', ev => {
    ev.stopPropagation();
    if (ev.key === 'Escape') mask.remove();
  });
  render();
  q('lb-q').focus({preventScroll: true});
}

/* 表格：直接插入 4×4 骨架，落点放在画布中间偏上，避免压住已有对象 */
function dAddTable() {
  const c = DrawState.scene.canvas;
  const w = 460, h = 200;
  const t = DrawCore.makeTable({
    x: Math.round(c.w / 2 - w / 2), y: Math.round(c.h / 2 - h / 2),
    w, h, z: dNextZ(),
  });
  t.id = DrawCore.uid();
  t.type = 'table';
  DrawState.scene.objects.push(t);
  DrawState.sel = [t.id];
  dCommit();
  toast(DLang === 'zh' ? '表格已插入：点单元格改字，右栏加行加列' : 'Table inserted');
}

function dChartDialog() {
  const c = DrawState.scene.canvas;
  const mask = document.createElement('div');
  mask.className = 'd-modal';
  mask.innerHTML =
    '<div class="d-dialog d-dlg-wide">' +
      '<div class="d-dlg-h"><b>' + (DLang === 'zh' ? '数据图' : 'Data chart') + '</b>' +
        '<button class="d-dlg-x">✕</button></div>' +
      '<div class="d-dlg-body">' +
        '<div class="d-dlg-form" style="flex:0 0 300px">' +
          '<label class="d-fl">' + (DLang === 'zh' ? '粘贴数据（Excel / CSV，首行表头）' : 'Paste data (Excel / CSV)') + '</label>' +
          '<textarea id="ch-data" rows="9" placeholder="Group\tCtrl\tTreat&#10;Sham\t12.1\t11.8&#10;CKD\t28.4\t19.6"></textarea>' +
          '<div class="d-row"><button class="btn sm" id="ch-sample">' + (DLang === 'zh' ? '填入示例' : 'Sample') + '</button>' +
          '<button class="btn sm" id="ch-file">' + (DLang === 'zh' ? '导入 Excel / CSV' : 'Excel / CSV file') + '</button></div>' +
          '<label class="d-fl">' + T('shape') + '</label>' +
          '<select id="ch-type"><option value="bar">' + (DLang === 'zh' ? '柱状图' : 'Bar') + '</option>' +
          '<option value="line">' + (DLang === 'zh' ? '折线图' : 'Line') + '</option>' +
          '<option value="scatter">' + (DLang === 'zh' ? '散点图' : 'Scatter') + '</option>' +
          '<option value="box">' + (DLang === 'zh' ? '箱线图' : 'Box') + '</option>' +
          '<option value="pie">' + (DLang === 'zh' ? '饼图' : 'Pie') + '</option></select>' +
          '<label class="d-fl">' + (DLang === 'zh' ? '标题 / X 轴' : 'Title / X label') + '</label>' +
          '<input id="ch-title" type="text" placeholder="' + (DLang === 'zh' ? '可选' : 'optional') + '">' +
          '<input id="ch-xlabel" type="text" placeholder="' + (DLang === 'zh' ? '可选' : 'optional') + '">' +
          '<div class="d-note">' + (DLang === 'zh'
            ? '第一列当分组标签，其余列当数值序列。插入后是矢量，可缩放、可与示意图拼版。'
            : 'First column = labels, others = numeric series. Inserted as vector.') + '</div>' +
        '</div>' +
        '<div class="d-dlg-prev"><img id="ch-prev" alt=""></div>' +
      '</div>' +
      '<div class="d-dlg-f"><button class="btn" id="ch-cancel">' + (DLang === 'zh' ? '取消' : 'Cancel') + '</button>' +
      '<button class="btn primary" id="ch-add">' + (DLang === 'zh' ? '插入画布' : 'Insert') + '</button></div>' +
    '</div>';
  document.body.appendChild(mask);

  const close = () => mask.remove();
  mask.addEventListener('click', (e) => { if (e.target === mask || e.target.classList.contains('d-dlg-x')) close(); });
  $d('#ch-cancel').onclick = close;

  const ta = $d('#ch-data');
  ta.value = 'Group\tControl\tTreatment\nSham\t12.1\t11.8\nCKD 3\t18.4\t15.2\nCKD 5\t28.4\t19.6';

  const buildChart = () => {
    const type = $d('#ch-type').value;
    const t = dParseTable(ta.value);
    if (!t) return null;
    return {
      type: 'chart', chart: type, rows: t.rows, header: t.header,
      title: $d('#ch-title').value.trim(), xlabel: $d('#ch-xlabel').value.trim(),
      x: 0, y: 0, w: 380, h: 260, z: 1,
    };
  };

  const refresh = () => {
    const o = buildChart();
    const img = $d('#ch-prev');
    if (!o) { img.removeAttribute('src'); return; }
    const tmp = { canvas: { w: 380, h: 260, bg: '#ffffff' }, objects: [o] };
    img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(DrawCore.sceneToSvg(tmp));
  };

  ['#ch-type', '#ch-title', '#ch-xlabel'].forEach((sel) => {
    $d(sel).addEventListener('input', refresh);
  });
  $d('#ch-type').onchange = refresh;
  ta.addEventListener('input', () => { clearTimeout(dChartDialog._t); dChartDialog._t = setTimeout(refresh, 250); });

  $d('#ch-sample').onclick = () => {
    ta.value = 'Group\tControl\tTreatment\nSham\t12.1\t11.8\nCKD 3\t18.4\t15.2\nCKD 5\t28.4\t19.6';
    refresh();
  };
  $d('#ch-file').onclick = () => {
    const inp = document.createElement('input');
    inp.type = 'file';
    inp.accept = '.xlsx,.xls,.csv,.tsv,.txt';
    inp.onchange = async () => {
      const f = inp.files && inp.files[0];
      if (!f) return;
      if (/\.(xlsx|xls)$/i.test(f.name)) {
        const fd = new FormData();
        fd.append('file', f);
        try {
          const res = await fetch('/api/draw/table', { method: 'POST', body: fd });
          const d = await res.json();
          if (!res.ok || d.ok === false) throw new Error(d.detail || d.error || '读取失败');
          ta.value = [d.header.join('\t')].concat((d.rows || []).map((r) => r.join('\t'))).join('\n');
          refresh();
          toast('已读取：' + f.name + '（' + (d.rows || []).length + ' 行）');
        } catch (e) { toast('表格读取失败：' + e.message, true); }
      } else {
        const fr = new FileReader();
        fr.onload = () => { ta.value = String(fr.result); refresh(); };
        fr.readAsText(f);
      }
    };
    inp.click();
  };

  refresh();

  $d('#ch-add').onclick = () => {
    const o = buildChart();
    if (!o) { toast(DLang === 'zh' ? '数据解析不出来，检查是不是首行表头' : 'Cannot parse data', true); return; }
    o.id = DrawCore.uid();
    o.z = dNextZ();
    o.x = Math.round(c.w / 2 - o.w / 2);
    o.y = Math.round(c.h / 2 - o.h / 2);
    o.stroke = '#333f4f';
    DrawState.scene.objects.push(o);
    DrawState.sel = [o.id];
    close();
    dCommit();
  };
}

function dExportMenu() {
  const pop = dPop($d('#d-export'),
    '<button data-e="svg">SVG ' + (DLang === 'zh' ? '矢量' : 'vector') + '</button>' +
    '<button data-e="png">PNG 2400 px</button>' +
    '<button data-e="png4">PNG 3360 px (300dpi)</button>' +
    '<button data-e="json">JSON ' + (DLang === 'zh' ? '工程' : 'project') + '</button>');
  pop.addEventListener('click', (e) => {
    const b = e.target.closest('button');
    if (!b) return;
    const v = b.dataset.e;
    if (v === 'svg') dExportSvg();
    if (v === 'png') dExportPng(2400);
    if (v === 'png4') dExportPng(3360);
    if (v === 'json') dDownload(dName() + '.json', new Blob([JSON.stringify(DrawState.scene, null, 1)], { type: 'application/json' }));
    pop.remove();
  });
}

function dToolbarState() {
  const t = DrawState.tool;
  const btn = $d('#d-insert');
  if (btn) btn.classList.toggle('on', !!t && !t.arrow);
  $d('#d-arrow')?.classList.toggle('on', !!t?.arrow);
  const stage = $d('#d-stage');
  if (stage) stage.style.cursor = t ? 'crosshair' : 'default';
}

/* ============================== 基础动作 ============================== */

function dAddText() {
  const c = DrawState.scene.canvas;
  const o = { id: DrawCore.uid(), type: 'text', x: c.w / 2, y: c.h / 2,
    text: DLang === 'zh' ? '双击改字' : 'Double-click to edit', size: 16, z: dNextZ() };
  DrawState.scene.objects.push(o);
  DrawState.sel = [o.id];
  dCommit();
  const ta = $d('#d-text');
  if (ta) { ta.focus(); ta.select(); }
}

/* 素材面板 */
function dRenderLib() {
  const box = $d('#d-lib');
  if (!box) return;
  const list = DrawLib.list();
  box.innerHTML = list.length
    ? '<div class="d-libgrid">' + list.map((a) =>
      '<div class="d-libitem" data-aid="' + a.id + '" title="' + dEsc(a.name) + '">' +
      '<img src="' + a.src + '" alt=""><span class="d-libx" data-del="' + a.id + '">✕</span></div>').join('') + '</div>'
    : '<div class="d-libempty">' + (DLang === 'zh' ? '还没有素材' : 'No assets yet') + '</div>';

  $$d('[data-aid]', box).forEach((el) => {
    el.onclick = (ev) => {
      if (ev.target.dataset.del) return;
      dInsertLib(el.getAttribute('data-aid'));
    };
  });
  $$d('[data-del]', box).forEach((el) => {
    el.onclick = (ev) => { ev.stopPropagation(); DrawLib.remove(el.getAttribute('data-del')); dRenderLib(); };
  });
}

function dInsertLib(id) {
  const a = DrawLib.list().find((x) => x.id === id);
  if (!a) return;
  const c = DrawState.scene.canvas;
  const k = Math.min(1, 260 / (a.w || 160));
  const w = Math.round((a.w || 160) * k);
  const h = Math.round((a.h || 120) * k);
  const o = { id: DrawCore.uid(), type: 'icon', asset: '__lib__', src: a.src,
    x: Math.round(c.w / 2 - w / 2), y: Math.round(c.h / 2 - h / 2), w, h, z: dNextZ() };
  DrawState.scene.objects.push(o);
  DrawState.sel = [o.id];
  dCommit();
}

function dImportAsset() {
  const inp = document.createElement('input');
  inp.type = 'file';
  inp.multiple = true;
  inp.accept = '.svg,image/svg+xml,image/png,image/jpeg';
  inp.onchange = () => {
    const files = Array.from(inp.files || []);
    if (!files.length) return;
    files.forEach((f) => {
      const isSvg = /svg/i.test(f.type) || /\.svg$/i.test(f.name);
      const fr = new FileReader();
      fr.onload = () => {
        if (isSvg) {
          const text = String(fr.result);
          const s = dSvgSize(text);
          /* SVG 走 dataURL：保留它自己的渐变与配色，比自己拆 path 再拼更可靠 */
          DrawLib.add({ name: f.name.replace(/\.[^.]+$/, ''), w: s.w, h: s.h, kind: 'svg',
            src: 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(text) });
        } else {
          DrawLib.add({ name: f.name.replace(/\.[^.]+$/, ''), w: 200, h: 150, kind: 'raster',
            src: String(fr.result) });
        }
        dRenderLib();
      };
      if (isSvg) fr.readAsText(f); else fr.readAsDataURL(f);
    });
    toast(T('imported'));
  };
  inp.click();
}

function dPickImage() {  const inp = document.createElement('input');
  inp.type = 'file';
  inp.accept = 'image/*';
  inp.onchange = () => {
    const f = inp.files && inp.files[0];
    if (!f) return;
    const fr = new FileReader();
    fr.onload = () => {
      const c = DrawState.scene.canvas;
      DrawState.scene.objects.push({ id: DrawCore.uid(), type: 'icon', asset: '__image__', src: fr.result,
        x: Math.round(c.w / 2 - 120), y: Math.round(c.h / 2 - 80), w: 240, h: 160, z: dNextZ() });
      dCommit();
      toast(T('imported'));
    };
    fr.readAsDataURL(f);
  };
  inp.click();
}

function dUndo() {
  if (DrawState.history.length < 2) return;
  DrawState.future.push(DrawState.history.pop());
  DrawState.scene = JSON.parse(DrawState.history[DrawState.history.length - 1]);
  DrawState.sel = [];
  dPaint(); dRefreshProps(); dRefreshLayers(); dMarkDirty();
}

function dRedo() {
  if (!DrawState.future.length) return;
  const next = DrawState.future.pop();
  DrawState.history.push(next);
  DrawState.scene = JSON.parse(next);
  DrawState.sel = [];
  dPaint(); dRefreshProps(); dRefreshLayers(); dMarkDirty();
}

function dWireKeys() {
  if (dWireKeys._bound) return;
  dWireKeys._bound = true;
  const flushEdits = () => {
    if ($d('#d-dot.on')) dSave(true);
  };
  window.addEventListener('pagehide', flushEdits);
  window.addEventListener('hashchange', flushEdits, true);
  document.addEventListener('keydown', (ev) => {
    const library = $d('#d-libdlg');
    if (library) {
      if (ev.key === 'Escape') library.remove();
      return;
    }
    if (!document.getElementById('d-svg')) return;
    const t = ev.target;
    if (t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.tagName === 'SELECT')) return;
    const objs = dSelObjs();

    if (ev.altKey && ev.key.toLowerCase() === 'g') { ev.preventDefault(); dGrayView(!DrawState.grayView); return; }
    if (ev.key === 'Escape') {
      if (DrawState.tool) { DrawState.tool = null; dToolbarState(); return; }
      if ($d('.d-focus') && !$d('.d-modal, .d-pmask, .d-pop')) { $d('#d-focus').click(); return; }
      DrawState.sel = [];
      dPaint(); dRefreshProps(); dRefreshLayers();
      return;
    }
    if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === 's') { ev.preventDefault(); dSave(false); return; }
    if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === 'z') {
      ev.preventDefault(); if (ev.shiftKey) dRedo(); else dUndo(); return;
    }
    if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === 'd') { ev.preventDefault(); dObjAction('dup'); return; }
    if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === 'a') { ev.preventDefault(); dSelectAll(); return; }
    if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === 'c') { ev.preventDefault(); dCopySel(); return; }
    if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === 'x') { ev.preventDefault(); dCutSel(); return; }
    if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === 'v') { ev.preventDefault(); dPaste(); return; }
    if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === 'l') { ev.preventDefault(); dObjAction('lock'); return; }
    if (ev.key === 'Delete' || ev.key === 'Backspace') {
      if (objs.length) { ev.preventDefault(); dObjAction('del'); }
      return;
    }
    if (objs.length && ev.key.indexOf('Arrow') === 0) {
      ev.preventDefault();
      const step = ev.shiftKey ? 10 : 1;
      objs.forEach((o) => {
        if (ev.key === 'ArrowLeft') dShift(o, -step, 0);
        if (ev.key === 'ArrowRight') dShift(o, step, 0);
        if (ev.key === 'ArrowUp') dShift(o, 0, -step);
        if (ev.key === 'ArrowDown') dShift(o, 0, step);
      });
      dPaint(); dRefreshProps();
      clearTimeout(dWireKeys._t);
      dWireKeys._t = setTimeout(() => dCommit(), 400);
    }
  });
}

try {
  const saved = localStorage.getItem('kunai.draw.lang');
  if (saved === 'en' || saved === 'zh') DLang = saved;
} catch (e) { /* 忽略 */ }
