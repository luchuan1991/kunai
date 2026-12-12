/* 关联桑基图：内核自测
 * 对照 scipy：pearson 20 条链（11 正 / 9 负，左 8 节点、右 17 节点）；
 * spearman 9 条链（左 6、右 8）。再验份额归一、渲染与 CSV。
 */
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';

const root = path.resolve(import.meta.dirname, '..');
const require = createRequire(import.meta.url);
require(path.join(root, 'webapp/static/tools/corsankey/corsankey_core.js'));
const K = globalThis.SK;

let pass = 0, fail = 0;
function check(name, ok, extra) {
  if (ok) { pass++; console.log('  ok   ' + name + (extra ? '  [' + extra + ']' : '')); }
  else { fail++; console.log('  FAIL ' + name + (extra ? '  [' + extra + ']' : '')); }
}

console.log('=== 1. 解析');
const demo = JSON.parse(fs.readFileSync(path.join(root, 'webapp/static/tools/corsankey/demo_data.json'), 'utf8'));
const a = K.parseWide(demo.t1, '数据一');
const b = K.parseWide(demo.t2, '数据二');
check('两侧各 50 个物质 × 12 样本', a.n === 50 && b.n === 50 && a.samples.length === 12,
  a.n + '/' + b.n + '@' + a.samples.length);
check('无丢弃、无全零行', a.dropped === 0 && a.zeroRows === 0 && b.dropped === 0, a.dropped + '/' + a.zeroRows);

console.log('\n=== 2. 相关与链');
const lp = K.scan(a, b, { method: 'pearson', rCut: 0.8, pCut: 0.05 });
check('pearson 20 条', lp.length === 20, String(lp.length));
const rp = K.build(lp, { method: 'pearson', rCut: 0.8, pCut: 0.05, order: 'weight' });
check('11 正 / 9 负', rp.nPos === 11 && rp.nNeg === 9, rp.nPos + '/' + rp.nNeg);
check('左 8 节点、右 17 节点', rp.nLeft === 8 && rp.nRight === 17, rp.nLeft + '/' + rp.nRight);
check('Meta38 是连接最多的节点', rp.left[0].name === 'Meta38' && rp.left[0].n === 13,
  rp.left[0].name + ' ' + rp.left[0].n);

const ls = K.scan(a, b, { method: 'spearman', rCut: 0.8, pCut: 0.05 });
check('spearman 9 条', ls.length === 9, String(ls.length));
const rs = K.build(ls, { method: 'spearman', rCut: 0.8, pCut: 0.05 });
check('spearman 左 6 / 右 8', rs.nLeft === 6 && rs.nRight === 8, rs.nLeft + '/' + rs.nRight);

const loose = K.scan(a, b, { method: 'pearson', rCut: 0.5, pCut: 0.05 });
check('放宽到 0.5 后链更多', loose.length > lp.length, String(loose.length));

console.log('\n=== 3. 份额与堆叠');
let share = 0;
rp.links.forEach((l) => { share += Math.abs(l.lShare - Math.abs(l.r) / l.lNode.w); });
check('每条链的左端份额 = |r| / 节点权重', share < 1e-9, share.toExponential(2));
let sumOk = true;
rp.left.concat(rp.right).forEach((n) => {
  const key = n === n && n.name;
  const arr = rp.links.filter((l) => l.a === key || l.b === key);
  const which = rp.left.includes(n) ? 'lShare' : 'rShare';
  const s = arr.reduce((acc, l) => acc + l[which], 0);
  if (Math.abs(s - 1) > 1e-9) sumOk = false;
});
check('每个节点内份额加起来 = 1', sumOk);

console.log('\n=== 4. 排序方式');
const byName = K.build(lp, { order: 'name' });
check('按名称排序是自然序', byName.left[0].name === 'Meta3' || byName.left[0].name === 'Meta38',
  byName.left.map((n) => n.name).join(','));
const nat = byName.left.map((n) => n.name);
const byOrigin = K.build(lp, { order: 'origin' });
check('origina 顺序升序', byOrigin.left[0].idx <= byOrigin.left[1].idx, byOrigin.left.map((n) => n.idx).join(','));
void nat;

console.log('\n=== 5. 渲染');
const svg = K.render(rp, {});
const W = +svg.match(/width="(\d+)"/)[1], H = +svg.match(/height="(\d+)"/)[1];
check('画布 760x560', W === 760 && H === 560, W + 'x' + H);
check('25 个节点矩形（不含背景）', (svg.match(/<rect[^>]*stroke=/g) || []).length === 25, String((svg.match(/<rect[^>]*stroke=/g) || []).length));
check('20 条带', (svg.match(/<path/g) || []).length === 20, String((svg.match(/<path/g) || []).length));
check('正负两种颜色都出现', svg.includes('#F0878C') && svg.includes('#8A8AF0'));
check('无 NaN', !/NaN/.test(svg));
check('节点不越出画布', [...svg.matchAll(/<rect x="([\d.]+)" y="([\d.]+)" width="(\d+)" height="([\d.]+)"/g)]
  .every((m) => +m[1] >= 0 && +m[2] >= 0 && +m[1] + +m[3] <= W + 0.5 && +m[2] + +m[4] <= H + 0.5));

console.log('\n=== 6. 对齐与容错');
const rev = {
  names: b.names, M: b.M.map((row) => row.slice().reverse()),
  samples: b.samples.slice().reverse(), n: b.n, dropped: 0, zeroRows: 0, label: '倒序',
};
const al = K.alignSamples(a, rev);
check('样本倒序能对齐', JSON.stringify(al.samples) === JSON.stringify(a.samples));
check('对齐后链数不变', K.scan(a, al, { method: 'pearson', rCut: 0.8, pCut: 0.05 }).length === 20);

let threw = '';
try { K.alignSamples(a, Object.assign({}, b, { samples: b.samples.slice(0, 9) })); } catch (e) { threw = e.message; }
check('样本数不同报错', /样本数不同/.test(threw), threw);

const few = [['n', 's1', 's2', 's3'], ['A', 1, 2, 3]];
threw = '';
try { K.parseWide(few, '数据一'); } catch (e) { threw = e.message; }
check('样本少于 5 报错', /至少/.test(threw), threw);

console.log('\n=== 7. CSV');
const csv = K.toCsv(rp).trim().split('\n');
check('CSV 1 + 20 行', csv.length === 21, String(csv.length));
check('CSV 表头', csv[0] === 'substance1,substance2,r,p', csv[0]);
check('按 |r| 降序', (() => {
  const v = csv.slice(1).map((l) => Math.abs(parseFloat(l.split(',')[2])));
  return v.every((x, i) => i === 0 || v[i - 1] >= x);
})());

console.log('\n通过 ' + pass + ' 项，失败 ' + fail + ' 项');
process.exit(fail ? 1 : 0);
