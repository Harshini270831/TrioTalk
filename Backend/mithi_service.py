
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

MODEL_DIR = (
    r"C:\Users\Trishalaa\.cache\huggingface\hub\models--Oomni--mithi-v2-flash"
    r"\snapshots\1fc0dd68496a2483508ec764d310146c41ff90be"
)

sys.path.insert(0, MODEL_DIR)

from run import Mithi

LANGUAGES = {
    "English": "en",
    "Hindi": "hi",
    "Bengali": "bn",
    "Gujarati": "gu",
    "Kannada": "kn",
    "Malayalam": "ml",
    "Marathi": "mr",
    "Punjabi": "pa",
    "Tamil": "ta",
    "Telugu": "te",
}

VOICES = {
    "Female": "charvi",
    "Male": "anirban",
}

print("Loading Mithi on CPU...", flush=True)
model = Mithi(model_dir=MODEL_DIR, device="cpu")
print("Mithi is ready!", flush=True)


class MithiHandler(BaseHTTPRequestHandler):

    def send_json(self, status, data):
        payload = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_POST(self):
        if self.path != "/generate":
            self.send_json(404, {"error": "Unknown endpoint"})
            return

        try:
            length = int(self.headers.get("Content-Length", 0))

            if length <= 0 or length > 5_000_000:
                raise ValueError("Invalid request size.")

            data = json.loads(self.rfile.read(length))

            text = data.get("text", "").strip()
            language = data.get("language")
            gender = data.get("gender", "Female")
            output_path = data.get("output_path")

            if not text:
                raise ValueError("Text cannot be empty.")

            if language not in LANGUAGES:
                raise ValueError(f"Unsupported Mithi language: {language}")

            if gender not in VOICES:
                raise ValueError("Gender must be Female or Male.")

            if not output_path:
                raise ValueError("Output path is required.")

            output_path = os.path.abspath(output_path)
            os.makedirs(os.path.dirname(output_path), exist_ok=True)

            audio = model.synthesize(
                text,
                lang=LANGUAGES[language],
                voice=VOICES[gender]
            )

            model.save(audio, output_path)

            if not os.path.isfile(output_path):
                raise RuntimeError("Audio file was not created.")

            print(
                f"Generated {language} ({gender}): {output_path}",
                flush=True
            )

            self.send_json(200, {
                "success": True,
                "language": language,
                "sample_rate": 24000,
                "output_path": output_path
            })

        except Exception as exc:
            print("Mithi error:", str(exc), flush=True)
            self.send_json(500, {"error": str(exc)})


if __name__ == "__main__":
    print(
        "Mithi service listening on http://127.0.0.1:5003",
        flush=True
    )
    HTTPServer(("127.0.0.1", 5003), MithiHandler).serve_forever()
