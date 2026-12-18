"""Tests for proximity-prioritized Voice STT, spectral/modulation gates, and command validation."""
from __future__ import annotations

import io
import math
import wave

import numpy as np
from fastapi.testclient import TestClient

from app.main import app
from app.core.config import get_settings
from app.retrieval.catalogue_loader import CatalogueIndex
from app.services.voice_stt import (
    analyze_audio_quality,
    decode_wav_to_16k_mono,
    get_voice_stt_service,
    validate_transcript_clarity,
)
from app.services.voice_vocab import CatalogueVoiceVocabulary, normalize_spoken_transcript


def _make_wav_bytes(samples: np.ndarray, sample_rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    clipped = np.clip(samples, -1.0, 1.0)
    int16 = (clipped * 32767.0).astype(np.int16)
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(int16.tobytes())
    return buf.getvalue()


def test_decode_and_reject_noise_fan_and_distant_boom() -> None:
    sr = 16000
    t = np.linspace(0, 1.2, int(sr * 1.2), endpoint=False, dtype=np.float32)

    # 1. Pure silence -> active_speech_ms == 0
    silence_wav = _make_wav_bytes(np.zeros(sr, dtype=np.float32), sr)
    pcm, out_sr = decode_wav_to_16k_mono(silence_wav)
    assert out_sr == 16000
    metrics_silence = analyze_audio_quality(pcm, out_sr)
    assert metrics_silence.active_speech_ms == 0.0

    # 2. Steady 70 Hz fan/traffic rumble -> rejected cleanly
    hum = 0.09 * np.sin(2.0 * math.pi * 70.0 * t).astype(np.float32)
    res_hum = get_voice_stt_service().transcribe_wav_bytes(_make_wav_bytes(hum, sr), language="en")
    assert res_hum["ok"] is False
    assert res_hum["unclear"] is True

    # 3. Simulated distant reverberant chatter (220 Hz low boom + weak modulated 1200 Hz)
    envelope = 0.5 + 0.5 * np.sin(2.0 * math.pi * 4.0 * t)
    distant_boom = (envelope * (0.045 * np.sin(2.0 * math.pi * 220.0 * t) + 0.008 * np.sin(2.0 * math.pi * 1200.0 * t))).astype(np.float32)
    metrics_distant = analyze_audio_quality(distant_boom, sr)
    assert metrics_distant.presence_to_boom_ratio < 0.72
    res_distant = get_voice_stt_service().transcribe_wav_bytes(_make_wav_bytes(distant_boom, sr), language="en")
    assert res_distant["ok"] is False
    assert res_distant["unclear"] is True

    # 4. Steady flat ambient crowd tone (lack of syllabic modulation) -> rejected
    steady_tone = (0.08 * np.sin(2.0 * math.pi * 1200.0 * t)).astype(np.float32)
    metrics_steady = analyze_audio_quality(steady_tone, sr)
    assert metrics_steady.modulation_cv < 0.22
    res_steady = get_voice_stt_service().transcribe_wav_bytes(_make_wav_bytes(steady_tone, sr), language="en")
    assert res_steady["ok"] is False
    assert res_steady["unclear"] is True


def test_transcript_clarity_rejects_background_fragments_and_fillers() -> None:
    # Mixed alphanumeric background fragment ("last700")
    ok_garbage, _, _ = validate_transcript_clarity("last700", avg_logprob=-0.45, no_speech_prob=0.1, compression_ratio=1.0)
    assert ok_garbage is False

    # Known Whisper silence hallucination
    ok_hall, _, _ = validate_transcript_clarity("Thank you.", avg_logprob=-0.2, no_speech_prob=0.05, compression_ratio=1.0)
    assert ok_hall is False

    # Standalone conversational filler from nearby background ("Okay", "Yeah", "Hello")
    for filler in ("Okay", "Yeah", "Hello", "Wait"):
        ok_filler, _, _ = validate_transcript_clarity(filler, avg_logprob=-0.25, no_speech_prob=0.05, compression_ratio=1.0)
        assert ok_filler is False

    # Distant low-clarity speech (high no_speech_prob / low confidence)
    ok_distant, _, _ = validate_transcript_clarity("Open product discovery", avg_logprob=-0.3, no_speech_prob=0.72, compression_ratio=1.1)
    assert ok_distant is False

    # Valid clear nearby command ("Open Product Discovery", "Compare", "Compare blue jeans with black jeans")
    for cmd in ("Compare", "Open Product Discovery", "Compare blue jeans with black jeans"):
        ok_valid, conf, err = validate_transcript_clarity(
            cmd,
            avg_logprob=-0.25,
            no_speech_prob=0.04,
            compression_ratio=1.1,
        )
        assert ok_valid is True
        assert conf > 0.65
        assert err is None


def test_voice_api_status_and_low_snr_rejection() -> None:
    with TestClient(app) as client:
        status_resp = client.get("/api/voice/status")
        assert status_resp.status_code == 200
        status_data = status_resp.json()
        assert status_data["engine"] == "faster-whisper-base"
        assert status_data["available"] is True

        # Simulated crowded ambient background babble (low SNR broadband noise) -> rejected cleanly
        sr = 16000
        rng = np.random.default_rng(7)
        crowded_babble = rng.normal(0.0, 0.018, int(sr * 1.0)).astype(np.float32)
        resp = client.post(
            "/api/voice/transcribe",
            files={"audio": ("crowded.wav", _make_wav_bytes(crowded_babble, sr), "audio/wav")},
            data={"language": "en", "mode": "auto"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["ok"] is False
        assert body["unclear"] is True


def test_catalogue_vocabulary_normalization_and_measurements() -> None:
    data_dir = get_settings().resolve_data_dir()
    assert data_dir is not None
    catalogue = CatalogueIndex.from_csv(data_dir / "catalogue.csv")
    vocab = CatalogueVoiceVocabulary(catalogue)

    assert len(vocab.brands) >= 20
    assert "NOCAP CART" in vocab.hotwords

    assert normalize_spoken_transcript("Show laptops under fifty thousand rupees", vocab) == "Show laptops under 50000 rupees"
    assert normalize_spoken_transcript("Show me a yoga mat of six millimeter thickness", vocab) == "Show me a yoga mat of 6 mm thickness"
    assert normalize_spoken_transcript("Find wired year phones", vocab) == "Find wired earphones"
    assert normalize_spoken_transcript("Mujhe do hazar ke andar shoes dikhao", vocab) == "Mujhe 2000 ke andar shoes dikhao"

    # Real catalogue brand phonetic alignment without altering unrelated English words
    sample_brand = vocab.brands[0]
    slightly_off = sample_brand[:-1] + ("z" if sample_brand[-1] != "z" else "k")
    normalized = normalize_spoken_transcript(f"Search {slightly_off} headphones", vocab)
    assert sample_brand in normalized or len(sample_brand) < 5


def test_six_acoustic_environments_quality_gate() -> None:
    sr = 16000
    dur = 1.4
    t = np.linspace(0, dur, int(sr * dur), endpoint=False, dtype=np.float32)

    # 1. Quiet room + direct near-field speech (syllabic bursts in 800-2200 Hz formants)
    syllables = np.maximum(0.0, np.sin(2.0 * math.pi * 3.5 * t)) ** 1.5
    near_voice = (syllables * (0.14 * np.sin(2.0 * math.pi * 850.0 * t) + 0.09 * np.sin(2.0 * math.pi * 1900.0 * t))).astype(np.float32)
    q_metrics = analyze_audio_quality(near_voice, sr)
    assert q_metrics.active_speech_ms >= 220.0
    assert q_metrics.estimated_snr >= 2.0
    assert q_metrics.presence_to_boom_ratio >= 0.72
    assert q_metrics.modulation_cv >= 0.22

    # 2. Direct near-field user speech over background fan/AC noise passes SNR & presence checks
    fan_bg = 0.012 * np.sin(2.0 * math.pi * 85.0 * t)
    near_over_fan = (near_voice + fan_bg).astype(np.float32)
    nf_metrics = analyze_audio_quality(near_over_fan, sr)
    assert nf_metrics.estimated_snr >= 2.0
    assert nf_metrics.presence_to_boom_ratio >= 0.72

    # 2b. Slightly soft user speech (rms ~0.005, quiet room) still passes acoustic gate instead of hanging on Listening
    soft_voice = (syllables * (0.009 * np.sin(2.0 * math.pi * 850.0 * t) + 0.006 * np.sin(2.0 * math.pi * 1800.0 * t))).astype(np.float32)
    sv_metrics = analyze_audio_quality(soft_voice, sr)
    assert 0.003 <= sv_metrics.rms < 0.012
    assert sv_metrics.active_speech_ms >= 120.0
    assert sv_metrics.estimated_snr >= 1.55

    # 3. Traffic rumble alone (60 Hz + 95 Hz) rejected before Whisper
    traffic = (0.07 * np.sin(2.0 * math.pi * 60.0 * t) + 0.05 * np.sin(2.0 * math.pi * 95.0 * t)).astype(np.float32)
    res_traffic = get_voice_stt_service().transcribe_wav_bytes(_make_wav_bytes(traffic, sr), language="en")
    assert res_traffic["ok"] is False and res_traffic["unclear"] is True

    # 4. Fan / AC hum alone (100 Hz steady) rejected
    ac_hum = (0.06 * np.sin(2.0 * math.pi * 100.0 * t)).astype(np.float32)
    res_ac = get_voice_stt_service().transcribe_wav_bytes(_make_wav_bytes(ac_hum, sr), language="en")
    assert res_ac["ok"] is False and res_ac["unclear"] is True

    # 5. Multiple people talking / distant background babble (modulated low-level mix) rejected
    rng = np.random.default_rng(123)
    distant_crowd = (0.005 * np.sin(2.0 * math.pi * 240.0 * t) + rng.normal(0.0, 0.004, len(t))).astype(np.float32)
    res_crowd = get_voice_stt_service().transcribe_wav_bytes(_make_wav_bytes(distant_crowd, sr), language="en")
    assert res_crowd["ok"] is False and res_crowd["unclear"] is True


def test_hands_free_cross_page_voice_workflow() -> None:
    """E2E backend workflow: Compare -> Search shampoo -> Chat 'Tell me about the shampoo' -> 'Does it have a refund?'."""
    with TestClient(app) as client:
        # Step 1: Compare blue jeans with black jeans
        left = client.post("/api/products/search", json={"query": "blue jeans", "limit": 4}).json()
        right = client.post("/api/products/search", json={"query": "black jeans", "limit": 4}).json()
        assert left["total"] >= 1 and right["total"] >= 1
        pid_a = left["items"][0]["product_id"]
        pid_b = next((it["product_id"] for it in right["items"] if it["product_id"] != pid_a), right["items"][0]["product_id"])
        cmp_res = client.post("/api/compare", json={"product_ids": [pid_a, pid_b]})
        assert cmp_res.status_code == 200
        assert len(cmp_res.json()["products"]) == 2

        # Step 2: Go to Product Discovery and search shampoo
        shampoo_search = client.post("/api/products/search", json={"query": "shampoo", "limit": 10}).json()
        assert shampoo_search["total"] >= 1
        shampoo_ids = [it["product_id"] for it in shampoo_search["items"] if it.get("product_id")]

        # Step 3 & 4: Go back to AI Assistant and ask "Now tell me about the shampoo" with cross-page context
        t1 = client.post(
            "/api/chat",
            json={
                "message": "Now tell me about the shampoo.",
                "context_product_ids": shampoo_ids,
                "context_query": "shampoo",
            },
        )
        assert t1.status_code == 200
        d1 = t1.json()
        cid = d1["conversation_id"]
        assert d1["action"] in ("answer", "clarify")
        assert len(d1["cited_product_ids"]) >= 1

        # Verbal follow-up selecting first item, then asking "Does it have a refund?"
        t2 = client.post("/api/chat", json={"message": "the first one", "conversation_id": cid})
        assert t2.status_code == 200
        d2 = t2.json()
        assert d2["action"] == "answer"
        assert len(d2["cited_product_ids"]) == 1

        # Step 5: Does it have a refund? -> product-specific return eligibility + official policy citation
        t3 = client.post("/api/chat", json={"message": "Does it have a refund?", "conversation_id": cid})
        assert t3.status_code == 200
        d3 = t3.json()
        assert d3["action"] == "answer"
        assert d3["cited_product_ids"] == d2["cited_product_ids"]
        assert len(d3["cited_policy_sections"]) >= 1

        # Hindi / Hinglish follow-up parity
        t4 = client.post("/api/chat", json={"message": "Kya isme warranty milti hai?", "conversation_id": cid})
        assert t4.status_code == 200
        assert t4.json()["action"] in ("answer", "refuse")


def test_cross_category_comparison_never_rejected() -> None:
    """Any two catalogue products (e.g. Hair Oil vs Body Lotion, Shampoo vs Face Wash) must compare cleanly."""
    with TestClient(app) as client:
        for prompt, exp_subs in (
            ("Compare hair oil with body lotion.", {"Hair Oil", "Body Lotion"}),
            ("Compare shampoo with face wash.", {"Shampoo", "Face Wash"}),
            ("Compare headphones with Bluetooth speakers.", {"Wired Earphones", "Bluetooth Speakers"}),
        ):
            chat_res = client.post("/api/chat", json={"message": prompt, "reset_context": True})
            assert chat_res.status_code == 200
            chat_body = chat_res.json()
            assert chat_body["action"] == "answer"
            pids = [p["product_id"] for p in chat_body["products"]]
            assert len(pids) == 2
            subs = {p["sub_category"] for p in chat_body["products"]}
            assert subs == exp_subs

            cmp_res = client.post("/api/compare", json={"product_ids": pids})
            assert cmp_res.status_code == 200
            cmp_body = cmp_res.json()
            assert len(cmp_body["products"]) == 2
            assert any("Cross-category comparison" in pt for pt in cmp_body["comparison_intelligence"])
