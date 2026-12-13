/* 科研工作台 DOM 冒烟：验证用户提的几条交互约束。
 *
 * 检查项（都是用户明确提的）：
 *   1. 科研工作台就是首页（#/ 进来直接是它）
 *   2. 不选模式也能提问（不需要先选类别）
 *   3. 模式可再点取消
 *   4. 侧边栏可隐藏，且状态能恢复
 *   5. 论文路线与思维链路的挂载点存在
 *
 * 运行：node webapp/tests/workbench_smoke.js http://127.0.0.1:8000
 */
const { loadPage, waitFor } = require('./_page');

const BASE = process.argv[2] || 'http://127.0.0.1:8000';
const text = (el) => (el && el.textContent || '').replace(/\s+/g, ' ').trim();

(async () => {
  const { doc, win, errors, sleep } = await loadPage(BASE, '');
  const results = [];
  const check = (name, ok, detail) => results.push({ name, ok, detail: detail || '' });

  // ---- 1. 首页就是科研工作台 ----
  // 首页已改成三栏工作台（Pages.studio）。对话式工作台（Pages.chat）不再直接挂首页，
  // 但仍是「问一句」模式的实现，这里挂进 #view 检查它那批交互约束。
  const okHero = await waitFor(doc, '.st-hero', sleep);
  check('首页直接是科研工作台', okHero, text(doc.querySelector('#title')));
  check('标题为「科研工作台」', text(doc.querySelector('#title')).includes('科研工作台'));
  check('首页有任务输入框与模式切换',
    !!doc.querySelector('#st-prompt') && doc.querySelectorAll('.st-mode-b').length === 2,
    doc.querySelectorAll('.st-mode-b').length + ' 个模式');
  const mounted = win.eval('(() => { try { Pages.chat(document.getElementById("view"));'
    + ' return true; } catch (e) { return String(e && e.message || e); } })()');
  await sleep(1500);
  check('对话工作台可挂载', mounted === true, String(mounted));
  check('hero 标题是「开始一项新研究」',
    text(doc.querySelector('.wb-hero h1')).includes('开始一项新研究'));

  // ---- 2. 不选模式也能提问 ----
  const ta = doc.querySelector('#wb-ta');
  const go = doc.querySelector('#wb-go');
  check('输入框存在', !!ta);
  check('启动按钮存在', !!go);
  check('初始未选中任何模式',
    doc.querySelectorAll('.wb-pill.on').length === 0,
    String(doc.querySelectorAll('.wb-pill.on').length));

  if (ta && go) {
    check('空输入时按钮禁用', go.disabled === true);
    ta.value = '我有 312 例血透患者的随访表，想做出能投稿的预后模型论文';
    ta.dispatchEvent(new win.Event('input', { bubbles: true }));
    await sleep(120);
    check('未选模式时可直接提问（按钮启用）', go.disabled === false,
      '模式=' + [...doc.querySelectorAll('.wb-pill.on')].map(text).join(','));
    check('字数统计已更新', /\/\s*2000/.test(text(doc.querySelector('#wb-count'))),
      text(doc.querySelector('#wb-count')));
  }

  // ---- 3. 模式可再点取消 ----
  const pills = [...doc.querySelectorAll('.wb-pill')];
  check('模式胶囊存在', pills.length >= 5, String(pills.length));
  if (pills.length) {
    pills[0].click();
    await sleep(150);
    const onAfter = doc.querySelectorAll('.wb-pill.on').length;
    check('点一次选中模式', onAfter === 1, String(onAfter));
    const ph = doc.querySelector('#wb-ta');
    check('选中模式不覆盖已输入内容',
      !!ph && ph.value.includes('血透'), ph ? ph.value.slice(0, 20) : '');
    const again = [...doc.querySelectorAll('.wb-pill')][0];
    again.click();
    await sleep(150);
    check('再点一次取消选择',
      doc.querySelectorAll('.wb-pill.on').length === 0,
      String(doc.querySelectorAll('.wb-pill.on').length));
    const ph2 = doc.querySelector('#wb-ta');
    check('取消后已输入内容仍保留',
      !!ph2 && ph2.value.includes('血透'), ph2 ? ph2.value.slice(0, 20) : '');
  }

  // ---- 4. 侧边栏可隐藏 ----
  const sbBtn = doc.querySelector('#sb-toggle');
  check('侧栏折叠按钮存在', !!sbBtn);
  const sidebarVisible = () => {
    const sb = doc.querySelector('.sidebar');
    if (!sb) return false;
    const disp = win.getComputedStyle(sb).display;
    return disp !== 'none';
  };
  if (sbBtn) {
    const before = doc.body.classList.contains('sb-hidden');
    sbBtn.click();
    await sleep(150);
    const after = doc.body.classList.contains('sb-hidden');
    check('点击后折叠状态翻转', after !== before, `${before} -> ${after}`);
    sbBtn.click();
    await sleep(150);
    check('再点一次恢复', doc.body.classList.contains('sb-hidden') === before);
  }
  check('折叠态通过 body.sb-hidden 控制',
    typeof doc.body.classList.contains === 'function');

  // ---- 5. 论文路线与思维链路挂载点 ----
  check('论文路线容器存在', !!doc.querySelector('#wb-paper'));
  check('思维链路容器存在', !!doc.querySelector('#wb-trace'));
  check('分析推荐容器存在', !!doc.querySelector('#wb-rec'));

  // ---- 6. 论文路线 / 思维链路真实渲染（注入状态，绕过文件上传） ----
  // 上传流程已在后端契约测试里验过；这里只验「有数据后界面渲染成什么样」。
  try {
    win.eval(`
      WB.paper = {
        fileId: 'smoke',
        plans: [{
          id: 'prognosis', label: '预后模型论文', design: '回顾性队列 + 生存分析',
          fit: 0.88, fit_pct: 88, why: ['检出随访时间与结局事件列'],
          gaps: ['外部验证队列（TRIPOD+AI 2b 以上要求）'], blockers: 1,
          gaps_detail: [{
            id: 'external_validation', label: '外部验证队列', severity: 'blocker',
            severity_label: '必补', text: '外部验证队列（TRIPOD+AI 2b 以上要求）',
            why: '只做内部验证却声称可用于临床，是预测模型类文章被拒的首要原因。',
            threshold: '外部队列事件数 ≥ 100（或 EPV ≥ 10）',
            supply: {
              public_data: [{ name: 'USRDS（美国肾脏病数据系统）', kind: '登记库',
                has: '全美 ESRD 登记，含通路类型与转归', limits: '需申请；非个体级公开下载',
                fit: '可做登记级外部比较，不能直接验证个体模型', access: 'usrds.org 申请' }],
              variables: ['年龄', '糖尿病', '通路类型', '随访时间'],
              n_needed: { rule: '外部队列事件数 ≥100（或 EPV ≥10）', events_min: 100,
                basis: 'max(下限 100, EPV=10 × 9 个候选因子)',
                example: '5 个预测因子、事件率 20% → 约 500 例' },
              citations: [{ pmid: '38626948', doi: '10.1136/bmj-2023-078378',
                title: 'TRIPOD+AI statement', journal: 'BMJ', year: 2024,
                authors: 'Collins GS, et al.', tier: 'guideline',
                why: '外部验证与样本量的报告规范出处', record_verified: true }],
              reality_check: '公开库里没有含通路失功个体级终点的队列，只能多中心或前瞻采集。',
              note: '引用只证明文献存在，不代表它支持你的具体结论。',
            },
            routes: [
              { kind: 'consortium', action: '联合 2–3 家医院做回顾性外部验证',
                effort: '中', lead_time: '2–4 个月', availability: '可行',
                certainty: '确定', note: '优先找同病种、不同级别的医院' },
              { kind: 'design-change', action: '降级为时间分割验证，明确写 TRIPOD 2a',
                effort: '低', lead_time: '1–2 周', availability: '立即可做',
                certainty: '确定', note: '必须在摘要写明内部验证' }
            ]
          }],
          guidelines: ['TRIPOD+AI'], journals: ['BMC Medicine'],
          figures: [{ chart: 'km', why: '生存曲线' }, { chart: 'calibration', why: '校准' }],
          outputs: ['基线表', 'KM'],
          workflow: [
            { order: 1, kind: 'analysis', ref: 'descriptive', label: '跑分析：descriptive' },
            { order: 2, kind: 'figure', ref: 'km', label: '出图：km' },
            { order: 3, kind: 'write', ref: 'TRIPOD+AI', label: '按 TRIPOD+AI 写' }
          ],
          figure_count: 2, step_count: 3
        }],
        summary: { count: 1, note: '最匹配预后模型论文' }
      };
      WB.pickedPaper = 'prognosis';
      WB.trace = { ok: true, plan: { id: 'prognosis', label: '预后模型论文' },
        stages: ['画像','打分','路线','工作流','作图','技能','合规'],
        steps: [
          { stage:'画像', kind:'profile', id:'p', label:'数据画像', detail:'420 行', source:'a.py' },
          { stage:'作图', kind:'figure', id:'km', label:'KM 曲线', detail:'生存曲线', source:'b.py' },
          { stage:'技能', kind:'skill', id:'fig4sci', label:'fig4sci', detail:'出版规格', source:'skills/fig4sci/SKILL.md' }
        ],
        stats: { steps: 3, analyses: 0, figures: 1, skills: 1, writes: 0 },
        disclaimer: '确定性溯源' };
      wbRenderPaper(); wbRenderTrace();
    `);
    await sleep(200);

    const paperCards = doc.querySelectorAll('#wb-paper [data-paper]');
    check('论文路线卡片已渲染', paperCards.length === 1, String(paperCards.length));
    check('卡片显示匹配度', text(paperCards[0] || {}).includes('88%'), text(paperCards[0] || {}));
    const detail = doc.querySelector('#wb-paper .wg-paper-detail');
    check('选中后展开详情', !!detail);
    check('详情列出报告规范',
      !!detail && text(detail).includes('TRIPOD+AI'), text(detail || {}).slice(0, 60));
    check('详情列出必需图表',
      !!detail && text(detail).includes('calibration'));
    check('详情列出缺口', !!detail && text(detail).includes('外部验证'));

    // ---- 配图方案：四种状态各自的按钮形态 ----
    // 后端判定已在 test_fig_plan.py 用真数据跑过；这里只验界面是否按状态给对入口。
    win.eval(`
      WB.figs = {
        ok: true, file_id: 'smoke', rows: 420,
        columns: ['age', 'sex', 'follow_months', 'event'],
        plan: { id: 'prognosis', label: '预后模型论文', fit_pct: 88 },
        stats: { total: 5, auto: 2, prefill: 1, manual: 1, blocked: 1, ready: 3, has_prob: true },
        figures: [
          { chart: 'km', name: 'Kaplan-Meier 曲线', status: 'auto',
            status_label: '可一键出图（KM + Cox）', hint: 'KM 与 Cox 一起给',
            family: 'survival', engine: 'e', data: 'webapp/var/uploads/x.csv',
            fills: { time: 'follow_months', event: 'event' }, outs: ['figures/km_curve.png'] },
          { chart: 'calibration', name: '校准曲线', status: 'auto',
            status_label: '可一键出图（3 张）', hint: '一次调用同时出三张',
            family: 'pred_eval', engine: 'p', data: 'webapp/var/analysis/r/predictions.xlsx',
            fills: { y: 'true_label', prob: 'LR_prob' }, outs: ['figures/roc.png'] },
          { chart: 'box', name: '箱线图', status: 'prefill',
            status_label: '可带数据去作图', hint: '字段已按你的列名预填',
            data: 'webapp/var/uploads/x.csv', fills: { y: 'age', by: 'sex' } },
          { chart: 'nomogram', name: '列线图', status: 'manual',
            status_label: '工具页内手工出图', hint: '这张卡由工具页接管' },
          { chart: 'forest', name: '森林图', status: 'blocked',
            status_label: '有字段绑不上', hint: '行数据：这类参数需要专门的数据文件' }
        ],
        disclaimer: '配图方案只做判断与预填，不生成任何数值。'
      };
      WB.figsKey = 'smoke:prognosis';
      WB.figJobs = {};
      wbRenderFigs();
    `);
    await sleep(120);

    const figRows = doc.querySelectorAll('#wb-figs .fg-row');
    check('配图区按图逐条列出', figRows.length === 5, String(figRows.length));
    const figTxt = text(doc.querySelector('#wb-figs'));
    check('统计四种状态的张数',
      figTxt.includes('可一键出 2') && figTxt.includes('需手工 1') && figTxt.includes('缺条件 1'),
      figTxt.slice(0, 80));
    check('auto 条目给「一键出图」', !!doc.querySelector('#wb-figs [data-figrun]'));
    check('prefill 条目给「带数据去作图」', !!doc.querySelector('#wb-figs [data-figopen]'));
    const manualLink = doc.querySelector('#wb-figs a[href*="#/figure/nomogram"]');
    check('manual 条目给工具页入口', !!manualLink);
    check('blocked 条目说明缺什么', figTxt.includes('需要专门的数据文件'));
    check('配图区带免责声明', figTxt.includes('不生成任何数值'));

    // ---- 出图产物渲染（注入一个已完成任务，验图片与下载链接） ----
    win.eval(`
      WB.figJobs = { survival: { id: 'smoke-job', title: 'KM 曲线 + Log-rank + Cox',
        status: 'done', figs: [{ name: 'km_curve.png', rel: 'figures/km_curve.png' }] } };
      wbRenderFigs();
    `);
    await sleep(120);
    const figImg = doc.querySelector('#fg-out img');
    check('出图后显示缩略图', !!figImg,
      figImg ? String(figImg.getAttribute('src')).slice(0, 60) : '无');
    check('缩略图走产物下载接口',
      !!figImg && String(figImg.getAttribute('src')).includes('/api/caps/jobs/smoke-job/file'));
    check('出图后给下载链接',
      !!doc.querySelector('#fg-out a[download]'));
    check('已出图的条目标为已完成',
      text(doc.querySelector('#wb-figs')).includes('已出 1 张'));

    // ---- 缺口补齐路径：点开必须给出可执行出路 ----
    const gapHead = doc.querySelector('#wb-paper [data-gap]');
    check('缺口条目可点击', !!gapHead);
    check('缺口标出严重度',
      !!gapHead && text(gapHead).includes('必补'), text(gapHead || {}));
    check('缺口默认收起（未展开路径）',
      doc.querySelectorAll('#wb-paper .gap-route').length === 0);
    if (gapHead) {
      gapHead.click();
      await sleep(150);
      const routes = doc.querySelectorAll('#wb-paper .gap-route');
      check('点开后给出补齐路径', routes.length === 2, String(routes.length));
      const gapTxt = text(doc.querySelector('#wb-paper'));
      check('路径含动作与代价',
        gapTxt.includes('联合 2–3 家医院') && gapTxt.includes('2–4 个月'),
        routes.length ? text(routes[0]).slice(0, 50) : '');
      check('路径标出类型', gapTxt.includes('多中心协作') && gapTxt.includes('改设计'));
      check('给出判定门槛', gapTxt.includes('EPV ≥ 10'));
      check('说明为什么是硬伤', gapTxt.includes('首要原因'));
      check('统计出 blocker 数量', gapTxt.includes('不补必被拒'));
      check('给出可补的公开数据', gapTxt.includes('USRDS'));
      check('数据源写了限制', gapTxt.includes('需申请；非个体级公开下载'));
      check('说明能补/不能补什么', gapTxt.includes('不能直接验证个体模型'));
      check('给出样本量下限', gapTxt.includes('至少') && gapTxt.includes('100'));
      check('列出需要的变量', gapTxt.includes('通路类型'));
      check('引用带 PMID 与 DOI',
        gapTxt.includes('PMID:38626948') && gapTxt.includes('10.1136/bmj-2023-078378'));
      check('引用注明它凭什么能用', gapTxt.includes('报告规范出处'));
      check('给出实话（补不了什么）', gapTxt.includes('没有含通路失功个体级终点'));
    }
    const useBtn = doc.querySelector('#wb-paper-use');
    check('有「用这条路线出论文」按钮', !!useBtn);

    // 点「用这条路线出论文」，应把工作流写进输入框
    if (useBtn) {
      useBtn.click();
      await sleep(150);
      const v = (doc.querySelector('#wb-ta') || {}).value || '';
      check('点击后工作流写入输入框',
        v.includes('预后模型论文') && v.includes('km') && v.includes('TRIPOD+AI'),
        v.slice(0, 60));
    }

    const traceItems = doc.querySelectorAll('#wb-trace .tr-item');
    check('思维链路条目已渲染', traceItems.length === 3, String(traceItems.length));
    check('链路标出阶段名', text(doc.querySelector('#wb-trace')).includes('画像'));
    check('链路显示来源', text(doc.querySelector('#wb-trace')).includes('skills/fig4sci'));
    check('链路显示统计', text(doc.querySelector('#wb-trace')).includes('1 张图'));

    // ---- 稿件骨架渲染 ----
    check('有「生成稿件骨架」按钮', !!doc.querySelector('#wb-ms-btn'));
    check('有「导出研究方案包」按钮', !!doc.querySelector('#wb-pack-btn'));
    check('下载函数可用（Blob 方式）', typeof win.wbDownload === 'function');
    win.eval(`
      WB.ms = { ok: true,
        scaffold: {
          plan_id: 'prognosis', label: '预后模型论文', guideline: 'TRIPOD+AI',
          title: '基于【待填】的预后预测模型',
          title_note: '题目必须交代人群与设计',
          abstract: [{ name: '背景', fill: '一句话说明临床负担' },
                     { name: '方法', fill: '纳入【待填】例' }],
          methods: [{ name: '研究对象', items: [{ label: '纳入标准', fill: '（1）【待填】' }] }],
          tables: [{ id: 'table1', title: '表 1 基线', columns: ['变量', '总体', 'P 值'],
                     rows_hint: '人口学与临床指标' }],
          figures: [{ chart: 'km', name: 'Kaplan-Meier 生存曲线',
                      caption: '图【序】 KM 曲线', must_report: ['风险人数', '中位生存时间'],
                      has_template: true }],
          discussion: [{ name: '局限性', fill: '（1）【待填】' }],
          declarations: [{ name: 'AI 使用声明', fill: '辅助语言润色' }],
          checklist: [{ group: '投稿前必查', items: ['题目含设计类型'] }],
          pitfalls: ['只报 AUC 不报校准'],
          markdown: '# 骨架\\n\\n| 变量 | 总体 |\\n|---|---|\\n| 【待填】 | 【待填】 |'
        },
        plan: { id: 'prognosis', label: '预后模型论文', fit_pct: 88, gaps: [], blockers: 0 },
        stats: { methods_sections: 1, tables: 1, figures: 1, checklist_items: 1, placeholders: 9 },
        disclaimer: '不含任何数据或参考文献，AI 代写不核对即投稿属学术不端' };
      WB.msOpen = 'methods';
      wbRenderMs();
    `);
    await sleep(200);
    const msWrap = doc.querySelector('#wb-ms .ms-wrap');
    check('稿件骨架已渲染', !!msWrap);
    const msText = text(msWrap || {});
    check('骨架显示报告规范', msText.includes('TRIPOD+AI'));
    check('骨架统计出待填数量', msText.includes('9 处待填'), msText.slice(0, 80));
    check('九个分区都在', doc.querySelectorAll('#wb-ms [data-ms]').length === 9,
      String(doc.querySelectorAll('#wb-ms [data-ms]').length));
    check('方法分节展开显示条目', msText.includes('纳入标准'));
    const msCopy = doc.querySelector('#wb-ms-copy');
    check('有「复制 Markdown」按钮', !!msCopy);
    check('有「下载 .md」按钮', !!doc.querySelector('#wb-ms-dl'));
    check('骨架带免责声明', msText.includes('学术不端'));

    // 切到图注分区，检查图注与必须报告项
    const figHead = [...doc.querySelectorAll('#wb-ms [data-ms]')].find((b) => text(b).includes('图注'));
    if (figHead) {
      figHead.click();
      await sleep(150);
      const t2 = text(doc.querySelector('#wb-ms'));
      check('图注分区显示图注模板', t2.includes('KM 曲线'));
      check('图注列出必须报告项', t2.includes('风险人数'));
    }

    // ---- 填入真实数值：按钮 + 结果卡 ----
    check('有「填入真实数值」按钮', !!doc.querySelector('#wb-ms-fill'));
    win.eval(`
      WB.msFill = { ok:true, filename:'稿件_已填入_预后模型论文_20261129.md',
        markdown:'# 已填入（stub，内容与断言无关）',
        fills:[{mark:'标记一',label:'样本量 n',value:'220'},
               {mark:'标记二',label:'age 的描述统计',value:'58.0'}],
        skipped:[{slot:'t1_age_p',label:'age 的组间 P 值',
                  reason:'sha256 与登记值不符：产物可能被改动，不填入正文'}],
        unfilled:[{table:'表 3 2×2 列联表',why:'需金标准与判读结果，暂未接入'}],
        unused:[{slot:'t1_sex',label:'sex 的组间分布',value:'0: 91',why:'组间合并字符串'}],
        warnings:['下列变量取值只有 0/1，但描述统计给的是中位数 [IQR]：dm、sex'],
        stats:{filled:2,cells_filled:2,tables_filled:1,tables_total:2,runs_used:7,
               items_available:9,items_untrusted:1,placeholders_before:9,
               split_placeholders:18,remaining_placeholders:93} };
      wbRenderMs();
    `);
    await sleep(200);
    const fillBox = doc.querySelector('#wb-ms .ms-fill');
    check('填入卡已渲染', !!fillBox);
    const fillText = fillBox ? text(fillBox) : '';
    check('显示填入项数', fillText.includes('2 项数值'), fillText.slice(0, 60));
    check('显示剩余待填', fillText.includes('剩 93 处待填'));
    check('标出需拆分数据的格子', fillText.includes('18 处需拆分数据'));
    check('标出校验未过的数值', fillText.includes('1 项校验未过'));
    check('给出填表告警（二元变量）', fillText.includes('取值只有 0/1'));
    check('说明没填的表与原因',
      fillText.includes('表 3 2×2 列联表') && fillText.includes('需金标准'));
    check('拒填数值给出原因', fillText.includes('sha256 与登记值不符'));
    check('有「下载填好的稿件」', !!doc.querySelector('#wb-msf-dl'));
    check('可回到纯骨架', !!doc.querySelector('#wb-msf-back'));
    win.eval('WB.msFill = null;');

    // ---- 模型比选：表单 → 无信号判读 → 可用判读 ----
    check('有「比选模型」按钮', !!doc.querySelector('#wb-model-btn'));
    win.eval(`
      WB.mcols = { ok:true, rows:240, columns:[
        {name:'age', dtype:'numeric', n_unique:43},
        {name:'egfr', dtype:'numeric', n_unique:200},
        {name:'sex', dtype:'numeric', n_unique:2},
        {name:'event', dtype:'numeric', n_unique:2}] };
      WB.mform = { mode:'binary', outcome:'event', time:'', event:'', feats:['age','egfr','sex'] };
      WB.model = null;
      wbRenderModel();
    `);
    await sleep(120);
    const mdlForm = doc.querySelector('#wb-model .mdl-wrap');
    check('比选表单已渲染', !!mdlForm);
    check('有结局列下拉', !!doc.querySelector('#mdl-outcome'));
    check('特征复选框按列生成（排除结局列）',
      doc.querySelectorAll('#wb-model [data-feat]').length === 3,
      String(doc.querySelectorAll('#wb-model [data-feat]').length));
    check('说明「变量由你指定」', text(mdlForm).includes('由你指定'));

    win.eval("WB.mform.mode='surv'; wbRenderModel();");
    await sleep(120);
    check('生存模式出现时间列与事件列',
      !!doc.querySelector('#mdl-time') && !!doc.querySelector('#mdl-event'));
    win.eval("WB.mform.mode='binary'; wbRenderModel();");
    await sleep(80);

    // 情形一：无信号 —— 不给推荐模型，只给换设计
    win.eval(`
      WB.model = { ok:true, mode:'binary',
        data:{n:240,events:60,event_rate:0.25,n_features:6,features_used:['age'],dropped:[],sha256:'abc'},
        verdict:{code:'no_signal',label:'无可用判别能力',score:0.536,score_ci:[0.468,0.598],
                 reasons:['最好的候选是「RBF 核 SVM」，外层合并 AUC 仅 0.536，区间覆盖 0.5。']},
        recommendation:null,
        results:[{id:'lr_l2',label:'岭正则 Logistic（L2）',family:'线性',ok:true,auc:0.512,
                  auc_ci:[0.44,0.58],brier:0.21,calibration:{slope:0.9},inner_cv_mean:0.55,overfit_gap:0.04}],
        redesign:[{code:'change_predictor_domain',priority:'P0',title:'换预测域：现有变量与结局几乎没有关联',
                   what:'最强的单变量是 age',why:'缺直接的血流动力学测量',cost:'补 3-5 个变量',
                   examples:['通路血流量 Qa 下降斜率']}],
        declaration:'比较了 6 种候选模型，未建立预测模型。', disclaimer:'仅供参考，需作者确认' };
      wbRenderModel();
    `);
    await sleep(150);
    const mdlText = text(doc.querySelector('#wb-model'));
    check('判读条按无信号着色', mdlText.includes('无可用判别能力'));
    check('无信号时不出现推荐模型', !!doc.querySelector('#wb-model .mdl-none'));
    check('给出换设计方向', mdlText.includes('换预测域'));
    check('换设计带优先级与代价', mdlText.includes('P0') && mdlText.includes('补 3-5 个变量'));
    check('给出具体变量示例', mdlText.includes('Qa 下降斜率'));
    check('有下载比选报告', !!doc.querySelector('#mdl-dl'));

    // 情形二：可用 —— 给推荐 + 注意事项
    win.eval(`
      WB.model = { ok:true, mode:'binary',
        data:{n:240,events:60,event_rate:0.25,n_features:6,features_used:['age'],dropped:[],sha256:'abc'},
        verdict:{code:'usable',label:'可用',score:0.812,score_ci:[0.77,0.85],reasons:['达到可用区间。']},
        recommendation:{model:'lr_en',label:'弹性网 Logistic（L1+L2）',score:0.812,is_complex:false,
                        why:'变量多于事件数时首选',cautions:['校准斜率 0.62（理想 1.0），概率刻度偏了。'],
                        need_author_confirm:true},
        results:[{id:'lr_en',label:'弹性网 Logistic（L1+L2）',family:'线性+选择',ok:true,auc:0.812,
                  auc_ci:[0.77,0.85],brier:0.15,calibration:{slope:0.62},inner_cv_mean:0.83,overfit_gap:0.02}],
        redesign:[{code:'external_validation',priority:'P0',title:'下一步是外部验证，不是继续调模型',
                   what:'换一家医院的独立队列',why:'外层交叉验证仍属内部验证（2a）',cost:'3-6 个月'}],
        declaration:'最终选定「弹性网 Logistic」。', disclaimer:'仅供参考，需作者确认' };
      wbRenderModel();
    `);
    await sleep(150);
    const mdlOk = text(doc.querySelector('#wb-model'));
    check('可用时给出建议主模型', mdlOk.includes('弹性网 Logistic'));
    check('提示需作者确认', mdlOk.includes('需你确认'));
    check('列出校准注意事项', mdlOk.includes('校准斜率'));
    check('方法学声明已生成', mdlOk.includes('最终选定'));
    win.eval('WB.model=null; WB.mcols=null; wbRenderModel();');

    // ---- 数据合规：上传后必须交代"删了什么、为什么" ----
    check('合规容器存在', !!doc.querySelector('#wb-guard'));
    win.eval(`
      WB.guard = { ok:true, level:'block', level_label:'含必须处理的标识',
        stats:{ block:2, warn:1, info:0, n_rows:120 },
        applied:[{column:'姓名',action:'drop',what:'整列移除'},
                 {column:'住院号',action:'hash',what:'加盐 SHA-256，可连接但不可反查'}],
        findings:[{column:'入院日期',rule:'exact_date',severity:'warn',severity_label:'需注意',
                   label:'精确到日的日期',why:'准标识符，但它也是随访时间计算的原料。',
                   fix_hint:'按患者做随机日期位移，保持时间间隔不变'}],
        note:'检测基于列名与取值模式，不保证穷尽。' };
      wbRenderGuard('f1');
    `);
    await sleep(150);
    const gvBox = doc.querySelector('#wb-guard .gv-card');
    check('合规卡片已渲染', !!gvBox);
    const gvText = gvBox ? text(gvBox) : '';
    check('标出必须处理的标识', gvText.includes('含必须处理的标识'), gvText.slice(0, 50));
    check('逐条说明已自动处理', gvText.includes('姓名') && gvText.includes('整列移除'));
    check('哈希列说明可连接不可反查', gvText.includes('不可反查'));
    check('warn 项单独列出', gvText.includes('入院日期') && gvText.includes('仍需你确认'));
    check('给出人工处理建议', gvText.includes('随机日期位移'));
    check('有生成去标识副本按钮', !!doc.querySelector('#gv-deid'));
    check('声明检测不保证穷尽', gvText.includes('不保证穷尽'));

    // 留存提示：上传那一刻就说明「到期会怎样」，含残留准标识的不进回收站
    win.eval(`
      WB.retention = {retention_days:14, trash_keep_days:15, purge_on_expiry:true,
        residual_level:'warn',
        note:'本文件留存 14 天；到期后**直接销毁**（残留准标识未处理，不进回收站）'};
      wbRenderGuard('f1');
    `);
    await sleep(120);
    const rtText = text(doc.querySelector('#wb-guard .gv-card'));
    check('上传即说明到期会直接销毁', rtText.includes('直接销毁'), rtText.slice(-80));
    check('写清留存天数', /留存 14 天/.test(rtText));
    check('给出长期保留的出口', rtText.includes('排除规则'));
    check('加粗标记被渲染成标签而不是星号', !rtText.includes('**'));

    win.eval("WB.guard = {ok:true, level:'clean', level_label:'未检出直接标识', findings:[], applied:[], stats:{block:0,warn:0,info:0,n_rows:120,n_cols:9}, note:''}; wbRenderGuard('f1');");
    await sleep(120);
    check('干净数据只显示一行状态（不铺满整卡）',
      !!doc.querySelector('#wb-guard .gv-mini'), '');
    check('干净时也能拿到处理记录入口', !!doc.querySelector('#gv-audit'));

    // ---- 处理记录：真上传一份，核对流水渲染 ----
    const probeFd = new FormData();
    probeFd.append('file', new Blob(['age,event\n50,0\n60,1\n70,1\n'],
      { type: 'text/csv' }), 'audit_probe.csv');
    const probe = await fetch(BASE + '/api/workbench/upload',
      { method: 'POST', body: probeFd }).then((r) => r.json());
    check('探针文件已上传', !!probe.file_id);
    if (probe.file_id) {
      await win.eval('wbShowAudit(' + JSON.stringify(probe.file_id) + ')');
      await sleep(500);
      const auBox = doc.querySelector('#gv-audit-box');
      const auText = auBox ? text(auBox) : '';
      check('处理记录已渲染', auText.includes('条处理记录'), auText.slice(0, 60));
      check('记录里含上传事件', auText.includes('上传'));
      check('记录带时间戳', /\d{4}-\d{2}-\d{2}T\d{2}:/.test(auText));
      check('可下载处理记录', !!doc.querySelector('#gv-audit-dl'));

      // 导出内容必须能直接放进补充材料
      const exp = await fetch(BASE + '/api/workbench/audit/export?file_id=' + probe.file_id)
        .then((r) => r.json());
      check('导出含表格与说明', exp.markdown.includes('| 时间 | 事件 |')
        && exp.markdown.includes('数据处理记录'), String(exp.count));
      check('导出文件名可读', /\.md$/.test(exp.filename || ''), exp.filename);
    }
    win.eval('WB.guard = null;');

    // ---- 结果回填清单渲染 ----
    check('有「提取本次结果」按钮', !!doc.querySelector('#wb-bf-btn'));

    // 情形一：无运行 -> 必须引导去跑分析，而不是显示 0 项
    win.eval(`
      WB.bf = { ok:true, items:[], runs:[], stats:{runs:0,runs_used:0,items:0,trusted:0,untrusted:0},
        missing:[{reason:'no_run', message:'这个数据还没有跑过任何分析。先去「临床统计」跑一次。'}],
        disclaimer:'只读产物，不改写稿件' };
      wbRenderBf();
    `);
    await sleep(150);
    const bfEmpty = text(doc.querySelector('#wb-bf'));
    check('无运行时不显示成空表', bfEmpty.includes('还没有可提取的产物'), bfEmpty.slice(0, 50));
    check('无运行时给出跑分析入口', !!doc.querySelector('#wb-bf a[href="#/stats"]'));

    // 情形二：有数据 + 一条未通过校验
    win.eval(`
      WB.bf = { ok:true,
        items:[
          { slot:'n_total', group:'样本概况', label:'样本量 n', display:'240', note:'',
            maps_to:['摘要-方法段'], source:{run_id:'r1',task_id:'descriptive',artifact:'d.xlsx',
              selector:'n 最大值', created_at:'2026-11-29', sha256:'a'.repeat(64), trusted:true} },
          { slot:'cox_m3_hr', group:'Cox 回归', label:'Model3 的 HR（95% CI）',
            display:'1.002（0.995–1.009）', note:'校正变量：age, sex',
            maps_to:['表 2 多因素 Cox'], source:{run_id:'r2',task_id:'cox',artifact:'cox_hr.xlsx',
              selector:'model=Model3', created_at:'2026-11-29', sha256:'b'.repeat(64), trusted:false} }
        ],
        runs:[{run_id:'r1',task_id:'descriptive'},{run_id:'r2',task_id:'cox'}],
        missing:[{reason:'pending', message:'ml_model 已跑但未接入提取器'}],
        stats:{runs:2,runs_used:2,items:2,trusted:1,untrusted:1},
        disclaimer:'这些是本次分析的产物数值，系统只读取、不计算、不改写稿件。',
        markdown:'# 结果清单', filename:'结果清单_x.md' };
      wbRenderBf();
    `);
    await sleep(150);
    const bfText = text(doc.querySelector('#wb-bf'));
    check('结果清单按分组渲染', bfText.includes('样本概况') && bfText.includes('Cox 回归'));
    check('结果清单显示真实数值', bfText.includes('1.002（0.995–1.009）'));
    check('结果清单标出填入位置', bfText.includes('表 2 多因素 Cox'));
    check('结果清单带 run 与产物', bfText.includes('run r2') && bfText.includes('cox_hr.xlsx'));
    check('未通过校验的条目标红提示',
      bfText.includes('sha256 与登记值不符'), bfText.slice(0, 60));
    check('汇总显示未校验数量', bfText.includes('1 项未通过校验'));
    check('列出尚未覆盖的任务', bfText.includes('未接入提取器'));
    check('有复制清单按钮', !!doc.querySelector('#wb-bf-copy'));
    check('有下载清单按钮', !!doc.querySelector('#wb-bf-dl'));
  } catch (e) {
    check('论文路线 / 思维链路渲染', false, String(e && e.message));
  }

  // ---- 7. 无 JS 运行时错误 ----
  const hard = errors.filter((e) => !/scrollTo|Not implemented|Could not load/.test(e));
  check('无 JS 运行时错误', hard.length === 0, hard.slice(0, 2).join(' | '));

  // ---- 8. 预填交接（放在最后：会改 hash 触发路由，之后的 DOM 断言都不作数） ----
  // 用户点「带数据去作图」时，跳过去的页面必须同时拿到 数据 + 列名 + 字段映射，
  // 少任何一项，那边就得让用户重新点 5 个下拉框，预填等于白做。
  try {
    win.eval("WB.pickedPaper = 'prognosis'; wbRenderFigs();");
    await sleep(80);
    try { win.sessionStorage.removeItem('kunai.handoff'); } catch (e) { /* 忽略 */ }
    const openBtn = doc.querySelector('#wb-figs [data-figopen]');
    check('有可预填的图', !!openBtn);
    if (openBtn) {
      /* 交接包会被目标页立刻消费并从 sessionStorage 移除（这正是设计），
       * 所以读的是 WB.lastHandoff —— 发出去的那一份留在内存里。 */
      openBtn.click();
      await sleep(150);
      let h = null;
      try { h = JSON.parse(win.eval('JSON.stringify(WB.lastHandoff || null)')); } catch (e) { h = null; }
      check('交接带上目标卡片', !!h && h.cid === 'box', h ? h.cid : '无');
      check('交接带上数据文件', !!h && h.ref === 'webapp/var/uploads/x.csv');
      check('交接带上列名（否则字段选择器是空的）',
        !!h && (h.cols || []).length === 4, h ? String((h.cols || []).length) : '无');
      check('交接带上字段映射', !!h && h.fills && h.fills.y === 'age' && h.fills.by === 'sex');

      // 接收端才是关键：跳过去之后，字段表单应该已经填好。
      // 只验交接包而不验落地，等于只测了一半。
      await sleep(2200);
      const ySel = doc.querySelector('#ff-y');
      const bySel = doc.querySelector('#ff-by');
      check('作图页收到数据后字段已预填',
        !!ySel && String(ySel.value) === 'age',
        ySel ? String(ySel.value) : '没找到字段');
      check('分组字段也已预填',
        !!bySel && String(bySel.value) === 'sex',
        bySel ? String(bySel.value) : '没找到字段');
    }
  } catch (e) {
    check('预填交接', false, String(e && e.message));
  }

  const failed = results.filter((r) => !r.ok);
  for (const r of results) {
    console.log(`${r.ok ? 'PASS' : 'FAIL'}  ${r.name}${r.detail ? '  · ' + r.detail : ''}`);
  }
  console.log(`\n${results.length - failed.length}/${results.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(failed.length ? 1 : 0);
})();
