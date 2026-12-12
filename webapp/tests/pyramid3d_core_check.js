/* 3D 金字塔图内核离线自检：node tests/pyramid3d_core_check.js */
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const core = fs.readFileSync(path.join(ROOT, 'static/tools/pyramid3d/pyramid3d_core.js'), 'utf8');
const win = {};
new Function('window', core)(win);
const PYR = win.PYR;
if (!PYR) throw new Error('内核没挂到 window.PYR 上');

let pass = 0;
function ok(cond, msg) {
  if (!cond) { console.error('FAIL ' + msg); process.exitCode = 1; return; }
  pass++;
}

const demo = JSON.parse(fs.readFileSync(path.join(ROOT, 'static/tools/pyramid3d/demo_data.json'), 'utf8'));
const d = PYR.parse(demo.rows);

/* ---- 1. 两列解析 ---- */
ok(d.items.length === 5, '5 个台阶，实际 ' + d.items.length);
ok(d.total === 13527, '合计 13527，实际 ' + d.total);
ok(d.max === 5654, '最大 5654，实际 ' + d.max);
ok(d.skipped === 0, '没有跳过行');
ok(d.nameCol === 'name' && d.valueCol === 'value', '列名取自表头 name/value');
ok(Math.abs(d.items[0].share - 5654 / 13527) < 1e-12, '占比 = 值 / 合计');

/* ---- 2. 千分位与百分比 ---- */
ok(PYR.fmtVal(5654, 'space') === '5 654', '空格分千位 → 5 654，实际 ' + PYR.fmtVal(5654, 'space'));
ok(PYR.fmtVal(5654, 'comma') === '5,654', '逗号分千位');
ok(PYR.fmtVal(5654, 'plain') === '5654', '不分割');
ok(PYR.fmtVal(5654, 'pct', 13527) === '41.8%', '百分比 41.8%，实际 ' + PYR.fmtVal(5654, 'pct', 13527));
ok(PYR.fmtVal(1234567, 'space') === '1 234 567', '百万级也要分');
ok(PYR.fmtVal(12.5, 'space') === '12.5', '小数保留一位');

/* ---- 3. 锥体几何：底大尖小、高度按数值占比 ---- */
const svg = PYR.render(d, PYR.DEFAULT_STYLE);
const bands = d.bands;
ok(bands.length === 5, '5 条带');
ok(bands[0].it.name === 'Website Visits', '底面是值最大的那行');
ok(bands[4].it.name === 'Finalized', '锥尖是值最小的那行');
ok(bands[0].rBot > bands[1].rBot && bands[1].rBot > bands[2].rBot, '半径自下而上递减');
ok(bands[4].rTop === 0, '锥尖半径 0');
ok(bands[0].yTop < bands[0].yBot, '每带上边界在上方');
for (let i = 0; i < 5; i++) {
  const h = bands[i].yBot - bands[i].yTop;
  const want = bands[0].yBot - bands[0].yTop;
  const ratio = h / want;
  const exp = bands[i].it.value / bands[0].it.value;
  ok(Math.abs(ratio - exp) < 0.02, '第 ' + (i + 1) + ' 带高度比 ' + ratio.toFixed(3)
    + ' ≈ 数值比 ' + exp.toFixed(3));
}

/* ---- 4. 渲染骨架 ---- */
ok(svg.indexOf('<svg') === 0 && svg.indexOf('</svg>') > 0, '出完整 svg');
ok((svg.match(/<linearGradient/g) || []).length === 5, '5 条带各有渐变');
ok((svg.match(/<path d="M[^"]+" fill="url\(#pyrg\d\)"/g) || []).length === 5, '5 个锥面带');
const texts = Array.from(svg.matchAll(/<text[^>]*>([^<]*)<\/text>/g)).map((m) => m[1]);
ok(texts.indexOf('Website Visits (5 654)') >= 0, '底面标签带空格千分位');
ok(texts.indexOf('Finalized (846)') >= 0, '锥尖标签在');
ok(texts.length === 5, '5 个标签，实际 ' + texts.length);

/* ---- 5. 渐变：两侧比中间暗 ---- */
const stops = Array.from(svg.matchAll(/stop-color="(#[0-9A-F]{6})"/g)).map((m) => m[1]);
ok(stops.length === 15, '5 带 × 3 档色标，实际 ' + stops.length);
ok(stops[0] === stops[2] && stops[0] !== stops[1], '两端同色、中间亮色');
const lum = (h) => parseInt(h.slice(1, 3), 16) + parseInt(h.slice(3, 5), 16) + parseInt(h.slice(5, 7), 16);
ok(lum(stops[0]) < lum(stops[1]), '侧边比中间暗');

/* ---- 6. 自动排序：乱序输入也把大值铺到底面 ---- */
const raw = [['name', 'value'], ['a', 10], ['b', 500], ['c', 60]];
const du = PYR.parse(raw);
PYR.render(du, PYR.DEFAULT_STYLE);
ok(du.bands[0].it.name === 'b', '乱序输入底面仍是最大值 b');
const dn = PYR.parse(raw);
PYR.render(dn, Object.assign({}, PYR.DEFAULT_STYLE, { autoSort: false }));
ok(dn.bands[0].it.name === 'a', '关掉排序就按原顺序');

/* ---- 7. 高度口径可切 ---- */
const de = PYR.parse(demo.rows);
PYR.render(de, Object.assign({}, PYR.DEFAULT_STYLE, { heightMode: 'equal' }));
const hs = de.bands.map((b) => b.yBot - b.yTop);
ok(Math.abs(hs[0] - hs[4]) < 0.02, '等分口径下每带一样高');
const dsq = PYR.parse(demo.rows);
PYR.render(dsq, Object.assign({}, PYR.DEFAULT_STYLE, { heightMode: 'sqrt' }));
const hsq = dsq.bands.map((b) => b.yBot - b.yTop);
ok(hsq[0] / hsq[4] < 5654 / 846 && hsq[0] / hsq[4] > 1, '开方口径把差距压小');

/* ---- 8. 标签让位：密集小台阶不叠字 ---- */
const many = [['name', 'value']];
for (let i = 0; i < 9; i++) many.push(['S' + i, 100 - i * 10]);
const dm = PYR.parse(many);
const svgm = PYR.render(dm, Object.assign({}, PYR.DEFAULT_STYLE, { labelSize: 12, labelGap: 4 }));
const ys = Array.from(svgm.matchAll(/<text[^>]*y="([\d.]+)"[^>]*font-size="12"/g)).map((m) => +m[1]);
ok(ys.length === 9, '9 个标签，实际 ' + ys.length);
let minGap = 1e9;
for (let i = 1; i < ys.length; i++) minGap = Math.min(minGap, ys[i] - ys[i - 1]);
ok(minGap >= 12 * 1.15 + 4 - 0.01, '相邻标签间距 ≥ 字号×1.15+间距，实际 ' + minGap.toFixed(1));

/* ---- 9. 参数开关 ---- */
const noLabel = PYR.render(d, Object.assign({}, PYR.DEFAULT_STYLE, { labelShow: false }));
ok((noLabel.match(/<text/g) || []).length === 0, '关掉标签就一个字都不写');
const flat0 = PYR.render(d, Object.assign({}, PYR.DEFAULT_STYLE, { flat: 0 }));
ok(flat0.indexOf('A') > 0 && (flat0.match(/<linearGradient/g) || []).length === 5, '扁度 0 仍能出图');
const t2 = PYR.render(d, Object.assign({}, PYR.DEFAULT_STYLE, { titleText: '转化漏斗' }));
ok(t2.indexOf('>转化漏斗<') > 0, '标题能写');
const big = PYR.render(d, Object.assign({}, PYR.DEFAULT_STYLE, { width: 900, height: 760 }));
ok(big.indexOf('width="900" height="760"') > 0, '画布尺寸可调');

/* ---- 10. 脏表 / 空表 / CSV ---- */
const dirty = [['name', 'value'], ['甲', 5], ['', 9], ['乙', 'x'], ['丙', 1]];
const dd = PYR.parse(dirty);
ok(dd.items.length === 2 && dd.skipped === 2, '空名与非数值各跳一行，实际 ' + dd.items.length + '/' + dd.skipped);
ok(PYR.parse([]).empty === true, '空表返回 empty');
ok(PYR.render(PYR.parse([]), PYR.DEFAULT_STYLE).indexOf('没有可画的数据') > 0, '空表有提示');
const csv = PYR.toCsv(d).split('\n');
ok(csv[0] === 'name,value,share' && csv.length === 6, 'CSV 表头 + 5 行，实际 ' + csv.length);

console.log('pyramid3d core check: ' + pass + ' 项通过');
