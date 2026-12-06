"""Findings and the report that collects them."""
from dataclasses import dataclass, field
from typing import Dict, List


@dataclass(frozen=True)
class Finding:
    permit: str
    check_id: str
    severity: str
    message: str


@dataclass
class Report:
    findings: List[Finding] = field(default_factory=list)

    def add(self, permit: str, check_id: str, severity: str, message: str) -> None:
        self.findings.append(Finding(permit, check_id, severity, message))

    def count(self, severity: str) -> int:
        return sum(1 for f in self.findings if f.severity == severity)

    def counts(self) -> Dict[str, int]:
        out: Dict[str, int] = {}
        for f in self.findings:
            out[f.check_id] = out.get(f.check_id, 0) + 1
        return dict(sorted(out.items()))
