from tts import TTS_MODELS, load_tts_model

for language in TTS_MODELS:
    print(f"\nTesting {language}...")

    try:
        tokenizer, model = load_tts_model(language)
        print(f"SUCCESS: {language}")
    except Exception as e:
        print(f"FAILED: {language}: {e}")