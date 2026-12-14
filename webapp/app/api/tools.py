"""影像工具 API：批处理工具的目录、启动、状态、产物读取。"""
from __future__ import annotations

import sys
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
import numpy as np
from pydantic import BaseModel, Field

from ..auth_dep import admin_guard  # noqa: E402

_REPO = Path(__file__).resolve().parents[3]
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from .. import (absorbed, admet, blood_entry, causal_effect, cfd_num, consilia,  # noqa: E402
                disease_target, docking, dt_mode, enrich, formula_db, formula_roles, herb,
                fairness, fig_spec, local_case, md_bind, mendelian, net_perturb, omics_fusion,
                pbpk, ppi, rad_mech, samplesize, scrna, target_calc, tool_service,
                uncertainty, virtual_ko)

router = APIRouter(prefix="/api/tools", tags=["tools"])


class RunBody(BaseModel):
    tool: str
    params: dict = Field(default_factory=dict)


class LinkBody(BaseModel):
    """自建外链：只要链接和名称，图标三选一（纯色 / 在线图 / 本地图）。"""
    name: str
    url: str
    use: str = ""
    tags: list[str] = Field(default_factory=list)
    icon: dict = Field(default_factory=dict)


@router.get("/catalog")
def catalog():
    from .. import hidden_items

    data = tool_service.catalog()
    gone = set(hidden_items.hidden_ids().get("tools") or [])
    if gone:
        cats = [{**c, "tools": [t for t in c["tools"] if t["id"] not in gone]} for c in data["categories"]]
        cats = [c for c in cats if c["tools"]]
        tools = [t for c in cats for t in c["tools"]]
        data = {**data, "categories": cats, "total": len(tools), "ready": sum(1 for t in tools if t["ready"])}
    return {"ok": True, **data}


@router.get("/analysis-example/{tool}")
def analysis_example(tool: str):
    from ..analysis_examples import example

    try:
        return example(tool)
    except KeyError as exc:
        raise HTTPException(404, "此工具没有登记示例") from exc
    except (ValueError, OSError) as exc:
        raise HTTPException(400, "本地示例不可用，请检查示例数据文件") from exc


@router.get("/examples/{tool_id}")
def batch_example(tool_id: str):
    from uuid import uuid4

    from ..config import VAR_DIR
    from ..imaging_examples import SAMPLES, specs

    output = VAR_DIR / "analysis" / "batch" / uuid4().hex
    for item in specs(output):
        if item["id"] != tool_id:
            continue
        params = item["params"]
        for value in params.values():
            if isinstance(value, str) and value.startswith(str(SAMPLES)) and not Path(value).exists():
                raise HTTPException(404, "本地示例数据缺失，请检查 data/_derived/imaging")
        return {"ok": True, "params": params}
    raise HTTPException(404, "该工具没有本地示例")


@router.post("/run")
def run(body: RunBody):
    try:
        job = tool_service.start(body.tool, body.params)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, "job": job}


class AdmetBody(BaseModel):
    """ADME/t 计算入参：一批 SMILES + 勾选的字段。"""
    smiles: str
    fields: list[str] = Field(default_factory=list)


@router.get("/admet/fields")
def admet_fields():
    """字段清单（含分组与本地可用性），前端据此渲染勾选面板。"""
    return admet.field_manifest()


@router.post("/admet")
def admet_calc(body: AdmetBody):
    try:
        return admet.calc(body.smiles, body.fields)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


class PairBody(BaseModel):
    smiles: str
    sequence: str


class TargetModeBody(BaseModel):
    """药物-靶点对：每组一个 SMILES + 一条蛋白序列。"""
    pairs: list[PairBody] = Field(default_factory=list)


@router.get("/drug-target/fields")
def drug_target_manifest():
    return dt_mode.manifest()


@router.post("/drug-target")
def drug_target_predict(body: TargetModeBody):
    if not body.pairs:
        raise HTTPException(400, "至少需要一组药物-靶点对")
    if len(body.pairs) > dt_mode.MAX_PAIRS:
        raise HTTPException(400, f"单次最多 {dt_mode.MAX_PAIRS} 组，请分批提交")
    pairs = [{"smiles": p.smiles, "sequence": p.sequence} for p in body.pairs]
    return dt_mode.predict(pairs)


class DockingBody(BaseModel):
    """分子对接入参：PDB 文本 + 若干 SMILES，可选自定义口袋。"""
    pdb: str
    ligands: list[str] = Field(default_factory=list)
    center: list[float] | None = None
    size: float | None = None
    exhaustiveness: int = 8


@router.get("/docking/fields")
def docking_manifest():
    return docking.manifest()


@router.post("/docking")
def docking_run(body: DockingBody):
    if len(body.pdb) > 8_000_000:
        raise HTTPException(400, "PDB 超过 8 MB，请先删除多余链或水分子")
    try:
        return docking.run(body.pdb, body.ligands, body.center, body.size,
                           max(1, min(int(body.exhaustiveness), 32)))
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(400, str(exc)) from exc


class AbsorbedBody(BaseModel):
    smiles: str
    min_pass: int = 5


class EnrichBody(BaseModel):
    genes: list[str] = Field(default_factory=list)
    kind: str = "kegg"
    max_terms: int = 60


@router.get("/absorbed/fields")
def absorbed_manifest():
    return {**absorbed.manifest(), "herb": herb.stats()}


@router.get("/herb/stats")
def herb_stats():
    """HERB 本地库规模，前端用来显示「成分库已就绪」。"""
    return herb.stats()


@router.post("/absorbed")
def absorbed_screen(body: AbsorbedBody):
    try:
        return absorbed.screen(body.smiles, None, max(1, min(body.min_pass, 6)))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/enrich/fields")
def enrich_manifest():
    return enrich.manifest()


@router.post("/enrich/init")
def enrich_init():
    """首次下载注释库（KEGG 3 个小文件 + GO 42 MB + HGNC 17 MB），耗时约 1–3 分钟。"""
    try:
        st = enrich.ensure_library()
        if all(st.values()):
            enrich.load_library()
        return {**enrich.manifest(), "downloaded": st}
    except Exception as exc:
        raise HTTPException(500, f"注释库初始化失败：{exc}") from exc


@router.get("/enrich/fig/{job}/{name}")
def enrich_fig(job: str, name: str):
    safe_job = job.replace("..", "").replace("/", "").replace("\\", "")
    safe = name.replace("..", "").replace("/", "").replace("\\", "")
    fp = enrich.FIGDIR / safe_job / safe
    if not fp.exists() or fp.suffix.lower() != ".png":
        raise HTTPException(404, "图不存在")
    return FileResponse(fp, media_type="image/png",
                        headers={"Cache-Control": "public, max-age=1800"})


@router.post("/enrich")
def enrich_run(body: EnrichBody):
    try:
        return enrich.run(body.genes, body.kind, max(5, min(body.max_terms, 200)))
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(400, str(exc)) from exc


class PPIBody(BaseModel):
    csv: str
    level: str = "medium"
    top: int = 100
    species: int = 9606
    local_example: bool = False


@router.get("/ppi/fields")
def ppi_manifest():
    return ppi.manifest()


@router.post("/ppi")
def ppi_run(body: PPIBody):
    try:
        return ppi.run(body.csv, body.level, body.top, body.species, local_example=body.local_example)
    except (ValueError, ppi.PPIFailed) as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/ppi/figure/{name}")
def ppi_figure(name: str):
    """SVG 图直接按文件名取，限制在输出目录内，避免路径穿越。"""
    safe = name.replace("..", "").replace("/", "").replace("\\", "")
    fp = ppi.FIGDIR / safe
    if not fp.exists() or fp.suffix != ".svg":
        raise HTTPException(404, "图不存在")
    return FileResponse(fp, media_type="image/svg+xml",
                        headers={"Cache-Control": "public, max-age=3600"})


class BloodBody(BaseModel):
    """入血成分：一批 SMILES（≤50），v1 规则集固定；dl_mode 控制 DL 是否参与判定。"""
    smiles: str
    figures: bool = True
    dl_mode: str = "off"


@router.get("/blood-entry/fields")
def blood_manifest():
    return blood_entry.manifest()


@router.post("/blood-entry/validate")
def blood_validate(body: BloodBody):
    return blood_entry.validate(body.smiles)


@router.post("/blood-entry")
def blood_run(body: BloodBody):
    try:
        return blood_entry.screen(body.smiles, body.figures, body.dl_mode)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/blood-entry/fig/{job}/{name}")
def blood_figure(job: str, name: str):
    safe_job = job.replace("..", "").replace("/", "").replace("\\", "")
    safe = name.replace("..", "").replace("/", "").replace("\\", "")
    fp = blood_entry.OUT / safe_job / safe
    if not fp.exists() or fp.suffix.lower() != ".png":
        raise HTTPException(404, "图不存在")
    return FileResponse(fp, media_type="image/png",
                        headers={"Cache-Control": "public, max-age=3600"})


@router.get("/blood-entry/sdf/{job}")
def blood_sdf(job: str):
    safe = job.replace("..", "").replace("/", "").replace("\\", "")
    fp = blood_entry.OUT / safe / "structures_3d.sdf"
    if not fp.exists():
        raise HTTPException(404, "SDF 不存在")
    return FileResponse(fp, media_type="chemical/x-mdl-sdfile", filename="structures_3d.sdf")


class ConsiliaBody(BaseModel):
    """医案表：一行一个医案，药物列用顿号/逗号分隔。"""
    csv: str
    drug_col: str = ""


class ConsiliaRules(ConsiliaBody):
    min_sup: float = 0.05
    min_conf: float = 0.5
    min_lift: float = 1.0
    max_len: int = 2


class ConsiliaNet(ConsiliaBody):
    min_edge: int = 2


class ConsiliaCluster(ConsiliaBody):
    k: int = 5
    min_count: int = 3


@router.get("/consilia/fields")
def consilia_manifest():
    return consilia.manifest()


@router.post("/consilia/stats")
def consilia_stats(body: ConsiliaBody):
    try:
        parsed = consilia.parse_cases(body.csv, body.drug_col or None)
        return {"parsed": {"n": parsed["n"], "drug_col": parsed["drug_col"],
                           "dose_col": parsed["dose_col"],
                           "disease_col": parsed["disease_col"]},
                **consilia.stats(parsed), "doses": consilia.doses(parsed, 8)["rows"]}
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/consilia/doses")
def consilia_doses(body: ConsiliaBody):
    try:
        parsed = consilia.parse_cases(body.csv, body.drug_col or None)
        return consilia.doses(parsed, 60)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/consilia/bayes")
def consilia_bayes(body: ConsiliaNet):
    try:
        parsed = consilia.parse_cases(body.csv, body.drug_col or None)
        return consilia.bayes(parsed)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/consilia/svm")
def consilia_svm(body: ConsiliaCluster):
    try:
        parsed = consilia.parse_cases(body.csv, body.drug_col or None)
        return consilia.svm(parsed, min_class=max(3, min(body.k, 20)))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/consilia/tree")
def consilia_tree(body: ConsiliaNet):
    try:
        parsed = consilia.parse_cases(body.csv, body.drug_col or None)
        return consilia.formula_tree(parsed, min_count=max(2, body.min_edge))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/consilia/report")
def consilia_report(body: ConsiliaBody):
    try:
        parsed = consilia.parse_cases(body.csv, body.drug_col or None)
        return consilia.report(parsed)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/consilia/rules")
def consilia_rules(body: ConsiliaRules):
    try:
        parsed = consilia.parse_cases(body.csv, body.drug_col or None)
        return consilia.rules(parsed, max(0.005, min(body.min_sup, 0.9)),
                              max(0.05, min(body.min_conf, 1.0)),
                              max(0.5, min(body.min_lift, 10.0)),
                              max(2, min(body.max_len, 3)))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/consilia/network")
def consilia_network(body: ConsiliaNet):
    try:
        parsed = consilia.parse_cases(body.csv, body.drug_col or None)
        return consilia.network(parsed, max(1, body.min_edge))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/consilia/cluster")
def consilia_cluster(body: ConsiliaCluster):
    try:
        parsed = consilia.parse_cases(body.csv, body.drug_col or None)
        return consilia.cluster(parsed, max(2, min(body.k, 12)), max(1, body.min_count))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/consilia/figure/{name}")
def consilia_figure(name: str):
    safe = name.replace("..", "").replace("/", "").replace("\\", "")
    fp = consilia.FIGDIR / safe
    if not fp.exists() or fp.suffix.lower() != ".svg":
        raise HTTPException(404, "图不存在")
    return FileResponse(fp, media_type="image/svg+xml",
                        headers={"Cache-Control": "public, max-age=600"})


@router.get("/local/cases")
def local_cases_stats():
    return local_case.stats()


@router.get("/local/cases/search")
def local_cases_search(q: str = "", syndrome: str = "", disease: str = "", herb: str = "",
                       min_herbs: int = 0, page: int = 1, size: int = 20):
    return local_case.search_cases(q, syndrome, disease, herb, min_herbs, page, size)


@router.get("/local/cases/export")
def local_cases_export(q: str = "", syndrome: str = "", disease: str = "", herb: str = "",
                       min_herbs: int = 0, limit: int = 5000):
    return {"csv": local_case.export_csv(syndrome, disease, herb, min_herbs, limit, q=q)}


@router.get("/local/cases/{cid}")
def local_case_detail(cid: int):
    try:
        return local_case.case_detail(cid)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.get("/local/formulas")
def local_formulas(q: str = "", limit: int = 30):
    return {"rows": local_case.formulas(q, max(1, min(limit, 100)))}


class FormulaDBBody(BaseModel):
    """方剂大数据：自拟方分析 / 预测 / 配伍 / 模拟。"""
    herbs: str = ""
    drugs: str = ""
    target: str = ""
    theme: str = ""
    n_formula: int = 10
    n_herb: int = 8
    min_support: int = 3
    seed: int = 0


@router.get("/formula-db/fields")
def formula_db_fields():
    return formula_db.stats()


@router.get("/formula-db/suggest")
def formula_db_suggest(q: str = "", limit: int = 8):
    return formula_db.suggest(q, max(1, min(limit, 20)))


@router.get("/formula-db/search")
def formula_db_search(q: str = "", herb: str = "", syndrome: str = "", source: str = "",
                      category: str = "", form: str = "", lib: str = "",
                      page: int = 1, size: int = 20):
    return formula_db.search(q, herb, syndrome, source, category, form, lib, page, size)


@router.post("/formula-db/analyze")
def formula_db_analyze(body: FormulaDBBody):
    try:
        return formula_db.analyze(body.herbs)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/formula-db/predict")
def formula_db_predict(body: FormulaDBBody, label: str = "auto"):
    """方剂证候/治法预测。

    ``label``：``auto``（默认，两个通道都算）/ ``证候`` / ``治法``。
    为什么要分开：库里「证候」字段混着证候与治法，混算会让「补气养血」和
    「气血两虚证」在同一后验里竞争——接口层面就把它拆成两通道，不给调用方合算的机会。
    """
    try:
        return formula_db.predict(body.herbs, label=label)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/formula-db/compat")
def formula_db_compat(body: FormulaDBBody):
    try:
        return formula_db.compatibility(body.drugs, body.target, max(1, body.min_support))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/formula-db/pharma")
def formula_db_pharma(body: FormulaDBBody):
    try:
        return formula_db.pharma(body.herbs)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/formula-db/herb-map")
def formula_db_herb_map():
    from .. import herb_map
    return herb_map.manifest()


@router.post("/formula-db/simulate")
def formula_db_simulate(body: FormulaDBBody):
    try:
        return formula_db.simulate(body.theme, max(1, min(body.n_formula, 50)),
                                   max(2, min(body.n_herb, 20)), body.seed)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


class VkoBody(BaseModel):
    """虚拟敲除：样本 + 待敲除基因 + 规模。"""
    sample: str = "sample1"
    gene: str
    n_genes: int = 300
    n_cells: int = 500


@router.get("/virtual-ko/fields")
def vko_manifest():
    return virtual_ko.manifest()


@router.post("/virtual-ko/run")
def vko_run(body: VkoBody):
    try:
        return virtual_ko.run(body.sample, body.gene, body.n_genes, body.n_cells)
    except (ValueError, KeyError) as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - 数据/数值异常统一给 400，避免前端只看到 500
        raise HTTPException(400, f"虚拟敲除失败：{exc}") from exc


@router.get("/virtual-ko/fig/{job}/{name}")
def vko_fig(job: str, name: str):
    try:
        return FileResponse(virtual_ko.figure(job, name), media_type="image/png",
                            headers={"Cache-Control": "public, max-age=1800"})
    except FileNotFoundError as exc:
        raise HTTPException(404, "图不存在") from exc


class TargetBody(BaseModel):
    """靶点计算：一批 SMILES + Top-K + 相似度阈值。"""
    smiles: str
    top_k: int = 100
    sim_thr: int = 70
    local_example: bool = False


@router.get("/target-calc/fields")
def target_manifest():
    return target_calc.manifest()


@router.post("/target-calc/validate")
def target_validate(body: TargetBody):
    return target_calc.validate(body.smiles)


@router.post("/target-calc")
def target_run(body: TargetBody):
    try:
        return target_calc.run(body.smiles, max(5, min(body.top_k, 300)),
                               max(40, min(body.sim_thr, 95)), local_example=body.local_example)
    except (ValueError, target_calc.TargetCalcFailed) as exc:
        raise HTTPException(400, str(exc)) from exc


class FormulaBody(BaseModel):
    """复方君臣佐使：给方名（查 HERB）或直接给药味。"""
    name: str = ""
    herbs: str = ""


@router.get("/formula/fields")
def formula_manifest():
    return formula_roles.manifest()


@router.get("/formula/search")
def formula_search(q: str):
    return formula_roles.search(q)


@router.post("/formula/analyze")
def formula_analyze(body: FormulaBody):
    try:
        return formula_roles.analyze(body.name, body.herbs)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


class PbpkBody(BaseModel):
    """PBPK-lite：一批 SMILES + 给药设置。"""
    smiles: str
    dose_mg: float = 10.0
    route: str = "oral"
    t_inf: float = 0.5


@router.get("/pbpk/fields")
def pbpk_manifest():
    return pbpk.manifest()


@router.post("/pbpk/validate")
def pbpk_validate(body: PbpkBody):
    return pbpk.validate(body.smiles)


@router.post("/pbpk/run")
def pbpk_run(body: PbpkBody):
    try:
        return pbpk.run(body.smiles, body.dose_mg, body.route, body.t_inf)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/pbpk/fig/{job}/{name}")
def pbpk_fig(job: str, name: str):
    try:
        return FileResponse(pbpk.figure(job, name), media_type="image/png",
                            headers={"Cache-Control": "public, max-age=3600"})
    except FileNotFoundError as exc:
        raise HTTPException(404, "图不存在") from exc


class ScrnaBody(BaseModel):
    """单细胞：source = builtin:单细胞流程 / h5ad:xxx.h5ad。"""
    source: str
    samples: list[str] = Field(default_factory=list)
    max_cells: int = 6000
    min_genes: int = 200
    n_hvg: int = 2000
    n_pcs: int = 30
    n_neighbors: int = 15
    min_dist: float = 0.3
    n_clusters: int = 8


class AnnoBody(BaseModel):
    job: str
    mapping: dict[str, str] = Field(default_factory=dict)


@router.get("/scrna/datasets")
def scrna_datasets():
    return scrna.manifest()


@router.post("/scrna/run")
def scrna_run(body: ScrnaBody):
    try:
        return scrna.run(body.source, body.samples or None,
                         max(200, min(body.max_cells, scrna.MAX_CELLS)),
                         max(50, body.min_genes), 3,
                         max(200, min(body.n_hvg, 4000)),
                         max(5, min(body.n_pcs, 80)),
                         max(5, min(body.n_neighbors, 50)),
                         max(0.01, min(body.min_dist, 0.99)),
                         max(2, min(body.n_clusters, 30)))
    except (scrna.ScFailed, ValueError, FileNotFoundError) as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/scrna/upload")
async def scrna_upload(file: UploadFile = File(...)):
    try:
        data = await file.read()
        return scrna.save_upload(file.filename, data)
    except scrna.ScFailed as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/scrna/annotate")
def scrna_annotate(body: AnnoBody):
    try:
        return scrna.annotate(body.job, body.mapping)
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.get("/scrna/fig/{job}/{name}")
def scrna_fig(job: str, name: str):
    try:
        return FileResponse(scrna.figure(job, name), media_type="image/png",
                            headers={"Cache-Control": "public, max-age=3600"})
    except FileNotFoundError as exc:
        raise HTTPException(404, "图不存在") from exc


class DiseaseBody(BaseModel):
    """疾病-靶点：mode = disease_to_targets / targets_to_diseases。"""
    mode: str = "disease_to_targets"
    names: list[str] = Field(default_factory=list)
    symbols: list[str] = Field(default_factory=list)
    limit: int = 1000
    local_example: bool = False


class EvidenceBody(BaseModel):
    local_example: bool = False
    disease: str
    symbols: list[str] = Field(default_factory=list)
    top: int = 10


class OverlapBody(BaseModel):
    local_example: bool = False
    background: str = ""
    disease: str
    targets: str
    limit: int = 5000


@router.get("/disease-target/fields")
def disease_target_manifest():
    return disease_target.manifest()


@router.get("/disease-target/status")
def disease_target_status():
    """探活：Open Targets 接口通不通。前端据此显示「预测服务可用」。"""
    return disease_target.status()


@router.get("/disease-target/search")
def disease_target_search(q: str, kind: str = "disease"):
    """输入框联想：疾病名或基因符号，返回 Open Targets 命中的标准实体。"""
    q = (q or "").strip()
    if len(q) < 2:
        return {"hits": []}
    try:
        entity = "target" if kind == "target" else "disease"
        return {"hits": disease_target._search(q, entity)[:8]}
    except disease_target.DiseaseTargetFailed:
        return {"hits": []}


@router.post("/disease-target")
def disease_target_run(body: DiseaseBody):
    try:
        if body.mode not in {"disease_to_targets", "targets_to_diseases"}:
            raise ValueError("未知检索方向")
        if body.mode == "targets_to_diseases":
            return disease_target.target_diseases(body.symbols, body.limit, local_example=body.local_example)
        return disease_target.disease_targets(body.names, body.limit, local_example=body.local_example)
    except (ValueError, disease_target.DiseaseTargetFailed) as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/disease-target/evidence")
def disease_target_evidence(body: EvidenceBody):
    try:
        return disease_target.evidence(body.disease, body.symbols or None,
                                       max(1, min(body.top, 25)), local_example=body.local_example)
    except (ValueError, disease_target.DiseaseTargetFailed) as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/disease-target/overlap")
def disease_target_overlap(body: OverlapBody):
    try:
        return disease_target.overlap(body.disease, body.targets, body.limit,
                                      background=body.background, local_example=body.local_example)
    except (ValueError, disease_target.DiseaseTargetFailed) as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/links")
def add_link(body: LinkBody):
    try:
        rec = tool_service.add_custom_link(body.name, body.url, body.use, body.tags, body.icon)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, "link": rec}


# 外链对所有用户共用，改和删只给管理员。添加仍沿用原有权限，新增条目不影响别人已有的内容。
@router.put("/links/{link_id}")
def update_link(link_id: str, body: LinkBody, admin: dict = Depends(admin_guard)):
    try:
        rec = tool_service.update_custom_link(
            link_id, body.name, body.url, body.use, body.tags, body.icon)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, "link": rec}


@router.delete("/links/{link_id}")
def delete_link(link_id: str, admin: dict = Depends(admin_guard)):
    try:
        tool_service.remove_custom_link(link_id)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    return {"ok": True}


@router.get("/jobs")
def jobs(limit: int = 20):
    return {"ok": True, "jobs": tool_service.list_jobs(limit)}


@router.get("/jobs/{job_id}")
def job(job_id: str):
    try:
        return {"ok": True, "job": tool_service.get(job_id)}
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.get("/file")
def file(path: str, max_chars: int = 20000):
    try:
        return {"ok": True, "text": tool_service.read_text(path, max_chars)}
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc


# ------------------------- 症状网络虚拟扰动 -------------------------
# 文章里的六类扰动做成可算的工具：网络给定 → 扰动 → 平衡重算 → 表格 / 曲线 / 顺序。
# 放在 /api/tools/net/* 下面沿用同一个 router，前端一处前缀。

class NetBody(BaseModel):
    model: str = "linear"
    mode: str = "ko"
    nodes: list[str] | None = None
    weights: list[list[float]] | None = None
    thresholds: list[float] | None = None
    targets: list[str] | None = None
    k: float | None = None
    direction: int = -1
    kmin: float = -3.0
    kmax: float = 3.0
    step: float = 0.25
    edges: list[list] | None = None
    groups: list[dict] | None = None
    pool: list[str] | None = None
    steps_max: int = 6


class NetText(BaseModel):
    text: str = ""


@router.get("/net/manifest")
def net_manifest():
    ex = net_perturb.example()
    return {"modes": [{"key": k, "cn": v} for k, v in net_perturb.MODES.items()],
            "example": ex,
            "models": [{"key": "linear", "cn": "线性阈值网络"},
                       {"key": "ising", "cn": "Ising 逻辑斯蒂网络"}]}


@router.post("/net/parse")
def net_parse(body: NetText):
    """边表文本 → 节点表 + 权重矩阵（前端「导入边表」用）。"""
    try:
        net = net_perturb.parse_edges(body.text)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"nodes": net["nodes"],
            "weights": [[round(float(x), 4) for x in row] for row in net["weights"].tolist()],
            "edges": net["edges"]}


@router.post("/net/run")
def net_run(body: NetBody):
    try:
        return net_perturb.run(body.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - 数值异常给 400，别让前端只看到 500
        raise HTTPException(400, f"扰动计算失败：{exc}") from exc


# ------------------------- 多组学智能融合 -------------------------
# 第 13 章（SNF / NMF 整合分型）与第 29—32 章（早/中/晚融合、缺失组学）落地接口。

class OmicsBody(BaseModel):
    task: str = "cluster"
    demo: bool = False
    blocks: list[dict] | None = None
    labels: list | str | None = None
    n_clusters: int = 3
    k: int = 20
    mu: float = 0.5
    t: int = 20
    cv: int = 5
    n_comp: int = 10
    lam: float = 1.0
    seed: int = 42


@router.get("/omics/manifest")
def omics_manifest():
    return {
        "tasks": [{"key": "cluster", "cn": "整合分型（无监督）"},
                  {"key": "predict", "cn": "融合预测（有监督）"}],
        "defaults": {"n_clusters": 3, "k": 20, "mu": 0.5, "t": 20, "cv": 5, "n_comp": 10, "lam": 1.0},
        "limit": {"samples": omics_fusion.MAX_SAMPLES, "features": omics_fusion.MAX_FEATURES},
    }


@router.get("/omics/demo")
def omics_demo():
    """示例数据（可直接另存为 CSV 看格式）：三个组学、180 样本、三簇。"""
    d = omics_fusion._demo()
    out = []
    for b in d["blocks"]:
        head = ["ID"] + b["features"]
        lines = [",".join(head)]
        for i, sid in enumerate(b["ids"]):
            lines.append(",".join([sid] + [f"{v:.4f}" for v in b["X"][i]]))
        out.append({"name": b["name"], "csv": "\n".join(lines)})
    return {"ok": True, "blocks": out,
            "labels": d["truth_bin"], "truth": d["truth"],
            "note": "首行表头，第一列是样本 ID，其余列是特征；各组学用同一套样本 ID。"}


@router.post("/omics/run")
def omics_run(body: OmicsBody):
    try:
        return omics_fusion.run(body.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except (np.linalg.LinAlgError, FloatingPointError) as exc:
        raise HTTPException(400, f"数值计算失败：{exc}") from exc


# ------------------------- 因果效应估计 -------------------------
# 《因果推断与机器学习》第 6—7、11、17 章：五种估计 + 平衡与 E-value 诊断。

class CausalBody(BaseModel):
    csv: str = ""
    demo: bool = False
    treat: str = "treat"
    outcome: str = "y"
    covars: list[str] = Field(default_factory=list)
    boot: int = 200
    seed: int = 42


@router.get("/causal/manifest")
def causal_manifest():
    return {
        "methods": [{"key": k, "cn": v[0]} for k, v in causal_effect.ESTIMATORS.items()],
        "limit": {"rows": causal_effect.MAX_ROWS, "covars": causal_effect.MAX_COVARS},
        "demo_columns": {"treat": "treat", "outcome": "y", "covars": ["age", "egfr", "bmi"]},
    }


@router.get("/causal/demo")
def causal_demo():
    d = causal_effect.demo()
    return {"ok": True, "csv": d["csv"], "truth": d["truth"],
            "note": "真实 ATE=2.0；处理分配依赖 age 与 egfr，所以未调整差异会高估。"}


@router.post("/causal/run")
def causal_run(body: CausalBody):
    try:
        return causal_effect.run(body.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except (np.linalg.LinAlgError, FloatingPointError) as exc:
        raise HTTPException(400, f"数值计算失败：{exc}") from exc


# ------------------------- 影像组学 ↔ 生物机制 -------------------------
# 《影像组学+生物机制深度研究指南》：影像特征 × 基因表达的关联扫描 + 机制轴评分。

class RadMechBody(BaseModel):
    rad_csv: str = ""
    expr_csv: str = ""
    demo: bool = False
    top_rad: int = 40
    top_gene: int = 2000
    q: float = 0.05
    labels: list | str | None = None


@router.get("/rad-mech/manifest")
def rad_mech_manifest():
    return {"mechanisms": list(rad_mech.GENE_SETS.keys()),
            "limit": {"samples": rad_mech.MAX_SAMPLES, "rad_features": rad_mech.MAX_FEATURES,
                      "genes": rad_mech.MAX_GENES},
            "note": "内置基因集是教科书级 marker 示例，正式分析请替换为 MSigDB Hallmark / GO / KEGG"}


@router.get("/rad-mech/demo")
def rad_mech_demo():
    d = rad_mech.demo()
    return {"ok": True, "rad_csv": d["rad_csv"], "expr_csv": d["expr_csv"], "truth": d["truth"]}


@router.post("/rad-mech/run")
def rad_mech_run(body: RadMechBody):
    try:
        return rad_mech.run(body.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except (np.linalg.LinAlgError, FloatingPointError) as exc:
        raise HTTPException(400, f"数值计算失败：{exc}") from exc


# ------------------------- CFD 数值校核与降阶 -------------------------
# 《基于 Fluent / OpenFOAM 与深度学习驱动的流体力学计算》里三件「算完必须做」的事：
# 网格无关性（GCI）、边界层首层高度（y+）、POD/DMD 降阶。求解器本身不在本机跑。

class CfdBody(BaseModel):
    mode: str = "gci"
    grids: list[dict] | None = None
    dim: int = 3
    fs: float = 1.25
    gci_limit: float = 0.05
    p_fixed: float | None = None
    rho: float = 998.2
    mu: float = 1.003e-3
    u: float = 0.0
    L: float = 0.0
    geom: str = "plate"
    yplus: float = 1.0
    growth: float = 1.2
    layers: int = 15
    first_layer: float | None = None
    csv: str = ""
    transpose: bool = False
    dt: float = 0.0
    modes: int = 0
    rank: int = 0


@router.get("/cfd/manifest")
def cfd_manifest():
    return {"modes": [{"key": k, "cn": v} for k, v in cfd_num.MODES.items()],
            "limits": {"space": cfd_num.MAX_SPACE, "time": cfd_num.MAX_TIME},
            "note": "求解器（OpenFOAM / Fluent）不在本机跑；这里做网格无关性、边界层设置与降阶分析。"}


@router.get("/cfd/demo")
def cfd_demo(mode: str = "gci"):
    try:
        return cfd_num.demo(mode)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/cfd/run")
def cfd_run(body: CfdBody):
    try:
        return cfd_num.run(body.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except (np.linalg.LinAlgError, FloatingPointError) as exc:
        raise HTTPException(400, f"数值计算失败：{exc}") from exc


# ------------------------- MM-PBSA 结合自由能 -------------------------
# 《计算机辅助药物设计与 Amber 分子动力学模拟》第三篇：分项汇总、不确定度、
# 收敛诊断、ΔG→Kd。能量分解表由 MMPBSA.py 产生，这里只做解读。

class MdBody(BaseModel):
    csv: str = ""
    csv_b: str = ""
    temp: float = 298.15
    heavy_atoms: int | None = None
    blocks: int = 5


@router.get("/md-bind/manifest")
def md_bind_manifest():
    return {"temp_default": 298.15,
            "entropy_note": "TdS / entropy / 熵罚 列按「熵罚」处理：ΔG = 能量项之和 + 熵罚，"
                            "熵罚为正表示熵损失削弱结合。",
            "note": "轨迹与能量表由 Amber MMPBSA.py 产出（frame,rep,VDWAALS,EEL,EGB,ESURF,TdS）。"}


@router.get("/md-bind/demo")
def md_bind_demo():
    d = md_bind.demo()
    return {"ok": True, "csv": d["csv"], "note": d["note"]}


@router.post("/md-bind/run")
def md_bind_run(body: MdBody):
    try:
        return md_bind.run(body.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except (np.linalg.LinAlgError, FloatingPointError) as exc:
        raise HTTPException(400, f"数值计算失败：{exc}") from exc


# ------------------------- 孟德尔随机化 -------------------------
# 《孟德尔随机化研究及其在临床医学应用》第五章：五种估计 + 六项敏感性分析。

class MrBody(BaseModel):
    csv: str = ""
    boot: int = 800
    seed: int = 42
    n_exp: float | None = None
    n_out: float | None = None


@router.get("/mr/manifest")
def mr_manifest():
    return {"methods": ["Wald 比值", "IVW（固定/随机）", "MR-Egger", "加权中位数", "简单中位数", "加权众数"],
            "diagnostics": ["Cochran Q / I²", "Egger 截距", "留一法", "离群点（Q 贡献）",
                            "F 统计量", "Steiger 方向性"],
            "columns": ["SNP", "beta_exp", "se_exp", "beta_out", "se_out (可选 pval_exp)"],
            "limit": {"snp": mendelian.MAX_SNP},
            "note": "输入 harmonized 汇总统计；不做 MR-PRESSO 的模拟版、MVMR 与非线性 MR。"}


@router.get("/mr/demo")
def mr_demo():
    d = mendelian.demo()
    return {"ok": True, "csv": d["csv"], "truth": d["truth"], "note": d["note"]}


@router.post("/mr/run")
def mr_run(body: MrBody):
    try:
        return mendelian.run(body.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except (np.linalg.LinAlgError, FloatingPointError) as exc:
        raise HTTPException(400, f"数值计算失败：{exc}") from exc


# ------------------------- 样本量与把握度 -------------------------

class SampleBody(BaseModel):
    design: str = "means2"
    mode: str = "n"
    alpha: float = 0.05
    sided: int = 2
    ratio: float = 1.0
    loss: float = 0.0
    power: float = 0.8
    n1: int = 0
    n2: int | None = None
    delta: float = 0.0
    sd: float = 0.0
    p1: float = 0.0
    p2: float = 0.0
    auc: float = 0.0
    hr: float = 0.0
    event_rate: float = 0.0


@router.get("/sample-size/manifest")
def sample_manifest():
    return {"designs": [{"key": k, "cn": v} for k, v in samplesize.DESIGNS.items()],
            "note": "两均数采用非中心 t 分布，两率采用合并方差正态近似，AUC 采用 Hanley–McNeil 方差，Cox 采用 Schoenfeld 事件法。"}


@router.get("/sample-size/demo")
def sample_demo(design: str = "means2"):
    try:
        return samplesize.demo(design)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/sample-size/run")
def sample_run(body: SampleBody):
    try:
        return samplesize.run(body.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


# ------------------------- 投稿图表体检 -------------------------
# 《科研可视化 Nature 级顶刊图表》第 8 章（配色）与第 10 章（发表级输出）：
# 尺寸换算、字号缩水、配色可辨性、导出图实测。

class FigConvertBody(BaseModel):
    journal: str = "nature"
    column: str = "single"
    width_mm: float | None = None
    height_mm: float | None = None
    dpi: float = 300
    canvas_px: float = 0
    font_pt: float = 0
    line_pt: float = 0


class FigPaletteBody(BaseModel):
    colors: list[str] | str


@router.get("/figspec/manifest")
def figspec_manifest():
    return fig_spec.MANIFEST


@router.get("/figspec/demo")
def figspec_demo(part: str = "convert"):
    try:
        return fig_spec.demo(part)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/figspec/convert")
def figspec_convert(body: FigConvertBody):
    try:
        return fig_spec.convert(body.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/figspec/palette")
def figspec_palette(body: FigPaletteBody):
    try:
        return fig_spec.palette(body.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


# ------------------------- LLM 不确定性与证据融合 -------------------------
# 《基于证据理论的大模型不确定性估计》第 2/4/5 章：DS 融合、自一致性与语义熵、
# 校准（ECE/Brier）与共形预测。

class UncBody(BaseModel):
    mode: str = "fuse"
    classes: str = ""
    table: str = ""
    answers: str = ""
    threshold: float = 0.6
    agree_threshold: float = 0.8
    bins: int = 10
    alpha: float = 0.1
    seed: int = 7


@router.get("/uncertainty/manifest")
def unc_manifest():
    return {"modes": [{"key": k, "cn": v} for k, v in uncertainty.MODES.items()],
            "limits": {"classes": uncertainty.MAX_CLASS, "answers": uncertainty.MAX_ANSWERS,
                       "rows": uncertainty.MAX_ROWS},
            "note": "不跑模型：mass、采样答案、预测概率都由你自己提供；这里只做融合与评估。"}


@router.get("/uncertainty/demo")
def unc_demo(mode: str = "fuse"):
    try:
        return uncertainty.demo(mode)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/uncertainty/run")
def unc_run(body: UncBody):
    try:
        return uncertainty.run(body.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except (np.linalg.LinAlgError, FloatingPointError) as exc:
        raise HTTPException(400, f"数值计算失败：{exc}") from exc


# ------------------------- 模型公平性体检 -------------------------

class FairBody(BaseModel):
    table: str = ""
    threshold: float = 0.5
    reference: str = ""
    boot: int = 400
    seed: int = 11


@router.get("/fairness/manifest")
def fair_manifest():
    return {"metrics": ["AUC", "敏感度", "特异度", "PPV", "FPR", "阳性率", "ECE"],
            "min_group": fairness.MIN_GROUP,
            "note": "只做审计，不做去偏；分组变量可能是代理变量，解释时要说明。"}


@router.get("/fairness/demo")
def fair_demo():
    d = fairness.demo()
    return {"ok": True, "table": d["table"], "note": d["note"]}


@router.post("/fairness/run")
def fair_run(body: FairBody):
    try:
        return fairness.run(body.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except (np.linalg.LinAlgError, FloatingPointError) as exc:
        raise HTTPException(400, f"数值计算失败：{exc}") from exc
