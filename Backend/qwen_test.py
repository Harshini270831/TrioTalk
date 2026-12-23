
import torch
import soundfile as sf
from qwen_tts import Qwen3TTSModel

print("Loading Qwen3-TTS...")

model = Qwen3TTSModel.from_pretrained(
    "Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice",
    device_map="cuda:0",
    dtype=torch.float32,
    attn_implementation="sdpa",
)

print("Generating Chinese speech...")

wavs, sr = model.generate_custom_voice(
    text="你好，今天过得怎么样？很高兴认识你。",
    language="Chinese",
    speaker="vivian",
    max_new_tokens=256,
)

sf.write("chinese_test.wav", wavs[0], sr)

print("Chinese audio generated successfully!")

