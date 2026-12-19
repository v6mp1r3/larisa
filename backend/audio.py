import io
import os
import subprocess
import tempfile
import wave

MAX_AUDIO_BYTES = 10 * 1024 * 1024  # 10 MB cap for a single voice turn


class AudioConversionError(RuntimeError):
    """Raised when browser audio cannot be converted to 16 kHz mono WAV."""


def _is_valid_16k_mono_wav(raw_bytes: bytes) -> bool:
    try:
        with wave.open(io.BytesIO(raw_bytes), "rb") as wf:
            return (
                wf.getnchannels() == 1
                and wf.getsampwidth() == 2
                and wf.getframerate() == 16000
                and wf.getcomptype() == "NONE"
            )
    except Exception:
        return False


def convert_to_16k_mono_wav(raw_bytes: bytes, filename: str = "upload.webm") -> str:
    """Converts browser audio (WebM/Opus, MP4, WAV, etc.) to a temp 16 kHz mono WAV.

    Caller is responsible for deleting the returned WAV file immediately after use.
    """
    if not raw_bytes:
        raise AudioConversionError("Empty audio payload.")
    if len(raw_bytes) > MAX_AUDIO_BYTES:
        raise AudioConversionError("Audio payload exceeds the 10 MB limit.")

    # Fast-path: if the uploaded file is already 16 kHz mono 16-bit PCM WAV, no ffmpeg needed.
    if _is_valid_16k_mono_wav(raw_bytes):
        out_fd, out_path = tempfile.mkstemp(prefix="bank_16k_", suffix=".wav")
        try:
            with os.fdopen(out_fd, "wb") as f:
                f.write(raw_bytes)
            return out_path
        except Exception:
            safe_unlink(out_path)
            raise

    _, ext = os.path.splitext(filename or "")
    safe_ext = ext if ext and len(ext) <= 8 else ".webm"

    in_fd, in_path = tempfile.mkstemp(prefix="bank_in_", suffix=safe_ext)
    out_fd, out_path = tempfile.mkstemp(prefix="bank_16k_", suffix=".wav")
    os.close(out_fd)

    try:
        with os.fdopen(in_fd, "wb") as f:
            f.write(raw_bytes)

        cmd = [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            in_path,
            "-ar",
            "16000",
            "-ac",
            "1",
            "-c:a",
            "pcm_s16le",
            out_path,
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        if result.returncode != 0:
            raise AudioConversionError(f"ffmpeg failed: {result.stderr.strip()}")
        return out_path
    except FileNotFoundError as exc:
        safe_unlink(out_path)
        raise AudioConversionError(
            "ffmpeg is not installed on PATH; install ffmpeg to transcribe WebM/MP4 voice recordings."
        ) from exc
    except subprocess.TimeoutExpired as exc:
        safe_unlink(out_path)
        raise AudioConversionError("Audio conversion timed out.") from exc
    except Exception:
        safe_unlink(out_path)
        raise
    finally:
        safe_unlink(in_path)


def safe_unlink(path: str | None) -> None:
    if path and os.path.exists(path):
        try:
            os.unlink(path)
        except OSError:
            pass
