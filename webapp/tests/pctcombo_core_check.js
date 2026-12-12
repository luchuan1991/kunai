/* 百分比堆积组合图内核离线自检：node tests/pctcombo_core_check.js */
const fs = require('fs');
const path = require('path');
const CORE = path.join(__dirname, '..', 'static', 'tools', 'pctcombo', 'pctcombo_core.js');
const win = {};
new Function('window', fs.readFileSync(CORE, 'utf8'))(win);
const P = win.PCB;
const demo = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'static', 'tools', 'pctcombo', 'demo_data.json'), 'utf8'));

let pass = 0, fail = 0;
function ok(cond, msg) { if (cond) { pass++; return; } fail++; console.log('  ✗ ' + msg); }
const close = (a, b, tol) => Math.abs(a - b) <= (tol == null ? 0.01 : tol);

/* ---- 1. 长表解析 ---- */
const A = P.parseLong(demo.t1);
ok(A.groups.join(',') === 'N,T', '数据一两个分组 N/T，实际 ' + A.groups.join(','));
ok(A.segs.length === 9, '数据一 9 个细胞类型');
ok(A.map.N.T === 9745, 'N 的 T 细胞 9745');
ok(A.skipped === 0, '数据一无跳过行');
const B = P.parseLong(demo.t3);
ok(B.groups.join(',') === 'p1,p2,p3,p4,p5', '数据三 5 个样本');
ok(B.skipped === 0, '数据三无跳过行');

/* ---- 2. 合计表 ---- */
const T = P.parseTotals(demo.t2);
ok(T && T.T === 17420 && T.Glia === 439, '合计表：T=17420、Glia=439');

/* ---- 3. 组装：段序按合计降序 ---- */
const d = P.build(demo.t1, demo.t3, demo.t2);
ok(d.segs[0] === 'T' && d.segs[8] === 'Glia', '段序 T（17420）贴底、Glia（439）最上');
ok(d.nSegs === 9, '9 个段');
ok(d.segs.join(',') === 'T,Epithelial,MSC,PlasmaB,Myeloid,B,Mast,Endo,Glia', '整体段序与合计降序一致');
ok(close(d.grandA, 54103), '左panel 合计 54103（N 29481 + T 24622）');
ok(close(d.grandB, 54103), '右panel 合计也是 54103（五个样本加起来）');
ok(d.panels[0].names.join(',') === 'N,T' && d.panels[1].names.length === 5, '两个面板的分组数 2 / 5');

/* 两个面板用的是同一套段序（关键：能对着读） */
ok(d.panels[0].matrix[0].length === d.panels[1].matrix[0].length, '两panel 段数一致');
ok(d.segTotals[0] === 17420, 'segTotals[0] 取合计表的 T=17420');

/* ---- 4. 出图 ---- */
const svg = P.render(d, P.DEFAULT_STYLE);
const g = d.geo;
ok(g.barW > 0 && g.barW <= 92, '柱宽封顶 92（实际 ' + g.barW.toFixed(1) + '）');
const rects = Array.from(svg.matchAll(/<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" fill="(#[0-9A-F]{6})"/g))
  .filter((m) => +m[3] < 200);
const positive = (pm) => pm.names.reduce((a, _, gi) => a + pm.matrix[gi].filter((v) => v > 0).length, 0);
const nExpect = positive(d.panels[0]) + positive(d.panels[1]);
ok(rects.length === nExpect, '每个正值一格：' + nExpect + ' 块，实际 ' + rects.length);

/* 每根柱堆到 100%：同一 x 上的段高之和 = 绘图区高 */
const cx0 = +rects[0][1];
const col = rects.filter((m) => Math.abs(+m[1] - cx0) < 0.6);
const hSum = col.reduce((a, m) => a + +m[4], 0);
ok(Math.abs(hSum - g.ph) < 2, '第一根柱段高之和 = 绘图区高（' + hSum.toFixed(1) + ' vs ' + g.ph.toFixed(1) + '）');

/* 面板标题各一次、柱顶合计写了 7 个（2 + 5） */
ok((svg.match(/>Samples</g) || []).length === 1 && (svg.match(/>Tissues</g) || []).length === 1, '两个面板标题各画一次');
const totals = Array.from(svg.matchAll(/font-size="9" fill="#8B94A5" text-anchor="middle">(\d+)</g)).map((m) => +m[1]);
ok(totals.length === 7 && totals.indexOf(29481) >= 0 && totals.indexOf(7862) >= 0,
  '柱顶 7 个合计数（29481…7862），实际 ' + totals.length);

/* ---- 5. 参数 ---- */
ok(P.render(d, { showTotal: false }).match(/#8B94A5/g) === null, '关掉柱顶合计后没有灰字');
ok(P.render(d, { showSegLabel: false }).indexOf('>33%<') < 0, '关掉段内标签后不再写 33% 这类段内数字');
ok(P.render(d, { segLabelMode: 'value' }).indexOf('>33%<') < 0, '切成原始计数后不写百分比');
ok(P.render(d, { legendPos: 'right' }) !== svg, '图例可挪到右侧');
ok(P.render(d, { legendPos: 'none' }).indexOf('>Epithelial</text>') < 0, '关图例后不写段名');
ok(P.render(d, { titleA: '左', titleB: '右' }).indexOf('>左</text>') > 0, '面板标题可改');
ok(/width="1000" height="600"/.test(P.render(d, { width: 1000, height: 600 })), '宽高透传');

/* ---- 6. 缺合计表也能画（段序退回汇总） ---- */
const d2 = P.build(demo.t1, demo.t3, null);
ok(d2.hasTotals === false && d2.nSegs === 9, '不给数据二也能画，hasTotals=false');
ok(d2.segs[0] === 'T' || d2.segs[0] === 'Epithelial', '没有合计表时仍按汇总排序');

/* ---- 7. 脏数据与报错 ---- */
const dirty = P.parseLong([['g', 's', 'v'], ['a', 'x', 1], ['a', 'x', 2], ['', 'y', 3], ['b', 'z', -1], ['c', 'w', '']]);
ok(dirty.groups.length === 1 && dirty.skipped === 3, '空分组 / 负值 / 空值各跳过 1 行');
ok(dirty.map.a.x === 3, '同一「分组+段」出现两次会相加（1+2）');
let m1 = '';
try { P.parseLong([]); } catch (e) { m1 = e.message; }
ok(/数据不足/.test(m1), '空表报错');
let m2 = '';
try { P.parseLong([['g', 's'], ['a', 'b']]); } catch (e) { m2 = e.message; }
ok(/没认出数值列/.test(m2), '没有数值列时报错');

/* ---- 8. CSV ---- */
const csv = P.toCsv(d).split('\n');
ok(csv[0] === 'panel,group,celltype,value,pct_in_group,group_total', 'CSV 表头');
ok(csv.length === 1 + 9 * 7, '1 + (2+5) 根 × 9 段 = 64 行，实际 ' + csv.length);
ok(/^A,N,T,9745,33\.\d\d,29481$/.test(csv[1]), 'N/T 细胞：9745，占 33%，柱合计 29481');

console.log('pctcombo core check: ' + pass + ' 项通过' + (fail ? '，' + fail + ' 项失败' : ''));
if (fail) process.exit(1);
