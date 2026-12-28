"""讯飞语音听写（ASR）与语音合成（TTS）的服务端代理。

密钥只在服务端读取，前端只提交录音字节或待朗读文本。
ASR 接收 16kHz、16bit、单声道 raw PCM；TTS 输出 MP3 音频字节。
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import io
import json
import struct
import time
from datetime import datetime, timezone
from email.utils import format_datetime
from urllib.parse import quote

import av
import websocket

from .config import settings

IAT_HOST = "iat-api.xfyun.cn"
IAT_PATH = "/v2/iat"
TTS_HOST = "tts-api.xfyun.cn"
TTS_PATH = "/v2/tts"

ASR_SAMPLE_RATE = 16000
ASR_MAX_SECONDS = 30
ASR_MAX_BYTES = ASR_SAMPLE_RATE * 2 * ASR_MAX_SECONDS
TTS_MAX_CHARS = 500
TTS_MAX_BYTES = 4 * 1024 * 1024
IAT_FRAME_BYTES = 1280  # 40ms @ 16kHz/16bit/mono


class SpeechError(RuntimeError):
    """语音服务不可用或识别失败；对外只展示安全的通用文案。"""


def is_configured() -> bool:
    """语音所需的讯飞应用三要素是否齐全。"""
    return all(
        str(value or "").strip()
        for value in (
            getattr(settings, "iflytek_app_id", ""),
            getattr(settings, "iflytek_api_key", ""),
            getattr(settings, "iflytek_api_secret", ""),
        )
    )


def build_signed_url(
    host: str,
    path: str,
    api_key: str,
    api_secret: str,
    date: str | None = None,
) -> str:
    """按讯飞 WebSocket 鉴权要求生成带 authorization/date/host 的 URL。"""
    stamp = date or format_datetime(datetime.now(timezone.utc), usegmt=True)
    signature_origin = (
        f"host: {host}\ndate: {stamp}\nGET {path} HTTP/1.1"
    )
    digest = hmac.new(
        api_secret.encode("utf-8"),
        signature_origin.encode("utf-8"),
        hashlib.sha256,
    ).digest()
    signature = base64.b64encode(digest).decode("ascii")
    authorization_origin = (
        f'api_key="{api_key}", algorithm="hmac-sha256", '
        f'headers="host date request-line", signature="{signature}"'
    )
    authorization = base64.b64encode(authorization_origin.encode("utf-8")).decode(
        "ascii"
    )
    query = (
        f"authorization={quote(authorization)}&date={quote(stamp)}&host={quote(host)}"
    )
    return f"wss://{host}{path}?{query}"


def _connect(host: str, path: str, *, timeout: int = 25):
    """建立讯飞 WebSocket 连接；异常摘要不含 URL 与签名。"""
    if not is_configured():
        raise SpeechError("语音服务尚未配置")
    url = build_signed_url(
        host,
        path,
        str(settings.iflytek_api_key).strip(),
        str(settings.iflytek_api_secret).strip(),
    )
    try:
        return websocket.create_connection(url, timeout=timeout)
    except Exception as exc:
        raise SpeechError("语音服务连接失败，请稍后重试") from exc


def _extract_iat_text(result: dict) -> str:
    """从听写结果中拼接识别文字；优先 ws[].cw[].w，兼容带 text 的返回。"""
    pieces: list[str] = []
    for item in result.get("ws") or []:
        if not isinstance(item, dict):
            continue
        for word in item.get("cw") or []:
            if isinstance(word, dict) and word.get("w"):
                pieces.append(str(word["w"]))
    if pieces:
        return "".join(pieces)
    text = result.get("text")
    return str(text) if isinstance(text, str) else ""


def _iat_frames(pcm: bytes) -> list[tuple[int, bytes]]:
    """把 PCM 切成讯飞建议的 40ms 帧，首帧 status=0、末帧 status=2。"""
    chunks = [
        pcm[index : index + IAT_FRAME_BYTES]
        for index in range(0, len(pcm), IAT_FRAME_BYTES)
    ]
    if not chunks:
        return []
    if len(chunks) == 1:
        return [(0, chunks[0]), (2, b"")]
    frames: list[tuple[int, bytes]] = [(0, chunks[0])]
    frames.extend((1, chunk) for chunk in chunks[1:-1])
    frames.append((2, chunks[-1]))
    return frames


def _iat_payload(status: int, audio: bytes, *, first: bool) -> dict:
    payload: dict = {
        "data": {
            "status": status,
            "format": "audio/L16;rate=16000",
            "encoding": "raw",
            "audio": base64.b64encode(audio).decode("ascii") if audio else "",
        }
    }
    if first:
        payload["common"] = {"app_id": settings.iflytek_app_id}
        payload["business"] = {
            "language": "zh_cn",
            "domain": "iat",
            "accent": "mandarin",
            "vad_eos": 3000,
        }
    return payload


def _wav_pcm_payload(data: bytes) -> bytes:
    """校验单声道 16kHz/16bit PCM WAV 并取出 data 块；不合规抛 ValueError。"""
    if len(data) < 12 or data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise ValueError("录音文件头不完整，请重新录音")
    pos = 12
    fmt = None
    pcm = None
    while pos + 8 <= len(data):
        chunk_id = data[pos : pos + 4]
        size = struct.unpack_from("<I", data, pos + 4)[0]
        body = pos + 8
        if chunk_id == b"fmt ":
            if size < 16 or body + 16 > len(data):
                raise ValueError("录音文件头不完整，请重新录音")
            audio_format, channels, sample_rate, _byte_rate, _block_align, bits = (
                struct.unpack_from("<HHIIHH", data, body)
            )
            fmt = (audio_format, channels, sample_rate, bits)
        elif chunk_id == b"data":
            if body > len(data):
                raise ValueError("录音数据不完整，请重新录音")
            available = len(data) - body
            # 部分流式 WAV 录音头可能先写 0/0xFFFFFFFF 或未及时回填大小，按实际数据取。
            data_size = available if size in (0, 0xFFFFFFFF) or size > available else size
            pcm = data[body : body + data_size]
            break
        next_pos = body + size + (size & 1)
        if next_pos <= pos:
            raise ValueError("录音文件格式异常，请重新录音")
        pos = next_pos
    if fmt is None or pcm is None:
        raise ValueError("录音文件头不完整，请重新录音")
    if fmt != (1, 1, ASR_SAMPLE_RATE, 16):
        raise ValueError("仅支持 16kHz/16bit/单声道录音，请重新录音")
    return pcm


def _looks_like_mp3_frame(data: bytes) -> bool:
    """MPEG 音频帧同步：11 个 1 + layer != 0（AAC ADTS 的 layer 为 0）。"""
    return (
        len(data) >= 4
        and data[0] == 0xFF
        and (data[1] & 0xE0) == 0xE0
        and ((data[1] >> 1) & 0x03) != 0
    )


def _decode_compressed_pcm(data: bytes) -> bytes:
    """用 PyAV（内置 FFmpeg）把 App 原生 MP3 / AMR-WB / AMR-NB 解码为 16k 单声道 s16le。"""
    try:
        with av.open(io.BytesIO(data), mode="r") as container:
            streams = container.streams.audio
            if not streams:
                raise ValueError("录音格式不受支持，请重新录音")
            stream = streams[0]
            resampler = av.AudioResampler(
                format="s16", layout="mono", rate=ASR_SAMPLE_RATE
            )
            pcm = bytearray()

            def append_frames(frames) -> None:
                if not frames:
                    return
                if not isinstance(frames, (list, tuple)):
                    frames = [frames]
                for frame in frames:
                    if frame.samples <= 0:
                        continue
                    # 目标格式固定为单声道 s16，每样本 2 字节；plane 尾部可能有 padding。
                    raw = bytes(frame.planes[0])
                    pcm.extend(raw[: frame.samples * 2])

            for frame in container.decode(stream):
                append_frames(resampler.resample(frame))
                if len(pcm) > ASR_MAX_BYTES + 32 * 1024:
                    # 已经能确定超过 30 秒，无需继续解码整段大文件。
                    break
            else:
                append_frames(resampler.resample(None))
            return bytes(pcm)
    except av.FFmpegError as exc:
        raise ValueError("录音格式不受支持，请重新录音") from exc


def normalize_asr_pcm(data: bytes) -> bytes:
    """
    把 App 上传的音频归一为讯飞 iat 需要的裸 PCM。

    支持以下真实输入：
    - H5：16kHz/16bit/单声道 raw PCM，原样返回；
    - 官方 App 原生录音若返回 WAV：校验后剥掉 RIFF/fmt/data 头取裸 PCM。
    - DCloud Android 录音器实际输出：format=mp3 得到 MP3；请求 PCM 时
      MediaRecorder 在 16kHz 下实际生成 AMR-WB（format=wav/PCM 不生效）。
      这里用 PyAV 把 MP3 / AMR-WB / AMR-NB 解码并重采样为 16k 单声道 s16le。
    其它明确是压缩容器/不完整 WAV 的情况抛 ValueError，由接口返回可读错误。
    """
    if not isinstance(data, (bytes, bytearray)):
        raise ValueError("录音格式不受支持，请重新录音")
    raw = bytes(data)
    if raw.startswith(b"RIFF"):
        if raw[8:12] != b"WAVE":
            raise ValueError("录音格式不受支持，请重新录音")
        return _wav_pcm_payload(raw)
    if (
        raw.startswith((b"ID3", b"#!AMR\n", b"#!AMR-WB\n"))
        or _looks_like_mp3_frame(raw)
        or (len(raw) >= 8 and raw[4:8] == b"ftyp")
    ):
        return _decode_compressed_pcm(raw)
    if raw.startswith((b"OggS", b"fLaC")):
        raise ValueError("录音格式不受支持，请重新录音")
    return raw


def recognize_pcm(pcm: bytes) -> str:
    """识别 16k/16bit/mono PCM，返回中文文本；失败抛 SpeechError。"""
    if not is_configured():
        raise SpeechError("语音服务尚未配置")
    if not isinstance(pcm, (bytes, bytearray)) or len(pcm) < 320:
        raise SpeechError("录音数据太短")
    if len(pcm) % 2 != 0:
        raise SpeechError("录音格式不正确")
    if len(pcm) > ASR_MAX_BYTES:
        raise SpeechError("录音时长超过限制")

    connection = _connect(IAT_HOST, IAT_PATH)
    try:
        frames = _iat_frames(bytes(pcm))
        for index, (status, audio) in enumerate(frames):
            connection.send(
                json.dumps(
                    _iat_payload(status, audio, first=index == 0),
                    ensure_ascii=False,
                )
            )
            if index < len(frames) - 1:
                time.sleep(0.04)
        pieces: list[str] = []
        while True:
            raw = connection.recv()
            if not raw:
                raise SpeechError("语音识别服务未返回结果")
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8", errors="replace")
            try:
                message = json.loads(raw)
            except ValueError as exc:
                raise SpeechError("语音识别服务返回异常") from exc
            if int(message.get("code") or 0) != 0:
                raise SpeechError("语音识别服务暂时不可用，请稍后重试")
            data = message.get("data") or {}
            result = data.get("result") or {}
            if isinstance(result, dict):
                text = _extract_iat_text(result)
                if text:
                    pieces.append(text)
            if int(data.get("status") or 0) == 2:
                break
        return "".join(pieces).strip()
    except SpeechError:
        raise
    except Exception as exc:
        raise SpeechError("语音识别失败，请稍后重试") from exc
    finally:
        try:
            connection.close()
        except Exception:  # noqa: BLE001 - 关闭失败不影响主流程
            pass


def _tts_payload(text: str) -> dict:
    voice = str(getattr(settings, "iflytek_tts_voice", "") or "xiaoyan")
    return {
        "common": {"app_id": settings.iflytek_app_id},
        "business": {
            "aue": "lame",
            "sfl": 1,
            "vcn": voice,
            "tte": "UTF8",
            "speed": 50,
            "volume": 50,
            "pitch": 50,
        },
        "data": {
            "status": 2,
            "text": base64.b64encode(text.encode("utf-8")).decode("ascii"),
        },
    }


def synthesize_speech(text: str) -> bytes:
    """合成 MP3 音频，返回音频字节；失败抛 SpeechError。"""
    if not is_configured():
        raise SpeechError("语音服务尚未配置")
    clean = str(text or "").strip()
    if not clean:
        raise SpeechError("朗读文本不能为空")
    if len(clean) > TTS_MAX_CHARS:
        raise SpeechError("朗读文本过长")

    connection = _connect(TTS_HOST, TTS_PATH)
    try:
        connection.send(json.dumps(_tts_payload(clean), ensure_ascii=False))
        chunks: list[bytes] = []
        total = 0
        while True:
            raw = connection.recv()
            if not raw:
                raise SpeechError("语音合成服务未返回音频")
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8", errors="replace")
            try:
                message = json.loads(raw)
            except ValueError as exc:
                raise SpeechError("语音合成服务返回异常") from exc
            if int(message.get("code") or 0) != 0:
                raise SpeechError("语音合成服务暂时不可用，请稍后重试")
            data = message.get("data") or {}
            audio = data.get("audio")
            if isinstance(audio, str) and audio:
                try:
                    chunk = base64.b64decode(audio)
                except Exception as exc:
                    raise SpeechError("语音合成音频格式异常") from exc
                chunks.append(chunk)
                total += len(chunk)
                if total > TTS_MAX_BYTES:
                    raise SpeechError("语音合成音频过大")
            if int(data.get("status") or 0) == 2:
                break
        if not chunks:
            raise SpeechError("语音合成服务未返回音频")
        return b"".join(chunks)
    except SpeechError:
        raise
    except Exception as exc:
        raise SpeechError("语音合成失败，请稍后重试") from exc
    finally:
        try:
            connection.close()
        except Exception:  # noqa: BLE001 - 关闭失败不影响主流程
            pass
