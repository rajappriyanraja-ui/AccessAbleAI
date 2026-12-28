from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Generator

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token
from pydantic import BaseModel, Field
from sqlalchemy import DateTime, Integer, String, Text, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./accessable.db").strip()

# Normalize common PostgreSQL URL formats for the psycopg v3 driver.
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql+psycopg://", 1)
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)

# Cloud Run containers have disposable filesystems. Refuse to start with SQLite
# there, rather than silently losing user data when an instance is replaced.
if os.getenv("K_SERVICE") and DATABASE_URL.startswith("sqlite"):
    raise RuntimeError("Cloud Run requires a persistent PostgreSQL DATABASE_URL.")

GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "").strip()
DEFAULT_CORS_ORIGINS = (
    "http://localhost:5173,"
    "https://rajappriyanraja-ui.github.io,"
    "https://rajappriyanr.embarko.app"
)
# Accept the legacy Embarko variable as well as the Cloud Run variable name.
CORS_ORIGINS_RAW = (
    os.getenv("CORS_ORIGINS")
    or os.getenv("ACCESSABLE_ALLOWED_ORIGINS")
    or DEFAULT_CORS_ORIGINS
)
CORS_ORIGINS = [origin.strip().rstrip("/") for origin in CORS_ORIGINS_RAW.split(",") if origin.strip()]

engine_options = {"pool_pre_ping": True}
if DATABASE_URL.startswith("sqlite"):
    engine_options["connect_args"] = {"check_same_thread": False}
else:
    # Keep a small per-instance pool so autoscaling does not exhaust PostgreSQL.
    engine_options.update({"pool_size": 3, "max_overflow": 2, "pool_recycle": 1800})
    engine_options["connect_args"] = {"connect_timeout": 10}

engine = create_engine(DATABASE_URL, **engine_options)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(255), primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(160), default="Guest")
    picture: Mapped[str | None] = mapped_column(Text, nullable=True)


class Report(Base):
    __tablename__ = "reports"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(255), index=True)
    kind: Mapped[str] = mapped_column(String(80))
    place: Mapped[str] = mapped_column(String(500))
    details: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(40), default="Unverified")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


Base.metadata.create_all(engine)

app = FastAPI(title="AccessAble AI API", version="1.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


class GoogleCredential(BaseModel):
    credential: str = Field(min_length=20)


class ProfileUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=160)


class ReportCreate(BaseModel):
    kind: str = Field(min_length=1, max_length=80)
    place: str = Field(min_length=1, max_length=500)
    details: str = Field(min_length=1, max_length=10000)


def verified_claims(token: str) -> dict:
    if not GOOGLE_CLIENT_ID:
        raise HTTPException(status_code=503, detail="Google OAuth is not configured on this server")
    try:
        claims = id_token.verify_oauth2_token(
            token, google_requests.Request(), GOOGLE_CLIENT_ID
        )
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired Google credential") from exc
    if not claims.get("sub") or not claims.get("email") or not claims.get("email_verified"):
        raise HTTPException(status_code=401, detail="Verified Google account required")
    return claims


def upsert_user(claims: dict, db: Session) -> User:
    user = db.get(User, claims["sub"])
    if user is None:
        user = User(
            id=claims["sub"],
            email=claims["email"],
            name=claims.get("name") or "Guest",
            picture=claims.get("picture"),
        )
        db.add(user)
    else:
        user.email = claims["email"]
        user.name = claims.get("name") or user.name
        user.picture = claims.get("picture")
    db.commit()
    db.refresh(user)
    return user


def current_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> User:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Google sign-in required")
    token = authorization.removeprefix("Bearer ").strip()
    return upsert_user(verified_claims(token), db)


def serialize_report(row: Report) -> dict:
    return {
        "id": str(row.id),
        "kind": row.kind,
        "place": row.place,
        "details": row.details,
        "status": row.status,
        "createdAt": row.created_at.isoformat(),
    }


@app.get("/api/health")
def health() -> dict:
    try:
        with engine.connect() as conn:
            conn.exec_driver_sql("SELECT 1")
        return {"status": "ok", "database": "connected"}
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Database unavailable") from exc


@app.post("/api/auth/google")
def google_login(payload: GoogleCredential, db: Session = Depends(get_db)) -> dict:
    user = upsert_user(verified_claims(payload.credential), db)
    return {"id": user.id, "email": user.email, "name": user.name, "picture": user.picture}


@app.get("/api/profile")
def get_profile(user: User = Depends(current_user)) -> dict:
    return {"id": user.id, "email": user.email, "name": user.name, "picture": user.picture}


@app.put("/api/profile")
def update_profile(
    payload: ProfileUpdate,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    user.name = payload.name.strip()
    db.commit()
    return {"id": user.id, "email": user.email, "name": user.name, "picture": user.picture}


@app.get("/api/reports")
def list_reports(
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    rows = db.scalars(
        select(Report).where(Report.user_id == user.id).order_by(Report.created_at.desc())
    ).all()
    return [serialize_report(row) for row in rows]


@app.post("/api/reports", status_code=201)
def create_report(
    payload: ReportCreate,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    row = Report(
        user_id=user.id,
        kind=payload.kind.strip(),
        place=payload.place.strip(),
        details=payload.details.strip(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return serialize_report(row)
