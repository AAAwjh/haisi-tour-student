"""语音接口：讯飞语音听写与语音合成代理。"""

from __future__ import annotations

import base64
import secrets
import time
from collections import defaultdict, deque
from threading import Lock

from flask import Blueprint, Response, current_app, g, request

from .. import speech
from ..auth import device_required
from ..errors import BizError
from ..response import ok
from ..utils import json_body, require_fields

speech_bp = Blueprint("speech", __name__)

SPEECH_RATE_LIMIT = 20
SPEECH_RATE_WINDOW_SECONDS = 60
UPLOAD_READ_LIMIT = speech.ASR_MAX_BYTES + 64 * 1024
TTS_AUDIO_TTL_SECONDS = 300
TTS_AUDIO_CACHE_LIMIT = 64

_RATE_LOCK = Lock()
_RATE_BUCKETS: dict[tuple[str, int], deque[float]] = defaultdict(deque)
_TTS_AUDIO_LOCK = Lock()
_TTS_AUDIO_CACHE: dict[str, tuple[float, bytes]] = {}


def _check_rate_limit(bucket: str, user_id: int) -> None:
    """按设备限制语音调用频率，防止课堂演示时误触发额度消耗。"""
    now = time.monotonic()
    with _RATE_LOCK:
        queue = _RATE_BUCKETS[(bucket, user_id)]
        while queue and now - queue[0] >= SPEECH_RATE_WINDOW_SECONDS:
            queue.popleft()
        if len(queue) >= SPEECH_RATE_LIMIT:
            raise BizError(429, "语音请求太频繁了，请稍后再试")
        queue.append(now)


def _not_configured(feature: str) -> BizError:
    return BizError(
        503,
        f"{feature}尚未配置，请在服务端设置 IFLYTEK_APP_ID、"
        "IFLYTEK_API_KEY、IFLYTEK_API_SECRET 后重试",
    )


def _store_tts_audio(audio: bytes) -> str:
    """把合成的 MP3 暂存为随机 token，供 App 原生播放器在短时间内免头读取。"""
    now = time.monotonic()
    token = secrets.token_urlsafe(24)
    with _TTS_AUDIO_LOCK:
        for key in [k for k, (expires_at, _) in _TTS_AUDIO_CACHE.items() if expires_at <= now]:
            _TTS_AUDIO_CACHE.pop(key, None)
        while len(_TTS_AUDIO_CACHE) >= TTS_AUDIO_CACHE_LIMIT:
            oldest = min(_TTS_AUDIO_CACHE, key=lambda k: _TTS_AUDIO_CACHE[k][0])
            _TTS_AUDIO_CACHE.pop(oldest, None)
        _TTS_AUDIO_CACHE[token] = (now + TTS_AUDIO_TTL_SECONDS, audio)
    return token


def _load_tts_audio(token: str) -> bytes | None:
    with _TTS_AUDIO_LOCK:
        stored = _TTS_AUDIO_CACHE.get(token)
        if stored is None:
            return None
        expires_at, audio = stored
        if expires_at <= time.monotonic():
            _TTS_AUDIO_CACHE.pop(token, None)
            return None
        return audio


@speech_bp.post("/speech/tts")
@device_required(write=True)
def speech_tts():
    """POST /api/speech/tts：把一段文本合成为 MP3，返回 base64 音频。"""
    if not speech.is_configured():
        raise _not_configured("语音合成")
    data = json_body()
    require_fields(data, ["text"])
    text = str(data["text"]).strip()
    if len(text) > speech.TTS_MAX_CHARS:
        raise BizError(
            400,
            "参数错误",
            errors=[{"field": "text", "message": f"最多 {speech.TTS_MAX_CHARS} 字"}],
        )
    delivery = str(data.get("delivery") or "base64").strip().lower()
    if delivery not in ("base64", "url"):
        raise BizError(
            400,
            "参数错误",
            errors=[{"field": "delivery", "message": "仅支持 base64 或 url"}],
        )
    _check_rate_limit("tts", g.user["id"])
    try:
        audio = speech.synthesize_speech(text)
    except speech.SpeechError as exc:
        current_app.logger.warning("TTS failed: %s", type(exc).__name__)
        raise BizError(503, "语音合成暂时不可用，请稍后重试") from exc
    if delivery == "url":
        token = _store_tts_audio(audio)
        return ok(
            {
                "audio_url": f"/speech/tts/audio/{token}.mp3",
                "mime": "audio/mpeg",
            }
        )
    return ok(
        {
            "audio_base64": base64.b64encode(audio).decode("ascii"),
            "mime": "audio/mpeg",
        }
    )


@speech_bp.get("/speech/tts/audio/<token>.mp3")
def speech_tts_audio(token: str):
    """App 原生 InnerAudioContext 播放短期合成音频：随机 token、5 分钟内有效。"""
    audio = _load_tts_audio(token)
    if audio is None:
        raise BizError(404, "语音文件已过期，请重新朗读")
    return Response(
        audio,
        mimetype="audio/mpeg",
        headers={"Cache-Control": "private, max-age=300"},
    )


@speech_bp.post("/speech/asr")
@device_required(write=True)
def speech_asr():
    """POST /api/speech/asr：上传 16k/16bit/mono PCM（multipart 字段 audio），返回文字。"""
    if not speech.is_configured():
        raise _not_configured("语音识别")
    upload = request.files.get("audio")
    if upload is None:
        raise BizError(
            400,
            "参数错误",
            errors=[{"field": "audio", "message": "请上传录音文件"}],
        )
    # 不同 App/机型在 uni.uploadFile 中给出的 MIME 可能是 audio/pcm、audio/wav
    # 或 application/octet-stream，因此以实际文件头和数据长度为准，不能盲信 MIME。
    raw = upload.stream.read(UPLOAD_READ_LIMIT + 1)
    if len(raw) > UPLOAD_READ_LIMIT:
        raise BizError(400, "录音时长不能超过 30 秒")
    try:
        pcm = speech.normalize_asr_pcm(raw)
    except ValueError as exc:
        raise BizError(415, str(exc)) from exc
    if len(pcm) > speech.ASR_MAX_BYTES:
        raise BizError(400, "录音时长不能超过 30 秒")
    if len(pcm) < 320 or len(pcm) % 2 != 0:
        raise BizError(400, "录音太短或格式不正确，请重新录音")
    _check_rate_limit("asr", g.user["id"])
    try:
        text = speech.recognize_pcm(pcm)
    except speech.SpeechError as exc:
        current_app.logger.warning("ASR failed: %s", type(exc).__name__)
        raise BizError(503, "语音识别暂时不可用，请改用键盘输入或稍后重试") from exc
    if not text:
        raise BizError(422, "未识别到清晰语音，请靠近麦克风重试")
    return ok({"text": text})
