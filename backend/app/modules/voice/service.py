"""
Voice service: orchestrates audio processing and storage.
"""
import uuid
import logging
from pathlib import Path
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.modules.voice.processor import VoiceProcessor

logger = logging.getLogger(__name__)
settings = get_settings()
_processor = VoiceProcessor()


class VoiceService:
    async def save_audio_file(
        self,
        interview_id: uuid.UUID,
        question_id: uuid.UUID,
        audio_bytes: bytes,
    ) -> str:
        """Save raw audio bytes to storage, return file path."""
        audio_dir = Path(settings.STORAGE_PATH) / "audio" / str(interview_id)
        audio_dir.mkdir(parents=True, exist_ok=True)
        file_path = audio_dir / f"{question_id}.webm"
        with open(str(file_path), "wb") as f:
            f.write(audio_bytes)
        return str(file_path)

    async def process_audio_chunk(
        self,
        interview_id: uuid.UUID,
        question_id: uuid.UUID,
        audio_bytes: bytes,
        db: AsyncSession,
        user_id: uuid.UUID,
    ) -> str:
        """Save + transcribe an audio chunk.

        Does not write an Answer row: the client submits the returned transcript
        through the session WebSocket's 'answer' message, the single write path.
        """
        # Save audio file
        await self.save_audio_file(interview_id, question_id, audio_bytes)

        # Transcribe
        return await _processor.transcribe_audio_chunk(audio_bytes)
