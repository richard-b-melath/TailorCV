from __future__ import annotations

from datetime import datetime
from pydantic import BaseModel


class DocumentSummary(BaseModel):
    id: str
    title: str
    doc_type: str
    locale: str
    status: str
    created_at: datetime
    updated_at: datetime


class RecentDocumentsResponse(BaseModel):
    items: list[DocumentSummary]
    total: int
