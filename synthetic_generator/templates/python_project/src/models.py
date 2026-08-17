from dataclasses import dataclass


@dataclass(frozen=True)
class StudentResult:
    student: str
    score: float
