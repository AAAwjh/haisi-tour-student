"""讯飞语音签名、PCM 分帧与未配置降级测试。"""

from __future__ import annotations

import base64
import struct
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

import pytest
from app import speech


def _voice_mp3() -> bytes:
    return (Path(__file__).parent / "fixtures" / "voice_16k.mp3").read_bytes()


def _wav_bytes(
    pcm: bytes, *, sample_rate: int = 16000, channels: int = 1, bits: int = 16, fmt: int = 1
) -> bytes:
    block_align = max(1, channels * bits // 8)
    byte_rate = sample_rate * block_align
    fmt_chunk = struct.pack(
        "<HHIIHH", fmt, channels, sample_rate, byte_rate, block_align, bits
    )
    body = b"WAVEfmt " + struct.pack("<I", len(fmt_chunk)) + fmt_chunk
    body += b"data" + struct.pack("<I", len(pcm)) + pcm
    return b"RIFF" + struct.pack("<I", len(body)) + body


def test_signed_url_contains_auth_date_host_without_exposing_secret():
    date = "Thu, 17 Dec 2026 12:00:00 GMT"
    url = speech.build_signed_url(
        speech.IAT_HOST,
        speech.IAT_PATH,
        "test-key",
        "test-secret",
        date=date,
    )
    assert url.startswith("wss://iat-api.xfyun.cn/v2/iat?")
    assert "authorization=" in url
    assert "host=iat-api.xfyun.cn" in url
    assert "test-secret" not in url
    query = parse_qs(urlparse(url).query)
    authorization = base64.b64decode(query["authorization"][0]).decode("utf-8")
    assert 'api_key="test-key"' in authorization
    assert "hmac-sha256" in authorization
    assert "test-secret" not in authorization


def test_iat_frames_have_start_middle_end_status():
    frames = speech._iat_frames(b"x" * (speech.IAT_FRAME_BYTES * 3))
    assert [status for status, _ in frames] == [0, 1, 2]
    assert len(frames[-1][1]) == speech.IAT_FRAME_BYTES
    short = speech._iat_frames(b"x" * 100)
    assert [status for status, _ in short] == [0, 2]
    assert short[-1][1] == b""


def test_extract_iat_text_from_ws_words():
    result = {
        "ws": [
            {"cw": [{"w": "杭州"}, {"w": "西湖"}]},
            {"cw": [{"w": "很美"}]},
        ]
    }
    assert speech._extract_iat_text(result) == "杭州西湖很美"
    assert speech._extract_iat_text({"text": "备用文本"}) == "备用文本"


def test_normalize_asr_pcm_keeps_raw_and_strips_valid_wav_header():
    raw = bytes(range(256)) * 3
    assert speech.normalize_asr_pcm(raw) == raw
    wav = _wav_bytes(raw)
    assert speech.normalize_asr_pcm(wav) == raw
    # 流式写出的 WAV 在未回填大小时，以实际剩余数据为准。
    unfinalized = wav[:40] + struct.pack("<I", 0xFFFFFFFF) + raw
    assert speech.normalize_asr_pcm(unfinalized) == raw


def test_normalize_asr_pcm_decodes_app_native_mp3_to_16k_mono_pcm():
    mp3 = _voice_mp3()
    assert mp3[:2] == b"\xff\xf3"  # LAME 16k 单声道 MP3 帧头，不是 raw PCM
    pcm = speech.normalize_asr_pcm(mp3)
    assert len(pcm) > 640
    assert len(pcm) % 2 == 0
    assert len(pcm) <= speech.ASR_MAX_BYTES
    assert any(pcm)  # 非全零的 440Hz 测试音


@pytest.mark.parametrize(
    "candidate",
    [
        _wav_bytes(b"\x00" * 640, sample_rate=8000),
        _wav_bytes(b"\x00" * 640, channels=2),
        _wav_bytes(b"\x00" * 640, bits=8),
        _wav_bytes(b"\x00" * 640, fmt=3),
        b"RIFF" + b"\x00" * 30,
        b"ID3" + b"\x00" * 640,
        b"#!AMR\n" + b"\x00" * 640,
        b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 640,
        b"\xff\xfb" + b"\x00" * 640,
    ],
)
def test_normalize_asr_pcm_rejects_wrong_format_without_crashing(candidate):
    with pytest.raises(ValueError):
        speech.normalize_asr_pcm(candidate)


def test_speech_config_requires_all_three_values(monkeypatch):
    monkeypatch.setattr(
        speech,
        "settings",
        SimpleNamespace(iflytek_app_id="", iflytek_api_key="", iflytek_api_secret=""),
    )
    assert speech.is_configured() is False
    monkeypatch.setattr(
        speech,
        "settings",
        SimpleNamespace(
            iflytek_app_id="app",
            iflytek_api_key="key",
            iflytek_api_secret="secret",
        ),
    )
    assert speech.is_configured() is True


@pytest.mark.usefixtures("require_db")
def test_tts_and_asr_success_paths_with_mocked_provider(
    client, monkeypatch, device_headers_factory
):
    monkeypatch.setattr(speech, "is_configured", lambda: True)
    monkeypatch.setattr(speech, "synthesize_speech", lambda text: b"fake-mp3")
    monkeypatch.setattr(speech, "recognize_pcm", lambda pcm: "推荐杭州西湖")
    headers = device_headers_factory()
    tts = client.post(
        "/api/speech/tts", json={"text": "你好"}, headers=headers
    )
    assert tts.status_code == 200
    tts_data = tts.get_json()["data"]
    assert base64.b64decode(tts_data["audio_base64"]) == b"fake-mp3"
    assert tts_data["mime"] == "audio/mpeg"

    asr = client.post(
        "/api/speech/asr",
        data={"audio": (BytesIO(b"\x00" * 640), "voice.pcm", "audio/pcm")},
        content_type="multipart/form-data",
        headers=headers,
    )
    assert asr.status_code == 200
    assert asr.get_json()["data"] == {"text": "推荐杭州西湖"}

    too_long = client.post(
        "/api/speech/tts", json={"text": "字" * 501}, headers=headers
    )
    assert too_long.status_code == 400


@pytest.mark.usefixtures("require_db")
def test_tts_url_delivery_serves_temporary_mp3_for_app_player(
    client, monkeypatch, device_headers_factory
):
    monkeypatch.setattr(speech, "is_configured", lambda: True)
    calls = []
    fake_audio = b"ID3\x04\x00\x00fake-mp3-bytes"

    def fake_synthesize(text):
        calls.append(text)
        return fake_audio

    monkeypatch.setattr(speech, "synthesize_speech", fake_synthesize)
    headers = device_headers_factory()
    response = client.post(
        "/api/speech/tts",
        json={"text": "故宫值得一去", "delivery": "url"},
        headers=headers,
    )
    assert response.status_code == 200
    payload = response.get_json()["data"]
    assert "audio_base64" not in payload
    assert payload["mime"] == "audio/mpeg"
    assert payload["audio_url"].startswith("/speech/tts/audio/")
    assert payload["audio_url"].endswith(".mp3")
    assert calls == ["故宫值得一去"]

    audio_response = client.get("/api" + payload["audio_url"])
    assert audio_response.status_code == 200
    assert audio_response.data == fake_audio
    assert audio_response.mimetype == "audio/mpeg"
    assert "max-age=300" in audio_response.headers["Cache-Control"]
    # 随机 token 不是设备鉴权，失效或错误的 token 不返回音频。
    assert client.get("/api/speech/tts/audio/not-a-token.mp3").status_code == 404

    bad_delivery = client.post(
        "/api/speech/tts",
        json={"text": "你好", "delivery": "local-file"},
        headers=headers,
    )
    assert bad_delivery.status_code == 400
    assert calls == ["故宫值得一去"]


@pytest.mark.usefixtures("require_db")
def test_speech_endpoints_require_configuration(
    client, monkeypatch, device_headers_factory
):
    monkeypatch.setattr(speech, "is_configured", lambda: False)
    headers = device_headers_factory()
    tts = client.post("/api/speech/tts", json={"text": "你好"}, headers=headers)
    assert tts.status_code == 503
    assert "尚未配置" in tts.get_json()["message"]
    asr = client.post(
        "/api/speech/asr",
        data={"audio": (BytesIO(b"\x00" * 320), "voice.pcm")},
        content_type="multipart/form-data",
        headers=headers,
    )
    assert asr.status_code == 503


@pytest.mark.usefixtures("require_db")
def test_asr_accepts_app_wav_upload_and_strips_header(
    client, monkeypatch, device_headers_factory
):
    monkeypatch.setattr(speech, "is_configured", lambda: True)
    captured = {}

    def fake_recognize(pcm):
        captured["pcm"] = pcm
        return "故宫值得一去"

    monkeypatch.setattr(speech, "recognize_pcm", fake_recognize)
    raw = (b"\x11\x22" * 320)
    response = client.post(
        "/api/speech/asr",
        data={"audio": (BytesIO(_wav_bytes(raw)), "voice.wav", "audio/wav")},
        content_type="multipart/form-data",
        headers=device_headers_factory(),
    )
    assert response.status_code == 200
    assert captured["pcm"] == raw
    assert response.get_json()["data"] == {"text": "故宫值得一去"}


@pytest.mark.usefixtures("require_db")
def test_asr_accepts_app_mp3_upload_and_decodes_before_provider(
    client, monkeypatch, device_headers_factory
):
    monkeypatch.setattr(speech, "is_configured", lambda: True)
    captured = {}

    def fake_recognize(pcm):
        captured["pcm"] = pcm
        return "香山红叶"

    monkeypatch.setattr(speech, "recognize_pcm", fake_recognize)
    response = client.post(
        "/api/speech/asr",
        data={"audio": (BytesIO(_voice_mp3()), "native.mp3", "audio/mpeg")},
        content_type="multipart/form-data",
        headers=device_headers_factory(),
    )
    assert response.status_code == 200
    assert len(captured["pcm"]) > 640
    assert captured["pcm"] != _voice_mp3()
    assert response.get_json()["data"] == {"text": "香山红叶"}


@pytest.mark.usefixtures("require_db")
def test_asr_rejects_compressed_audio_before_provider(
    client, monkeypatch, device_headers_factory
):
    monkeypatch.setattr(speech, "is_configured", lambda: True)
    monkeypatch.setattr(
        speech, "recognize_pcm", lambda _pcm: (_ for _ in ()).throw(AssertionError)
    )
    response = client.post(
        "/api/speech/asr",
        data={"audio": (BytesIO(b"ID3" + b"\x00" * 640), "voice.mp3", "audio/mpeg")},
        content_type="multipart/form-data",
        headers=device_headers_factory(),
    )
    assert response.status_code == 415
    assert "不受支持" in response.get_json()["message"]
