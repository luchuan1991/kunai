/* 每个模板只运行标明的示例分析。工具走已有本地接口，其余读取随包合成表。 */
'use strict';
const ResearchExamples = (() => {
  const mean = values => values.reduce((sum, n) => sum + n, 0) / values.length;
  const sum = (rows, col) => rows.reduce((total, row) => total + row[col], 0);
  const grouped = (rows, calc) => Array.from(new Set(rows.map(r => r[0])),
    key => [key, ...calc(rows.filter(r => r[0] === key))]);
  const tool = (name, body) => api('/api/tools/' + name + '/run', {
    method: 'POST', body: JSON.stringify(body),
  });
  const demo = name => api('/api/tools/' + name);
  const table = (columns, rows, summary) => ({ columns, rows, summary });

  // CSV 由 scripts/make_sample_data.py 固定生成，字段均为无引号的数字或短标签。
  async function clinical(predict) {
    const response = await fetch('/static/sample/demo_clinical.csv');
    if (!response.ok) throw new Error('无法读取随包临床表');
    const [header, ...lines] = (await response.text()).trim().split(/\r?\n/);
    const keys = header.split(',');
    const cases = lines.map(line => {
      const fields = line.split(',');
      return Object.fromEntries(keys.map((key, i) => [key, Number(fields[i])]));
    });
    if (!predict) {
      const rows = [0, 1].map(group => {
        const sample = cases.filter(r => r.treatment === group);
        return [group ? '干预组' : '对照组', mean(sample.map(r => r.event)), sample.length,
          mean(sample.map(r => r.age)), mean(sample.map(r => r.bmi))];
      });
      return table(['分组', '事件率', '例数', '平均年龄', '平均 BMI'], rows, '组间事件率差 ' + format(rows[1][1] - rows[0][1]));
    }
    const train = cases.filter((_, i) => i % 5 !== 0);
    const valid = cases.filter((_, i) => i % 5 === 0);
    const rows = [2, 4, 8].map(count => {
      const features = Array.from({length: count}, (_, i) => 'feature_' + (i + 1));
      const centers = [0, 1].map(label => {
        const group = train.filter(r => r.label === label);
        return features.map(key => mean(group.map(r => r[key])));
      });
      const scores = valid.map(row => {
        const distances = centers.map(center => features.reduce((d, key, j) => d + (row[key] - center[j]) ** 2, 0));
        return distances[0] - distances[1];
      });
      const byLabel = label => scores.filter((_, i) => valid[i].label === label);
      const controls = byLabel(0);
      const auc = mean(byLabel(1).map(x => mean(controls.map(y => x === y ? 0.5 : Number(x > y)))));
      return [count + ' 个特征', auc, mean(scores.map((s, i) => Number(Number(s > 0) === valid[i].label)))];
    });
    return table(['最近质心模型', '验证 AUC', '准确率'], rows, '训练 ' + train.length + ' 例，验证 ' + valid.length + ' 例');
  }

  const calculations = {
    virtual_cell: rows => table(['批次', '平均绝对误差', '均方根误差'], grouped(rows, group => {
      const error = group.map(([, y, predicted]) => predicted - y);
      return [mean(error.map(Math.abs)), Math.sqrt(mean(error.map(e => e * e)))];
    }), '匿名预测与观测的配对误差'),
    imaging_dx: rows => table(['扫描组', 'Dice', 'IoU', '召回率'], grouped(rows, group => {
      const tp = sum(group, 1), fp = sum(group, 2), fn = sum(group, 3);
      return [2 * tp / (2 * tp + fp + fn), tp / (tp + fp + fn), tp / (tp + fn)];
    }), '按扫描组汇总像素计数'),
    llm_clinic: rows => table(['版本', '正确率', '幻觉率', '转人工率'],
      rows.map(([name, n, ok, error, manual]) => [name, ok/n, error/n, manual/n]), '各项独立计分'),
    quasiexp: rows => {
      const groups = grouped(rows, group => {
        const before = sum(group, 1) / group.length, after = sum(group, 2) / group.length;
        return [after - before, before, after];
      });
      const change = name => groups.find(row => row[0] === name)[1];
      return table(['组别', '均值变化', '基线', '干预后'], groups, '双重差分 ' + format(change('干预') - change('对照')));
    },
    auto_research: rows => table(['流程', '复现率', '错误率', '平均分钟'],
      rows.map(([name, n, ok, errors, minutes]) => [name, ok/n, errors/n, minutes/n]), '按任务统计复现与耗时'),
    fea_bio: rows => table(['网格', '应力偏差 %', '应力 MPa', '位移 mm'],
      rows.map(([name, , stress, displacement]) =>
        [name, Math.abs(stress / rows.at(-1)[2] - 1) * 100, stress, displacement]), '以最细网格为参照'),
    ortho_fix: rows => table(['构型', '平均刚度 N/mm', '峰值应力 MPa'], grouped(rows, group =>
      [mean(group.map(r => r[1] / r[2])), Math.max(...group.map(r => r[3]))]), '按载荷与位移比计算刚度'),
    dental_bio: rows => table(['方案', '平均偏差 mm', '平均应力 MPa'], grouped(rows, group =>
      [mean(group.map(r => Math.hypot(r[1], r[2], r[3]))), sum(group, 4) / group.length]), '三轴偏差的欧氏距离'),
    tcmsp_pharm: rows => table(['成分代号', '靶点数', '通路数'], grouped(rows, group =>
      [1, 2].map(i => new Set(group.map(r => r[i])).size)), '匿名关系表去重计数'),
    tcm_perturb: rows => {
      const ref = rows[0].slice(1);
      return table(['匿名谱', '余弦相似度'], rows.slice(1).map(([name, ...values]) =>
        [name, values.reduce((s, x, i) => s + x * ref[i], 0) / (Math.hypot(...ref) * Math.hypot(...values))]),
      '六维匿名向量与参考谱的夹角余弦');
    },
  };

  const examples = {
    omics_cluster: ['三组学矩阵 · 180 例', 'SNF 分型，3 簇，K = 20', async () => {
      const d = await tool('omics', {demo:true, task:'cluster', n_clusters:3, k:20});
      return table(['数据', '轮廓系数'], [['SNF 融合', d.silhouette], ...d.per_omics.map(x => [x.name, x.silhouette])],
        '各簇样本量 ' + d.sizes.join(' / ') + '，与模拟分组的 ARI 为 ' + d.ari_with_truth);
    }],
    omics_fusion: ['三组学矩阵 · 180 例', '三种融合策略，分层 5 折验证', async () => {
      const d = await tool('omics', {demo:true, task:'predict', cv:5});
      return table(['策略', '平均 AUC', '标准差'], d.strategies.map(x => [x.name, x.auc, x.sd]), '平均 AUC 最高为' + d.best);
    }],
    causal_ate: ['模拟观察队列 · 1,200 例', '调整年龄、eGFR、BMI，重抽样 100 次', async () => {
      const d = await tool('causal', {demo:true, treat:'treat', outcome:'y', covars:['age','egfr','bmi'], boot:100});
      return table(['估计方法', 'ATE', '下限', '上限'], d.rows.map(x => [x.name, x.est, x.lo, x.hi]), '模拟真值 ' + d.truth + '，区间为 95% 置信区间');
    }],
    rad_mech_dx: ['配对影像与表达矩阵 · 120 例', '影像特征与机制轴的秩相关', async () => {
      const d = await tool('rad-mech', {demo:true});
      return table(['特征 / 机制轴', '相关系数 ρ', 'q 值'], d.axes.slice(0, 6).map(x => [x.feature + ' / ' + x.axis, x.rho, x.q]), '展示前 6 项关联');
    }],
    rad_mech_validate: ['配对影像与表达矩阵 · 120 例', '特征关联检验，FDR < 0.05', async () => {
      const d = await tool('rad-mech', {demo:true, q:0.05});
      return table(['特征对', '相关系数 ρ', 'q 值'], d.top_pairs.slice(0, 6).map(x => [x.feature + ' / ' + x.gene, x.rho, x.q]),
        d.tested + ' 对检验，' + d.significant + ' 对通过校正');
    }],
    mr_design: ['模拟汇总统计 · 12 个工具变量', 'IVW 与敏感性对照，重抽样 200 次', async () => {
      const {csv} = await demo('mr/demo');
      const d = await tool('mr', {csv, boot:200, n_exp:50000, n_out:40000});
      return table(['估计方法', 'β', '下限', '上限'], d.rows.map(x => [x.name, x.beta, x.lo, x.hi]),
        '主分析 ' + d.main.name + '，95% 置信区间。模拟暴露与结局样本量分别为 50,000 和 40,000');
    }],
    prospective_validation: ['诊断设计 · 目标 AUC 0.75', '双侧 α = 0.05，按 1∶1 分组', async () => {
      const input = await demo('sample-size/demo?design=auc');
      const rows = [];
      for (const power of [0.8, 0.85, 0.9]) {
        const d = await tool('sample-size', {...input, power});
        rows.push([power * 100 + '%', d.total, d.n1, d.n2]);
      }
      return table(['把握度', '总样本量', '病例组', '对照组'], rows, '对照 AUC 为 0.5，按零脱落估算');
    }],
    fairness_audit: ['分组预测表 · 825 例', '按组审计，分类阈值 0.5', async () => {
      const {table: data} = await demo('fairness/demo');
      const d = await tool('fairness', {table:data, threshold:0.5, boot:100});
      return table(['分组', 'AUC', '敏感度', '特异度'], d.groups.map(x => [x.name, x.auc, x.sens, x.spec]), '总体 AUC ' + d.overall.auc);
    }],
    llm_uncertainty: ['模拟回答 · 12 次采样', '字符相似度 0.6，一致性阈值 0.8', async () => {
      const d = await tool('uncertainty', await demo('uncertainty/demo?mode=consistency'));
      return table(['回答簇', '占比', '次数'], d.clusters.map((x, i) => ['簇 ' + (i+1), x.share, x.count]),
        '归一化熵 ' + d.entropy_norm + (d.consistent ? '，达到一致性阈值' : '，触发人工复核'));
    }],
    evidence_fusion: ['模拟证据表 · 3 个来源', 'Dempster 组合与冲突度计算', async () => {
      const d = await tool('uncertainty', await demo('uncertainty/demo?mode=fuse'));
      return table(['类别', 'BetP', '信任度', '似然度'], d.classes.map(key => [key, d.betp[key], d.bel[key], d.pl[key]]), '冲突度 K = ' + d.conflict);
    }],
    symptom_network: ['模拟症状网络 · 12 个节点', '线性阈值网络，序贯 3 步', async () => {
      const d = await tool('net', {mode:'seq', steps_max:3, k:-1});
      return table(['步骤', '模型负荷', '变化量'], d.seq.map(x => [x.step + ' · ' + x.node, x.burden, x.gain]), '基线模型负荷 ' + d.base.burden);
    }],
    cfd_hemo: ['模拟流场输出 · 3 级网格', 'GCI 网格无关性校核', async () => {
      const d = await tool('cfd', await demo('cfd/demo?mode=gci'));
      return table(['网格', '计算值', '单元数'], d.grids.map(x => [x.label, x.value, x.cells]), d.verdict);
    }],
    ai_clinical: ['demo_clinical.csv · 200 例', '分组描述统计与事件率对照', () => clinical(false)],
    pred_model: ['demo_clinical.csv · 200 例', '每 5 例留 1 例验证，比较 3 组特征', () => clinical(true)],
    virtual_cell: ['匿名模拟评分 · 8 对', '分批次计算预测误差'],
    imaging_dx: ['模拟分割计数 · 6 例', '合并像素后计算 Dice 和 IoU'],
    llm_clinic: ['模拟问诊评审 · 3 个版本', '比较正确率、幻觉率与转人工率'],
    quasiexp: ['模拟前后测量 · 8 例', '两组、两期双重差分'],
    auto_research: ['模拟任务记录 · 3 组', '比较复现率、错误率与耗时'],
    fea_bio: ['模拟有限元输出 · 3 级网格', '应力收敛与位移对照'],
    ortho_fix: ['模拟力学输出 · 3 种构型', '双载荷刚度与峰值应力比较'],
    dental_bio: ['模拟配准与应力表 · 6 例', '三维配准误差与应力对照'],
    tcmsp_pharm: ['匿名模拟关系 · 7 条', '成分、靶点与通路的网络覆盖统计'],
    tcm_perturb: ['匿名模拟谱 · 4 组', '与参考谱比较余弦相似度'],
  };

  function format(value) {
    return typeof value === 'number' ? String(Number(value.toFixed(4))) : String(value);
  }

  async function run(id) {
    const [source, method, execute] = examples[id];
    let result;
    if (execute) {
      result = await execute();
    } else {
      const data = await api('/static/sample/research.json');
      const input = data[id];
      result = {...calculations[id](input.rows), input};
    }
    if (!result.rows.length || result.rows.some(row => row.length !== result.columns.length ||
      !Number.isFinite(row[1]) || row.some(v => v == null || (typeof v === 'number' && !Number.isFinite(v))))) {
      throw new Error('示例未返回完整指标，请重新运行');
    }
    return {...result, source, method, id, time: new Date().toLocaleString()};
  }
  return {examples, run, format};
})();

