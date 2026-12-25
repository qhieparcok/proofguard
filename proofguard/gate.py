"""The proof gate: deterministic verdict rules, no model opinion.

A claim can only become VALIDATED when a PoC artifact exists, ran in the
sandbox, exited 0, and printed the reproduction marker. The Verdict
constructor enforces this — there is no code path that emits VALIDATED
without evidence.
"""
from __future__ import annotations

import enum
from dataclasses import dataclass, field
from typing import Optional

REPRO_MARKER = "PROOFGUARD_REPRODUCED"


class VerdictKind(enum.Enum):
    VALIDATED = "VALIDATED"
    NOT_REPRODUCED = "NOT REPRODUCED"
    UNVERIFIABLE = "UNVERIFIABLE"


@dataclass(frozen=True)
class PocArtifact:
    """Evidence produced by the sandbox runner. Never hand-written."""
    claim_id: str
    poc_path: str
    exit_code: int
    stdout: str
    stderr: str
    duration_s: float
    timed_out: bool = False

    @property
    def reproduced(self) -> bool:
        return (
            not self.timed_out
            and self.exit_code == 0
            and REPRO_MARKER in self.stdout
        )


@dataclass(frozen=True)
class Verdict:
    claim_id: str
    kind: VerdictKind
    reason: str
    artifact: Optional[PocArtifact] = None
    evidence: tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if self.kind is VerdictKind.VALIDATED:
            if self.artifact is None or not self.artifact.reproduced:
                raise ValueError(
                    "VALIDATED requires a passing PoC artifact "
                    "(exit 0 + reproduction marker). No proof, no finding."
                )


def decide(claim_id: str, artifact: Optional[PocArtifact],
           unverifiable_reason: Optional[str] = None) -> Verdict:
    """Deterministic gate. Model output never reaches this function."""
    if unverifiable_reason:
        return Verdict(claim_id, VerdictKind.UNVERIFIABLE, unverifiable_reason)
    if artifact is None:
        return Verdict(claim_id, VerdictKind.UNVERIFIABLE,
                       "No PoC could be built for this claim.")
    if artifact.reproduced:
        return Verdict(
            claim_id, VerdictKind.VALIDATED,
            "PoC reproduced the claim in the local sandbox.",
            artifact=artifact,
            evidence=(artifact.poc_path, f"exit={artifact.exit_code}"),
        )
    if artifact.timed_out:
        return Verdict(claim_id, VerdictKind.NOT_REPRODUCED,
                       "PoC timed out in the sandbox; claim not reproduced.",
                       artifact=artifact)
    return Verdict(
        claim_id, VerdictKind.NOT_REPRODUCED,
        f"PoC ran (exit={artifact.exit_code}) without reproducing the claim.",
        artifact=artifact,
    )
