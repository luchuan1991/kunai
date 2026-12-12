/* 动态玉块图内核离线自检：node tests/jadebar_core_check.js */
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const core = fs.readFileSync(path.join(ROOT, 'static/tools/jadebar/jadebar_core.js'), 'utf8');
const win = {};
new Function('window', core)(win);
const JADE = win.JADE;
if (!JADE) throw new Error('内核没挂到 window.JADE 上');

let pass = 0;
function ok(cond, msg) {
  if (!cond) { console.error('FAIL ' + msg); process.exitCode = 1; return; }
  pass++;
}

const demo = JSON.parse(fs.readFileSync(path.join(ROOT, 'static/tools/jadebar/demo_data.json'), 'utf8'));
const d = JADE.parse(demo.rows);

/* ---- 1. 解析：年份表头不能被吃成数据 ---- */
ok(d.groups.join(',') === 'A,B,C,D,E', '五组 A~E，实际 ' + d.groups.join(','));
ok(d.frames.join(',') === '2001,2002,2003,2004,2005,2006', '六帧 2001~2006，实际 ' + d.frames.join(','));
ok(d.nFrame === 6, '帧数 6');
ok(d.vmax === 120, '全表最大值 120（不是 2006），实际 ' + d.vmax);
ok(d.values[0][2] === 100 && d.values[1][2] === 120, 'A/B 在 2003 帧的值 100/120');
ok(d.skipped === 0, '没有跳过');

/* ---- 2. 渲染骨架 ---- */
const svg = JADE.render(d, JADE.DEFAULT_STYLE, 2);
ok(svg.indexOf('<svg') === 0 && svg.indexOf('</svg>') > 0, '出完整 svg');
/* 底轨 1 条 + 每圈 2 道（描边 + 主色），B 组 120=满圈所以是 2 个 circle */
ok((svg.match(/stroke="#EBEEF6"/g) || []).length === 1, '一条淡灰蓝底轨');
const circles = (svg.match(/<circle/g) || []).length;
ok(circles === 1 + 2, '底轨 + B 的满圈（描边 + 主色）共 3 个圆，实际 ' + circles);
ok((svg.match(/stroke-linecap="round"/g) || []).length === 8, '其余四圈各两道路径（8 条）');

/* ---- 3. 弧长 = 值 / 基准 ---- */
function arcDeg(p) {
  /* 用起止点算扫过的角度：起点固定 12 点 */
  const m = /M([\d.]+) ([\d.]+) A/.exec(p);
  const a = /A[\d.]+ [\d.]+ 0 (\d) 1 ([\d.]+) ([\d.]+)/.exec(p);
  if (!m || !a) return null;
  const cx = 390, cy = 366;   /* 780×720 画布的圆心 */
  const a0 = Math.atan2(+m[1] - cx, cy - +m[2]);
  const a1 = Math.atan2(+a[2] - cx, cy - +a[3]);
  let deg = (a1 - a0) * 180 / Math.PI;
  if (deg <= 0) deg += 360;
  return deg;
}
const paths = Array.from(svg.matchAll(/<path d="([^"]+)" fill="none" stroke="#(?:5A5A5A|EB4F50|5BA44B|F2CB48|4A78B5|9B7BC4)"/g)).map((m) => m[1]);
const degs = paths.map(arcDeg).filter((x) => x != null);
const cDeg = degs.find((x) => Math.abs(x - 180) < 1.5);      /* C=60/120 → 180° */
ok(!!cDeg, 'C（60/120）扫过 180°，实际 ' + (cDeg || 0).toFixed(1));
const aDeg = degs.find((x) => Math.abs(x - 300) < 2);        /* A=100/120 → 300° */
ok(!!aDeg, 'A（100/120）扫过 300°，实际 ' + (aDeg || 0).toFixed(1));

/* ---- 4. 中心标签 ---- */
const texts = Array.from(svg.matchAll(/<text[^>]*>([^<]*)<\/text>/g)).map((m) => m[1]);
ok(texts.slice(0, 10).filter((t, i) => i % 2 === 0).join(',') === 'A,B,C,D,E', '五个组名（字母与胶囊交替），实际 ' + texts.slice(0, 10).join(','));
ok(texts.indexOf('83.33%') >= 0, 'A 显示 83.33%');
ok(texts.indexOf('100.00%') >= 0, 'B 显示 100.00%');
ok(texts.indexOf('50.00%') >= 0, 'C 显示 50.00%');
ok((svg.match(/rx="13"/g) || []).length === 5, '五个圆角胶囊');
ok(texts.indexOf('2003') >= 0, '右下角显示当前帧名 2003');

/* ---- 5. 标签显示形式 ---- */
const valSvg = JADE.render(JADE.parse(demo.rows), Object.assign({}, JADE.DEFAULT_STYLE, { labelMode: 'value' }), 2);
ok(valSvg.indexOf('>100<') > 0 && valSvg.indexOf('83.33%') < 0, '数值模式只写 100');
const bothSvg = JADE.render(JADE.parse(demo.rows), Object.assign({}, JADE.DEFAULT_STYLE, { labelMode: 'both' }), 2);
ok(bothSvg.indexOf('100（100.00%）') > 0 || bothSvg.indexOf('100（83.33%）') > 0, '全显示模式数值+百分比');

/* ---- 6. 本帧归一 ---- */
/* 2003 帧的本帧最大值正好也是 120，两种口径相同；换 2001 帧（本帧最大 90）才看得出差别 */
const fSvg = JADE.render(JADE.parse(demo.rows), Object.assign({}, JADE.DEFAULT_STYLE, { fracMode: 'frame' }), 0);
const gSvg = JADE.render(JADE.parse(demo.rows), JADE.DEFAULT_STYLE, 0);
ok(fSvg !== gSvg, '2001 帧两种归一口径出图不同');
ok((fSvg.match(/<circle/g) || []).length >= 3, '本帧归一后 2001 的 E=90 变成满圈');

/* ---- 7. 组色（实测） ---- */
['#EB4F50', '#5BA44B', '#F2CB48'].forEach((c) => {
  ok(svg.indexOf('stroke="' + c + '"') > 0, '原图色 ' + c + ' 在');
});

/* ---- 8. 帧切换 ---- */
const f0 = JADE.render(JADE.parse(demo.rows), JADE.DEFAULT_STYLE, 0);
const f5 = JADE.render(JADE.parse(demo.rows), JADE.DEFAULT_STYLE, 5);
ok(f0 !== f5, '不同帧出图不同');
const t0 = (f0.match(/<text[^>]*>([^<]*)<\/text>/g) || []).join('');
ok(t0.indexOf('2001') >= 0, '第 0 帧标 2001');

/* ---- 9. 脏数据与兜底 ---- */
const dirty = JADE.parse([['Group', 'a', 'b'], ['A', 1, 2], ['', 3, 4], ['B', 'x', 'y'], ['C', 5, 6]]);
ok(dirty.groups.join(',') === 'A,C' && dirty.skipped === 2, '空组名 / 无数值行跳过：' + dirty.groups.join(',') + '/' + dirty.skipped);
ok(JADE.parse([]).empty, '空表标记 empty');
ok(JADE.render(JADE.parse([]), JADE.DEFAULT_STYLE, 0).indexOf('没有可画的数据') > 0, '空表出提示');

/* ---- 10. 单帧也能画 ---- */
const one = JADE.parse([['Group', 'v'], ['A', 5], ['B', 3]]);
ok(one.nFrame === 1, '单帧解析');
ok(JADE.render(one, JADE.DEFAULT_STYLE, 0).indexOf('<path') > 0, '单帧也能出图');

/* ---- 11. 越界帧自动夹紧 ---- */
const clamp = JADE.render(JADE.parse(demo.rows), JADE.DEFAULT_STYLE, 99);
ok(clamp.indexOf('2006') > 0, '帧号越界夹到最后一帧');

/* ---- 12. CSV ---- */
const csv = JADE.toCsv(d).split('\n');
ok(csv.length === 6 && csv[0] === 'group,2001,2002,2003,2004,2005,2006', 'CSV 6 行含表头');

console.log('jadebar core check: ' + pass + ' 项通过');
