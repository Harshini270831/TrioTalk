from melo.api import TTS
import time

text = "Hello! Welcome to LinguaVoice. This is a test of English speech generation."

model = TTS(language="EN", device="cpu")

speaker_id = model.hps.data.spk2id["EN-US"]

for i in range(2):
    start = time.time()

    model.tts_to_file(
        text,
        speaker_id,
        f"american_repeat_{i + 1}.wav"
    )

    print(f"American run {i + 1}: {time.time() - start:.2f} seconds")