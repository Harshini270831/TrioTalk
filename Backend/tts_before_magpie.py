import os
import gc
import requests
import torch
import soundfile as sf

from transformers import VitsModel, AutoTokenizer


# MMS-TTS models for languages not handled by Qwen or Kokoro
TTS_MODELS = {
    "English": "facebook/mms-tts-eng",
    "Tamil": "facebook/mms-tts-tam",
    "Hindi": "facebook/mms-tts-hin",
    "Telugu": "facebook/mms-tts-tel",
    "Malayalam": "facebook/mms-tts-mal",
    "Kannada": "facebook/mms-tts-kan",
    "Bengali": "facebook/mms-tts-ben",
    "Marathi": "facebook/mms-tts-mar",
    "Urdu": "facebook/mms-tts-urd-script_arabic",
    "Gujarati": "facebook/mms-tts-guj",
    "Punjabi": "facebook/mms-tts-pan",
    "Spanish": "facebook/mms-tts-spa",
    "French": "facebook/mms-tts-fra",
    "German": "facebook/mms-tts-deu",
    "Portuguese": "facebook/mms-tts-por",
    "Korean": "facebook/mms-tts-kor",
    "Arabic": "facebook/mms-tts-ara",
    "Russian": "facebook/mms-tts-rus",
    "Thai": "facebook/mms-tts-tha",
    "Vietnamese": "facebook/mms-tts-vie"
}


# Qwen3-TTS languages
QWEN_LANGUAGES = {
    "Italian",
    "Chinese"
}

QWEN_SERVICE_URL = "http://127.0.0.1:5001/generate"


# Kokoro languages
KOKORO_LANGUAGES = {
    "Japanese"
}

KOKORO_SERVICE_URL = "http://127.0.0.1:5002/generate"


DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
LOCAL_FILES_ONLY = True

current_language = None
current_tokenizer = None
current_model = None


def generate_qwen_speech(text, language, output_path, gender):
    print(
        f"Generating {language} speech using Qwen3-TTS "
        f"with {gender} voice..."
    )

    response = requests.post(
        QWEN_SERVICE_URL,
        json={
            "text": text.strip(),
            "language": language,
            "gender": gender,
            "output_path": os.path.abspath(output_path)
        },
        timeout=600
    )

    if not response.ok:
        raise RuntimeError(
            f"Qwen service failed: "
            f"{response.status_code} - {response.text}"
        )

    if not os.path.exists(output_path):
        raise RuntimeError(
            "Qwen service did not create the audio file."
        )

    print(f"{language} Qwen speech saved: {output_path}")

    return output_path


def generate_kokoro_speech(text, language, output_path, gender):
    print(
        f"Generating {language} speech using Kokoro "
        f"with {gender} voice..."
    )

    response = requests.post(
        KOKORO_SERVICE_URL,
        json={
            "text": text.strip(),
            "gender": gender,
            "output_path": os.path.abspath(output_path)
        },
        timeout=600
    )

    if not response.ok:
        raise RuntimeError(
            f"Kokoro service failed: "
            f"{response.status_code} - {response.text}"
        )

    if not os.path.exists(output_path):
        raise RuntimeError(
            "Kokoro service did not create the audio file."
        )

    print(f"{language} Kokoro speech saved: {output_path}")

    return output_path


def load_tts_model(language):
    global current_language
    global current_tokenizer
    global current_model

    if language not in TTS_MODELS:
        raise ValueError(
            f"Unsupported MMS TTS language: {language}"
        )

    if current_language == language:
        return current_tokenizer, current_model

    current_tokenizer = None
    current_model = None
    current_language = None

    gc.collect()

    if DEVICE == "cuda":
        torch.cuda.empty_cache()

    model_name = TTS_MODELS[language]

    print(f"Loading {language} TTS model on {DEVICE}...")

    tokenizer = AutoTokenizer.from_pretrained(
        model_name,
        local_files_only=LOCAL_FILES_ONLY
    )

    model = VitsModel.from_pretrained(
        model_name,
        local_files_only=LOCAL_FILES_ONLY
    )

    model.to(DEVICE)
    model.eval()

    current_language = language
    current_tokenizer = tokenizer
    current_model = model

    print(f"{language} TTS model ready on {DEVICE}!")

    return tokenizer, model


def generate_speech(text, language, output_path, gender="Female"):
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Text cannot be empty.")

    if gender not in {"Male", "Female"}:
        raise ValueError("Voice gender must be Male or Female.")

    # Italian and Chinese: Qwen3-TTS
    if language in QWEN_LANGUAGES:
        return generate_qwen_speech(
            text,
            language,
            output_path,
            gender
        )

    # Japanese: Kokoro
    if language in KOKORO_LANGUAGES:
        return generate_kokoro_speech(
            text,
            language,
            output_path,
            gender
        )

    # Remaining languages: MMS-TTS
    # MMS models currently have no male/female voice selection.
    if gender == "Male":
        raise ValueError(
            f"Male voice selection is not yet supported for "
            f"{language}. This language currently uses a fixed "
            f"MMS-TTS voice."
        )

    tokenizer, model = load_tts_model(language)

    inputs = tokenizer(
        text.strip(),
        return_tensors="pt"
    )

    inputs = {
        key: value.to(DEVICE)
        for key, value in inputs.items()
    }

    with torch.inference_mode():
        output = model(**inputs).waveform

    audio = output.squeeze().detach().cpu().numpy()

    os.makedirs(
        os.path.dirname(output_path) or ".",
        exist_ok=True
    )

    sf.write(
        output_path,
        audio,
        model.config.sampling_rate
    )

    print(f"Speech saved: {output_path}")

    return output_path
