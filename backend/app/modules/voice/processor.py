"""
Voice audio processing using Google Gemini API.
"""
import logging
import asyncio
from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


def _sniff_audio_type(data: bytes) -> tuple[str, str]:
    """Return (mime_type, file_suffix) from the container's magic bytes.
    expo-av records .m4a (MP4/AAC) on iOS/Android and .webm in browsers."""
    if data[4:8] == b"ftyp":
        return "audio/mp4", ".m4a"
    if data[:4] == b"\x1a\x45\xdf\xa3":
        return "audio/webm", ".webm"
    if data[:4] == b"RIFF":
        return "audio/wav", ".wav"
    if data[:4] == b"OggS":
        return "audio/ogg", ".ogg"
    if data[:3] == b"ID3" or data[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"):
        return "audio/mpeg", ".mp3"
    return "audio/webm", ".webm"

class VoiceProcessor:
    def __init__(self):
        self._configured = False
        if settings.GEMINI_API_KEY:
            import google.generativeai as genai
            genai.configure(api_key=settings.GEMINI_API_KEY)
            self._model = genai.GenerativeModel(settings.GEMINI_MODEL)
            self._configured = True
        else:
            logger.warning("GEMINI_API_KEY not found. Voice transcription disabled.")

    async def transcribe_audio_chunk(self, audio_bytes: bytes, sample_rate: int = 16000) -> str:
        """
        Transcribe audio bytes using Google Gemini.
        Returns transcribed text string.
        """
        if not self._configured:
            return ""

        try:
            mime_type, _ = _sniff_audio_type(audio_bytes)
            prompt = "Accurately transcribe the spoken audio in this file. Reply with ONLY the transcript, nothing else. If it is silent or you cannot hear anything, reply with '[silence]'."

            # Send the audio inline (answers are well under the 20 MB request limit).
            # The File API upload path fails for newer API key formats.
            # Gemini models are sync by default in this SDK pattern, wrap in to_thread
            response = await asyncio.to_thread(
                self._model.generate_content,
                [prompt, {"mime_type": mime_type, "data": audio_bytes}],
            )

            transcript = response.text.strip()

            logger.info(f"Transcribed {len(audio_bytes)} bytes: '{transcript[:50]}...'")
            return "" if transcript == "[silence]" else transcript

        except Exception as exc:
            logger.error(f"Gemini Speech-to-Text error: {type(exc).__name__}: {str(exc)[:300]}")
            return ""

    async def transcribe_audio_file(self, file_path: str) -> str:
        """Transcribe an audio file."""
        with open(file_path, "rb") as f:
            audio_bytes = f.read()
        return await self.transcribe_audio_chunk(audio_bytes)
