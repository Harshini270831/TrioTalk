
import requests

BASE_URL = "http://127.0.0.1:5000"

# 1. Speech to Text
print("\n1. Recognizing English speech...")

with open("stt_test.wav", "rb") as audio:
    response = requests.post(
        f"{BASE_URL}/api/transcribe",
        files={"audio": ("stt_test.wav", audio, "audio/wav")},
        data={"source_language": "English"}
    )

response.raise_for_status()
recognized = response.json()["recognized_text"]

print("Recognized:", recognized)

# 2. English to Tamil Translation
print("\n2. Translating into Tamil...")

response = requests.post(
    f"{BASE_URL}/api/translate",
    json={
        "text": recognized,
        "source_language": "English",
        "target_language": "Tamil"
    }
)

response.raise_for_status()
translated = response.json()["translated_text"]

print("Translated:", translated)

# 3. Tamil Text to Speech
print("\n3. Generating Tamil speech...")

response = requests.post(
    f"{BASE_URL}/api/tts",
    json={
        "text": translated,
        "language": "Tamil"
    }
)

response.raise_for_status()

with open("pipeline_tamil_output.wav", "wb") as output:
    output.write(response.content)

print("\nSUCCESS! Complete pipeline finished.")
print("Audio saved: pipeline_tamil_output.wav")
