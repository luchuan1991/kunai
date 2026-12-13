const { loadPage, waitFor } = require('./_page');
(async () => {
  // 科研工具页已并入技能市场：分析工具在 #/market?sec=analysis
  const { doc, sleep } = await loadPage(process.argv[2], '#/market?sec=analysis');
  await waitFor(doc, '.tool-card', sleep, 240);
  await sleep(1500);
  const want = ['CFD 数值校核', '结合自由能解读'];
  const cards = [...doc.querySelectorAll('.tool-card, .tcard, [data-tool]')];
  want.forEach((w) => {
    const hit = [...doc.querySelectorAll('a,button')].find((el) => (el.textContent || '').includes(w));
    console.log(w, '->', hit ? (hit.getAttribute('href') || hit.getAttribute('data-href') || '(no href)') : 'NOT FOUND');
  });
  console.log('card count', cards.length);
})();
