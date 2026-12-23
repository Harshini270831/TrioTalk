
from transformers import AutoTokenizer, VitsModel
from tts import TTS_MODELS
import gc
import torch

successful = []
failed = []

print("\n========== TESTING ALL TTS LANGUAGES ==========\n")

for language, model_name in TTS_MODELS.items():
    print(f"\nTesting {language}: {model_name}")

    try:
        tokenizer = AutoTokenizer.from_pretrained(
            model_name,
            local_files_only=False
        )

        model = VitsModel.from_pretrained(
            model_name,
            local_files_only=False
        )

        print(f"SUCCESS: {language}")
        successful.append(language)

        del tokenizer
        del model
        gc.collect()

        if torch.cuda.is_available():
            torch.cuda.empty_cache()

    except Exception as e:
        print(f"FAILED: {language}")
        print(f"Reason: {str(e)}")
        failed.append((language, str(e)))

print("\n========== FINAL RESULTS ==========")
print(f"Successful: {len(successful)}/{len(TTS_MODELS)}")
print(f"Failed: {len(failed)}/{len(TTS_MODELS)}")

print("\nSUCCESSFUL LANGUAGES:")
for language in successful:
    print(language)

print("\nFAILED LANGUAGES:")
for language, error in failed:
    print(f"{language}: {error}")

with open("tts_model_report.txt", "w", encoding="utf-8") as f:
    f.write("TTS MODEL TEST REPORT\n\n")
    f.write(f"Successful: {len(successful)}/{len(TTS_MODELS)}\n\n")

    f.write("SUCCESSFUL LANGUAGES:\n")
    f.write("\n".join(successful))

    f.write("\n\nFAILED LANGUAGES:\n")
    for language, error in failed:
        f.write(f"\n{language}: {error}\n")

print("\nReport saved as tts_model_report.txt")
