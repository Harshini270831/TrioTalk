import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from melo.api import TTS
HOST = "127.0.0.1"
PORT = 5005
ACCENT_SPEAKERS = {
    "American": "EN-US",
    "British": "EN-BR",
    "Australian": "EN-AU",
}
print("Loading MeloTTS on CPU...", flush=True)

model = TTS(language="EN", device="cpu")
speaker_ids = model.hps.data.spk2id

print("Available MeloTTS speakers:", speaker_ids, flush=True)
print("MeloTTS is ready!", flush=True)

class MeloHandler(BaseHTTPRequestHandler):

    def send_json(self, status, data):
        body = json.dumps(data).encode("utf-8")

        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()

        self.wfile.write(body)

    def do_POST(self):
        if self.path != "/generate":
            self.send_json(404, {"error": "Endpoint not found"})
            return
        try:
            length = int(self.headers.get("Content-Length", 0))
            data = json.loads(self.rfile.read(length))

            text = data.get("text", "").strip()
            accent = data.get("accent")
            output_path = data.get("output_path")

            if not text:
                self.send_json(400, {"error": "Text cannot be empty"})
                return

            if accent not in ACCENT_SPEAKERS:
                self.send_json(400, {"error": "Unsupported English accent"})
                return

            if not output_path:
                self.send_json(400, {"error": "Output path is required"})
                return

            speaker_name = ACCENT_SPEAKERS[accent]
            speaker_id = speaker_ids[speaker_name]
            print("Requested accent:", accent, flush=True)
            print("Selected speaker:", speaker_name, speaker_id, flush=True)
            output_path = os.path.abspath(output_path)
            os.makedirs(os.path.dirname(output_path), exist_ok=True)

            print(
                f"Generating {accent} English using MeloTTS...",
                flush=True
            )

            model.tts_to_file(
                text,
                speaker_id,
                output_path
            )
            if not os.path.isfile(output_path):
                raise RuntimeError("Audio file was not generated")

            self.send_json(200, {
                "success": True,
                "accent": accent,
                "output_path": output_path
            })
        except Exception as error:
            print("MeloTTS error:", str(error), flush=True)
            self.send_json(500, {"error": str(error)})


print(f"MeloTTS service listening on http://{HOST}:{PORT}", flush=True)

server = HTTPServer((HOST, PORT), MeloHandler)

server.serve_forever()










