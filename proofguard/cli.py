"""CLI: python -m proofguard.cli data/claims.json [--yes]"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .agent import Ledger, triage
from .claims import load_claims


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="proofguard")
    ap.add_argument("claims", help="JSON file of claims")
    ap.add_argument("--yes", action="store_true",
                    help="approve PoC execution without prompting")
    ap.add_argument("--evidence", default="evidence")
    ap.add_argument("--ledger", default="evidence/ledger.json")
    args = ap.parse_args(argv)

    def approve(plan: str) -> bool:
        if args.yes:
            print(f"[plan] {plan} -> approved (--yes)")
            return True
        return input(f"[plan] {plan} [y/N] ").strip().lower() == "y"

    ledger = Ledger(args.ledger)
    failures = 0
    for claim in load_claims(args.claims):
        verdict = triage(claim, approve=approve,
                         evidence_dir=args.evidence, ledger=ledger)
        mark = ""
        if claim.expected:
            ok = verdict.kind.value == claim.expected
            mark = f"  expected={claim.expected} {'OK' if ok else 'MISMATCH'}"
            failures += 0 if ok else 1
        print(f"{claim.id}: {verdict.kind.value} — {verdict.reason}{mark}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
