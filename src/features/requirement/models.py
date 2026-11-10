from typing import Any

from sqlalchemy import ARRAY, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from src.core.database import Base


class Requirement(Base):
    __tablename__ = "requirement"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    # LLM-assigned reference code (e.g. SW-FUNC-001). Only unique within one
    # generation batch, so it is deliberately not constrained as unique.
    ref: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    goal: Mapped[str] = mapped_column(Text, nullable=False)
    stakeholders: Mapped[str] = mapped_column(Text, nullable=False)
    preconditions: Mapped[str] = mapped_column(Text, nullable=False)
    postconditions: Mapped[str] = mapped_column(Text, nullable=False)
    expected_behavior: Mapped[str] = mapped_column(Text, nullable=False)
    trigger: Mapped[str] = mapped_column(Text, nullable=False)
    inputs: Mapped[str] = mapped_column(Text, nullable=False)
    outputs: Mapped[str] = mapped_column(Text, nullable=False)
    # Free-form slot for use-case specific fields (e.g. FPGA sections).
    extra: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    # Backwards-compatible plain-text view of the requirement, kept for
    # consumers that still read `Requirement.text` (mirrors `description`).
    text: Mapped[str] = mapped_column(Text, nullable=False)
    acceptance_criteria: Mapped[list[str] | None] = mapped_column(
        ARRAY(Text), nullable=True
    )

    def as_dict(self) -> dict[str, Any]:
        # `id` is omitted on purpose: it is assigned by the database.
        return {
            "ref": self.ref,
            "title": self.title,
            "description": self.description,
            "goal": self.goal,
            "stakeholders": self.stakeholders,
            "preconditions": self.preconditions,
            "postconditions": self.postconditions,
            "expected_behavior": self.expected_behavior,
            "trigger": self.trigger,
            "inputs": self.inputs,
            "outputs": self.outputs,
            "extra": self.extra or {},
            "text": self.text,
            "acceptance_criteria": self.acceptance_criteria,
        }
