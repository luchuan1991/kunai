/* Figure 工作台 v2 页面冒烟（jsdom 打真实服务）
 *
 * 覆盖：多画布列表、进编辑器、中英切换、预览/保存/导出/退出，
 * 以及基础图形（线段/形状）能插入、能被自由拉伸。
 *
 * 运行：node webapp/tests/figlab_smoke.js http://127.0.0.1:8126
 */
'use strict';
const { loadPage, waitFor } = require('./_page');

const BASE = process.argv[2] || 'http://127.0.0.1:8000';

(async () => {
  const { win, doc, errors, sleep } = await loadPage(BASE, '#/figlab');
  const results = [];
  const $$closePop = () => win.eval("document.querySelectorAll('.d-pop').forEach(function(p){p.remove()})");
const check = (name, ok, detail) => {
    results.push({ name, ok, detail });
    console.log((ok ? '  ok   ' : '  FAIL ') + name + (detail ? '  → ' + detail : ''));
  };

  const arrived = await waitFor(doc, '.d-grid', sleep);
  check('路由 #/figlab 渲染画布列表', arrived);
  check('列表有新建入口', !!doc.querySelector('#d-new'));
  check('列表有语言切换', !!doc.querySelector('#d-lang2'));

  const nav = [...doc.querySelectorAll('.sidebar .nav-item')].map((a) => a.textContent.trim());
  // 侧栏已把「Figure 工作台」改名为「插图排版」（副标题「示意图」）
  check('侧栏有 Figure 工作台', nav.some((t) => /Figure|插图排版/.test(t)));

  doc.querySelector('#d-new').click();
  await sleep(700);
  const inEditor = await waitFor(doc, '.dapp', sleep);
  check('新建后进入编辑器', inEditor, (win.location.hash || '').slice(0, 26));

  if (!inEditor) { finish(); return; }

  check('顶栏四个动作齐全', ['d-preview', 'd-save', 'd-export', 'd-exit'].every((id) => doc.getElementById(id)));
  check('画布存在且带 defs', !!doc.querySelector('#d-svg') && !!doc.querySelector('#d-svg defs'));
  check('未选中时不显示手柄', !doc.querySelector('[data-handle="se"]'));

  win.eval("DrawState.scene.objects.push({id:'t1',type:'shape',shape:'round',x:100,y:100,w:180,h:90,fill:'#fff',stroke:'#2b3245',width:1.6,z:1});DrawState.sel=['t1'];dCommit();");
  await sleep(250);
  check('形状已渲染', !!doc.querySelector('#d-svg [data-oid="t1"]'));
  check('选中后出现八向手柄', !!doc.querySelector('#d-svg [data-handle="se"]'));

  win.eval("var o=DrawState.scene.objects.find(x=>x.id==='t1');o.w=400;o.h=60;dCommit();");
  await sleep(200);
  const w = win.eval("DrawState.scene.objects.find(x=>x.id==='t1').w");
  const h = win.eval("DrawState.scene.objects.find(x=>x.id==='t1').h");
  check('任意拉长（400×60 不锁比例）', w === 400 && h === 60, w + '×' + h);

  win.eval("DrawState.scene.objects.push({id:'t2',type:'line',x1:40,y1:300,x2:340,y2:300,stroke:'#262626',width:2,curve:'straight',arrowStart:'none',arrowEnd:'none',z:2});dCommit();");
  await sleep(200);
  check('横线已渲染', !!doc.querySelector('#d-svg [data-oid="t2"]'));

  /* 手绘 path 也要有描边颜色/粗细，不能只有 line 才有 */
  win.eval("DrawState.scene.objects.push({id:'p1',type:'path',points:[[100,420],[150,440],[200,500]],stroke:'#262626',width:2,z:3});DrawState.sel=['p1'];dCommit();");
  await sleep(250);
  const pathStroke = doc.getElementById('p-stroke');
  check('手绘线有描边颜色控件', !!pathStroke);
  if (pathStroke) {
    pathStroke.value = '#ff0000';
    pathStroke.dispatchEvent(new win.Event('input', { bubbles: true }));
    await sleep(150);
    check('手绘线改色写入场景',
      win.eval("DrawState.scene.objects.find(o=>o.id==='p1').stroke") === '#ff0000');
  }
  win.eval("DrawState.sel=[];dCommit();");

  doc.getElementById('d-lang').click();
  await sleep(500);
  const en = doc.getElementById('d-save') ? doc.getElementById('d-save').textContent.trim() : '';
  check('切到 EN 按钮变 Save', en === 'Save', en);
  doc.getElementById('d-lang').click();
  await sleep(500);
  check('切回中文', doc.getElementById('d-save').textContent.trim() === '保存');

  doc.getElementById('d-preview').click();
  await sleep(250);
  check('预览浮层出现', !!doc.querySelector('.d-pmask'));
  doc.querySelector('.d-px').click();
  await sleep(150);
  check('预览可关闭', !doc.querySelector('.d-pmask'));

  /* 用户自建矢量素材：导入 → 出现在面板 → 点击插入 */
  const _svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 80"><rect width="120" height="80" fill="#c33"/></svg>';
  win.eval('DrawLib.add({name:"t",w:120,h:80,kind:"svg",src:"data:image/svg+xml;charset=utf-8,"+encodeURIComponent(' + JSON.stringify(_svg) + ')});dRenderLib();');
  await sleep(250);
  check('导入素材出现在面板', !!doc.querySelector('.d-libitem'));
  const before = doc.querySelectorAll('#d-svg [data-oid]').length;
  if (doc.querySelector('.d-libitem')) doc.querySelector('.d-libitem').click();
  await sleep(250);
  check('点击素材插入画布', doc.querySelectorAll('#d-svg [data-oid]').length === before + 1,
    before + ' → ' + doc.querySelectorAll('#d-svg [data-oid]').length);

  /* 导出对话框（对齐 BioRender 的 Export） */
  doc.getElementById('d-export').click();
  await sleep(300);
  check('导出对话框打开', !!doc.querySelector('.d-modal') && !!doc.getElementById('dx-fmt'));
  const fmtOpts = doc.querySelectorAll('#dx-fmt option').length;
  check('导出格式含 PNG/JPG/SVG/PDF', fmtOpts >= 4, fmtOpts + ' 种');
  const firstFmt = doc.querySelector('#dx-fmt option').value;
  check('PDF 排在第一位（默认）', firstFmt === 'pdf', firstFmt);
  doc.querySelector('.d-dlg-x').click();
  await sleep(200);
  check('导出对话框可关闭', !doc.querySelector('.d-modal'));

  /* 导出范围：切到「仅选中对象」后尺寸跟着变 */
  win.eval("DrawState.sel=[DrawState.scene.objects[0].id];dPaint();");
  doc.getElementById('d-export').click();
  await sleep(300);
  const scSel = doc.getElementById('dx-scope');
  if (scSel) {
    scSel.value = 'sel';
    scSel.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(200);
    const txt = doc.getElementById('dx-size').textContent.trim();
    check('导出范围可切到选中对象', /\d+ × \d+ px/.test(txt), txt);
  } else {
    check('导出范围选择器存在', false);
  }
  doc.querySelector('.d-dlg-x').click();
  await sleep(150);

  /* 画布设置（宽高比 / 单位 / 应用） */
  doc.getElementById('d-canvas-edit').click();
  await sleep(250);
  check('画布对话框打开', !!doc.querySelector('#cx-ratio'));
  doc.getElementById('cx-unit').value = 'in';
  doc.getElementById('cx-unit').dispatchEvent(new win.Event('change', { bubbles: true }));
  doc.getElementById('cx-w').value = '10';
  doc.getElementById('cx-h').value = '7';
  doc.getElementById('cx-apply').click();
  await sleep(300);
  const cw = win.eval('DrawState.scene.canvas.w');
  const chh = win.eval('DrawState.scene.canvas.h');
  check('应用画布尺寸 10×7 in ≈ 960×672 px', Math.abs(cw - 960) <= 2 && Math.abs(chh - 672) <= 2, cw + '×' + chh);

  doc.getElementById('d-insert').click();
  await sleep(200);
  const pop = doc.querySelector('.d-pop');
  check('插入菜单可展开', !!pop && pop.querySelectorAll('button').length >= 10,
    pop ? pop.querySelectorAll('button').length + ' 项' : '无');
  const iconBtns = pop ? pop.querySelectorAll('button.d-gl') : [];
  check('插入菜单是纯图标（文字只在悬停提示里）',
    iconBtns.length >= 20 && Array.prototype.every.call(iconBtns, (b) =>
      !b.textContent.trim() && !!b.getAttribute('data-jstip')),
    iconBtns.length + ' 个图标按钮');
  check('形状图标用真几何而非同一个方框', !!pop && pop.querySelectorAll('.d-gl svg').length >= 20,
    pop ? pop.querySelectorAll('.d-gl svg').length + ' 个 svg' : '无');
  check('悬停提示不再叠加原生 title/aria-label', Array.prototype.every.call(iconBtns,
    (b) => !b.hasAttribute('title') && !b.hasAttribute('aria-label')));
  const redoBtn = doc.getElementById('d-redo');
  if (redoBtn) {
    redoBtn.setAttribute('title', '重做');
    redoBtn.setAttribute('aria-label', '重做');
    await sleep(1700);
    check('外部补的 title/aria-label 会被自动摘掉',
      !redoBtn.hasAttribute('title') && !redoBtn.hasAttribute('aria-label'));
  }
  const brBtns = pop ? pop.querySelectorAll('[data-b]') : [];
  check('括号有左右四款（[ ] { }）', brBtns.length === 4 &&
    !!pop.querySelector('[data-b="bracket"][data-fx="1"]') &&
    !!pop.querySelector('[data-b="brace"][data-fx="1"]'), brBtns.length + ' 个');
  if (brBtns.length === 4) {
    brBtns[1].click();                       // 右侧方括号
    check('右侧括号带 flipX 落成工具', win.eval('!!(DrawState.tool && DrawState.tool.flipX)') === true,
      win.eval('JSON.stringify(DrawState.tool)'));
    win.eval('DrawState.tool = null');
  }
  if (pop) pop.remove();

  /* 文件菜单 / 版本历史 / 导出范围 */
  doc.getElementById('d-more').click();
  await sleep(250);
  const fm = doc.querySelector('.d-pop');
  check('文件菜单可展开', !!fm && fm.querySelectorAll('button').length >= 5,
    fm ? fm.querySelectorAll('button').length + ' 项' : '无');
  const verBtn = fm && fm.querySelector('[data-fm="ver"]');
  if (verBtn) verBtn.click();
  await sleep(300);
  check('版本历史面板可打开', !!doc.querySelector('.d-ver') || !!doc.querySelector('#dv-close'));
  if (doc.getElementById('dv-close')) doc.getElementById('dv-close').click();
  await sleep(150);

  /* 素材库抽屉：搜索 / 分类 / 插入 */
  win.eval("dLibraryDialog({mode:'insert'})");
  await sleep(350);
  const lb = doc.getElementById('d-libdlg');
  check('素材库抽屉打开', !!lb);
  if (lb) {
    check('分类列表已渲染', lb.querySelectorAll('[data-cat]').length >= 5,
      lb.querySelectorAll('[data-cat]').length + ' 类');
    const catText = [...lb.querySelectorAll('[data-cat]')].map((x) => x.textContent).join('|');
    check('空分类 ML 图示 / 医学 ML 已移除',
      catText.indexOf('ML 图示') < 0 && catText.indexOf('医学 ML') < 0);
    const libHead = lb.querySelector('.d-libhead');
    const libPanel = lb.querySelector('.d-libpanel');
    if (libHead && libPanel) {
      const hr = libHead.getBoundingClientRect();
      libHead.dispatchEvent(new win.PointerEvent('pointerdown',
        { bubbles: true, clientX: hr.left + 10, clientY: hr.top + 10, pointerId: 1 }));
      libHead.dispatchEvent(new win.PointerEvent('pointermove',
        { bubbles: true, clientX: hr.left + 90, clientY: hr.top + 70, pointerId: 1 }));
      check('图标与模板窗口可自由拖动',
        libPanel.style.position === 'fixed' && parseFloat(libPanel.style.left) > 60,
        libPanel.style.left + ',' + libPanel.style.top);
    }
    check('素材库有四种风格切换', doc.querySelectorAll('#lb-styles [data-style]').length === 4,
      doc.querySelectorAll('#lb-styles [data-style]').length + ' 种');
    const schematicBtn = doc.querySelector('#lb-styles [data-style="schematic"]');
    if (schematicBtn) {
      schematicBtn.click();
      await sleep(250);
      check('切到淡彩示意后有重绘素材', parseInt(doc.getElementById('lb-ni').textContent, 10) > 100,
        doc.getElementById('lb-ni').textContent);
      const lineBtn = doc.querySelector('#lb-styles [data-style="line"]');
      if (lineBtn) lineBtn.click();
      await sleep(200);
    }
    const qEl = doc.getElementById('lb-q');
    qEl.value = '线粒体';
    qEl.dispatchEvent(new win.Event('input', { bubbles: true }));
    await sleep(250);
    const hit = lb.querySelectorAll('[data-asset]').length;
    check('搜索「线粒体」有结果', hit >= 1, hit + ' 个');
    const beforeIns = win.eval('DrawState.scene.objects.length');
    const cell0 = lb.querySelector('[data-asset]');
    const wantId = cell0 && cell0.getAttribute('data-asset');
    if (cell0) cell0.click();
    await sleep(300);
    check('点图标插入画布', win.eval('DrawState.scene.objects.length') === beforeIns + 1);
    check('插入的正是该素材', win.eval('DrawState.scene.objects[DrawState.scene.objects.length-1].asset') === wantId, wantId);
    doc.getElementById('lb-x').click();
    await sleep(200);
    check('素材库可关闭', !doc.getElementById('d-libdlg'));
  }

  /* AI 素材：点图片也能插入；配色预设要真的产生双色调 filter */
  win.eval("dLibraryDialog({mode:'insert'})");
  await sleep(250);
  doc.querySelector('#lb-styles [data-style="schematic"]').click();
  await sleep(250);
  const qAI = doc.getElementById('lb-q');
  qAI.value = '脑'; qAI.dispatchEvent(new win.Event('input', { bubbles: true }));
  await sleep(300);
  const aiImg = doc.querySelector('#d-libdlg .d-libcell img');
  const beforeAI = win.eval('DrawState.scene.objects.length');
  check('AI 素材格渲染为图片', !!aiImg);
  if (aiImg) {
    aiImg.click();
    await sleep(300);
    check('点图片本体也能插入', win.eval('DrawState.scene.objects.length') === beforeAI + 1,
      beforeAI + ' → ' + win.eval('DrawState.scene.objects.length'));
    const aiAsset = win.eval('DrawState.scene.objects[DrawState.scene.objects.length-1].asset');
    check('插入的是 AI 素材', /^aig_/.test(aiAsset || ''), aiAsset);
    win.eval("(()=>{const o=DrawState.scene.objects[DrawState.scene.objects.length-1];o.tint=1;o.fill='#22c55e';o.stroke='#166534';dCommit();})()");
    await sleep(200);
    check('配色预设生成双色调 filter',
      win.eval("DrawCore.sceneToSvg(DrawState.scene,{background:false}).indexOf('feComponentTransfer')>=0"));
  }
  doc.getElementById('lb-x').click();
  await sleep(150);

  /* 模板整组：插入后选中整组，能出现八向手柄并整体缩放 */
  win.eval("dLibraryDialog({mode:'insert',tab:'tpl'})");
  await sleep(250);
  const tpl0 = doc.querySelector('[data-tpl]');
  if (tpl0) {
    tpl0.click();
    await sleep(400);
    const nSel = win.eval('DrawState.sel.length');
    check('模板插入后整组选中', nSel > 1, nSel + ' 个对象');
    check('整组出现八向缩放柄', doc.querySelectorAll('#d-svg [data-handle]').length >= 8,
      doc.querySelectorAll('#d-svg [data-handle]').length + ' 个');
    const scaled = win.eval(`(()=>{
      const objs=DrawState.scene.objects.filter(o=>DrawState.sel.includes(o.id));
      const b=DrawCore.unionBox(objs); const boxes={}; objs.forEach(o=>boxes[o.id]=DrawCore.bboxOf(o));
      const t=objs.find(o=>o.x!=null); const w0=t.w;
      dApplyGroupResize({key:'se',b0:b,ids:objs.map(o=>o.id),boxes:boxes},{x:b.x+b.w*1.5,y:b.y+b.h*1.5},false);
      return {w0:w0,w1:t.w};
    })()`);
    check('整组缩放时内容按比例分布', scaled.w1 > scaled.w0 * 1.3,
      scaled.w0 + ' → ' + scaled.w1);
  }
  if (doc.getElementById('d-libdlg')) doc.getElementById('lb-x').click();
  await sleep(150);

  /* Transform 浮层：单位换算 + 锁定比例 */
  const iconId = win.eval("(()=>{const o=DrawState.scene.objects.filter(x=>x.type==='icon'&&x.asset!=='__image__');return o.length?o[o.length-1].id:''})()");
  win.eval("DrawState.sel=['" + iconId + "'];dPaint();dRefreshProps();");
  await sleep(250);
  win.eval('dTransformMenu(document.getElementById("d-float"))');
  await sleep(300);
  check('Transform 浮层打开', !!doc.getElementById('tf-w') && !!doc.getElementById('tf-unit'));
  if (doc.getElementById('tf-w')) {
    const uSel = doc.getElementById('tf-unit');
    uSel.value = 'in';
    uSel.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(200);
    const tw = doc.getElementById('tf-w');
    tw.value = '2';
    tw.dispatchEvent(new win.Event('input', { bubbles: true }));
    await sleep(250);
    const wpx = win.eval("(()=>{const o=DrawState.scene.objects.find(x=>x.id==='" + iconId + "');return Math.round(o.w)})()");
    check('2 in 换算成 192 px', Math.abs(wpx - 192) <= 2, String(wpx));
    doc.getElementById('tf-lock').click();
    const locked = win.eval('DrawState.ratioLock');
    check('可锁定宽高比', locked === true);
    win.eval('DrawState.ratioLock=false;');
    $$closePop();
  }

  /* 替换：替换选中 / 全部同类 */
  win.eval("DrawState.sel=['" + iconId + "'];dPaint();");
  await sleep(250);
  win.eval('dReplaceMenu(document.getElementById("d-float"))');
  await sleep(300);
  const rpAll = doc.querySelector('[data-rp="all"]');
  check('替换菜单有两项', !!doc.querySelector('[data-rp="one"]') && !!rpAll);
  if (doc.querySelector('[data-rp="one"]')) doc.querySelector('[data-rp="one"]').click();
  await sleep(350);
  check('替换时打开素材库', !!doc.getElementById('d-libdlg'));
  if (doc.getElementById('d-libdlg')) {
    const curAsset = win.eval("(()=>{const o=DrawState.scene.objects.find(x=>x.id==='" + iconId + "');return o.asset})()");
    const other = doc.querySelector('#d-libdlg [data-asset]:not([data-asset="' + curAsset + '"])');
    const newId = other && other.getAttribute('data-asset');
    if (other) other.click();
    await sleep(350);
    const nowAsset = win.eval("(()=>{const o=DrawState.scene.objects.find(x=>x.id==='" + iconId + "');return o.asset})()");
    check('替换后 asset 已变', nowAsset === newId, nowAsset);
  }

  /* Shift 多选 / Ctrl 拖拽复制（模拟真实指针事件） */
  win.eval("DrawState.scene.objects.push({id:'c1',type:'shape',shape:'rect',x:80,y:380,w:120,h:80,fill:'#eef',stroke:'#333',width:1.5,z:80});" +
    "DrawState.scene.objects.push({id:'c2',type:'shape',shape:'rect',x:280,y:380,w:120,h:80,fill:'#fee',stroke:'#333',width:1.5,z:81});" +
    "DrawState.sel=[];dCommit();");
  await sleep(250);
  win.eval("(function(){var s=document.getElementById('d-svg');" +
    "s.getScreenCTM=function(){return {inverse:function(){return {}}}};" +
    "s.createSVGPoint=function(){var p={x:0,y:0};p.matrixTransform=function(){return {x:p.x/2,y:p.y/2}};return p};" +
    "s.setPointerCapture=function(){};s.releasePointerCapture=function(){};})()");

  const svgRoot = doc.getElementById('d-svg');
  const pev = (el, type, lx, ly, mods) => {
    el.dispatchEvent(new win.MouseEvent(type, Object.assign(
      { clientX: lx * 2, clientY: ly * 2, bubbles: true, cancelable: true }, mods || {})));
  };
  const gOf = (id) => doc.querySelector('#d-svg [data-oid="' + id + '"]');

  check('编辑态每个对象都有透明命中区',
    (gOf('c1').innerHTML.match(/fill="transparent"/g) || []).length >= 1);
  const exportSvg = win.eval("DrawCore.sceneToSvg(DrawState.scene,{background:false})");
  check('导出时不带命中区', exportSvg.indexOf('fill="transparent"') < 0);

  pev(gOf('c1'), 'pointerdown', 140, 420);
  pev(svgRoot, 'pointerup', 140, 420);
  await sleep(150);
  check('单击选中一个', win.eval('DrawState.sel.length') === 1, String(win.eval('DrawState.sel.length')));

  pev(gOf('c2'), 'pointerdown', 340, 420, { shiftKey: true });
  pev(svgRoot, 'pointerup', 340, 420, { shiftKey: true });
  await sleep(150);
  check('Shift 点击加选（2 个）', win.eval('DrawState.sel.length') === 2, String(win.eval('DrawState.sel.length')));

  pev(gOf('c2'), 'pointerdown', 340, 420, { shiftKey: true });
  pev(svgRoot, 'pointerup', 340, 420, { shiftKey: true });
  await sleep(150);
  check('Shift 再点取消该对象', win.eval('DrawState.sel.length') === 1, String(win.eval('DrawState.sel.length')));

  /* Ctrl 拖拽：原件留在原地，副本跟着指针 */
  const n0 = win.eval('DrawState.scene.objects.length');
  pev(gOf('c1'), 'pointerdown', 140, 420, { ctrlKey: true });
  await sleep(80);
  pev(svgRoot, 'pointermove', 200, 420, { ctrlKey: true });
  await sleep(80);
  pev(svgRoot, 'pointerup', 200, 420, { ctrlKey: true });
  await sleep(200);
  const n1 = win.eval('DrawState.scene.objects.length');
  check('Ctrl 拖拽生成 1 个副本', n1 === n0 + 1, n0 + ' → ' + n1);
  check('原件留在原地', win.eval("DrawState.scene.objects.find(o=>o.id==='c1').x") === 80);
  const movedX = win.eval("(function(){var a=DrawState.scene.objects.filter(o=>o.type==='shape'&&o.y===380&&o.id!=='c1'&&o.id!=='c2');return a.length?Math.round(a[a.length-1].x):-1})()");
  check('副本跟着指针走了 60px', Math.abs(movedX - 140) <= 3, String(movedX));

  /* Ctrl+Shift 拖拽：沿路径连续落副本 */
  const n2 = win.eval('DrawState.scene.objects.length');
  pev(gOf('c2'), 'pointerdown', 340, 420, { ctrlKey: true, shiftKey: true });
  await sleep(80);
  [400, 460, 520].forEach((x) => pev(svgRoot, 'pointermove', x, 420, { ctrlKey: true, shiftKey: true }));
  await sleep(120);
  pev(svgRoot, 'pointerup', 520, 420, { ctrlKey: true, shiftKey: true });
  await sleep(250);
  const n3 = win.eval('DrawState.scene.objects.length');
  check('Ctrl+Shift 沿路径每次落一份（≥3 个新对象）', n3 - n2 >= 3, n2 + ' → ' + n3);
  const xs = win.eval("(function(){return DrawState.scene.objects.filter(o=>o.type==='shape'&&o.id.indexOf('g')<0&&o.y===380).map(o=>Math.round(o.x)).sort(function(a,b){return a-b}).join(',')})()");
  check('副本沿路径散开（x 各不相同）', new Set(xs.split(',')).size >= 4, xs);

  /* AI 面板 + 增量应用 */
  doc.getElementById('d-ai').click();
  await sleep(400);
  check('AI 面板打开', !!doc.getElementById('d-aipanel'));
  check('AI 面板嵌在左栏底部（不再浮在画布上）',
    !!doc.getElementById('d-aipanel') &&
    doc.getElementById('d-aipanel').parentElement === doc.getElementById('d-aihost'));
  check('面板有输入框与快捷例子', !!doc.getElementById('aip-in') && doc.querySelectorAll('.d-aip-chips button').length >= 3);

  const ops = [
    { op: 'add', type: 'text', x: 400, y: 60, text: 'AI 测试标题', size: 20 },
    { op: 'add', tmp: 'n1', type: 'shape', shape: 'round', x: 100, y: 200, w: 160, h: 70, text: '第一步', fill: '#EAF0FF', stroke: '#2F6BFF' },
    { op: 'add', tmp: 'n2', type: 'shape', shape: 'round', x: 340, y: 200, w: 160, h: 70, text: '第二步' },
    { op: 'add', type: 'arrow', from: 'n1', to: 'n2', semantics: 'inhibit' },
    { op: 'add', type: 'arrow', from: 'nope', to: 'n2' },
    { op: 'delete', id: 'no-such-id' },
  ];
  const nBeforeOps = win.eval('DrawState.scene.objects.length');
  const stat = JSON.parse(win.eval('JSON.stringify(dApplyOps(' + JSON.stringify(ops) + '))'));
  await sleep(300);
  check('增量新增 4 个（坏箭头被跳过）', stat.added === 4 && stat.deleted === 0,
    JSON.stringify(stat));
  check('对象数增加 4', win.eval('DrawState.scene.objects.length') === nBeforeOps + 4);
  const arrowOk = win.eval("(function(){var a=DrawState.scene.objects.filter(o=>o.type==='arrow');" +
    "if(!a.length) return false;var l=a[a.length-1];var ids=DrawState.scene.objects.map(o=>o.id);" +
    "return l.semantics==='inhibit'&&ids.indexOf(l.from)>=0&&ids.indexOf(l.to)>=0})()");
  check('箭头用 tmp 解析成真实 id，且抑制语义保留', arrowOk === true);
  const badArrow = win.eval("DrawState.scene.objects.filter(o=>o.type==='arrow'&&!o.from).length");
  check('无效箭头没有落进场景', badArrow === 0, String(badArrow));

  const updId = win.eval("DrawState.scene.objects.filter(o=>o.type==='shape').slice(-1)[0].id");
  const st2 = JSON.parse(win.eval('JSON.stringify(dApplyOps(' + JSON.stringify([
    { op: 'update', id: updId, patch: { fill: '#FDECEC', evil: 'x', text: '改过' } },
    { op: 'delete', id: updId },
  ]) + '))'));
  await sleep(250);
  check('update 只认白名单字段', st2.updated === 1 && st2.deleted === 1, JSON.stringify(st2));
  check('delete 后对象已移除', win.eval("DrawState.scene.objects.filter(o=>o.id==='" + updId + "').length") === 0);
  doc.getElementById('aip-x').click();
  await sleep(150);
  check('AI 面板可关闭', !doc.getElementById('d-aipanel'));

  /* 左右栏折叠：收起后只剩把手，画布重新适配 */
  const bodyEl = doc.getElementById('d-body');
  doc.getElementById('d-hide-l').click();
  await sleep(120);
  check('左栏可收起', bodyEl.classList.contains('no-l'));
  doc.getElementById('d-hide-r').click();
  await sleep(120);
  check('右栏可收起', bodyEl.classList.contains('no-r'));
  doc.getElementById('d-hide-l').click();
  doc.getElementById('d-hide-r').click();
  await sleep(120);
  check('两栏可展开回原状', !bodyEl.classList.contains('no-l') && !bodyEl.classList.contains('no-r'));

  /* 模板画廊：18 个实例 + 分类筛选 + 从模板新建 */
  win.eval('dLibraryDialog({mode:"insert", tab:"tpl"})');
  await sleep(400);
  const tplCells = doc.querySelectorAll('#d-libdlg .d-tplcell');
  check('模板画廊有 18 个实例', tplCells.length >= 18, tplCells.length + ' 个');
  check('每个模板带说明文字', !!(tplCells[0] && tplCells[0].querySelector('.d-tplmeta i')));
  check('模板有 5 个分类页签', doc.querySelectorAll('#d-libdlg [data-tcat]').length === 5,
    doc.querySelectorAll('#d-libdlg [data-tcat]').length + ' 个');
  const flowChip = doc.querySelector('#d-libdlg [data-tcat="flow"]');
  if (flowChip) {
    flowChip.click();
    await sleep(300);
    const nFlow = doc.querySelectorAll('#d-libdlg .d-tplcell').length;
    check('切到「流程」只剩流程模板', nFlow > 0 && nFlow < 18, nFlow + ' 个');
  }
  win.eval("document.getElementById('d-libdlg').remove()");
  await sleep(150);

  /* 自绘素材：中医 / 肾脏透析 */
  const tcmN = win.eval("DrawAssets.search('','tcm').length");
  const renalN = win.eval("DrawAssets.search('','renal').length");
  check('中医图示素材 ≥ 8', tcmN >= 8, tcmN + ' 个');
  check('肾脏与透析素材 ≥ 6', renalN >= 6, renalN + ' 个');
  check('能按中文检索到脉诊', win.eval("DrawAssets.search('脉','all').length") >= 1);
  check('能按中文检索到内瘘', win.eval("DrawAssets.search('内瘘','all').length") >= 1);

  /* 新素材包：通路主题、细分目录与 275 味中药 */
  const nAssets = win.eval('DrawAssets.items.length');
  const nCats = win.eval('DrawAssets.cats.length');
  check('素材总量 ≥ 1100', nAssets >= 1100, nAssets + ' 个 / ' + nCats + ' 类');
  check('275 味中药已导入', win.eval("DrawAssets.search('','tcmherb').filter(a=>!a.style).length") === 275,
    String(win.eval("DrawAssets.search('','tcmherb').filter(a=>!a.style).length")));
  check('AI 双风格素材各 1143 张',
    win.eval("DrawAssets.items.filter(a=>a.style==='schematic').length") === 1143 &&
    win.eval("DrawAssets.items.filter(a=>a.style==='contrast').length") === 1143);
  check('诊断设备含望诊仪/脉诊仪/四诊仪',
    ['望诊仪', '脉诊仪', '四诊仪'].every((k) => win.eval("DrawAssets.search('" + k + "','diagdevice').length") >= 1));
  check('新增通路主题可检索（乳酸化/铁死亡/m6A）',
    ['乳酸化', '铁死亡', 'm6A'].every((k) => win.eval("DrawAssets.search('" + k + "','topic').length") >= 1));
  check('医院器械与装备已导入',
    win.eval("DrawAssets.search('','surgery').length") >= 60 &&
    win.eval("DrawAssets.search('','hospgear').length") >= 55);
  check('内置模板含 ResNet 与整版 Figure',
    ['ml_resnet', 'figure_combo'].every((id) => win.eval("DrawCore.TEMPLATES.some(t=>t.id==='" + id + "')")));
  check('七家期刊预设带官方核对来源',
    win.eval('DrawCore.JOURNAL_PRESETS.every(j=>j.source && j.checked)'));
  check('拼版 SVG 对象可渲染',
    win.eval("DrawCore.sceneToSvg({canvas:{w:200,h:120,bg:'#fff'},objects:[{id:'sx',type:'svg',x:10,y:10,w:160,h:100,svg:'<svg viewBox=\\\"0 0 160 100\\\"><rect width=\\\"160\\\" height=\\\"100\\\" fill=\\\"#eee\\\"/></svg>'}]}).indexOf('<svg x=\\\"10\\\"') >= 0"));

  /* 期刊预设：选刊 → 自动套栏宽与 dpi */
  check('期刊预设 7 家齐全', win.eval('DrawCore.JOURNAL_PRESETS.length') === 7,
    String(win.eval('DrawCore.JOURNAL_PRESETS.length')));
  doc.getElementById('d-export').click();
  await sleep(350);
  const jSel = doc.getElementById('dx-journal');
  check('导出对话框有期刊下拉', !!jSel && jSel.options.length === 8,
    jSel ? jSel.options.length + ' 项' : '无');
  if (jSel) {
    jSel.value = 'cell';
    jSel.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(250);
    doc.getElementById('dx-col').value = '2';
    doc.getElementById('dx-col').dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(250);
    const wCell = parseFloat(doc.getElementById('dx-w').value);
    check('Cell 两栏 = 174 mm ≈ 6.85 in', Math.abs(wCell - 174 / 25.4) < 0.03, String(wCell));
    check('Cell dpi 自动设 300', doc.getElementById('dx-dpi').value === '300');
    check('Cell 提示含线条与 dpi 说明',
      (doc.getElementById('dx-jnote').textContent || '').indexOf('0.35') >= 0);

    jSel.value = 'nejm';
    jSel.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(250);
    check('NEJM dpi 自动设 266', doc.getElementById('dx-dpi').value === '266',
      doc.getElementById('dx-dpi').value);
    check('NEJM 无栏宽时只显示说明',
      doc.getElementById('dx-jrow').hidden && (doc.getElementById('dx-jnote').textContent || '').indexOf('266') >= 0);

    jSel.value = 'lancet';
    jSel.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(250);
    check('Lancet 图宽 107 mm', Math.abs(parseFloat(doc.getElementById('dx-w').value) - 107 / 25.4) < 0.03,
      doc.getElementById('dx-w').value);
  }
  const dxClose = doc.querySelector('.d-dlg-x');
  if (dxClose) dxClose.click();
  await sleep(150);

  /* 框选：空白处拖拽 → 相交即选中 */
  win.eval("DrawState.scene.objects.forEach(function(o){delete o.group});DrawState.sel=[];dCommit();");
  await sleep(200);
  win.eval("(function(){var s=document.getElementById('d-svg');s.getScreenCTM=function(){return {inverse:function(){return {}}}};s.createSVGPoint=function(){var p={x:0,y:0};p.matrixTransform=function(){return {x:p.x/2,y:p.y/2}};return p};s.setPointerCapture=function(){};s.releasePointerCapture=function(){};})()");
  pev(svgRoot, 'pointerdown', 60, 350);
  pev(svgRoot, 'pointermove', 250, 500);
  await sleep(60);
  check('拖拽中出现框选矩形', !!doc.getElementById('d-marquee'));
  const mw = doc.getElementById('d-marquee');
  check('框选矩形尺寸跟随指针', mw && Math.abs(parseFloat(mw.getAttribute('width')) - 190) <= 2,
    mw ? mw.getAttribute('width') : '无');
  pev(svgRoot, 'pointerup', 250, 500);
  await sleep(200);
  const msSel = win.eval('DrawState.sel.join(",")');
  check('框选选中相交对象（含 c1、不含 c2）',
    msSel.split(',').indexOf('c1') >= 0 && msSel.split(',').indexOf('c2') < 0, msSel);
  check('松手后框选矩形消失', !doc.getElementById('d-marquee'));

  /* 框选 + Shift 追加 */
  pev(svgRoot, 'pointerdown', 260, 350, { shiftKey: true });
  pev(svgRoot, 'pointermove', 420, 500, { shiftKey: true });
  pev(svgRoot, 'pointerup', 420, 500, { shiftKey: true });
  await sleep(200);
  check('Shift 框选追加到已有选区', win.eval('DrawState.sel.length') >= 2,
    win.eval('DrawState.sel.length') + ' 个');

  /* 空白处单击（不拖）清空 */
  pev(svgRoot, 'pointerdown', 700, 120);
  pev(svgRoot, 'pointerup', 700, 120);
  await sleep(150);
  check('空白处单击清空选区', win.eval('DrawState.sel.length') === 0);

  /* 右键菜单 */
  const g1b = doc.querySelector('#d-svg [data-oid="c1"]');
  g1b.dispatchEvent(new win.MouseEvent('contextmenu', { bubbles: true, cancelable: true, clientX: 120, clientY: 400 }));
  await sleep(250);
  const ctx = doc.querySelector('.d-ctx');
  check('右键弹出菜单', !!ctx);
  check('菜单含复制/粘贴/删除/全选', ctx && !!ctx.querySelector('[data-cx="copy"]') &&
    !!ctx.querySelector('[data-cx="paste"]') && !!ctx.querySelector('[data-cx="del"]') &&
    !!ctx.querySelector('[data-cx="all"]'));
  const delBtn = ctx && ctx.querySelector('[data-cx="del"]');
  const nBefore = win.eval('DrawState.scene.objects.length');
  if (delBtn) delBtn.click();
  await sleep(250);
  check('右键删除生效', win.eval('DrawState.scene.objects.length') === nBefore - 1);
  check('菜单点完即关闭', !doc.querySelector('.d-ctx'));

  /* 全选 / 复制 / 粘贴 */
  win.eval('dSelectAll()');
  await sleep(200);
  const allN = win.eval('DrawState.sel.length');
  check('Ctrl+A 全选（≥2）', allN >= 2, allN + ' 个');
  win.eval('dCopySel();dPaste()');
  await sleep(250);
  check('复制粘贴对象数增加', win.eval('DrawState.scene.objects.length') >= nBefore + allN - 1,
    win.eval('DrawState.scene.objects.length') + ' 个');

  /* 多选面板：不显示单个对象的属性，给编组/对齐 */
  const twoIds = win.eval("DrawState.scene.objects.slice(0,2).map(function(o){return o.id}).join(',')");
  win.eval("DrawState.sel='" + twoIds + "'.split(',');dPaint();dRefreshProps();");
  await sleep(300);
  check('多选显示已选数量与编组按钮',
    (doc.getElementById('d-props').textContent || '').indexOf('2 个对象') >= 0 &&
    !!doc.querySelector('#d-props [data-mact="group"]'));
  check('多选时不显示填充色板', doc.querySelectorAll('#d-props .d-sw').length === 0);
  const gbtn = doc.querySelector('#d-props [data-mact="group"]');
  if (gbtn) gbtn.click();
  await sleep(300);
  const grouped = win.eval("(function(){var ids='" + twoIds + "'.split(',');var a=DrawState.scene.objects.filter(function(o){return ids.indexOf(o.id)>=0});return a.length===2&&a[0].group&&a[0].group===a[1].group})()");
  check('多选面板可编组', grouped === true);
  const mAlign = doc.querySelector('#d-props [data-malign="l"]');
  check('多选面板有六向对齐', doc.querySelectorAll('#d-props [data-malign]').length === 6);
  if (mAlign) { mAlign.click(); await sleep(250); }

  /* 底部视图条：缩放滑杆 / 网格 / 标尺 / 更多菜单 */
  check('底部条有对象数、画布尺寸、颜色', !!doc.getElementById('d-st-count') &&
    !!doc.getElementById('d-st-size') && !!doc.getElementById('d-st-bg'));
  check('底部条有缩放滑杆与四个开关', !!doc.getElementById('d-zslider') &&
    !!doc.getElementById('d-grid2') && !!doc.getElementById('d-ruler2') && !!doc.getElementById('d-viewmenu'));

  const zs2 = doc.getElementById('d-zslider');
  zs2.value = '200';
  zs2.dispatchEvent(new win.Event('input', { bubbles: true }));
  await sleep(250);
  check('滑杆改缩放 200%', Math.abs(win.eval('DrawState.zoom') - 2) < 0.01, String(win.eval('DrawState.zoom')));
  check('缩放标签同步', (doc.getElementById('d-zlabel').textContent || '').indexOf('200') >= 0,
    doc.getElementById('d-zlabel').textContent);

  doc.getElementById('d-grid2').click();
  await sleep(150);
  check('网格按钮切换', win.eval('DrawState.gridOn') === true && doc.getElementById('d-grid2').classList.contains('on'));
  doc.getElementById('d-grid2').click();
  await sleep(150);

  /* 标尺：jsdom 没有布局，先塞一个假的 rect */
  win.eval("(function(){var s=document.getElementById('d-svg'),g=document.getElementById('d-stage');" +
    "s.getBoundingClientRect=function(){return {left:100,top:100,width:420,height:315,right:520,bottom:415}};" +
    "g.getBoundingClientRect=function(){return {left:0,top:0,width:600,height:500,right:600,bottom:500}};})()");
  doc.getElementById('d-ruler2').click();
  await sleep(200);
  const rt = doc.getElementById('d-ruler-t');
  check('标尺开启后显示', rt && !rt.hidden);
  check('标尺按缩放选步长（0.5x → 100 刻度）', rt.querySelectorAll('span').length >= 5,
    rt.querySelectorAll('span').length + ' 个刻度');
  check('左侧标尺同时出现', !doc.getElementById('d-ruler-l').hidden);
  doc.getElementById('d-ruler2').click();
  await sleep(150);
  check('再点隐藏标尺', rt.hidden);

  /* 视图菜单：黑白预览 / 刷新 / 快捷键 */
  doc.getElementById('d-viewmenu').click();
  await sleep(250);
  const vm = doc.querySelector('.d-vmenu');
  check('视图菜单打开', !!vm && vm.querySelectorAll('button').length >= 9,
    vm ? vm.querySelectorAll('button').length + ' 项' : '无');
  if (vm && vm.querySelector('[data-vm="gray"]')) {
    vm.querySelector('[data-vm="gray"]').click();
    await sleep(250);
    check('黑白视图生效', win.eval('DrawState.grayView') === true &&
      (doc.getElementById('d-svg').style.filter || '').indexOf('grayscale') >= 0);
    win.eval('dGrayView(false)');
  }

  /* 画布尺寸内联条：单位换算 + 应用 */
  doc.getElementById('d-st-size').click();
  await sleep(250);
  const cb = doc.getElementById('d-cvbar');
  check('画布尺寸条打开', cb && !cb.hidden);
  if (cb && !cb.hidden) {
    doc.getElementById('cb-unit').value = 'px';
    doc.getElementById('cb-unit').dispatchEvent(new win.Event('change', { bubbles: true }));
    doc.getElementById('cb-w').value = '500';
    doc.getElementById('cb-h').value = '400';
    doc.getElementById('cb-apply').click();
    await sleep(300);
    const cw2 = win.eval('DrawState.scene.canvas.w');
    const ch2 = win.eval('DrawState.scene.canvas.h');
    check('应用 500×400 px', cw2 === 500 && ch2 === 400, cw2 + '×' + ch2);
    check('viewBox 同步', (doc.getElementById('d-svg').getAttribute('viewBox') || '') === '0 0 500 400',
      doc.getElementById('d-svg').getAttribute('viewBox'));
    win.eval("DrawState.scene.canvas.w=840;DrawState.scene.canvas.h=630;" +
      "document.getElementById('d-svg').setAttribute('viewBox','0 0 840 630');dCommit();dZoom(1);");
    await sleep(200);
  }

  /* 拾色器：hex 输入 / 色板 / 透明 */
  win.eval("dPickColor(document.getElementById('d-st-bg'),'#FFFFFF',function(v){DrawState.scene.canvas.bg=(v==='none'?'transparent':v);}, {allowNone:true})");
  await sleep(300);
  check('拾色器打开', !!doc.querySelector('.d-pk') && !!doc.getElementById('pk-hex'));
  const hexIn = doc.getElementById('pk-hex');
  hexIn.value = '#FF8800';
  hexIn.dispatchEvent(new win.Event('input', { bubbles: true }));
  await sleep(250);
  check('输入 Hex 即改画布颜色', (win.eval('DrawState.scene.canvas.bg') || '').toUpperCase() === '#FF8800',
    win.eval('DrawState.scene.canvas.bg'));
  const sw2 = doc.querySelector('.d-pk [data-sw="#0072B2"]');
  if (sw2) { sw2.click(); await sleep(200); }
  check('点色板取色', (win.eval('DrawState.scene.canvas.bg') || '').toUpperCase() === '#0072B2',
    win.eval('DrawState.scene.canvas.bg'));
  if (doc.getElementById('pk-none')) {
    doc.getElementById('pk-none').click();
    await sleep(200);
    check('透明按钮 → 背景透明', win.eval('DrawState.scene.canvas.bg') === 'transparent');
  }
  win.eval("DrawState.scene.canvas.bg='#ffffff';dStageBg();");


  /* 表格：插入 → 单元格改字 → 加行 → 描边 */
  win.eval('dAddTable()');
  await sleep(350);
  const tbl = win.eval("(DrawState.scene.objects.find(o=>o.type==='table')||{}).id||''");
  check('表格已插入', !!tbl);
  if (tbl) {
    check('表格是 4×4 且首行表头', win.eval("(o=>o.rows===4&&o.cols===4&&o.headerRow)(DrawState.scene.objects.find(x=>x.type==='table'))"));
    const cellInput = doc.getElementById('t-cell-text');
    check('属性面板有单元格输入', !!cellInput);
    if (cellInput) {
      cellInput.value = '12 个月';
      cellInput.dispatchEvent(new win.Event('input', { bubbles: true }));
      await sleep(250);
      const txt = await win.eval("(DrawState.scene.objects.find(x=>x.type==='table').cells['0,0']||{}).text");
      check('单元格文字已写入', txt === '12 个月', txt);
    }
    check('表格渲染出网格线', doc.querySelectorAll('#d-svg [data-oid="' + tbl + '"] line').length >= 6,
      doc.querySelectorAll('#d-svg [data-oid="' + tbl + '"] line').length + ' 条');
    win.eval("dTableAction('addRow')");
    await sleep(250);
    check('加行生效 4→5', win.eval("DrawState.scene.objects.find(x=>x.type==='table').rows") === 5);
    win.eval("dTableAction('addCol')");
    await sleep(200);
    win.eval("dTableAction('delRow')");
    await sleep(250);
    const back = win.eval("DrawState.scene.objects.find(x=>x.type==='table').rows");
    check('删行回到 4', back === 4, String(back));
  }

  /* 表格：列宽数组 / 合并区间 / 边框拖拽 */
  win.eval("(function(){var t=DrawState.scene.objects.find(o=>o.type==='table');" +
    "t.colW=t.colW&&t.colW.length===t.cols?t.colW:new Array(t.cols).fill(1);" +
    "t.colW=new Array(t.cols).fill(1);t.colW[0]=2;" +
    "t.rowH=new Array(t.rows).fill(1);t.rowH[1]=2;t.merges=[];" +
    "if(!t.cells)t.cells={};t.cells['0,0']={text:'指标'};t.cells['0,1']={text:'基线'};" +
    "DrawState.sel=[t.id];dCommit();dRefreshProps();})()");
  await sleep(250);
  const w0 = JSON.parse(win.eval("JSON.stringify(DrawCore.colWidths(DrawState.scene.objects.find(o=>o.type==='table')))"));
  check('列宽权重 2:1:1:1 → 第一列是第二列两倍', Math.abs(w0[0] - 2 * w0[1]) < 0.6,
    w0.map((v) => Math.round(v)).join(','));
  const h0 = JSON.parse(win.eval("JSON.stringify(DrawCore.rowHeights(DrawState.scene.objects.find(o=>o.type==='table')))"));
  check('行高权重 1:2:1:1 生效', Math.abs(h0[1] - 2 * h0[0]) < 0.6, h0.map((v) => Math.round(v)).join(','));

  const atCol = win.eval("(function(){var t=DrawState.scene.objects.find(o=>o.type==='table');" +
    "var xs=DrawCore.colWidths(t);var mid=t.x+xs[0]*1.5;return DrawCore.cellAt(t,mid,t.y+10)[1]})()");
  check('不等宽时命中测试正确（第三列）', atCol === 1, String(atCol));

  const vlen = "DrawCore.objectMarkup(DrawState.scene.objects.find(o=>o.type==='table'))"
    + ".split('<line').slice(1).reduce(function(a,seg){var m=seg.match(/y1=\"([\\d.]+)\" x2=\"[\\d.]+\" y2=\"([\\d.]+)\"/);return a+(m?Math.abs(m[2]-m[1]):0)},0)";
  const vBefore = Number(win.eval(vlen));
  win.eval("(function(){var t=DrawState.scene.objects.find(o=>o.type==='table');t.cellRange=[0,0,0,1];t.cellSel=[0,0];dTableAction('merge');})()");
  await sleep(300);
  const merged = win.eval("JSON.stringify(DrawState.scene.objects.find(o=>o.type==='table').merges)");
  check('合并写入 merges', merged === '[[0,0,0,1]]', merged);
  const vAfter = Number(win.eval(vlen));
  check('合并后内部竖线总长缩短（合并区不再画线）', vAfter < vBefore - 1,
    Math.round(vBefore) + ' → ' + Math.round(vAfter));
  const cellTxt = win.eval("DrawState.scene.objects.find(o=>o.type==='table').cells['0,0'].text");
  check('合并时把两格文字汇总', (cellTxt || '').indexOf('指标') >= 0 && (cellTxt || '').indexOf('基线') >= 0, cellTxt);
  const mergedBox = JSON.parse(win.eval("JSON.stringify(DrawCore.cellRect(DrawState.scene.objects.find(o=>o.type==='table'),0,0))"));
  check('合并格宽 = 两列之和', Math.abs(mergedBox.w - (w0[0] + w0[1])) < 0.6, String(mergedBox.w));

  win.eval("dTableAction('unmerge')");
  await sleep(250);
  check('拆分后 merges 清空', win.eval("DrawState.scene.objects.find(o=>o.type==='table').merges.length") === 0);

  /* 拖列边改列宽 */
  win.eval("(function(){var s=document.getElementById('d-svg');s.getScreenCTM=function(){return {inverse:function(){return {}}}};" +
    "s.createSVGPoint=function(){var p={x:0,y:0};p.matrixTransform=function(){return {x:p.x/2,y:p.y/2}};return p};" +
    "s.setPointerCapture=function(){};s.releasePointerCapture=function(){};})()");
  const tBox0 = JSON.parse(win.eval("(function(){var t=DrawState.scene.objects.find(o=>o.type==='table');return JSON.stringify({x:t.x,y:t.y,w:t.w,h:t.h})})()"));
  const borderX = tBox0.x + w0[0];
  const wBefore = win.eval("DrawCore.colWidths(DrawState.scene.objects.find(o=>o.type==='table'))[0]");
  const gTbl = doc.querySelector('#d-svg [data-oid="' + win.eval("DrawState.scene.objects.find(o=>o.type==='table').id") + '"]');
  if (gTbl) {
    gTbl.dispatchEvent(new win.MouseEvent('pointerdown', { clientX: borderX * 2, clientY: (tBox0.y + 40) * 2, bubbles: true, cancelable: true }));
    svgRoot.dispatchEvent(new win.MouseEvent('pointermove', { clientX: (borderX + 40) * 2, clientY: (tBox0.y + 40) * 2, bubbles: true, cancelable: true }));
    svgRoot.dispatchEvent(new win.MouseEvent('pointerup', { clientX: (borderX + 40) * 2, clientY: (tBox0.y + 40) * 2, bubbles: true, cancelable: true }));
    await sleep(300);
    const wAfter = win.eval("DrawCore.colWidths(DrawState.scene.objects.find(o=>o.type==='table'))[0]");
    check('拖列边把第一列拉宽 40px', Math.abs(wAfter - wBefore - 40) <= 3,
      Math.round(wBefore) + ' → ' + Math.round(wAfter));
  }

  /* 浮动选择工具条 */
  win.eval("DrawState.sel=[DrawState.scene.objects[0].id];dPaint();");
  await sleep(300);
  const fb = doc.getElementById('d-float');
  check('选中后出现浮动工具条', !!fb);
  if (fb) {
    check('工具条含对齐/层级/翻转/锁定', fb.querySelectorAll('button[data-fa]').length >= 8,
      fb.querySelectorAll('button[data-fa]').length + ' 个按钮');
    check('工具条有变换/替换/AI 入口',
      !!fb.querySelector('[data-fa="transform"]') && !!fb.querySelector('[data-fa="replace"]') &&
      !!fb.querySelector('[data-fa="ai"]'));
    const flipBtn = fb.querySelector('[data-fa="flip"]');
    const beforeFlip = win.eval('DrawState.scene.objects[0].flipX?1:0');
    if (flipBtn) flipBtn.click();
    await sleep(250);
    const flipItem = doc.querySelector('[data-fm4="h"]');
    check('翻转是二级菜单', !!flipItem);
    if (flipItem) flipItem.click();
    await sleep(250);
    check('水平翻转生效', (win.eval('DrawState.scene.objects[0].flipX?1:0') !== beforeFlip));
    $$closePop();
  }

  /* 图层树：显示眼睛 / 编组折叠 */
  win.eval("DrawState.sel=[DrawState.scene.objects[0].id,DrawState.scene.objects[1].id];dGroup();");
  await sleep(300);
  check('图层树出现组节点', !!doc.querySelector('#d-layers .d-grp'));
  const eye = doc.querySelector('#d-layers [data-eye]');
  if (eye) {
    eye.click();
    await sleep(250);
    check('眼睛图标可隐藏对象', win.eval('DrawState.scene.objects.filter(o=>o.hidden).length') >= 1);
    const eye2 = doc.querySelector('#d-layers [data-eye]');
    if (eye2) { eye2.click(); await sleep(200); }
  }

  /* 图层拖拽排序 */
  const zPair = win.eval("(function(){var a=DrawState.scene.objects[0],b=DrawState.scene.objects[1];return a.id+','+b.id+','+a.z+','+b.z})()");
  const [zid1, zid2, zz1, zz2] = zPair.split(',');
  const lo = Number(zz1) < Number(zz2) ? zid1 : zid2;
  const hi = Number(zz1) < Number(zz2) ? zid2 : zid1;
  win.eval("dReorderLayer('" + lo + "','" + hi + "')");
  await sleep(250);
  const zn = win.eval("(function(){var a=DrawState.scene.objects.find(o=>o.id==='" + lo + "'),b=DrawState.scene.objects.find(o=>o.id==='" + hi + "');return (a.z>b.z)?1:0})()");
  check('图层拖到上方后 z 变大', zn === 1);
  const zAll = win.eval('DrawState.scene.objects.map(o=>o.z).sort((a,b)=>a-b).join(",")');
  check('拖拽后 z 已归一化为连续整数', zAll.split(',').every((v, i) => Number(v) === i + 1), zAll);

  /* 图注跟随对象 */
  win.eval("DrawState.sel=[DrawState.scene.objects.find(o=>o.type==='shape').id];dRefreshProps();");
  await sleep(250);
  const capIn = doc.getElementById('p-caption');
  check('属性面板有图注输入', !!capIn);
  if (capIn) {
    capIn.value = '图 1  基线特征比较';
    capIn.dispatchEvent(new win.Event('input', { bubbles: true }));
    await sleep(300);
    check('图注渲染到画布', (doc.getElementById('d-svg').innerHTML || '').indexOf('基线特征比较') >= 0);
    const beforeY = win.eval("(function(){var o=DrawState.scene.objects.find(x=>x.type==='shape');return o.y})()");
    win.eval("(function(){var o=DrawState.scene.objects.find(x=>x.type==='shape');o.y+=60;dPaint();})()");
    await sleep(200);
    const afterY = win.eval("(function(){var o=DrawState.scene.objects.find(x=>x.type==='shape');return o.y})()");
    check('移动对象后图注仍在（跟随）', afterY === beforeY + 60 &&
      (doc.getElementById('d-svg').innerHTML || '').indexOf('基线特征比较') >= 0);
    win.eval("(function(){var o=DrawState.scene.objects.find(x=>x.type==='shape');o.y-=60;delete o.caption;dCommit();})()");
    await sleep(200);
  }

  /* CSV 解析（灌表用） */
  const csv = win.eval("JSON.stringify(dParseCsv('指标,基线,6个月\\nScr,58.2,61.0\\nBUN,22.1,19.8'))");
  const parsed = JSON.parse(csv);
  check('CSV 解析出行列数', parsed.rows === 3 && parsed.cols === 3, parsed.rows + '×' + parsed.cols);
  check('CSV 单元格写对', parsed.cells['0,0'].text === '指标' && parsed.cells['1,1'].text === '58.2',
    JSON.stringify(parsed.cells['1,1']));
  const tsv = JSON.parse(win.eval("JSON.stringify(dParseCsv('A\\tB\\n1\\t2'))"));
  check('TSV 自动识别分隔符', tsv.cols === 2 && tsv.cells['1,1'].text === '2');

  /* 样式预设：文字字号 / 配色方案 / 整块换色 */
  win.eval("DrawState.sel=[DrawState.scene.objects.find(o=>o.type==='shape').id];dRefreshProps();");
  await sleep(250);
  const aa = doc.querySelectorAll('[data-aap]');
  check('文字样式预设 ≥ 6 档', aa.length >= 6, aa.length + ' 档');
  const sch = doc.querySelectorAll('[data-sch]');
  check('配色方案有 10 组', sch.length === 10, sch.length + ' 组');
  if (sch.length) {
    sch[3].click();
    await sleep(250);
    const st = win.eval("(()=>{const o=DrawState.scene.objects.find(x=>x.type==='shape');return o.fill+'|'+o.stroke})()");
    check('点配色方案同时改填充与描边', st.indexOf('|') > 0 && st.split('|')[0] !== '#ffffff', st);
  }

  /* 自然语言改图（只验前端对话框打开，接口另有断言） */
  win.eval('dCustomEditDialog()');
  await sleep(300);
  check('自然语言改图对话框打开', !!doc.getElementById('ai-prompt') && !!doc.querySelector('.d-aiprev svg'));
  if (doc.getElementById('ai-cancel')) doc.getElementById('ai-cancel').click();
  await sleep(150);

  /* 图标配色预设用真身缩略图 + 饱和度/发光 */
  win.eval("DrawState.sel=['" + iconId + "'];dPaint();dRefreshProps();");
  await sleep(300);
  const th = doc.querySelectorAll('.d-th');
  check('图标配色预设是缩略图（10 个）', th.length === 10, th.length + ' 个');
  check('缩略图内是真 SVG', th.length > 0 && !!th[0].querySelector('svg'));

  const satEl = doc.getElementById('p-sat');
  if (satEl) {
    satEl.value = '20';
    satEl.dispatchEvent(new win.Event('input', { bubbles: true }));
    await sleep(300);
    const satVal = win.eval("(()=>{const o=DrawState.scene.objects.find(x=>x.id==='" + iconId + "');return o.sat})()");
    check('饱和度写入对象', satVal === 20, String(satVal));
    const html = win.eval("document.getElementById('d-svg').innerHTML");
    check('渲染出 feColorMatrix 滤镜', html.indexOf('feColorMatrix') >= 0);
  }
  const glowEl = doc.getElementById('p-glow');
  if (glowEl) {
    glowEl.value = '6';
    glowEl.dispatchEvent(new win.Event('input', { bubbles: true }));
    await sleep(300);
    const gv = win.eval("(()=>{const o=DrawState.scene.objects.find(x=>x.id==='" + iconId + "');return o.glow})()");
    check('发光写入对象', gv === 6, String(gv));
    check('渲染出 feGaussianBlur', win.eval("document.getElementById('d-svg').innerHTML").indexOf('feGaussianBlur') >= 0);
  }

  /* 属性面板：色板 / 形状内置文字 / 线段端点 */
  win.eval("DrawState.sel=['t1'];dRefreshProps();");
  await sleep(250);
  const sws = doc.querySelectorAll('#d-props .d-sw button');
  check('属性面板有预设色板', sws.length >= 14, sws.length + ' 色');
  const firstSw = doc.querySelector('#d-props .d-sw button');
  const wantFill = firstSw ? firstSw.getAttribute('data-c') || firstSw.getAttribute('data-ovl') : null;
  if (firstSw) firstSw.click();
  await sleep(250);
  const fillNow = win.eval("(DrawState.scene.objects.find(o=>o.id==='t1')||{}).fill");
  check('点色块即改填充', !!wantFill && fillNow === wantFill, fillNow + ' / 期望 ' + wantFill);

  const stx = doc.getElementById('d-shape-text');
  if (stx) {
    stx.value = '肾小球';
    stx.dispatchEvent(new win.Event('input', { bubbles: true }));
  }
  await sleep(300);
  const t1html = (doc.querySelector('#d-svg [data-oid="t1"]') || {}).innerHTML || '';
  check('形状内文字已渲染', t1html.indexOf('肾小球') >= 0);

  win.eval("DrawState.sel=['t2'];dRefreshProps();");
  await sleep(200);
  check('线段有起点/终点样式', !!doc.getElementById('p-as') && !!doc.getElementById('p-ae'));

  /* 数据图：粘贴 → 预览 → 插入画布 */
  win.eval('dChartDialog()');
  await sleep(400);
  check('数据图对话框打开', !!doc.getElementById('ch-data'));
  const prev = doc.getElementById('ch-prev');
  check('数据图预览已生成', !!prev && (prev.getAttribute('src') || '').indexOf('data:image/svg') >= 0);
  const cnt0 = win.eval('DrawState.scene.objects.length');
  doc.getElementById('ch-add').click();
  await sleep(400);
  const cnt1 = win.eval('DrawState.scene.objects.length');
  check('数据图插入画布', cnt1 === cnt0 + 1, cnt0 + ' → ' + cnt1);
  check('图表是矢量（画出了柱子/坐标轴）', doc.querySelectorAll('#d-svg [data-oid] rect').length >= 3,
    doc.querySelectorAll('#d-svg [data-oid] rect').length + ' 个 rect');

  doc.getElementById('d-save').click();
  await sleep(250);
  doc.getElementById('d-exit').click();
  await sleep(600);
  const back = await waitFor(doc, '.d-grid', sleep);
  check('退出回到列表且能看到该画布', back && !!doc.querySelector('.d-card[data-id]'));

  /* 海报：一键生成带标题带 + 三栏 + 六个章节的骨架 */
  await waitFor(doc, '#d-new-poster', sleep);
  const beforePoster = win.eval('DrawStore.list().length');
  doc.getElementById('d-new-poster').click();
  await sleep(800);
  const inPoster = await waitFor(doc, '.dapp', sleep);
  check('新建海报进入编辑器', inPoster);
  if (inPoster) {
    const pw = win.eval('DrawState.scene.canvas.w');
    const ph = win.eval('DrawState.scene.canvas.h');
    const pn = win.eval('DrawState.scene.objects.length');
    check('海报画布 1152×864', pw === 1152 && ph === 864, pw + '×' + ph);
    check('海报骨架对象 ≥ 20', pn >= 20, pn + ' 个');
    const titles = win.eval("DrawState.scene.objects.filter(o=>o.type==='text').map(o=>o.text).join('|')");
    check('含六个章节标题', ['ABSTRACT', 'INTRODUCTION', 'METHODS', 'RESULTS', 'CONCLUSION', 'ACKNOWLEDGEMENTS']
      .every((t) => titles.indexOf(t) >= 0));
    check('画布列表多了一张', win.eval('DrawStore.list().length') === beforePoster + 1);
  }

  const docsBefore = win.eval('DrawStore.list().length');
  win.eval('dLibraryDialog({mode:"newdoc", tab:"tpl"})');
  await sleep(400);
  const firstTpl = doc.querySelector('#d-libdlg .d-tplcell');
  if (firstTpl) firstTpl.click();
  await sleep(900);
  check('从模板新建了画布', win.eval('DrawStore.list().length') === docsBefore + 1);
  const inNew = await waitFor(doc, '.dapp', sleep);
  check('新建后进入编辑器', inNew);
  if (inNew) {
    check('新画布不是空的', win.eval('DrawState.scene.objects.length') > 4,
      win.eval('DrawState.scene.objects.length') + ' 个对象');
  }

  /* 海报设置：参数化重排 */
  win.eval('dPosterDialog()');
  await sleep(350);
  check('海报设置打开', !!doc.getElementById('ps-m') && !!doc.getElementById('ps-w1'));
  doc.getElementById('ps-m').value = '48';
  doc.getElementById('ps-g').value = '36';
  doc.getElementById('ps-h').value = '180';
  doc.getElementById('ps-w1').value = '1.6';
  const nDocs = win.eval('DrawStore.list().length');
  doc.getElementById('ps-new').click();
  await sleep(900);
  check('海报新建一张', win.eval('DrawStore.list().length') === nDocs + 1);
  const pm = JSON.parse(win.eval('JSON.stringify(DrawState.scene.meta.poster)'));
  check('新海报沿用参数', pm.margin === 48 && pm.gap === 36 && pm.headerH === 180 &&
    Math.abs(pm.colWeights[1] - 1.6) < 0.01, JSON.stringify(pm));
  const bandH = win.eval("DrawState.scene.objects.filter(o=>o.type==='shape'&&o.fill==='#12395f')[0].h");
  check('标题带高度已按 180 生成', bandH === 180, String(bandH));

  finish();

  function finish() {
    check('无脚本错误', errors.length === 0, errors.slice(0, 2).join(' / '));
    const bad = results.filter((r) => !r.ok).length;
    console.log(bad ? '\n失败 ' + bad + ' 项' : '\n全部通过');
    try { win.close(); } catch (e) { /* 忽略 */ }
    process.exit(bad ? 1 : 0);
  }
})();
