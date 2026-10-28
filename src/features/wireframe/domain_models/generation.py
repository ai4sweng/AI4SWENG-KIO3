"""Application result returned by the wireframe generation use case."""

from dataclasses import dataclass

from src.features.wireframe.domain_models.judgement import WireframeJudgement
from src.features.wireframe.domain_models.validation import WireframeValidationIssue
from src.features.wireframe.structured_output import WireframeSkeletonSpec


@dataclass(frozen=True)
class WireframeGenerationResult:
    run_id: str
    skeleton: WireframeSkeletonSpec
    validation_issues: list[WireframeValidationIssue]
    judgement: WireframeJudgement | None

    @property
    def errors_total(self) -> int:
        """Structural issues of severity ``error`` left on the accepted skeleton."""
        return sum(issue.severity == "error" for issue in self.validation_issues)
