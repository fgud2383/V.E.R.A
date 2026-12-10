"""
V.E.R.A — Bağımsız Gemini Live Ses, Görüntü (Vision), Barge-in & Bas-Konuş Motoru
Özellikler:
  • Gerçek zamanlı çift yönlü sesli sohbet (Gemini Live)
  • Barge-in (Konuşmayı Bölme): Kullanıcı konuşmaya başladığında V.E.R.A anında susar
  • Bas-Konuş (Push-to-Talk) ve Sürekli Dinleme modları
  • Gemini Live Vision: Ekran görüntüsü / yüklenen görseli canlı oturuma gönderme
  • Kişilik modları (Samimi, Profesyonel, Teknik Mentor)
  • Anlık ses profili önizlemesi ve son yanıtı tekrar okuma
  • Çevrimdışı temel komut yedeği (uygulama, ses, medya, Pomodoro, not)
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

from vera_apps import open_desktop_app, send_media_key, save_local_note, try_offline_command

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

PERSONALITIES = {
    "samimi": (
        "💛 Samimi",
        "Sıcak, samimi, esprili ve enerjik bir arkadaş gibi doğal Türkçe konuş. Kısa ve içten yanıtlar ver.",
    ),
    "profesyonel": (
        "💼 Profesyonel",
        "Kibar, net, düzenli ve profesyonel bir yönetici asistanı tonunda akıcı Türkçe konuş.",
    ),
    "teknik": (
        "💻 Teknik Mentor",
        "Yazılım, tasarım ve mühendislik konularında analitik, açıklayıcı ve çözüm odaklı bir teknik mentor tonunda Türkçe konuş.",
    ),
}


def _pcm_rms(data: bytes) -> float:
    if not data or len(data) < 4:
        return 0.0
    n = len(data) // 2
    samples = struct.unpack(f"<{n}h", data[: n * 2])
    rms = math.sqrt(sum(s * s for s in samples) / max(1, n))
    return min(1.0, rms / 6500.0)


def _windows_tts_fallback(text: str) -> None:
    if sys.platform != "win32":
        return
    safe = text.replace("'", " ").replace('"', " ").replace("\n", " ")[:300]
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
    """V.E.R.A v2.0 Bağımsız Ses, Vision ve Araç Motoru."""

    def __init__(
        self,
        get_api_key: Callable[[], str],
        get_voice: Callable[[], str],
        get_personality: Callable[[], str],
        get_clipboard: Callable[[], str],
        on_log: Callable[[str], None],
        on_state: Callable[[str], None],
        on_status: Callable[[bool, str], None],
        on_audio_level: Callable[[float], None],
        on_pomodoro: Callable[[int], None],
    ) -> None:
        self.get_api_key     = get_api_key
        self.get_voice       = get_voice
        self.get_personality = get_personality
        self.get_clipboard   = get_clipboard
        self.on_log          = on_log
        self.on_state        = on_state
        self.on_status       = on_status
        self.on_audio_level  = on_audio_level
        self.on_pomodoro     = on_pomodoro

        self.muted: bool = False
        self.push_to_talk: bool = False
        self.ptt_active: bool = False
        self.barge_in: bool = True

        self._stop_event = threading.Event()
        self._restart_flag = threading.Event()
        # Kuyruk öğeleri: ("text", str) veya ("vision", bytes, str)
        self._cmd_queue: queue.Queue[tuple] = queue.Queue()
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
        self._restart_flag.set()

    def send_text(self, text: str) -> None:
        clean = (text or "").strip()
        if not clean:
            return
        # Çevrimdışı / anlık yerel komutları hemen kontrol et
        offline = try_offline_command(clean, on_pomodoro=self.on_pomodoro)
        if offline is not None:
            self.on_log(f"VERA: {offline}")
            return
        self._cmd_queue.put(("text", clean))

    def send_image(self, jpeg_bytes: bytes, prompt: str) -> None:
        if not jpeg_bytes:
            return
        self._cmd_queue.put(("vision", jpeg_bytes, prompt.strip() or "Bu ekran görüntüsünü incele ve Türkçe açıkla."))

    def speak_aloud(self, text: str) -> None:
        """Son yanıtı tekrar seslendirir."""
        clean = (text or "").strip()
        if not clean:
            return
        api_key = (self.get_api_key() or "").strip()
        if not api_key or genai is None or types is None or self._pya is None:
            threading.Thread(target=_windows_tts_fallback, args=(clean,), daemon=True).start()
            return
        self.preview_voice(self.get_voice(), custom_text=f"Sadece şu metni doğal bir Türkçe ile oku: {clean[:320]}")

    def preview_voice(self, voice_name: str, custom_text: str | None = None) -> None:
        threading.Thread(target=self._preview_worker, args=(voice_name, custom_text), daemon=True).start()

    def _preview_worker(self, voice_name: str, custom_text: str | None) -> None:
        api_key = (self.get_api_key() or "").strip()
        spoken = custom_text or "Kısaca sadece şunu söyle: Merhaba! Ben Vera, sesimi nasıl buldun?"
        if not api_key or genai is None or types is None or self._pya is None:
            _windows_tts_fallback(f"Merhaba, ben Vera. {voice_name} ses profili seçildi.")
            return

        async def _sample() -> None:
            client = genai.Client(api_key=api_key, http_options={"api_version": "v1beta"})
            cfg = types.LiveConnectConfig(
                response_modalities=["AUDIO"],
                system_instruction="Sadece kullanıcının istediği cümleyi sıcak bir Türkçe ile seslendir.",
                speech_config=types.SpeechConfig(
                    voice_config=types.VoiceConfig(
                        prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice_name)
                    )
                ),
            )
            out_stream = self._pya.open(format=pyaudio.paInt16, channels=1, rate=RECV_SAMPLE_RATE, output=True)
            try:
                async with client.aio.live.connect(model=LIVE_MODEL, config=cfg) as session:
                    self.on_state("SPEAKING")
                    await session.send_client_content(
                        turns=types.Content(role="user", parts=[types.Part(text=spoken)]),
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
        except Exception:
            _windows_tts_fallback("Merhaba, ben Vera.")

    def _build_system_prompt(self) -> str:
        pkey = self.get_personality()
        _, tone = PERSONALITIES.get(pkey, PERSONALITIES["samimi"])
        return (
            f"Sen V.E.R.A'sın — kişisel masaüstü yapay zekâ asistanısın. {tone} "
            "Kullanıcı uygulama açmanı isterse open_desktop_app, müzik/ses kontrolü isterse media_control, "
            "odaklanma/Pomodoro isterse start_pomodoro, kopyaladığı/panodaki metni sorarsa read_clipboard, "
            "yerel not eklemek isterse save_note aracını kullan. "
            "Arka plan gürültülerini veya anlamsız sesleri sessizce yoksay."
        )

    def _run_forever(self) -> None:
        while not self._stop_event.is_set():
            api_key = (self.get_api_key() or "").strip()
            if not api_key:
                self.on_status(False, "Çevrimdışı")
                try:
                    item = self._cmd_queue.get(timeout=0.4)
                    if item[0] == "text":
                        res = try_offline_command(item[1], on_pomodoro=self.on_pomodoro)
                        if res:
                            self.on_log(f"VERA: {res}")
                        else:
                            self.on_log("VERA: Çevrimdışı moddayım. Yapay zekâ sohbeti için Ayarlar'dan ücretsiz Gemini API anahtarını ekleyebilirsin.")
                    elif item[0] == "vision":
                        self.on_log("VERA: Ekran analizi için Ayarlar'dan Gemini API anahtarını eklemen gerekiyor.")
                except queue.Empty:
                    pass
                continue

            if genai is None or types is None:
                self.on_status(False, "Motor Eksik")
                time.sleep(5.0)
                continue

            self._restart_flag.clear()
            self.on_status(False, "Bağlanıyor...")
            try:
                asyncio.run(self._live_session(api_key, self.get_voice()))
            except Exception:
                self.on_status(False, "Yeniden bağlanıyor...")
                if not self._stop_event.is_set() and not self._restart_flag.is_set():
                    time.sleep(2.5)

    async def _live_session(self, api_key: str, voice_name: str) -> None:
        client = genai.Client(api_key=api_key, http_options={"api_version": "v1beta"})

        tools_list = [
            types.FunctionDeclaration(
                name="open_desktop_app",
                description="Windows masaüstü uygulaması açar (Discord, Spotify, YouTube, Netflix, Not Defteri, Chrome vb.).",
                parameters=types.Schema(type="OBJECT", properties={"name": types.Schema(type="STRING")}, required=["name"]),
            ),
            types.FunctionDeclaration(
                name="media_control",
                description="Sistem sesini veya müzik oynatıcıyı kontrol eder (play_pause, next, prev, vol_up, vol_down, vol_mute).",
                parameters=types.Schema(type="OBJECT", properties={"action": types.Schema(type="STRING")}, required=["action"]),
            ),
            types.FunctionDeclaration(
                name="start_pomodoro",
                description="Odaklanma / Pomodoro sayacını belirtilen dakika boyunca başlatır.",
                parameters=types.Schema(type="OBJECT", properties={"minutes": types.Schema(type="INTEGER")}, required=["minutes"]),
            ),
            types.FunctionDeclaration(
                name="read_clipboard",
                description="Kullanıcının panoya (clipboard) son kopyaladığı metni okur.",
                parameters=types.Schema(type="OBJECT", properties={}),
            ),
            types.FunctionDeclaration(
                name="save_note",
                description="Kullanıcının söylediği notu yerel not defterine kaydeder.",
                parameters=types.Schema(type="OBJECT", properties={"text": types.Schema(type="STRING")}, required=["text"]),
            ),
        ]

        cfg = types.LiveConnectConfig(
            response_modalities=["AUDIO"],
            output_audio_transcription=types.AudioTranscriptionConfig(),
            input_audio_transcription=types.AudioTranscriptionConfig(),
            system_instruction=self._build_system_prompt(),
            tools=[types.Tool(function_declarations=tools_list)],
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
                out_stream = self._pya.open(format=pyaudio.paInt16, channels=1, rate=RECV_SAMPLE_RATE, output=True)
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

        def _clear_playback() -> None:
            while not audio_out_q.empty():
                try:
                    audio_out_q.get_nowait()
                except Exception:
                    break
            is_speaking["v"] = False

        try:
            async with client.aio.live.connect(model=LIVE_MODEL, config=cfg) as session:
                self.on_status(True, f"Canlı · {voice_name}")
                self.on_state("MUTED" if self.muted else "LISTENING")

                async def mic_sender() -> None:
                    barge_hits = 0
                    while not self._stop_event.is_set() and not self._restart_flag.is_set():
                        if in_stream is None or self.muted:
                            await asyncio.sleep(0.06)
                            continue
                        if self.push_to_talk and not self.ptt_active:
                            await asyncio.sleep(0.04)
                            continue
                        try:
                            data = await asyncio.to_thread(in_stream.read, CHUNK_SIZE, exception_on_overflow=False)
                            lvl = _pcm_rms(data)
                            if is_speaking["v"]:
                                # Barge-in: kullanıcı konuşmaya başlarsa V.E.R.A'yı nazikçe böl
                                if self.barge_in and lvl > 0.16:
                                    barge_hits += 1
                                    if barge_hits >= 3:
                                        _clear_playback()
                                        barge_hits = 0
                                        self.on_state("LISTENING")
                                else:
                                    barge_hits = 0
                                    await asyncio.sleep(0.02)
                                    continue
                            if lvl > 0.04:
                                self.on_audio_level(lvl * 0.75)
                            await session.send_realtime_input(
                                audio=types.Blob(data=data, mime_type=f"audio/pcm;rate={SEND_SAMPLE_RATE}")
                            )
                        except Exception:
                            await asyncio.sleep(0.08)

                async def cmd_sender() -> None:
                    while not self._stop_event.is_set() and not self._restart_flag.is_set():
                        try:
                            item = self._cmd_queue.get_nowait()
                        except queue.Empty:
                            await asyncio.sleep(0.06)
                            continue
                        self.on_state("THINKING")
                        try:
                            if item[0] == "text":
                                await session.send_client_content(
                                    turns=types.Content(role="user", parts=[types.Part(text=item[1])]),
                                    turn_complete=True,
                                )
                            elif item[0] == "vision":
                                _, jpeg_bytes, prompt = item
                                await session.send_realtime_input(
                                    media=types.Blob(data=jpeg_bytes, mime_type="image/jpeg")
                                )
                                await session.send_client_content(
                                    turns=types.Content(role="user", parts=[types.Part(text=prompt)]),
                                    turn_complete=True,
                                )
                        except Exception as exc:
                            self.on_log(f"ERR: İstek gönderilemedi: {exc}")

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
                        tc = getattr(resp, "tool_call", None)
                        if tc and getattr(tc, "function_calls", None):
                            fn_resps = []
                            for fc in tc.function_calls:
                                args = fc.args or {}
                                if fc.name == "open_desktop_app":
                                    msg = await asyncio.to_thread(open_desktop_app, str(args.get("name", "")))
                                elif fc.name == "media_control":
                                    msg = await asyncio.to_thread(send_media_key, str(args.get("action", "")))
                                elif fc.name == "start_pomodoro":
                                    mins = max(1, min(120, int(args.get("minutes", 25))))
                                    self.on_pomodoro(mins)
                                    msg = f"{mins} dakikalık Pomodoro sayacı başlatıldı."
                                elif fc.name == "read_clipboard":
                                    clip = self.get_clipboard()
                                    msg = clip[:2500] if clip else "Panoda kopyalanmış metin yok."
                                elif fc.name == "save_note":
                                    msg = await asyncio.to_thread(save_local_note, str(args.get("text", "")))
                                else:
                                    msg = "Tamamlandı."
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
                    asyncio.create_task(cmd_sender()),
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
