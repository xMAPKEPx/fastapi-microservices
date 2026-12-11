"""ToDo microservice: CRUD API backed by SQLite."""

from contextlib import asynccontextmanager, contextmanager
from datetime import datetime, timezone
import os
from pathlib import Path
import sqlite3
from typing import Iterator

from fastapi import FastAPI, HTTPException, Response, status
from pydantic import BaseModel, ConfigDict, Field, model_validator


DATABASE_PATH = Path(os.getenv("TODO_DATABASE_PATH", "/app/data/todo.db"))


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
            CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT,
                completed INTEGER NOT NULL DEFAULT 0 CHECK (completed IN (0, 1)),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def item_from_row(row: sqlite3.Row) -> dict:
    item = dict(row)
    item["completed"] = bool(item["completed"])
    return item


@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize_database()
    yield


app = FastAPI(
    title="ToDo Service",
    description="CRUD API for a task list, with data persisted in SQLite.",
    version="1.0.0",
    lifespan=lifespan,
)


class ItemCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    completed: bool = False


class ItemUpdate(BaseModel):
    """Full replacement of an existing task."""

    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    completed: bool = False


class ItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: str | None
    completed: bool
    created_at: str
    updated_at: str


@app.get("/health", tags=["health"])
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/items", response_model=ItemResponse, status_code=status.HTTP_201_CREATED, tags=["items"])
def create_item(payload: ItemCreate) -> dict:
    now = utc_now()
    with database() as connection:
        cursor = connection.execute(
            "INSERT INTO items (title, description, completed, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            (payload.title, payload.description, int(payload.completed), now, now),
        )
        row = connection.execute("SELECT * FROM items WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return item_from_row(row)


@app.get("/items", response_model=list[ItemResponse], tags=["items"])
def list_items() -> list[dict]:
    with database() as connection:
        rows = connection.execute("SELECT * FROM items ORDER BY id DESC").fetchall()
    return [item_from_row(row) for row in rows]


@app.get("/items/{item_id}", response_model=ItemResponse, tags=["items"])
def get_item(item_id: int) -> dict:
    with database() as connection:
        row = connection.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
    return item_from_row(row)


@app.put("/items/{item_id}", response_model=ItemResponse, tags=["items"])
def update_item(item_id: int, payload: ItemUpdate) -> dict:
    now = utc_now()
    with database() as connection:
        cursor = connection.execute(
            "UPDATE items SET title = ?, description = ?, completed = ?, updated_at = ? WHERE id = ?",
            (payload.title, payload.description, int(payload.completed), now, item_id),
        )
        if cursor.rowcount == 0:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
        row = connection.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    return item_from_row(row)


@app.delete("/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["items"])
def delete_item(item_id: int) -> Response:
    with database() as connection:
        cursor = connection.execute("DELETE FROM items WHERE id = ?", (item_id,))
    if cursor.rowcount == 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
