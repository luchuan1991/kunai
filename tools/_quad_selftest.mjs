/* 关联九象限图：内核自测
 * 重点校验象限判定（边界是「大于阈值才算」，等于阈值留在中间）、
 * 九块配色归属、标签避让不越界、以及用户这批数据的逐点归属。
 */
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';

const root = path.resolve(import.meta.dirname, '..');
const require = createRequire(import.meta.url);
require(path.join(root, 'webapp/static/tools/quadnine/quadnine_core.js'));
const Q = globalThis.QUAD;

let pass = 0, fail = 0;
function check(name, ok, extra) {
  if (ok) { pass++; console.log('  ok   ' + name + (extra ? '  [' + extra + ']' : '')); }
  else { fail++; console.log('  FAIL ' + name + (extra ? '  [' + extra + ']' : '')); }
}

console.log('=== 1. 象限判定（阈值 1）');
const cases = [
  [-2, 2, 1, 'both'], [0, 2, 2, 'eso'], [2, 2, 3, 'both'],
  [-2, 0, 4, 'neu'], [0, 0, 5, 'none'], [2, 0, 6, 'neu'],
  [-2, -2, 7, 'both'], [0, -2, 8, 'eso'], [2, -2, 9, 'both'],
  /* 边界：正好等于阈值算「中间」 */
  [-1, 1, 5, 'none'], [1, -1, 5, 'none'], [-1.0001, 1.0001, 1, 'both'],
];
cases.forEach(([x, y, q, a]) => {
  const gq = Q.quadrantOf(x, y, 1), ga = Q.assocOf(x, y, 1);
  check('(' + x + ',' + y + ') → Q' + q + ' / ' + a, gq === q && ga === a, 'Q' + gq + ' ' + ga);
});

console.log('\n=== 2. 九宫格配色归属');
const demo = JSON.parse(fs.readFileSync(path.join(root, 'webapp/static/tools/quadnine/demo_data.json'), 'utf8'));
const data = Q.parse(demo.rows);
check('解析 58 个物质', data.n === 58, String(data.n));
check('无缺行', data.dropped === 0, String(data.dropped));
check('不是原始 p 值', data.allP === false);

const res = Q.analyze(data, { threshold: 1 });
const byQ = res.byQ.join('/');
check('象限分布 0/11/3/6/17/7/6/7/1', byQ === '0/11/3/6/17/7/6/7/1', byQ);
check('关联计数 both10 / neu13 / eso18 / none17',
  res.counts.both === 10 && res.counts.neu === 13 && res.counts.eso === 18 && res.counts.none === 17,
  JSON.stringify(res.counts));

const pick = (n) => res.points.find((p) => p.name === n);
check('BMP-9(-1.006,-3.082) → Q7 both', pick('BMP-9').q === 7 && pick('BMP-9').assoc === 'both');
check('TREM-1(-0.351,-1.993) → Q8 eso', pick('TREM-1').q === 8 && pick('TREM-1').assoc === 'eso');
check('LAP(TGFb1)(4.3,0.7) → Q6 neu', pick('LAP(TGFb1)').q === 6 && pick('LAP(TGFb1)').assoc === 'neu');
check('MMP-10(-5.72,-0.6) → Q4 neu', pick('MMP-10').q === 4 && pick('MMP-10').assoc === 'neu');

console.log('\n=== 3. 阈值可调');
const t2 = Q.analyze(data, { threshold: 2 });
check('阈值 2 时 both 变少', t2.counts.both < res.counts.both, 'both=' + t2.counts.both);
check('阈值 2 时 none 变多', t2.counts.none > res.counts.none, 'none=' + t2.counts.none);
check('阈值 0 时几乎没有 none', Q.analyze(data, { threshold: 0 }).counts.none === 0);

console.log('\n=== 4. 渲染');
const svg = Q.render(res, {});
const W = +svg.match(/width="(\d+)"/)[1], H = +svg.match(/height="(\d+)"/)[1];
check('画布 720x620', W === 720 && H === 620, W + 'x' + H);
check('9 个色块 + 边框', (svg.match(/<rect/g) || []).length >= 10, String((svg.match(/<rect/g) || []).length));
check('58 个点', (svg.match(/<circle/g) || []).length === 58, String((svg.match(/<circle/g) || []).length));
check('58 个标签', (svg.match(/<text[^>]*fill="#3a3a3a"/g) || []).length === 58,
  String((svg.match(/<text[^>]*fill="#3a3a3a"/g) || []).length));
check('零参考虚线 2 条', (svg.match(/stroke-dasharray="3 3"/g) || []).length === 2);
check('图例三行 NEU-specific / EOS-specific / NEU+EOS',
  svg.includes('NEU-specific') && svg.includes('EOS-specific') && svg.includes('NEU+EOS'));
check('用上了四种底色',
  ['#F5F7BA', '#F99A9A', '#BAE8F5', '#FFFFFF'].every((c) => svg.includes(c)));

/* 标签不越出面板：面板从 (74, 18) 起，宽 720-74-legendW */
const texts = [...svg.matchAll(/<text x="([\d.]+)" y="([\d.]+)" font-size="([\d.]+)"[^>]*fill="#3a3a3a"[^>]*>([^<]*)</g)]
  .map((m) => ({ x: +m[1], y: +m[2], fs: +m[3], t: m[4] }));
check('标签都在画布内', texts.every((t) => t.x > 74 && t.x < 560 && t.y > 18 && t.y < 590),
  'x ' + Math.min(...texts.map((t) => t.x)).toFixed(0) + '~' + Math.max(...texts.map((t) => t.x)).toFixed(0));

/* 关掉标签后不应再有标签文本 */
const noLab = Q.render(res, { showLabel: false });
check('关标签后没有 #3a3a3a 文本', !noLab.includes('fill="#3a3a3a"'));

/* 阈值超出数据范围时色块不越界 */
const wide = Q.render(res, { threshold: 9 });
check('阈值超大时色块不越界', !/x="-|width="-\d/.test(wide) && !wide.includes('NaN'));

console.log('\n=== 5. CSV');
const csv = Q.toCsv(res).trim().split('\n');
check('CSV 1 + 58 行', csv.length === 59, String(csv.length));
check('CSV 表头正确', csv[0] === 'name,NEU,EOS,quadrant,association', csv[0]);
check('CSV 含象限与关联列', /,7,both$/.test(csv.find((l) => l.startsWith('"BMP-9"'))), csv.find((l) => l.startsWith('"BMP-9"')));

console.log('\n=== 6. 容错');
const raw = [['name', 'A', 'B']].concat(Array.from({ length: 12 }, (_, i) => ['x' + i, 0.01 * i, 0.02 * i]));
check('全 0–1 时提示像原始 p', Q.parse(raw).allP === true);
let threw = '';
try { Q.parse([['name', 'A'], ['x', 1]]); } catch (e) { threw = e.message; }
check('缺列时拦下', /至少/.test(threw), threw);

console.log('\n通过 ' + pass + ' 项，失败 ' + fail + ' 项');
process.exit(fail ? 1 : 0);
