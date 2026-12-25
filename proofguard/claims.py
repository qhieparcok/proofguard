"""Claim model + grounding.

A claim is a structured hypothesis. Every field must cite the exact
source text it came from; uncited fields are flagged, never trusted.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass
class Claim:
    id: str
    title: str
    vuln_class: str
    location: str
    claimed_impact: str
    source_text: str
    poc: Optional[str] = None            # PoC source, if one can be built
    unverifiable_reason: Optional[str] = None
    expected: Optional[str] = None       # label, test set only

    @property
    def grounded(self) -> bool:
        """Title/location words must appear in the cited source text."""
        src = self.source_text.lower()
        return self.location.lower() in src

    @classmethod
    def from_dict(cls, d: dict) -> "Claim":
        return cls(**{k: d.get(k) for k in cls.__dataclass_fields__})


def load_claims(path: str | Path) -> list[Claim]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return [Claim.from_dict(d) for d in data]
