from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

from app.agents import run_incident_workflow
from app.auth import authenticate, current_user, login_required
from app.config import settings
from app.db import (
    create_incident_run,
    create_ticket,
    get_dashboard_metrics,
    get_incident_run,
    get_ticket,
    init_db,
    list_artifacts,
    list_escalations,
    list_notifications,
    list_steps,
    list_tickets,
)
from app.models import TicketCreate


BASE_DIR = Path(__file__).resolve().parent


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.add_middleware(SessionMiddleware, secret_key=settings.secret_key)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    if not current_user(request):
        return RedirectResponse("/login", status_code=303)
    return RedirectResponse("/dashboard", status_code=303)


@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "login.html",
        {
            "error": None,
            "demo_email": "demo@signaldesk.ai",
            "demo_password": "demo123",
        },
    )


@app.post("/login")
async def login(request: Request, email: str = Form(...), password: str = Form(...)):
    user = authenticate(email, password)
    if not user:
        return templates.TemplateResponse(
            request,
            "login.html",
            {
                "error": "Invalid credentials",
                "demo_email": "demo@signaldesk.ai",
                "demo_password": "demo123",
            },
            status_code=400,
        )
    request.session["user_id"] = user["id"]
    return RedirectResponse("/dashboard", status_code=303)


@app.post("/logout")
async def logout(request: Request) -> RedirectResponse:
    request.session.clear()
    return RedirectResponse("/login", status_code=303)


@app.get("/dashboard", response_class=HTMLResponse)
@login_required
async def dashboard(request: Request):
    rows = list_tickets()
    return templates.TemplateResponse(
        request,
        "dashboard.html",
        {
            "metrics": get_dashboard_metrics(),
            "tickets": rows,
            "user": request.state.user,
            "demo_mode": settings.demo_mode or not settings.openai_api_key,
        },
    )


@app.post("/tickets")
@login_required
async def create_ticket_route(request: Request):
    form = await request.form()
    payload = TicketCreate(
        customer_name=str(form["customer_name"]),
        account_id=str(form["account_id"]),
        area=str(form["area"]),
        service_type=str(form["service_type"]),
        priority=str(form["priority"]),
        description=str(form["description"]),
        latitude=float(form["latitude"]),
        longitude=float(form["longitude"]),
    )
    ticket_id = create_ticket(request.state.user["id"], payload.model_dump())
    run_id = create_incident_run(ticket_id, settings.demo_mode or not settings.openai_api_key)
    asyncio.create_task(run_incident_workflow(ticket_id, run_id))
    return RedirectResponse(f"/tickets/{ticket_id}", status_code=303)


@app.get("/tickets/{ticket_id}", response_class=HTMLResponse)
@login_required
async def incident_detail(request: Request, ticket_id: int):
    ticket = get_ticket(ticket_id)
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    row = next((item for item in list_tickets() if item["id"] == ticket_id), None)
    if not row or not row.get("incident_run_id"):
        raise HTTPException(status_code=404, detail="Incident run not found")
    run_id = int(row["incident_run_id"])
    return templates.TemplateResponse(
        request,
        "ticket_detail.html",
        {
            "ticket": ticket,
            "run_id": run_id,
            "demo_mode": settings.demo_mode or not settings.openai_api_key,
        },
    )


@app.get("/api/runs/{run_id}")
@login_required
async def run_status(request: Request, run_id: int) -> JSONResponse:
    run = get_incident_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    return JSONResponse(
        {
            "run": run,
            "steps": list_steps(run_id),
            "artifacts": list_artifacts(run_id),
            "escalations": list_escalations(run_id),
            "notifications": list_notifications(run_id),
        }
    )
