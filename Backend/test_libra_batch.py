import os
from libra_tts import LibraTTS

MODEL = r"C:\Users\Trishalaa\Desktop\Speechtranslatorbackend\local_models\libra_tts"
OUTPUT = r"C:\Users\Trishalaa\Desktop\Speechtranslatorbackend\libra_test_samples"

os.makedirs(OUTPUT, exist_ok=True)

tests = [
    ("ar", "Arabic", "مرحباً، سعيد بلقائك.", "aliya"),
    ("ar", "Arabic", "مرحباً، سعيد بلقائك.", "omar"),
    ("ru", "Russian", "Здравствуйте. Очень приятно познакомиться.", "aliya"),
    ("ru", "Russian", "Здравствуйте. Очень приятно познакомиться.", "omar"),
    ("ur", "Urdu", "السلام علیکم۔ آپ سے مل کر خوشی ہوئی۔", "aliya"),
    ("ur", "Urdu", "السلام علیکم۔ آپ سے مل کر خوشی ہوئی۔", "omar"),
]

print("Loading Libra-TTS on CPU...")
tts = LibraTTS(model=MODEL, backend="onnx", threads=2)
print("Model loaded. Starting batch generation...\n")

for lang, language, sentence, voice in tests:
    filename = f"{lang}_{voice}.wav"
    path = os.path.join(OUTPUT, filename)

    print(f"Generating {language} - {voice}...")
    audio = tts.synthesize(sentence, voice=voice, lang=lang)
    tts.save(path, audio)

    duration = len(audio) / tts.sample_rate
    print(f"Saved: {filename} | Duration: {duration:.2f}s\n")

print("ALL SIX SAMPLES GENERATED SUCCESSFULLY")
print("Output folder:", OUTPUT)
