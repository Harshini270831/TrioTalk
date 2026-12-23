import json
import os
import re
import sys
import threading
import time
from unittest import result
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HOST = "127.0.0.1"
PORT = 5006
OLLAMA_URL = "http://127.0.0.1:11434/api/generate"
OLLAMA_TAGS_URL = "http://127.0.0.1:11434/api/tags"
OLLAMA_MODEL = "linguavoice-orpheus-au"
ORPHEUS_VOICE = "angus"
MAX_GENERATED_TOKENS = 1400
MODEL_CONTEXT_TOKENS = 4096
OLLAMA_CHECK_TIMEOUT_SECONDS = 3
OLLAMA_REQUEST_TIMEOUT_SECONDS = 120
STARTUP_TIMEOUT_SECONDS = 60
MODEL_DIR = Path(__file__).resolve().parent / "models" / "orpheus"
SNAC_MODEL_DIR = MODEL_DIR / "snac_24khz"
OLLAMA_MODEL_STORE = Path(
    os.environ.get("OLLAMA_MODELS") or Path.home() / ".ollama" / "models"
)
CODE_TOKEN_MIN = 10
CODE_TOKEN_MAX = CODE_TOKEN_MIN + 7 * 4096
         

def _log(message):
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    print(f"{timestamp} {message}", flush=True)


_startup_stage = "importing PyTorch and SNAC"


def _abort_slow_startup():
    _log(
        f"ERROR: startup exceeded {STARTUP_TIMEOUT_SECONDS} seconds "
        f"during {_startup_stage}; exiting instead of waiting indefinitely."
    )
    os._exit(1)


startup_timer = threading.Timer(
    STARTUP_TIMEOUT_SECONDS,
    _abort_slow_startup,
)
startup_timer.daemon = True
startup_timer.start()

_log("[startup] Importing PyTorch, SNAC, and audio dependencies.")
import ctypes

import soundfile as sf
import torch
from snac import SNAC

_log(
    f"[startup] Python {sys.version.split()[0]}, "
    f"PyTorch {torch.__version__}."
)


class _MemoryStatus(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_ulong),
        ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


def _available_ram_gb():
    if os.name != "nt":
        return None

    memory_status = _MemoryStatus()
    memory_status.dwLength = ctypes.sizeof(_MemoryStatus)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(
        ctypes.byref(memory_status)
    ):
        error = ctypes.WinError()
        _log(f"[startup] RAM availability could not be measured: {error}")
        return None
    return memory_status.ullAvailPhys / (1024**3)


def _log_resource_snapshot(stage):
    available_ram = _available_ram_gb()
    resource_info = (
        f"available_ram_gb={available_ram:.2f}"
        if available_ram is not None
        else "available_ram_gb=unavailable"
    )
    if torch.cuda.is_available():
        free_vram, total_vram = torch.cuda.mem_get_info()
        resource_info += (
            f" gpu={torch.cuda.get_device_name(0)}"
            f" vram_free_gb={free_vram / (1024**3):.2f}"
            f" vram_total_gb={total_vram / (1024**3):.2f}"
        )
    else:
        resource_info += " gpu=unavailable device=cpu"
    _log(f"[startup] {stage}: {resource_info}")


def _validate_local_snac_files():
    required_files = (
        SNAC_MODEL_DIR / "config.json",
        SNAC_MODEL_DIR / "pytorch_model.bin",
    )
    missing_files = [path for path in required_files if not path.is_file()]
    if missing_files:
        missing = ", ".join(str(path) for path in missing_files)
        raise FileNotFoundError(
            "Required local SNAC files are missing; Orpheus will not download "
            f"models. Missing: {missing}"
        )


def _ensure_ollama_model_cached():
    try:
        with urllib.request.urlopen(
            OLLAMA_TAGS_URL,
            timeout=OLLAMA_CHECK_TIMEOUT_SECONDS,
        ) as response:
            models = json.load(response).get("models", [])
    except (OSError, TimeoutError, ValueError) as error:
        raise RuntimeError(
            "Cannot reach the local Ollama API at 127.0.0.1:11434. "
            "Start `ollama serve`; Orpheus requires the already-cached local "
            f"model `{OLLAMA_MODEL}` and will not download it. Details: {error}"
        ) from error

    cached_model = next(
        (
            entry
            for entry in models
            if (entry.get("name") or "").split(":", 1)[0] == OLLAMA_MODEL
            or (entry.get("model") or "").split(":", 1)[0] == OLLAMA_MODEL
        ),
        None,
    )
    if cached_model is None:
        raise RuntimeError(
            f"The local Ollama model `{OLLAMA_MODEL}` is not cached. "
            "Orpheus will not pull or download it; restore/import the local "
            "GGUF model before starting this service."
        )
    return cached_model


_startup_stage = "validating local model files"
_log(f"[startup] Local SNAC decoder path: {SNAC_MODEL_DIR}")
_validate_local_snac_files()
snac_size = sum(
    path.stat().st_size
    for path in SNAC_MODEL_DIR.iterdir()
    if path.is_file()
)
_log(f"[startup] Local SNAC decoder files total {snac_size} bytes.")
_log_resource_snapshot("before model initialization")

_startup_stage = "checking the local Ollama model cache"
_log(f"[startup] Checking cached Ollama model `{OLLAMA_MODEL}` locally.")
cached_model = _ensure_ollama_model_cached()
_log(
    f"[startup] Cached Ollama model confirmed: "
    f"store={OLLAMA_MODEL_STORE} size_bytes={cached_model.get('size', 'unknown')}."
)

DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
if DEVICE == "cpu":
    _log("[startup] CUDA is unavailable; the SNAC decoder will use CPU.")

_startup_stage = "loading the local SNAC decoder"
_log(f"[startup] Loading the local SNAC decoder on {DEVICE}.")
load_started = time.monotonic()
codec = SNAC.from_pretrained(str(SNAC_MODEL_DIR)).to(DEVICE).eval()
_log_resource_snapshot("after SNAC decoder initialization")
_log(
    f"[startup] SNAC decoder loaded in "
    f"{time.monotonic() - load_started:.2f} seconds."
)
startup_timer.cancel()

generation_lock = threading.Lock()


class OrpheusHandler(BaseHTTPRequestHandler):
    def send_json(self, status, data):
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path != "/health":
            self.send_json(404, {"error": "Endpoint not found"})
            return

        try:
            _ensure_ollama_model_cached()
        except RuntimeError as error:
            self.send_json(
                503,
                {
                    "ready": False,
                    "codec_loaded": True,
                    "error": str(error),
                },
            )
            return

        self.send_json(
            200,
            {
                "ready": True,
                "codec_loaded": True,
                "model_cached": True,
                "model": OLLAMA_MODEL,
                "device": DEVICE,
            },
        )

    def do_POST(self):
        if self.path != "/generate":
            self.send_json(404, {"error": "Endpoint not found"})
            return

        try:
            length = int(self.headers.get("Content-Length", 0))
            data = json.loads(self.rfile.read(length))
            text = data.get("text", "").strip()
            accent = data.get("accent")
            gender = data.get("gender")
            output_path = data.get("output_path")
            seed = data.get("seed")

            if not text:
                self.send_json(400, {"error": "Text cannot be empty"})
                return
            if accent != "Australian" or gender != "Male":
                self.send_json(
                    400,
                    {"error": "Orpheus supports Australian English male voice only"},
                )
                return
            if not output_path:
                self.send_json(400, {"error": "Output path is required"})
                return

            _ensure_ollama_model_cached()
            prompt = (
                f"<custom_token_3>{text}"
                "<|eot_id|><custom_token_4><custom_token_5><custom_token_1>"
            )
            generation_options = {
                "num_predict": MAX_GENERATED_TOKENS,
                "temperature": 0.6,
                "top_p": 0.95,
            }
            if isinstance(seed, int) and not isinstance(seed, bool):
                generation_options["seed"] = seed

            request_body = json.dumps(
                {
                    "model": OLLAMA_MODEL,
                    "prompt": prompt,
                    "raw": True,
                    "stream": False,
                    "options": generation_options,
                }
            ).encode("utf-8")
            ollama_request = urllib.request.Request(
                OLLAMA_URL,
                data=request_body,
                headers={"Content-Type": "application/json"},
            )

            generation_started = time.monotonic()
            _log(
                f"Starting local Ollama generation: "
                f"text_chars={len(text)} voice={ORPHEUS_VOICE}."
            )
            with generation_lock:
                try:
                    with urllib.request.urlopen(
                        ollama_request,
                        timeout=OLLAMA_REQUEST_TIMEOUT_SECONDS,
                    ) as response:
                        result = json.load(response)
                except urllib.error.HTTPError as error:
                    detail = error.read().decode("utf-8", errors="replace")
                    raise RuntimeError(
                        f"Ollama generation failed: {error.code} - {detail}"
                    ) from error
                except (urllib.error.URLError, TimeoutError) as error:
                    raise RuntimeError(
                        "Local Ollama generation failed or exceeded the "
                        f"{OLLAMA_REQUEST_TIMEOUT_SECONDS}-second timeout: "
                        f"{error}"
                    ) from error

                _log(
                    f"Local Ollama generation returned in "
                    f"{time.monotonic() - generation_started:.2f} seconds."
                )

                if result.get("done_reason") == "length":
                    print("Orpheus done_reason:", result.get("done_reason"))
                    print("Orpheus response length:", len(result.get("response", "")))
                    raise RuntimeError(
                        "Orpheus reached the Ollama output limit "
                        f"(num_predict={MAX_GENERATED_TOKENS}; "
                        f"Modelfile num_ctx={MODEL_CONTEXT_TOKENS})."
                    )

                token_markers = re.findall(
                    r"<custom_token_(\d+)>", result.get("response", "")
                )
                audio_tokens = [
                    int(marker) - CODE_TOKEN_MIN
                    for marker in token_markers
                    if CODE_TOKEN_MIN <= int(marker) < CODE_TOKEN_MAX
                ]
                print("Orpheus audio token count:", len(audio_tokens))
                print("First 35 audio tokens:", audio_tokens[:35])
                frame_count = len(audio_tokens) // 7
                
                if frame_count == 0:
                    raise RuntimeError(
                        "Orpheus returned no complete SNAC audio frames."
                    )

                audio_tokens = audio_tokens[: frame_count * 7]
                codebook_0 = []
                codebook_1 = []
                codebook_2 = []
                for index in range(frame_count):
                    frame = audio_tokens[index * 7 : index * 7 + 7]
                    codebook_0.append(frame[0] % 4096)
                    codebook_1.extend((frame[1] % 4096, frame[4] % 4096))
                    codebook_2.extend(
                        (
                            frame[2] % 4096,
                            frame[3] % 4096,
                            frame[5] % 4096,
                            frame[6] % 4096,
                        )
                    )

                codes = [
                    torch.tensor(values, dtype=torch.long)[None].to(DEVICE)
                    for values in (codebook_0, codebook_1, codebook_2)
                ]
                with torch.inference_mode():
                    audio = codec.decode(codes)[0, 0].cpu().numpy()

            output_path = os.path.abspath(output_path)
            os.makedirs(os.path.dirname(output_path), exist_ok=True)
            sf.write(output_path, audio, 24000)
            if not os.path.isfile(output_path) or os.path.getsize(output_path) == 0:
                raise RuntimeError("Orpheus did not create the audio file.")

            self.send_json(
                200,
                {
                    "success": True,
                    "accent": accent,
                    "gender": gender,
                    "voice": ORPHEUS_VOICE,
                    "engine": "Orpheus",
                    "output_path": output_path,
                },
            )
            _log(
                f"Generated Australian male speech with voice {ORPHEUS_VOICE}: "
                f"{output_path} ({len(audio) / 24000:.2f} seconds of audio)."
            )
        except Exception as error:
            _log(f"Orpheus generation error: {error}")
            self.send_json(500, {"error": str(error)})


server = ThreadingHTTPServer((HOST, PORT), OrpheusHandler)
_log(f"Orpheus service ready on http://{HOST}:{PORT}.")
server.serve_forever()
