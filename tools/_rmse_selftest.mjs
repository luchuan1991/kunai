/* RMSE 置换法内核自测：数值合理性 + 耗时
 * 用法：node tools/_rmse_selftest.mjs
 */
import fs from 'node:fs';
import { createRequire } from 'node:module';
const require = createRequire(import.meta.url);
require('../webapp/static/tools/rmseperm/rmseperm_core.js');
const R = globalThis.RMSEP;

const demo = JSON.parse(fs.readFileSync(new URL('../webapp/static/tools/rmseperm/demo_data.json', import.meta.url), 'utf8'));

function run(rows, groups, model, K, trees) {
  const tab = R.parseTable(rows);
  const grp = R.parseGroups(groups, tab.names);
  const sp = R.splitIdx(tab.y, 0.3, 20261124, tab.yKind);
  const S = { model, trees, trainIdx: sp.train, testIdx: sp.test, seed: 20261124, n: tab.n };
  const t0 = performance.now();
  const baseModel = R.makeModel(tab, S, null);
  const base = R.rmseOf(baseModel.predict, tab.y, S.testIdx);
  const tFit = performance.now() - t0;
  const t1 = performance.now();
  const res = [];
  for (let j = 0; j < tab.p; j++) {
    const dist = R.permVar(tab, S, j, K, 20261124 + j * 7919);
    const st = R.summarize(dist, base);
    res.push({ name: tab.names[j], ...st });
  }
  const tPerm = performance.now() - t1;
  return { tab, grp, base, tFit, tPerm, res };
}

function show(title, r) {
  console.log('\n=== ' + title + ' ===');
  console.log('n=' + r.tab.n + ' p=' + r.tab.p + ' yKind=' + r.tab.yKind
    + '  基线RMSE=' + r.base.toFixed(4)
    + '  单次训练=' + r.tFit.toFixed(1) + 'ms  全部置换=' + r.tPerm.toFixed(0) + 'ms');
  r.res.slice().sort((a, b) => b.delta - a.delta).forEach((x) => {
    console.log('  ' + x.name.padEnd(6)
      + ' Δ=' + x.delta.toFixed(4).padStart(9)
      + '  [' + x.q025.toFixed(3) + ', ' + x.q975.toFixed(3) + ']'
      + '  p=' + x.p.toFixed(4) + ' ' + R.starOf(x.p));
  });
  const svg = R.fig({
    vars: r.res.map((x) => ({ name: x.name, group: r.grp.map[x.name] || '未分组', stat: x })),
    base: r.base, mode: 'delta', groups: r.grp.groups, groupColor: {},
    n: r.tab.n, nTrain: r.tab.n - Math.round(r.tab.n * 0.3), nTest: Math.round(r.tab.n * 0.3),
    modelLabel: '模型', K: 50, reduced: false,
  }, {});
  console.log('  SVG ' + svg.length + ' 字节, 含 <svg>: ' + /^<svg/.test(svg));
  return svg;
}

// 1) 合成临床数据：age/scr/alb 应有信号
const a = run(demo.rows, demo.groups, 'rf', 50, 60);
show('随机森林 · 合成临床数据（age/scr/alb 有信号）', a);

// 2) 逻辑回归需要二分类结局：用 scr 中位数切一刀造一个二分类结局
const rowsBin = demo.rows.map((r, i) => (i === 0 ? r.slice() : [r[0] > 4.2 ? 1 : 0, ...r.slice(1)]));
rowsBin[0] = ['egfr_drop_bin', ...demo.rows[0].slice(1)];
const c = run(rowsBin, demo.groups, 'logit', 30, 1);
show('逻辑回归 · 二分类结局', c);

// 3) 用户给的 3 变量纯噪声数据：不应出现显著
const ex = JSON.parse(fs.readFileSync(new URL('../data/_scratch/_rmse_excel.json', import.meta.url), 'utf8'));
const d = run(ex.rows, ex.groups, 'rf', 50, 60);
show('随机森林 · 用户 Excel（纯随机，预期全 ns）', d);

// 4) 分类自变量：确认 sex 被识别成分类列
const t = R.parseTable(demo.rows);
console.log('\n分类列识别：', t.cat.map((x, i) => t.names[i] + '=' + (x ? 'cat(' + t.levels[i].join('/') + ')' : 'num')).join(', '));
console.log('缺失填补：', t.imputed.length, '列；异常提示：', t.catBad);
