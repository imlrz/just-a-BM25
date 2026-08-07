"""HTTP API aligned with the Agent Memory Leaderboard Add/Search contract."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, Request
from pydantic import BaseModel, ConfigDict, Field

from app.store import MemoryStore, MessageToStore


class Message(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Literal["user", "assistant"]
    content: str = Field(min_length=1)
    timestamp: int | None = None


class AddRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: str = Field(min_length=1)
    messages: list[Message] = Field(min_length=1)
    user_id: str = Field(min_length=1)
    session_id: str = Field(min_length=1)


class AddResponse(BaseModel):
    success: Literal[True] = True
    request_id: str
    user_id: str
    session_id: str


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1)
    options: list[str] | None = None
    user_id: str = Field(min_length=1)
    top_k: int = Field(ge=1, le=1000)


class MemoryResult(BaseModel):
    id: str
    content: str
    score: float
    created_at: str


class SearchResponse(BaseModel):
    data: list[MemoryResult]


def create_app(database_path: str | Path | None = None) -> FastAPI:
    app = FastAPI(
        title="Just a BM25",
        version="0.2.0",
        description="Raw memory storage with BM25 retrieval.",
    )
    resolved_path = database_path or os.getenv("MEMORY_DB_PATH", "data/memories.db")
    app.state.memory_store = MemoryStore(resolved_path)

    @app.get("/health")
    def health(request: Request) -> dict[str, object]:
        return {
            "status": "ok",
            "memories": request.app.state.memory_store.count(),
        }

    @app.post("/v1/memories/add", response_model=AddResponse)
    def add_memory(payload: AddRequest, request: Request) -> AddResponse:
        request.app.state.memory_store.add(
            request_id=payload.request_id,
            user_id=payload.user_id,
            session_id=payload.session_id,
            messages=[
                MessageToStore(
                    role=message.role,
                    content=message.content,
                    timestamp=message.timestamp,
                )
                for message in payload.messages
            ],
        )
        return AddResponse(
            request_id=payload.request_id,
            user_id=payload.user_id,
            session_id=payload.session_id,
        )

    @app.post("/v1/memories/search", response_model=SearchResponse)
    def search_memory(payload: SearchRequest, request: Request) -> SearchResponse:
        results = request.app.state.memory_store.search(
            user_id=payload.user_id,
            query=payload.query,
            top_k=payload.top_k,
        )
        return SearchResponse(data=[MemoryResult(**result.__dict__) for result in results])

    return app


app = create_app()
