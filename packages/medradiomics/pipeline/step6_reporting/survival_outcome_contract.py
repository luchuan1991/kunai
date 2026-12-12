"""Evidence-bound survival outcome contract for formal reports.

The queue manifest declares which endpoint is intended, while the analysis
summaries record the columns that were actually consumed.  Reporting must keep
those two kinds of evidence separate and must never invent a reproducible
time-zero definition from column names.

Research layer: never imports Streamlit.  Python 3.7 compatible.
"""

from __future__ import annotations

from typing import Dict, List, Tuple


def _mapping(value: object) -> Dict[str, object]:
    return value if isinstance(value, dict) else {}


def _text(value: object) -> str:
    return str(value or "").strip()


def _execution_binding(
    source: str,
    summary: Dict[str, object],
    expected_time: str,
    expected_event: str,
    expected_time_unit: str,
) -> Dict[str, object]:
    time_column = _text(summary.get("timeColumn"))
    event_column = _text(summary.get("eventColumn"))
    present = bool(time_column or event_column)
    complete = bool(time_column and event_column)
    matches = bool(
        complete
        and expected_time
        and expected_event
        and time_column == expected_time
        and event_column == expected_event
    )
    if not present:
        status = "not_recorded"
    elif not complete:
        status = "incomplete"
    elif matches:
        status = "matched"
    else:
        status = "conflict"
    summary_units = [
        _text(summary.get(key)).casefold()
        for key in ("timeUnit", "survivalTimeUnit")
        if _text(summary.get(key))
    ]
    invalid_units = [
        value
        for value in summary_units
        if value not in {"days", "weeks", "months", "years"}
    ]
    unique_units = sorted(set(summary_units))
    summary_time_unit = unique_units[0] if len(unique_units) == 1 else ""
    if invalid_units or len(unique_units) > 1:
        time_unit_status = "conflict"
    elif not summary_units:
        time_unit_status = "not_recorded"
    elif not expected_time_unit:
        time_unit_status = "unbound_manifest_missing"
    elif summary_time_unit == expected_time_unit:
        time_unit_status = "matched"
    else:
        time_unit_status = "conflict"
    return {
        "source": source,
        "timeColumn": time_column,
        "eventColumn": event_column,
        "status": status,
        "matchesManifest": matches,
        "timeUnit": summary_time_unit,
        "timeUnitStatus": time_unit_status,
    }


def _time_zero_evidence(
    manifest: Dict[str, object],
    protocol_config: Dict[str, object],
) -> Dict[str, object]:
    """Return explicit time-zero evidence or the current system limitation.

    The current product does not collect a survival time-zero definition.  A
    future producer may persist ``survivalTimeZeroContract`` in the queue
    manifest, but it is accepted as verified only when both a reproducible
    definition and an evidence source are present.
    """

    declared = _mapping(manifest.get("survivalTimeZeroContract"))
    declared_status = _text(declared.get("status")).casefold()
    declared_definition = _text(declared.get("definition"))
    declared_source = _text(declared.get("evidenceSource"))
    if (
        declared_status == "verified"
        and declared_definition
        and declared_source
    ):
        return {
            "status": "verified",
            "definition": declared_definition,
            "evidenceSource": declared_source,
            "required": True,
            "policy": _text(declared.get("policy")),
            "currentExecution": _text(declared.get("currentExecution")),
        }

    protocol = _mapping(protocol_config.get("protocol"))
    outcome = _mapping(protocol.get("outcomeContract"))
    time_zero = _mapping(outcome.get("timeZero"))
    current_execution = _text(time_zero.get("currentExecution"))
    if not current_execution:
        current_execution = "临床表提供结局字段；系统不自动推断或验证 time-zero。"
    return {
        "status": "not_verified_by_system",
        "definition": "",
        "evidenceSource": "protocol.outcomeContract.timeZero.currentExecution",
        "required": bool(time_zero.get("required", True)),
        "policy": _text(time_zero.get("policy")),
        "currentExecution": current_execution,
    }


def build_survival_outcome_contract(
    manifest: Dict[str, object],
    protocol_config: Dict[str, object],
    base_summary: Dict[str, object],
    advanced_summary: Dict[str, object],
    task_id: str,
) -> Dict[str, object]:
    """Bind one survival endpoint to executed time/event columns, fail closed."""

    if _text(task_id).casefold() != "survival":
        return {
            "schema": "huangsir.radiomics.survival_outcome_contract.v1",
            "applicable": False,
            "status": "not_applicable_non_survival",
        }

    clinical_schema = _mapping(manifest.get("clinicalSchema"))
    selected = _mapping(clinical_schema.get("selectedSurvivalEndpoint"))
    endpoint_id = _text(selected.get("id"))
    time_column = _text(selected.get("timeColumn"))
    event_column = _text(selected.get("eventColumn"))
    manifest_time_units = [
        _text(value).casefold()
        for value in (
            selected.get("timeUnit"),
            clinical_schema.get("survivalTimeUnit"),
        )
        if _text(value)
    ]
    invalid_manifest_time_units = [
        value
        for value in manifest_time_units
        if value not in {"days", "weeks", "months", "years"}
    ]
    unique_manifest_time_units = sorted(set(manifest_time_units))
    manifest_time_unit_conflict = bool(
        invalid_manifest_time_units or len(unique_manifest_time_units) > 1
    )
    time_unit = (
        unique_manifest_time_units[0]
        if len(unique_manifest_time_units) == 1
        and not invalid_manifest_time_units
        else ""
    )
    manifest_complete = bool(endpoint_id and time_column and event_column)

    bindings = [
        _execution_binding(
            "analysis_summary",
            _mapping(base_summary),
            time_column,
            event_column,
            time_unit,
        ),
        _execution_binding(
            "advanced_validation_summary",
            _mapping(advanced_summary),
            time_column,
            event_column,
            time_unit,
        ),
    ]
    recorded_bindings = [item for item in bindings if item["status"] != "not_recorded"]
    matched_bindings = [item for item in bindings if item["status"] == "matched"]
    conflict_bindings = [
        item for item in bindings if item["status"] in {"incomplete", "conflict"}
    ]
    columns_bound = bool(manifest_complete and matched_bindings and not conflict_bindings)
    time_unit_conflict_bindings = [
        item
        for item in bindings
        if item.get("timeUnitStatus")
        in {"conflict", "unbound_manifest_missing"}
    ]
    time_unit_declared = bool(time_unit and not manifest_time_unit_conflict)

    protocol = _mapping(protocol_config.get("protocol"))
    outcome = _mapping(protocol.get("outcomeContract"))
    event_contract = _mapping(outcome.get("event"))
    time_zero = _time_zero_evidence(manifest, protocol_config)
    time_zero_verified = time_zero.get("status") == "verified"

    warnings: List[str] = []
    missing_fields = []
    for label, value in (
        ("endpointId", endpoint_id),
        ("timeColumn", time_column),
        ("eventColumn", event_column),
    ):
        if not value:
            missing_fields.append(label)
    if missing_fields:
        warnings.append(
            "生存终点契约缺少 {0}；报告不得宣称结局定义已完整锁定。".format(
                ", ".join(missing_fields)
            )
        )
    if manifest_complete and not recorded_bindings:
        warnings.append(
            "队列清单声明了生存终点，但分析摘要未记录实际 time/event 列，无法确认执行绑定。"
        )
    if conflict_bindings:
        warnings.append(
            "分析摘要记录的 time/event 列与队列清单冲突或不完整；报告不得合并解释这些结果。"
        )
    if manifest_time_unit_conflict or time_unit_conflict_bindings:
        warnings.append(
            "生存时间单位在队列清单或分析摘要之间冲突；报告不得解释任何预测时点。"
        )
    elif not time_unit_declared:
        warnings.append(
            "未声明生存时间单位；系统未根据列名或数值范围猜测，所有数值时间点均为单位未声明。"
        )
    if not time_zero_verified:
        warnings.append(
            "系统未自动推断或验证生存 time-zero；需由研究者补充可复现定义后，才能称预测时点已明确。"
        )

    if missing_fields:
        status = "incomplete"
    elif conflict_bindings or manifest_time_unit_conflict or time_unit_conflict_bindings:
        status = "conflict"
    elif not matched_bindings:
        status = "manifest_only_unconfirmed"
    elif not time_unit_declared:
        status = "bound_with_undeclared_time_unit"
    elif not time_zero_verified:
        status = "bound_with_unverified_time_zero"
    else:
        status = "bound"

    return {
        "schema": "huangsir.radiomics.survival_outcome_contract.v1",
        "applicable": True,
        "status": status,
        "endpointId": endpoint_id,
        "timeColumn": time_column,
        "eventColumn": event_column,
        "timeUnit": time_unit,
        "timeUnitStatus": (
            "conflict"
            if manifest_time_unit_conflict or time_unit_conflict_bindings
            else ("declared" if time_unit_declared else "not_declared")
        ),
        "eventCoding": _text(event_contract.get("coding")),
        "manifestEndpointComplete": manifest_complete,
        "columnsBoundToExecution": columns_bound,
        "executionBindings": bindings,
        "timeZeroStatus": time_zero.get("status"),
        "timeZeroDefinition": time_zero.get("definition", ""),
        "timeZero": time_zero,
        "outcomeDefinitionComplete": bool(
            columns_bound
            and time_zero_verified
            and time_unit_declared
            and not time_unit_conflict_bindings
        ),
        "evidenceSources": [
            "manifest.clinicalSchema.selectedSurvivalEndpoint",
        ]
        + [str(item["source"]) for item in matched_bindings]
        + [str(time_zero.get("evidenceSource", ""))],
        "warnings": warnings,
    }


def survival_outcome_rows(contract: Dict[str, object]) -> List[Dict[str, str]]:
    """Return core-result rows that disappear entirely for classification."""

    if not isinstance(contract, dict) or contract.get("applicable") is not True:
        return []

    def display(value: object) -> str:
        text = _text(value)
        return text if text else "未提供（契约不完整）"

    time_zero = _mapping(contract.get("timeZero"))
    if contract.get("timeZeroStatus") == "verified":
        time_zero_text = display(contract.get("timeZeroDefinition"))
    else:
        time_zero_text = _text(time_zero.get("currentExecution")) or "系统未自动推断或验证 time-zero"
    rows: List[Tuple[str, str]] = [
        ("生存终点 ID", display(contract.get("endpointId"))),
        ("随访时间列", display(contract.get("timeColumn"))),
        (
            "随访时间单位",
            display(contract.get("timeUnit"))
            if contract.get("timeUnitStatus") == "declared"
            else "未声明（系统未猜测）",
        ),
        ("事件指示列", display(contract.get("eventColumn"))),
        ("Time-zero 状态", time_zero_text),
    ]
    return [
        {"label": label, "base": value, "advanced": value}
        for label, value in rows
    ]


__all__ = ["build_survival_outcome_contract", "survival_outcome_rows"]
