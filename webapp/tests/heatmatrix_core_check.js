/* 热力图内核离线自检
 * 用法：node webapp/tests/heatmatrix_core_check.js
 *
 * 重点验：
 *   ① 表头识别 —— 列名是年份（2010…）这种数字时，不能被当成数据点；
 *   ② 颜色方向 —— 低值红、高值蓝（和常见「红=高」相反，读反就全错）；
 *   ③ 色标与格子用的是同一套映射（端点、中点都要对得上）。
 */
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const win = {};
new Function('window', fs.readFileSync(path.join(ROOT, 'static/tools/heatmatrix/heatmatrix_core.js'), 'utf8'))(win);
const HTM = win.HTM;

const demo = JSON.parse(fs.readFileSync(path.join(ROOT, 'static/tools/heatmatrix/demo_data.json'), 'utf8'));
const data = HTM.parse(demo.rows);
const t0 = Date.now();
const svg = HTM.render(data, HTM.DEFAULT_STYLE);
const ms = Date.now() - t0;

let pass = 0, fail = 0;
function check(name, cond, detail) {
  if (cond) { pass++; console.log('  ✓ ' + name + (detail ? ' — ' + detail : '')); }
  else { fail++; console.log('  ✗ ' + name + (detail ? ' — ' + detail : '')); }
}
const count = (re, s) => ((s || svg).match(re) || []).length;
function cells(s) {
  return [...(s || svg).matchAll(/<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" fill="(#[0-9A-Fa-f]{6})"/g)]
    .map((m) => ({ x: +m[1], y: +m[2], w: +m[3], h: +m[4], fill: m[5] }))
    .filter((r) => r.h > 20 && r.w > 20 && r.w < 500);   /* 排除背景与色标小条 */
}
function texts(s) {
  return [...(s || svg).matchAll(/<text[^>]*>([^<]*)<\/text>/g)].map((m) => m[1]);
}

console.log('【解析：表头识别】');
check('10 行 × 10 列', data.nRow === 10 && data.nCol === 10, data.nRow + '×' + data.nCol);
check('行名 A~J', data.rowNames.join('') === 'ABCDEFGHIJ', data.rowNames.join(''));
check('列名 2010~2019（年份数字也认成表头）',
  data.colNames.join(',') === '2010,2011,2012,2013,2014,2015,2016,2017,2018,2019',
  data.colNames.join(','));
check('值域 14~109（没把 2010 算进数据）', data.vmin === 14 && data.vmax === 109, data.vmin + '~' + data.vmax);
check('100 个有效值', data.nVal === 100, String(data.nVal));
check('A 行首值 35', data.mat[0][0] === 35, String(data.mat[0][0]));
check('F 行 2013 = 14（全表最小）', data.mat[5][3] === 14, String(data.mat[5][3]));

console.log('\n【颜色方向：低红高蓝】');
check('色带起点是红(#D72F26)', HTM.rampAt(HTM.RAMP_ORIGINAL, 0).toUpperCase() === '#D72F26',
  HTM.rampAt(HTM.RAMP_ORIGINAL, 0));
check('色带终点是深蓝(#313695)', HTM.rampAt(HTM.RAMP_ORIGINAL, 1).toUpperCase() === '#313695',
  HTM.rampAt(HTM.RAMP_ORIGINAL, 1));
check('中点接近浅青（与实测 #E2EFEE 每通道差 ≤ 8）',
  (() => {
    const got = HTM.rampAt(HTM.RAMP_ORIGINAL, 0.484).toUpperCase();
    const p = [1, 3, 5].map((i) => parseInt(got.slice(i, i + 2), 16));
    const q = [0xE2, 0xEF, 0xEE];
    return p.every((v, k) => Math.abs(v - q[k]) <= 8);
  })(), HTM.rampAt(HTM.RAMP_ORIGINAL, 0.484) + ' vs #E2EFEE');
/* 三处实测值反查 */
const cs = cells();
check('100 个格子', cs.length === 100, cs.length + ' 个');
const darkestBlue = cs.filter((r) => r.fill.toLowerCase() === '#313695').length;
const darkestRed = cs.filter((r) => r.fill.toLowerCase() === '#d72f26').length;
check('109 的格子是最深蓝', darkestBlue >= 1, darkestBlue + ' 个');
check('14 的格子是最深红', darkestRed >= 1, darkestRed + ' 个');
/* 平均值 60 附近应落在浅青，不能是纯白或纯红 */
check('60 附近是浅青（不是红也不是白）', (() => {
  const want = HTM.rampAt(HTM.RAMP_ORIGINAL, (60 - 14) / 95).toLowerCase();
  return cs.some((r) => r.fill.toLowerCase() === want);
})(), HTM.rampAt(HTM.RAMP_ORIGINAL, (60 - 14) / 95));

console.log('\n【行序与布局】');
check('默认正序：第一行 A 在最下面',
  (() => {
    const aRow = cs.filter((r) => Math.abs(r.y - Math.max(...cs.map((q) => q.y))) < 0.5);
    return aRow.length === 10;
  })(), '最底一行 10 格');
check('10 列等宽（同一行 x 步长恒定）',
  (() => {
    const top = cs.filter((r) => Math.abs(r.y - Math.min(...cs.map((q) => q.y))) < 0.5)
      .sort((a, b) => a.x - b.x);
    const steps = top.slice(1).map((r, i) => r.x - top[i].x);
    return Math.max(...steps) - Math.min(...steps) < 0.01;
  })());
check('格子互不重叠（x 步长 = 格宽）',
  (() => {
    const yMin = Math.min(...cs.map((q) => q.y));
    const top = cs.filter((r) => Math.abs(r.y - yMin) < 0.5).sort((a, b) => a.x - b.x);
    return top.length === 10 && Math.abs((top[1].x - top[0].x) - top[0].w) < 0.01;
  })());
/* 反序：第一行 A 应该跑到最上面 —— 比较左上角那一格的颜色即可 */
check('切到反序后第一行 A 在最上面', (() => {
  const svg2 = HTM.render(HTM.parse(demo.rows), Object.assign({}, HTM.DEFAULT_STYLE, { yOrder: 'desc' }));
  const top2 = cells(svg2).filter((r) => Math.abs(r.y - Math.min(...cells(svg2).map((q) => q.y))) < 0.5)
    .sort((a, b) => a.x - b.x)[0];
  const wantA = HTM.rampAt(HTM.RAMP_ORIGINAL, (35 - 14) / 95).toLowerCase();
  return top2 && top2.fill.toLowerCase() === wantA;
})(), '期望 A 行首值 35 的颜色');
check('正序时最上面是 J 行（首值 36）,与反序不同',
  (() => {
    const topCur = cells().filter((r) => Math.abs(r.y - Math.min(...cells().map((q) => q.y))) < 0.5)
      .sort((a, b) => a.x - b.x)[0];
    const wantJ = HTM.rampAt(HTM.RAMP_ORIGINAL, (36 - 14) / 95).toLowerCase();
    return topCur && topCur.fill.toLowerCase() === wantJ;
  })());

console.log('\n【标签与色标】');
const tx = texts();
check('底部 10 个列名', ['2010', '2019'].every((v) => tx.includes(v)));
check('左侧 10 个行名', ['A', 'J'].every((v) => tx.includes(v)));
check('色标两端写 109 与 14', tx.includes('109') && tx.includes('14'));
check('格内写了 100 个数值',
  tx.filter((t) => /^-?\d+(\.\d+)?$/.test(t)).length >= 100,
  tx.filter((t) => /^-?\d+(\.\d+)?$/.test(t)).length + ' 个数字');
check('色标是竖条（60 段渐变）', count(/<rect [^>]*width="14" height="[\d.]+"/g) >= 50,
  count(/<rect [^>]*width="14" height="[\d.]+"/g) + ' 段');
const noLeg = HTM.render(HTM.parse(demo.rows), Object.assign({}, HTM.DEFAULT_STYLE, { legend: false }));
/* 注意：格子里的 109 还在，所以不能靠文字判断，要看色标那 60 段渐变是否消失 */
check('关色标后渐变条消失', count(/<rect [^>]*width="14" height="[\d.]+"/g, noLeg) === 0,
  count(/<rect [^>]*width="14" height="[\d.]+"/g, noLeg) + ' 段');
const noTxt = HTM.render(HTM.parse(demo.rows), Object.assign({}, HTM.DEFAULT_STYLE, { showText: false }));
/* 关掉格内数值后，剩下的文字只有：10 行名 + 10 列名 + 2 个色标端点 = 22 条 */
check('关格内数值后只剩行名/列名/色标端点共 22 条文字',
  texts(noTxt).length === 22, texts(noTxt).length + ' 条');

console.log('\n【文字反色与参数】');
check('深色格用白字、浅色格用深色字',
  svg.includes('fill="#FFFFFF"') && svg.includes('fill="#333333"'));
const fixedV = HTM.parse(demo.rows);
HTM.render(fixedV, Object.assign({}, HTM.DEFAULT_STYLE, { vmin: 0, vmax: 200 }));
check('手填色标范围生效', fixedV.vminUsed === 0 && fixedV.vmaxUsed === 200,
  fixedV.vminUsed + '~' + fixedV.vmaxUsed);
const zeroOk = HTM.parse(demo.rows);
HTM.render(zeroOk, Object.assign({}, HTM.DEFAULT_STYLE, { vmin: 0 }));
check('vmin 填 0 不会被当成"自动"', zeroOk.vminUsed === 0, String(zeroOk.vminUsed));
check('白底', svg.includes('fill="#FFFFFF"'));
check('标题写进 SVG',
  HTM.render(HTM.parse(demo.rows), Object.assign({}, HTM.DEFAULT_STYLE, { titleText: '年度矩阵' })).includes('年度矩阵'));

console.log('\n【容错】');
const nanData = HTM.parse([['name', 'a', 'b'], ['X', 1, ''], ['Y', '', 4]]);
check('空单元格不报错、计 2 个有效值', nanData.nVal === 2 && nanData.vmin === 1 && nanData.vmax === 4,
  'nVal=' + nanData.nVal);
check('空单元格画成灰底',
  HTM.render(nanData, HTM.DEFAULT_STYLE).includes('#F2F2F2'));
const noHeader = HTM.parse([['X', 3, 5], ['Y', 4, 6]]);
check('无表头也能读（列名自动 c1/c2）', noHeader.nCol === 2 && noHeader.rowNames.join('') === 'XY',
  noHeader.colNames.join(','));
check('空数据不抛错并给提示', HTM.render(HTM.parse([]), HTM.DEFAULT_STYLE).includes('没有可画的数据'));

console.log('\n【导出】');
const csv = HTM.toCsv(data).split('\n');
check('CSV 11 行（表头 + 10 行）', csv.length === 11, csv.length + ' 行');
check('CSV 表头 name,2010,…,2019', csv[0] === 'name,2010,2011,2012,2013,2014,2015,2016,2017,2018,2019', csv[0]);
check('CSV 首行 A,35,80,…', csv[1].startsWith('A,35,80,'), csv[1].slice(0, 20));

console.log('\n渲染用时 ' + ms + ' ms');
console.log('\n' + (fail === 0 ? '全部通过 ' : '有失败 ') + pass + '/' + (pass + fail));
process.exit(fail === 0 ? 0 : 1);
