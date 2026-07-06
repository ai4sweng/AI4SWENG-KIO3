from typing import Any

from sqlalchemy import Text
from sqlalchemy.orm import Mapped, mapped_column

from src.core.database import Base


class NFRequirement(Base):
    __tablename__ = "nf_requirement"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)

    def as_dict(self) -> dict[str, Any]:
        return dict({"id": self.id, "text": self.text})
