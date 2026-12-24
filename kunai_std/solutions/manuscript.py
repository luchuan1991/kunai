"""English manuscript and submission materials bound to a single saved study run."""
from __future__ import annotations

import re

LABELS = {
    "模型": "Model", "95% 下限": "Lower 95%", "95% 上限": "Upper 95%", "维数": "Features",
    "临床": "Clinical", "组学": "Radiomics", "联合": "Combined", "瘤内": "Intratumoral",
    "瘤周": "Peritumoral", "超声": "Ultrasound", "双区生境": "Two habitats",
    "全容积": "Volume", "单切片": "Single slice", "三切片": "Three slices",
    "病理缩略图": "Slide thumbnail", "注意力 MIL": "Attention MIL", "主诉文本": "Clinical text",
    "宏平均 AUC": "Macro AUC", "平均 Dice": "Mean Dice", "空间先验": "Spatial prior",
    "标准差": "SD", "零重叠例数": "Zero overlap", "聚类数": "Clusters", "轮廓系数": "Silhouette",
    "最小簇样本数": "Smallest cluster", "校正模型": "Adjusted", "分组": "Group",
    "事件率": "Event rate", "例数": "N", "平均年龄": "Mean age", "平均 BMI": "Mean BMI",
    "对照组": "Control", "干预组": "Intervention", "网格": "Mesh", "应力偏差 %": "Deviation (%)",
    "应力 MPa": "Stress (MPa)", "位移 mm": "Displacement (mm)", "粗": "Coarse", "中": "Medium",
    "细": "Fine", "数据": "Data", "SNF 融合": "SNF", "转录组": "Transcriptomics",
    "蛋白质组": "Proteomics", "代谢组": "Metabolomics", "策略": "Strategy", "平均 AUC": "Mean AUC",
    "早期融合（拼接特征）": "Early fusion", "中期融合（各自降维后拼接）": "Intermediate fusion",
    "晚期融合（各自预测再平均）": "Late fusion", "匿名谱": "Profile", "余弦相似度": "Cosine similarity",
    "批次": "Batch", "平均绝对误差": "MAE", "均方根误差": "RMSE",
}

REFERENCES = {
    "report": "Collins GS et al. TRIPOD+AI statement. BMJ. 2024. doi:10.1136/bmj-2023-078378.",
    "bootstrap": "Efron B. Bootstrap methods. Annals of Statistics. 1979. doi:10.1214/aos/1176344552.",
    "dca": "Vickers AJ, Elkin EB. Decision curve analysis. Medical Decision Making. 2006. doi:10.1177/0272989X06295361.",
    "cox": "Cox DR. Regression models and life-tables. JRSS B. 1972. doi:10.1111/j.2517-6161.1972.tb00899.x.",
    "unet": "Ronneberger O, Fischer P, Brox T. U-Net. MICCAI. 2015. doi:10.1007/978-3-319-24574-4\\_28.",
    "seg": "Taha AA, Hanbury A. Metrics for evaluating 3D medical image segmentation. BMC Medical Imaging. 2015. doi:10.1186/s12880-015-0068-x.",
    "cluster": "Rousseeuw PJ. Silhouettes. Journal of Computational and Applied Mathematics. 1987. doi:10.1016/0377-0427(87)90125-7.",
    "snf": "Wang B et al. Similarity network fusion for aggregating data types on a genomic scale. Nature Methods. 2014. doi:10.1038/nmeth.2810.",
    "replicate": "Sandve GK et al. Ten simple rules for reproducible computational research. PLoS Computational Biology. 2013. doi:10.1371/journal.pcbi.1003285.",
}

# State only what the corresponding local experiment actually measured.
EXAMPLES = {
    22: ("Volumetric overlap of a slice-wise U-Net and a spatial prior",
         "Does a learned segmentation model improve overlap with reference masks?",
         "Whole images were resized to a 48 by 48 by 16 grid. Foreground voxels were projected to this grid. "
         "A two-level U-Net trained on maximal-lesion and random slices was compared with a 5 percent training-mask frequency prior. "
         "A fixed probability threshold of 0.5 was applied to all held-out slices. Dice was calculated per volume.",
         "The coarse grid changes lesion boundaries and may inflate small masks. Evaluation in native space with multiple readers is needed.",
         ["unet", "seg"]),
    23: ("Internal separation of pathology thumbnail colour clusters",
         "How does cluster separation vary with the number of groups?",
         "RGB means, standard deviations and lower quartiles were extracted from slide thumbnails. "
         "After standardisation, K-means was fitted with 2, 3 and 4 clusters using seed 42. The silhouette coefficient measured internal separation.",
         "Stain variation can drive apparent separation. Independent tissue annotations are needed to assess biological relevance.", ["cluster"]),
    24: ("Dynamic exposure and a binary outcome in simulated trajectories",
         "What association does the adjusted model estimate in simulated data?",
         "The trajectory example fitted a covariate-adjusted logistic model. Odds ratios and intervals were obtained from the fitted model.",
         "The association depends on simulation assumptions. Interpretation requires a measured exposure history and a justified adjustment set.", []),
    "ai_clinical": ("Group event rates in a simulated clinical dataset",
         "How large is the observed difference in event rates?",
         "Group-specific rates were computed alongside group sizes, mean ages and mean body mass indices.",
         "The comparison is descriptive. A causal interpretation requires a defined allocation mechanism and analysis of confounding.", []),
    "fea_bio": ("Mesh sensitivity of simulated stress and displacement estimates",
         "How sensitive are the supplied estimates to mesh resolution?",
         "Stress and displacement were compared across three simulated meshes. Relative stress deviation used the finest mesh as the denominator.",
         "The finest mesh is an internal reference. Validation requires independent measurements and documented boundary conditions.", []),
    "omics_cluster": ("Similarity network fusion in a simulated three-view dataset",
         "How well separated are the simulated groups after fusion?",
         "Three synthetic data views were integrated with similarity network fusion. The neighbourhood size was 20 and the number of clusters was three.",
         "Group separation can reflect the simulation design. Stability in independently measured samples remains unknown.", ["snf", "cluster"]),
    "omics_fusion": ("Comparing three fusion strategies in simulated multi-view prediction",
         "How does the point of fusion affect discrimination?",
         "Early concatenation, intermediate fusion and late averaging were compared using stratified five-fold validation.",
         "Variation across folds describes one simulated dataset. The ranking requires independent replication.", ["report"]),
    "tcm_perturb": ("Cosine similarity of anonymous simulated vectors",
         "How do signed similarities vary across anonymous profiles?",
         "Three six-dimensional example vectors were compared with one reference by cosine similarity.",
         "The anonymous scores support a numerical comparison only. Their clinical relevance is unknown.", []),
    "virtual_cell": ("Batch-level errors in anonymous simulated scores",
         "How does prediction error differ between the two batches?",
         "Eight anonymous score pairs were summarised by batch using mean absolute and root mean squared errors.",
         "The small synthetic example has no independent validation sample and cannot establish performance on real data.", []),
}


def tex(value):
    substitutions = {"\\": r"\textbackslash{}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}"}
    return re.sub(r"[\\%$&#_{}~^]", lambda m: substitutions.get(m[0], "\\" + m[0]), str(value))


def english(value):
    if not isinstance(value, str):
        return value
    return LABELS.get(value, value.replace("召回率 ", "Recall ").replace(" 簇", " clusters"))


def translated(report):
    return dict(columns=[english(v) for v in report["columns"]],
                rows=[[english(v) for v in row] for row in report["rows"]])


VALIDATION = {
    1: "Recalibrate the fitted predictions and measure performance in an independent cohort.",
    2: "Verify centre identifiers and repeat tuning with entire centres held out.",
    3: "Repeat extraction across several ring widths and quantify changes in discrimination.",
    4: "Audit modality matching and compare records with and without complete imaging.",
    5: "Compare random and pretrained initialisation across crop sizes in repeated validation.",
    6: "Measure the added value of learned features and assess calibration on independent data.",
    7: "Confirm centre provenance and acquisition consistency between modalities.",
    8: "Quantify spatial alignment between modalities before drawing conclusions about local correspondence.",
    9: "Vary the intensity cutoff and evaluate the repeatability of the resulting regions.",
    10: "Measure registration error using predefined landmarks before evaluating spatial fusion.",
    11: "Compare the current encoder with a pretrained counterpart on an independent test set.",
    12: "Compare pretrained volumetric encoders and assess sensitivity to image resolution.",
    13: "Use paired baseline and follow-up scans to estimate within-subject change.",
    14: "Check proportional hazards and assess calibration at prespecified follow-up times.",
    15: "Assess explanation stability and reproduce model outputs in the intended calculator.",
    16: "Evaluate high-resolution tissue tiles across centres with distinct staining protocols.",
    17: "Assess spatial heterogeneity and vary the peritumoral ring width.",
    18: "Repeat region delineation independently and quantify reader agreement.",
    19: "Obtain expert pathology labels and evaluate a model that incorporates multiple sequences.",
    20: "Evaluate calibration and decision utility separately for each class.",
    21: "Quantify agreement between repeated partitions and repeat measurements.",
    22: "Report native-space boundary distances against independent reader annotations.",
    23: "Obtain annotated tissue regions and replicate the clusters in an independent sample.",
    24: "Link measured trajectories to exposure monitoring and document potential confounders.",
    25: "Repeat the comparison at native resolution and in an independent centre.",
    26: "Assess external calibration of absolute risk at prespecified time points.",
    27: "Evaluate time-dependent calibration in an independent cohort with follow-up.",
    28: "Obtain the target network weights and compare architectures within the same cohort.",
    29: "Compare a pretrained encoder on an external sample.",
    30: "Obtain tile labels for a high-resolution, fully supervised comparison.",
    31: "Test high-resolution tiles and positional encodings independently across centres.",
    32: "Collect dated repeated observations to evaluate sequence models.",
    33: "Verify that all text preceded the outcome and audit for label leakage.",
    34: "Evaluate the target network weights and repeat training with each modality omitted.",
    35: "Assess external discrimination and calibration for individual classes.",
    36: "Quantify how replacing supplied annotations with automatic masks alters predictions.",
    37: "Examine sensitivity to slice thickness and generalisation to independent centres.",
    38: "Check agreement between offline and deployed predictions and assess external calibration.",
    39: "Validate performance at prespecified times in an independent survival cohort.",
    40: "Assess proportional hazards and validate any proposed binary endpoint separately.",
    41: "Test high-resolution tiles and assess risk calibration in an independent survival cohort.",
    42: "Isolate the contribution of each spatial scale and evaluate concordance externally.",
}


def _measurements(report, metric):
    key = report.get("no") or report.get("id")
    if key in EXAMPLES:
        return {
            22: "The reference was the supplied binary mask. The primary measure was the mean of the volume-level Dice coefficients. We also counted volumes with zero overlap.",
            23: "The unit of analysis was the slide thumbnail. We recorded the mean silhouette coefficient and the size of the smallest cluster for each partition.",
            24: "The outcome was a simulated binary event. The analysis estimated the adjusted odds ratio for the simulated exposure.",
            "ai_clinical": "The event rate was the proportion of records with an event in each simulated group. Group composition was summarised by age and body mass index.",
            "fea_bio": "The outputs were stress in megapascals and displacement in millimetres, evaluated at each mesh density.",
            "omics_cluster": "Mean silhouette coefficients described within-cluster cohesion relative to separation from neighbouring clusters.",
            "omics_fusion": "The outcome was the simulated class label. The analysis summarised discrimination by the mean and standard deviation of fold-specific AUC values.",
            "tcm_perturb": "Cosine similarity measured directional agreement between each profile and a common reference.",
            "virtual_cell": "Each pair comprised a predicted and observed score. Batch summaries retained both the mean absolute error and the root mean squared error.",
        }[key]
    if not report.get("no"):
        return f"The reported outcome measure was {metric}."
    outcome = {
        "C-index": "The duration field supplied follow-up time in the source units. The event indicator distinguished observed events (1) from censored observations (0).",
        "Macro AUC": "The label field contained four classes coded 0 through 3. We also measured recall within each class.",
        "AUC": "The label field defined the binary endpoint. We treated label 1 as positive and label 0 as negative.",
    }.get(metric, f"The reported measure was {metric}.")
    counts = re.search(r"原始 (\d+) 例，配对纳入 (\d+) 例", report["summary"])
    if counts:
        excluded = int(counts[1]) - int(counts[2])
        outcome += f" Matching complete predictor blocks by identifier excluded {excluded} of {counts[1]} records."
    return outcome


def _prediction(report, table):
    n = report["no"]
    rows = table["rows"]
    metric = table["columns"][1]
    combined = rows[-1][0] == "Combined"
    terms = [row[0] for row in rows if row[0] != "Combined"]
    endpoint = {"C-index": "survival", "Macro AUC": "four-class outcomes"}.get(metric, "a binary outcome")
    signals = ", ".join(terms[1:]) if combined else "clinical variables"
    title = f"Prediction of {endpoint} using {signals} in a local cohort"
    question = (f"Does adding candidate features ({signals}) improve discrimination over clinical variables alone?"
                if combined else f"How well do baseline clinical variables discriminate {endpoint}?")
    summary = report["summary"]
    counts = re.search(r"原始 (\d+) 例，配对纳入 (\d+) 例，训练 (\d+) 例，留出 (\d+) 例", summary)
    if counts:
        total, included, train, test = counts.groups()
        cohort = (f"Of {total} records, {included} had complete matched inputs. "
                  f"The training and evaluation sets contained {train} and {test} records, respectively.")
    else:
        cohort = summary.split("。")[0]
    groups = re.findall(r"(\d+) 组 (\d+)/(\d+)", summary)
    if groups:
        cohort += " Training and evaluation counts by label were " + ", ".join(
            f"{k} ({a}/{b})" for k, a, b in groups) + "."
    methods = ["We used the saved group assignments." if n != 1 else "A stratified random split reserved 20 percent for evaluation.",
               "We aligned complete inputs by record identifier and estimated scaling parameters on the training split."]
    refs = ["report", "bootstrap"]
    if "Radiomics" in terms:
        methods.append("The supplied radiomic feature matrix was joined to the clinical table by identifier.")
    if "CT/clinical.csv" in report["source"] and len(rows[0]) > 4 and rows[0][4] == 8:
        methods.append("The clinical block comprised chemotherapy, gender, age, body mass index, degree, T stage, smoking and drinking as coded in the source table.")
    if "Ultrasound" in terms:
        methods.append("Ultrasound features summarised the intensity distribution within the annotated region.")
    if "Slide thumbnail" in terms:
        methods.append("Slide thumbnails were summarised using channel means, standard deviations and lower quartiles.")
    if "Clinical text" in terms:
        methods.append("We fitted a character unigram and bigram TF-IDF vocabulary of up to 128 features in the training split.")
    if any(x in terms for x in ("Volume", "Single slice", "Three slices", "Intratumoral", "Peritumoral", "Two habitats")):
        methods.append("CT features included intensity means, standard deviations and the 10th, 50th and 90th percentiles.")
    if "Peritumoral" in terms:
        methods.append("The peritumoral ring extended two voxels outside the mask.")
    if "Two habitats" in terms:
        methods.append("The median intralesional intensity divided each lesion into two regions.")
    if "Single slice" in terms or "Three slices" in terms:
        methods.append("Slice selection used the largest annotated area and, for three-slice inputs, its two neighbours.")
    if report.get("training"):
        for log in report["training"]:
            key = log["model"]
            if key in ("mil", "transformer"):
                inputs = "64 tiles of RGB summaries per resized slide thumbnail"
            else:
                depth = {"cnn2": 1, "cnn25": 3, "cnn3": 8}[key]
                inputs = f"{depth} {'slice' if depth == 1 else 'slices'} from a 48 by 48 annotation-centred crop downsampled to 24 by 24"
            objective = "Cox partial likelihood" if metric == "C-index" else "cross-entropy"
            methods.append(f"We trained {english(log['name'])} on {inputs} for {len(log['history'])} epochs "
                           f"using Adam (learning rate {log['lr']}) and {objective}. Each encoder produced 12 features.")
    if combined:
        methods.append("The combined model concatenated the clinical and candidate feature blocks.")
    if metric == "C-index":
        refs.append("cox")
        methods.append("We fitted penalised Cox models with a penalty of 0.2 and assessed concordance.")
        if "Brier" in table["columns"][-1]:
            methods.append("The training median follow-up defined the exploratory horizon for inverse-probability-weighted AUC and Brier scores.")
    else:
        fit = "We fitted L2-regularised logistic regression"
        if n == 2 and "五折" in report["method"]:
            fit += " with five-fold stratified cross-validation within the training set, selecting C by mean validation AUC"
            choices = re.findall(r"([\w ]+) C=([\d.]+)", report["method"])
            if choices:
                fit += ". Selected values were " + ", ".join(f"{english(name.strip())} {c}" for name, c in choices)
        else:
            fit += " with inverse penalty strength 0.1"
        methods.append(fit + ".")
        if metric == "Macro AUC":
            methods.append("One-versus-rest areas under the curve were averaged equally across classes.")
        if report.get("diagnostics"):
            refs.append("dca")
            methods.append("We examined five calibration groups, Brier scores and exploratory decision curves over thresholds from 5 to 50 percent.")
    methods.append("We resampled held-out records 200 times with seed 42 to estimate percentile intervals. The fitted models remained fixed.")
    end = rows[-1]
    finding = f"The {end[0].lower()} model achieved {metric} {end[1]:.3f} (95% interval {end[2]:.3f} to {end[3]:.3f})."
    conclusion = "The estimate describes discrimination in the available evaluation sample."
    if combined:
        finding += f" The clinical comparator yielded {rows[0][1]:.3f}."
        delta = re.search(r"变化 ([+-][\d.]+)（配对 95% 区间 ([+-][\d.]+) 至 ([+-][\d.]+)", summary)
        if delta:
            diff, low, high = delta.groups()
            finding += f" The paired difference was {diff} (95% interval {low} to {high})."
            if float(low) <= 0 <= float(high):
                conclusion = "The paired interval spans zero. An incremental benefit remains uncertain."
            elif float(low) > 0:
                conclusion = "Discrimination improved in this split. Repeated comparisons across candidate analyses limit confirmatory interpretation."
            else:
                conclusion = "The combined model showed lower discrimination than the clinical comparator in this split."
    if report.get("diagnostics"):
        finding += f" The {end[0].lower()} model had a Brier score of {end[-1]:.3f}."
    limitation = ("The interval quantifies evaluation-sample variability conditional on the fitted model. "
                  "It omits uncertainty from refitting, feature selection and screening multiple candidate designs.")
    if "Slide thumbnail" in terms:
        limitation += " Thumbnail colour features may reflect staining differences and omit microscopic detail."
    if "CT/images" in report["source"]:
        limitation += " Annotation-dependent features require assessment of reader variability."
    if n in (13, 32):
        limitation += " Only one observation time was available, so longitudinal changes could not be assessed."
    return title, question, cohort, " ".join(methods), finding, conclusion, limitation, refs


def _content(report, table):
    key = report.get("no") or report.get("id")
    if key in EXAMPLES:
        title, question, methods, limitation, refs = EXAMPLES[key]
        rows = table["rows"]
        metric = table["columns"][1]
        if key == 22:
            sizes = re.search(r"训练 (\d+) 例，留出 (\d+)", report["summary"])
            cohort = f"Training included {sizes[1]} volumes and evaluation included {sizes[2]} volumes."
        elif key == 23:
            cohort = report["summary"].split()[0] + " slide thumbnails were available for exploratory clustering."
        else:
            cohort = "The analysis used simulated inputs. "
            size = re.search(r"(\d+)\s*(?:例|人|对)", report["source"] + report["summary"])
            if size:
                cohort += f"The example comprised {size[1]} observations."
        finding = metric + " was " + ", ".join(f"{row[1]:.3f} for {row[0]}" for row in rows) + "."
        if key == 24:
            finding = f"The adjusted odds ratio was {rows[0][1]:.3f} (95% interval {rows[0][2]:.3f} to {rows[0][3]:.3f})."
        if key == 22 and rows[-1][0] == "2D U-Net":
            conclusion = ("The learned model had lower mean overlap than the spatial prior." if rows[1][1] < rows[0][1]
                          else "The observed overlap warrants an independent comparison in native space.")
        else:
            conclusion = "The estimates are exploratory and specific to the supplied example."
        return title, question, cohort, methods, finding, conclusion, limitation, refs
    if report.get("no"):
        return _prediction(report, table)
    return (report["title"], report["question"], report["source"], report["method"],
            report["summary"], "These results describe the local example.", report["gap"], [])


def _table(table):
    def row(values):
        return " & ".join(tex(f"{x:.4f}" if isinstance(x, float) else x) for x in values) + r" \\"
    columns = table["columns"]
    body = "\n".join(row(r) for r in table["rows"])
    tabular = (r"\begin{tabular}{l" + "r" * (len(columns)-1) + "}\n" + r"\toprule" + "\n"
               + row(columns) + "\n" + r"\midrule" + "\n" + body + "\n" + r"\bottomrule" + "\n" + r"\end{tabular}")
    if len(columns) >= 6:
        return r"\resizebox{\linewidth}{!}{%" + "\n" + tabular + "}"
    return tabular


PREAMBLE = r"""% Compile with XeLaTeX twice. The numbered run supplies the figures.
\documentclass[11pt,a4paper]{article}
\usepackage[margin=24mm]{geometry}
\usepackage{graphicx,booktabs,xcolor,xeCJK,amsmath}
\definecolor{ink}{HTML}{153752}
\definecolor{accent}{HTML}{116E72}
\newcommand{\pending}[1]{\textcolor{brown}{[Pending: #1]}}
\setlength{\parindent}{0pt}
\setlength{\parskip}{5pt}
\setlength{\emergencystretch}{3em}
\renewcommand{\arraystretch}{1.22}
\begin{document}
"""


def generate(report):
    table = translated(report)
    title, question, cohort, methods, finding, conclusion, limitation, refs = _content(report, table)
    refs = [*refs, "replicate"]
    bibliography = "\n".join(r"\bibitem{" + k + "} " + REFERENCES[k] for k in refs)
    citation = r"\cite{" + ",".join(refs) + "}"
    metric = table["columns"][1]
    validation = ""
    if report.get("diagnostics"):
        validation = r"""
\begin{figure}[htbp]
\centering
\includegraphics[width=0.95\linewidth]{validation.png}
\caption{Calibration and net benefit in the held-out sample. Points represent groups of similar predicted probability. The thresholds are exploratory.}
\end{figure}
"""
    log = " ".join(f"{english(t['name'])} used {t['train']} training records. Its training loss changed from "
                   f"{t['history'][0]:.4f} to {t['history'][-1]:.4f} over {len(t['history'])} epochs."
                   for t in report.get("training", []))
    if "Combined" in [r[0] for r in table["rows"]]:
        context = ("Adding predictors increases the information available to a model but can also amplify sampling error. "
                   "A comparison on identical held-out records separates the effect of changing inputs from changes in the evaluation population.")
    else:
        context = f"The choice of evaluation measure determines what can be inferred from a comparison. We examined {metric} using a documented local example."
    abstract_method = ("We compared fitted models in the same held-out sample and resampled evaluation records to quantify uncertainty."
                       if report.get("no") and report["no"] not in EXAMPLES else methods)
    validation_plan = VALIDATION.get(report.get("no"))
    if validation_plan:
        limitation += " Further work should " + validation_plan[0].lower() + validation_plan[1:]
    if table["rows"][-1][0] == "Combined":
        best = max(table["rows"][:-1], key=lambda row: row[1])
        difference = table["rows"][-1][1] - best[1]
        discussion = (f"The strongest single block was {best[0]} ({metric} {best[1]:.3f}). "
                      f"The combined estimate differed from that block by {difference:+.3f}. "
                      "This comparison is descriptive because the leading block was identified after evaluation.")
    elif report.get("no") == 22 and table["rows"][-1][0] == "2D U-Net":
        discussion = ("The number of volumes with zero overlap was "
                      f"{table['rows'][-1][-1]} for U-Net and {table['rows'][0][-1]} for the prior. "
                      "Any overlap alone is an insufficient measure of boundary accuracy.")
    else:
        discussion = "The estimates in Table 1 depend on the selected inputs and the measurement protocol."
    return PREAMBLE + r"""
{\small\bfseries\color{accent} RESEARCH ARTICLE \quad / \quad LOCAL EXAMPLE \quad / \quad DRAFT}\par
{\LARGE\bfseries\raggedright\color{ink} """ + tex(title) + r"""\par}
\pending{Authors, affiliations, corresponding author and contact}

\section*{Abstract}
\textbf{Objective.} """ + tex(question) + r"""

\textbf{Methods.} """ + tex(abstract_method) + r"""

\textbf{Results.} """ + tex(cohort.split(" Training and evaluation")[0] + " " + finding) + r"""

\textbf{Conclusion.} """ + tex(conclusion) + r"""

\textbf{Keywords.} """ + tex(metric + ", reproducibility, " + table["rows"][0][0] + ", exploratory analysis") + r"""

\section{Introduction}
""" + tex(context) + r"""
\pending{Clinical context, prior evidence and the specific unresolved question with citations}

This study addressed the following question. """ + tex(question) + r"""

\section{Methods}
\subsection{Design and data}
""" + tex(cohort) + r"""
\pending{Study setting, dates, eligibility, exclusions, provenance and sample size justification}

\subsection{Outcomes and measurements}
""" + tex(_measurements(report, metric)) + r"""
\pending{Primary endpoint, reference standard, measurement window and missing data assessment}

\subsection{Statistical analysis}
""" + tex(methods) + r"""
The methodological references for this analysis and its reporting are """ + citation + r""".

\section{Results}
""" + tex(finding) + "\n\n" + tex(log) + r"""
\begin{table}[htbp]
\centering
\caption{Estimates from the local analysis.}
\small
""" + _table(table) + r"""
\end{table}

\begin{figure}[htbp]
\centering
\includegraphics[width=0.9\linewidth,height=0.32\textheight,keepaspectratio]{figure.png}
\caption{""" + tex(metric + " by analysis group." + (" Horizontal lines show 95% intervals." if "Lower 95%" in table["columns"] else "")) + r"""}
\end{figure}
""" + validation + r"""
\section{Discussion}
""" + tex(discussion) + r"""
\pending{Compare the findings with relevant published studies and explain discordant results}

\subsection{Limitations and further validation}
""" + tex(limitation) + r"""
\pending{Independent validation, sensitivity analyses and potential sources of bias}

\section{Conclusion}
""" + tex(conclusion) + r""" The results should be interpreted within the scope of this example.

\section*{Declarations}
\textbf{Ethics and consent.} \pending{Committee, protocol number, consent or documented exemption}

\textbf{Data and code availability.} \pending{Access conditions, permissions, repository and software versions}

\textbf{Contributions.} \pending{Contributor roles and approval of the final text}

\textbf{Funding.} \pending{Funding sources, award numbers and sponsor roles}

\textbf{Competing interests.} \pending{Disclosures from all authors}

\textbf{Acknowledgements.} \pending{Acknowledgements and disclosure of writing assistance}

\begin{thebibliography}{99}
""" + bibliography + r"""
\end{thebibliography}

\section*{Supplementary material}
The accompanying archive contains the tabulated estimates, figures and computational record for run \texttt{""" + tex(report["run"]) + r"""}.
\end{document}
"""
