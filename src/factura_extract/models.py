"""Data models shared by the extractor, the checks and the exporters."""

from __future__ import annotations

from datetime import date
from enum import Enum

from pydantic import BaseModel, Field


class DocKind(str, Enum):
    INVOICE = "invoice"
    RECEIPT = "receipt"
    UNKNOWN = "unknown"


class Item(BaseModel):
    description: str
    amount: float


class Counterparty(BaseModel):
    name: str | None = None
    tax_id: str | None = None


class Document(BaseModel):
    source: str
    kind: DocKind = DocKind.UNKNOWN
    issued_on: date | None = None
    total: float | None = None
    currency: str | None = None
    counterparty: Counterparty = Field(default_factory=Counterparty)
    reference: str | None = None
    items: list[Item] = Field(default_factory=list)
    duplicate_of: str | None = None
    notes: list[str] = Field(default_factory=list)
    confidence: float = 0.0


class Finding(BaseModel):
    """A problem found while checking an extracted document."""

    source: str
    code: str
    severity: str  # "fix" | "review" | "info"
    detail: str
