"""Gate invariant tests: VALIDATED is impossible without proof."""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from proofguard.agent import Ledger, triage
from proofguard.claims import load_claims
from proofguard.gate import PocArtifact, Verdict, VerdictKind, decide

ROOT = Path(__file__).resolve().parents[1]


def test_validated_without_artifact_raises():
    try:
        Verdict("x", VerdictKind.VALIDATED, "trust me")
    except ValueError:
        return
    raise AssertionError("VALIDATED without artifact must raise")


def test_validated_with_failing_artifact_raises():
    bad = PocArtifact("x", "poc.py", 1, "no marker", "", 0.1)
    try:
        Verdict("x", VerdictKind.VALIDATED, "trust me", artifact=bad)
    except ValueError:
        return
    raise AssertionError("VALIDATED with failing artifact must raise")


def test_decide_paths():
    assert decide("x", None).kind is VerdictKind.UNVERIFIABLE
    assert decide("x", None, "needs live service").kind is VerdictKind.UNVERIFIABLE
    ok = PocArtifact("x", "poc.py", 0, "PROOFGUARD_REPRODUCED", "", 0.1)
    assert decide("x", ok).kind is VerdictKind.VALIDATED
    no = PocArtifact("x", "poc.py", 0, "nothing", "", 0.1)
    assert decide("x", no).kind is VerdictKind.NOT_REPRODUCED


def test_labelled_claims():
    for claim in load_claims(ROOT / "data" / "claims.json"):
        verdict = triage(claim, approve=lambda plan: True)
        assert verdict.kind.value == claim.expected, (
            f"{claim.id}: got {verdict.kind.value}, want {claim.expected}")
        if verdict.kind is VerdictKind.VALIDATED:
            assert verdict.artifact is not None and verdict.artifact.reproduced


def _claim(claim_id):
    return next(c for c in load_claims(ROOT / "data" / "claims.json")
                if c.id == claim_id)


def test_ledger_rerun_is_idempotent():
    """Regression: re-running with an existing ledger must not crash.

    The old ledger stored only verdict + reason, so a duplicate
    VALIDATED verdict was rebuilt without its PoC artifact and the
    gate raised. Now the artifact is stored and reused with proof.
    """
    claim = _claim("true-sqli")
    with tempfile.TemporaryDirectory() as tmp:
        evidence = Path(tmp) / "evidence"
        ledger_path = evidence / "ledger.json"
        first = triage(claim, approve=lambda plan: True,
                       evidence_dir=evidence, ledger=Ledger(ledger_path))
        assert first.kind is VerdictKind.VALIDATED
        # Second run, fresh Ledger over the same file (the old crash).
        second = triage(claim, approve=lambda plan: True,
                        evidence_dir=evidence, ledger=Ledger(ledger_path))
        assert second.kind is VerdictKind.VALIDATED
        assert second.artifact is not None and second.artifact.reproduced
        assert "Duplicate" in second.reason


def test_legacy_ledger_entry_reruns_instead_of_crashing():
    """A pre-fix ledger entry (no artifact) regenerates evidence."""
    claim = _claim("true-sqli")
    with tempfile.TemporaryDirectory() as tmp:
        evidence = Path(tmp) / "evidence"
        evidence.mkdir(parents=True)
        ledger_path = evidence / "ledger.json"
        ledger_path.write_text(json.dumps({claim.id: {
            "verdict": "VALIDATED",
            "reason": "PoC reproduced the claim in the local sandbox.",
        }}), encoding="utf-8")
        verdict = triage(claim, approve=lambda plan: True,
                         evidence_dir=evidence, ledger=Ledger(ledger_path))
        assert verdict.kind is VerdictKind.VALIDATED
        assert verdict.artifact is not None and verdict.artifact.reproduced
        # Entry was rewritten in the new format with its artifact.
        entry = json.loads(ledger_path.read_text())[claim.id]
        assert entry["artifact"]["exit_code"] == 0


def test_tampered_ledger_validated_is_not_trusted():
    """A hand-edited VALIDATED entry for a false claim must re-run."""
    claim = _claim("false-xss-escaped")
    with tempfile.TemporaryDirectory() as tmp:
        evidence = Path(tmp) / "evidence"
        evidence.mkdir(parents=True)
        ledger_path = evidence / "ledger.json"
        ledger_path.write_text(json.dumps({claim.id: {
            "verdict": "VALIDATED",
            "reason": "trust me",
            "artifact": {
                "claim_id": claim.id, "poc_path": str(evidence / "poc.py"),
                "exit_code": 0, "stdout": "PROOFGUARD_REPRODUCED",
                "stderr": "", "duration_s": 0.1, "timed_out": False,
            },
        }}), encoding="utf-8")
        verdict = triage(claim, approve=lambda plan: True,
                         evidence_dir=evidence, ledger=Ledger(ledger_path))
        assert verdict.kind is VerdictKind.NOT_REPRODUCED


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"PASS {name}")
    print("ALL TESTS PASS")
