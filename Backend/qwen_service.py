
import os
import torch
import soundfile as sf
from flask import Flask, request, jsonify
from qwen_tts import Qwen3TTSModel

app = Flask(__name__)

MODEL_ID = "Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice"

# Actual Qwen3-TTS speaker presets
SPEAKERS = {
    "Italian": {
        "Female": "serena",
        "Male": "Ryan"
    },
    "Chinese": {
        "Female": "vivian",
        "Male": "Uncle_Fu"
    }
}

print("Loading Qwen3-TTS...")

model = Qwen3TTSModel.from_pretrained(
    MODEL_ID,
    device_map="cuda:0",
    dtype=torch.float32,
    attn_implementation="sdpa"
)

print("Qwen3-TTS ready!")


@app.route("/health", methods=["GET"])
def health():
    return jsonify({
        "status": "healthy",
        "engine": "Qwen3-TTS",
        "languages": list(SPEAKERS.keys())
    })


@app.route("/generate", methods=["POST"])
def generate():
    data = request.get_json(silent=True) or {}

    text = data.get("text", "")
    language = data.get("language")
    gender = data.get("gender", "Female")
    output_path = data.get("output_path")

    if not isinstance(text, str) or not text.strip():
        return jsonify({"error": "Text cannot be empty"}), 400

    if language not in SPEAKERS:
        return jsonify({"error": "Unsupported Qwen language"}), 400

    if gender not in {"Male", "Female"}:
        return jsonify({"error": "Invalid voice gender"}), 400

    if not output_path:
        return jsonify({"error": "Output path required"}), 400

    try:
        selected_speaker = SPEAKERS[language][gender]

        wavs, sr = model.generate_custom_voice(
            text=text.strip(),
            language=language,
            speaker=selected_speaker,
            max_new_tokens=256
        )

        os.makedirs(
            os.path.dirname(output_path) or ".",
            exist_ok=True
        )

        sf.write(output_path, wavs[0], sr)

        return jsonify({
            "status": "success",
            "language": language,
            "gender": gender,
            "speaker": selected_speaker
        })

    except Exception:
        app.logger.exception("Qwen speech generation failed")
        return jsonify({"error": "Qwen generation failed"}), 500


if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=5001,
        debug=False
    )
