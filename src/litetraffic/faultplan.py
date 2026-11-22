"""The fault plan a run was executed under: a seed plus an ordered list of faults.

LiteTraffic records the plan as evidence; it does not inject faults. Whatever sits between the traffic and the
target (a fault proxy, say) applies the plan, and the run keeps a validated copy so a failure can be replayed.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Literal

from pydantic import Field, JsonValue

from litetraffic.modelbase import StrictModel

FAULT_PLAN = "fault_plan.json"


class Fault(StrictModel):
    kind: Literal["retry", "duplicate_delivery", "same_instant", "reorder", "delay", "restart"]
    target: str = Field(min_length=1)  # what the fault applies to, such as an operation tag or a dependency name
    params: dict[str, JsonValue] = Field(default_factory=dict)  # owned by whatever applies the plan; recorded as written


class FaultPlan(StrictModel):
    schema_version: Literal[1]
    seed: int = Field(strict=True)
    faults: list[Fault]  # empty is valid: a run explicitly under no faults


def load_fault_plan(path: Path, seed: int) -> tuple[dict, str]:
    """The validated plan and the sha256 of its canonical JSON. The plan's seed must be the run's seed."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except ValueError:
        raise ValueError(f"fault plan {path} is not valid JSON") from None
    plan = FaultPlan.model_validate(data).model_dump()
    if plan["seed"] != seed:
        raise ValueError(f"fault plan seed {plan['seed']} does not match run seed {seed}")
    canonical = json.dumps(plan, sort_keys=True, separators=(",", ":"))
    return plan, hashlib.sha256(canonical.encode()).hexdigest()
