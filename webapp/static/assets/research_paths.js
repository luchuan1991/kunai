/* 研究路径的页面地址和方法词表。磁盘目录仅用于请求原有方案。 */
const ResearchPaths = (() => {
  const ids = new Map();

  function link(pid) {
    const slug = pid.replace(/^sol\d+\./i, '');
    if (slug === pid) return '#/project/' + encodeURIComponent(pid);
    const key = '@' + slug.replace(/zkeynet/ig, 'feature_fusion').replace(/zkeyweb/ig, 'inference');
    ids.set(key, pid);
    return '#/project/' + encodeURIComponent(key);
  }

  async function resolve(key) {
    if (!key.startsWith('@')) return key;
    if (!ids.has(key)) {
      const { projects } = await api('/api/research');
      projects.forEach(p => link(p.id));
    }
    if (!ids.has(key)) throw new Error('该研究方案暂不可用，请返回「我的方案」重新选择。');
    return ids.get(key);
  }

  const topics = {
    '影像组学': 'radiomics', '跨模态融合': 'layers', '病理分析': 'pathology',
    '生存与预后': 'survival', '临床与人群': 'stats', '分割与定位': 'scan',
    '影像建模': 'ml', '解释与验证': 'chartGrid', '模型扩展': 'cpu',
  };

  function topic(design) {
    const name = design.title;
    if (/生存/.test(name)) return '生存与预后';
    if (/病理/.test(name)) return '病理分析';
    if (/勾画|分割/.test(name)) return '分割与定位';
    if (/融合|配准|跨模态|多模态/.test(name)) return '跨模态融合';
    if (/临床|结构化|暴露/.test(name)) return '临床与人群';
    if (/组学|生境|瘤周/.test(name)) return '影像组学';
    return '影像建模';
  }

  // 根据方案实际使用的数据描述研究目标，保留原有验证要求。
  function question(d) {
    if (d.task === '生存分析') return '用' + d.inputs + '预测预后时，模型能否区分不同随访时点的事件风险？';
    if (d.task === '四分类') return '用' + d.inputs + '区分四类结局时，哪些类别最容易混淆？';
    if (/生境/.test(d.title)) return '肿瘤内部的空间差异能否为临床模型提供额外预测信息？';
    if (/瘤周/.test(d.title)) return '加入瘤周特征后，模型的预测能力如何随取样范围变化？';
    if (/多中心影像/.test(d.title)) return '模型在新中心的患者中能否保持区分度和校准度？';
    if (/单中心影像/.test(d.title)) return '在同一队列中，影像组学特征能否改善临床模型的预测表现？';
    return d.question;
  }

  const skillNames = {
    'bioimage-analysis': '医学图像分析', 'scikit-learn': '机器学习建模',
    'clinical-research-stats-workbench': '临床统计分析', 'pytorch-lightning': '深度学习训练',
    'scikit-survival': '生存建模', 'torch-geometric': '图神经网络',
    'stable-diffusion-image-generation': '扩散模型生成', shap: 'SHAP 解释',
    'umap-learn': 'UMAP 降维', statsmodels: '统计建模',
  };

  // 仅识别清单中的导入名称。各条目的技能和方案跳转仍由服务端提供。
  const methodNames = {
    'Module0. KunaiSeg': '医学影像分割',
    'Module1. 超分辨率采样': '影像超分辨率重采样',
    'Module2. CNN-Patch2Predict': '图像切块的 CNN 分类',
    'Module3. FullLungSegmentation': '全肺区域分割',
    'Module4. USSegNet': '超声感兴趣区分割',
    'Module5. 腹部区域SegNet': '腹部 CT 区域分割',
    'Module6. 牙齿分割': '牙齿区域分割',
    'GNN v0.1': '肿瘤生境图的二分类',
    'Stable Diffusion V0.1': '扩散模型与影像分割',
    'Kunai-自定义encoder': '自定义多模态编码器',
    '评估Kunai': '融合网络的校准与决策曲线',
    'Module1. Transformer融合': 'Transformer 融合建模',
    'Module2. 特征前融合': '多来源特征拼接',
    'Module3. Ensemble': '多模型集成预测',
    'Module4. 多实例学习特征聚合': '多实例特征聚合',
    'How-回归2.5D MultiChannel': '多切片影像回归',
    'How-回归2D': '二维影像回归',
    'How-回归任务评估': '回归误差评估',
    'How-生成数据划分': '训练集与验证集划分',
    'MultiChannel-3D': '三维多通道建模',
    'MultiChannel-3D特征提取': '三维多通道特征提取',
    'MultiChannel-概览': '多通道影像建模',
    'MultiChannel-模型可视化': '多通道模型可视化',
    'MultiChannel-特征提取': '多通道影像特征提取',
    'What-All-多分类效能': '多分类性能评估',
    'What-All-效能评估': '分类模型性能评估',
    'What-概览': '二维影像分类',
    'What-模型可视化': '二维分类模型可视化',
    'What-特征提取': '二维影像特征提取',
    'What3D-概览': '三维影像分类',
    'What3D-模型可视化': '三维分类模型可视化',
    'What3D-特征提取': '三维影像特征提取',
    'What批量inference': '批量预测影像类别',
    '生成CV数据-List模式': '按样本清单划分交叉验证集',
    'Where概览': '目标检测与定位',
    'Which3D-MedicalNet': '基于 MedicalNet 的三维分割',
    'Which3D-概览': '三维影像分割',
    'Which3D-源码模式': '三维分割推理配置',
    'Which概览 - ImageMask模式': '影像与掩膜配对分割',
    'Which概览': '二维影像分割',
    '列线图-Nomogram': '个体风险列线图',
    '机器学习-SHAP value': 'SHAP 特征贡献分析',
    '机器学习-特征重要性及公式': '特征重要性与预测公式',
    '深度学习-Grad-CAM': 'Grad-CAM 热图',
    '生境、病理特征-降维可视化': '生境与病理特征降维',
    'Sur-结构化数据-概览': '临床表格生存建模',
    'Sur2D-概览': '二维影像生存建模',
    'Sur2D-模型可视化': '二维预后模型可视化',
    'Sur2D-特征提取': '二维影像预后特征提取',
    'Sur3D-概览': '三维影像生存建模',
    'Sur3D-特征提取': '三维影像预后特征提取',
    '生存分析-KaplanMeier': 'Kaplan–Meier 生存曲线',
    '生存分析-指标汇总': '生存预测指标汇总',
    '生存回归-COX': 'Cox 比例风险回归',
    '生存汇总-Cox-KM-Nomo': '生存曲线、回归与列线图',
    'Combat批次矫正': 'ComBat 批次校正',
    HumanBoost: 'AI 辅助前后读者表现对比',
    Metrics: '预测性能指标计算',
    'Kunai预览': '图表样式预览',
    '交叉验证AUC': '交叉验证 AUC',
    '人机对比': '读者与模型表现对比',
    '单_多因素回归': '单因素与多因素回归',
    '多Instance深度学习文件生成': '多实例学习样本清单',
    '多分类指标转化One vs Others': '多分类逐类评估',
    '生成伪多中心数据': '模拟多中心数据划分',
    '计算无监督ITH Score': '肿瘤内异质性评分',
    'denseatten.py': '密集注意力网络',
    'OKNB.py': 'OKNB 网络模块',
    'SDNNA.py': 'SDNNA 网络模块',
  };

  const groups = {
    comp0: '分割与定位', comp1: '影像组学', comp2: '临床与人群', comp3: '跨模态融合',
    comp4: '影像建模', comp5: '分割与定位', comp6: '解释与验证', comp7: '生存与预后',
    comp8: '解释与验证', comp10: '模型扩展',
  };

  function method(row) {
    const raw = row.name.replace(/onekey(?:net(?:ultra)?|style)?/ig, 'Kunai');
    const title = methodNames[raw] || raw
      .replace(/^Comp1-1传统组学特征抽取/, '影像组学特征提取')
      .replace(/^Comp1\.Lasso-Cox生存分析-多中心/, '多中心 LASSO–Cox 生存分析')
      .replace(/^Comp1传统组学任务-ICC以及多中心/, '多中心特征一致性评估（ICC）')
      .replace(/^Comp1传统组学任务$/, '影像组学建模')
      .replace(/^Comp1传统组学任务-/, '影像组学')
      .replace(/^Comp2-结构化数据-/, '临床表格')
      .replace(/^Comp2\.\d+ /, '临床')
      .replace(/^Comp3-\d组学\(模态\)融合 - /, '跨模态')
      .replace('多中心-多分类', '多中心多分类')
      .replace('前融合', '早期融合')
      .replace('后融合', ' 决策融合');
    const group = /生存|Cox/.test(title) ? '生存与预后' : groups[row.group] || '模型扩展';
    return { ...row, title, group, skillName: skillNames[row.skill] || '相关技能' };
  }

  function steps(files) {
    const names = {
      Rad: '影像组学建模', Radiomics: '影像组学建模', Habitat: '提取肿瘤生境特征',
      Clinical: '建立临床基线模型', Clinical模型: '建立临床基线模型',
      Combined: '建立联合模型', Combined模型: '建立联合模型', Cindex: '计算一致性指数',
      Pre: '治疗前特征', Post: '治疗后特征', Delta: '计算特征变化量',
      'Kunai融合': '多来源特征融合', Kunai: '多输入网络建模',
      'bioexpression.py': '分析基因表达', 'plot_distribution.py': '绘制分布图',
      '指标-Signature对比': '比较特征评分', '指标汇总-Nomogram': '汇总指标并绘制列线图',
      '特征深度学习提取': '提取深度特征', '生成数据划分': '划分训练集与验证集',
      '修改成要实验的模态': '选择影像模态', 'DLRadiomics': '联合深度特征与影像组学建模',
    };
    const clean = files.map(file => {
      const label = file.replace(/\.ipynb$/i, '').replace(/^step\s*(?:\d+(?:\.(?:\d+|x))*\.?|\.?\s*Aux\d+\.)\s*/i, '')
        .replace(/onekey(?:net(?:ultra)?|style)?/ig, 'Kunai');
      return names[label] || label.replace(/修改成要实验的模态-/g, '分析 ')
        .replace('Radiology-', '影像 · ').replace('Pathology-', '病理 · ')
        .replace('Clinical-', '临床 · ').replace('Fusion-', '融合 · ')
        .replace('Rad-', '组学 · ').replace('Habitat-', '生境 · ')
        .replace('As Your Wish模型', '自选模型').replace('指标转化One vs Others', '逐类别评估')
        .replace('Patch2WSI', '汇总切块至全切片').replace('传统组学', '影像组学')
        .replace('Radiomics', '影像组学').replace('Clinical', '临床').replace('Combined', '联合建模');
    });
    return [...new Set(clean.filter(x => x && x !== 'Kunai预览'))];
  }

  function catalogue(items, projects) {
    const plans = new Map();
    const methods = new Map();
    for (const row of items) {
      if (row.steps) {
        const key = row.pid || row.template;
        if (!key) continue;
        const phases = [...(plans.get(key)?.steps || []), ...steps(row.steps)];
        plans.set(key, { ...row, steps: [...new Set(phases)] });
      } else {
        const entry = method(row);
        // 不展示空教程、占位文件或只有品牌名的条目。
        if (/视频教程|^key2$|^Kunai$/.test(entry.title)) continue;
        methods.set([entry.group, entry.title, entry.skill, entry.pid].join('|'), entry);
      }
    }
    const paths = projects.filter(p => p.design).map(({id, design}) => {
      const plan = plans.get(id);
      return {
        pid: id, title: design.title, group: topic(design), task: design.task,
        question: question(design), inputs: design.inputs, gap: design.gap,
        steps: plan?.steps.length ? plan.steps : [design.clinical, design.validation].filter(Boolean),
      };
    });
    for (const plan of plans.values()) {
      if (!plan.template) continue;
      paths.push({ ...plan, title: '影像组学与疗效机制', task: '研究模板', group: '影像组学',
        inputs: '影像表型、基因表达、疗效结局', question: '哪些分子通路与疗效相关的影像特征有关？',
        gap: '需配对影像与表达数据，并在独立队列中验证机制关联。' });
    }
    return { paths, methods: [...methods.values()], topics };
  }

  return { link, resolve, question, catalogue };
})();
