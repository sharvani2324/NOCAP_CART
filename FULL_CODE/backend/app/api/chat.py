"""Grounded Conversational Chat endpoint."""
from __future__ import annotations

from fastapi import APIRouter, Request

from app.schemas import ChatRequest, ChatResponse

router = APIRouter(prefix="/api", tags=["chat"])


@router.post("/chat", response_model=ChatResponse)
def chat_turn(payload: ChatRequest, request: Request) -> ChatResponse:
    assistant = request.app.state.assistant
    return assistant.process_turn(
        message=payload.message.strip(),
        conversation_id=payload.conversation_id,
        selected_product_id=payload.selected_product_id,
        context_product_ids=payload.context_product_ids,
        context_query=payload.context_query,
        reset_context=payload.reset_context,
        persist=True,
    )
