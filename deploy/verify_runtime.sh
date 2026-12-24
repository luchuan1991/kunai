#!/usr/bin/env bash
# 运行时体检（只读）——输出控制在 1.5KB 内，适合通过 workbench exec 查看
PY=/opt/kunai/.venv/bin/python
$PY - <<'EOF'
import importlib, sys
groups = {
 "base": ["numpy","pandas","scipy","networkx","openpyxl","docx","jinja2"],
 "stat": ["statsmodels","lifelines","sklearn","patsy"],
 "viz":  ["matplotlib","seaborn","plotly","kaleido"],
 "ml":   ["xgboost","lightgbm","shap"],
 "med":  ["PIL","cv2","nibabel","SimpleITK","pydicom","rdkit"],
 "web":  ["fastapi","uvicorn","multipart","yaml"],
}
bad = []
for g, mods in groups.items():
    for m in mods:
        try:
            importlib.import_module(m)
        except Exception:
            bad.append(f"{g}:{m}")
import torch
print(f"python {sys.version.split()[0]}  torch {torch.__version__}  cuda={torch.cuda.is_available()}  "
      f"matmul={'ok' if float((torch.ones(32,32)@torch.ones(32,32)).sum())==32768 else 'bad'}")
print("py-missing:", " ".join(bad) if bad else "none")
EOF
Rscript -e 'pk <- c("jsonlite","survival","survey","mice","cmprsk","lavaan","lme4","meta","metafor","rms","tableone","MatchIt","glmnet","data.table","WeightIt","lmerTest","logistf","ResourceSelection","pROC","ggplot2","ggpubr","forestploter","readxl","writexl"); m <- pk[!vapply(pk, requireNamespace, logical(1), quietly=TRUE)]; cat("R", as.character(getRversion()), "missing:", if(length(m)) paste(m, collapse=",") else "none", "\n")' 2>/dev/null
printf 'zh-fonts: %s   ' "$(fc-list :lang=zh 2>/dev/null | wc -l)"
command -v xelatex >/dev/null && echo "xelatex: $(xelatex --version | head -1 | cut -c1-30)" || echo "xelatex: none"
printf 'health: %s   invite: %s\n' \
  "$(curl -s -o /dev/null -w '%{http_code}' --max-time 8 http://127.0.0.1:8000/api/health)" \
  "$(curl -s -o /dev/null -w '%{http_code}' --max-time 8 http://127.0.0.1:8000/invite.html)"
grep -c pay_qr /opt/kunai/webapp/static/invite.html 2>/dev/null | sed 's/^/invite_pay_qr_refs: /'
df -h / /data 2>/dev/null | awk 'NR>1{print "disk "$6": "$4" free ("$5" used)"}' | sort -u
