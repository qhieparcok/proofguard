"""Future AGI integration — optional, env-gated, keyless by default.

Tracing (TraceAI) and evals (ai-evaluation) activate only when
FI_API_KEY / FI_SECRET_KEY are present in the environment (loaded from
.env locally, never committed). Without keys, ProofGuard runs fully
locally and these hooks are no-ops.
"""
from __future__ import annotations

import os
from contextlib import contextmanager


def tracing_enabled() -> bool:
    return bool(os.environ.get("FI_API_KEY") and os.environ.get("FI_SECRET_KEY"))


@contextmanager
def trace_run(project_name: str = "proofguard"):
    """Register TraceAI tracing for one agent run, if keys are present."""
    if not tracing_enabled():
        yield None
        return
    try:
        from fi_instrumentation import register
        from fi_instrumentation.fi_types import ProjectType
    except ImportError:
        yield None
        return
    provider = register(project_name=project_name,
                        project_type=ProjectType.OBSERVE)
    try:
        yield provider
    finally:
        provider.shutdown()


def evaluate_faithfulness(output: str, context: str):
    """ai-evaluation faithfulness eval; returns None without keys/package."""
    if not tracing_enabled():
        return None
    try:
        from fi.evals import evaluate
    except ImportError:
        return None
    return evaluate("faithfulness", output=output, context=context)
