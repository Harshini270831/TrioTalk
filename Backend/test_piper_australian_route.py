import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

import tts


class FakePiperVoice:
    def __init__(self):
        self.calls = []

    def synthesize_wav(self, text, wav_file, syn_config=None):
        self.calls.append((text, syn_config))
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(22050)
        wav_file.writeframes(b"\0\0")


class PiperAustralianRouteTests(unittest.TestCase):
    def test_australian_male_routes_to_piper_not_orpheus(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output_path = str(Path(temp_dir) / "speech.wav")
            with (
                patch.object(
                    tts,
                    "generate_piper_male_speech",
                    return_value=output_path,
                ) as piper,
                patch.object(tts, "generate_orpheus_speech") as orpheus,
            ):
                result = tts.generate_speech(
                    "G'day.",
                    "English",
                    output_path,
                    gender="Male",
                    accent="Australian",
                )

        self.assertEqual(result, output_path)
        piper.assert_called_once_with("G'day.", "Australian", output_path)
        orpheus.assert_not_called()

    def test_australian_piper_uses_banjo_speaker_id(self):
        fake_voice = FakePiperVoice()
        with tempfile.TemporaryDirectory() as temp_dir:
            output_path = str(Path(temp_dir) / "speech.wav")
            with patch.object(tts, "_load_piper_voice", return_value=fake_voice):
                result = tts.generate_piper_male_speech(
                    "G'day.",
                    "Australian",
                    output_path,
                )

            with wave.open(result, "rb") as wav_file:
                self.assertEqual(wav_file.getframerate(), 22050)
                self.assertEqual(wav_file.getnchannels(), 1)

        self.assertEqual(len(fake_voice.calls), 1)
        text, config = fake_voice.calls[0]
        self.assertEqual(text, "G'day.")
        self.assertEqual(config.speaker_id, 5)

    def test_australian_female_remains_on_melo(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output_path = str(Path(temp_dir) / "speech.wav")
            with (
                patch.object(
                    tts,
                    "generate_melo_speech",
                    return_value=output_path,
                ) as melo,
                patch.object(tts, "generate_piper_male_speech") as piper,
            ):
                result = tts.generate_speech(
                    "Hello.",
                    "English",
                    output_path,
                    gender="Female",
                    accent="Australian",
                )

        self.assertEqual(result, output_path)
        melo.assert_called_once_with("Hello.", "Australian", output_path)
        piper.assert_not_called()

    def test_american_and_british_female_routes_remain_on_melo(self):
        for accent in ("American", "British"):
            with self.subTest(accent=accent), tempfile.TemporaryDirectory() as temp_dir:
                output_path = str(Path(temp_dir) / "speech.wav")
                with patch.object(
                    tts,
                    "generate_melo_speech",
                    return_value=output_path,
                ) as melo:
                    result = tts.generate_speech(
                        "Hello.",
                        "English",
                        output_path,
                        gender="Female",
                        accent=accent,
                    )

                self.assertEqual(result, output_path)
                melo.assert_called_once_with("Hello.", accent, output_path)

    def test_american_and_british_male_routes_remain_on_piper(self):
        for accent in ("American", "British"):
            with self.subTest(accent=accent), tempfile.TemporaryDirectory() as temp_dir:
                output_path = str(Path(temp_dir) / "speech.wav")
                with patch.object(
                    tts,
                    "generate_piper_male_speech",
                    return_value=output_path,
                ) as piper:
                    result = tts.generate_speech(
                        "Hello.",
                        "English",
                        output_path,
                        gender="Male",
                        accent=accent,
                    )

                self.assertEqual(result, output_path)
                piper.assert_called_once_with("Hello.", accent, output_path)

    def test_indian_gender_routes_remain_on_mithi(self):
        for gender in ("Male", "Female"):
            with self.subTest(gender=gender), tempfile.TemporaryDirectory() as temp_dir:
                output_path = str(Path(temp_dir) / "speech.wav")
                with patch.object(
                    tts,
                    "generate_mithi_speech",
                    return_value=output_path,
                ) as mithi:
                    result = tts.generate_speech(
                        "Hello.",
                        "English",
                        output_path,
                        gender=gender,
                        accent="Indian",
                    )

                self.assertEqual(result, output_path)
                mithi.assert_called_once_with(
                    "Hello.",
                    "English",
                    output_path,
                    gender,
                )


if __name__ == "__main__":
    unittest.main()
