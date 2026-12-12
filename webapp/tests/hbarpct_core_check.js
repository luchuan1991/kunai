/* 堆积条形图内核离线自检：node tests/hbarpct_core_check.js */
const fs = require('fs');
const path = require('path');
const CORE = path.join(__dirname, '..', 'static', 'tools', 'hbarpct', 'hbarpct_core.js');
const win = {};
new Function('window', fs.readFileSync(CORE, 'utf8'))(win);
const P = win.HBP;
const demo = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'static', 'tools', 'hbarpct', 'demo_data.json'), 'utf8'));

let pass = 0, fail = 0;
function ok(cond, msg) { if (cond) { pass++; return; } fail++; console.log('  ✗ ' + msg); }
const close = (a, b, tol) => Math.abs(a - b) <= (tol == null ? 1e-6 : tol);

/* ---- 1. 解析 ---- */
const d = P.parse(demo.rows);
ok(d.recs.length === 45, '45 条记录，实际 ' + d.recs.length);
ok(d.aNames.join(',') === 'p1,p2,p3,p4,p5', 'A 列 5 个样本');
ok(d.bNames.length === 9 && d.bNames[0] === 'Epithelial', 'B 列 9 类细胞，首项 Epithelial');

/* ---- 2. 朝向 ---- */
const o = P.orient(d, 'b');
ok(o.nBars === 9 && o.nSegs === 5, 'B 列作 Y 轴：9 条 × 5 段');
ok(o.bars[0].name === 'Epithelial', '第一条是 Epithelial');
ok(close(o.bars[0].total, 100), 'Epithelial 合计 = 100（示例即百分比）');
ok(o.bars[0].pct.map((x) => x.toFixed(1)).join(' ') === '5.6 12.3 52.5 20.3 9.4', 'Epithelial 占比 5.6/12.3/52.5/20.3/9.4');
ok(close(o.bars[0].pct.reduce((a, b) => a + b, 0), 100), '每条占比合计 100%');
const oa = P.orient(d, 'a');
ok(oa.nBars === 5 && oa.nSegs === 9, 'A 列作 Y 轴：5 条 × 9 段（AB 换位）');
ok(close(oa.grand, o.grand), '换位前后总合计不变');

/* ---- 3. 出图 ---- */
const svg = P.render(d, P.DEFAULT_STYLE);
const g = d.geo;
const rects = Array.from(svg.matchAll(/<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" fill="(#[0-9A-F]{6})" stroke="#FFFFFF"/g));
ok(rects.length === 45, '9 条 × 5 段 = 45 块，实际 ' + rects.length);
const w0 = rects.slice(0, 5).reduce((a, m) => a + +m[3], 0);
ok(Math.abs(w0 - g.pw) < 1.5, '第一条从左沿一直铺到右沿（' + w0.toFixed(1) + ' vs ' + g.pw.toFixed(1) + '）');
/* 段顺序默认按数据（p1…p5） */
const titles = Array.from(svg.matchAll(/<title>Epithelial · (\w+)：/g)).map((m) => m[1]);
ok(titles.join(',') === 'p1,p2,p3,p4,p5', '默认段顺序 p1…p5，实际 ' + titles.join(','));

/* ---- 4. 参数 ---- */
ok(P.render(d, { axis: 'a' }).indexOf('<svg') === 0, '切到 A 列也能出图');
ok(P.render(d, { segOrder: 'share-desc' }) !== svg, '段顺序可切');
ok(P.render(d, { showPct: true }).indexOf('>52.5%<') > 0, '段内可写百分比');
ok(P.render(d, { legendPos: 'bottom' }) !== svg, '图例位置可切');
ok(P.render(d, { showLegend: false }).indexOf('>p5</text>') < 0, '关图例后不写段名');
ok(P.render(d, { titleText: '细胞构成' }).indexOf('细胞构成') > 0, '标题写入');
ok(/width="900" height="600"/.test(P.render(d, { width: 900, height: 600 })), '宽高透传');

/* ---- 5. 脏数据与报错 ---- */
const dirty = P.parse([['A', 'B', 'V'], ['g1', 'v1', 1], ['g1', '', 2], ['', 'v2', 3], ['g2', 'v1', 'x']]);
ok(dirty.recs.length === 1 && dirty.skipped === 3, '脏行跳过 3 条，剩 1 条');
let m1 = '';
try { P.parse([]); } catch (e) { m1 = e.message; }
ok(/没有数据/.test(m1), '空表报错');
let m2 = '';
try { P.parse([['A', 'B', 'V'], ['a', 'b', -1]]); } catch (e) { m2 = e.message; }
ok(/没读到有效行/.test(m2), '负值行被挡掉');

/* ---- 6. CSV ---- */
const csv = P.toCsv(o).split('\n');
ok(csv[0] === 'bar,p1,p2,p3,p4,p5,total', 'CSV 表头');
ok(csv.length === 10, '1 + 9 条 = 10 行，实际 ' + csv.length);
ok(/^Epithelial,5\.592841,12\.270694,52\.483221,20\.268456,9\.384787,99\.999999$/.test(csv[1]),
  'Epithelial 行数值（原始合计 99.999999，柱内仍归一到 100%）');

console.log('hbarpct core check: ' + pass + ' 项通过' + (fail ? '，' + fail + ' 项失败' : ''));
if (fail) process.exit(1);
