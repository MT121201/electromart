"""
Module: dependencies.auth
Purpose: JWT authentication dependency for admin routes; role-based access control
Part of: api-gateway
"""

from typing import Annotated

import structlog
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import ExpiredSignatureError, JWTError, jwt
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.dependencies.redis import get_redis
from app.database import get_db

logger = structlog.get_logger()

security = HTTPBearer()

# Role hierarchy: staff < manager < superadmin
ROLE_PERMISSIONS: dict[str, list[str]] = {
    "staff": [
        "orders:read",
        "orders:update_status",
        "inventory:read",
    ],
    "manager": [
        "*:read",
        "orders:*",
        "inventory:*",
        "catalog:update",
        "reports:read",
        "payment:confirm",
    ],
    "superadmin": [
        "*:*",
        "admin_users:*",
        "catalog:delete",
        "system:configure",
    ],
}


class AdminUser:
    """Authenticated admin user extracted from JWT."""

    def __init__(self, user_id: str, username: str, role: str, jti: str):
        self.user_id = user_id
        self.username = username
        self.role = role
        self.jti = jti

    def has_permission(self, permission: str) -> bool:
        """Check if this role has the given permission (supports wildcard *)."""
        perms = ROLE_PERMISSIONS.get(self.role, [])
        for p in perms:
            if p == "*:*":
                return True
            resource, action = permission.split(":")
            p_resource, p_action = p.split(":")
            if (p_resource == resource or p_resource == "*") and (
                p_action == action or p_action == "*"
            ):
                return True
        return False


async def get_current_admin(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(security)],
    redis: Annotated[Redis, Depends(get_redis)],
) -> AdminUser:
    """
    FastAPI dependency — validates JWT and checks JTI revocation list in Redis.

    Usage:
        async def my_route(admin: AdminUser = Depends(get_current_admin)):
            ...
    """
    token = credentials.credentials
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail={"success": False, "error": {"code": "INVALID_TOKEN", "message": "Invalid or expired token"}},
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        with open(settings.jwt_public_key_path) as f:
            public_key = f.read()

        payload = jwt.decode(token, public_key, algorithms=["RS256"])
        user_id: str = payload.get("sub")
        username: str = payload.get("username")
        role: str = payload.get("role")
        jti: str = payload.get("jti")

        if not all([user_id, username, role, jti]):
            raise credentials_exception

    except ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"success": False, "error": {"code": "TOKEN_EXPIRED", "message": "Token has expired"}},
            headers={"WWW-Authenticate": "Bearer"},
        )
    except JWTError:
        raise credentials_exception

    # Check JTI revocation (logout invalidates the JTI)
    revoked = await redis.get(f"jwt:revoked:{jti}")
    if revoked:
        raise credentials_exception

    return AdminUser(user_id=user_id, username=username, role=role, jti=jti)


def require_permission(permission: str):
    """
    Dependency factory — enforces a specific permission on a route.

    Usage:
        @router.patch("/orders/{id}/payment")
        async def confirm_payment(
            admin: AdminUser = Depends(require_permission("payment:confirm"))
        ):
    """

    async def _check(admin: AdminUser = Depends(get_current_admin)) -> AdminUser:
        if not admin.has_permission(permission):
            logger.warning(
                "permission_denied",
                username=admin.username,
                role=admin.role,
                required_permission=permission,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "success": False,
                    "error": {
                        "code": "FORBIDDEN",
                        "message": f"Your role does not have permission: {permission}",
                    },
                },
            )
        return admin

    return _check
