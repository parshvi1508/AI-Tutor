from uuid import UUID

from fastapi import Request
from fastapi.responses import JSONResponse

from src.auth.tokens import decode_token


class AuthUser:
    __slots__ = ("user_id", "role", "institution_id")

    def __init__(self, user_id: UUID, role: str, institution_id: UUID | None = None):
        self.user_id = user_id
        self.role = role
        self.institution_id = institution_id


def get_current_user(request: Request) -> AuthUser | None:
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        return None

    token = auth_header[7:]
    try:
        payload = decode_token(token)
        if payload.get("type") != "access":
            return None
        return AuthUser(
            user_id=UUID(payload["sub"]),
            role=payload.get("role", "student"),
        )
    except (ValueError, KeyError):
        return None


def require_auth(request: Request) -> AuthUser | JSONResponse:
    user = get_current_user(request)
    if user is None:
        return JSONResponse(
            {"error": "unauthorized", "message": "Valid authentication required"},
            status_code=401,
        )
    return user
