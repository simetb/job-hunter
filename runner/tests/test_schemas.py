"""The schemas the AI answers with must use the same keys as the backend models that store the result.

They are written by hand on both sides, so a renamed key only fails at run time, after the AI has worked.
"""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app import models  # noqa: E402

# Keys the runner adds or removes before the result reaches the backend (see agent.py).
RUNNER_ONLY = {"error", "browser"}
SCHEMA_MODEL = {
    "analysis": models.Analysis,
    "companies": models.CompanyScan,
    "cv": models.GeneratedCv,
    "improvement": models.ProfileImprovement,
    "interview": models.InterviewRound,
    "portals": models.PortalScan,
    "profile": models.CvProfile,
    "review": models.Review,
    "apply": models.ApplyOutcome,
    "evaluation": models.JobDetails,
}


def keys(schema: object, found: set[str]) -> set[str]:
    if isinstance(schema, dict):
        found.update(schema.get("properties", {}))
        for value in schema.values():
            keys(value, found)
    elif isinstance(schema, list):
        for value in schema:
            keys(value, found)
    return found


@pytest.mark.parametrize("name", sorted(SCHEMA_MODEL))
def test_schema_keys_match_backend_model(name: str) -> None:
    schema = json.loads((ROOT / "runner" / f"{name}.schema.json").read_text("utf-8"))
    if name == "evaluation":  # agent.py adds `analysis` to it; the job is what the AI writes
        schema = schema["properties"]["job"]
    for key in RUNNER_ONLY:
        schema["properties"].pop(key, None)
    runner = keys(schema, set())
    backend = keys(SCHEMA_MODEL[name].model_json_schema(), set())
    assert runner == backend


def test_search_schema_uses_job_keys() -> None:
    schema = json.loads((ROOT / "runner" / "results.schema.json").read_text("utf-8"))
    job = keys(schema["properties"]["jobs"], set())
    # `portal` is set by the backend, not by the AI.
    assert job == keys(models.Job.model_json_schema(), set()) - {"portal"}
