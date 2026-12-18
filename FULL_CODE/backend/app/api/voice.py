"""Processed-audio Speech-to-Text routes for AI Navigation."""
from __future__ import annotations

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from app.services.voice_stt import get_voice_stt_service

router = APIRouter(prefix="/api/voice", tags=["voice"])


@router.get("/status")
def voice_stt_status() -> dict:
    return get_voice_stt_service().status()


@router.post("/transcribe")
async def transcribe_processed_audio(
    audio: UploadFile = File(...),
    language: str = Form(default="en"),
    mode: str = Form(default="auto"),
) -> dict:
    raw_bytes = await audio.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Empty audio upload.")
    if len(raw_bytes) > 6 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Audio clip exceeds 6 MB limit.")

    service = get_voice_stt_service()
    try:
        return service.transcribe_wav_bytes(raw_bytes, language=language, mode=mode)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Speech recognition engine unavailable: {exc}") from exc
