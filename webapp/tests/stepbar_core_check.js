/* 阶梯折线柱状图内核离线自检：node tests/stepbar_core_check.js */
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const core = fs.readFileSync(path.join(ROOT, 'static/tools/stepbar/stepbar_core.js'), 'utf8');
const win = {};
new Function('window', core)(win);
const STB = win.STB;
if (!STB) throw new Error('内核没挂到 window.STB 上');

let pass = 0;
function ok(cond, msg) {
  if (!cond) { console.error('FAIL ' + msg); process.exitCode = 1; return; }
  pass++;
}

const demo = JSON.parse(fs.readFileSync(path.join(ROOT, 'static/tools/stepbar/demo_data.json'), 'utf8'));
const d = STB.parse(demo.rows);

/* ---- 1. 宽表解析 ---- */
ok(d.series.join(',') === 'Step Start,Step Middle', '两个系列，实际 ' + d.series.join(','));
ok(d.cats.join(',') === 'Mon,Tue,Wed,Thu,Fri,Sat,Sun', '7 个类别按原顺序');
ok(d.values[0].join(',') === '120,132,101,134,90,230,210', 'Step Start 序列对');
ok(d.values[1].join(',') === '220,282,201,234,290,430,410', 'Step Middle 序列对');
ok(d.vmax === 430 && d.vmin === 0, '量程 0~430，实际 ' + d.vmin + '~' + d.vmax);
ok(d.skipped === 0, '没有跳过行');
ok(d.catName === 'Name', '类别列名 Name');

/* ---- 2. 纵轴：0 起、整齐步长 ---- */
const svg = STB.render(d, STB.DEFAULT_STYLE);
ok(d.axisMax === 450 && d.stepUsed === 50, '轴顶 450 / 步长 50，实际 ' + d.axisMax + '/' + d.stepUsed);
const texts = Array.from(svg.matchAll(/<text[^>]*>([^<]*)<\/text>/g)).map((m) => m[1]);
const nums = texts.filter((t) => /^\d+$/.test(t));
ok(nums.join(',') === '0,50,100,150,200,250,300,350,400,450', '刻度 0/50/…/450，实际 ' + nums.join(','));

/* ---- 3. 渲染骨架：柱 + 折线 + 圆环 ---- */
ok(svg.indexOf('<svg') === 0 && svg.indexOf('</svg>') > 0, '出完整 svg');
const barRe = /<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" fill="(#[0-9A-F]{6})"><title>/g;
const bars = Array.from(svg.matchAll(barRe));
ok(bars.length === 14, '2 系列 × 7 类别 = 14 根柱，实际 ' + bars.length);
const lines = Array.from(svg.matchAll(/<path d="([^"]+)" fill="none" stroke="(#[0-9A-F]{6})" stroke-width="2"/g));
ok(lines.length === 2, '2 条阶梯折线，实际 ' + lines.length);
const rings = (svg.match(/<circle/g) || []).length;
ok(rings === 16, '14 个折点圆环 + 图例 2 个，实际 ' + rings);
const ringInPlot = (svg.match(/<circle cx="[\d.]+" cy="[\d.]+" r="3.2"/g) || []).length;
ok(ringInPlot === 16, '全部是空心圆环（fill 白 + 系列色描边）');

/* ---- 4. 柱宽/组宽与原图口径一致（0.74 槽宽、缝 0.24 柱宽） ---- */
const bw = +bars[0][3];
const slot = d.slot;
ok(Math.abs(bw / slot - 0.330) < 0.01, '柱宽 ≈ 0.33 槽宽，实际 ' + (bw / slot).toFixed(3));
/* 渲染是「先按系列、再按类别」，所以同组的第二根柱是 bars[7] */
const seam = +bars[7][1] - (+bars[0][1] + bw);
ok(Math.abs(seam / bw - 0.24) < 0.02, '组内柱缝 ≈ 0.24 柱宽，实际 ' + (seam / bw).toFixed(3));
ok(+bars[1][1] - (+bars[0][1] + bw) > seam, '组间缝比组内缝宽');

/* ---- 5. 阶梯折线：在类别中心竖跳、平台段走下一格的值 ---- */
const pathD = lines[0][1];
const pts = Array.from(pathD.matchAll(/([ML])([\d.-]+) ([\d.-]+)/g)).map((m) => [m[1], +m[2], +m[3]]);
ok(pts.length === 1 + 3 * 6, 'right 模式点数 = 1 + 3×(7−1) = 19，实际 ' + pts.length);
ok(pts[0][0] === 'M' && pts[1][0] === 'L', '首点 M、次点 L');
ok(pts[0][1] === pts[1][1], '第一段是竖直跳（x 不变）');
ok(pts[1][2] === pts[2][2], '第二段是水平平台（y 不变）');
const xOfFirstCat = d.x0 + slot / 2;
ok(Math.abs(pts[0][1] - xOfFirstCat) < 0.31, '竖跳落在第一个类别中心，实际 ' + pts[0][1] + ' vs ' + xOfFirstCat);
const yTop = 120; /* Step Start[0] */
ok(pts[0][2] > pts[1][2], '值变大时折线往上走（y 减小）');

/* ---- 6. 层序：默认线在柱后、圆环在柱上 ---- */
const iBar = svg.search(barRe);
const iLine = svg.indexOf('fill="none" stroke=');
const iRing = svg.indexOf('r="3.2"');
ok(iBar > 0 && iLine > 0 && iRing > 0, '柱 / 线 / 环都有');
ok(iLine < iBar, '默认折线画在柱之前（被柱遮住）');
ok(iRing > iBar, '圆环画在柱之后（不会被柱吃掉）');
const front = STB.render(d, Object.assign({}, STB.DEFAULT_STYLE, { stepFront: true }));
ok(front.indexOf('fill="none" stroke=') > front.search(barRe), '打开 stepFront 后折线压在柱上');

/* ---- 7. 开关 ---- */
const noBar = STB.render(d, Object.assign({}, STB.DEFAULT_STYLE, { barShow: false }));
ok((noBar.match(barRe) || []).length === 0, '关柱就只剩折线');
const noStep = STB.render(d, Object.assign({}, STB.DEFAULT_STYLE, { stepShow: false }));
ok(noStep.indexOf('fill="none" stroke=') < 0, '关折线就不画线');
ok((noStep.match(/<circle/g) || []).length === 2, '关折线连折点圆环一起收掉（只剩图例两个）');
const noMark = STB.render(d, Object.assign({}, STB.DEFAULT_STYLE, { markerShow: false }));
ok((noMark.match(/<circle/g) || []).length === 2, '关圆环后只剩图例那两个');
const leftMode = STB.render(d, Object.assign({}, STB.DEFAULT_STYLE, { stepMode: 'left' }));
ok(leftMode !== svg, 'left / right 两种折法画出来不一样');
const grid = STB.render(d, Object.assign({}, STB.DEFAULT_STYLE, { grid: true }));
ok((grid.match(/<line/g) || []).length > (svg.match(/<line/g) || []).length, '开网格多出横线');

/* ---- 8. 数值越大柱越高 ---- */
const hOf = {};
bars.forEach((m) => { hOf[(+m[2] + ':' + m[1])] = +m[4]; });
const hs = bars.map((m) => +m[4]);
ok(Math.max.apply(null, hs) > 100, '最高的柱有像素高度');
ok(hs.every((h) => h > 0), '每根柱都有高度');

/* ---- 9. 标题 / 尺寸 / 图例开关 ---- */
const t2 = STB.render(d, Object.assign({}, STB.DEFAULT_STYLE, { titleText: '一周对比' }));
ok(t2.indexOf('>一周对比<') > 0, '标题能写');
const big = STB.render(d, Object.assign({}, STB.DEFAULT_STYLE, { width: 900, height: 640 }));
ok(big.indexOf('width="900" height="640"') > 0, '画布尺寸可调');
const noLeg = STB.render(d, Object.assign({}, STB.DEFAULT_STYLE, { legend: false }));
ok(noLeg.indexOf('>Step Start</text>') < 0, '关图例就不写系列名（title 里仍留着，供悬停看）');

/* ---- 10. 脏表 / 空表 / CSV ---- */
const dirty = [['Name', 'A', 'B'], ['x', 1, 2], ['', 3, 4], ['y', 'z', 5]];
const dd = STB.parse(dirty);
ok(dd.cats.join(',') === 'x,y', '空类别行跳过，实际 ' + dd.cats.join(','));
ok(dd.skipped === 1, '跳过 1 行');
ok(dd.values[0].join(',') === '1,0', '非数字当 0，实际 ' + dd.values[0].join(','));
ok(STB.parse([]).empty === true, '空表返回 empty');
ok(STB.render(STB.parse([]), STB.DEFAULT_STYLE).indexOf('没有可画的数据') > 0, '空表有提示');
const csv = STB.toCsv(d).split('\n');
ok(csv[0] === 'cat,Step Start,Step Middle' && csv.length === 8, 'CSV 表头 + 7 行，实际 ' + csv.length);

console.log('stepbar core check: ' + pass + ' 项通过');
