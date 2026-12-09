from datetime import UTC, datetime

from sqlalchemy import DateTime, Index, text
from sqlmodel import Field, SQLModel


def utc_now() -> datetime:
    return datetime.now(UTC)


class User(SQLModel, table=True):
    __tablename__ = "users"
    __table_args__ = (Index("uq_users_email_lower", text("lower(email)"), unique=True),)
    id: int | None = Field(default=None, primary_key=True)

    name: str

    email: str

    phone_number: str | None = Field(default=None, index=True, unique=True)

    password_hash: str

    email_verified: bool = Field(default=False)

    phone_verified: bool = Field(default=False)

    is_logged_out: bool = Field(default=False)

    created_at: datetime = Field(
        default_factory=utc_now,
        sa_type=DateTime(timezone=True),
        nullable=False,
    )  # type: ignore[call-overload]

    updated_at: datetime = Field(
        default_factory=utc_now,
        sa_type=DateTime(timezone=True),
        sa_column_kwargs={"onupdate": utc_now},
        nullable=False,
    )  # type: ignore[call-overload]
