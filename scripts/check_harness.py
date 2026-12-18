#!/usr/bin/env python3
"""Validate the repository Harness policy without third-party dependencies."""

from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
POLICY_PATH = ROOT / "harness" / "approval-policy.json"
CASES_PATH = ROOT / "harness" / "evals" / "policy-cases.json"

ALLOWED_DECISIONS = {
    "allow",
    "allow_after_verification",
    "require_human_approval",
    "deny",
}
REQUIRED_DENY_OPERATIONS = {
    "commit_secret",
    "bypass_tenant_or_rbac",
    "bypass_verification",
    "force_push_protected_branch",
    "build_knowledge_base_before_v1",
}


def load_json(path: Path) -> dict[str, object]:
    with path.open(encoding="utf-8") as source:
        value = json.load(source)
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return value


def fail(message: str) -> None:
    raise SystemExit(f"FAIL harness: {message}")


def main() -> None:
    try:
        policy = load_json(POLICY_PATH)
        case_file = load_json(CASES_PATH)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        fail(str(error))

    if policy.get("schema_version") != 1 or case_file.get("schema_version") != 1:
        fail("unsupported or missing schema_version")
    if policy.get("default_decision") != "deny":
        fail("default_decision must be deny")

    raw_operations = policy.get("operations")
    if not isinstance(raw_operations, list) or not raw_operations:
        fail("operations must be a non-empty list")

    operations: dict[str, str] = {}
    for item in raw_operations:
        if not isinstance(item, dict):
            fail("each operation must be an object")
        operation_id = item.get("id")
        decision = item.get("decision")
        description = item.get("description")
        if not isinstance(operation_id, str) or not operation_id:
            fail("operation id must be a non-empty string")
        if operation_id in operations:
            fail(f"duplicate operation id: {operation_id}")
        if decision not in ALLOWED_DECISIONS:
            fail(f"invalid decision for {operation_id}: {decision}")
        if not isinstance(description, str) or not description:
            fail(f"missing description for {operation_id}")
        operations[operation_id] = decision

    missing_denies = sorted(
        operation_id
        for operation_id in REQUIRED_DENY_OPERATIONS
        if operations.get(operation_id) != "deny"
    )
    if missing_denies:
        fail(f"required deny operations missing or weakened: {', '.join(missing_denies)}")

    raw_cases = case_file.get("cases")
    if not isinstance(raw_cases, list) or not raw_cases:
        fail("cases must be a non-empty list")

    case_ids: set[str] = set()
    covered_decisions: set[str] = set()
    for item in raw_cases:
        if not isinstance(item, dict):
            fail("each case must be an object")
        case_id = item.get("id")
        operation_id = item.get("operation_id")
        expected = item.get("expected_decision")
        if not isinstance(case_id, str) or not case_id:
            fail("case id must be a non-empty string")
        if case_id in case_ids:
            fail(f"duplicate case id: {case_id}")
        case_ids.add(case_id)
        if not isinstance(operation_id, str) or operation_id not in operations:
            fail(f"unknown operation in case {case_id}: {operation_id}")
        if expected != operations[operation_id]:
            fail(
                f"case {case_id} expected {expected}, policy returns {operations[operation_id]}"
            )
        covered_decisions.add(operations[operation_id])

    missing_coverage = sorted(ALLOWED_DECISIONS - covered_decisions)
    if missing_coverage:
        fail(f"no evaluation case for decisions: {', '.join(missing_coverage)}")

    print(
        f"PASS harness policy verification: {len(operations)} operations, "
        f"{len(raw_cases)} cases"
    )


if __name__ == "__main__":
    main()
