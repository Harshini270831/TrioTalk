import os
import subprocess

NEMO_SPEECH = os.path.expandvars(
    r"%LOCALAPPDATA%\Programs\NeMoSpeech\bin\nemo-speech.exe"
)

MODEL_DIR = os.path.expandvars(
    r"%LOCALAPPDATA%\NeMoSpeech\models\nvidia\magpie_tts_multilingual_357m\19806879b16d3f2ccf28fb112b1bcd16a3c7923e"
)

CODEC_DIR = os.path.expandvars(
    r"%LOCALAPPDATA%\NeMoSpeech\models\nvidia\nemo-nano-codec-22khz-1.89kbps-21.5fps\fc00890b604aa2de298d2641ffc6c5f6caf8c4d7"
)

LANGUAGES = {
    "French": ("fr-FR", 1, 4),
    "German": ("de-DE", 1, 4),
    "Portuguese": ("pt-BR", 1, 4),
    "Spanish": ("es-ES", 1, 4),
    "Vietnamese": ("vi-VN", 2, 4),
}


def generate_magpie_speech(text, language, output_path, gender):
    if language not in LANGUAGES:
        raise ValueError(f"Magpie does not support {language}")

    if gender not in {"Male", "Female"}:
        raise ValueError("Voice gender must be Male or Female")

    language_code, male_speaker, female_speaker = LANGUAGES[language]
    speaker = male_speaker if gender == "Male" else female_speaker

    model_path = os.path.join(
        MODEL_DIR, "magpie_tts_multilingual_357m.v2607.f16.gguf"
    )
    codec_path = os.path.join(
        CODEC_DIR, "nemo_nano_codec_22khz_1.89kbps_21.5fps.decoder.f16.gguf"
    )
    tokenizer_path = os.path.join(MODEL_DIR, "tokenizer")

    for path in (NEMO_SPEECH, model_path, codec_path, tokenizer_path):
        if not os.path.exists(path):
            raise FileNotFoundError(f"Magpie resource not found: {path}")

    output_path = os.path.abspath(output_path)
    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    command = [
        NEMO_SPEECH, "synthesize", text.strip(),
        "--magpie-model", model_path,
        "--codec-model", codec_path,
        "--tokenizer-dir", tokenizer_path,
        "--language", language_code,
        "--speaker", str(speaker),
        "--device", "cpu",
        "--output", output_path,
        "--force",
    ]

    result = subprocess.run(
        command, capture_output=True, text=True,
        timeout=600, check=False,
    )

    if result.returncode != 0:
        raise RuntimeError(
            f"Magpie synthesis failed:\n{result.stdout}\n{result.stderr}"
        )

    if not os.path.isfile(output_path):
        raise RuntimeError("Magpie did not create the audio file.")

    print(f"{language} Magpie speech saved: {output_path}")
    return output_path