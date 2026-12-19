"""朗读服务：优先使用 Edge 在线自然语音，失败时自动回退到 Windows 离线语音。"""

from __future__ import annotations

import asyncio
import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import logging
import os
from pathlib import Path
import subprocess
import threading

from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer

from ..languages import canonical_lang, detect_language, get_language, normalize_edge_voice, resolve_edge_voice

log = logging.getLogger(__name__)

MAX_SPEAK_CHARS = 3000


def _powershell_sapi_script(text_b64: str, culture: str, rate: float) -> str:
    sapi_rate = max(-10, min(10, int(round((rate - 1.0) * 10))))
    safe_culture = culture.replace("'", "")
    return f"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$culture = '{safe_culture}'
$base = $culture.Split('-')[0]
$voices = $s.GetInstalledVoices()
$v = $voices | Where-Object {{ $_.VoiceInfo.Culture.Name -eq $culture }} | Select-Object -First 1
if (-not $v) {{ $v = $voices | Where-Object {{ $_.VoiceInfo.Culture.Name -like ($base + '-*') }} | Select-Object -First 1 }}
if (-not $v) {{ $v = $voices | Where-Object {{ $_.VoiceInfo.Culture.Name -like ($base + '*') }} | Select-Object -First 1 }}
if ($v) {{ $s.SelectVoice($v.VoiceInfo.Name) }}
$s.Rate = {sapi_rate}
$s.Volume = 100
$text = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{text_b64}'))
$s.Speak($text)
"""


class SpeechService(QObject):
    """统一的朗读入口。

    state_changed 取值：stopped / loading / playing / paused / error
    """

    state_changed = Signal(str)
    _edge_ready = Signal(int, str)
    _edge_failed = Signal(int, str)
    _sapi_done = Signal(int, bool)

    def __init__(self, settings, cache_dir: Path, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.settings = settings
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="nov-tts")
        self._lock = threading.Lock()
        self._token = 0
        self._state = "stopped"
        self._mode: str | None = None
        self._pending: dict | None = None
        self._sapi_proc: subprocess.Popen | None = None

        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.audio.setVolume(0.9)
        self.player.setAudioOutput(self.audio)
        self.player.playbackStateChanged.connect(self._on_playback_state)
        self.player.mediaStatusChanged.connect(self._on_media_status)
        self.player.errorOccurred.connect(self._on_player_error)
        self._edge_ready.connect(self._on_edge_ready)
        self._edge_failed.connect(self._on_edge_failed)
        self._sapi_done.connect(self._on_sapi_done)

    # ------------------------------------------------------------------ state
    @property
    def state(self) -> str:
        return self._state

    @property
    def is_active(self) -> bool:
        return self._state in ("loading", "playing", "paused")

    def _set_state(self, state: str) -> None:
        if state != self._state:
            self._state = state
            self.state_changed.emit(state)

    # ------------------------------------------------------------------ public
    def speak(self, text: str, lang: str = "en", accent: str | None = None) -> None:
        clean = " ".join((text or "").split()).strip()
        if not clean:
            return
        if len(clean) > MAX_SPEAK_CHARS:
            clean = clean[:MAX_SPEAK_CHARS].rstrip() + "…"

        self._stop_internal(emit_stopped=False)
        self._token += 1
        token = self._token

        code = canonical_lang(lang)
        if not code:
            detected = detect_language(clean)
            code = canonical_lang(detected) or "en"

        cfg = self.settings.snapshot()
        rate = float(cfg.get("tts_rate") or 1.0)
        online = bool(cfg.get("tts_online", True))
        preferred_voice = normalize_edge_voice(cfg.get("tts_voice"))
        self._pending = {"text": clean, "lang": code, "accent": accent, "rate": rate, "voice": preferred_voice}
        self._set_state("loading")

        if online:
            self._executor.submit(self._synthesize_edge, token, clean, code, accent, rate, preferred_voice)
        else:
            self._begin_sapi(token)

    def stop(self) -> None:
        was_active = self._state != "stopped"
        self._token += 1
        self._stop_internal(emit_stopped=False)
        if was_active:
            self._set_state("stopped")

    def pause(self) -> None:
        """暂停当前朗读；正在合成时直接取消，离线语音不支持暂停则停止。"""
        if self._state == "loading":
            self.stop()
            return
        if self._state != "playing":
            return
        if self._mode == "edge":
            try:
                self.player.pause()
            except Exception:
                return
            self._set_state("paused")
        else:
            self.stop()

    def resume(self) -> None:
        """继续播放已暂停的自然语音。"""
        if self._state != "paused" or self._mode != "edge":
            return
        try:
            self.player.play()
        except Exception:
            return
        self._set_state("playing")

    def shutdown(self) -> None:
        self.stop()
        self._executor.shutdown(wait=False, cancel_futures=True)

    # ------------------------------------------------------------------ internal
    def _stop_internal(self, emit_stopped: bool = False) -> None:
        self._mode = None
        self._pending = None
        with self._lock:
            proc = self._sapi_proc
            self._sapi_proc = None
        if proc is not None:
            try:
                proc.terminate()
            except Exception:
                pass
        try:
            self.player.stop()
            self.player.setSource(QUrl())
        except Exception:
            pass
        if emit_stopped:
            self._set_state("stopped")

    def _cache_path(self, voice: str, rate: float, text: str) -> Path:
        rate_pct = int(round((rate - 1.0) * 100))
        rate_str = f"{rate_pct:+d}%"
        digest = hashlib.sha1(f"{voice}|{rate_str}|{text}".encode("utf-8")).hexdigest()
        return self.cache_dir / f"{digest}.mp3"

    def _synthesize_edge(
        self, token: int, text: str, lang: str, accent: str | None, rate: float, preferred_voice: str = ""
    ) -> None:
        tmp_path: Path | None = None
        try:
            import edge_tts

            voice = resolve_edge_voice(lang, accent, preferred_voice)
            path = self._cache_path(voice, rate, text)
            if not (path.exists() and path.stat().st_size > 512):
                rate_pct = int(round((rate - 1.0) * 100))
                rate_str = f"{rate_pct:+d}%"
                tmp_path = path.with_name(f"{path.stem}.{token}.{os.getpid()}.part")

                async def _save() -> None:
                    await edge_tts.Communicate(text, voice, rate=rate_str).save(str(tmp_path))

                asyncio.run(_save())
                if not tmp_path.exists() or tmp_path.stat().st_size <= 512:
                    raise RuntimeError("语音合成结果为空")
                os.replace(tmp_path, path)
                tmp_path = None
                self._prune_cache()
            self._edge_ready.emit(token, str(path))
        except Exception as exc:
            if tmp_path is not None:
                try:
                    tmp_path.unlink(missing_ok=True)
                except Exception:
                    pass
            log.info("Edge TTS failed, falling back to offline voice: %s", exc)
            self._edge_failed.emit(token, str(exc))

    def _on_edge_ready(self, token: int, path: str) -> None:
        if token != self._token or self._state != "loading" or self._mode is not None:
            return
        self._mode = "edge"
        self.player.setSource(QUrl.fromLocalFile(path))
        self.player.play()

    def _on_edge_failed(self, token: int, _error: str) -> None:
        if token != self._token or self._state != "loading":
            return
        self._begin_sapi(token)

    def _begin_sapi(self, token: int) -> None:
        pending = self._pending
        if token != self._token or not pending:
            return
        self._mode = "sapi"
        self._set_state("playing")
        self._executor.submit(
            self._run_sapi, token, pending["text"], pending["lang"], pending["rate"], pending.get("accent")
        )

    def _run_sapi(self, token: int, text: str, lang: str, rate: float, accent: str | None) -> None:
        proc: subprocess.Popen | None = None
        try:
            lang_obj = get_language(lang)
            if lang == "en" and accent == "uk":
                culture = "en-GB"
            elif lang == "en" and accent == "us":
                culture = "en-US"
            else:
                culture = lang_obj.sapi_culture if lang_obj else "en-US"
            script = _powershell_sapi_script(base64.b64encode(text.encode("utf-8")).decode("ascii"), culture, rate)
            encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            proc = subprocess.Popen(
                [
                    "powershell.exe",
                    "-NoProfile",
                    "-NonInteractive",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-EncodedCommand",
                    encoded,
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=creationflags,
            )
            with self._lock:
                if token != self._token:
                    try:
                        proc.terminate()
                    except Exception:
                        pass
                    return
                self._sapi_proc = proc
            returncode = proc.wait(timeout=180)
            self._sapi_done.emit(token, returncode == 0)
        except Exception as exc:
            log.warning("Offline TTS failed: %s", exc)
            if proc is not None:
                try:
                    proc.terminate()
                except Exception:
                    pass
            self._sapi_done.emit(token, False)

    def _on_sapi_done(self, token: int, ok: bool) -> None:
        if token != self._token or self._mode != "sapi":
            return
        with self._lock:
            self._sapi_proc = None
        self._mode = None
        self._set_state("stopped" if ok else "error")

    def _on_playback_state(self, state: QMediaPlayer.PlaybackState) -> None:
        if state == QMediaPlayer.PlaybackState.PlayingState and self._mode == "edge":
            self._set_state("playing")

    def _on_media_status(self, status: QMediaPlayer.MediaStatus) -> None:
        if self._mode != "edge":
            return
        if status == QMediaPlayer.MediaStatus.EndOfMedia:
            self._mode = None
            self._pending = None
            self._set_state("stopped")
        elif status == QMediaPlayer.MediaStatus.InvalidMedia:
            token = self._token
            self._mode = None
            self._set_state("loading")
            self._begin_sapi(token)

    def _on_player_error(self, _error: QMediaPlayer.Error, error_string: str) -> None:
        if self._mode != "edge":
            return
        log.info("QMediaPlayer error, falling back to offline voice: %s", error_string)
        token = self._token
        self._mode = None
        self._set_state("loading")
        self._begin_sapi(token)

    def _prune_cache(self) -> None:
        try:
            files = sorted(self.cache_dir.glob("*.mp3"), key=lambda p: p.stat().st_mtime)
            total = sum(p.stat().st_size for p in files)
            limit = 150 * 1024 * 1024
            while files and total > limit:
                victim = files.pop(0)
                total -= victim.stat().st_size
                victim.unlink(missing_ok=True)
            while len(files) > 400:
                victim = files.pop(0)
                victim.unlink(missing_ok=True)
        except Exception:
            pass
