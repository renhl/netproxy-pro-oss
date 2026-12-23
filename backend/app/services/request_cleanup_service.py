from sqlalchemy.orm import Session

from app.models.request import Request
from app.services.proxy_service import proxy_service


def clear_captured_requests(db: Session) -> int:
    """Clear live capture buffers and persisted monitor request history."""
    deleted_count = db.query(Request).delete(synchronize_session=False)
    db.commit()
    proxy_service.clear_requests()
    return int(deleted_count or 0)
