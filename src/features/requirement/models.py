from typing import Any

from sqlalchemy import ARRAY, Text
from sqlalchemy.orm import Mapped, mapped_column

from src.core.database import Base


class Requirement(Base):
    __tablename__ = "requirement"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    acceptance_criteria: Mapped[list[str] | None] = mapped_column(
        ARRAY(Text), nullable=True
    )

    def as_dict(self) -> dict[str, Any]:
        return dict(
            {
                "id": self.id,
                "text": self.text,
                "acceptance_criteria": self.acceptance_criteria,
            }
        )
