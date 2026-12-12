/* 证候测量页 DOM 冒烟：在 jsdom 里真实上传、真跑接口、逐项检查渲染。
 *
 * 为什么必须真跑
 * --------------
 * 这一页的价值全在"接口返回的东西能不能被人看懂"，而不是"接口有没有 200"。
 * 所以这里不走桩：造一份判读矩阵 → 真上传 → 真调 latent / correct / invariance →
 * 检查页面上是否出现「一致率、潜类别、校正前后、三层 BIC」这些**能被读懂**的东西。
 *
 * 运行：
 *   node webapp/tests/syd_smoke.js http://127.0.0.1:8000
 */
const { loadPage, waitFor } = require('./_page');

const BASE = process.argv[2] || 'http://127.0.0.1:8000';
const text = (el) => (el && el.textContent || '').replace(/\s+/g, ' ').trim();

/* 造一份可复现的判读矩阵：3 位医师、中心两水平、一列连续指标。
 * 用 LCG 而不是 Math.random，保证每次跑出来的数据一样，断言才有意义。 */
function makeCsv(n) {
  let s = 20261129;
  const rnd = () => { s = (s * 1103515245 + 12345) % 2147483648; return s / 2147483648; };
  const norm = () => {
    const u = Math.max(rnd(), 1e-9); const v = rnd();
    return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
  };
  const se = [0.88, 0.75, 0.92], sp = [0.82, 0.90, 0.70];
  const rows = ['pid,医师A,医师B,医师C,中心,shannon'];
  for (let i = 0; i < n; i++) {
    const truth = rnd() < 0.4 ? 1 : 0;
    const vals = se.map((a, k) => {
      const p = truth ? a : 1 - sp[k];
      return rnd() < p ? '有证' : '无证';
    });
    const sh = (truth ? 3.2 + norm() * 0.8 : 2.4 + norm() * 0.8).toFixed(3);
    const center = i % 2 === 0 ? '中心甲' : '中心乙';
    rows.push(['P' + String(i).padStart(3, '0')].concat(vals, [center, sh]).join(','));
  }
  return rows.join('\n') + '\n';
}

(async () => {
  const results = [];
  const check = (name, ok, detail) => results.push({ name, ok, detail: detail || '' });

  // ---- 0. 先真上传一份判读矩阵 ----
  const fd = new FormData();
  fd.append('file', new Blob([makeCsv(120)], { type: 'text/csv' }), 'syd_smoke.csv');
  const upRes = await fetch(BASE + '/api/workbench/upload', { method: 'POST', body: fd });
  const up = await upRes.json();
  check('上传判读矩阵', upRes.ok && !!up.file_id, up.detail || up.file_id || '');
  if (!up.file_id) {
    console.log('FAIL 无法上传，后续断言跳过');
    process.exit(1);
  }
  const fid = up.file_id;

  // 正式入口已从「中医药工作台的第五个页签」提为独立工具页 #/syndrome
  // （工作台工具面板「中医药 · 专科」第一张卡就是它）。页签那条路由仍可用，
  // 但不再作为入口——所以这里测直开。
  const { doc, errors, sleep, win } = await loadPage(BASE, '#/syndrome');
  await waitFor(doc, '.syd-lead', sleep);

  // ---- 1. 独立入口 ----
  const crumb = text(doc.querySelector('#crumb'));
  check('面包屑挂在科研工作台下（不再是中医药工作台）',
    crumb.includes('科研工作台') && !crumb.includes('中医药'), crumb.slice(0, 40));
  check('页面标题为证候测量', text(doc.querySelector('#title')) === '证候测量',
    text(doc.querySelector('#title')));

  // ---- 2. 未上传时的说明与上传卡 ----
  await waitFor(doc, '.syd-lead', sleep);
  const lead = text(doc.querySelector('.syd-lead'));
  check('说明卡渲染', !!lead);
  check('说明讲清三步（一致性→潜类别→校正）',
    lead.includes('一致') && lead.includes('潜类别') && lead.includes('校正'), lead.slice(0, 60));
  check('提示组学误判风险', lead.includes('组学'));
  check('未上传时有上传入口', !!doc.querySelector('#syd-file'));

  // ---- 3. 注入已上传文件，渲染配置区 ----
  await win.eval(`(async () => {
    SydState.fileId = ${JSON.stringify(fid)};
    SydState.dataName = 'syd_smoke.csv';
    const r = await fetch('/api/workbench/columns?file_id=' + ${JSON.stringify(fid)});
    const d = await r.json();
    SydState.cols = d.columns || [];
    SydState.rows = d.rows || 0;
    Pages.syndromeMeasure(document.getElementById('syd-host'));
    return true;
  })()`);
  await sleep(200);

  const raterBoxes = [...doc.querySelectorAll('#syd-host [data-rater]')];
  check('判读者候选已按列生成', raterBoxes.length >= 3, String(raterBoxes.length));
  check('候选中包含三位医师',
    ['医师A', '医师B', '医师C'].every((n) => raterBoxes.some((b) => b.dataset.rater === n)));
  check('提示「≥3 列才能估 Se/Sp」',
    text(doc.querySelector('#syd-host')).includes('≥3 列'));
  check('有类别数选择', !!doc.querySelector('#syd-ncls'));
  check('有开始测量按钮', !!doc.querySelector('#syd-run'));

  // ---- 4. 勾三位医师并真跑 ----
  await win.eval(`(async () => {
    SydState.raters = ['医师A','医师B','医师C'];
    SydState.positive = '';
    Pages.syndromeMeasure(document.getElementById('syd-host'));
    await sydRun();
    return true;
  })()`);
  await sleep(400);

  const metrics = [...doc.querySelectorAll('.syd-m')].map(text);
  check('一致率卡片出现', metrics.some((m) => m.includes('一致率')), metrics.slice(0, 3).join(' | '));
  check('四个一致性指标齐全',
    ['Fleiss κ', 'Gwet AC1', 'PABAK', 'Krippendorff'].every((k) => metrics.some((m) => m.includes(k))),
    metrics.join(' | '));
  const resText = text(doc.querySelector('#syd-host'));
  check('给出一致性判读（不只是数字）',
    resText.includes('一致率') && (resText.includes('中等') || resText.includes('可')), '');
  check('潜类别结果出现', resText.includes('潜类别模型'));
  check('类别名标为统计类（不冒充证型）', resText.includes('统计类'));
  check('未指定阳性类时不报 Se/Sp',
    resText.includes('未指定阳性类') || resText.includes('只算一致性'));

  const latentRows = doc.querySelectorAll('.syd-tbl tbody tr');
  check('判读者表现表有 3 行', latentRows.length >= 3, String(latentRows.length));

  // ---- 5. 指定阳性类 → 应出现敏感度/特异度 ----
  const posChip = [...doc.querySelectorAll('#syd-host [data-pos]')]
    .find((b) => b.dataset.pos === '有证');
  check('阳性类候选可点', !!posChip);
  if (posChip) { posChip.click(); await sleep(800); }
  const seCells = [...doc.querySelectorAll('.syd-tbl tbody tr td:nth-child(2)')].map(text);
  check('指定阳性类后出现敏感度数值',
    seCells.some((v) => /^0\.\d+$/.test(v)), seCells.join(','));
  check('真阳性率被估出来', text(doc.querySelector('#syd-host')).includes('真阳性率'),
    '');

  // ---- 6. 方法学描述与分组策略 ----
  const decl = text(doc.querySelector('.syd-decl'));
  check('生成方法学描述', decl.includes('潜类别') && decl.includes('一致率'), decl.slice(0, 50));
  check('描述含条件独立假设', decl.includes('条件独立'));
  check('列出三种分组策略',
    resText.includes('硬标签') && resText.includes('高置信') && resText.includes('插补'));

  // ---- 7. 错分校正 ----
  await win.eval(`(async () => {
    document.getElementById('syd-y').value = 'shannon';
    document.getElementById('syd-g').value = '医师A';
    document.getElementById('syd-se').value = '0.88';
    document.getElementById('syd-sp').value = '0.82';
    await sydRunCorrect();
    return true;
  })()`);
  await sleep(400);
  const eq = [...doc.querySelectorAll('.syd-eq b')].map(text).filter(Boolean);
  check('校正给出「观测 → 校正后」两个数', eq.length >= 2, eq.join(' → '));
  const corrText = text(doc.querySelector('#syd-host'));
  check('说明衰减系数', corrText.includes('λ') || corrText.includes('衰减'));
  check('给出样本量代价', corrText.includes('样本量') && corrText.includes('倍'), '');
  check('给出敏感性分析网格', corrText.includes('敏感性分析'));

  // ---- 8. 跨中心不变性 ----
  await win.eval(`(async () => {
    document.getElementById('syd-grp').value = '中心';
    await sydRunInvar();
    return true;
  })()`);
  await sleep(1200);
  const invText = text(doc.querySelector('#syd-host'));
  check('不变性三级表出现',
    invText.includes('configural') && invText.includes('metric') && invText.includes('scalar'));
  check('不变性给出判读', !!doc.querySelector('.syd-verdict'));
  check('说明按哪一级报告', invText.includes('按 ') && invText.includes('报告'));

  // ---- 9. 无 JS 运行时错误 ----
  const hard = errors.filter((e) => !/scrollTo|Not implemented|Could not load/.test(e));
  check('无 JS 运行时错误', hard.length === 0, hard.slice(0, 2).join(' | '));

  // ---- 汇总 ----
  const pass = results.filter((r) => r.ok).length;
  results.forEach((r) => console.log((r.ok ? 'PASS  ' : 'FAIL  ') + r.name
    + (r.detail ? '  · ' + r.detail : '')));
  console.log('\n' + pass + '/' + results.length + ' 通过');
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(pass === results.length ? 0 : 1);
})();
