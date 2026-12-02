"""Testes para configuracao da Release Candidate RC1 e relatorio de regressao (Issue #62)."""

import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_release_please_not_pinned_after_rc1():
    """Apos publicar a v1.0.0-rc.1, o release-please nao pode continuar fixado na RC."""
    config_path = REPO_ROOT / "release-please-config.json"
    data = json.loads(config_path.read_text(encoding="utf-8"))

    assert data.get("include-component-in-tag") is False
    pkg = data["packages"]["."]
    assert "prerelease" not in pkg
    assert "prerelease-type" not in pkg
    assert "release-as" not in pkg

    manifest = json.loads((REPO_ROOT / ".release-please-manifest.json").read_text(encoding="utf-8"))
    assert re.fullmatch(r"1\.0\.0-rc\.\d+|[1-9]\d*\.\d+\.\d+", manifest["."])


@pytest.fixture
def pr_title_workflow():
    workflow_path = REPO_ROOT / ".github" / "workflows" / "pr-title.yml"
    return yaml.safe_load(workflow_path.read_text(encoding="utf-8"))


@pytest.fixture
def freeze_step(pr_title_workflow):
    steps = pr_title_workflow["jobs"]["pr-title"]["steps"]
    freeze_steps = [s for s in steps if "Code Freeze" in s.get("name", "")]
    assert len(freeze_steps) == 1
    return freeze_steps[0]


def test_code_freeze_policy_enforced_in_pr_title_workflow(pr_title_workflow, freeze_step):
    """O gate usa metadados do evento e a variavel administrada pelo repositorio."""
    # PyYAML usa o esquema YAML 1.1, no qual a chave "on" se torna True.
    assert set(pr_title_workflow[True]) == {"pull_request"}
    assert pr_title_workflow["jobs"]["pr-title"]["permissions"] == {"pull-requests": "read"}
    assert freeze_step["env"]["CODE_FREEZE_DATE"] == "2026-11-26"
    assert freeze_step["env"]["FREEZE_END_DATE"] == "2026-12-09"
    assert freeze_step["env"]["APPROVED_PRS"] == "${{ vars.CODE_FREEZE_APPROVED_PRS }}"
    assert freeze_step["env"]["PR_NUMBER"] == "${{ github.event.pull_request.number }}"
    assert freeze_step["env"]["PR_BASE"] == "${{ github.event.pull_request.base.ref }}"
    assert freeze_step["shell"] == "python"


@pytest.mark.parametrize(
    "title,approved,base,start_offset,end_offset,expected_exit",
    [
        ("feat: novo", "", "dev", 0, 0, 1),
        ("feat(scope)!: novo", "dev#4220\nmain#422", "dev", -2, 0, 1),
        ("feat!: novo", "dev#*\ndev#42", "dev", 0, 2, 1),
        ("feat: novo", "dev#422", "main", -1, 1, 1),
        ("feat(api): novo", "dev#128\ndev#422\nmain#431", "dev", 0, 0, 0),
        ("fix(api): corrigir", "", "dev", 0, 0, 0),
        ("feat: novo", "", "dev", -2, -1, 0),
        ("feat: novo", "", "dev", 1, 2, 0),
    ],
)
def test_freeze_decision(
    freeze_step, title, approved, base, start_offset, end_offset, expected_exit
):
    today = datetime.now(timezone.utc).date()
    result = subprocess.run(
        [sys.executable, "-c", freeze_step["run"]],
        env={
            **os.environ,
            "PR_NUMBER": "422",
            "PR_BASE": base,
            "PR_TITLE": title,
            "APPROVED_PRS": approved,
            "CODE_FREEZE_DATE": str(today + timedelta(days=start_offset)),
            "FREEZE_END_DATE": str(today + timedelta(days=end_offset)),
        },
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == expected_exit, result.stderr
    if expected_exit:
        assert "::error::Code freeze ativo" in result.stderr


def test_validation_report_records_complete_rc1_regression():
    """Garante que a regressao completa (pytest, vitest, evals, smoke) consta no relatorio."""
    report = (REPO_ROOT / "docs" / "planning" / "VALIDATION_REPORT.md").read_text(encoding="utf-8")
    delivery_plan = (REPO_ROOT / "docs" / "planning" / "DELIVERY_PLAN_2026_12_05.md").read_text(
        encoding="utf-8"
    )

    assert "v1.0.0-rc.1" in report
    assert "pytest" in report
    assert "vitest" in report
    assert "eval_pipeline.py" in report
    assert "smoke_test.py" in report
    assert "Code Freeze (26/11/2026)" in delivery_plan
    assert "v1.0.0-rc.1" in delivery_plan
