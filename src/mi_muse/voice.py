"""Voz local: transcripción con Whisper y síntesis con Piper.

Todo corre en tu máquina, sin APIs:
- Escuchar: faster-whisper. Modelo en MUSE_WHISPER_MODEL
  (tiny/base/small/medium; 'small' es buen equilibrio en español).
  Se descarga la primera vez y queda en caché.
- Hablar: Piper. Voz en MUSE_PIPER_VOICE (por defecto
  es_ES-davefx-medium), descargada a data/piper/ la primera vez.
  También acepta la ruta a un .onnx que ya tengas.

Instalación: pip install -e ".[voz]"
"""

from __future__ import annotations

import logging
import os
import subprocess
import warnings
import wave
from pathlib import Path

_whisper = None
_piper = None


def _missing(package: str) -> RuntimeError:
    return RuntimeError(
        f"Falta {package} para la voz local. Instala: pip install -e \".[voz]\""
    )


def _quiet_huggingface() -> None:
    """Silencia el ruido conocido de la descarga del modelo Whisper.

    En Windows sin symlinks, huggingface_hub avisa en cada arranque
    de que la caché funciona «degradada» y de que la petición va sin
    autenticar. Es inofensivo y no requiere token: solo ensucia la
    terminal. Los errores de verdad siguen saliendo.
    """
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    logging.getLogger("huggingface_hub").setLevel(logging.ERROR)
    warnings.filterwarnings(
        "ignore",
        message=r".*cache-system uses symlinks.*",
        category=UserWarning,
    )


def transcribe_audio(path: str | Path, language: str = "es") -> str:
    """Transcribe un archivo de audio (ogg, wav, mp3...) a texto."""
    global _whisper
    _quiet_huggingface()
    if _whisper is None:
        try:
            from faster_whisper import WhisperModel
        except ImportError:
            raise _missing("faster-whisper") from None
        model_name = os.getenv("MUSE_WHISPER_MODEL", "small")
        device = os.getenv("MUSE_WHISPER_DEVICE", "auto")
        compute = os.getenv("MUSE_WHISPER_COMPUTE", "default")
        _whisper = WhisperModel(model_name, device=device, compute_type=compute)
    segments, _info = _whisper.transcribe(
        str(path), language=language, vad_filter=True
    )
    return " ".join(segment.text.strip() for segment in segments).strip()


def _piper_voice_path() -> Path:
    configured = os.getenv("MUSE_PIPER_VOICE", "es_ES-davefx-medium")
    candidate = Path(configured).expanduser()
    if candidate.suffix == ".onnx" and candidate.exists():
        return candidate
    voices_dir = Path.cwd() / "data" / "piper"
    voices_dir.mkdir(parents=True, exist_ok=True)
    model_path = voices_dir / f"{configured}.onnx"
    if not model_path.exists():
        try:
            from piper_tts.download_voices import download_voice
        except ImportError:
            raise _missing("piper-tts") from None
        download_voice(configured, voices_dir)
    return model_path


def synthesize_speech(text: str, out_path: str | Path) -> Path:
    """Sintetiza texto a un .wav local con Piper."""
    global _piper
    if _piper is None:
        try:
            from piper_tts import PiperVoice
        except ImportError:
            raise _missing("piper-tts") from None
        _piper = PiperVoice.load(_piper_voice_path())
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_path), "wb") as wav_file:
        _piper.synthesize_wav(text, wav_file)
    return out_path


def to_ogg_opus(wav_path: str | Path) -> Path | None:
    """Convierte wav a ogg/opus con ffmpeg si está disponible.

    Telegram prefiere ogg/opus para notas de voz; sin ffmpeg se
    envía el wav como audio, que también funciona.
    """
    wav_path = Path(wav_path)
    ogg_path = wav_path.with_suffix(".ogg")
    try:
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", str(wav_path),
                "-c:a", "libopus", "-b:a", "32k", str(ogg_path),
            ],
            check=True,
            capture_output=True,
            timeout=60,
        )
        return ogg_path
    except Exception:
        return None


def _sounddevice():
    try:
        import sounddevice

        return sounddevice
    except ImportError:
        raise _missing("sounddevice") from None
    except OSError:
        raise RuntimeError(
            "No se encontró PortAudio para usar el micrófono. "
            "En Linux instálalo con: sudo apt install libportaudio2. "
            "En Windows y macOS viene incluido con sounddevice."
        ) from None


def record_microphone(
    out_path: str | Path,
    samplerate: int = 16000,
    input_fn=input,
    print_fn=print,
) -> Path:
    """Graba del micrófono hasta que pulses Enter (push-to-talk)."""
    sd = _sounddevice()
    frames: list[bytes] = []

    def callback(indata, _frames, _time, _status):
        frames.append(bytes(indata))

    device = os.getenv("MUSE_MIC_DEVICE") or None
    if device and device.isdigit():
        device = int(device)
    print_fn("🎙 Grabando... pulsa Enter para parar.")
    with sd.RawInputStream(
        samplerate=samplerate,
        channels=1,
        dtype="int16",
        device=device,
        callback=callback,
    ):
        input_fn()
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_path), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(samplerate)
        wav_file.writeframes(b"".join(frames))
    return out_path


def play_audio(path: str | Path) -> None:
    """Reproduce un .wav por los altavoces."""
    sd = _sounddevice()
    with wave.open(str(path), "rb") as wav_file:
        samplerate = wav_file.getframerate()
        frames = wav_file.readframes(wav_file.getnframes())
    from array import array

    samples = array("h")
    samples.frombytes(frames)
    sd.play(samples, samplerate=samplerate)
    sd.wait()
