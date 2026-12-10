"""
V.E.R.A — Bağımsız Gemini Live Gerçek Zamanlı Ses & Sohbet Motoru
V.O.R.I.O.N'dan tamamen bağımsızdır; kendi Gemini API anahtarını kullanır,
mikrofon dinler, hoparlörden konuşur ve ses profili değiştirildiğinde
anında canlı ses örneği ("Merhaba! Ben Vera...") okur.
"""

from __future__ import annotations

import asyncio
import math
import queue
import struct
import subprocess
import sys
import threading
import time
from typing import Any, Callable

from vera_apps import open_desktop_app

try:
    import pyaudio  # type: ignore
except Exception:
    pyaudio = None

try:
    from google import genai  # type: ignore
    from google.genai import types  # type: ignore
except Exception:
    genai = None
    types = None

LIVE_MODEL       = "models/gemini-2.5-flash-native-audio-latest"
SEND_SAMPLE_RATE = 16000
RECV_SAMPLE_RATE = 24000
CHUNK_SIZE       = 1024

VERA_SYSTEM_PROMPT = (
    "Sen V.E.R.A'sın — sıcak, samimi, zeki ve enerjik bir kadın masaüstü yapay zekâ asistanısın. "
    "Her zaman doğal, akıcı ve içten TÜRKÇE konuş. Kısa ve samimi yanıtlar ver. "
    "Kullanıcı Discord, Spotify, YouTube, Netflix veya Not Defteri açmanı isterse hemen open_desktop_app aracını çağır. "
    "Arka plan gürültüsü veya anlamsız sesleri sessizce yoksay."
)


def _pcm_rms(data: bytes) -> float:
    """16-bit PCM byte bloğundan 0.0..1.0 arası normalize ses seviyesi döndürür."""
    if not data or len(data) < 4:
        return 0.0
    n = len(data) // 2
    samples = struct.unpack(f"<{n}h", data[: n * 2])
    mean_sq = sum(s * s for s in samples) / max(1, n)
    rms = math.sqrt(mean_sq)
    return min(1.0, rms / 6500.0)


def _windows_tts_fallback(text: str) -> None:
    """API anahtarı henüz girilmediyse Windows yerleşik sesiyle kısa geri bildirim verir."""
    if sys.platform != "win32":
        return
    safe = text.replace("'", " ").replace('"', " ")
    ps = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        f"$s.Speak('{safe}');"
    )
    try:
        subprocess.Popen(
            ["powershell", "-NoProfile", "-Command", ps],
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except Exception:
        pass


class VeraEngine:
    """Bağımsız gerçek zamanlı ses + yazılı sohbet + ses önizleme motoru."""

    def __init__(
        self,
        get_api_key: Callable[[], str],
        get_voice: Callable[[], str],
        on_log: Callable[[str], None],
        on_state: Callable[[str], None],
        on_audio_level: Callable[[float], None],
    ) -> None:
        self.get_api_key    = get_api_key
        self.get_voice      = get_voice
        self.on_log         = on_log
        self.on_state       = on_state
        self.on_audio_level = on_audio_level

        self.muted: bool = False
        self._stop_event = threading.Event()
        self._restart_flag = threading.Event()
        self._text_queue: queue.Queue[str] = queue.Queue()
        self._thread: threading.Thread | None = None
        self._pya = None
        if pyaudio is not None:
            try:
                self._pya = pyaudio.PyAudio()
            except Exception:
                self._pya = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_forever, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        self._restart_flag.set()

    def reconnect(self) -> None:
        """API anahtarı veya ses profili değiştiğinde oturumu yeniler."""
        self._restart_flag.set()

    def send_text(self, text: str) -> None:
        clean = (text or "").strip()
        if not clean:
            return
        self._text_queue.put(clean)

    def preview_voice(self, voice_name: str) -> None:
        """Seçilen ses profiliyle anında 'Merhaba! Ben Vera...' ses örneği çalar."""
        threading.Thread(target=self._preview_voice_worker, args=(voice_name,), daemon=True).start()

    def _preview_voice_worker(self, voice_name: str) -> None:
        api_key = (self.get_api_key() or "").strip()
        if not api_key or genai is None or types is None or self._pya is None:
            _windows_tts_fallback(f"Merhaba, ben Vera. {voice_name} ses profili seçildi.")
            return

        async def _sample() -> None:
            client = genai.Client(api_key=api_key, http_options={"api_version": "v1beta"})
            cfg = types.LiveConnectConfig(
                response_modalities=["AUDIO"],
                system_instruction="Sadece kullanıcının söylediği kısa selamlamayı sıcak bir Türkçe ile seslendir.",
                speech_config=types.SpeechConfig(
                    voice_config=types.VoiceConfig(
                        prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice_name)
                    )
                ),
            )
            out_stream = self._pya.open(
                format=pyaudio.paInt16, channels=1, rate=RECV_SAMPLE_RATE, output=True
            )
            try:
                async with client.aio.live.connect(model=LIVE_MODEL, config=cfg) as session:
                    self.on_state("SPEAKING")
                    await session.send_client_content(
                        turns=types.Content(
                            role="user",
                            parts=[types.Part(text="Kısaca sadece şunu söyle: Merhaba! Ben Vera, sesimi nasıl buldun?")],
                        ),
                        turn_complete=True,
                    )
                    async for resp in session.receive():
                        sc = getattr(resp, "server_content", None)
                        if sc and getattr(sc, "model_turn", None):
                            for part in sc.model_turn.parts:
                                inline = getattr(part, "inline_data", None)
                                if inline and getattr(inline, "data", None):
                                    pcm = inline.data
                                    self.on_audio_level(_pcm_rms(pcm))
                                    await asyncio.to_thread(out_stream.write, pcm)
                        if sc and getattr(sc, "turn_complete", False):
                            break
            finally:
                self.on_audio_level(0.0)
                self.on_state("MUTED" if self.muted else "LISTENING")
                try:
                    out_stream.stop_stream()
                    out_stream.close()
                except Exception:
                    pass

        try:
            asyncio.run(_sample())
        except Exception as exc:
            self.on_log(f"SYS: Ses önizleme başarısız ({exc}).")
            _windows_tts_fallback("Merhaba, ben Vera.")

    def _run_forever(self) -> None:
        while not self._stop_event.is_set():
            api_key = (self.get_api_key() or "").strip()
            if not api_key:
                # API anahtarı yokken yazılı hızlı komutları yine de yanıtla
                try:
                    txt = self._text_queue.get(timeout=0.5)
                    self._handle_offline_text(txt)
                except queue.Empty:
                    pass
                continue

            if genai is None or types is None:
                self.on_log("ERR: google-genai kütüphanesi eksik.")
                time.sleep(5.0)
                continue

            self._restart_flag.clear()
            try:
                asyncio.run(self._live_session(api_key, self.get_voice()))
            except Exception as exc:
                if not self._stop_event.is_set() and not self._restart_flag.is_set():
                    self.on_log(f"SYS: Sesli bağlantı yenileniyor... ({str(exc)[:80]})")
                    time.sleep(2.5)

    def _handle_offline_text(self, text: str) -> None:
        low = text.lower()
        if any(k in low for k in ("discord", "spotify", "youtube", "netflix", "not defteri", "notepad")):
            res = open_desktop_app(text)
            self.on_log(f"VERA: {res}")
            return
        self.on_log("VERA: Sesli ve yapay zekâ sohbeti için Ayarlar'dan ücretsiz Gemini API anahtarını girmen yeterli!")

    async def _live_session(self, api_key: str, voice_name: str) -> None:
        client = genai.Client(api_key=api_key, http_options={"api_version": "v1beta"})

        tool_decl = types.FunctionDeclaration(
            name="open_desktop_app",
            description="Windows bilgisayar uygulaması açar (Discord, Spotify, YouTube, Netflix, Not Defteri vb.).",
            parameters=types.Schema(
                type="OBJECT",
                properties={"name": types.Schema(type="STRING", description="Uygulama adı")},
                required=["name"],
            ),
        )

        cfg = types.LiveConnectConfig(
            response_modalities=["AUDIO"],
            output_audio_transcription=types.AudioTranscriptionConfig(),
            input_audio_transcription=types.AudioTranscriptionConfig(),
            system_instruction=VERA_SYSTEM_PROMPT,
            tools=[types.Tool(function_declarations=[tool_decl])],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice_name or "Aoede")
                )
            ),
        )

        out_stream = None
        in_stream = None
        if self._pya is not None:
            try:
                out_stream = self._pya.open(
                    format=pyaudio.paInt16, channels=1, rate=RECV_SAMPLE_RATE, output=True
                )
            except Exception:
                out_stream = None
            try:
                in_stream = self._pya.open(
                    format=pyaudio.paInt16, channels=1, rate=SEND_SAMPLE_RATE,
                    input=True, frames_per_buffer=CHUNK_SIZE,
                )
            except Exception:
                in_stream = None

        audio_out_q: asyncio.Queue[bytes] = asyncio.Queue(maxsize=120)
        is_speaking = {"v": False}

        try:
            async with client.aio.live.connect(model=LIVE_MODEL, config=cfg) as session:
                self.on_log(f"SYS: V.E.R.A canlı ses bağlantısı hazır ({voice_name}).")
                self.on_state("MUTED" if self.muted else "LISTENING")

                async def mic_sender() -> None:
                    while not self._stop_event.is_set() and not self._restart_flag.is_set():
                        if in_stream is None or self.muted or is_speaking["v"]:
                            await asyncio.sleep(0.06)
                            continue
                        try:
                            data = await asyncio.to_thread(
                                in_stream.read, CHUNK_SIZE, exception_on_overflow=False
                            )
                            lvl = _pcm_rms(data)
                            if lvl > 0.04:
                                self.on_audio_level(lvl * 0.7)
                            await session.send_realtime_input(
                                audio=types.Blob(data=data, mime_type=f"audio/pcm;rate={SEND_SAMPLE_RATE}")
                            )
                        except Exception:
                            await asyncio.sleep(0.08)

                async def text_sender() -> None:
                    while not self._stop_event.is_set() and not self._restart_flag.is_set():
                        try:
                            txt = self._text_queue.get_nowait()
                        except queue.Empty:
                            await asyncio.sleep(0.08)
                            continue
                        self.on_state("THINKING")
                        try:
                            await session.send_client_content(
                                turns=types.Content(role="user", parts=[types.Part(text=txt)]),
                                turn_complete=True,
                            )
                        except Exception as exc:
                            self.on_log(f"ERR: Mesaj gönderilemedi: {exc}")

                async def speaker_player() -> None:
                    while not self._stop_event.is_set() and not self._restart_flag.is_set():
                        try:
                            pcm = await asyncio.wait_for(audio_out_q.get(), timeout=0.15)
                        except asyncio.TimeoutError:
                            if is_speaking["v"]:
                                is_speaking["v"] = False
                                self.on_audio_level(0.0)
                                self.on_state("MUTED" if self.muted else "LISTENING")
                            continue
                        is_speaking["v"] = True
                        self.on_state("SPEAKING")
                        self.on_audio_level(_pcm_rms(pcm))
                        if out_stream is not None:
                            await asyncio.to_thread(out_stream.write, pcm)

                async def receiver() -> None:
                    ai_buf: list[str] = []
                    usr_buf: list[str] = []
                    async for resp in session.receive():
                        if self._stop_event.is_set() or self._restart_flag.is_set():
                            break
                        # Araç çağrıları (uygulama açma)
                        tc = getattr(resp, "tool_call", None)
                        if tc and getattr(tc, "function_calls", None):
                            fn_resps = []
                            for fc in tc.function_calls:
                                if fc.name == "open_desktop_app":
                                    app_n = (fc.args or {}).get("name", "")
                                    msg = await asyncio.to_thread(open_desktop_app, str(app_n))
                                    fn_resps.append(types.FunctionResponse(id=fc.id, name=fc.name, response={"result": msg}))
                            if fn_resps:
                                await session.send_tool_response(function_responses=fn_resps)

                        sc = getattr(resp, "server_content", None)
                        if not sc:
                            continue

                        in_tr = getattr(sc, "input_transcription", None)
                        if in_tr and getattr(in_tr, "text", None):
                            usr_buf.append(in_tr.text)

                        out_tr = getattr(sc, "output_transcription", None)
                        if out_tr and getattr(out_tr, "text", None):
                            ai_buf.append(out_tr.text)

                        mt = getattr(sc, "model_turn", None)
                        if mt and getattr(mt, "parts", None):
                            for part in mt.parts:
                                inline = getattr(part, "inline_data", None)
                                if inline and getattr(inline, "data", None):
                                    await audio_out_q.put(inline.data)

                        if getattr(sc, "turn_complete", False):
                            if usr_buf:
                                u_txt = "".join(usr_buf).strip()
                                if u_txt:
                                    self.on_log(f"Sen: {u_txt}")
                                usr_buf.clear()
                            if ai_buf:
                                a_txt = "".join(ai_buf).strip()
                                if a_txt:
                                    self.on_log(f"VERA: {a_txt}")
                                ai_buf.clear()

                tasks = [
                    asyncio.create_task(mic_sender()),
                    asyncio.create_task(text_sender()),
                    asyncio.create_task(speaker_player()),
                    asyncio.create_task(receiver()),
                ]
                try:
                    done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                    for p in pending:
                        p.cancel()
                finally:
                    for t in tasks:
                        if not t.done():
                            t.cancel()
        finally:
            self.on_audio_level(0.0)
            for s in (in_stream, out_stream):
                if s is not None:
                    try:
                        s.stop_stream()
                        s.close()
                    except Exception:
                        pass
