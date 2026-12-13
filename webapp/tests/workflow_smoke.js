/* 论文工作流视图的通用检查：机器学习 / 深度学习两条线。
 * 运行：JSDOM_PATH=... node webapp/tests/workflow_smoke.js http://127.0.0.1:8000 [ml|dl]
 */
const { loadPage, waitFor } = require('./_page');

const BASE = process.argv[2] || 'http://127.0.0.1:8000';
const KEY = process.argv[3] || 'ml';
const text = (el) => (el && el.textContent || '').replace(/\s+/g, ' ').trim();

const CASES = {
  ml: {
    stages: ['队列与数据划分', '特征筛选（只在训练集）', '建模与调参', '验证与评价',
      '可解释与稳健性', '报告与归档', '联邦与多中心外推'],
    // 最后一条命令在目录里的显示名是中文（g5_fed 的 name），不是 id
    cmds: ['split', 'features', 'uni_roc', 'train', 'grid', 'evaluate', 'compare',
      'explain', 'fusion', '联邦学习（单机多进程）'],
    checks: 6,
    scopes: false,
  },
  dl: {
    stages: ['数据准备与划分', '预处理与增强', '模型与即插即用模块', '训练策略',
      '推理与后处理', '评价（分类 / 分割）', '可解释与错误分析', '消融、外部验证与报告'],
    cmds: ['seg_prepare', 'pnp', 'enhance', 'catalog', 'zoo', 'train', 'seg_train',
      'predict', 'seg_predict', 'seg_metrics', 'gradcam', 'features'],
    checks: 7,
    scopes: true,
  },
  radiomics: {
    stages: ['图像采集与格式统一', '分割与 ROI 定义', '预处理与离散化', '特征提取',
      '特征稳定性与筛选', '特征表与临床合并', '建模与验证', '报告与合规'],
    cmds: ['io', 'roi', 'preprocess', 'extract', 'select', 'table', 'model', 'report',
      'pipeline', 'parity'],
    checks: 7,
    scopes: false,
    appendix: 2,
  },
  causal: {
    stages: ['因果问题与 DAG', '混杂控制（IPTW / 标准化）', '准实验：DiD 与工具变量',
      '中介分析', '未测混杂的敏感性分析', 'MR：工具变量准备', 'MR：主分析与多效性',
      'MR：多变量与个体层面'],
    cmds: ['iptw', 'did', 'iv', 'mediation', 'evalue', 'mr_harmonize', 'mr',
      'mr_methods', 'mr_egger', 'mr_wm', 'mr_mvmr', 'mr_onesample'],
    checks: 8,
    scopes: true,
  },
  omics: {
    stages: ['数据准备与质控', '差异表达', '功能富集', '共表达模块', '免疫与微环境打分',
      '预后签名', '外部验证与报告'],
    cmds: ['deg', 'enrich', 'gsea', 'wgcna', 'ssgsea', 'signature'],
    checks: 7,
    scopes: false,
  },
  llm: {
    stages: ['语料与索引', '检索与作答', '核对与出网闸门', '披露与归档'],
    cmds: ['rag', 'ask', 'guard'],
    checks: 7,
    scopes: false,
  },
  uncertainty: {
    stages: ['校准评估与修正', '保形预测（覆盖保证）', '选择性预测与报告'],
    cmds: ['ece', 'temperature', 'conformal', 'risk_coverage'],
    checks: 6,
    scopes: false,
  },
  longitudinal: {
    stages: ['数据结构与描述', '混合模型（个体轨迹）', '总体平均模型（GEE）', '轨迹亚组',
      '中断时间序列（干预评估）', '报告与敏感性分析'],
    cmds: ['lmm', 'gee', 'trajectory', 'its'],
    checks: 6,
    scopes: true,
  },
  dynamic: {
    stages: ['面板构造与时间零点', '时间外推验证', '结局定义稳健性', '纵向指标与生存联合建模',
      '报告与临床落地'],
    cmds: ['panel', 'eval', 'multi', 'joint'],
    checks: 7,
    scopes: false,
  },
  spectra: {
    stages: ['采集与原始谱检查', '预处理', '建模（PLSR）', '色度与验证'],
    cmds: ['pretreat', 'plsr', 'color'],
    checks: 6,
    scopes: false,
  },
  drug: {
    stages: ['配伍与成分核查', '网络药理与富集', '计算验证（QSAR）', '报告与实验设计'],
    cmds: ['compat', 'fingerprint', 'network', 'qsar'],
    checks: 6,
    scopes: false,
  },
  tcm: {
    stages: ['采集与质量控制', '四诊特征提取', '证候量化与判定', '信度：医师间一致性',
      '效度：与临床终点关联', '体质分型', '报告与可复现'],
    cmds: ['tongue', 'pulse', 'syndrome', 'constitution'],
    checks: 8,
    scopes: false,
  },
};

const spec = CASES[KEY];
if (!spec) {
  console.error('未知线：' + KEY + '，可选 ' + Object.keys(CASES).join(' / '));
  process.exit(2);
}

(async () => {
  const { win, doc, errors, sleep } = await loadPage(BASE, '');
  await waitFor(doc, '.sidebar .nav-item', sleep);   // 等 boot 完成
  win.location.hash = '#/line/' + KEY;
  await waitFor(doc, '#line-view-tabs', sleep);      // 等目标线渲染出工作流视图
  await sleep(400);

  const results = [];
  const check = (n, ok, d) => results.push({ n, ok, d });

  const tabs = [...doc.querySelectorAll('#line-view-tabs .tab')].map(text);
  check('有「工作流 / 全部命令」两个视图', tabs.length === 2, tabs.join(' | '));

  const stages = [...doc.querySelectorAll('.wf-stage')];
  check(`阶段卡 ${spec.stages.length} 个`, stages.length === spec.stages.length,
    `实际 ${stages.length}`);

  const names = stages.map((s) => text(s.querySelector('.wf-h')));
  check('阶段名与顺序正确', names.join(' / ') === spec.stages.join(' / '), names.join(' / '));

  const traps = stages.filter((s) => s.querySelector('.wf-trap'));
  check('每个阶段都有「常被挑错」', traps.length === stages.length,
    `${traps.length}/${stages.length}`);

  const outs = stages.filter((s) => s.querySelector('.wf-tag.out'));
  check('每个阶段都列了产出', outs.length === stages.length, `${outs.length}/${stages.length}`);

  const shown = [...new Set([...doc.querySelectorAll('.wf-cmd b.mono')].map(text))];
  const missing = spec.cmds.filter((n) => !shown.includes(n));
  check(`挂上 ${spec.cmds.length} 条命令且不缺项`,
    shown.length === spec.cmds.length && missing.length === 0,
    missing.length ? '缺 ' + missing.join(',') : `${shown.length} 条`);

  const scopes = [...doc.querySelectorAll('.wf-scope')].map(text);
  if (spec.scopes) {
    check('标注了适用范围', scopes.length === stages.length,
      `${scopes.length} 个标签，${[...new Set(scopes)].join(' | ')}`);
  } else {
    check('未误加适用范围标签', scopes.length === 0, `${scopes.length} 个`);
  }

  if (spec.appendix) {
    const ap = doc.querySelectorAll('.wf-cmds')
      && [...doc.querySelectorAll('.card')].some((c) => /附：工具性命令/.test(text(c)));
    check(`附录 ${spec.appendix} 项`, !!ap, '');
  }

  const cl = doc.querySelectorAll('.wf-check ol li');
  check(`自查清单 ${spec.checks} 条`, cl.length === spec.checks, `实际 ${cl.length}`);

  const tableTab = [...doc.querySelectorAll('#line-view-tabs .tab')].find((b) => text(b).includes('全部命令'));
  if (tableTab) {
    tableTab.click();
    await sleep(400);
    const rows = [...doc.querySelectorAll('#cap-body tr')].filter((tr) => !tr.classList.contains('grp'));
    check('切到命令表仍完整', rows.length >= spec.cmds.length && rows.length > 0,
      `${rows.length} 行`);
  } else {
    check('切到命令表', false, '找不到 tab');
  }

  console.log(`\n【${KEY}】`);
  for (const r of results) console.log(`  ${r.ok ? '✓' : '✗'} ${r.n}${r.d ? '  — ' + r.d : ''}`);
  console.log('JS 错误：', errors.length ? errors.join(' | ') : '无');
  const bad = results.filter((r) => !r.ok).length;
  console.log(`${results.length - bad}/${results.length} 通过`);
  process.exit(bad || errors.length ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(2); });
