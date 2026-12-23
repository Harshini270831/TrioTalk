
import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer

from libra_tts import LibraTTS

MODEL_DIR = (
    r"C:\Users\Trishalaa\Desktop\Speechtranslatorbackend"
    r"\local_models\libra_tts"
)

LANGUAGES = {
    "Korean": "ko",
    "Arabic": "ar",
    "Russian": "ru",
    "Urdu": "ur",
}

VOICES = {
    "Korean": {
        "Female": "sofia",
        "Male": "sam",
    },
    "Arabic": {
        "Female": "aliya",
        "Male": "omar",
    },
    "Russian": {
        "Female": "aliya",
        "Male": "omar",
    },
    "Urdu": {
        "Female": "aliya",
        "Male": "omar",
    },
}

print("Loading Libra-TTS on CPU...", flush=True)

tts = LibraTTS(
    model=MODEL_DIR,
    backend="onnx",
    threads=2
)

print("Libra is ready!", flush=True)
print("Sample rate:", tts.sample_rate, flush=True)


class LibraHandler(BaseHTTPRequestHandler):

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
                raise ValueError(f"Unsupported Libra language: {language}")

            if gender not in VOICES[language]:
                raise ValueError("Gender must be Female or Male.")

            if not output_path:
                raise ValueError("Output path is required.")

            output_path = os.path.abspath(output_path)
            os.makedirs(os.path.dirname(output_path), exist_ok=True)

            audio = tts.synthesize(
                text=text,
                voice=VOICES[language][gender],
                lang=LANGUAGES[language]
            )

            tts.save(output_path, audio)

            if not os.path.isfile(output_path):
                raise RuntimeError("Audio file was not created.")

            print(
                f"Generated {language} ({gender}): {output_path}",
                flush=True
            )

            self.send_json(200, {
                "success": True,
                "language": language,
                "sample_rate": tts.sample_rate,
                "output_path": output_path
            })

        except Exception as exc:
            print("Libra error:", str(exc), flush=True)
            self.send_json(500, {"error": str(exc)})


if __name__ == "__main__":
    print(
        "Libra service listening on http://127.0.0.1:5004",
        flush=True
    )

    HTTPServer(("127.0.0.1", 5004), LibraHandler).serve_forever()
