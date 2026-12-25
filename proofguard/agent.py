"""Agent core: claim -> ground -> plan -> (human approval) -> sandbox -> gate.

Phase 1 is deliberately deterministic: claims arrive with a candidate PoC
(hand-written or model-written in later phases), the human approves
execution, the sandbox runs it, and the gate decides. The model can
propose; it can never validate.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .claims import Claim
from .gate import REPRO_MARKER, PocArtifact, Verdict, VerdictKind, decide
from .sandbox import run_poc
from .tracing import trace_run


def _fingerprint(claim: Claim) -> str:
    """Bind a ledger entry to the exact claim + PoC that produced it.

    If the claim text or PoC changes under the same id, the fingerprint
    changes and the old verdict must not be reused.
    """
    payload = "\0".join([
        claim.id, claim.location, claim.source_text, claim.poc or "",
        claim.unverifiable_reason or "",
    ])
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _artifact_to_dict(artifact: PocArtifact) -> dict:
    return {
        "claim_id": artifact.claim_id,
        "poc_path": artifact.poc_path,
        "exit_code": artifact.exit_code,
        "stdout": artifact.stdout,
        "stderr": artifact.stderr,
        "duration_s": artifact.duration_s,
        "timed_out": artifact.timed_out,
    }


def _artifact_from_dict(data: object) -> PocArtifact | None:
    if not isinstance(data, dict):
        return None
    try:
        return PocArtifact(
            claim_id=str(data["claim_id"]),
            poc_path=str(data["poc_path"]),
            exit_code=int(data["exit_code"]),
            stdout=str(data["stdout"]),
            stderr=str(data["stderr"]),
            duration_s=float(data["duration_s"]),
            timed_out=bool(data.get("timed_out", False)),
        )
    except (KeyError, TypeError, ValueError):
        return None


def _evidence_on_disk(artifact: PocArtifact) -> bool:
    """A reused VALIDATED verdict must still point at its evidence bundle.

    The stored artifact alone is not trusted: the PoC file must exist and
    the captured output next to it must show exit 0 + the marker. Anything
    else (legacy entry, deleted bundle, hand-edited ledger) falls through
    to a fresh sandbox run instead of being believed.
    """
    poc_path = Path(artifact.poc_path)
    output_path = poc_path.with_name("output.txt")
    if not poc_path.is_file() or not output_path.is_file():
        return False
    try:
        output = output_path.read_text(encoding="utf-8")
    except OSError:
        return False
    return "exit_code=0" in output and REPRO_MARKER in output


class Ledger:
    """Findings memory: past verdicts, duplicate recognition.

    Entries store the full PoC artifact and a claim fingerprint alongside
    the verdict, so a duplicate VALIDATED verdict can be rebuilt *with*
    its proof (the gate constructor still checks it) instead of crashing
    or, worse, being trusted without evidence.
    """

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.entries: dict[str, dict] = {}
        if self.path.exists():
            self.entries = json.loads(self.path.read_text(encoding="utf-8"))

    def lookup(self, claim: Claim) -> dict | None:
        return self.entries.get(claim.id)

    def write(self, verdict: Verdict, claim: Claim | None = None) -> None:
        entry: dict = {
            "verdict": verdict.kind.value, "reason": verdict.reason,
        }
        if claim is not None:
            entry["fingerprint"] = _fingerprint(claim)
        if verdict.artifact is not None:
            entry["artifact"] = _artifact_to_dict(verdict.artifact)
        self.entries[verdict.claim_id] = entry
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.entries, indent=2),
                             encoding="utf-8")


def _reuse_past_verdict(claim: Claim, past: dict) -> Verdict | None:
    """Rebuild a duplicate verdict, or None if it must be re-triaged.

    Reuse is refused (and the claim is re-run from scratch) when the
    entry is legacy (no artifact/fingerprint), the claim changed since,
    the verdict value is unknown, or a VALIDATED entry's artifact does
    not reproduce / its evidence bundle is gone. The gate is never
    bypassed: a reused VALIDATED still carries a passing artifact.
    """
    if past.get("fingerprint") != _fingerprint(claim):
        return None
    try:
        kind = VerdictKind(past["verdict"])
    except (KeyError, ValueError):
        return None
    artifact = _artifact_from_dict(past.get("artifact"))
    if kind is VerdictKind.VALIDATED:
        if artifact is None or not artifact.reproduced:
            return None
        if not _evidence_on_disk(artifact):
            return None
    reason = past.get("reason", "")
    return Verdict(claim.id, kind,
                   f"Duplicate of a past claim: {reason}",
                   artifact=artifact,
                   evidence=(artifact.poc_path,
                             f"exit={artifact.exit_code}")
                   if artifact is not None else ())


def triage(claim: Claim, approve=lambda plan: True,
           evidence_dir: str | Path | None = None,
           ledger: Ledger | None = None) -> Verdict:
    with trace_run():
        if ledger is not None and (past := ledger.lookup(claim)):
            if (reused := _reuse_past_verdict(claim, past)) is not None:
                return reused
            # Stale / legacy / unverifiable ledger entry: fall through
            # and regenerate the evidence with a fresh sandbox run.
        if not claim.grounded:
            verdict = decide(claim.id, None,
                             "Claim location is not cited in its source text "
                             "(grounding failed).")
        elif claim.unverifiable_reason:
            verdict = decide(claim.id, None, claim.unverifiable_reason)
        elif not claim.poc:
            verdict = decide(claim.id, None,
                             "No falsification PoC could be built.")
        else:
            plan = (f"Run PoC for '{claim.title}' ({claim.vuln_class} at "
                    f"{claim.location}) in local sandbox?")
            if not approve(plan):
                verdict = decide(claim.id, None,
                                 "Human rejected PoC execution.")
            else:
                artifact = run_poc(claim.id, claim.poc,
                                   evidence_dir=evidence_dir)
                verdict = decide(claim.id, artifact)
        if ledger is not None:
            ledger.write(verdict, claim)
        return verdict
