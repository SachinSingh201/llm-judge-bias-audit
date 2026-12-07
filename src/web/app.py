"""Hardened FastAPI application for Project 2 (LLM-as-a-Judge EvalOps Studio)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from src.config import Settings
from src.generate_answers import load_questions
from src.web.security import (
    AuthUser,
    EvalDatabase,
    SecurityHeadersMiddleware,
    SlidingWindowRateLimiter,
    create_session_token,
    sanitize_text,
    verify_session_token,
)

WEB_DIR = Path(__file__).resolve().parent
SESSION_COOKIE = "zm_eval_session"


class VoteRequest(BaseModel):
    """Validated customer blind grading vote."""

    question_id: str = Field(min_length=2, max_length=20)
    human_winner: Literal["A", "B", "tie"]


class LoginRequest(BaseModel):
    """Validated login credentials."""

    email: str = Field(min_length=3, max_length=120)
    password: str = Field(min_length=1, max_length=120)


def _load_jsonl_map(path: Path) -> dict[str, dict[str, object]]:
    if not path.exists():
        return {}
    return {str(r["question_id"]): r for r in load_questions(path)}


def _load_summary(settings: Settings) -> dict[str, object] | None:
    p = settings.results_dir / "audit_summary.json"
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def create_app(settings: Settings | None = None, db: EvalDatabase | None = None) -> FastAPI:
    """Build hardened EvalOps FastAPI application."""
    cfg = settings or Settings()
    app_db = db or EvalDatabase(cfg.db_path)
    app_db.seed_demo_users(cfg.demo_customer_password, cfg.demo_admin_password)

    pairs = load_questions(cfg.answer_pairs_path) if cfg.answer_pairs_path.exists() else []
    pairs_by_id = {str(p["question_id"]): p for p in pairs}

    app = FastAPI(
        title="ZonMart EvalOps Studio — LLM-as-a-Judge Bias Audit",
        docs_url="/docs" if cfg.debug else None,
        redoc_url="/redoc" if cfg.debug else None,
        openapi_url="/openapi.json" if cfg.debug else None,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins_list(),
        allow_credentials=True,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )
    app.add_middleware(
        SecurityHeadersMiddleware,
        api_limiter=SlidingWindowRateLimiter(max_requests=cfg.rate_limit_per_minute, window_seconds=60),
        login_limiter=SlidingWindowRateLimiter(max_requests=10, window_seconds=60),
    )

    app.mount("/static", StaticFiles(directory=str(WEB_DIR / "static")), name="static")
    templates = Jinja2Templates(directory=str(WEB_DIR / "templates"))

    def get_optional_user(request: Request) -> AuthUser | None:
        token = request.cookies.get(SESSION_COOKIE)
        if not token:
            return None
        payload = verify_session_token(token, cfg.session_secret)
        if not payload:
            return None
        return app_db.get_user(str(payload.get("email", "")))

    def require_admin(user: AuthUser | None = Depends(get_optional_user)) -> AuthUser:
        if user is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Sign in required.")
        if user.role != "admin":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Administrator role required.")
        return user

    @app.exception_handler(404)
    async def handle_404(request: Request, _exc: HTTPException) -> Response:
        if request.url.path.startswith("/api/"):
            return JSONResponse({"detail": "API endpoint not found."}, status_code=404)
        return templates.TemplateResponse(
            request=request,
            name="404.html",
            context={
                "page_title": "404 Not Found — ZonMart EvalOps Studio",
                "page_description": "Page not found.",
                "active_nav": "",
                "current_user": get_optional_user(request),
            },
            status_code=404,
        )

    @app.exception_handler(500)
    async def handle_500(_request: Request, _exc: Exception) -> JSONResponse:
        return JSONResponse({"detail": "Internal server error."}, status_code=500)

    @app.get("/", response_class=HTMLResponse)
    async def home_page(request: Request) -> HTMLResponse:
        return templates.TemplateResponse(
            request=request,
            name="index.html",
            context={
                "page_title": "Home | ZonMart EvalOps Demo",
                "page_description": "An empirical audit of LLM-as-a-judge position, length, and style biases on ZonMart Q&A pairs.",
                "active_nav": "home",
                "current_user": get_optional_user(request),
                "pairs": pairs,
                "summary": _load_summary(cfg),
            },
        )

    @app.get("/mlops", response_class=HTMLResponse)
    async def mlops_page(request: Request) -> HTMLResponse:
        return templates.TemplateResponse(
            request=request,
            name="mlops.html",
            context={
                "page_title": "MLOps Dashboard — ZonMart EvalOps Studio",
                "page_description": "Cohen's kappa agreement, position bias flips, length bias audit, and CI/CD eval exports.",
                "active_nav": "mlops",
                "current_user": get_optional_user(request),
                "summary": _load_summary(cfg),
            },
        )

    @app.get("/login", response_class=HTMLResponse)
    async def login_page(request: Request) -> HTMLResponse:
        return templates.TemplateResponse(
            request=request,
            name="login.html",
            context={
                "page_title": "Sign In — ZonMart EvalOps Studio",
                "page_description": "Sign in as a customer grader or EvalOps administrator.",
                "active_nav": "login",
                "current_user": get_optional_user(request),
            },
        )

    @app.get("/admin", response_class=HTMLResponse)
    async def admin_page(request: Request, user: AuthUser | None = Depends(get_optional_user)) -> Response:
        if user is None:
            return HTMLResponse(content='<meta http-equiv="refresh" content="0; url=/login">', status_code=401)
        if user.role != "admin":
            raise HTTPException(status_code=403, detail="Administrator role required.")
        return templates.TemplateResponse(
            request=request,
            name="admin.html",
            context={
                "page_title": "Admin Console — ZonMart EvalOps Studio",
                "page_description": "Protected EvalOps vote telemetry.",
                "active_nav": "admin",
                "current_user": user,
                "votes": app_db.recent_votes(limit=30),
            },
        )

    @app.get("/api/health")
    async def health() -> dict[str, object]:
        return {"status": "ok", "pairs_loaded": len(pairs)}

    @app.get("/api/pairs/{question_id}")
    async def get_pair(question_id: str) -> dict[str, object]:
        qid = sanitize_text(question_id, max_len=20)
        pair = pairs_by_id.get(qid)
        if not pair:
            raise HTTPException(status_code=404, detail="Question pair not found.")
        return {
            "question_id": pair["question_id"],
            "role": pair["role"],
            "category": pair["category"],
            "question": pair["question"],
            "reference_facts": pair["reference_facts"],
            "answer_a": pair["answer_a"],
            "answer_b": pair["answer_b"],
        }

    @app.post("/api/vote")
    async def submit_vote(body: VoteRequest, user: AuthUser | None = Depends(get_optional_user)) -> dict[str, object]:
        qid = sanitize_text(body.question_id, max_len=20)
        if qid not in pairs_by_id:
            raise HTTPException(status_code=404, detail="Question pair not found.")

        base_map = _load_jsonl_map(cfg.results_dir / "baseline_judge.jsonl")
        swap_map = _load_jsonl_map(cfg.results_dir / "position_swap.jsonl")
        mit_map = _load_jsonl_map(cfg.results_dir / "mitigated_judge.jsonl")

        base_row = base_map.get(qid, {"winner": "unknown", "reason": "Baseline not run yet."})
        swap_row = swap_map.get(qid, {"mapped_winner": "unknown", "flipped": False})
        mit_row = mit_map.get(qid, {"winner": "pending", "consistent_both_orders": False})

        base_winner = str(base_row.get("winner", "unknown"))
        mit_winner = str(mit_row.get("winner", "pending"))

        app_db.record_vote(
            voter_email=user.email if user else "guest_grader",
            question_id=qid,
            human_winner=body.human_winner,
            baseline_agreed=(body.human_winner == base_winner),
            mitigated_agreed=(body.human_winner == mit_winner),
        )
        return {
            "question_id": qid,
            "human_winner": body.human_winner,
            "baseline_winner": base_winner,
            "baseline_reason": str(base_row.get("reason", "")),
            "swapped_winner": str(swap_row.get("mapped_winner", "unknown")),
            "position_flipped": bool(swap_row.get("flipped", False)),
            "mitigated_winner": mit_winner,
            "mitigated_consistent": bool(mit_row.get("consistent_both_orders", False)),
        }

    @app.get("/api/export-eval")
    async def export_eval() -> JSONResponse:
        summary = _load_summary(cfg)
        if summary is None:
            raise HTTPException(status_code=404, detail="Audit summary has not been generated yet.")
        return JSONResponse(summary)

    @app.post("/api/auth/login")
    async def api_login(body: LoginRequest, response: Response) -> dict[str, str]:
        user = app_db.authenticate(sanitize_text(body.email, 120), body.password)
        if user is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials.")
        token = create_session_token(user.email, user.role, cfg.session_secret)
        response.set_cookie(
            key=SESSION_COOKIE,
            value=token,
            httponly=True,
            samesite="lax",
            secure=cfg.cookie_secure,
            max_age=3600 * 8,
            path="/",
        )
        return {"email": user.email, "role": user.role, "display_name": user.display_name}

    @app.post("/api/auth/logout")
    async def api_logout(response: Response) -> dict[str, str]:
        response.delete_cookie(SESSION_COOKIE, path="/")
        return {"status": "signed_out"}

    @app.post("/api/admin/votes/clear")
    async def api_clear_votes(_admin: AuthUser = Depends(require_admin)) -> dict[str, str]:
        app_db.clear_votes()
        return {"message": "Recorded customer votes cleared."}

    return app


# Run with: uvicorn src.web.app:create_app --factory --host 0.0.0.0 --port 8002
