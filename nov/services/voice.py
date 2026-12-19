"""语音输入服务：基于本地 faster-whisper 模型识别中英文口语，首次使用自动下载模型。"""

from __future__ import annotations

from collections import deque
import logging
import os
import queue
import threading

from PySide6.QtCore import QObject, QTimer, Signal

from ..config import data_dir
from ..i18n import t

log = logging.getLogger(__name__)

_MODEL_REPO = "Systran/faster-whisper-small"
_MODEL_DIR_NAME = "faster-whisper-small"
_SAMPLE_RATE = 16000
_FRAME_MS = 30
_FRAME_SAMPLES = _SAMPLE_RATE * _FRAME_MS // 1000
_FRAME_BYTES = _FRAME_SAMPLES * 2
_PRE_ROLL_FRAMES = 8
_END_SILENCE_SECONDS = 0.7
_MAX_SEGMENT_SECONDS = 14.0
_MIN_SEGMENT_SECONDS = 0.35


class VoiceInputError(Exception):
    """语音输入错误（消息已是当前界面语言的友好提示）。"""


def _join_segment_text(segments) -> str:
    """把 Whisper 分段结果拼成一行文本，兼顾中英文标点与空格。"""
    parts: list[str] = []
    for segment in segments:
        text = " ".join(str(getattr(segment, "text", "") or "").split())
        if text:
            parts.append(text)
    if not parts:
        return ""
    result = parts[0]
    for part in parts[1:]:
        last = result[-1] if result else ""
        first = part[0] if part else ""
        if last.isascii() and first.isascii() and last not in ".,!?;:" and first not in ".,!?;:":
            result += " " + part
        else:
            result += part
    return " ".join(result.split()).strip()


class VoiceInputService(QObject):
    """麦克风语音输入（中英文自动识别）。

    listening_changed 取值：True 已开始聆听 / False 已停止；failed 携带错误说明。
    status_changed 用于显示模型准备/下载等临时状态。
    """

    recognized = Signal(str)
    listening_changed = Signal(bool)
    failed = Signal(str)
    status_changed = Signal(str)
    _model_ready = Signal(int)
    _failure_stop = Signal(int)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._lock = threading.Lock()
        self._token = 0
        self._listening = False
        self._capture_token = 0
        self._audio_source = None
        self._audio_io = None
        self._fmt_rate = _SAMPLE_RATE
        self._fmt_channels = 1
        self._fmt_code = "int16"
        self._pcm_tail = bytearray()
        self._pre_roll: deque[bytes] = deque(maxlen=_PRE_ROLL_FRAMES)
        self._segment: list[bytes] = []
        self._segment_seconds = 0.0
        self._silence_seconds = 0.0
        self._in_speech = False
        self._noise_floor = 0.004
        self._capture_timer = QTimer(self)
        self._capture_timer.setInterval(40)
        self._capture_timer.timeout.connect(self._read_audio)

        self._model = None
        self._model_dir = data_dir() / "models" / _MODEL_DIR_NAME
        self._jobs: queue.Queue = queue.Queue()
        self._worker_thread: threading.Thread | None = None
        self._model_ready.connect(self._on_model_ready)
        self._failure_stop.connect(self._on_failure_stop)

    def is_listening(self) -> bool:
        return self._listening

    # ------------------------------------------------------------------ session control
    def start(self, culture: str = "") -> None:
        """开始聆听；culture 参数保留用于兼容旧调用，Whisper 会自动识别中英文。"""
        self._stop_capture(flush=True)
        self._token += 1
        token = self._token
        self._reset_segment()
        self._listening = True
        self.listening_changed.emit(True)
        if self._model is not None:
            self._start_capture(token)
            return
        self.status_changed.emit(t("正在准备语音模型…"))
        self._ensure_worker()
        self._jobs.put((token, "prepare", None))

    def stop(self) -> None:
        self._stop_capture(flush=True)
        was_listening = self._listening
        self._listening = False
        if was_listening:
            self.listening_changed.emit(False)

    def _on_model_ready(self, token: int) -> None:
        if token != self._token or not self._listening:
            return
        self._start_capture(token)
        self.status_changed.emit(t("正在聆听… 再次点击停止"))

    def _on_failure_stop(self, token: int) -> None:
        if token != self._token:
            return
        self._stop_capture(flush=False)
        was_listening = self._listening
        self._listening = False
        if was_listening:
            self.listening_changed.emit(False)

    def _on_capture_error(self, token: int, message: str) -> None:
        if token != self._token:
            return
        self._stop_capture(flush=False)
        was_listening = self._listening
        self._listening = False
        if was_listening:
            self.listening_changed.emit(False)
        self.failed.emit(message)

    # ------------------------------------------------------------------ model worker
    def _ensure_worker(self) -> None:
        with self._lock:
            if self._worker_thread is not None and self._worker_thread.is_alive():
                return
            self._worker_thread = threading.Thread(target=self._worker_loop, name="nov-voice-whisper", daemon=True)
            self._worker_thread.start()

    def _worker_loop(self) -> None:
        while True:
            job = self._jobs.get()
            try:
                if job is None:
                    return
                token, kind, payload = job
                if kind == "prepare":
                    try:
                        self._load_model(token)
                    except Exception as exc:  # noqa: BLE001
                        log.warning("voice model prepare failed: %s", exc)
                        if token == self._token:
                            self._failure_stop.emit(token)
                            self.failed.emit(self._error_text(exc))
                    else:
                        if token == self._token:
                            self._model_ready.emit(token)
                elif kind == "audio":
                    try:
                        if self._model is None:
                            self._load_model(token)
                        if token != self._token:
                            continue
                        text = self._transcribe(payload)
                    except Exception as exc:  # noqa: BLE001
                        log.exception("voice transcription failed")
                        if token == self._token:
                            self.failed.emit(self._error_text(exc))
                        continue
                    if text and token == self._token:
                        self.recognized.emit(text)
            finally:
                self._jobs.task_done()

    @staticmethod
    def _error_text(exc: Exception) -> str:
        if isinstance(exc, VoiceInputError):
            return str(exc)
        message = str(exc).strip()[:120]
        if not message:
            message = exc.__class__.__name__
        return t("语音识别失败：{error}").format(error=message)

    def _download_model(self) -> None:
        try:
            from huggingface_hub import snapshot_download
        except Exception as exc:  # noqa: BLE001
            raise VoiceInputError(t("缺少语音识别组件，请运行「安装依赖.bat」后重试。")) from exc
        os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
        os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
        self._model_dir.parent.mkdir(parents=True, exist_ok=True)
        last_error: Exception | None = None
        for endpoint in ("https://hf-mirror.com", None):
            try:
                snapshot_download(
                    _MODEL_REPO,
                    local_dir=str(self._model_dir),
                    endpoint=endpoint,
                    max_workers=4,
                    allow_patterns=["config.json", "model.bin", "tokenizer.json", "vocabulary.txt"],
                )
                if (self._model_dir / "model.bin").exists():
                    return
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                log.warning("voice model download via %s failed: %s", endpoint, exc)
        raise VoiceInputError(t("语音模型下载失败，请检查网络后重试。")) from last_error

    def _load_model(self, token: int) -> None:
        if self._model is not None:
            return
        try:
            from faster_whisper import WhisperModel
        except Exception as exc:  # noqa: BLE001
            raise VoiceInputError(t("缺少语音识别组件，请运行「安装依赖.bat」后重试。")) from exc
        if not (self._model_dir / "model.bin").exists():
            if token == self._token:
                self.status_changed.emit(t("首次使用：正在下载语音模型（约 460 MB）…"))
            self._download_model()
        threads = max(2, min(8, os.cpu_count() or 4))
        try:
            model = WhisperModel(str(self._model_dir), device="cpu", compute_type="int8", cpu_threads=threads)
        except Exception:
            model = WhisperModel(str(self._model_dir), device="cpu", compute_type="float32", cpu_threads=threads)
        self._model = model

    def _transcribe(self, audio):
        model = self._model
        if model is None:
            return ""
        segments, _info = model.transcribe(
            audio,
            language=None,
            task="transcribe",
            beam_size=5,
            condition_on_previous_text=False,
            without_timestamps=True,
            vad_filter=False,
        )
        return _join_segment_text(segments)

    # ------------------------------------------------------------------ audio capture
    def _start_capture(self, token: int) -> None:
        self._stop_capture(flush=False)
        try:
            from PySide6.QtMultimedia import QAudioFormat, QAudioSource, QMediaDevices
        except Exception:  # noqa: BLE001
            self._on_capture_error(token, t("无法启动麦克风录音，请检查系统输入设备。"))
            return
        device = QMediaDevices.defaultAudioInput()
        if device is None or device.isNull():
            self._on_capture_error(token, t("未检测到麦克风，请检查系统输入设备。"))
            return

        fmt = QAudioFormat()
        fmt.setSampleRate(_SAMPLE_RATE)
        fmt.setChannelCount(1)
        fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
        if not device.isFormatSupported(fmt):
            preferred = device.preferredFormat()
            fmt = QAudioFormat()
            fmt.setSampleRate(preferred.sampleRate() or 48000)
            fmt.setChannelCount(preferred.channelCount() or 1)
            fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
            if not device.isFormatSupported(fmt):
                fmt = preferred
        self._fmt_rate = int(fmt.sampleRate()) or _SAMPLE_RATE
        self._fmt_channels = max(1, int(fmt.channelCount()))
        sample_format = fmt.sampleFormat()
        if sample_format == QAudioFormat.SampleFormat.Int16:
            self._fmt_code = "int16"
        elif sample_format == QAudioFormat.SampleFormat.Float:
            self._fmt_code = "float32"
        elif sample_format == QAudioFormat.SampleFormat.Int32:
            self._fmt_code = "int32"
        else:
            self._on_capture_error(token, t("无法启动麦克风录音，请检查系统输入设备。"))
            return

        try:
            source = QAudioSource(device, fmt, self)
            bytes_per_second = max(1, self._fmt_rate * self._fmt_channels * 2)
            source.setBufferSize(max(4096, bytes_per_second // 2))
            io = source.start()
        except Exception as exc:  # noqa: BLE001
            log.warning("audio capture start failed: %s", exc)
            self._on_capture_error(token, t("无法启动麦克风录音，请检查系统输入设备。"))
            return
        if io is None:
            try:
                source.stop()
                source.deleteLater()
            except Exception:
                pass
            self._on_capture_error(token, t("无法启动麦克风录音，请检查系统输入设备。"))
            return
        self._audio_source = source
        self._audio_io = io
        self._capture_token = token
        self._pcm_tail.clear()
        self._reset_segment()
        self._capture_timer.start()

    def _stop_capture(self, flush: bool = True) -> None:
        self._capture_timer.stop()
        if flush and self._audio_io is not None:
            self._read_audio()
        if flush:
            self._flush_segment(min_seconds=0.25)
        self._reset_segment()
        source = self._audio_source
        self._audio_source = None
        self._audio_io = None
        if source is not None:
            try:
                source.stop()
            except Exception:
                pass
            try:
                source.deleteLater()
            except Exception:
                pass

    def _read_audio(self) -> None:
        io = self._audio_io
        if io is None:
            return
        try:
            data = bytes(io.readAll())
        except Exception:
            data = b""
        if not data:
            return
        pcm = self._normalize_audio(data)
        if not pcm:
            return
        self._pcm_tail.extend(pcm)
        while len(self._pcm_tail) >= _FRAME_BYTES:
            frame = bytes(self._pcm_tail[:_FRAME_BYTES])
            del self._pcm_tail[:_FRAME_BYTES]
            self._process_frame(frame)

    def _normalize_audio(self, data: bytes) -> bytes:
        """把麦克风采集的字节统一转成 16 kHz 单声道 16-bit PCM。"""
        if not data:
            return b""
        if self._fmt_code == "int16" and self._fmt_rate == _SAMPLE_RATE and self._fmt_channels == 1:
            if len(data) % 2:
                data = data[:-1]
            return data
        try:
            import numpy as np
        except Exception:
            return b""
        if self._fmt_code == "int16":
            raw = data[: len(data) - (len(data) % 2)]
            arr = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
        elif self._fmt_code == "float32":
            raw = data[: len(data) - (len(data) % 4)]
            arr = np.frombuffer(raw, dtype="<f4").astype(np.float32)
        elif self._fmt_code == "int32":
            raw = data[: len(data) - (len(data) % 4)]
            arr = np.frombuffer(raw, dtype="<i4").astype(np.float32) / 2147483648.0
        else:
            return b""
        if arr.size == 0:
            return b""
        channels = max(1, int(self._fmt_channels))
        if channels > 1:
            usable = len(arr) - (len(arr) % channels)
            if usable <= 0:
                return b""
            arr = arr[:usable].reshape(-1, channels).mean(axis=1)
        rate = int(self._fmt_rate)
        if rate > 0 and rate != _SAMPLE_RATE and arr.size > 1:
            target_len = max(1, int(round(arr.size * _SAMPLE_RATE / rate)))
            x_old = np.linspace(0.0, 1.0, num=arr.size, endpoint=False)
            x_new = np.linspace(0.0, 1.0, num=target_len, endpoint=False)
            arr = np.interp(x_new, x_old, arr).astype(np.float32)
        clipped = np.clip(arr, -1.0, 1.0)
        return (clipped * 32767.0).astype("<i2").tobytes()

    def _process_frame(self, frame: bytes) -> None:
        try:
            import numpy as np
        except Exception:
            return
        samples = np.frombuffer(frame, dtype="<i2").astype(np.float32) / 32768.0
        if samples.size == 0:
            return
        rms = float(np.sqrt(np.mean(samples * samples)))
        threshold = max(0.007, self._noise_floor * 3.2)
        frame_seconds = _FRAME_MS / 1000.0
        if not self._in_speech:
            if rms >= threshold:
                self._in_speech = True
                self._segment = list(self._pre_roll)
                self._segment.append(frame)
                self._segment_seconds = len(self._segment) * frame_seconds
                self._silence_seconds = 0.0
                self._pre_roll.clear()
            else:
                self._noise_floor = max(0.001, min(0.05, self._noise_floor * 0.95 + rms * 0.05))
                self._pre_roll.append(frame)
            return
        self._segment.append(frame)
        self._segment_seconds += frame_seconds
        if rms < threshold * 0.75:
            self._silence_seconds += frame_seconds
        else:
            self._silence_seconds = 0.0
        if self._silence_seconds >= _END_SILENCE_SECONDS or self._segment_seconds >= _MAX_SEGMENT_SECONDS:
            self._flush_segment(min_seconds=_MIN_SEGMENT_SECONDS)
            self._reset_segment()

    def _flush_segment(self, *, min_seconds: float = _MIN_SEGMENT_SECONDS) -> None:
        if not self._segment:
            return
        frames = self._segment
        self._segment = []
        duration = len(frames) * (_FRAME_MS / 1000.0)
        self._segment_seconds = 0.0
        self._silence_seconds = 0.0
        if duration < min_seconds:
            return
        raw = b"".join(frames)
        if not raw:
            return
        try:
            import numpy as np
        except Exception:
            return
        audio = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
        if audio.size == 0:
            return
        if float(np.max(np.abs(audio))) < 0.004:
            return
        token = self._capture_token or self._token
        self._jobs.put((token, "audio", audio))

    def _reset_segment(self) -> None:
        self._in_speech = False
        self._segment = []
        self._segment_seconds = 0.0
        self._silence_seconds = 0.0
        self._pre_roll.clear()
        self._pcm_tail.clear()
