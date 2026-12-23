
from flask import Flask, request, send_file, jsonify
from tts import generate_speech
from io import BytesIO
import tempfile
import os

app = Flask(__name__)


@app.route("/")
def home():
    return jsonify({
        "message": "TrioTalk TTS-only server is running",
        "status": "success"
    })


@app.route("/api/tts", methods=["POST"])
def text_to_speech():

    data = request.get_json(silent=True) or {}

    text = data.get("text", "")
    language = data.get("language")

    if not isinstance(text, str) or not text.strip():
        return jsonify({"error": "Text cannot be empty"}), 400

    if not isinstance(language, str) or not language.strip():
        return jsonify({"error": "Language is required"}), 400

    print("\n========== TTS API DEBUG ==========")
    print("DEBUG TEXT:", repr(text))
    print("DEBUG LANGUAGE:", repr(language))

    temp_path = None

    try:
        with tempfile.NamedTemporaryFile(
            delete=False,
            suffix=".wav"
        ) as temp:
            temp_path = temp.name

        generate_speech(text, language, temp_path)

        print("DEBUG: Speech generated successfully")

        # Read audio into memory before deleting temporary file
        with open(temp_path, "rb") as audio_file:
            audio_data = BytesIO(audio_file.read())

        audio_data.seek(0)

        return send_file(
            audio_data,
            mimetype="audio/wav",
            as_attachment=True,
            download_name="triotalk_test.wav"
        )

    except Exception:
        app.logger.exception("TTS generation failed")
        return jsonify({
            "error": "Speech generation failed"
        }), 500

    finally:
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)


if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=5001,
        debug=False
    )
