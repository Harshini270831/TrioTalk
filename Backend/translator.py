
import os
import re
import threading
import hashlib

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"

import torch
from transformers import AutoTokenizer, AutoModelForSeq2SeqLM
from config import LANGUAGES

MODEL_NAME = "facebook/nllb-200-distilled-600M"
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
LOCAL_FILES_ONLY = True
DOCUMENT_BATCH_SIZE = 4
MAX_INPUT_TOKENS = 448
_translation_lock = threading.RLock()

print(f"Loading translation model on {DEVICE}...")

tokenizer = AutoTokenizer.from_pretrained(
    MODEL_NAME,
    local_files_only=LOCAL_FILES_ONLY
)

model = AutoModelForSeq2SeqLM.from_pretrained(
    MODEL_NAME,
    local_files_only=LOCAL_FILES_ONLY,
    dtype=torch.float16 if DEVICE == "cuda" else torch.float32
)

model.to(DEVICE)
model.eval()

print(f"Translation model loaded successfully on {DEVICE}!")


def translate_text(text, source_language, target_language):
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Please enter text to translate.")

    return translate_texts(
        [text],
        source_language,
        target_language,
        batch_size=1
    )[0]


def _split_long_text(text):
    sentences = re.split(r"(?<=[.!?。؟])\s+", text)
    chunks = []
    current = []
    current_tokens = 0

    for sentence in sentences:
        token_count = len(
            tokenizer.encode(sentence, add_special_tokens=False)
        )

        if token_count > MAX_INPUT_TOKENS:
            if current:
                chunks.append(" ".join(current))
                current = []
                current_tokens = 0

            token_ids = tokenizer.encode(
                sentence,
                add_special_tokens=False
            )
            for start in range(0, len(token_ids), MAX_INPUT_TOKENS):
                chunk = tokenizer.decode(
                    token_ids[start:start + MAX_INPUT_TOKENS],
                    skip_special_tokens=True
                ).strip()
                if chunk:
                    chunks.append(chunk)
            continue

        if current and current_tokens + token_count > MAX_INPUT_TOKENS:
            chunks.append(" ".join(current))
            current = []
            current_tokens = 0

        current.append(sentence)
        current_tokens += token_count

    if current:
        chunks.append(" ".join(current))

    return chunks


def _generate_chunk_batch(batch, target_token_id, min_new_tokens=0):
    inputs = tokenizer(
        [item[2] for item in batch],
        return_tensors="pt",
        padding=True,
        truncation=True,
        max_length=512
    ).to(DEVICE)

    try:
        with torch.inference_mode():
            translated_tokens = model.generate(
                **inputs,
                forced_bos_token_id=target_token_id,
                max_length=257,
                num_beams=4,
                early_stopping=True,
                repetition_penalty=1.1,
                no_repeat_ngram_size=3,
                min_new_tokens=min_new_tokens
            )
    except torch.cuda.OutOfMemoryError:
        if DEVICE != "cuda" or len(batch) == 1:
            raise
        torch.cuda.empty_cache()
        midpoint = len(batch) // 2
        return (
            _generate_chunk_batch(
                batch[:midpoint], target_token_id,
                min_new_tokens=min_new_tokens
            )
            + _generate_chunk_batch(
                batch[midpoint:], target_token_id,
                min_new_tokens=min_new_tokens
            )
        )

    return tokenizer.batch_decode(
        translated_tokens,
        skip_special_tokens=True
    )


def translate_texts(
    texts,
    source_language,
    target_language,
    batch_size=DOCUMENT_BATCH_SIZE,
    progress_callback=None,
    context_by_text=None,
    preserve_non_alpha=False
):
    """Translate a sequence in batches, reusing repeated text within the request."""
    if not isinstance(texts, (list, tuple)):
        raise ValueError("Text input must be a sequence of strings.")

    if not isinstance(batch_size, int) or batch_size < 1:
        raise ValueError("Batch size must be a positive integer.")

    if source_language not in LANGUAGES:
        raise ValueError("Unsupported source language.")

    if target_language not in LANGUAGES:
        raise ValueError("Unsupported target language.")

    normalized_texts = []
    for text in texts:
        if not isinstance(text, str):
            raise ValueError("Text input must contain only strings.")
        normalized_texts.append(text.strip())

    unique_texts = list(dict.fromkeys(
        text for text in normalized_texts if text
    ))
    preserved_texts = (
        {
            text for text in unique_texts
            if not any(character.isalpha() for character in text)
        }
        if preserve_non_alpha else set()
    )
    texts_to_translate = [
        text for text in unique_texts if text not in preserved_texts
    ]

    if source_language == target_language:
        if progress_callback:
            progress_callback(
                len(unique_texts),
                len(unique_texts),
                set(unique_texts),
                len(unique_texts)
            )
        return normalized_texts

    if not texts_to_translate:
        if progress_callback and unique_texts:
            progress_callback(
                len(unique_texts), len(unique_texts),
                set(unique_texts), len(unique_texts)
            )
        return normalized_texts

    source_code = LANGUAGES[source_language]["translation"]
    target_code = LANGUAGES[target_language]["translation"]
    target_token_id = tokenizer.convert_tokens_to_ids(target_code)

    if target_token_id == tokenizer.unk_token_id:
        raise ValueError(f"Invalid target language code: {target_code}")

    with _translation_lock:
        tokenizer.src_lang = source_code
        chunked_texts = {
            text: _split_long_text(text)
            for text in texts_to_translate
        }
        chunks = [
            (text, index, chunk)
            for text in texts_to_translate
            for index, chunk in enumerate(chunked_texts[text])
        ]
        translated_chunks = {}
        completed = 0

        for start in range(0, len(chunks), batch_size):
            batch = chunks[start:start + batch_size]
            try:
                results = _generate_chunk_batch(batch, target_token_id)
            except Exception as error:
                if context_by_text and hasattr(error, "add_note"):
                    batch_context = []
                    for item in batch:
                        text_index = unique_texts.index(item[0]) + 1
                        fingerprint = hashlib.sha256(
                            item[2].encode("utf-8", errors="replace")
                        ).hexdigest()[:12]
                        batch_context.append(
                            f"text={text_index}/{len(unique_texts)} "
                            f"chunk={item[1] + 1}/"
                            f"{len(chunked_texts[item[0]])} "
                            f"{context_by_text.get(item[0], '')} "
                            f"input_chars={len(item[2])} "
                            f"input_sha256={fingerprint}"
                        )
                    error.add_note(
                        "PPTX translation inference batch context: "
                        + " | ".join(batch_context)
                    )
                raise
            if len(results) != len(batch):
                raise RuntimeError(
                    "Translation model returned an unexpected number of "
                    f"results for batch starting at chunk {start + 1}."
                )

            for item, result in zip(batch, results):
                translated_chunk = result.strip()
                if not translated_chunk:
                    # A batch decode can occasionally return only EOS for one
                    # input. Retry that exact input alone and require at least
                    # one generated token instead of silently losing text.
                    retry = _generate_chunk_batch(
                        [item], target_token_id, min_new_tokens=1
                    )
                    translated_chunk = retry[0].strip() if retry else ""
                    if not translated_chunk:
                        text_index = unique_texts.index(item[0]) + 1
                        fingerprint = hashlib.sha256(
                            item[2].encode("utf-8", errors="replace")
                        ).hexdigest()[:12]
                        raise RuntimeError(
                            "Translation model returned an empty result "
                            f"after retry for text {text_index}/"
                            f"{len(unique_texts)}, chunk {item[1] + 1}/"
                            f"{len(chunked_texts[item[0]])} "
                            f"{(context_by_text or {}).get(item[0], '')} "
                            f"(input_chars={len(item[2])}, "
                            f"input_sha256={fingerprint})."
                        )
                translated_chunks[(item[0], item[1])] = translated_chunk

            completed += len(batch)
            if progress_callback:
                completed_texts = {
                    text
                    for text, text_chunks in chunked_texts.items()
                    if all(
                        (text, index) in translated_chunks
                        for index in range(len(text_chunks))
                    )
                } | preserved_texts
                progress_callback(
                    completed,
                    len(chunks),
                    completed_texts,
                    len(unique_texts)
                )

    translations = {text: text for text in preserved_texts}
    translations.update({
        text: " ".join(
            translated_chunks[(text, index)]
            for index in range(len(chunked_texts[text]))
        ).strip()
        for text in texts_to_translate
    })

    return [
        translations.get(text, text)
        for text in normalized_texts
    ]
