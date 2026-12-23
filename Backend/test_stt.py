import requests

url = "http://127.0.0.1:5000/api/transcribe"

with open("stt_test.wav", "rb") as audio_file:
    response = requests.post(
        url,
        files={"audio": ("stt_test.wav", audio_file, "audio/wav")},
        data={"source_language": "English"}
    )

print("HTTP Status:", response.status_code)
print("Response:", response.text)
