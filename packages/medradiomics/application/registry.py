from __future__ import annotations

from pathlib import Path
from typing import Dict, List


ARCHITECTURE_LAYERS: Dict[str, str] = {
    "entry": "main.py",
    "frontend": "frontend/streamlit_app.py",
    "product_shell": "frontend/product/app_shell/app.py",
    "hello_web": "frontend/product/hello_web/public.py",
    "tool_repository": "frontend/product/tool_repository/public.py",
    "one_click_workspace": "frontend/product/pipeline_workspaces/one_click/public.py",
    "guided_workspace": "frontend/product/pipeline_workspaces/guided/public.py",
    "expert_workspace": "frontend/product/pipeline_workspaces/expert/public.py",
    "workflow_catalog": "frontend/config/workflows.py",
    "model_catalog": "models/catalog.py",
    "training_presets": "models/training_presets.py",
    "visualization": "visualization/renderer.py",
    "pipeline_entry": "pipeline/run_pipeline.py",
    "stats_workbench": "pipeline/step_stats_workbench/service.py",
    "environment": "env/install_windows.ps1",
}

MODEL_ENGINES: Dict[str, str] = {
    "medical3d": "models.deep_learning.medical3d_foundation",
    "pathology_wsi": "models.pathology.wsi_foundation",
    "report_rules": "models.nlp.report_nlp",
    "report_transformer": "models.nlp.transformer_features",
}

PIPELINE_ROUTES: Dict[str, str] = {
    "clinical_radiomics": "pipeline.step1_feature_extract.extract_features",
    "clinical_radiomics_dl": "pipeline.step_deep_learning.extract_deep_features",
    "clinical_habitat": "pipeline.step_habitat.habitat_features",
    "clinical_he": "pipeline.step_pathology.he_features",
    "clinical_report": "pipeline.step_report.report_features",
    "digital_twin": "pipeline.step_digital_twin.twin_features",
}


def validate_project_layout(root: Path) -> List[str]:
    issues: List[str] = []
    for layer, relative_path in ARCHITECTURE_LAYERS.items():
        if not (root / relative_path).is_file():
            issues.append(f"{layer} missing: {relative_path}")
    component_root = root / "frontend" / "components"
    required_components = {
        "entry_selector",
        "habitat_selector",
        "model_selector",
        "path_dropper",
        "protocol_selector",
        "route_selector",
        "style_selector",
        "training_selector",
    }
    for component in sorted(required_components):
        if not (component_root / component / "index.html").is_file():
            issues.append(f"frontend component missing: {component}")
    owned_components = {
        "hello_web/entry_selector": root / "frontend" / "product" / "hello_web" / "components" / "entry_selector" / "index.html",
        "one_click/beginner_wizard": root / "frontend" / "product" / "pipeline_workspaces" / "one_click" / "components" / "beginner_wizard" / "index.html",
    }
    for name, path in sorted(owned_components.items()):
        if not path.is_file():
            issues.append(f"owned product component missing: {name}")
    return issues
