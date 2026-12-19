import os
import subprocess
import tempfile

MAX_AUDIO_BYTES = 10 * 1024 * 1024  # 10 MB cap for a single voice turn


class AudioConversionError(RuntimeError):
    """Raised when browser audio cannot be converted to 16 kHz mono WAV."""


def convert_to_16k_mono_wav(raw_bytes: bytes, filename: str = "upload.webm") -> str:
    """Converts browser audio (WebM/Opus, MP4, WAV, etc.) to a temp 16 kHz mono WAV.

    Caller is responsible for deleting the returned WAV file immediately after use.
    """
    if not raw_bytes:
        raise AudioConversionError("Empty audio payload.")
    if len(raw_bytes) > MAX_AUDIO_BYTES:
        raise AudioConversionError("Audio payload exceeds the 10 MB limit.")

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
