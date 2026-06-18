from typing import Generator, Optional
from fastapi import Depends, HTTPException, status, Request, WebSocket
from sqlalchemy.orm import Session

from apps.core.database import get_db
from apps.core.config import get_settings
from apps.observability.service import RateLimiter, QuotaService
from apps.core.logging_config import get_logger

settings = get_settings()
logger = get_logger("api.deps")


def get_current_tenant_id(
    request: Request,
    x_tenant_id: Optional[str] = None,
) -> str:
    tenant_id = getattr(request.state, "tenant_id", None)
    if tenant_id:
        return tenant_id

    if x_tenant_id:
        return x_tenant_id

    if settings.ENV == "development":
        return "default_tenant"

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Missing tenant ID",
    )


def get_current_user_id(
    request: Request,
    x_user_id: Optional[str] = None,
) -> Optional[str]:
    user_id = getattr(request.state, "user_id", None)
    if user_id:
        return user_id
    return x_user_id


async def check_app_rate_limit(
    request: Request,
    db: Session = Depends(get_db),
    x_app_id: Optional[str] = None,
    tenant_id: str = Depends(get_current_tenant_id),
):
    if not x_app_id:
        return

    rate_limiter = RateLimiter(db)
    allowed, info = await rate_limiter.check_rate_limit(
        tenant_id=tenant_id,
        entity_type="app",
        entity_id=x_app_id,
        path=request.url.path,
        remote_ip=request.client.host if request.client else None,
        period="minute",
        limit=settings.DEFAULT_RATE_LIMIT_PER_MINUTE,
    )

    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded. Limit: {info['limit']}/min, Remaining: {info['remaining']}, Reset: {info['reset_time']}",
        )


async def check_token_quota(
    db: Session = Depends(get_db),
    tenant_id: str = Depends(get_current_tenant_id),
):
    allowed, info = QuotaService.check_and_consume(
        db=db,
        tenant_id=tenant_id,
        entity_type="tenant",
        entity_id=tenant_id,
        quota_type="tokens",
        amount=0,
    )

    if not allowed and info["remaining"] <= 0:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=f"Token quota exceeded. Please upgrade your plan.",
        )


def get_db_session() -> Generator[Session, None, None]:
    db = next(get_db())
    try:
        yield db
    finally:
        db.close()


def verify_api_key(
    db: Session = Depends(get_db),
    authorization: Optional[str] = None,
) -> Optional[str]:
    if not authorization:
        return None

    if not authorization.startswith("Bearer "):
        return None

    api_key = authorization[7:]
    return api_key
