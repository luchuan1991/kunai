/* Figure 工作台内核自检（不依赖浏览器）
 *
 * 只验证纯逻辑：素材表完整、三个模板都能生成场景、DSL 解析与输出尺寸正确、
 * 场景序列化出合法 SVG。DOM 交互由 tests/figlab_smoke.js 负责。
 *
 * 运行：node webapp/tests/figlab_core_check.js
 */
'use strict';
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ASSETS = path.resolve(__dirname, '..', 'static', 'assets');
const ctx = {
  console,
  esc: (s) => String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
    .replace(/>/g, '&gt;').replace(/"/g, '&quot;'),
  Date, Math, JSON,
};
vm.createContext(ctx);
['draw_core.js', 'draw_assets.js', 'draw_assets_ext.js', 'draw_assets_ext2.js',
  'draw_assets_medical.js', 'draw_assets_ai_grid.js', 'draw_vectors.js'].forEach((f) => {
  vm.runInContext(fs.readFileSync(path.join(ASSETS, f), 'utf8'), ctx, { filename: f });
});

/* 浏览器里 const 声明不挂 window，vm 里同理：要用 runInContext 求值取出来 */
const A = vm.runInContext('DrawAssets', ctx);
const C = vm.runInContext('DrawCore', ctx);
let bad = 0;
const check = (name, ok, detail) => {
  console.log((ok ? '  ok   ' : '  FAIL ') + name + (detail ? '  → ' + detail : ''));
  if (!ok) bad++;
};

check('素材表非空且分类齐全', A.items.length >= 40 && A.cats.length >= 5,
  A.items.length + ' 个 / ' + A.cats.length + ' 类');
check('每个素材都有 zh/en/svg', A.items.every((a) => a.zh && a.en && a.svg));
const vectorOnly = svg => !/<image\b|\bstroke-width="[^"]*"[^>]*\bstroke-width=|NaN|undefined/.test(svg);
check('所有内置图标均可独立输出矢量，线宽属性唯一', A.items.every(a => vectorOnly(A.paint(a))));
check('中文检索命中', A.search('线粒体').some((a) => a.id === 'mitochondrion'));
check('英文检索命中', A.search('conv').some((a) => a.id === 'ml_conv'));
check('分类过滤生效', A.search('', 'ml').every((a) => a.cat === 'ml'));

C.TEMPLATES.forEach((t) => {
  const s = t.build();
  const svg = C.sceneToSvg(s);
  check('模板 ' + t.id + ' 引用完整且无位图', vectorOnly(svg) &&
    s.objects.every(o => o.type !== 'icon' || A.byId(o.asset)));
  check('模板 ' + t.id + ' 可生成', s.objects.length >= 4 && svg.indexOf('<svg') === 0,
    s.objects.length + ' 对象 / ' + svg.length + ' 字节');
});

const spec = 'Conv(3,64,k7,s2) > BN > ReLU > MaxPool(k3,s2) > GAP > FC(128,2)';
const ops = C.parseSpec(spec);
check('DSL 解析出 6 个算子', ops.length === 6, ops.map((o) => o.name).join('>'));
check('卷积参数解析', ops[0].kv.k === '7' && ops[0].args[0] === '3');

const model = C.buildModelScene(spec, { inputSize: 224 });
const blocks = model.objects.filter((o) => o.type === 'shape');
const arrows = model.objects.filter((o) => o.type === 'arrow');
check('结构图块数正确', blocks.length === 6, blocks.length + ' 块');
check('块间箭头数正确（一行内 5 条）', arrows.length === 5, arrows.length + ' 条');
const subs = model.objects.filter((o) => o.type === 'text').map((o) => o.text);
check('输出尺寸已标注', subs.some((t) => t === '109×109'), subs.join('|'));
check('Conv 尺寸 224→109', subs.indexOf('109×109') >= 0, subs.slice(0, 6).join('|'));

const svg = C.sceneToSvg(model);
check('序列化含 viewBox', svg.indexOf('viewBox="0 0 840 630"') > 0);
check('序列化含四种箭头 marker', ['ar-act', 'ar-inh', 'ar-ind', 'ar-tr'].every((k) => svg.indexOf(k) > 0));

/* 括号：path 的 d 末尾多一个引号会生成非法 SVG，浏览器会整段丢弃/错渲染 */
const br = C.sceneToSvg({ canvas: { w: 300, h: 200, bg: '#fff' }, objects: [
  { id: 'l', type: 'bracket', shape: 'bracket', x: 20, y: 20, w: 50, h: 120, flipX: false, stroke: '#000', width: 2, z: 1 },
  { id: 'r', type: 'bracket', shape: 'bracket', x: 120, y: 20, w: 50, h: 120, flipX: true, stroke: '#000', width: 2, z: 2 },
] });
check('括号路径是合法 SVG', br.indexOf('""') < 0 && br.indexOf('L70,140') > 0);
check('左右括号都有 path', (br.match(/<path/g) || []).length >= 2);

/* 大括号基准必须是「{」，翻转到「}」；之前基准写成「}」导致左右按钮对调 */
const brace = C.sceneToSvg({ canvas: { w: 300, h: 200, bg: '#fff' }, objects: [
  { id: 'bl', type: 'bracket', shape: 'brace', x: 20, y: 20, w: 50, h: 120, flipX: false, stroke: '#000', width: 2, z: 1 },
  { id: 'br', type: 'bracket', shape: 'brace', x: 120, y: 20, w: 50, h: 120, flipX: true, stroke: '#000', width: 2, z: 2 },
] });
check('大括号路径合法且左右各一条',
  brace.indexOf('""') < 0 && brace.indexOf('data-oid="bl"') > 0 && brace.indexOf('data-oid="br"') > 0);
check('大括号基准是左括号（上端起于右边）', brace.indexOf('M70,20 Q45,20 45,46.4') > 0);

/* 分组拟合散点图：2 组点 + 2 条二次拟合曲线 */
const fit = C.sceneToSvg({ canvas: { w: 420, h: 300, bg: '#fff' }, objects: [
  { id: 'f', type: 'chart', chart: 'fit', x: 20, y: 20, w: 380, h: 260,
    rows: [[0.3, 0.1, 'A'], [0.8, 0.36, 'A'], [1.3, 0.47, 'A'], [2.9, 1.29, 'A'],
      [4.1, 2.4, 'B'], [6.2, 2.7, 'B'], [8.0, 2.7, 'B'], [11.1, 1.9, 'B']],
    header: ['MSC', 'Myeloid', 'group'], pointSize: 3, lineWidth: 1.8 },
] });
check('分组拟合图画出散点与拟合线',
  (fit.match(/<circle/g) || []).length >= 8 && (fit.match(/<path/g) || []).length >= 2);
check('分组拟合图含两组图例', fit.indexOf('>A<') > 0 && fit.indexOf('>B<') > 0);
check('分组拟合图轴标题取表头', fit.indexOf('MSC') > 0 && fit.indexOf('Myeloid') > 0);

console.log(bad ? '\n失败 ' + bad + ' 项' : '\n全部通过');
process.exit(bad ? 1 : 0);
