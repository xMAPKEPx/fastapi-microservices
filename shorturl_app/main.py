"""Short URL microservice backed by SQLite."""

from contextlib import asynccontextmanager, contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import secrets
import sqlite3
from typing import Iterator

from fastapi import FastAPI, HTTPException, Request, Response, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, HttpUrl


DATABASE_PATH = Path(os.getenv("SHORTURL_DATABASE_PATH", "/app/data/shorturl.db"))


@contextmanager
def database() -> Iterator[sqlite3.Connection]:
    """Open a short-lived SQLite connection and always close it."""
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE_PATH, timeout=30)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA busy_timeout = 30000")
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def initialize_database() -> None:
    with database() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS urls (
                short_id TEXT PRIMARY KEY,
                full_url TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize_database()
    yield


app = FastAPI(
    title="Short URL Service",
    description="Create short links, redirect to their destination, and download link metadata as JSON.",
    version="1.0.0",
    lifespan=lifespan,
)


class ShortenRequest(BaseModel):
    url: HttpUrl


class ShortenResponse(BaseModel):
    short_id: str
    short_url: str
    full_url: str


@app.get("/health", tags=["health"])
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/shorten", response_model=ShortenResponse, status_code=status.HTTP_201_CREATED, tags=["short URLs"])
def shorten_url(payload: ShortenRequest, request: Request) -> dict[str, str]:
    full_url = str(payload.url)
    now = utc_now()

    # Retry in the extremely unlikely event that a generated identifier already exists.
    for _ in range(5):
        short_id = secrets.token_urlsafe(6)
        try:
            with database() as connection:
                connection.execute(
                    "INSERT INTO urls (short_id, full_url, created_at) VALUES (?, ?, ?)",
                    (short_id, full_url, now),
                )
            base_url = str(request.base_url).rstrip("/")
            return {
                "short_id": short_id,
                "short_url": f"{base_url}/{short_id}",
                "full_url": full_url,
            }
        except sqlite3.IntegrityError:
            continue

    raise HTTPException(status_code=500, detail="Could not generate a unique short ID")


@app.get("/stats/{short_id}", tags=["short URLs"])
def get_url_stats(short_id: str, request: Request) -> Response:
    with database() as connection:
        row = connection.execute(
            "SELECT short_id, full_url, created_at FROM urls WHERE short_id = ?",
            (short_id,),
        ).fetchone()

    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Short URL not found")

    base_url = str(request.base_url).rstrip("/")
    data = {
        "short_id": row["short_id"],
        "short_url": f"{base_url}/{row['short_id']}",
        "full_url": row["full_url"],
        "created_at": row["created_at"],
    }
    filename = f"{short_id}-stats.json"
    return Response(
        content=json.dumps(data, ensure_ascii=False, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/{short_id}", response_class=RedirectResponse, tags=["short URLs"])
def redirect_to_url(short_id: str) -> RedirectResponse:
    with database() as connection:
        row = connection.execute(
            "SELECT full_url FROM urls WHERE short_id = ?",
            (short_id,),
        ).fetchone()

    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Short URL not found")
    return RedirectResponse(url=row["full_url"], status_code=status.HTTP_307_TEMPORARY_REDIRECT)
