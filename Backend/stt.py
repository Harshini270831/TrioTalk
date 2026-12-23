
import os

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"

import torch
from faster_whisper import WhisperModel

DEVICE = (
    "cuda"
    if torch.cuda.is_available()
    and os.environ.get("LINGUAVOICE_STT_DEVICE") != "cpu"
    else "cpu"
)
COMPUTE_TYPE = "float16" if DEVICE == "cuda" else "int8"

print(f"Loading Whisper Small model on {DEVICE}...")

model = WhisperModel(
    "small",
    device=DEVICE,
    compute_type=COMPUTE_TYPE,
    local_files_only=True
)

print(f"Whisper model loaded successfully on {DEVICE}!")


def transcribe_audio(audio_path, source_language):
    segments, info = model.transcribe(
        audio_path,
        language=source_language,
        task="transcribe",
        beam_size=5,
        vad_filter=True
    )

    recognized_text = " ".join(
        segment.text.strip() for segment in segments
    ).strip()

    return {
        "text": recognized_text,
        "language": info.language,
        "language_probability": info.language_probability
    }
