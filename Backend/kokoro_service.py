
import os
import numpy as np
import soundfile as sf
from flask import Flask, request, jsonify
from kokoro import KPipeline

app = Flask(__name__)

print("Loading Kokoro Japanese TTS...")

pipeline = KPipeline(lang_code="j")

print("Kokoro Japanese TTS ready!")

# Japanese voice presets
JAPANESE_VOICES = {
    "Female": "jf_alpha",
    "Male": "jm_kumo"
}


@app.route("/health", methods=["GET"])
def health():
    return jsonify({
        "status": "healthy",
        "engine": "Kokoro",
        "language": "Japanese"
    })


@app.route("/generate", methods=["POST"])
def generate():
    data = request.get_json(silent=True) or {}

    text = data.get("text", "")
    output_path = data.get("output_path")
    gender = data.get("gender", "Female")

    if not isinstance(text, str) or not text.strip():
        return jsonify({"error": "Text cannot be empty"}), 400

    if not output_path:
        return jsonify({"error": "Output path required"}), 400

    if gender not in JAPANESE_VOICES:
        return jsonify({"error": "Invalid voice gender"}), 400

    try:
        selected_voice = JAPANESE_VOICES[gender]

        chunks = pipeline(
            text.strip(),
            voice=selected_voice
        )

        audio_parts = [
            chunk.audio.numpy()
            for chunk in chunks
            if chunk.audio is not None
        ]

        if not audio_parts:
            raise RuntimeError("No audio was generated.")

        audio = np.concatenate(audio_parts)

        os.makedirs(
            os.path.dirname(output_path) or ".",
            exist_ok=True
        )

        sf.write(output_path, audio, 24000)

        return jsonify({
            "status": "success",
            "gender": gender,
            "voice": selected_voice
        })

    except Exception:
        app.logger.exception("Kokoro generation failed")
        return jsonify({"error": "Kokoro generation failed"}), 500


if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=5002,
        debug=False
    )
