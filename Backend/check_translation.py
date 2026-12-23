from translator import model, MODEL_NAME
from transformers import AutoTokenizer
import torch

tokenizer = AutoTokenizer.from_pretrained(
    MODEL_NAME,
    src_lang="tam_Taml"
)

text = "நன்றி"

inputs = tokenizer(text, return_tensors="pt")

print("Input token IDs:", inputs["input_ids"].tolist())
print("Decoded input:", repr(tokenizer.decode(inputs["input_ids"][0])))

target_id = tokenizer.convert_tokens_to_ids("eng_Latn")
print("English target token ID:", target_id)

with torch.no_grad():
    output = model.generate(
        **inputs,
        forced_bos_token_id=target_id,
        max_new_tokens=50,
        num_beams=5
    )

print("Generated token IDs:", output.tolist())
print("Decoded output:", repr(tokenizer.batch_decode(
    output, skip_special_tokens=True
)[0]))