import { Buffer } from "node:buffer";
import { createServer } from "node:http";
import { resolve } from "node:path";
import process from "node:process";
import { pathToFileURL } from "node:url";

const SYNTHESIS_PATH = "/api/speech/synthesize";
const VOICES_PATH = "/api/speech/voices";
const HEALTH_PATH = "/api/health";
const MAX_BODY_BYTES = 1024 * 1024;
const MAX_TEXT_LENGTH = 5000;
const MAX_AZURE_ERROR_LENGTH = 1200;
const AZURE_VOICE_CACHE_MS = 10 * 60 * 1000;
const AZURE_TIMEOUT_MS = 120_000;
const AZURE_OUTPUT_FORMAT = "audio-24khz-48kbitrate-mono-mp3";

class RequestError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

class AzureServiceError extends Error {
  constructor(status, detail) {
    super(describeAzureFailure(status, detail));
    this.status = status;
    this.detail = detail;
  }
}

function sendJson(response, status, payload) {
  if (response.destroyed || response.writableEnded) return;

  response.writeHead(status, {
    "Content-Type": "application/json; charset=utf-8",
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
  });
  response.end(JSON.stringify(payload));
}

async function readJsonBody(request) {
  const contentType = request.headers["content-type"] || "";
  if (
    contentType
      .split(";")[0]
      .trim()
      .toLowerCase() !== "application/json"
  ) {
    throw new RequestError(415, "Content-Type must be application/json.");
  }

  const chunks = [];
  let totalBytes = 0;

  for await (const chunk of request) {
    totalBytes += chunk.length;
    if (totalBytes > MAX_BODY_BYTES) {
      throw new RequestError(413, "Request body is too large.");
    }
    chunks.push(chunk);
  }

  try {
    return JSON.parse(Buffer.concat(chunks).toString("utf8"));
  } catch {
    throw new RequestError(400, "Request body must contain valid JSON.");
  }
}

function escapeXml(text) {
  return text
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&apos;");
}

function createSsml(text, voice) {
  return `<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="${voice.lang}"><voice name="${voice.voiceId}">${escapeXml(text)}</voice></speak>`;
}

function sanitizeErrorDetail(detail, key) {
  return detail
    .replaceAll(key, "[redacted]")
    .replace(/\p{Cc}/gu, " ")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, MAX_AZURE_ERROR_LENGTH);
}

async function getAzureErrorDetail(response, key) {
  let body;
  try {
    body = await response.text();
  } catch {
    return "";
  }

  if (!body.trim()) return "";

  let detail = body;
  try {
    const parsed = JSON.parse(body);
    const error = parsed?.error;
    if (typeof error === "string") {
      detail = error;
    } else if (error && typeof error === "object") {
      const code = typeof error.code === "string" ? error.code : "";
      const message =
        typeof error.message === "string"
          ? error.message
          : typeof error.detail === "string"
            ? error.detail
            : "";
      detail = [code, message].filter(Boolean).join(": ") || body;
    } else if (typeof parsed?.message === "string") {
      detail = parsed.message;
    }
  } catch {
    detail = body
      .replace(/<[^>]*>/g, " ")
      .replace(/&lt;/g, "<")
      .replace(/&gt;/g, ">")
      .replace(/&amp;/g, "&")
      .replace(/&quot;/g, '"')
      .replace(/&apos;/g, "'");
  }

  return sanitizeErrorDetail(detail, key);
}

function describeAzureFailure(status, detail) {
  const explanations = {
    400: "Azure rejected the synthesis request. Check the SSML, language, and voice ID.",
    401: "Azure Speech authentication failed. Verify AZURE_SPEECH_KEY belongs to this Speech resource.",
    403: "Azure Speech denied access. Verify the key and resource region.",
    404: "Azure Speech endpoint was not found. Verify AZURE_SPEECH_REGION matches the resource region.",
    429: "Azure Speech rate limit or quota was exceeded.",
  };
  const explanation =
    explanations[status] || `Azure Speech returned HTTP ${status}.`;
  return detail ? `${explanation} Azure detail: ${detail}` : explanation;
}

function getSpeechConfiguration(env) {
  const key = env.AZURE_SPEECH_KEY?.trim();
  const region = env.AZURE_SPEECH_REGION?.trim();
  if (!key) {
    throw new RequestError(
      503,
      "Azure Speech is not configured. Set AZURE_SPEECH_KEY on the backend."
    );
  }

  if (!region) {
    throw new RequestError(
      503,
      "Azure Speech is not configured. Set AZURE_SPEECH_REGION on the backend."
    );
  }

  if (!/^[a-z0-9]+(?:-[a-z0-9]+)*$/i.test(region)) {
    throw new RequestError(
      503,
      "AZURE_SPEECH_REGION must be a valid Azure region name, such as eastus."
    );
  }

  return { key, region };
}

function normalizeAzureVoice(voice) {
  const voiceId =
    typeof voice?.ShortName === "string" ? voice.ShortName.trim() : "";
  const locale =
    typeof voice?.Locale === "string" ? voice.Locale.trim() : "";
  if (!voiceId || !locale) return null;

  const declaredGender =
    typeof voice.Gender === "string" ? voice.Gender.trim().toLowerCase() : "";

  return {
    voiceURI: `azure:${voiceId}`,
    name:
      (typeof voice.LocalName === "string" && voice.LocalName.trim()) ||
      (typeof voice.Name === "string" && voice.Name.trim()) ||
      voiceId,
    lang: locale,
    gender:
      declaredGender === "male" || declaredGender === "female"
        ? declaredGender
        : "unknown",
    provider: "azure",
    voiceId,
  };
}

function containsInvalidXmlCharacter(text) {
  return Array.from(text).some((character) => {
    const codePoint = character.codePointAt(0);
    return (
      codePoint <= 0x08 ||
      codePoint === 0x0b ||
      codePoint === 0x0c ||
      (codePoint >= 0x0e && codePoint <= 0x1f)
    );
  });
}

export function createSpeechServer({
  env = process.env,
  fetchImpl = globalThis.fetch,
} = {}) {
  let voiceCatalogCache = null;

  async function getAzureVoiceCatalog({ key, region, signal }) {
    if (
      voiceCatalogCache?.region === region &&
      voiceCatalogCache.expiresAt > Date.now()
    ) {
      return voiceCatalogCache.voices;
    }

    const response = await fetchImpl(
      `https://${region}.tts.speech.microsoft.com/cognitiveservices/voices/list`,
      {
        method: "GET",
        headers: {
          "Ocp-Apim-Subscription-Key": key,
          "User-Agent": "LinguaVoice",
        },
        signal,
      }
    );

    if (!response.ok) {
      throw new AzureServiceError(
        response.status,
        await getAzureErrorDetail(response, key)
      );
    }

    let payload;
    try {
      payload = await response.json();
    } catch {
      throw new AzureServiceError(
        502,
        "Azure returned a malformed voice-list response."
      );
    }

    if (!Array.isArray(payload)) {
      throw new AzureServiceError(
        502,
        "Azure returned an unsupported voice-list response."
      );
    }

    const voices = payload.map(normalizeAzureVoice).filter(Boolean);
    voiceCatalogCache = {
      region,
      expiresAt: Date.now() + AZURE_VOICE_CACHE_MS,
      voices,
    };
    return voices;
  }

  function sendAzureFailure(response, operation, error, key) {
    if (error instanceof AzureServiceError) {
      const detail = sanitizeErrorDetail(error.detail || "", key);
      console.error(
        `[speech-api] Azure ${operation} failed (HTTP ${error.status})${
          detail ? `: ${detail}` : ""
        }`
      );
      sendJson(response, 502, {
        error: describeAzureFailure(error.status, detail),
        upstreamStatus: error.status,
      });
      return;
    }

    const detail =
      error instanceof Error
        ? sanitizeErrorDetail(error.message, key)
        : "Unknown Azure request failure.";
    console.error(`[speech-api] Azure ${operation} network failure: ${detail}`);
    sendJson(response, 502, {
      error: `Unable to reach Azure Speech during ${operation}.${detail ? ` ${detail}` : ""}`,
    });
  }

  return createServer(async (request, response) => {
    const requestUrl = new URL(
      request.url || "/",
      `http://${request.headers.host || "localhost"}`
    );
    const pathname = requestUrl.pathname;

    if (request.method === "GET" && pathname === HEALTH_PATH) {
      const hasKey = Boolean(env.AZURE_SPEECH_KEY?.trim());
      const hasRegion = Boolean(env.AZURE_SPEECH_REGION?.trim());
      sendJson(response, 200, {
        status: "ok",
        azureConfigured: hasKey && hasRegion,
        missingConfiguration: [
          ...(!hasKey ? ["AZURE_SPEECH_KEY"] : []),
          ...(!hasRegion ? ["AZURE_SPEECH_REGION"] : []),
        ],
      });
      return;
    }

    if (request.method === "GET" && pathname === VOICES_PATH) {
      let key = "";
      let timeout;
      let controller;
      try {
        const config = getSpeechConfiguration(env);
        key = config.key;
        if (typeof fetchImpl !== "function") {
          throw new RequestError(
            503,
            "This server runtime does not provide an HTTP client."
          );
        }

        const language = requestUrl.searchParams.get("language")?.trim() || "";
        if (language && !/^[a-z]{2,3}$/i.test(language)) {
          throw new RequestError(
            400,
            "The language filter must be a two- or three-letter language code."
          );
        }

        controller = new AbortController();
        timeout = setTimeout(() => controller.abort(), 20_000);
        response.on("close", () => {
          if (!response.writableEnded) controller.abort();
        });

        const voices = await getAzureVoiceCatalog({
          ...config,
          signal: controller.signal,
        });
        const filteredVoices = language
          ? voices.filter(
              (voice) =>
                voice.lang.split("-")[0].toLowerCase() ===
                language.toLowerCase()
            )
          : voices;
        sendJson(response, 200, { voices: filteredVoices });
      } catch (error) {
        if (error instanceof RequestError) {
          sendJson(response, error.status, { error: error.message });
        } else if (controller?.signal.aborted) {
          sendJson(response, 504, {
            error: "Timed out while loading Azure Speech voices.",
          });
        } else {
          sendAzureFailure(response, "voice list", error, key);
        }
      } finally {
        clearTimeout(timeout);
      }
      return;
    }

    if (request.method !== "POST" || pathname !== SYNTHESIS_PATH) {
      sendJson(response, 404, { error: "Endpoint not found." });
      return;
    }

    let key = "";
    let timeout;
    let controller;
    try {
      const body = await readJsonBody(request);
      const text = typeof body?.text === "string" ? body.text.trim() : "";
      const voice = body?.voice;
      const language =
        typeof body?.language === "string" ? body.language.trim() : "";

      if (!text) {
        throw new RequestError(400, "Text is required and cannot be empty.");
      }

      if (text.length > MAX_TEXT_LENGTH) {
        throw new RequestError(
          400,
          `Text must be ${MAX_TEXT_LENGTH} characters or fewer.`
        );
      }

      if (containsInvalidXmlCharacter(text)) {
        throw new RequestError(
          400,
          "Text contains characters that cannot be synthesized."
        );
      }

      if (!/^[a-z]{2,3}-[A-Za-z0-9-]+$/.test(language)) {
        throw new RequestError(
          400,
          "Language must be a valid locale such as en-US or ta-IN."
        );
      }

      if (typeof voice !== "string" || !voice.trim()) {
        throw new RequestError(400, "A voice ID is required.");
      }

      const config = getSpeechConfiguration(env);
      key = config.key;
      if (typeof fetchImpl !== "function") {
        throw new RequestError(
          503,
          "This server runtime does not provide an HTTP client."
        );
      }

      controller = new AbortController();
      timeout = setTimeout(() => controller.abort(), AZURE_TIMEOUT_MS);
      response.on("close", () => {
        if (!response.writableEnded) controller.abort();
      });

      const voices = await getAzureVoiceCatalog({
        ...config,
        signal: controller.signal,
      });
      const selectedVoice = voices.find(
        (availableVoice) => availableVoice.voiceId === voice.trim()
      );
      if (!selectedVoice) {
        throw new RequestError(
          400,
          "The selected voice ID is not available in this Azure region."
        );
      }
      if (selectedVoice.lang.toLowerCase() !== language.toLowerCase()) {
        throw new RequestError(
          400,
          `Voice ${selectedVoice.voiceId} uses ${selectedVoice.lang}; language must match the selected voice.`
        );
      }

      let azureResponse;
      let audio;

      try {
        azureResponse = await fetchImpl(
          `https://${config.region}.tts.speech.microsoft.com/cognitiveservices/v1`,
          {
            method: "POST",
            headers: {
              "Content-Type": "application/ssml+xml",
              "Ocp-Apim-Subscription-Key": key,
              "X-Microsoft-OutputFormat": AZURE_OUTPUT_FORMAT,
              "User-Agent": "LinguaVoice",
            },
            body: createSsml(text, selectedVoice),
            signal: controller.signal,
          }
        );

        if (!azureResponse.ok) {
          const detail = await getAzureErrorDetail(azureResponse, key);
          sendJson(response, 502, {
            error: describeAzureFailure(azureResponse.status, detail),
            upstreamStatus: azureResponse.status,
          });
          return;
        }

        const upstreamContentType =
          azureResponse.headers.get("content-type") || "";
        if (
          upstreamContentType
            .split(";")[0]
            .trim()
            .toLowerCase() !== "audio/mpeg"
        ) {
          sendJson(response, 502, {
            error: `Azure Speech returned ${upstreamContentType || "no content type"} instead of MP3 audio.`,
          });
          return;
        }

        audio = Buffer.from(await azureResponse.arrayBuffer());
      } catch (error) {
        const status = controller.signal.aborted ? 504 : 502;
        const baseMessage =
          status === 504
            ? "Azure Speech timed out while generating audio."
            : azureResponse
            ? "Azure Speech could not return playable audio."
            : "Unable to connect to Azure Speech.";
        const detail =
          !controller.signal.aborted && error instanceof Error
            ? sanitizeErrorDetail(error.message, key)
            : "";
        const message = detail
          ? `${baseMessage} Network detail: ${detail}`
          : baseMessage;
        if (!response.destroyed && !response.writableEnded) {
          sendJson(response, status, {
            error: message,
          });
        }
        return;
      } finally {
        clearTimeout(timeout);
        timeout = null;
      }

      if (!audio.length) {
        sendJson(response, 502, {
          error: "Azure Speech returned an empty audio response.",
        });
        return;
      }

      response.writeHead(200, {
        "Content-Type": "audio/mpeg",
        "Content-Length": audio.length,
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
      });
      response.end(audio);
    } catch (error) {
      clearTimeout(timeout);
      if (error instanceof RequestError) {
        sendJson(response, error.status, { error: error.message });
        return;
      }

      if (controller?.signal.aborted) {
        sendJson(response, 504, {
          error: "Azure Speech timed out while generating audio.",
        });
        return;
      }

      sendAzureFailure(response, "synthesis", error, key);
    }
  });
}

if (
  process.argv[1] &&
  import.meta.url === pathToFileURL(resolve(process.argv[1])).href
) {
  const port = Number.parseInt(process.env.SPEECH_SERVER_PORT || "3001", 10);
  const host = process.env.SPEECH_SERVER_HOST || "127.0.0.1";

  if (!Number.isInteger(port) || port < 1 || port > 65535) {
    throw new Error("SPEECH_SERVER_PORT must be a valid TCP port.");
  }

  createSpeechServer().listen(port, host, () => {
    console.log(`TrioTalk speech API listening on http://${host}:${port}`);
  });
}
