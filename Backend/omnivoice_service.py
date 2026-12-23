
import os
import threading

# Avoid the optional Triton kernel import issue encountered during testing.
os.environ.setdefault("USE_HUB_KERNELS", "0")

import torch
import soundfile as sf
from flask import Flask, request, jsonify

from omnivoice import OmniVoice


app = Flask(__name__)

MODEL_ID = "k2-fsa/OmniVoice"
PORT = 5004

LANGUAGE_CODES = {
    "Urdu": "ur",
    "Korean": "Korean",
    "Arabic": "arb",
    "Russian": "rus",
    "Thai": "tha",
}

print("Loading OmniVoice model...")

model = OmniVoice.from_pretrained(
    MODEL_ID,
    device_map="cuda:0",
    dtype=torch.float16,
)

print("OmniVoice model loaded successfully!")

generation_lock = threading.Lock()


@app.route("/health", methods=["GET"])
def health():
    return jsonify({
        "status": "ready",
        "engine": "OmniVoice",
        "languages": list(LANGUAGE_CODES.keys()),
    })


@app.route("/generate", methods=["POST"])
def generate():
    data = request.get_json(silent=True) or {}

    text = data.get("text", "").strip()
    language = data.get("language")
    gender = data.get("gender", "Female")
    output_path = data.get("output_path")

    if not text:
        return jsonify({"error": "Text cannot be empty."}), 400

    if language not in LANGUAGE_CODES:
        return jsonify({"error": "Unsupported OmniVoice language."}), 400

    if gender not in {"Male", "Female"}:
        return jsonify({"error": "Gender must be Male or Female."}), 400

    if not output_path:
        return jsonify({"error": "Output path is required."}), 400

    try:
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)

        print(
            f"Generating {language} speech "
            f"using OmniVoice ({gender})..."
        )

        with generation_lock:
            audio = model.generate(
                text=text,
                language=LANGUAGE_CODES[language],
                instruct=gender.lower(),
            )

        sf.write(
            output_path,
            audio[0],
            model.sampling_rate,
        )

        if not os.path.isfile(output_path):
            raise RuntimeError("Audio file was not created.")

        print(f"Audio saved: {output_path}")

        return jsonify({
            "status": "success",
            "language": language,
            "gender": gender,
            "output_path": output_path,
        })

    except Exception as error:
        print(f"OmniVoice generation error: {error}")

        return jsonify({
            "error": str(error)
        }), 500


if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=PORT,
        debug=False,
        threaded=True,
    )
