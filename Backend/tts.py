
import os
import re
import requests
import tempfile
import wave
from functools import lru_cache
from itertools import count
from pathlib import Path

from magpie_tts import generate_magpie_speech


# Mithi: Indian languages and Indian English
MITHI_LANGUAGES = {
    "English",
    "Hindi",
    "Tamil",
    "Telugu",
    "Malayalam",
    "Kannada",
    "Bengali",
    "Marathi",
    "Gujarati",
    "Punjabi",
}

MITHI_SERVICE_URL = "http://127.0.0.1:5003/generate"


# MeloTTS: Regional English accents
MELO_ACCENTS = {
    "American": "EN-US",
    "British": "EN-BR",
    "Australian": "EN-AU",
}

MELO_SERVICE_URL = "http://127.0.0.1:5005/generate"

PIPER_MODEL_DIR = Path(__file__).resolve().parent / "models" / "piper"
PIPER_MALE_MODELS = {
    "American": "en_US-hfc_male-medium",
    "British": "en_GB-northern_english_male-medium",
    "Australian": "en_AU-librivox-medium",
}
PIPER_MALE_SPEAKER_IDS = {"Australian": 5}

ORPHEUS_SERVICE_URL = "http://127.0.0.1:5006/generate"
ORPHEUS_CHUNK_MAX_WORDS = 16
ORPHEUS_REQUEST_TIMEOUT_SECONDS = 125


# Magpie: European and Vietnamese languages
MAGPIE_LANGUAGES = {
    "French",
    "German",
    "Portuguese",
    "Spanish",
    "Vietnamese",
}


# Qwen3-TTS
QWEN_LANGUAGES = {
    "Italian",
    "Chinese",
}

QWEN_SERVICE_URL = "http://127.0.0.1:5001/generate"


# Kokoro
KOKORO_LANGUAGES = {
    "Japanese",
}

KOKORO_SERVICE_URL = "http://127.0.0.1:5002/generate"


# OmniVoice
OMNIVOICE_LANGUAGES = {
    "Urdu",
    "Korean",
    "Arabic",
    "Russian",
    "Thai",
}

OMNIVOICE_SERVICE_URL = "http://127.0.0.1:5004/generate"


# All supported TTS languages
SUPPORTED_LANGUAGES = (
    MITHI_LANGUAGES
    | MAGPIE_LANGUAGES
    | QWEN_LANGUAGES
    | KOKORO_LANGUAGES
    | OMNIVOICE_LANGUAGES
)


def generate_mithi_speech(text, language, output_path, gender):
    print(f"Generating {language} speech using Mithi with {gender} voice...")

    response = requests.post(
        MITHI_SERVICE_URL,
        json={
            "text": text.strip(),
            "language": language,
            "gender": gender,
            "output_path": os.path.abspath(output_path),
        },
        timeout=600,
    )

    if not response.ok:
        raise RuntimeError(
            f"Mithi service failed: {response.status_code} - {response.text}"
        )

    if not os.path.isfile(output_path):
        raise RuntimeError("Mithi service did not create the audio file.")

    print(f"{language} Mithi speech saved: {output_path}")
    return output_path


def generate_melo_speech(text, accent, output_path):
    print(f"Generating {accent} English using MeloTTS...")

    response = requests.post(
        MELO_SERVICE_URL,
        json={
            "text": text.strip(),
            "accent": accent,
            "output_path": os.path.abspath(output_path),
        },
        timeout=600,
    )

    if not response.ok:
        raise RuntimeError(
            f"MeloTTS service failed: {response.status_code} - {response.text}"
        )

    if not os.path.isfile(output_path):
        raise RuntimeError("MeloTTS service did not create the audio file.")

    print(f"{accent} English speech saved: {output_path}")
    return output_path


@lru_cache(maxsize=len(PIPER_MALE_MODELS))
def _load_piper_voice(accent):
    if accent not in PIPER_MALE_MODELS:
        raise ValueError(f"No Piper male voice is configured for {accent}.")

    model_path = PIPER_MODEL_DIR / f"{PIPER_MALE_MODELS[accent]}.onnx"
    config_path = model_path.with_suffix(model_path.suffix + ".json")
    if not model_path.is_file() or not config_path.is_file():
        raise FileNotFoundError(
            f"Piper model and config are required for {accent}: "
            f"{model_path} and {config_path}"
        )

    try:
        from piper import PiperVoice

        return PiperVoice.load(str(model_path))
    except Exception as error:
        raise RuntimeError(
            f"Unable to load the Piper male voice for {accent}."
        ) from error


def generate_piper_male_speech(text, accent, output_path):
    print(f"Generating {accent} English male speech using Piper...")

    voice = _load_piper_voice(accent)
    with wave.open(os.fspath(output_path), "wb") as wav_file:
        if accent in PIPER_MALE_SPEAKER_IDS:
            from piper import SynthesisConfig

            voice.synthesize_wav(
                text.strip(),
                wav_file,
                SynthesisConfig(speaker_id=PIPER_MALE_SPEAKER_IDS[accent]),
            )
        else:
            voice.synthesize_wav(text.strip(), wav_file)

    if not os.path.isfile(output_path) or os.path.getsize(output_path) == 0:
        raise RuntimeError(f"Piper did not generate audio for {accent} English.")

    print(f"{accent} English male speech saved: {output_path}")
    return output_path


def _split_orpheus_text(text, max_words=ORPHEUS_CHUNK_MAX_WORDS):
    chunks = []
    current_words = []

    def append_current():
        if current_words:
            chunks.append(" ".join(current_words))
            current_words.clear()

    def append_balanced_word_groups(words):
        group_count = (len(words) + max_words - 1) // max_words
        group_size, extra_words = divmod(len(words), group_count)
        start = 0
        for group_index in range(group_count):
            size = group_size + (group_index < extra_words)
            chunks.append(" ".join(words[start : start + size]))
            start += size

    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    for sentence in sentences:
        words = sentence.split()
        if len(words) > max_words:
            append_current()
            append_balanced_word_groups(words)
            continue

        if current_words and len(current_words) + len(words) > max_words:
            append_current()
        current_words.extend(words)

    append_current()
    return chunks


def _request_orpheus_chunk(
    text,
    output_dir,
    accent,
    chunk_index,
    chunk_count,
    attempt_counter,
    split_path="",
):
    output_path = Path(output_dir) / f"chunk_{next(attempt_counter)}.wav"
    chunk_label = f"chunk {chunk_index}/{chunk_count}"
    if split_path:
        chunk_label += f" (subchunk {split_path})"

    output_limit_error = None
    response = None
    for seed in (None, 1, 3):
        payload = {
            "text": text,
            "accent": accent,
            "gender": "Male",
            "output_path": str(output_path.resolve()),
        }
        if seed is not None:
            payload["seed"] = seed

        try:
            response = requests.post(
                ORPHEUS_SERVICE_URL,
                json=payload,
                timeout=ORPHEUS_REQUEST_TIMEOUT_SECONDS,
            )
        except requests.Timeout as error:
            raise RuntimeError(
                f"Orpheus timed out after "
                f"{ORPHEUS_REQUEST_TIMEOUT_SECONDS} seconds for "
                f"{chunk_label}; text={text!r}"
            ) from error
        except requests.RequestException as error:
            raise RuntimeError(
                f"Orpheus failed for {chunk_label}: {error}; text={text!r}"
            ) from error

        if response.ok:
            break

        try:
            error_message = response.json().get("error", response.text)
        except ValueError:
            error_message = response.text

        if "output limit" not in str(error_message).casefold():
            raise RuntimeError(
                f"Orpheus failed for {chunk_label}: {error_message}; "
                f"text={text!r}"
            )
        output_limit_error = error_message

    if not response.ok:
        words = text.split()
        if len(words) > 3:
            middle = (len(words) + 1) // 2
            left_text = " ".join(words[:middle])
            right_text = " ".join(words[middle:])
            left_path = f"{split_path}.1" if split_path else "1"
            right_path = f"{split_path}.2" if split_path else "2"
            return _request_orpheus_chunk(
                left_text,
                output_dir,
                accent,
                chunk_index,
                chunk_count,
                attempt_counter,
                left_path,
            ) + _request_orpheus_chunk(
                right_text,
                output_dir,
                accent,
                chunk_index,
                chunk_count,
                attempt_counter,
                right_path,
            )

        raise RuntimeError(
            f"Orpheus failed for {chunk_label}: {output_limit_error}; "
            f"text={text!r}"
        )

    if not output_path.is_file() or output_path.stat().st_size == 0:
        raise RuntimeError(
            f"Orpheus created no audio for {chunk_label}; text={text!r}"
        )

    try:
        with wave.open(os.fspath(output_path), "rb") as chunk_wav:
            if (
                chunk_wav.getnframes() == 0
                or chunk_wav.getframerate() != 24000
                or chunk_wav.getnchannels() != 1
                or chunk_wav.getcomptype() != "NONE"
            ):
                raise RuntimeError(
                    f"Orpheus returned invalid WAV properties for "
                    f"{chunk_label}; text={text!r}"
                )
    except (EOFError, OSError, wave.Error) as error:
        raise RuntimeError(
            f"Orpheus returned an invalid WAV for {chunk_label}: {error}; "
            f"text={text!r}"
        ) from error

    return [output_path]


def _combine_orpheus_wavs(input_paths, output_path):
    if not input_paths:
        raise RuntimeError("Orpheus produced no audio chunks to combine.")

    with wave.open(os.fspath(input_paths[0]), "rb") as first_wav:
        channels = first_wav.getnchannels()
        sample_width = first_wav.getsampwidth()
        sample_rate = first_wav.getframerate()
        compression_type = first_wav.getcomptype()
        compression_name = first_wav.getcompname()

    with wave.open(os.fspath(output_path), "wb") as combined_wav:
        combined_wav.setparams(
            (
                channels,
                sample_width,
                sample_rate,
                0,
                compression_type,
                compression_name,
            )
        )

        for input_path in input_paths:
            with wave.open(os.fspath(input_path), "rb") as chunk_wav:
                chunk_format = (
                    chunk_wav.getnchannels(),
                    chunk_wav.getsampwidth(),
                    chunk_wav.getframerate(),
                    chunk_wav.getcomptype(),
                )
                expected_format = (
                    channels,
                    sample_width,
                    sample_rate,
                    compression_type,
                )
                if chunk_format != expected_format:
                    raise RuntimeError(
                        f"Orpheus audio format mismatch in {input_path}."
                    )

                while True:
                    frames = chunk_wav.readframes(8192)
                    if not frames:
                        break
                    combined_wav.writeframes(frames)


def generate_orpheus_speech(text, accent, output_path):
    print(f"Generating {accent} English male speech using Orpheus...")

    chunks = _split_orpheus_text(text)
    if not chunks:
        raise ValueError("Text cannot be empty.")
    print(f"Generating Australian male speech in {len(chunks)} chunk(s)...")

    final_path = Path(output_path).resolve()
    final_path.parent.mkdir(parents=True, exist_ok=True)
    attempt_counter = count()

    with tempfile.TemporaryDirectory(
        prefix="linguavoice_orpheus_",
        dir=final_path.parent,
    ) as temp_dir:
        audio_paths = []
        for index, chunk in enumerate(chunks, start=1):
            print(
                f"Generating Australian male chunk {index}/{len(chunks)}...",
                flush=True,
            )
            audio_paths.extend(
                _request_orpheus_chunk(
                    chunk,
                    temp_dir,
                    accent,
                    index,
                    len(chunks),
                    attempt_counter,
                )
            )

        combined_path = Path(temp_dir) / "combined.wav"
        _combine_orpheus_wavs(audio_paths, combined_path)
        os.replace(combined_path, final_path)

    if not final_path.is_file() or final_path.stat().st_size == 0:
        raise RuntimeError("Orpheus did not create the final audio file.")

    print(f"{accent} English male speech saved: {final_path}")
    return os.fspath(final_path)


def generate_qwen_speech(text, language, output_path, gender):
    print(f"Generating {language} speech using Qwen3-TTS with {gender} voice...")

    response = requests.post(
        QWEN_SERVICE_URL,
        json={
            "text": text.strip(),
            "language": language,
            "gender": gender,
            "output_path": os.path.abspath(output_path),
        },
        timeout=600,
    )

    if not response.ok:
        raise RuntimeError(
            f"Qwen service failed: {response.status_code} - {response.text}"
        )

    if not os.path.isfile(output_path):
        raise RuntimeError("Qwen service did not create the audio file.")

    print(f"{language} Qwen speech saved: {output_path}")
    return output_path


def generate_kokoro_speech(text, language, output_path, gender):
    print(f"Generating {language} speech using Kokoro with {gender} voice...")

    response = requests.post(
        KOKORO_SERVICE_URL,
        json={
            "text": text.strip(),
            "gender": gender,
            "output_path": os.path.abspath(output_path),
        },
        timeout=600,
    )

    if not response.ok:
        raise RuntimeError(
            f"Kokoro service failed: {response.status_code} - {response.text}"
        )

    if not os.path.isfile(output_path):
        raise RuntimeError("Kokoro service did not create the audio file.")

    print(f"{language} Kokoro speech saved: {output_path}")
    return output_path


def generate_omnivoice_speech(text, language, output_path, gender):
    print(f"Generating {language} speech using OmniVoice with {gender} voice...")

    response = requests.post(
        OMNIVOICE_SERVICE_URL,
        json={
            "text": text.strip(),
            "language": language,
            "gender": gender,
            "output_path": os.path.abspath(output_path),
        },
        timeout=600,
    )

    if not response.ok:
        raise RuntimeError(
            f"OmniVoice service failed: {response.status_code} - {response.text}"
        )

    if not os.path.isfile(output_path):
        raise RuntimeError("OmniVoice service did not create the audio file.")

    print(f"{language} OmniVoice speech saved: {output_path}")
    return output_path


def generate_speech(
    text,
    language,
    output_path,
    gender="Female",
    accent="Indian",
):
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Text cannot be empty.")

    if gender not in {"Male", "Female"}:
        raise ValueError("Voice gender must be Male or Female.")

    if language not in SUPPORTED_LANGUAGES:
        raise ValueError(
            f"Unsupported TTS language: {language}. "
            f"Supported languages: {', '.join(sorted(SUPPORTED_LANGUAGES))}"
        )

    if language == "English" and accent not in (
        {"Indian"} | set(MELO_ACCENTS)
    ):
        raise ValueError(
            "Unsupported English accent. Choose Indian, American, British or Australian."
        )

    os.makedirs(
        os.path.dirname(os.path.abspath(output_path)),
        exist_ok=True,
    )

    # English accent routing
    if language == "English":
        if accent == "Indian":
            return generate_mithi_speech(
                text, language, output_path, gender
            )

        if gender == "Male":
            if accent in PIPER_MALE_MODELS:
                return generate_piper_male_speech(
                    text, accent, output_path
                )

            raise RuntimeError(
                f"No offline male voice is configured for {accent} English."
            )

        return generate_melo_speech(
            text, accent, output_path
        )

    # Other languages retain their existing engines
    if language in MITHI_LANGUAGES:
        return generate_mithi_speech(
            text, language, output_path, gender
        )

    if language in MAGPIE_LANGUAGES:
        return generate_magpie_speech(
            text, language, output_path, gender
        )

    if language in QWEN_LANGUAGES:
        return generate_qwen_speech(
            text, language, output_path, gender
        )

    if language in KOKORO_LANGUAGES:
        return generate_kokoro_speech(
            text, language, output_path, gender
        )

    if language in OMNIVOICE_LANGUAGES:
        return generate_omnivoice_speech(
            text, language, output_path, gender
        )

    raise RuntimeError(f"No TTS engine configured for {language}.")
