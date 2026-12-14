/* 已在外部完成的分析可直接粘贴结果表。教学数据随页面分发。 */
'use strict';

const FIG_RESULT_TABLES = {
  wqs: ['bar', '暴露,权重 (%)', 'A,34 B,25 C,19 D,14 E,8'],
  pred_interval: ['line', '协变量,下限,预测值,上限', '1,8,11,15 2,9,12,15 3,11,13,16 4,12,14,17 5,12,16,20 6,13,18,23'],
  var_sensitivity: ['bar', '输入变量,预测变化 (%)', 'X1,14 X2,-9 X3,7 X4,4 X5,-2'],
  bio_nomogram: ['bar', '变量,列线图分值', '标记A,32 标记B,25 标记C,16 年龄,12 分期,18'],
  boruta: ['bar', '特征,重要性中位数', 'X1,9.2 X2,7.3 X3,4.8 影子最大值,3.1 X4,1.7 X5,0.4'],
  multi_cal: ['line', '预测概率 (%),理想值,模型A,模型B', '10,10,9,14 30,30,28,38 50,50,53,59 70,70,69,77 90,90,88,95'],
  ml_combo: ['bar', '组合,验证集 AUC (%)', 'L1+RF,82 L1+SVM,80 RFE+LR,79 RFE+RF,77 PCA+LR,74'],
  nmf: ['bar', '样本,成分1,成分2,成分3', 'S1,8,2,1 S2,7,3,1 S3,1,8,2 S4,2,6,2 S5,1,2,8 S6,3,1,7'],
  leave_one_out: ['bar', '留出样本,预测残差', 'S1,1.3 S2,-0.7 S3,0.5 S4,-1.2 S5,1.1 S6,-0.3 S7,0.4'],
  mr_mediation: ['bar', '效应,估计值', '总效应,0.46 直接效应,0.34 间接效应,0.12'],
  mv_heterogeneity: ['bar', '剔除项,Cochran Q', '无,11.8 V1,10.6 V2,9.7 V3,6.2 V4,8.4 V5,10.1'],
  mv_pleiotropy: ['bar', '模型,Egger 截距 (×1000)', '模型A,4.2 模型B,-2.6 模型C,1.8 模型D,0.7'],
  mv_lasso_mr: ['line', '惩罚系数,变量1,变量2,变量3', '0,1.2,0.8,-0.5 0.1,1,0.5,-0.3 0.2,0.8,0.2,0 0.3,0.6,0,0 0.4,0.3,0,0 0.5,0,0,0'],
  drug_mr: ['bar', '暴露,效应估计', '靶点A,0.28 靶点B,-0.16 靶点C,0.09 靶点D,-0.22'],
  drug_pleiotropy: ['bar', '暴露,Egger 截距 (×1000)', '靶点A,-3.4 靶点B,1.6 靶点C,0.8 靶点D,-1.9'],
  drug_heterogeneity: ['bar', '暴露,Cochran Q', '靶点A,6.2 靶点B,12.1 靶点C,9.8 靶点D,7.5'],
  drug_coloc: ['bar', '假设,后验概率 (%)', 'H0,3 H1,5 H2,7 H3,22 H4,63'],
  tt_tv: ['bar', '样本,转换数,颠换数', 'S1,52,23 S2,47,24 S3,69,31 S4,55,22 S5,61,28'],
  vaf: ['bar', 'VAF 分组 (%),变异数', '0–10,7 10–20,13 20–30,18 30–40,31 40–50,43 50–60,26 60–70,12 70–80,6 80–90,2 90–100,4'],
  bibliometrics: ['line', '年份,发文量', '2019,24 2020,33 2021,47 2022,41 2023,62 2024,85 2025,92'],
  'mb-tangle': ['line', '叶节点,树A排序,树B排序', 'A,1,2 B,2,4 C,3,1 D,4,3 E,5,6 F,6,5'],
  'mb-pcoa3d': ['3d', '样本,PCo1,PCo2,PCo3', 'S1,-3,1,2 S2,-2,2,3 S3,-4,1,3 S4,1,3,-2 S5,2,4,-3 S6,1,4,-1 S7,3,-2,1 S8,2,-3,2 S9,3,-4,2'],
  'mb-nmds': ['scatter', '样本,NMDS1,NMDS2', 'S1,-1.1,0.6 S2,-0.7,0.9 S3,-0.6,0.4 S4,-1,0.2 S5,0.3,-0.7 S6,0.9,-0.3 S7,0.8,-0.6 S8,0.5,-0.4'],
  'mb-net-multi': ['bar', '节点,跨组学连接数', 'OTU1,16 OTU2,13 M1,11 M2,9 OTU3,8 M3,6'],
  'mb-vpa': ['bar', '组分,解释率 (%)', '环境,24 空间,18 共享,13 残差,45'],
  'mb-decay': ['line', '距离 (km),相似性 (%)', '0,97 10,83 20,68 30,57 40,49 50,42 60,38 70,35'],
  'tb-cnv': ['bar', '区段,相对拷贝数 (log2)', '1p,-0.6 1q,0.8 2p,0.1 2q,-0.3 3p,-0.7 3q,0.6 4p,0.1 4q,0.2'],
  'tb-signature': ['bar', '样本,特征A (%),特征B (%),特征C (%)', 'S1,54,28,18 S2,39,34,27 S3,22,60,18 S4,16,27,57'],
  'tb-clone': ['line', '采样时间,克隆A (%),克隆B (%),克隆C (%)', 'T1,82,18,0 T2,65,31,4 T3,43,38,19 T4,23,36,41 T5,14,24,62'],
  'tb-fusion': ['bar', '融合对,支持读段数', 'A–B,56 C–D,37 E–F,23 G–H,14 I–J,8'],
  'tb-neoantigen': ['bar', '样本,候选数', 'S1,32 S2,21 S3,43 S4,17 S5,35 S6,24'],
  'tb-pathway': ['bar', '通路,富集分数 (−log10 FDR)', '通路A,5.3 通路B,4.2 通路C,3.1 通路D,2.2 通路E,1.6'],
  'genome-circos': ['line', '染色体,每 Mb 变异数', 'chr1,48 chr2,37 chr3,51 chr4,29 chr5,31 chr6,58 chr7,44 chr8,34'],
};

function renderFigResult(view, active, item) {
  const [kind, header, values] = FIG_RESULT_TABLES[item.id];
  const sample = [header, ...values.split(' ')].join('\n');
  const parent = active === 'omics' ? '组学分析' : '能力清单';
  const href = '#/figures/' + active;
  setTitle(item.name, '<a href="' + href + '">' + parent + '</a> / 结果作图', 'figures');
  const ui = TK.shell(view, { title: item.name, sub: '粘贴已有结果表直接绘图' });
  const back = view.querySelector('#tk-actions a');
  back.href = href;
  back.textContent = '← ' + parent;
  ui.pane('结果表', '<div class="fx-input"><label for="fx-data">粘贴 CSV 或 Excel 表格，保留表头</label>'
    + '<textarea id="fx-data" class="mono" rows="14" spellcheck="false" style="width:100%;margin:12px 0"></textarea>'
    + '<div class="row"><button class="btn primary" id="fx-plot">更新图表</button>'
    + '<button class="btn" id="fx-reset">恢复示例</button><button class="btn" id="fx-csv">示例 CSV</button></div>'
    + '<p class="hint">首列为标签，其余列填写数值。示例为本地模拟数据。</p></div>');
  const input = view.querySelector('#fx-data');
  function draw() {
    const [cols, ...data] = Tools.parseCsv(input.value);
    const example = input.value.trim() === sample;
    ui.setChips('');
    ui.setPlot('');
    if (!data.length || cols.length !== header.split(',').length || cols.some((c) => !c)
        || data.some((r) => !r[0] || r.length !== cols.length || r.slice(1).some((v) => !v || !Number.isFinite(+v)))) {
      ui.setStatus('请检查列数、空值与数字格式。参考表头为 ' + header);
      return;
    }
    const title = (example ? '模拟示例 · ' : '') + item.name;
    ui.setChips('<span class="chip">' + data.length + ' 行</span>');
    ui.setStatus(cols.join('  /  '));
    if (kind === '3d') {
      const points = SC3D.parseRows([cols, ...data].map((row) => row.slice(1)));
      ui.setPlot(SC3D.render(points, { title, titleOn: true }));
      return;
    }
    const chart = {
      id: 'result', type: 'chart', chart: kind, x: 18, y: 18, w: 736, h: 414,
      rows: data, header: cols, title, xlabel: kind === 'scatter' ? cols[1] : cols[0],
    };
    const svg = DrawCore.sceneToSvg({ canvas: { w: 772, h: 484, bg: '#fff' }, objects: [chart] });
    ui.setPlot(svg);
    const legend = cols.slice(1).map((name, i) => {
      const label = kind === 'scatter' ? (i === 0 ? 'X · ' : 'Y · ') + name : name;
      const color = kind === 'scatter' ? '#4C72B0' : ['#4C72B0', '#DD8452', '#55A868'][i];
      return '<g transform="translate(' + (80 + i * 215) + ',456)"><circle r="5" fill="' + color
        + '"/><text x="12" y="4" font-size="13" fill="#33465d">' + esc(label) + '</text></g>';
    });
    view.querySelector('#tk-plot svg').insertAdjacentHTML('beforeend', legend.join(''));
  }
  function reset() {
    input.value = sample;
    draw();
  }
  view.querySelector('#fx-reset').onclick = reset;
  view.querySelector('#fx-plot').onclick = draw;
  view.querySelector('#fx-csv').onclick = () => Tools.download('\ufeff' + sample, item.id + '-demo.csv');
  ui.onExport(() => item.id + '-result');
  reset();
}
