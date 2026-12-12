"""论文类型问答库：把「这个平台能写哪类论文」变成可查的能力索引。

为什么需要这一层
----------------
能力清单（``kunai-std list``）是按**方法**组织的：table1、cox_reg、nma……
但临床医生开口问的是**论文**：「我有一批血透病人的随访数据，能不能发一篇预测通路失功的文章？」

两者之间隔着一层映射：论文类型 → 方法组合 → 本库入口 → 数据前提 → 已知缺口。
这一层不写下来，每次都要靠人重新翻译一遍；写进文档又会随代码漂移。
所以放在代码里：``PAPER_TYPES`` 是唯一事实源，``docs/PAPER_TYPES.md`` 由它生成，
``kunai-std ask "..."`` 直接查。

状态口径
--------
* ``full``    端到端可做：数据进、表图出，能直接写进论文
* ``partial`` 主体可做，但有一到两处需 R 复核或人工补
* ``none``    做不了，写清原因与替代路径，避免用户白跑

问句怎么用
----------
``match_question`` 用「关键词命中 + 问句字面重叠」打分，不依赖分词库。
它只负责把问题**路由**到正确的论文类型，然后由人确认参数；
不做意图猜测，也不假装能理解所有说法。
"""
from __future__ import annotations

from dataclasses import dataclass, field

STATUS_CN = {"full": "可做", "partial": "部分可做", "none": "暂不可做"}


@dataclass
class PaperType:
    """一类论文的完整画像。"""

    key: str
    name: str
    status: str
    entry: list[str]
    cli: str
    data_need: str
    note: str = ""
    gap: str = ""
    reproduce: str = ""          # 复现这篇论文的步骤链（数据进 → 表图出）
    keywords: list[str] = field(default_factory=list)
    questions: list[str] = field(default_factory=list)

    def to_row(self) -> dict:
        return {
            "编号": self.key,
            "论文类型": self.name,
            "能否实现": STATUS_CN.get(self.status, self.status),
            "数据前提": self.data_need,
            "本库入口": "、".join(self.entry),
            "复现路径": self.reproduce or "—",
            "缺口/注意": self.gap or "—",
        }


#: 知识库（ima「临床科研」10470 条）里出现过的研究类型，逐类给结论。
#: 判断依据是 kunai_std 的真实入口，不是"理论上可以"。
PAPER_TYPES: list[PaperType] = [
    PaperType(
        key="descriptive",
        name="描述性研究 / 基线特征论文",
        status="full",
        entry=["stats.describe", "stats.table1", "stats.three_line"],
        cli="python -m kunai_std stats table1 --data 数据.csv --group 分组 --export word",
        data_need="一张宽表：分组列 + 若干定量/分类变量",
        note="正态/偏态/软件检验三选一，输出规范三线表（Word/HTML/CSV）",
        keywords=["基线表", "table1", "描述统计", "三线表", "正态性", "基线特征", "一般资料"],
        questions=[
            "我有一批病人的一般资料，想做基线特征表，怎么一键出三线表？",
            "怎么判断连续变量用均数±标准差还是中位数和四分位数？",
            "基线表要报 P 值还是 SMD？审稿人问起来怎么解释？",
            "三线表能直接导出成 Word 吗？",
        ],
    ),
    PaperType(
        key="cross_sectional",
        name="横断面关联研究",
        status="full",
        entry=["stats.correlate", "stats.linear", "stats.logistic", "stats.trend"],
        cli="python -m kunai_std stats logistic_adjust --data 数据.csv --y 结局 --x 暴露 --adjust 年龄,性别",
        data_need="单时点测量的暴露与结局，含协变量",
        note="校正混杂用三模型递进；连续暴露可加 RCS 看形状",
        keywords=["横断面", "现况调查", "关联", "危险因素", "患病率", "相关性分析"],
        questions=[
            "横断面数据想找某个指标和疾病的相关性，该用相关还是回归？",
            "横断面研究能说因果吗？审稿人会不会卡这条？",
            "连续型暴露和结局的关系可能是 U 型，怎么检验？",
            "多个指标一起分析，P 值要做多重比较校正吗？",
        ],
    ),
    PaperType(
        key="case_control",
        name="病例对照研究（含巢式病例对照）",
        status="full",
        entry=["stats.logistic", "stats.psm", "stats.uni_multivar", "stats.samplesize"],
        cli="python -m kunai_std stats uni_multivar --data 数据.csv --y 结局 --x 暴露,协变量 --family logistic",
        data_need="结局 0/1 + 暴露 + 协变量；配对设计另给配对 ID",
        note="配对数据用条件 logistic；病例对照样本量用 case_control 公式",
        keywords=["病例对照", "巢式病例对照", "配对", "OR", "1:1匹配", "危险因素筛选"],
        questions=[
            "病例对照研究算 OR，需要报哪些校正后的模型？",
            "1:1 配对的病例对照数据，能用普通 logistic 吗？",
            "巢式病例对照和普通病例对照在统计上差在哪？",
            "病例对照研究怎么估算需要多少样本？",
        ],
    ),
    PaperType(
        key="cohort",
        name="队列研究（回顾性/前瞻性）",
        status="full",
        entry=["stats.survival", "stats.cox_reg", "stats.km", "stats.cox_adjust"],
        cli="python -m kunai_std stats cox_adjust --data 数据.csv --time 随访月 --event 结局 --x 暴露 --adjust 年龄,性别",
        data_need="随访时间 + 事件指示（0/1）+ 暴露与协变量",
        note="HR 报告前先做 PH 检验（stats.zph）；竞争事件用 competing",
        keywords=["队列研究", "随访", "生存分析", "HR", "Cox", "发病风险", "前瞻性", "回顾性"],
        questions=[
            "随访数据想算某因素的 HR，Cox 怎么跑？",
            "KM 曲线和 Cox 回归分别该放正文还是附图？",
            "比例风险假设不成立怎么办？",
            "随访有失访，能做到什么程度？",
        ],
    ),
    PaperType(
        key="rct",
        name="随机对照试验（含非劣效）",
        status="partial",
        entry=["stats.samplesize", "stats.test", "stats.change", "stats.prepost"],
        cli="python -m kunai_std stats change --data 数据.csv --group 分组 --baseline 基线 --followup 随访",
        data_need="分组 + 基线值 + 随访值（或仅随访值）",
        note="可算样本量、基线可比性、组内/组间差值、ANCOVA；CONSORT 流程图需人工",
        gap="整群随机与交叉设计的专门分析、期中分析与适应性设计未实现",
        keywords=["随机对照", "RCT", "试验", "干预", "对照组", "非劣效", "优效", "ANCOVA"],
        questions=[
            "两组干预前后都有数据，该用差值 t 检验还是 ANCOVA？",
            "非劣效试验的样本量和边界怎么定？",
            "随机对照试验的基线表要不要做统计学检验？",
            "临床试验的 CONSORT 流程图平台能画吗？",
        ],
    ),
    PaperType(
        key="diagnostic",
        name="诊断准确性研究",
        status="full",
        entry=["stats.diagnostic", "stats.agreement", "stats.roc（pred_val）"],
        cli="python -m kunai_std stats diagnostic --data 数据.csv --gold 金标准 --test 待评价指标",
        data_need="金标准 0/1 + 待评价指标（连续或分类）",
        note="DeLong AUC、最佳切点（约登）、敏感度/特异度/似然比/预测值齐备",
        gap="无金标准场景（潜类别模型）未实现",
        keywords=["诊断试验", "敏感度", "特异度", "ROC", "AUC", "切点", "似然比", "一致性", "Kappa"],
        questions=[
            "新指标和金标准比，AUC、敏感度、特异度怎么一起算？",
            "两个指标的 AUC 有没有差异，怎么检验？",
            "诊断切点用约登指数还是固定临床阈值？",
            "两种检查方法的一致性怎么报？",
        ],
    ),
    PaperType(
        key="prediction",
        name="临床预测模型（开发+验证）",
        status="full",
        entry=["stats.pred_flow", "stats.pred_val", "stats.nri", "stats.nomogram_ex"],
        cli="python -m kunai_std stats predflow --data 数据.csv --y 结局 --xs 年龄,性别,BMI --ratio 0.6 --test-ratio 0.2",
        data_need="结局 0/1 + 候选预测变量（建议 ≥10 事件/变量）",
        note="五页签全流程：拆分→两集比较→筛变量→建模→评价，三集 AUC 顺序硬校验",
        gap="TRIPOD+AI 清单核查未自动化；外部验证需自备另一中心数据",
        keywords=["预测模型", "预测", "风险预测", "列线图", "nomogram", "校准", "DCA", "决策曲线",
                  "AUC", "训练集验证集", "TRIPOD"],
        questions=[
            "想做一个术后并发症的预测模型，从拆分数据到列线图怎么走？",
            "训练集、测试集、验证集到底怎么分？比例多少合理？",
            "测试集 AUC 比训练集还高，是不是哪里错了？",
            "校准曲线和决策曲线分别说明什么？",
            "预测模型要发 SCI，需要报哪些指标才够？",
        ],
    ),
    PaperType(
        key="prognostic",
        name="预后模型 / 风险评分（生存结局）",
        status="full",
        entry=["stats.cox_pred_flow", "stats.surveval", "stats.nomogram_cox"],
        cli="python -m kunai_std stats coxflow --data 数据.csv --time 随访月 --event 结局 --xs 年龄,分期",
        data_need="随访时间 + 事件 + 候选变量",
        note="C-index、时间依赖 AUC、生存校准、生存 DCA、风险分层 KM 一次给全",
        keywords=["预后模型", "生存预测", "C-index", "时间依赖AUC", "风险评分", "列线图", "风险分层"],
        questions=[
            "想预测患者 1/3/5 年生存率并做列线图，怎么实现？",
            "C-index 和 AUC 有什么区别，该报哪个？",
            "预后模型的外部验证只有一家医院的数据够吗？",
            "怎么把患者分成高低危两组画 KM？",
        ],
    ),
    PaperType(
        key="subgroup",
        name="亚组分析与交互作用",
        status="full",
        entry=["stats.subgroup"],
        cli="python -m kunai_std stats subgroup --data 数据.csv --y 结局 --x 暴露 --subgroups 性别,分期",
        data_need="暴露 + 结局 + 若干分类亚组变量",
        note="给协变量时同时出未校正与校正两套结果 + 两张森林图",
        keywords=["亚组分析", "交互作用", "森林图", "分层分析", "P for interaction"],
        questions=[
            "亚组分析要报交互 P 还是各亚组内的 P？",
            "森林图能不能同时给未校正和校正后的两套？",
            "亚组里某一层样本很少，还能估吗？",
            "亚组分析算不算多重比较，需要校正吗？",
        ],
    ),
    PaperType(
        key="dose_response",
        name="剂量-反应关系（RCS / 阈值效应）",
        status="full",
        entry=["stats.trend（RCS）", "stats.threshold"],
        cli="python -m kunai_std stats trend --data 数据.csv --y 结局 --x 指标 --knots auto",
        data_need="连续暴露 + 结局（线性/logistic/cox 皆可）",
        note="节点数可按 AIC/BIC 自动选；阈值另给 Bootstrap 切点 CI 与 LOESS 平滑",
        keywords=["RCS", "限制性立方样条", "剂量反应", "非线性", "阈值效应", "拐点", "平滑曲线"],
        questions=[
            "连续指标和死亡风险可能是非线性，RCS 怎么设节点？",
            "RCS 的非线性 P 值是怎么算出来的？",
            "拐点在哪、置信区间怎么给？",
            "RCS 和分段回归该选哪个？",
        ],
    ),
    PaperType(
        key="mediation",
        name="中介效应分析",
        status="full",
        entry=["stats.mediation"],
        cli="python -m kunai_std stats mediation --data 数据.csv --y 结局 --x 暴露 --m 中介",
        data_need="暴露 + 中介 + 结局（+ 协变量）",
        note="Sobel + Bootstrap；输出暴露→中介、暴露→结局、暴露+中介→结局三张回归表",
        gap="生存结局的中介（logHR 不可加）未实现，需 AFT 或反事实框架",
        keywords=["中介", "间接效应", "ACME", "中介比例", "中介通路", "中介变量"],
        questions=[
            "想证明某指标是通过炎症因子影响预后的，中介分析怎么做？",
            "中介比例 30% 怎么解释？能说「30% 由它介导」吗？",
            "二分类结局能做中介分析吗？",
            "Bootstrap 要抽多少次？结果怎么报？",
        ],
    ),
    PaperType(
        key="meta",
        name="Meta 分析（成对合并）",
        status="full",
        entry=["stats.meta", "stats.meta_bias", "stats.meta_sens"],
        cli="python -m kunai_std stats meta --data 研究.csv --effect effect --se se",
        data_need="每行一个研究的效应值与标准误（或 2×2 表）",
        note="固定/随机效应、I²、森林图、漏斗图、Egger/Begg、剪补、逐一剔除、亚组",
        gap="文献检索、去重、PRISMA 流程、RoB 风险偏倚评估需人工/其他工具",
        keywords=["meta分析", "荟萃分析", "系统评价", "异质性", "I2", "漏斗图", "发表偏倚", "森林图"],
        questions=[
            "合并多个研究的 OR，随机效应还是固定效应？",
            "I² 80% 怎么办？亚组和敏感性分析怎么写？",
            "漏斗图不对称就是发表偏倚吗？",
            "研究只有 6 篇，Egger 检验还有意义吗？",
        ],
    ),
    PaperType(
        key="nma",
        name="网状 Meta 分析",
        status="full",
        entry=["stats.nma"],
        cli="python -m kunai_std stats nma --data 对比数据.csv --measure OR",
        data_need="study, treat1, treat2, effect, se（一行一个对比）",
        note="GLS 估计、设计分解一致性、节点拆分、SUCRA、网络图；多臂研究按复合对称建 V",
        gap="贝叶斯 MCMC 实现（需 R gemtc/JAGS）未内置，频率学派结果为主",
        keywords=["网状meta", "NMA", "间接比较", "SUCRA", "节点拆分", "一致性", "排序概率"],
        questions=[
            "三种术式两两比较的研究都有，能做网状 Meta 吗？",
            "SUCRA 排序第一就能说这个方案最好吗？",
            "网状 Meta 的一致性怎么检验？",
            "有的研究是三臂的，协方差怎么处理？",
        ],
    ),
    PaperType(
        key="mr",
        name="孟德尔随机化",
        status="full",
        entry=["causal.mr", "causal.mr_methods", "causal.mr_egger", "causal.mr_mvmr"],
        cli="python -m kunai_std causal mr --exposure 暴露GWAS.csv --outcome 结局GWAS.csv",
        data_need="暴露与结局的 GWAS 汇总统计（SNP、beta、se、等位基因）",
        note="IVW（含 Q 与 I²）、MR-Egger、加权中位数、MVMR、等位基因对齐、单样本 MR",
        gap="GWAS 数据获取、LD clumping、Steiger 方向性检验需外部工具",
        keywords=["孟德尔随机化", "MR", "IVW", "工具变量", "多效性", "GWAS", "因果推断"],
        questions=[
            "两样本孟德尔随机化，IVW 和 MR-Egger 结果不一致怎么解释？",
            "等位基因方向对不上，会不会算反？",
            "多效性怎么检验？Egger 截距有意义吗？",
            "能不能做多变量 MR 校正另一个性状？",
        ],
    ),
    PaperType(
        key="public_db",
        name="公共数据库二次分析（NHANES/CHARLS/GBD）",
        status="full",
        entry=["datasets（读取/合并/权重）", "stats.survey", "stats.cox_adjust"],
        cli="python -m kunai_std stats survey --data nhanes.csv --vars RIDAGEYR --weight WTMEC2YR --strata SDMVSTRA --psu SDMVPSU",
        data_need="官方 XPT/CSV/DTA 文件 + 权重、分层、PSU 变量",
        note="多周期权重自动除周期数；WTMEC2YR 与问卷变量错配会告警",
        gap="GBD 的 Joinpoint/APC/BAPC/分解分析未实现；仅做读取、筛选、长转宽与描述",
        keywords=["NHANES", "CHARLS", "GBD", "SEER", "公共数据库", "加权", "复杂抽样", "二次分析"],
        questions=[
            "NHANES 多个周期合并，权重怎么处理？",
            "用 NHANES 做队列研究，有什么坑？",
            "GBD 数据想算年龄标化率和趋势，平台能做吗？",
            "复杂抽样数据不做加权会怎样？",
        ],
    ),
    PaperType(
        key="trajectory",
        name="纵向轨迹分析（GBTM/LCGA）",
        status="full",
        entry=["stats.trajectory", "longitudinal.trajectory"],
        cli="python -m kunai_std stats trajectory --data 长表.csv --y 评分 --time 随访月 --subject 患者编号 --k 2,3,4",
        data_need="长表：个体 ID + 时间 + 重复测量值",
        note="LCGA（组内无随机效应）；BIC/AIC/熵/AvePP/最小组占比共同定组数",
        gap="带随机斜率的 GBTM 需 R traj/lcmm，本库给 LCGA 与 R 复核脚本",
        keywords=["轨迹", "GBTM", "LCGA", "纵向", "分组轨迹", "发展轨迹", "潜类别"],
        questions=[
            "患者评分随访四次，想分几种变化轨迹，怎么定组数？",
            "轨迹分析一定要用 GBTM 吗？LCGA 差在哪？",
            "每组至少要有多少人？只有 60 人的小组能留吗？",
            "轨迹分组后想比较组间生存，可以吗？",
        ],
    ),
    PaperType(
        key="dynamic_pred",
        name="动态预测（患者—次/landmark）",
        status="full",
        entry=["dynamic.build_patient_visit", "dynamic.dynamic_eval", "dynamic.multi_definition"],
        cli="python -m kunai_std dynamic panel --data 长表.csv --id 患者 --time 次序 --features sbp,ufr --outcome IDH",
        data_need="长表：患者 ID + 次序/时间 + 每次测量值 + 当次结局",
        note="窗口特征严格 shift(1) 防泄漏；时间验证、滚动重训、动态 AUC 漂移、多定义稳健性",
        gap="经典 landmark 法的多时点联合建模未封装为单独函数；联合模型仅两步法 + R JM 脚本",
        keywords=["动态预测", "患者-次", "预警", "滑动窗口", "时间验证", "模型更新", "landmark"],
        questions=[
            "每次透析都要预测会不会低血压，样本单位怎么定？",
            "用当次血压预测当次低血压，AUC 0.95 正常吗？",
            "模型上线半年后还准不准，怎么验证？",
            "同一个结局有几种定义，结论不一致怎么办？",
        ],
    ),
    PaperType(
        key="radiomics",
        name="影像组学研究",
        status="full",
        entry=["radiomics.pipeline", "radiomics.select", "radiomics.model", "radiomics.report"],
        cli="python -m kunai_std radiomics run --root 数据根目录 --out 产物目录",
        data_need="影像（NIfTI/DICOM）+ ROI 掩膜 + 临床标签",
        note="step0–step6 全流程：预处理→ROI→提取→ICC/方差/相关/Lasso→建模→报告",
        gap="特征提取以自实现 firstorder/shape/glcm 为主，完整 IBSI 特征集需 pyradiomics",
        keywords=["影像组学", "radiomics", "特征提取", "瘤周", "生境", "ICC", "组学标签"],
        questions=[
            "CT 影像想做影像组学预测疗效，流程是什么样的？",
            "一千多个特征怎么降到十几个？",
            "瘤内和瘤周都要，怎么定义环状区域？",
            "多中心数据扫描参数不同，需要先做什么？",
        ],
    ),
    PaperType(
        key="dl_imaging",
        name="深度学习影像研究（分类/分割/迁移）",
        status="partial",
        entry=["dl.train", "dl.features", "dl.gradcam", "dl.seg_train"],
        cli="python -m kunai_std dl train --data 图像目录 --epochs 30",
        data_need="按类别分目录的图像；分割需影像+掩膜配对",
        note="迁移学习、Grad-CAM、2D U-Net、分割指标；NPU/CUDA 自适应",
        gap="需 torch/GPU；原创网络架构、自监督预训练、3D 大模型训练未封装",
        keywords=["深度学习", "CNN", "迁移学习", "Grad-CAM", "图像分类", "分割", "U-Net", "ResNet"],
        questions=[
            "几百张 CT 切片能训练 CNN 吗？会不会过拟合？",
            "迁移学习和从头训练差多少？",
            "模型说是看着病灶判断的，怎么可视化证据？",
            "分割的 Dice 和 HD95 怎么算？",
        ],
    ),
    PaperType(
        key="tcm_objective",
        name="中医四诊客观化（舌/脉/面）",
        status="full",
        entry=["tcm.tongue", "tcm.pulse", "tcm.syndrome", "tcm.constitution"],
        cli="python -m kunai_std tcm tongue --image 舌图.png",
        data_need="舌/面图像、脉波信号、证候评分表",
        note="Lab 色彩、纹理熵、光泽；脉波上升时间/谐波比/重搏波；九种体质转化分",
        gap="原始采集设备标定（光源、白平衡）需人工控制，算法不能替代",
        keywords=["舌象", "脉象", "面色", "四诊", "证候", "体质", "客观化"],
        questions=[
            "舌图能自动算出苔色苔质的量化指标吗？",
            "脉波信号怎么提取有生理意义的特征？",
            "中医体质问卷的转化分怎么算？",
            "舌象分类论文，样本量至少要多少张？",
        ],
    ),
    PaperType(
        key="omics",
        name="组学下游分析（转录组/预后签名）",
        status="partial",
        entry=["omics.deg", "omics.wgcna", "omics.enrich", "omics.gsea", "omics.signature"],
        cli="python -m kunai_std omics deg --expr 表达矩阵.csv --group 分组.csv",
        data_need="已标准化的表达矩阵 + 分组/生存信息",
        note="差异表达、WGCNA、ORA/GSEA（内置基因集，离线可用）、预后签名",
        gap="上游（FASTQ/BAM/单细胞 h5ad/甲基化 IDAT/CNV）未实现；免疫浸润仅 ssGSEA 打分",
        keywords=["生信", "转录组", "差异表达", "WGCNA", "富集分析", "GSEA", "预后签名", "TCGA", "GEO"],
        questions=[
            "GEO 下载的表达矩阵，差异分析和富集怎么跑？",
            "WGCNA 找关键模块，和临床性状怎么关联？",
            "LASSO 建预后签名，C-index 0.68 算好吗？",
            "单细胞数据平台能处理吗？",
        ],
    ),
    PaperType(
        key="scale",
        name="量表编制与信效度",
        status="full",
        entry=["stats.scale", "stats.reliability"],
        cli="python -m kunai_std stats reliability --data 量表.csv --items Q1-Q20",
        data_need="条目级数据（每行一人，每列一个条目）",
        note="α、条目-总分相关、EFA（平行分析+旋转）、CFA（拟合指标/CR/AVE）",
        gap="序数 CFA（WLSMV）、多组测量等价、CLPM 需 R lavaan（r_advanced 可调）",
        keywords=["量表", "信度", "效度", "Cronbach", "探索性因子", "验证性因子", "EFA", "CFA", "问卷"],
        questions=[
            "自编量表 20 个条目，先做 EFA 还是 CFA？",
            "Cronbach α 0.65 能发吗？怎么提高？",
            "CFA 拟合指标看哪几个，标准是什么？",
            "量表要做跨性别测量等价，平台支持吗？",
        ],
    ),
    PaperType(
        key="tcm_mining",
        name="中医证候/方剂数据挖掘",
        status="full",
        entry=["stats.cluster", "stats.correlate", "viz.network", "viz.sankey"],
        cli="python -m kunai_std stats cluster --data 处方.csv --vars 药1,药2,药3",
        data_need="处方/症状矩阵（0-1 或频次）",
        note="频次、聚类、关联、复杂网络、桑基图；证候分类可接 ml",
        gap="专业中医术语规范化、同义词合并需人工或词典；关联规则无专用 Apriori（可用共现+支持度替代）",
        keywords=["数据挖掘", "用药规律", "证候", "方剂", "频次分析", "聚类", "关联规则", "复杂网络"],
        questions=[
            "300 首处方想找用药规律，频次、聚类、关联怎么排？",
            "证候四分类做出来，怎么解释各类的临床意义？",
            "药对关联用什么指标，支持度还是 lift？",
            "名医医案的数据挖掘论文，统计部分怎么写？",
        ],
    ),
    PaperType(
        key="spectra_drug",
        name="光谱分析 / 药物信息学",
        status="full",
        entry=["spectra.plsr", "spectra.pretreat", "drug.qsar", "drug.network"],
        cli="python -m kunai_std spectra plsr --matrix 光谱.csv --y 含量.csv",
        data_need="光谱矩阵 + 参考值；或 SMILES + 活性",
        note="SG/SNV/MSC 预处理、PLSR+VIP、指纹+Tanimoto、QSAR、靶点超几何富集",
        gap="分子对接、分子动力学、TCMSP 全靶点库未内置",
        keywords=["光谱", "近红外", "PLSR", "定量模型", "QSAR", "网络药理", "分子指纹", "Tanimoto"],
        questions=[
            "近红外光谱想建含量预测模型，预处理怎么选？",
            "PLSR 的 VIP 大于 1 是什么意思？",
            "网络药理学靶点富集平台能做吗？",
            "化合物相似性怎么算的？",
        ],
    ),
    PaperType(
        key="ml_explain",
        name="机器学习建模与可解释性",
        status="full",
        entry=["ml.train", "ml.evaluate", "ml.explain", "stats.pred_val（SHAP）"],
        cli="python -m kunai_std ml train --data 数据.csv --outcome 标签 --features 特征1,特征2",
        data_need="特征矩阵 + 标签；多中心需中心列",
        note="零依赖 logit 基线 + RF/XGB/LGBM；AUC/校准/SHAP/置换重要性；按中心留出验证",
        gap="图神经网络、Transformer 医学建模未封装；超参搜索规模有限",
        keywords=["机器学习", "XGBoost", "随机森林", "LightGBM", "SHAP", "特征重要性", "可解释"],
        questions=[
            "XGBoost 和 logistic 哪个更好，怎么比才公平？",
            "SHAP 图怎么看？能说明因果吗？",
            "多中心数据想留一个中心做外部验证，怎么切？",
            "样本只有 300 例，能做机器学习吗？",
        ],
    ),
    PaperType(
        key="rws",
        name="真实世界研究（PSM/IPTW/DID/ITS）",
        status="full",
        entry=["stats.psm_flow", "stats.psm_reg", "stats.psm_surv", "causal.iptw", "causal.did", "longitudinal.its"],
        cli="python -m kunai_std stats psmflow --data 数据.csv --treat 干预 --covariates 年龄,性别",
        data_need="处理/对照标识 + 协变量 + 结局（+ 时间）",
        note="PS 匹配（卡钳/最近邻）、SMD 均衡、IPTW、DID、ITS、E-value",
        gap="目标试验模拟（clone-censor-weight）、TMLE/LTMLE、阴性对照未实现",
        keywords=["真实世界", "RWS", "倾向性评分", "PSM", "IPTW", "DID", "中断时间序列", "混杂"],
        questions=[
            "回顾性数据比较两种治疗方案，PSM 怎么做才规范？",
            "匹配后样本少了很多，还能说明问题吗？",
            "PSM 和 IPTW 该用哪个？",
            "政策或流程改变前后的数据，怎么分析？",
        ],
    ),
    PaperType(
        key="survey",
        name="复杂抽样加权分析",
        status="full",
        entry=["stats.survey", "datasets.nhanes_design"],
        cli="python -m kunai_std stats survey --data 数据.csv --vars 指标 --weight 权重 --strata 分层 --psu PSU",
        data_need="权重 + 分层 + PSU 变量",
        note="Taylor 线性化；R survey 优先，缺 R 时 Python 兜底并说明差异",
        gap="多阶段抽样方差估计的极小子群处理需人工检查",
        keywords=["复杂抽样", "加权", "Taylor", "设计效应", "survey", "分层抽样", "整群抽样"],
        questions=[
            "复杂抽样数据的标准误为什么比普通算法大？",
            "权重变量选错会有什么后果？",
            "只有一个 PSU 的分层怎么处理？",
            "加权后还能做 logistic 回归吗？",
        ],
    ),
    PaperType(
        key="missing",
        name="缺失数据与多重插补",
        status="full",
        entry=["stats.missing"],
        cli="python -m kunai_std stats missing --data 数据.csv --m 20",
        data_need="含缺失的数据框",
        note="缺失模式、MICE 插补、Rubin 合并；R mice 可选",
        gap="纵向数据的插补未利用时间相关结构（按行独立）；需把相邻次值作为辅助变量",
        keywords=["缺失值", "多重插补", "MICE", "Rubin", "缺失模式", "完整病例分析"],
        questions=[
            "数据有 20% 缺失，直接删还是插补？",
            "多重插补要插几次？结果怎么合并？",
            "缺失不是随机的（MNAR）怎么办？",
            "插补后做回归，标准误要怎么处理？",
        ],
    ),
    PaperType(
        key="survival_adv",
        name="生存分析进阶（竞争风险/时依/分层）",
        status="full",
        entry=["stats.competing", "stats.zph", "stats.cox_tv", "stats.cox_strata", "stats.cgph"],
        cli="python -m kunai_std stats competing --data 数据.csv --time 时间 --status 状态",
        data_need="时间 + 多状态事件编码（0 删失/1 目标/2 竞争）",
        note="CIF、Fine-Gray sHR、竞争风险列线图、PH 检验、时依系数、分层 Cox、计数过程",
        gap="多状态模型（Markov 多状态）与 RMST 未实现",
        keywords=["竞争风险", "Fine-Gray", "CIF", "时依协变量", "分层Cox", "比例风险", "Schoenfeld"],
        questions=[
            "有竞争事件（如死于其他原因）时，普通 Cox 会偏吗？",
            "Fine-Gray 的 sHR 和 cause-specific HR 有什么区别？",
            "随访中某个指标反复测量，能做时依 Cox 吗？",
            "比例风险检验不通过，除了分时段还有什么办法？",
        ],
    ),
    PaperType(
        key="longitudinal_model",
        name="纵向/重复测量建模（LMM/GEE/GLMM）",
        status="full",
        entry=["longitudinal.lmm", "longitudinal.gee", "stats.mixed"],
        cli="python -m kunai_std stats mixed --data 长表.csv --y 指标 --time 时间 --subject ID",
        data_need="长表：ID + 时间 + 结局 + 协变量",
        note="随机截距/斜率、ICC、R²、LRT；GEE 给总体平均效应 + 稳健 SE",
        gap="GLMM（非高斯）与 Satterthwaite/KR 自由度需 R（r_advanced 可调）",
        keywords=["重复测量", "混合模型", "LMM", "GEE", "随机效应", "ICC", "纵向数据", "GLMM"],
        questions=[
            "同一病人多次测量，能用普通线性回归吗？",
            "混合模型和 GEE 结果不一样，该报哪个？",
            "随机截距和随机斜率怎么选？",
            "结局是二分类的重复测量，平台能做吗？",
        ],
    ),
    PaperType(
        key="case_report",
        name="病例报告 / 医案总结",
        status="partial",
        entry=["stats.describe", "stats.three_line", "viz"],
        cli="python -m kunai_std stats describe --data 病例.csv",
        data_need="病例级数据或文字病历",
        note="可做描述统计、图表、随访曲线；CARE 清单与叙事写作靠人",
        gap="病例报告的叙事结构、知情同意与 CARE 条目核查未自动化",
        keywords=["病例报告", "个案", "医案", "case report", "罕见病例", "随访报道"],
        questions=[
            "单病例报告需要做统计吗？",
            "一系列医案想总结疗效，能做什么分析？",
            "病例报告的 CARE 清单平台能核查吗？",
        ],
    ),
]


#: 复现路径：每类论文"从数据到表图"的实际步骤链。
#: 写这一列的目的，是让人拿到一篇论文能对着步骤走，而不是先读一遍源码。
_REPRODUCE: dict[str, str] = {
    "descriptive": "① 读入宽表 → ② 正态性四法并列 → ③ 分组描述（均数±SD / 中位数(IQR)）→ ④ 三线表导出",
    "cross_sectional": "① 相关矩阵 → ② 单因素回归 → ③ 三模型递进校正 → ④ RCS 看形状 → ⑤ E-value 敏感性",
    "case_control": "① 结局转 0/1 → ② 单因素 OR → ③ 多因素校正 → ④ 配对改条件 logistic → ⑤ 样本量回算",
    "cohort": "① KM 分层曲线 + log-rank → ② 单因素 Cox → ③ 多因素 Cox → ④ PH 检验 → ⑤ 不成立改时依/分层 Cox",
    "rct": "① 基线表 + SMD → ② 组内前后差值 → ③ 组间 ANCOVA → ④ 反应率/非劣效 CI",
    "diagnostic": "① 金标准对齐 → ② ROC + DeLong AUC → ③ 约登切点 → ④ 敏感度/特异度/似然比 → ⑤ 两指标 AUC 差异检验",
    "prediction": "① 6:2:2 分层拆分 → ② 两集基线 SMD → ③ 训练集单因素→多因素（EPV）→ ④ 建模+列线图 → ⑤ 三集 AUC/校准/DCA/NRI + AUC 顺序校验",
    "prognostic": "① 定事件与时点 → ② Cox 建模 → ③ C-index + 时间 AUC → ④ 生存校准 + DCA → ⑤ 风险分层 KM + 多时点列线图",
    "subgroup": "① 定亚组 → ② 各层效应 → ③ 交互 LRT → ④ 森林图（未校正+校正两套）",
    "dose_response": "① 节点按 AIC/BIC 自动选 → ② RCS 拟合 → ③ 总体/非线性 LRT → ④ 参考值处效应曲线 → ⑤ 阈值分段补切点 CI",
    "mediation": "① 三条路径回归 → ② Bootstrap 间接效应 → ③ 中介比例 → ④ E-value 敏感性",
    "meta": "① 效应量+SE 整理 → ② 异质性 I² → ③ 合并森林图 → ④ 漏斗图/Egger/Begg → ⑤ 逐一剔除 + 亚组",
    "nma": "① 对比格式整理 → ② 网络图 → ③ GLS 联赛表 → ④ 设计分解一致性 → ⑤ 节点拆分 + SUCRA",
    "mr": "① 等位基因对齐 → ② IVW（含 Q/I²）→ ③ Egger 截距 → ④ 加权中位数 → ⑤ 留一法 / 多变量 MR",
    "public_db": "① XPT/CSV 读取合并 → ② 多周期权重 → ③ 设计变量 strata/PSU → ④ 加权描述与回归 → ⑤ GBD 长转宽 + 标化率",
    "trajectory": "① 长表转宽 → ② k=2..5 拟合 → ③ BIC/AvePP/最小组占比定 k → ④ 组参数与轨迹图 → ⑤ 后验分组概率导出",
    "dynamic_pred": "① 患者—次面板（窗口 shift）→ ② 时间切分 → ③ 固定 vs 滚动重训 → ④ 动态 AUC 漂移 → ⑤ 多定义稳健性",
    "radiomics": "① 预处理 + ROI → ② 特征提取 → ③ ICC/方差/相关/Lasso → ④ 建模 → ⑤ 报告（含方法学段）",
    "dl_imaging": "① 图像按类分目录 → ② 迁移学习训练 → ③ Grad-CAM → ④ 独立集评价 → ⑤ 分割另算 Dice/HD95",
    "tcm_objective": "① 采集标定 → ② 特征量化 → ③ 分组比较/分类 → ④ 与证候关联 → ⑤ 可解释性",
    "omics": "① 表达矩阵标准化 → ② DEG → ③ WGCNA/富集 → ④ LASSO-Cox 签名 → ⑤ C-index/校准",
    "scale": "① 条目清洗/反向计分 → ② α 与条目分析 → ③ EFA（平行分析）→ ④ CFA（拟合/CR/AVE）→ ⑤ 计分与常模",
    "tcm_mining": "① 术语规范化 → ② 频次 → ③ 聚类分群 → ④ 关联/共现 → ⑤ 网络图 + 桑基图",
    "spectra_drug": "① 预处理（SG/SNV/MSC）→ ② PLSR + VIP → ③ 交叉验证 → ④ QSAR/相似性 → ⑤ 靶点富集",
    "ml_explain": "① 分层划分 → ② 基线模型 vs 树模型 → ③ 交叉验证调参 → ④ AUC/校准 → ⑤ SHAP/置换重要性",
    "rws": "① 处理组定义 → ② PS 建模+匹配（SMD）→ ③ 匹配后回归/生存 → ④ IPTW/DID 敏感性 → ⑤ E-value",
    "survey": "① 权重/strata/PSU → ② 加权描述 → ③ 加权回归 → ④ 设计效应对比 → ⑤ 子群敏感性",
    "missing": "① 缺失模式 → ② MICE 插补 m 份 → ③ Rubin 合并 → ④ 与完整病例比较",
    "survival_adv": "① 事件编码 0/1/2 → ② CIF → ③ cause-specific + Fine-Gray → ④ PH/亚分布 PH 检验 → ⑤ 分层/时依/计数过程",
    "longitudinal_model": "① 长表整理 → ② LMM（随机截距/斜率）→ ③ ICC → ④ GEE 稳健对比 → ⑤ 敏感性",
    "case_report": "① 数据整理 → ② 描述统计 + 随访曲线 → ③ 图表 → ④ CARE 条目人工核对",
}

for _pt in PAPER_TYPES:
    _pt.reproduce = _REPRODUCE.get(_pt.key, "")


#: 明确做不了的论文类型。写清原因与替代路径，比含糊其辞更有用。
LIMITS: list[dict] = [
    {
        "类型": "质性研究（访谈/扎根理论/主题分析）",
        "keywords": ["质性", "访谈", "扎根", "主题分析", "焦点小组", "编码", "定性"],
        "原因": "需要人工编码与反身性分析，本库无定性编码模块",
        "替代": "llm.ask 可辅助转录整理与初筛编码，结论必须人工复核",
    },
    {
        "类型": "卫生经济学评价（成本-效果/Markov/TreeAge）",
        "keywords": ["卫生经济", "成本效果", "成本效用", "ICER", "Markov", "马尔可夫", "TreeAge", "药物经济学"],
        "原因": "未实现 Markov 队列模拟、贴现与 ICER 计算",
        "替代": "可先用 stats 算效果量，成本模型需 TreeAge/R 或 Excel 自建",
    },
    {
        "类型": "GBD 进阶分析（Joinpoint/APC/BAPC/分解）",
        "keywords": ["joinpoint", "APC", "BAPC", "年龄时期队列", "分解分析", "趋势检验", "年度变化百分比", "EAPC"],
        "原因": "只做读取、筛选、长转宽与标化率，未实现趋势分解模型",
        "替代": "Joinpoint 用 NCI 官方软件；APC 用 R apc 包",
    },
    {
        "类型": "药物警戒信号检测（PSSA/ROR/PRR/BCPNN）",
        "keywords": ["药物警戒", "信号检测", "ROR", "PRR", "BCPNN", "处方序列", "不良事件", "自发呈报"],
        "原因": "无不成比例分析（disproportionality）与处方序列分析模块",
        "替代": "可用 stats.rates 手算 ROR 与 CI，序列对称分析需自写",
    },
    {
        "类型": "目标试验模拟 / TMLE / 双稳健估计",
        "keywords": ["目标试验", "target trial", "TMLE", "LTMLE", "双稳健", "克隆删失", "阴性对照"],
        "原因": "未实现 clone-censor-weight 与 TMLE/LTMLE",
        "替代": "PSM/IPTW/DID 可作近似；TMLE 用 R tmle/tmle3",
    },
    {
        "类型": "多状态模型与 RMST",
        "keywords": ["多状态", "Markov 多状态", "RMST", "限制平均生存时间", "半竞争风险", "复发事件"],
        "原因": "未实现多状态 Markov 与限制平均生存时间",
        "替代": "竞争风险用 competing；RMST 可由 KM 曲线积分近似，尚未封装",
    },
    {
        "类型": "生信上游（FASTQ/BAM/单细胞/甲基化原始数据）",
        "keywords": ["FASTQ", "BAM", "比对", "单细胞", "Seurat", "甲基化芯片", "IDAT", "拷贝数", "CNV", "CellRanger"],
        "原因": "只做下游统计，无比对、定量、细胞注释流程",
        "替代": "上游用 FastQC/BWA/CellRanger/Seurat，下游接 omics",
    },
    {
        "类型": "分子对接与分子动力学",
        "keywords": ["分子对接", "分子动力学", "AutoDock", "Vina", "GROMACS", "结合能"],
        "原因": "未封装 AutoDock/Vina/GROMACS",
        "替代": "drug.network 做靶点富集，对接需外部软件",
    },
    {
        "类型": "原创深度学习架构 / 自监督预训练 / LLM 微调",
        "keywords": ["自监督", "对比学习", "InfoNCE", "LoRA", "微调", "图神经网络", "GNN", "Transformer 架构", "大模型训练"],
        "原因": "提供训练与迁移学习，不提供新架构实现与 LoRA 微调",
        "替代": "dl 做迁移与即插即用模块；新架构用 PyTorch 自研",
    },
    {
        "类型": "整群随机 / 交叉设计试验",
        "keywords": ["整群随机", "cluster randomized", "交叉设计", "交叉试验", "设计效应", "洗脱期"],
        "原因": "样本量未含设计效应（ICC），分析未做 cluster RCT 专用模型",
        "替代": "样本量手算乘设计效应；分析用 GEE 近似",
    },
    {
        "类型": "无金标准诊断（潜类别模型）",
        "keywords": ["无金标准", "潜类别", "randomLCA", "贝叶斯诊断", "HSROC 无金标准"],
        "原因": "未实现贝叶斯潜类别与无金标准 ROC",
        "替代": "有金标准走 diagnostic；无金标准用 R randomLCA",
    },
    {
        "类型": "进阶 Meta（剂量-反应/诊断准确性 HSROC/单臂率）",
        "keywords": ["剂量反应meta", "dosresmeta", "HSROC", "诊断准确性meta", "单臂meta", "单组率meta", "网状meta贝叶斯"],
        "原因": "只实现二分类/连续效应量的成对与网状合并",
        "替代": "剂量-反应用 R dosresmeta；HSROC 用 R mada",
    },
    {
        "类型": "时间序列预测（ARIMA/Prophet）",
        "keywords": ["ARIMA", "SARIMA", "Prophet", "时间序列预测", "季节性预测", "LSTM 预测"],
        "原因": "只有中断时间序列（ITS）的因果解释，无预测模型",
        "替代": "短期预测用 statsmodels/Prophet",
    },
    {
        "类型": "动物实验统计（析因设计/PK 参数）",
        "keywords": ["动物实验", "析因设计", "药代动力学", "PK 参数", "AUC 血药", "Cmax", "半衰期"],
        "原因": "未实现析因 ANOVA 专用表与非房室药代参数",
        "替代": "两组比较用 stats.test；PK 用 WinNonlin/R",
    },
    {
        "类型": "空间流行病学与地图",
        "keywords": ["空间自相关", "Moran", "GIS", "地理分布", "空间回归", "热力图地图", "制图"],
        "原因": "无 GIS、空间自相关与空间回归；地图输出受合规约束",
        "替代": "用 GeoDa/R sf；本库只做非地图统计",
    },
    {
        "类型": "报告规范自动核查（TRIPOD/STROBE/PRISMA）",
        "keywords": ["TRIPOD", "STROBE", "PRISMA", "CONSORT", "CARE", "报告规范", "清单核查"],
        "原因": "未内置清单核对表",
        "替代": "结果表已按规范字段输出，清单需人工逐条核对",
    },
]


# ---------------------------------------------------------------------------
# 查询接口
# ---------------------------------------------------------------------------
def cli_prefix() -> str:
    """按当前仓库布局给出正确的命令前缀。

    内网单包项目：``python -m kunai_std``；
    外网主仓（包在 ``packages/`` 下）：``python kunai_std_cli.py``。
    写死任何一种，换到另一边用户照抄就会失败。
    """
    from pathlib import Path

    pkg = Path(__file__).resolve().parents[1]
    if pkg.parent.name == "packages":
        return "python kunai_std_cli.py"
    return "python -m kunai_std"


def _clean(text: str) -> str:
    """去掉空白与标点，只留汉字/字母/数字，便于字面重叠比较。"""
    return "".join(ch.lower() for ch in str(text) if ch.isalnum())


#: 过于通用的词，命中了也不能说明问题类型（"随访""分析"几乎每篇都有）
_WEAK = {"随访", "分析", "关联", "研究", "数据", "指标", "分组", "比较"}


def match_question(question: str, top_k: int = 3) -> list[dict]:
    """把一句自然语言问题路由到论文类型。

    打分 = 关键词命中（权重 3）× 长度占比 + 问句字面二元组重叠（权重 1）。
    关键词权重更高，因为"轨迹""竞争风险"这类术语是强信号；
    二元组重叠兜住"我想做个预测模型"这种没有术语但语义明确的问法。
    """
    q = _clean(question)
    if not q:
        return []
    grams_q = {q[i:i + 2] for i in range(len(q) - 1)} or {q}

    def _name_terms(name: str) -> list[str]:
        """论文类型名里的实词，如「竞争风险/时依/分层」。"""
        raw = name.replace("（", "/").replace("）", "/").replace("(", "/").replace(")", "/")
        parts = [x.strip() for x in raw.replace("、", "/").split("/") if x.strip()]
        return [p for p in parts if len(_clean(p)) >= 2]

    scored: list[tuple[float, dict]] = []
    for pt in PAPER_TYPES:
        hits = [k for k in pt.keywords if _clean(k) and _clean(k) in q]
        name_hits = [t for t in _name_terms(pt.name) if _clean(t) in q]
        text_pool = _clean(pt.name + "".join(pt.questions))
        grams_p = {text_pool[i:i + 2] for i in range(len(text_pool) - 1)}
        overlap = len(grams_q & grams_p) / max(len(grams_q), 1)
        if not hits and not name_hits and overlap < 0.12:
            continue
        kw_score = sum(min(len(_clean(k)), 6) * (1.2 if k in _WEAK else 3.0) for k in hits)
        nm_score = sum(4.0 for _ in name_hits)
        scored.append((kw_score + nm_score + overlap * 10, {
            "编号": pt.key,
            "论文类型": pt.name,
            "能否实现": STATUS_CN.get(pt.status, pt.status),
            "匹配关键词": list(dict.fromkeys(hits + name_hits)),
            "入口": "、".join(pt.entry),
            "命令": pt.cli,
            "数据前提": pt.data_need,
            "注意": pt.gap or pt.note,
        }))

    # 做不了的也要能查到：用户最怕的是"试了半天才知道不支持"
    for lim in LIMITS:
        hits = [k for k in lim.get("keywords", []) if _clean(k) and _clean(k) in q]
        if not hits:
            continue
        scored.append((sum(min(len(_clean(k)), 6) * 3.0 for k in hits) + 4.0, {
            "编号": "limit",
            "论文类型": lim["类型"],
            "能否实现": "暂不可做",
            "匹配关键词": hits,
            "入口": lim["替代"],
            "命令": "—",
            "数据前提": "—",
            "注意": lim["原因"],
        }))

    scored.sort(key=lambda x: -x[0])
    out = []
    for score, row in scored[:top_k]:
        row = dict(row)
        row["得分"] = round(score, 1)
        out.append(row)
    return out


def matrix(unrunnable_as_row: bool = True) -> object:
    """返回论文类型矩阵（pandas.DataFrame，按状态排序）。"""
    import pandas as pd

    rows = [pt.to_row() for pt in PAPER_TYPES]
    if unrunnable_as_row:
        for lim in LIMITS:
            rows.append({
                "编号": "—",
                "论文类型": lim["类型"],
                "能否实现": "暂不可做",
                "数据前提": "—",
                "本库入口": lim["替代"],
                "缺口/注意": lim["原因"],
            })
    df = pd.DataFrame(rows)
    order = {"可做": 0, "部分可做": 1, "暂不可做": 2}
    df["_o"] = df["能否实现"].map(order).fillna(3)
    return df.sort_values(["_o"], kind="stable").drop(columns="_o").reset_index(drop=True)


def summary() -> dict:
    """给一行统计：可做 / 部分 / 不可做 各多少类。"""
    full = sum(1 for p in PAPER_TYPES if p.status == "full")
    partial = sum(1 for p in PAPER_TYPES if p.status == "partial")
    return {
        "论文类型总数": len(PAPER_TYPES) + len(LIMITS),
        "可做": full,
        "部分可做": partial,
        "暂不可做": len(LIMITS),
        "问句总数": sum(len(p.questions) for p in PAPER_TYPES),
    }


def to_markdown() -> str:
    """生成 docs/PAPER_TYPES.md 的正文（文档随代码走，不手写）。"""
    s = summary()
    out = [
        "# 论文类型对照：哪些能做、哪些做不了",
        "",
        "> 本文件由 `kunai_std/core/paper_qa.py` 生成，勿手改。",
        f"> 重新生成：`{cli_prefix()} ask --doc`",
        "",
        f"知识库（ima「临床科研」，10470 条）里出现的研究类型，逐类对照本库真实入口，"
        f"共 {s['论文类型总数']} 类：**可做 {s['可做']} 类、部分可做 {s['部分可做']} 类、"
        f"暂不可做 {s['暂不可做']} 类**，覆盖 {s['问句总数']} 条常见问法。",
        "",
        "判断口径：可做 = 数据进、表图出，能直接写进论文；部分可做 = 主体可做但有一到两处"
        "需 R 复核或人工补；暂不可做 = 做不了，写清替代路径。",
        "",
        f"> 命令前缀：本文件在 {cli_prefix()} 环境下生成。外网主仓（kunai）用 "
        "`python kunai_std_cli.py` 替代 `python -m kunai_std`。",
        "",
        "## 一、能做的论文类型",
        "",
        "| 论文类型 | 复现路径 | 本库入口 | 注意 |",
        "|---|---|---|---|",
    ]
    for pt in PAPER_TYPES:
        if pt.status == "full":
            out.append(f"| {pt.name} | {pt.reproduce} | {'、'.join(pt.entry)} | {pt.gap or pt.note} |")
    out += ["", "## 二、部分可做（主体能跑，缺口已标注）", "",
            "| 论文类型 | 复现路径 | 本库入口 | 缺口 |", "|---|---|---|---|"]
    for pt in PAPER_TYPES:
        if pt.status == "partial":
            out.append(f"| {pt.name} | {pt.reproduce} | {'、'.join(pt.entry)} | {pt.gap or pt.note} |")
    out += ["", "## 三、暂不可做", "", "| 类型 | 原因 | 替代路径 |", "|---|---|---|"]
    for lim in LIMITS:
        out.append(f"| {lim['类型']} | {lim['原因']} | {lim['替代']} |")

    out += ["", "## 四、常见问法 → 该用哪个入口", ""]
    for pt in PAPER_TYPES:
        out += [f"### {pt.name}", "",
                f"- 状态：{STATUS_CN.get(pt.status, pt.status)}",
                f"- 数据前提：{pt.data_need}",
                f"- 复现路径：{pt.reproduce}",
                f"- 命令：`{pt.cli.replace('python -m kunai_std', cli_prefix())}`", ""]
        for q in pt.questions:
            out.append(f"  - 「{q}」")
        if pt.gap:
            out.append(f"- 缺口：{pt.gap}")
        out.append("")
    return "\n".join(out)


__all__ = ["PAPER_TYPES", "LIMITS", "PaperType", "cli_prefix", "match_question",
           "matrix", "summary", "to_markdown"]
