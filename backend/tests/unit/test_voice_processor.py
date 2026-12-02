import asyncio
from types import SimpleNamespace

import pytest

from app.modules.voice.processor import VoiceProcessor, _sniff_audio_type

M4A = b"\x00\x00\x00\x20ftypM4A \x00\x00\x00\x00"


@pytest.mark.parametrize(
    "data, mime",
    [
        (M4A, "audio/mp4"),                         # expo-av on iOS / Android
        (b"\x1a\x45\xdf\xa3\x01\x00\x00", "audio/webm"),  # browsers
        (b"RIFF\x24\x00\x00\x00WAVE", "audio/wav"),
        (b"OggS\x00\x02", "audio/ogg"),
        (b"ID3\x04\x00", "audio/mpeg"),
        (b"\xff\xfb\x90\x00", "audio/mpeg"),
        (b"unknown-bytes", "audio/webm"),           # fallback
        (b"", "audio/webm"),
    ],
)
def test_sniff_audio_type(data, mime):
    assert _sniff_audio_type(data)[0] == mime


class FakeModel:
    def __init__(self, reply=None, error=None):
        self.reply, self.error, self.calls = reply, error, []

    def generate_content(self, parts):
        self.calls.append(parts)
        if self.error:
            raise self.error
        return SimpleNamespace(text=self.reply)


def make_processor(model, configured=True):
    processor = VoiceProcessor.__new__(VoiceProcessor)  # skip real Gemini setup
    processor._configured = configured
    processor._model = model
    return processor


def test_transcribe_sends_audio_inline_with_detected_type():
    model = FakeModel(reply="  Hello there.  ")
    text = asyncio.run(make_processor(model).transcribe_audio_chunk(M4A))

    assert text == "Hello there."
    prompt, audio = model.calls[0]
    assert "transcribe" in prompt.lower()
    assert audio == {"mime_type": "audio/mp4", "data": M4A}


def test_silence_becomes_empty_transcript():
    assert asyncio.run(make_processor(FakeModel(reply="[silence]")).transcribe_audio_chunk(M4A)) == ""


def test_gemini_error_becomes_empty_transcript():
    model = FakeModel(error=RuntimeError("quota exceeded"))
    assert asyncio.run(make_processor(model).transcribe_audio_chunk(M4A)) == ""


def test_unconfigured_processor_returns_empty_without_calling_gemini():
    model = FakeModel(reply="should not be used")
    assert asyncio.run(make_processor(model, configured=False).transcribe_audio_chunk(M4A)) == ""
    assert model.calls == []
