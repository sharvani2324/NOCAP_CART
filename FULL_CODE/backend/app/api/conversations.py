"""Conversation Persistence API routes."""
from __future__ import annotations

import uuid
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

router = APIRouter(prefix="/api/conversations", tags=["conversations"])


class NewConversationRequest(BaseModel):
    title: Optional[str] = None


@router.get("")
def list_conversations(request: Request, limit: int = 30) -> dict:
    repo = request.app.state.repository
    return {"items": repo.list_conversations(limit=limit)}


@router.post("")
def create_conversation(payload: NewConversationRequest, request: Request) -> dict:
    repo = request.app.state.repository
    cid = f"C-{uuid.uuid4().hex[:8].upper()}"
    repo.ensure_conversation(cid, title=payload.title or "New Shopping Session")
    return {"conversation_id": cid, "title": payload.title or "New Shopping Session"}


@router.get("/{conversation_id}")
def get_conversation(conversation_id: str, request: Request) -> dict:
    repo = request.app.state.repository
    detail = repo.get_conversation_detail(conversation_id)
    if not detail:
        raise HTTPException(status_code=404, detail=f"Conversation {conversation_id} not found.")
    return detail
