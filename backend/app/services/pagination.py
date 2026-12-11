from typing import Any
from sqlalchemy import func, select
from sqlalchemy.orm import Session


def paginate_select(
    db: Session,
    stmt: Any,
    page: int,
    page_size: int,
) -> tuple[list[Any], int]:
    """DRY pagination utility for any SQLAlchemy 2.0 Select statement."""
    count_stmt = select(func.count()).select_from(stmt.order_by(None).subquery())
    total = db.scalar(count_stmt) or 0
    offset = (page - 1) * page_size
    rows = list(db.scalars(stmt.offset(offset).limit(page_size)).unique().all())
    return rows, total
