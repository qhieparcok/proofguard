"""Sandbox PoC runner: isolated temp dir, hard timeout, captured output.

PoCs are plain Python files. A PoC proves a claim by printing
PROOFGUARD_REPRODUCED and exiting 0; anything else is not a reproduction.
No network helpers are provided and the working directory is a fresh
temp dir — PoCs run against local code only, never live targets.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from .gate import PocArtifact


def run_poc(claim_id: str, poc_source: str, timeout_s: float = 10.0,
            evidence_dir: str | Path | None = None) -> PocArtifact:
    workdir = Path(tempfile.mkdtemp(prefix=f"proofguard-{claim_id}-"))
    try:
        poc_path = workdir / "poc.py"
        poc_path.write_text(poc_source, encoding="utf-8")
        env = {"PATH": os.environ.get("PATH", ""), "PYTHONHASHSEED": "0"}
        start = time.monotonic()
        try:
            proc = subprocess.run(
                [sys.executable, "-I", str(poc_path)],
                cwd=workdir, env=env, capture_output=True, text=True,
                timeout=timeout_s,
            )
            artifact = PocArtifact(
                claim_id=claim_id, poc_path=str(poc_path),
                exit_code=proc.returncode, stdout=proc.stdout,
                stderr=proc.stderr, duration_s=time.monotonic() - start,
            )
        except subprocess.TimeoutExpired as exc:
            artifact = PocArtifact(
                claim_id=claim_id, poc_path=str(poc_path), exit_code=-1,
                stdout=exc.stdout or "", stderr=exc.stderr or "",
                duration_s=time.monotonic() - start, timed_out=True,
            )
        if evidence_dir is not None:
            dest = Path(evidence_dir) / claim_id
            dest.mkdir(parents=True, exist_ok=True)
            shutil.copy(poc_path, dest / "poc.py")
            (dest / "output.txt").write_text(
                f"exit_code={artifact.exit_code}\n"
                f"timed_out={artifact.timed_out}\n"
                f"duration_s={artifact.duration_s:.3f}\n"
                f"--- stdout ---\n{artifact.stdout}"
                f"--- stderr ---\n{artifact.stderr}",
                encoding="utf-8",
            )
            artifact = PocArtifact(
                claim_id=artifact.claim_id, poc_path=str(dest / "poc.py"),
                exit_code=artifact.exit_code, stdout=artifact.stdout,
                stderr=artifact.stderr, duration_s=artifact.duration_s,
                timed_out=artifact.timed_out,
            )
        return artifact
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
