"""Database tables (SQLAlchemy ORM) for wireframe generation."""

from typing import Any

from sqlalchemy import ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from src.core.database import Base


class Wireframe(Base):
    """One wireframe generation run: what it received and what it accepted.

    The skeleton is the only artefact stored. The flow diagram is deterministic,
    so it is rendered from the skeleton when requested instead of being kept.
    """

    __tablename__ = "wireframe"
    __table_args__ = (UniqueConstraint("run_id", name="uq_wireframe_run_id"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    # Public identifier of the run, returned by the generation endpoint.
    run_id: Mapped[str] = mapped_column(String(36), nullable=False)
    # The requirements and user stories exactly as validated for the run.
    input_requirements: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False
    )
    input_user_stories: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False
    )
    # The accepted WireframeSkeletonSpec: screens, flows and trace links.
    skeleton: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    # Structural issues left on the accepted skeleton.
    validation_issues: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, default=list
    )
    # The final judgement, or None when the skeleton was not judged.
    judgement: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    # -------------------------
    # Refinement by user feedback. Empty on a run that was generated from scratch.
    # -------------------------

    # The run this one was refined from. A refinement never overwrites its parent.
    parent_run_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("wireframe.run_id"), nullable=True
    )
    # The feedback exactly as the user wrote it.
    feedback: Mapped[str | None] = mapped_column(Text, nullable=True)
    # The requests extracted from the feedback of this run and of its ancestors,
    # each with an identifier (FB-1, FB-2...).
    feedback_requests: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, default=list
    )

    def as_dict(self) -> dict[str, Any]:
        """The run as the column values the repository inserts."""
        # `id` is omitted on purpose: it is assigned by the database.
        return {
            "run_id": self.run_id,
            "input_requirements": self.input_requirements,
            "input_user_stories": self.input_user_stories,
            "skeleton": self.skeleton,
            "validation_issues": self.validation_issues or [],
            "judgement": self.judgement,
            "parent_run_id": self.parent_run_id,
            "feedback": self.feedback,
            "feedback_requests": self.feedback_requests or [],
        }
