from __future__ import annotations

from functools import wraps
from typing import Any, Callable

from fastapi import Request
from fastapi.responses import RedirectResponse

from app.db import get_user_by_email, get_user_by_id


def authenticate(email: str, password: str) -> dict[str, Any] | None:
    user = get_user_by_email(email)
    if not user:
        return None
    if user["password"] != password:
        return None
    return user


def current_user(request: Request) -> dict[str, Any] | None:
    user_id = request.session.get("user_id")
    if not user_id:
        return None
    return get_user_by_id(int(user_id))


def login_required(view: Callable[..., Any]) -> Callable[..., Any]:
    @wraps(view)
    async def wrapped(request: Request, *args: Any, **kwargs: Any) -> Any:
        user = current_user(request)
        if not user:
            return RedirectResponse("/login", status_code=303)
        request.state.user = user
        return await view(request, *args, **kwargs)

    return wrapped
