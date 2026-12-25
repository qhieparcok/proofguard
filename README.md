# ProofGuard

**A security-triage agent that is not allowed to call a finding "real" until
it has reproduced it.** Every claim must carry a runnable proof, or it is
rejected as a hallucination.

Future AGI Hacks · Track 02 — Engineering at enterprise scale · solo (qhieparcok)

## The problem

Engineering and security teams drown in scanner output and AI-generated
"vulnerabilities" that don't reproduce. Triage time is burned proving
negatives, and a confident-but-wrong agent makes it worse: it invents
findings, cites code that doesn't say what it claims, and files noise.

## How ProofGuard avoids hallucinating

Hallucination is not reduced by prompting — it is made **unrepresentable**
in the output schema:

1. **Grounding** — a claim's location must be cited in its source text, or
   it is rejected before anything runs.
2. **Falsification plan + human approval** — the agent shows the PoC it
   intends to run; a human approves execution.
3. **Sandbox execution** — the PoC runs locally in an isolated temp dir
   with a hard timeout and captured output. Local code only, never live
   targets.
4. **Deterministic proof gate** — the verdict is a rule, not a model
   opinion:
   - PoC reproduces (exit 0 + reproduction marker) → `VALIDATED`
   - PoC runs but does not reproduce → `NOT REPRODUCED`
   - No test can be built / needs a live service → `UNVERIFIABLE`
   - The `Verdict` constructor **raises** if `VALIDATED` is attempted
     without a passing PoC artifact. No proof, no finding.
5. **Memory** — a findings ledger recognises duplicate claims and reuses
   past verdicts. Ledger entries store the full PoC artifact and a claim
   fingerprint, so a reused `VALIDATED` verdict still carries its proof
   and is verified against the evidence bundle on disk; stale, legacy,
   or tampered entries are re-run in the sandbox instead of trusted.
   Nothing is filed automatically; human approval is the final gate.

## Quick start

```bash
python3 -m proofguard.cli data/claims.json --yes
python3 tests/test_gate.py
```

No dependencies, no API keys needed for the local run. The labelled test
set in `data/claims.json` contains 32 claims — 12 true bugs, 12 false
claims, and 8 unverifiable claims; the CLI checks each verdict against
its label. Current result: **32/32 verdicts match their labels,
0 false VALIDATED** (see `evidence-run.txt`, which also shows a second
CLI run reusing the findings ledger without re-executing PoCs).


## Architecture

```
claim ──> grounding check ──> falsification plan ──> human approval
              │ fail                │                     │
              ▼                     ▼                     ▼
        UNVERIFIABLE          PoC source            sandbox runner
                                                      (temp dir, timeout)
                                                            │
                                                            ▼
                                                   deterministic gate
                                                  /        |         \
                                            VALIDATED  NOT REPRODUCED  UNVERIFIABLE
                                            (only with passing PoC artifact)
                                                            │
                                                            ▼
                                              evidence bundle + ledger
```

## Results

| Metric | Result |
|---|---|
| Labelled claims | 32 (12 true / 12 false / 8 unverifiable) |
| Verdicts matching labels | 32/32 |
| False VALIDATED | 0 |
| Gate invariant tests | 7/7 PASS |
| Dependencies (local run) | 0 |

## Future AGI integration (tracing + evals)

TraceAI tracing and ai-evaluation hooks are wired behind environment
variables and activate when keys are present — the agent runs keyless
locally and traced in the cloud with the same code:

```bash
pip install fi-instrumentation-otel traceai-openai ai-evaluation
cp .env.example .env   # fill FI_API_KEY / FI_SECRET_KEY, never commit .env
python3 -m proofguard.cli data/claims.json --yes
```

- **Tracing**: `proofguard/tracing.py` registers TraceAI
  (`project_name="proofguard"`) around every triage run.
- **Evals**: faithfulness evals compare verdict text against the evidence
  bundle; a custom gate eval asserts "VALIDATED implies passing PoC
  artifact exists" (must be 100%).

## Layout

```
proofguard/   agent core, proof gate, sandbox runner, claims, tracing, CLI
data/         labelled claim test set
tests/        gate invariant tests
evidence/     PoC + output bundles per claim (generated)
```

## Status

Phase 1 (scaffold): gate, sandbox, grounding, ledger, CLI, 32-claim
labelled test set (12 true / 12 false / 8 unverifiable, 32/32 correct,
0 false VALIDATED), idempotent ledger re-runs, keyless local run,
env-gated Future AGI hooks. Next: model-written PoCs, demo video,
submission by 7 Jan 2027 23:59 IST.
