from __future__ import annotations

from typing import Dict, Mapping, MutableMapping


EXPLORATORY_ONLY = "exploratory_only"
ADVANCED_VALIDATION_SUMMARY_SCHEMA = (
    "huangsir.radiomics.advanced_validation_summary.v1"
)


def is_completed_advanced_validation(payload: object) -> bool:
    """Return whether payload is the one strict completed advanced summary.

    Advanced-validation evidence is security- and research-sensitive.  Keep a
    single allow-list predicate so unknown/missing schemas and lifecycle states
    cannot become report evidence merely because they are not on a failure
    blacklist.
    """

    return bool(
        isinstance(payload, Mapping)
        and payload.get("schema") == ADVANCED_VALIDATION_SUMMARY_SCHEMA
        and payload.get("ok") is True
        and payload.get("status") == "completed"
    )


def _text_values(value: object):
    if isinstance(value, (list, tuple, set)):
        values = value
    elif value:
        values = [value]
    else:
        values = []
    result = []
    for item in values:
        text = str(item or "").strip()
        if text and text not in result:
            result.append(text)
    return result


def exploratory_readiness_contract(payload: object) -> Dict[str, object]:
    """Return the explicit fail-closed readiness contract carried by payload."""

    mapping = payload if isinstance(payload, Mapping) else {}
    readiness = str(mapping.get("researchReadiness", "") or "").strip()
    is_exploratory = bool(
        mapping.get("formalValidationEligible") is False
        or readiness == EXPLORATORY_ONLY
    )
    if not is_exploratory:
        return {}
    gates = _text_values(mapping.get("readinessGates", []))
    for gate in _text_values(mapping.get("readinessGate", "")):
        if gate not in gates:
            gates.append(gate)
    warnings = _text_values(mapping.get("readinessWarnings", []))
    return {
        "researchReadiness": EXPLORATORY_ONLY,
        "formalValidationEligible": False,
        "readinessGate": gates[0] if gates else "exploratory_source_features",
        "readinessGates": gates or ["exploratory_source_features"],
        "readinessWarnings": warnings,
    }


def mark_exploratory_readiness(
    payload: MutableMapping[str, object],
    gate: object,
    warning: object,
) -> Dict[str, object]:
    """Irreversibly mark one payload as unsuitable for formal validation."""

    existing = exploratory_readiness_contract(payload)
    gates = _text_values(existing.get("readinessGates", []))
    for value in _text_values(gate):
        if value not in gates:
            gates.append(value)
    warnings = _text_values(existing.get("readinessWarnings", []))
    for value in _text_values(warning):
        if value not in warnings:
            warnings.append(value)
    payload.update(
        {
            "researchReadiness": EXPLORATORY_ONLY,
            "formalValidationEligible": False,
            "readinessGate": gates[0] if gates else "exploratory_source_features",
            "readinessGates": gates or ["exploratory_source_features"],
            "readinessWarnings": warnings,
        }
    )
    return exploratory_readiness_contract(payload)


def merge_exploratory_readiness(
    target: MutableMapping[str, object],
    *sources: object,
) -> Dict[str, object]:
    """Merge explicit exploratory contracts without ever promoting a source."""

    contracts = []
    own = exploratory_readiness_contract(target)
    if own:
        contracts.append(own)
    for source in sources:
        contract = exploratory_readiness_contract(source)
        if contract:
            contracts.append(contract)
    if not contracts:
        return {}
    gates = []
    warnings = []
    for contract in contracts:
        for gate in _text_values(contract.get("readinessGates", [])):
            if gate not in gates:
                gates.append(gate)
        for warning in _text_values(contract.get("readinessWarnings", [])):
            if warning not in warnings:
                warnings.append(warning)
    target.update(
        {
            "researchReadiness": EXPLORATORY_ONLY,
            "formalValidationEligible": False,
            "readinessGate": gates[0] if gates else "exploratory_source_features",
            "readinessGates": gates or ["exploratory_source_features"],
            "readinessWarnings": warnings,
        }
    )
    return exploratory_readiness_contract(target)


__all__ = [
    "ADVANCED_VALIDATION_SUMMARY_SCHEMA",
    "EXPLORATORY_ONLY",
    "exploratory_readiness_contract",
    "is_completed_advanced_validation",
    "mark_exploratory_readiness",
    "merge_exploratory_readiness",
]
