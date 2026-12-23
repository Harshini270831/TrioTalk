import json
import struct
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

import tts


class FakeResponse:
    def __init__(self, ok, error=None):
        self.ok = ok
        self.text = json.dumps({"error": error}) if error else ""
        self._error = error

    def json(self):
        if self._error:
            return {"error": self._error}
        return {"success": True}


class OrpheusChunkingTests(unittest.TestCase):
    def test_split_keeps_punctuation_and_word_order(self):
        text = (
            "First sentence, with enough words to split safely. "
            "Second sentence stays in its original order."
        )

        chunks = tts._split_orpheus_text(text, max_words=6)

        self.assertEqual(
            "".join(text.split()),
            "".join(" ".join(chunks).split()),
        )
        self.assertTrue(all(len(chunk.split()) <= 6 for chunk in chunks))
        self.assertTrue(any(chunk.endswith("safely.") for chunk in chunks))

    def test_output_limit_retries_halves_and_combines_in_order(self):
        calls = []

        def fake_post(_url, json, timeout):
            text = json["text"]
            calls.append((text, json.get("seed")))
            if len(text.split()) > 2:
                return FakeResponse(False, "Orpheus reached the output limit.")

            samples = [100, 200] if text == "one two" else [300, 400]
            with wave.open(json["output_path"], "wb") as wav_file:
                wav_file.setnchannels(1)
                wav_file.setsampwidth(2)
                wav_file.setframerate(24000)
                wav_file.writeframes(struct.pack("<2h", *samples))
            return FakeResponse(True)

        with tempfile.TemporaryDirectory() as temp_dir:
            output_path = Path(temp_dir) / "combined.wav"
            with patch("tts.requests.post", side_effect=fake_post):
                result = tts.generate_orpheus_speech(
                    "one two three four",
                    "Australian",
                    output_path,
                )

            self.assertEqual(
                calls,
                [
                    ("one two three four", None),
                    ("one two three four", 1),
                    ("one two three four", 3),
                    ("one two", None),
                    ("three four", None),
                ],
            )
            self.assertEqual(result, str(output_path.resolve()))
            self.assertFalse(list(Path(temp_dir).glob("linguavoice_orpheus_*")))

            with wave.open(result, "rb") as wav_file:
                self.assertEqual(wav_file.getframerate(), 24000)
                self.assertEqual(wav_file.getnchannels(), 1)
                samples = struct.unpack("<4h", wav_file.readframes(4))
            self.assertEqual(samples, (100, 200, 300, 400))

    def test_failed_chunk_error_includes_exact_text(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output_path = Path(temp_dir) / "failed.wav"
            with patch(
                "tts.requests.post",
                return_value=FakeResponse(False, "Ollama is unavailable."),
            ):
                with self.assertRaisesRegex(
                    RuntimeError,
                    r"chunk 1/1.*text='one two'",
                ):
                    tts.generate_orpheus_speech(
                        "one two",
                        "Australian",
                        output_path,
                    )

            self.assertFalse(output_path.exists())
            self.assertFalse(list(Path(temp_dir).glob("linguavoice_orpheus_*")))

    def test_request_uses_bounded_timeout(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output_path = Path(temp_dir) / "timeout.wav"
            with patch(
                "tts.requests.post",
                return_value=FakeResponse(False, "Ollama is unavailable."),
            ) as post:
                with self.assertRaisesRegex(
                    RuntimeError,
                    "Ollama is unavailable",
                ):
                    tts.generate_orpheus_speech(
                        "one two",
                        "Australian",
                        output_path,
                    )

            self.assertEqual(
                post.call_args.kwargs["timeout"],
                tts.ORPHEUS_REQUEST_TIMEOUT_SECONDS,
            )

    def test_request_timeout_has_clear_error(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output_path = Path(temp_dir) / "timed_out.wav"
            with patch(
                "tts.requests.post",
                side_effect=tts.requests.Timeout("Read timed out"),
            ):
                with self.assertRaisesRegex(
                    RuntimeError,
                    "Orpheus timed out after 125 seconds",
                ):
                    tts.generate_orpheus_speech(
                        "one two",
                        "Australian",
                        output_path,
                    )

            self.assertFalse(output_path.exists())


if __name__ == "__main__":
    unittest.main()
