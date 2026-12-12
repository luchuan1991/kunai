/* 基因差异表达散点图内核离线自检（不起服务）
 * 运行：node webapp/tests/degrank_core_check.js
 */
'use strict';
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const corePath = path.join(ROOT, 'static/tools/degrank/degrank_core.js');
const demoPath = path.join(ROOT, 'static/tools/degrank/demo_data.json');

const win = {};
new Function('window', fs.readFileSync(corePath, 'utf8'))(win);
const DEG = win.DEG || {};

const out = [];
const check = (n, ok, d) => {
  out.push(ok);
  console.log((ok ? '  ok   ' : '  FAIL ') + n + (d ? '  → ' + d : ''));
};

check('内核导出 DEG', !!DEG.parseRows && !!DEG.render && !!DEG.toCsv);

const rows = JSON.parse(fs.readFileSync(demoPath, 'utf8')).rows;
const data = DEG.parseRows(rows);
check('解析到 2538 个基因', data.items.length === 2538, data.items.length + ' 个');
check('无跳过行', data.skipped === 0, data.skipped + ' 行');
check('log2FC 范围约 -7.93~7.68',
  Math.abs(data.lfcMin + 7.929349072) < 1e-6 && Math.abs(data.lfcMax - 7.67619036) < 1e-6,
  data.lfcMin.toFixed(4) + ' ~ ' + data.lfcMax.toFixed(4));
check('p 值范围约 4.4e-29~0.93',
  Math.abs(data.pMin - 4.43424e-29) / 4.43424e-29 < 1e-3 && Math.abs(data.pMax - 0.929303576) < 1e-6,
  data.pMin + ' ~ ' + data.pMax);

/* 降序检验 */
let desc = true;
for (let i = 1; i < data.items.length; i++) {
  if (data.items[i].lfc > data.items[i - 1].lfc + 1e-12) { desc = false; break; }
}
check('已按 log2FC 降序排', desc);
check('首位是最大值', Math.abs(data.items[0].lfc - data.lfcMax) < 1e-9);

const svg = DEG.render(data, DEG.DEFAULT_STYLE, { threshold: 1, topN: 5 });
const circles = (svg.match(/<circle /g) || []).length;
check('圆点 = 2538 数据点 + 3 大小图例', circles === 2541, circles + ' 个');
check('±阈值两条虚线', (svg.match(/stroke-dasharray="4 3"/g) || []).length === 3,
  (svg.match(/stroke-dasharray="4 3"/g) || []).length + ' 条（含中线）');
check('中点竖虚线存在', /x1="[\d.]+" y1="[\d.]+" x2="[\d.]+" y2="[\d.]+" stroke="#333333" stroke-width="1" stroke-dasharray="4 3"/.test(svg));
check('色标 24 段 rect', (svg.match(/<rect /g) || []).length >= 24);
check('Y 轴标题 value', svg.includes('>value<'));
check('点大小图例标题', svg.includes('Log2FoldChange'));
check('色标端点标注 1 与 0', svg.includes('>1<') && svg.includes('>0<'));

/* TopN 标注：应含 |log2FC| 最大的那几个基因名（ICL1 -7.93 / MATA2 7.68） */
const geneTexts = ['ICL1', 'MATA2', 'CIT3'];
check('TopN 标注含极端基因', geneTexts.some((g) => svg.includes('>' + g + '<')),
  geneTexts.filter((g) => svg.includes('>' + g + '<')).join(',') || '均未出现');

/* topN=0 时不标 */
const svg0 = DEG.render(data, DEG.DEFAULT_STYLE, { threshold: 1, topN: 0 });
check('topN=0 不标基因名', !svg0.includes('>GCR1<'));

const csv = DEG.toCsv(data);
check('CSV 行数 = 表头 + 2538', csv.split('\n').length === 2539, csv.split('\n').length + ' 行');

const passed = out.filter(Boolean).length;
console.log(`\n${passed}/${out.length} 通过`);
process.exit(passed === out.length ? 0 : 1);
