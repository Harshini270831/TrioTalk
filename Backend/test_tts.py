
import json
import urllib.request

data = {
    "text": "Hello! Welcome to LinguaVoice. This is a speech test.",
    "language": "English"
}

body = json.dumps(data).encode("utf-8")

request = urllib.request.Request(
    "http://127.0.0.1:5000/api/tts",
    data=body,
    headers={"Content-Type": "application/json"},
    method="POST"
)

with urllib.request.urlopen(request) as response:
    audio_data = response.read()

with open("tts_test.wav", "wb") as audio_file:
    audio_file.write(audio_data)

print("Speech generated successfully!")
print("Audio saved as tts_test.wav")
print("File size:", len(audio_data), "bytes")
