from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import DocumentRecord
from app.db.session import get_db
from app.schemas.documents import DocumentSummary, RecentDocumentsResponse

router = APIRouter(prefix="/documents", tags=["documents"])


@router.get("/recent", response_model=RecentDocumentsResponse)
def list_recent_documents(
    limit: int = Query(default=10, ge=1, le=50),
    db: Session = Depends(get_db),
) -> RecentDocumentsResponse:
    total = db.scalar(select(func.count()).select_from(DocumentRecord)) or 0
    rows = db.scalars(
        select(DocumentRecord).order_by(DocumentRecord.updated_at.desc()).limit(limit)
    ).all()
    items = [
        DocumentSummary(
            id=row.id,
            title=row.title,
            doc_type=row.doc_type,
            locale=row.locale,
            status=row.status,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )
        for row in rows
    ]
    return RecentDocumentsResponse(items=items, total=total)
