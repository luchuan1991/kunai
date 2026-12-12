"""临床研究全流程 API 路由。

把一次临床研究拆成 13 个阶段，统一由 clinical-research-workbench 承载 SOP，
每阶段再路由到负责该环节的专项 skill，
并映射到 kunai 的方案（solutions）与包（packages）。

- GET /api/clinical-workflow : 13 阶段总览（阶段名 / skill / 包 / 方案 / 产出 / 交接文档）
"""
from __future__ import annotations

from fastapi import APIRouter

router = APIRouter(prefix="/api", tags=["clinical-workflow"])

# 13 阶段数据（阶段 → skill → kunai 包/方案 映射，见 docs/临床研究全流程工作台.md）
STAGES: list[dict] = [
    {
        "id": 1, "name": "临床问题循证", "skill": "clinical-research-workbench",
        "handoff": "临床问题交接.md",
        "desc": "临床痛点 → 一句话科学问题 → 现有方法三条局限",
        "packages": [{"name": "medstat", "label": "临床统计"}],
        "solutions": [],
        "note": "原关联教学方案（sol40–88）已归档；对应方法论见本阶段 workbench skill 正文与「技术资产库」",
        "outputs": ["00_临床场景与问题.md", "01_整合知识/", "02_原始文献/", "03_科学问题/"],
    },
    {
        "id": 2, "name": "临床研究选题", "skill": "clinical-research-workbench",
        "handoff": "研究选题交接.md",
        "desc": "数据可用性审计 → 研究假设 → 候选方案筛选 → 最终题目",
        "packages": [],
        "solutions": [],
        "note": "原关联教学方案（sol40–88）已归档；对应方法论见本阶段 workbench skill 正文与「技术资产库」",
        "outputs": ["01_数据可用性审计/", "03_研究假设与目标效应/", "05_最终题目与检索概念块.md"],
    },
    {
        "id": 3, "name": "文献检索", "skill": "literature-search",
        "handoff": "文献检索交接.md",
        "desc": "检索式 → 纳排标准 → 最终纳入文献清单",
        "packages": [],
        "solutions": [],
        "note": "原关联教学方案（sol40–88）已归档；对应方法论见本阶段 workbench skill 正文与「技术资产库」",
        "outputs": ["检索式/", "records/", "screening/", "PDF获取清单.csv"],
    },
    {
        "id": 4, "name": "文献精读与知识库", "skill": "paper-reading",
        "handoff": "文献精读总交接.md",
        "desc": "跨文献综合 → 写作素材库 → 专题交接 ×9",
        "packages": [{"name": "medllm", "label": "大语言模型"}, {"name": "medkg", "label": "知识图谱"}],
        "solutions": [],
        "note": "原关联教学方案（sol40–88）已归档；对应方法论见本阶段 workbench skill 正文与「技术资产库」",
        "outputs": ["01_全文索引/", "02_单篇精读/", "03_跨文献综合/", "05_LLM-Wiki/", "专题交接/ ×9"],
    },
    {
        "id": 5, "name": "临床研究设计", "skill": "clinical-research-workbench",
        "handoff": "研究设计交接.md",
        "desc": "研究类型 → 样本量 → 统计分析计划草案",
        "packages": [{"name": "medstat", "label": "临床统计"}],
        "solutions": [],
        "note": "原关联教学方案（sol40–88）已归档；对应方法论见本阶段 workbench skill 正文与「技术资产库」",
        "outputs": ["研究方案概要.md", "样本量假设与计算记录.md", "统计分析计划草案.md", "CRF草案/"],
    },
    {
        "id": 6, "name": "课题申请", "skill": "research-grants",
        "handoff": "课题申请交接.md",
        "desc": "立项依据 → 研究内容 → 技术路线 → 标书整合",
        "packages": [],
        "solutions": [],
        "note": "原关联教学方案（sol40–88）已归档；对应方法论见本阶段 workbench skill 正文与「技术资产库」",
        "outputs": ["课题申请书_整合稿.md"],
    },
    {
        "id": 7, "name": "研究方案与启动材料", "skill": "clinical-research-workbench",
        "handoff": "研究方案与启动材料交接.md",
        "desc": "正式 Protocol → CRF → SAP → 伦理注册",
        "packages": [],
        "solutions": [],
        "note": "原关联教学方案（sol40–88）已归档；对应方法论见本阶段 workbench skill 正文与「技术资产库」",
        "outputs": ["02_正式Protocol.md", "04_CRF与数据字典/", "05_统计分析计划/", "08_伦理注册与启动材料/"],
    },
    {
        "id": 8, "name": "合规启动与研究实施", "skill": "clinical-research-workbench",
        "handoff": "研究实施总交接.md",
        "desc": "启动合规 → 执行监测 → 数据冻结（真实患者数据须去标识化）",
        "packages": [{"name": "medtools", "label": "工具集"}],
        "solutions": [],
        "note": "原关联教学方案（sol40–88）已归档；对应方法论见本阶段 workbench skill 正文与「技术资产库」",
        "outputs": ["01_启动合规/", "03_执行监测/", "04_数据管理/", "05_数据冻结/"],
    },
    {
        "id": 9, "name": "统计分析", "skill": "clinical-research-workbench",
        "handoff": "统计分析交接.md",
        "desc": "分析代码 → 结果表 → 图形（深度学习方案走 2 号机 GPU）",
        "packages": [
            {"name": "medstat", "label": "临床统计"}, {"name": "medml", "label": "机器学习/影像组学"},
            {"name": "medcausal", "label": "因果推断"}, {"name": "medbio", "label": "组学生信"},
        ],
        "solutions": [
            {"id": 1, "label": "传统组学-单中心"},
            {"id": 14, "label": "组学-生存分析"},
            {"id": 11, "label": "组学+深度学习融合"},
        ],
        "outputs": ["03_分析代码/", "04_Notebook/", "05_结果表/", "06_图形/"],
        "note": "sol1~sol39 覆盖统计 / 组学 / 深度学习 / 生存分析全方案",
    },
    {
        "id": 10, "name": "论文写作", "skill": "scientific-writing",
        "handoff": "论文写作交接.md",
        "desc": "结构化写作 → 循证引用 → 润色",
        "packages": [],
        "solutions": [],
        "note": "原关联教学方案（sol40–88）已归档；对应方法论见本阶段 workbench skill 正文与「技术资产库」",
        "outputs": ["论文写作交接.md"],
    },
    {
        "id": 11, "name": "投稿与返修", "skill": "paper-reviewer",
        "handoff": "投稿返修交接.md",
        "desc": "期刊选择 → 投稿 → Point-by-point 返修",
        "packages": [],
        "solutions": [],
        "note": "原关联教学方案（sol40–88）已归档；对应方法论见本阶段 workbench skill 正文与「技术资产库」",
        "outputs": ["投稿返修交接.md"],
    },
    {
        "id": 12, "name": "学术汇报", "skill": "scientific-slides",
        "handoff": "学术汇报交接.md",
        "desc": "叙事五幕剧 → 可视化 → 汇报材料",
        "packages": [],
        "solutions": [],
        "note": "原关联教学方案（sol40–88）已归档；对应方法论见本阶段 workbench skill 正文与「技术资产库」",
        "outputs": ["学术汇报交接.md"],
    },
    {
        "id": 13, "name": "研究转化", "skill": "clinical-research-workbench",
        "handoff": "研究转化交接.md",
        "desc": "后续研究 → 临床实施 → 知识产权",
        "packages": [],
        "solutions": [],
        "note": "原关联教学方案（sol40–88）已归档；对应方法论见本阶段 workbench skill 正文与「技术资产库」",
        "outputs": ["02_后续研究/", "03_临床实施/", "06_知识产权/"],
    },
]


@router.get("/clinical-workflow")
async def api_clinical_workflow():
    return {
        "stages": STAGES,
        "total": len(STAGES),
        "mapping_note": "阶段 → skill → kunai 方案/包 映射见 docs/临床研究全流程工作台.md",
    }
