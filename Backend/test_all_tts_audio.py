
import os
from tts import TTS_MODELS, generate_speech

# Short sample sentences for actual speech-generation testing.
TEST_TEXTS = {
    "English": "Hello, how are you today?",
    "Tamil": "வணக்கம், நீங்கள் எப்படி இருக்கிறீர்கள்?",
    "Hindi": "नमस्ते, आप कैसे हैं?",
    "Telugu": "నమస్కారం, మీరు ఎలా ఉన్నారు?",
    "Malayalam": "നമസ്കാരം, സുഖമാണോ?",
    "Kannada": "ನಮಸ್ಕಾರ, ನೀವು ಹೇಗಿದ್ದೀರಿ?",
    "Bengali": "নমস্কার, আপনি কেমন আছেন?",
    "Marathi": "नमस्कार, तुम्ही कसे आहात?",
    "Urdu": "السلام علیکم، آپ کیسے ہیں؟",
    "Gujarati": "નમસ્તે, તમે કેમ છો?",
    "Punjabi": "ਸਤ ਸ੍ਰੀ ਅਕਾਲ, ਤੁਸੀਂ ਕਿਵੇਂ ਹੋ?",
    "Spanish": "Hola, ¿cómo estás?",
    "French": "Bonjour, comment allez-vous?",
    "German": "Hallo, wie geht es Ihnen?",
    "Portuguese": "Olá, como está?",
    "Korean": "안녕하세요, 어떻게 지내세요?",
    "Arabic": "مرحبا، كيف حالك؟",
    "Russian": "Здравствуйте, как дела?",
    "Thai": "สวัสดี คุณสบายดีไหม?",
    "Vietnamese": "Xin chào, bạn khỏe không?"
}

os.makedirs("tts_test_audio", exist_ok=True)

successful = []
failed = []

print("\n========== TESTING ACTUAL TTS AUDIO ==========\n")

for language, text in TEST_TEXTS.items():
    print(f"\nTesting {language}...")

    try:
        output_path = os.path.join(
            "tts_test_audio",
            f"{language.lower()}_test.wav"
        )

        generate_speech(text, language, output_path)

        if os.path.exists(output_path) and os.path.getsize(output_path) > 1000:
            print(f"SUCCESS: {language}")
            successful.append(language)
        else:
            raise RuntimeError("Audio file was not generated correctly.")

    except Exception as e:
        print(f"FAILED: {language}: {e}")
        failed.append(language)

print("\n========== FINAL AUDIO RESULTS ==========")
print(f"Successful: {len(successful)}/{len(TEST_TEXTS)}")
print(f"Failed: {len(failed)}/{len(TEST_TEXTS)}")

print("\nSuccessful languages:", successful)
print("\nFailed languages:", failed)

print("\nAudio files saved in: tts_test_audio")
