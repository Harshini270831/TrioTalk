import assert from "node:assert/strict";
import { Buffer } from "node:buffer";
import { once } from "node:events";
import test from "node:test";
import { createSpeechServer } from "./index.js";

async function withServer(options, run) {
  const server = createSpeechServer(options);
  server.listen(0, "127.0.0.1");
  await once(server, "listening");

  try {
    const address = server.address();
    await run(`http://127.0.0.1:${address.port}`);
  } finally {
    const closed = once(server, "close");
    server.close();
    await closed;
  }
}

const validPayload = {
  text: "வணக்கம்! லிங்குவாவாய்ஸ் செயலிக்கு வரவேற்கிறோம்.",
  voice: "ta-IN-PallaviNeural",
  language: "ta-IN",
};

const azureVoices = [
  {
    ShortName: "ta-IN-PallaviNeural",
    Locale: "ta-IN",
    Gender: "Female",
    LocalName: "Pallavi",
  },
  {
    ShortName: "ta-IN-ValluvarNeural",
    Locale: "ta-IN",
    Gender: "Male",
    LocalName: "Valluvar",
  },
  {
    ShortName: "en-US-AriaNeural",
    Locale: "en-US",
    Gender: "Female",
    LocalName: "Aria",
  },
  {
    ShortName: "en-US-GuyNeural",
    Locale: "en-US",
    Gender: "Male",
    LocalName: "Guy",
  },
];

function azureVoiceListResponse() {
  return new Response(JSON.stringify(azureVoices), {
    status: 200,
    headers: { "Content-Type": "application/json" },
  });
}

test("rejects empty text before contacting Azure", async () => {
  let azureCalled = false;
  await withServer(
    {
      env: {
        AZURE_SPEECH_KEY: "test-key",
        AZURE_SPEECH_REGION: "eastus",
      },
      fetchImpl: async () => {
        azureCalled = true;
        return new Response();
      },
    },
    async (baseUrl) => {
      const response = await fetch(`${baseUrl}/api/speech/synthesize`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...validPayload, text: "  " }),
      });

      assert.equal(response.status, 400);
      assert.match((await response.json()).error, /cannot be empty/i);
      assert.equal(azureCalled, false);
    }
  );
});

test("rejects Azure voice IDs that are not in the regional catalog", async () => {
  let synthesisCalled = false;
  await withServer(
    {
      env: {
        AZURE_SPEECH_KEY: "test-key",
        AZURE_SPEECH_REGION: "eastus",
      },
      fetchImpl: async (url) => {
        if (url.endsWith("/voices/list")) return azureVoiceListResponse();
        synthesisCalled = true;
        return new Response();
      },
    },
    async (baseUrl) => {
      const response = await fetch(`${baseUrl}/api/speech/synthesize`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...validPayload, voice: "en-US-OtherVoice" }),
      });

      assert.equal(response.status, 400);
      assert.match((await response.json()).error, /not available/i);
      assert.equal(synthesisCalled, false);
    }
  );
});

test("lists the official Azure voice metadata filtered by language", async () => {
  const requests = [];
  await withServer(
    {
      env: {
        AZURE_SPEECH_KEY: "test-key",
        AZURE_SPEECH_REGION: "eastus",
      },
      fetchImpl: async (url, options) => {
        requests.push({ url, options });
        return azureVoiceListResponse();
      },
    },
    async (baseUrl) => {
      const response = await fetch(
        `${baseUrl}/api/speech/voices?language=en`
      );
      const body = await response.json();

      assert.equal(response.status, 200);
      assert.deepEqual(
        body.voices.map((voice) => voice.voiceId),
        ["en-US-AriaNeural", "en-US-GuyNeural"]
      );
      assert.equal(body.voices[0].gender, "female");
      assert.equal(body.voices[1].gender, "male");
      assert.ok(body.voices.every((voice) => voice.provider === "azure"));
      assert.equal(
        requests[0].url,
        "https://eastus.tts.speech.microsoft.com/cognitiveservices/voices/list"
      );
      assert.equal(
        requests[0].options.headers["Ocp-Apim-Subscription-Key"],
        "test-key"
      );
    }
  );
});

test("reports a healthy backend and missing Azure settings without exposing secrets", async () => {
  await withServer(
    { env: { AZURE_SPEECH_KEY: "", AZURE_SPEECH_REGION: "" } },
    async (baseUrl) => {
      const response = await fetch(`${baseUrl}/api/health`);
      const body = await response.json();

      assert.equal(response.status, 200);
      assert.equal(body.status, "ok");
      assert.equal(body.azureConfigured, false);
      assert.deepEqual(body.missingConfiguration, [
        "AZURE_SPEECH_KEY",
        "AZURE_SPEECH_REGION",
      ]);
    }
  );
});

test("returns Azure MP3 audio and safely escapes Tamil text in SSML", async () => {
  const azureRequests = [];
  const voiceListRequests = [];
  const expectedAudio = Buffer.from([73, 68, 51, 1, 2, 3]);

  await withServer(
    {
      env: {
        AZURE_SPEECH_KEY: "test-key",
        AZURE_SPEECH_REGION: "eastus",
      },
      fetchImpl: async (url, options) => {
        if (url.endsWith("/voices/list")) {
          voiceListRequests.push({ url, options });
          return azureVoiceListResponse();
        }
        azureRequests.push({ url, options });
        return new Response(expectedAudio, {
          status: 200,
          headers: { "Content-Type": "audio/mpeg" },
        });
      },
    },
    async (baseUrl) => {
      const requests = [
        { ...validPayload, voice: "ta-IN-PallaviNeural" },
        { ...validPayload, voice: "ta-IN-ValluvarNeural" },
        {
          text: "Good morning.",
          voice: "en-US-AriaNeural",
          language: "en-US",
        },
      ];

      for (const payload of requests) {
        const response = await fetch(`${baseUrl}/api/speech/synthesize`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            ...payload,
            text: payload.language === "en-US"
              ? payload.text
              : "வணக்கம் & <சோதனை>",
          }),
        });

        assert.equal(response.status, 200);
        assert.equal(response.headers.get("content-type"), "audio/mpeg");
        assert.deepEqual(
          Buffer.from(await response.arrayBuffer()),
          expectedAudio
        );
      }

      assert.equal(azureRequests.length, 3);
      assert.equal(voiceListRequests.length, 1);
      assert.match(
        azureRequests[0].url,
        /eastus\.tts\.speech\.microsoft\.com/
      );
      assert.equal(
        azureRequests[0].options.headers["Ocp-Apim-Subscription-Key"],
        "test-key"
      );
      assert.equal(azureRequests[0].options.method, "POST");
      assert.equal(
        azureRequests[0].options.headers["Content-Type"],
        "application/ssml+xml"
      );
      assert.equal(
        azureRequests[0].options.headers["X-Microsoft-OutputFormat"],
        "audio-24khz-48kbitrate-mono-mp3"
      );
      assert.match(
        azureRequests[0].options.body,
        /xml:lang="ta-IN"><voice name="ta-IN-PallaviNeural"/
      );
      assert.match(azureRequests[1].options.body, /ta-IN-ValluvarNeural/);
      assert.match(
        azureRequests[0].options.body,
        /வணக்கம் &amp; &lt;சோதனை&gt;/
      );
      assert.match(
        azureRequests[2].options.body,
        /xml:lang="en-US"><voice name="en-US-AriaNeural"/
      );
    }
  );
});

test("reports missing Azure credentials without exposing secrets", async () => {
  await withServer(
    { env: { AZURE_SPEECH_KEY: "", AZURE_SPEECH_REGION: "" } },
    async (baseUrl) => {
      const response = await fetch(`${baseUrl}/api/speech/synthesize`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(validPayload),
      });

      assert.equal(response.status, 503);
      assert.match((await response.json()).error, /AZURE_SPEECH_KEY/);
    }
  );
});

test("reports a missing Azure region before contacting Azure", async () => {
  let azureCalled = false;
  await withServer(
    {
      env: { AZURE_SPEECH_KEY: "test-key", AZURE_SPEECH_REGION: "" },
      fetchImpl: async () => {
        azureCalled = true;
        return new Response();
      },
    },
    async (baseUrl) => {
      const response = await fetch(`${baseUrl}/api/speech/synthesize`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(validPayload),
      });

      assert.equal(response.status, 503);
      assert.match((await response.json()).error, /AZURE_SPEECH_REGION/);
      assert.equal(azureCalled, false);
    }
  );
});

test("reports Azure's authentication error and redacts any echoed key", async () => {
  await withServer(
    {
      env: {
        AZURE_SPEECH_KEY: "test-key",
        AZURE_SPEECH_REGION: "eastus",
      },
      fetchImpl: async (url) =>
        url.endsWith("/voices/list")
          ? azureVoiceListResponse()
          : new Response(
          JSON.stringify({
            error: {
              code: "Unauthorized",
              message: "Invalid subscription key test-key.",
            },
          }),
          {
            status: 401,
            headers: { "Content-Type": "application/json" },
          }
        ),
    },
    async (baseUrl) => {
      const response = await fetch(`${baseUrl}/api/speech/synthesize`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(validPayload),
      });

      assert.equal(response.status, 502);
      const responseBody = await response.json();
      assert.equal(responseBody.upstreamStatus, 401);
      assert.match(responseBody.error, /authentication failed/i);
      assert.match(responseBody.error, /Unauthorized: Invalid subscription key/i);
      assert.doesNotMatch(responseBody.error, /test-key/i);
    }
  );
});

test("explains an invalid Azure region using the upstream error detail", async () => {
  await withServer(
    {
      env: {
        AZURE_SPEECH_KEY: "test-key",
        AZURE_SPEECH_REGION: "wrongregion",
      },
      fetchImpl: async () =>
        new Response("<Error><Message>Region endpoint not found.</Message></Error>", {
          status: 404,
          headers: { "Content-Type": "application/xml" },
        }),
    },
    async (baseUrl) => {
      const response = await fetch(`${baseUrl}/api/speech/synthesize`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(validPayload),
      });

      const responseBody = await response.json();
      assert.equal(response.status, 502);
      assert.equal(responseBody.upstreamStatus, 404);
      assert.match(responseBody.error, /AZURE_SPEECH_REGION/);
      assert.match(responseBody.error, /Region endpoint not found/);
    }
  );
});

test("reports Azure network failures without exposing request credentials", async () => {
  await withServer(
    {
      env: {
        AZURE_SPEECH_KEY: "test-key",
        AZURE_SPEECH_REGION: "eastus",
      },
      fetchImpl: async () => {
        throw new Error("DNS lookup failed for endpoint with test-key");
      },
    },
    async (baseUrl) => {
      const response = await fetch(`${baseUrl}/api/speech/synthesize`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(validPayload),
      });

      assert.equal(response.status, 502);
      const responseBody = await response.text();
      assert.match(responseBody, /Unable to reach Azure Speech/);
      assert.match(responseBody, /DNS lookup failed for endpoint/);
      assert.doesNotMatch(responseBody, /test-key/i);
    }
  );
});
