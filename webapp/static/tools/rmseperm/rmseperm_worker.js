/* RMSE 置换法：置换任务的分片执行器
 *
 * 为什么要 Worker
 * --------------
 * 100 次置换 × 8 个变量 = 800 次「重训 + 预测」。主线程跑会把页面冻住，
 * 用户以为卡死了就会连点按钮。按变量拆给几个 Worker，既快又不挡界面。
 *
 * 协议
 * ----
 * 主线程 postMessage({tab, S, vars, K, seed})，本线程回 {type:'done', j, dist:[...]}
 * 每个变量一组，互不依赖，所以谁先跑完谁先回，不要求顺序。
 */
importScripts('/static/tools/rmseperm/rmseperm_core.js?v=20261124a');

self.onmessage = function (e) {
  const d = e.data || {};
  if (d.type === 'ping') { self.postMessage({ type: 'pong' }); return; }
  try {
    const tab = d.tab;
    const S = d.S;
    const vars = d.vars || [];
    vars.forEach(function (j) {
      const dist = RMSEP.permVar(tab, S, j, d.K, d.seed + j * 7919);
      /* 传回普通数组：Float64Array 虽然在结构化克隆里能过，但主线程后面要
       * 排序、求分位，用普通数组少一层类型转换的心智负担 */
      self.postMessage({ type: 'done', j: j, dist: Array.prototype.slice.call(dist) });
    });
    self.postMessage({ type: 'idle' });
  } catch (err) {
    self.postMessage({ type: 'error', message: (err && err.message) || String(err) });
  }
};
