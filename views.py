"""HTML rendering and session helpers shared by the FastAPI routers."""

from fastapi import HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

import database

templates = Jinja2Templates(directory=str(database.ROOT / "templates"))


def render(request, template, status=200, **context):
    return templates.TemplateResponse(
        request=request, name=template, status_code=status,
        context={"session": request.session, **context},
        headers={"Cache-Control": "no-store"},
    )


def redirect(path):
    return RedirectResponse(path, status_code=303)


def remember_page(request: Request):
    # Only remember application routes, never a URL supplied in a query parameter.
    if request.url.path in {"/", "/analyze", "/dashboard", "/history", "/upgrade"}:
        request.session["after_login"] = request.url.path
    elif request.url.path.startswith("/result/"):
        request.session["after_login"] = "/history"


def require_user(request: Request):
    user_id = request.session.get("user_id")
    if user_id:
        user = database.one(
            "SELECT id, name, email, plan FROM users WHERE id=? AND is_active=1", (user_id,)
        )
        if user:
            request.session["user_plan"] = user["plan"]
            return user
        request.session.clear()
    if request.url.path.startswith("/api/") or request.url.path in {"/create-order", "/verify-payment"}:
        raise HTTPException(401, "Please log in.")
    remember_page(request)
    raise HTTPException(303, headers={"Location": "/login"})
