
import json
import urllib.request

data = {
    "text": "வணக்கம், நீங்கள் எப்படி இருக்கிறீர்கள்?",
    "source_language": "Tamil",
    "target_language": "English"
}

body = json.dumps(data, ensure_ascii=False).encode("utf-8") 

request = urllib.request.Request(
    "http://127.0.0.1:5000/api/translate",
    data=body,
    headers={"Content-Type": "application/json; charset=utf-8"},
    method="POST"
)

with urllib.request.urlopen(request) as response:
    result = json.loads(response.read().decode("utf-8"))
    print("Translation:", result["translated_text"])
