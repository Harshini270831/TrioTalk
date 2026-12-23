import { useState, useEffect, useRef, useCallback, useId } from "react";
import { createPortal } from "react-dom";

import "./App.css";

const languages = [
  { code: "ar", name: "Arabic", nativeName: "العربية" },
  { code: "bn", name: "Bengali", nativeName: "বাংলা" },
  { code: "zh", name: "Chinese", nativeName: "中文（简体）" },
  { code: "en", name: "English", nativeName: "English" },
  { code: "fr", name: "French", nativeName: "Français" },
  { code: "de", name: "German", nativeName: "Deutsch" },
  { code: "gu", name: "Gujarati", nativeName: "ગુજરાતી" },
  { code: "hi", name: "Hindi", nativeName: "हिन्दी" },
  { code: "it", name: "Italian", nativeName: "Italiano" },
  { code: "ja", name: "Japanese", nativeName: "日本語" },
  { code: "kn", name: "Kannada", nativeName: "ಕನ್ನಡ" },
  { code: "ko", name: "Korean", nativeName: "한국어" },
  { code: "ml", name: "Malayalam", nativeName: "മലയാളം" },
  { code: "mr", name: "Marathi", nativeName: "मराठी" },
  { code: "pt", name: "Portuguese", nativeName: "Português" },
  { code: "pa", name: "Punjabi", nativeName: "ਪੰਜਾਬੀ" },
  { code: "ru", name: "Russian", nativeName: "Русский" },
  { code: "es", name: "Spanish", nativeName: "Español" },
  { code: "ta", name: "Tamil", nativeName: "தமிழ்" },
  { code: "te", name: "Telugu", nativeName: "తెలుగు" },
  { code: "th", name: "Thai", nativeName: "ไทย" },
  { code: "ur", name: "Urdu", nativeName: "اردو" },
  { code: "vi", name: "Vietnamese", nativeName: "Tiếng Việt" },
].sort((a, b) => a.name.localeCompare(b.name));

const TrioTalkLogo = ({ width = 48, height = 48, className = "trio-talk-logo-mark" }) => {
  const logoId = useId().replaceAll(":", "");
  const gradientId = `trio-talk-gradient-${logoId}`;
  const globeClipId = `trio-talk-globe-clip-${logoId}`;

  return (
    <svg
      className={className}
      width={width}
      height={height}
      viewBox="0 0 96 96"
      preserveAspectRatio="xMidYMid meet"
      aria-hidden="true"
    >
      <defs>
        <linearGradient id={gradientId} x1="7" y1="82" x2="89" y2="13" gradientUnits="userSpaceOnUse">
          <stop stopColor="#00C8F4" />
          <stop offset="0.42" stopColor="#087FEA" />
          <stop offset="0.72" stopColor="#315FEA" />
          <stop offset="1" stopColor="#873FE6" />
        </linearGradient>
        <clipPath id={globeClipId}>
          <circle cx="48" cy="48" r="28" />
        </clipPath>
      </defs>
      <g fill="none" stroke={`url(#${gradientId})`} strokeLinecap="round" strokeLinejoin="round">
        <path d="M7 40C17 17 32 9 48 9c19 0 33 12 41 30" strokeWidth="3.2" />
      </g>
      <g fill={`url(#${gradientId})`}>
        <circle cx="7" cy="40" r="2.8" />
        <circle cx="89" cy="39" r="2.8" />
      </g>
      <circle cx="48" cy="48" r="28" fill="none" stroke={`url(#${gradientId})`} strokeWidth="2.6" />
      <g
        clipPath={`url(#${globeClipId})`}
        fill="none"
        stroke={`url(#${gradientId})`}
        strokeLinecap="round"
        strokeLinejoin="round"
        opacity="0.82"
      >
        <path d="M48 20v56" strokeWidth="1.35" />
        <path d="M48 20c-12 8-18 17-18 28s6 20 18 28" strokeWidth="1.35" />
        <path d="M48 20c12 8 18 17 18 28s-6 20-18 28" strokeWidth="1.35" />
        <path d="M21 37c14 6 40 6 54 0" strokeWidth="1.35" />
        <path d="M20 48h56" strokeWidth="1.35" />
        <path d="M21 59c14-6 40-6 54 0" strokeWidth="1.35" />
      </g>
      <g fill="none" stroke={`url(#${gradientId})`} strokeLinecap="round" strokeLinejoin="round">
        <path d="M89 56C79 79 64 87 48 87c-18 0-33-11-41-30" strokeWidth="3.2" />
      </g>
      <g fill={`url(#${gradientId})`}>
        <circle cx="89" cy="56" r="2.8" />
        <circle cx="7" cy="57" r="2.8" />
      </g>
    </svg>
  );
};

const TrioTalkBrand = () => (
  <div className="brand">
    <div className="brand-icon" aria-hidden="true">
      <TrioTalkLogo width="100%" height="100%" />
    </div>
    <span>TrioTalk</span>
  </div>
);

const POPULAR_LANGUAGE_CODES = [
  "en", "hi", "ta", "es", "fr", "de", "zh", "ja", "ar", "pt",
];

const uploadDocument = (formData, onProgress) => new Promise((resolve, reject) => {
  const request = new XMLHttpRequest();
  request.open("POST", "/api/translate-document?progress=1");
  request.responseType = "json";
  request.withCredentials = true;
  request.upload.addEventListener("progress", (event) => {
    if (event.lengthComputable) {
      onProgress(event.loaded / event.total);
    }
  });
  request.addEventListener("load", () => {
    const response = request.response || {};
    if (request.status < 200 || request.status >= 300) {
      reject(new Error(response.error || "Document translation failed."));
      return;
    }
    resolve(response);
  });
  request.addEventListener("error", () => {
    reject(new Error("Unable to upload the document."));
  });
  request.send(formData);
});

const wait = (milliseconds) => new Promise((resolve) => {
  window.setTimeout(resolve, milliseconds);
});

const readHistoryResponse = async (response, action) => {
  if (response.status === 204) return {};

  const contentType = response.headers.get("content-type") || "";
  const isJson = contentType.toLowerCase().includes("json");
  if (!response.ok && !isJson) {
    await response.text().catch(() => "");
    throw new Error(
      `${action} failed (HTTP ${response.status}). The history API returned an unexpected response. Check that the backend is running the current code.`
    );
  }
  if (!isJson) {
    await response.text().catch(() => "");
    throw new Error(
      `${action} failed (HTTP ${response.status}). The history API returned an unexpected response.`
    );
  }

  try {
    return await response.json();
  } catch {
    throw new Error(`${action} failed because the history API returned invalid JSON.`);
  }
};

const formatDocumentTimings = (timings) => {
  const stages = [
    ["Text extraction", timings.text_extraction],
    [
      "OCR",
      timings.ocr > 0
        ? `${Number(timings.ocr).toFixed(2)}s`
        : "skipped",
    ],
    ["Translation", timings.translation],
    [
      "Layout",
      timings.reconstruction_seconds ?? timings.reconstruction,
    ],
    [
      "PDF generation",
      timings.pdf_generation_seconds ?? timings.pdf_generation,
    ],
    ["Total", timings.total],
  ];

  return stages
    .filter(([, duration]) => duration !== undefined && duration !== null)
    .map(([name, duration]) =>
      name === "OCR" && typeof duration === "string"
        ? `${name} ${duration}`
        : `${name} ${Number(duration).toFixed(2)}s`
    )
    .join(" · ");
};

function LanguagePicker({
  label,
  value,
  onChange,
    recentLanguages = [],
  disabledLanguage,
}) {
  const [isOpen, setIsOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);
  const [popoverPlacement, setPopoverPlacement] = useState({
    opensUpward: false,
    left: 16,
    top: 20,
    bottom: undefined,
    width: 320,
    maxHeight: 420,
  });

  const pickerRef = useRef(null);
  const popoverRef = useRef(null);
  const searchRef = useRef(null);

  const calculatePopoverPlacement = useCallback(() => {
    const rect = pickerRef.current?.getBoundingClientRect();
    if (!rect) {
      return {
        opensUpward: false,
        left: 16,
        top: 20,
        bottom: undefined,
        width: 320,
        maxHeight: 420,
      };
    }

    const viewportWidth = window.innerWidth;
    const viewportHeight = window.innerHeight;
    const width = Math.min(
      viewportWidth <= 760 ? 340 : 360,
      viewportWidth - 32
    );
    const desiredLeft = label === "To" ? rect.right - width : rect.left;
    const left = Math.max(16, Math.min(desiredLeft, viewportWidth - width - 16));
    const below = Math.max(0, viewportHeight - rect.bottom - 20);
    const above = Math.max(0, rect.top - 20);
    const opensUpward = below < 300 && above > below;
    const availableHeight = opensUpward ? above : below;

    return {
      opensUpward,
      left,
      top: opensUpward ? undefined : rect.bottom + 8,
      bottom: opensUpward ? viewportHeight - rect.top + 8 : undefined,
      width,
      maxHeight: Math.max(90, Math.min(420, availableHeight)),
    };
  }, [label]);

  const normalizedQuery = query.trim().toLocaleLowerCase();

  const matchingLanguages = languages.filter((language) =>
    `${language.name} ${language.nativeName} ${language.code}`
      .toLocaleLowerCase()
      .includes(normalizedQuery)
  );

  const popularLanguages = POPULAR_LANGUAGE_CODES
    .map((code) => languages.find((language) => language.code === code))
    .filter(Boolean);

  const recent = recentLanguages
    .map((name) => languages.find((language) => language.name === name))
    .filter(
      (language) =>
        language &&
        !POPULAR_LANGUAGE_CODES.includes(language.code)
    );

  const featuredCodes = new Set([
    ...POPULAR_LANGUAGE_CODES,
    ...recent.map((language) => language.code),
  ]);

  const languageSections = normalizedQuery
    ? [{ title: "Search results", items: matchingLanguages }]
    : [
        { title: "Popular", items: popularLanguages },
        ...(recent.length
          ? [{ title: "Recently used", items: recent }]
          : []),
        {
          title: "All languages",
          items: languages.filter(
            (language) => !featuredCodes.has(language.code)
          ),
        },
      ];

  const visibleLanguages = languageSections.flatMap(
    (section) => section.items
  );

  useEffect(() => {
    if (isOpen) searchRef.current?.focus();
  }, [isOpen]);

  useEffect(() => {
    if (!isOpen) return undefined;

    const updatePlacement = () => {
      setPopoverPlacement(calculatePopoverPlacement());
    };

    updatePlacement();
    window.addEventListener("resize", updatePlacement);
    window.addEventListener("scroll", updatePlacement, true);
    return () => {
      window.removeEventListener("resize", updatePlacement);
      window.removeEventListener("scroll", updatePlacement, true);
    };
  }, [calculatePopoverPlacement, isOpen]);

  useEffect(() => {
    if (!isOpen) return undefined;

    const handleOutsidePointer = (event) => {
      if (
        !pickerRef.current?.contains(event.target)
        && !popoverRef.current?.contains(event.target)
      ) {
        setIsOpen(false);
      }
    };

    document.addEventListener("pointerdown", handleOutsidePointer);

    return () =>
      document.removeEventListener(
        "pointerdown",
        handleOutsidePointer
      );
  }, [isOpen]);

  const selectLanguage = (language) => {
    if (language.name === disabledLanguage) return;

    onChange(language.name);
    setQuery("");
    setIsOpen(false);
  };

  const togglePicker = () => {
    if (isOpen) {
      setIsOpen(false);
      return;
    }

    setPopoverPlacement(calculatePopoverPlacement());
    setActiveIndex(0);
    setIsOpen(true);
  };

  const handleSearchKeyDown = (event) => {
    if (event.key === "Escape") {
      setIsOpen(false);
      setQuery("");
    } else if (
      event.key === "ArrowDown" &&
      visibleLanguages.length
    ) {
      event.preventDefault();
      setActiveIndex(
        (index) => (index + 1) % visibleLanguages.length
      );
    } else if (
      event.key === "ArrowUp" &&
      visibleLanguages.length
    ) {
      event.preventDefault();
      setActiveIndex(
        (index) =>
          (index - 1 + visibleLanguages.length) %
          visibleLanguages.length
      );
    } else if (
      event.key === "Enter" &&
      visibleLanguages[activeIndex]
    ) {
      event.preventDefault();
      selectLanguage(visibleLanguages[activeIndex]);
    }
  };

  const selectedLanguage = languages.find(
    (language) => language.name === value
  );

  return (
    <div className="language-field" ref={pickerRef}>
      <span className="language-field-label">{label}</span>

      <button
        type="button"
        className="language-picker-trigger"
        aria-haspopup="listbox"
        aria-expanded={isOpen}
        aria-label={`${label} language: ${value}. Choose language`}
        onClick={togglePicker}
      >
        <span className="language-picker-value">
          <strong>{value}</strong>

          {selectedLanguage && (
            <span className="language-native-inline">
              {selectedLanguage.nativeName}
            </span>
          )}
        </span>

        <span
          className="language-picker-chevron"
          aria-hidden="true"
        >
          ⌄
        </span>
      </button>

      {isOpen && createPortal(
        <div
          ref={popoverRef}
          className="language-picker-popover"
          style={{
            left: `${popoverPlacement.left}px`,
            top: popoverPlacement.opensUpward
              ? undefined
              : `${popoverPlacement.top}px`,
            bottom: popoverPlacement.opensUpward
              ? `${popoverPlacement.bottom}px`
              : undefined,
            width: `${popoverPlacement.width}px`,
            maxHeight: `${popoverPlacement.maxHeight}px`,
          }}
        >
          <label className="language-search">
            <span aria-hidden="true">⌕</span>

            <input
              ref={searchRef}
              type="search"
              value={query}
              placeholder="Search languages..."
              role="combobox"
              aria-autocomplete="list"
              aria-expanded="true"
              aria-label={`Search ${label.toLowerCase()} languages`}
              aria-controls={`${label.toLowerCase()}-language-options`}
              aria-activedescendant={
                visibleLanguages[activeIndex]
                  ? `${label.toLowerCase()}-${visibleLanguages[activeIndex].code}-option`
                  : undefined
              }
              onChange={(event) => {
                setQuery(event.target.value);
                setActiveIndex(0);
              }}
              onKeyDown={handleSearchKeyDown}
            />

            <kbd>ESC</kbd>
          </label>

          <div
            className="language-picker-options"
            id={`${label.toLowerCase()}-language-options`}
            role="listbox"
            aria-label={`${label} languages`}
          >
            {languageSections.map((section) =>
              section.items.length ? (
                <div
                  className="language-option-section"
                  key={section.title}
                >
                  <span className="language-section-title">
                    {section.title}
                  </span>

                  {section.items.map((language) => {
                    const isDisabled =
                      language.name === disabledLanguage;

                    const isActive =
                      visibleLanguages[activeIndex]?.code ===
                      language.code;

                    return (
                      <button
                        key={language.code}
                        id={`${label.toLowerCase()}-${language.code}-option`}
                        type="button"
                        role="option"
                        aria-selected={value === language.name}
                        className={`language-option ${
                          isActive ? "keyboard-active" : ""
                        }`}
                        disabled={isDisabled}
                        onMouseEnter={() =>
                          setActiveIndex(
                            visibleLanguages.findIndex(
                              (item) => item.code === language.code
                            )
                          )
                        }
                        onClick={() => selectLanguage(language)}
                      >
                        <span>
                          <strong>{language.name}</strong>
                          <small>{language.nativeName}</small>
                        </span>

                        <span className="language-option-code">
                          {language.code}
                        </span>
                      </button>
                    );
                  })}
                </div>
              ) : null
            )}

            {!visibleLanguages.length && (
              <p className="language-no-results">
                No matching supported languages found.
              </p>
            )}
          </div>

          <p className="language-provider-note">
            Translated locally with TrioTalk's offline NLLB model
          </p>
        </div>,
        document.body
      )}
    </div>
  );
}

const VoiceWave = ({ active }) => (
  <div className={`voice-wave ${active ? "active" : ""}`}>
    <span></span>
    <span></span>
    <span></span>
    <span></span>
    <span></span>
    <span></span>
  </div>
);

const AUDIO_MIME_BY_EXTENSION = {
  mp3: "audio/mpeg",
  wav: "audio/wav",
  ogg: "audio/ogg",
  oga: "audio/ogg",
  m4a: "audio/mp4",
  mp4: "audio/mp4",
  aac: "audio/aac",
  flac: "audio/flac",
  webm: "audio/webm",
};

async function getSpeechApiError(response) {
  const body = await response.text();
  if (!body.trim()) {
    return `Speech API failed (HTTP ${response.status}) without an error body.`;
  }

  try {
    const parsed = JSON.parse(body);
    if (typeof parsed.error === "string" && parsed.error.trim()) {
      return parsed.error;
    }
    if (typeof parsed.message === "string" && parsed.message.trim()) {
      return parsed.message;
    }
  } catch {
    // Non-JSON proxy and backend responses are handled as readable text below.
  }

  const readableBody = body
    .replace(/<script\b[^>]*>[\s\S]*?<\/script>/gi, " ")
    .replace(/<style\b[^>]*>[\s\S]*?<\/style>/gi, " ")
    .replace(/<[^>]*>/g, " ")
    .replace(/&nbsp;/gi, " ")
    .replace(/&amp;/gi, "&")
    .replace(/&lt;/gi, "<")
    .replace(/&gt;/gi, ">")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, 600);

  return readableBody
    ? `Speech API failed (HTTP ${response.status}): ${readableBody}`
    : `Speech API failed (HTTP ${response.status}) with a non-JSON response.`;
}

function App() {
  const [theme, setTheme] = useState("dark");
  const [showPassword, setShowPassword] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [emailError, setEmailError] = useState("");
  const [passwordError, setPasswordError] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [isLoggedIn, setIsLoggedIn] = useState(false);

  const [sourceLanguage, setSourceLanguage] = useState("English");
  const [targetLanguage, setTargetLanguage] = useState("Tamil");
  const [voiceGender, setVoiceGender] = useState("Female");
  const [englishAccent, setEnglishAccent] = useState("Indian");
  const [documentFile, setDocumentFile] = useState(null);
const [documentSourceLanguage, setDocumentSourceLanguage] = useState("English");
const [documentTargetLanguage, setDocumentTargetLanguage] = useState("Tamil");
const [isDocumentTranslating, setIsDocumentTranslating] = useState(false);
const [documentError, setDocumentError] = useState("");
const [documentProgress, setDocumentProgress] = useState(null);
  const [recentLanguages, setRecentLanguages] = useState(() => {
    try {
      return JSON.parse(
        localStorage.getItem("recentLanguages")
      ) || [];
    } catch {
      return [];
    }
  });

  const [text, setText] = useState("");
  const [translatedText, setTranslatedText] = useState("");
  const [isTranslating, setIsTranslating] = useState(false);
  const [detectedLanguage, setDetectedLanguage] = useState("");
  const [totalTranslations, setTotalTranslations] = useState(0);
  const [isFullscreen, setIsFullscreen] = useState(false);

  const translatorCardRef = useRef(null);
  const sourceTextInputRef = useRef(null);
  const listeningSessionRef = useRef(null);
  const audioInputRef = useRef(null);
  const audioElementRef = useRef(null);
  const audioUrlRef = useRef("");
  const generatedAudioRef = useRef(null);
  const isGeneratingSpeechRef = useRef(false);
  const generatedAudioUrlRef = useRef("");
  const generatedSpeechTypeRef = useRef(null);
  const activeSpeechTypeRef = useRef(null);
  const generatedSpeechRequestRef = useRef(null);
  const generatedAudioIsPreviewRef = useRef(false);


  const [isListening, setIsListening] = useState(false);
  const [isTranscribing, setIsTranscribing] = useState(false);
  const [isInputSpeechPlaying, setIsInputSpeechPlaying] = useState(false);
  const [isOutputSpeechPlaying, setIsOutputSpeechPlaying] = useState(false);
  const [isPreviewingVoice, setIsPreviewingVoice] = useState(false);
  const [isGeneratingSpeech, setIsGeneratingSpeech] = useState(false);
  const [speechGenerationType, setSpeechGenerationType] = useState(null);
  const [generatedAudioUrl, setGeneratedAudioUrl] = useState("");
  const [generatedSpeechLanguage, setGeneratedSpeechLanguage] = useState(targetLanguage);
  const [voiceError, setVoiceError] = useState("");
  const [audioFile, setAudioFile] = useState(null);
  const [audioUrl, setAudioUrl] = useState("");
  const [isAudioPlaying, setIsAudioPlaying] = useState(false);
  const [audioError, setAudioError] = useState("");

  const [toast, setToast] = useState("");
  const [toastType, setToastType] = useState("success");
  const toastTimerRef = useRef(null);

const [history, setHistory] = useState([]);
const [deletingHistoryIds, setDeletingHistoryIds] = useState(() => new Set());
const historyDeleteRequestsRef = useRef(new Set());
const [expandedHistorySourceIds, setExpandedHistorySourceIds] = useState(
  () => new Set()
);

  const [showClearConfirmation, setShowClearConfirmation] =
    useState(false);

  const showToast = useCallback((message, type = "success") => {
    setToast(message);
    setToastType(type);

    clearTimeout(toastTimerRef.current);

    toastTimerRef.current = setTimeout(() => {
      setToast("");
    }, 3000);
  }, []);

  const rememberLanguage = useCallback(
    (languageName) => {
      const updatedLanguages = [
        languageName,
        ...recentLanguages.filter(
          (language) => language !== languageName
        ),
      ].slice(0, 5);

      setRecentLanguages(updatedLanguages);

      try {
        localStorage.setItem(
          "recentLanguages",
          JSON.stringify(updatedLanguages)
        );
      } catch {
        showToast(
          "Recent languages could not be saved.",
          "error"
        );
      }
    },
    [recentLanguages, showToast]
  );

  useEffect(
    () => () => {
      const session = listeningSessionRef.current;
      if (session) {
        session.cancelled = true;
        session.stream?.getTracks().forEach((track) => track.stop());
        if (session.recorder && session.recorder.state !== "inactive") {
          session.recorder.stop();
        }
        listeningSessionRef.current = null;
      }
      audioElementRef.current?.pause();
      generatedAudioRef.current?.pause();
      if (audioUrlRef.current) URL.revokeObjectURL(audioUrlRef.current);
      if (generatedAudioUrlRef.current) URL.revokeObjectURL(generatedAudioUrlRef.current);
      if (toastTimerRef.current) clearTimeout(toastTimerRef.current);
    },
    []
  );
useEffect(() => {
  if (!isLoggedIn) {
    setHistory([]);
    return;
  }

  const loadHistory = async () => {
    try {
      const response = await fetch("/api/history", {
        method: "GET",
        credentials: "include",
        cache: "no-store",
      });

      const data = await readHistoryResponse(response, "Could not load history");

      if (!response.ok) {
        throw new Error(data.error || "Could not load history.");
      }

      const formattedHistory = (data.history || []).map((item) => ({
        id: item.id,
        text: item.original_text || "",
        translatedText: item.translated_text || "",
        sourceLanguage: item.source_language,
        targetLanguage: item.target_language,
        date: new Date(item.created_at).toLocaleString(),
      }));

      setHistory(formattedHistory);
    } catch (error) {
      console.error("History loading error:", error);
    }
  };

  loadHistory();
}, [isLoggedIn, totalTranslations]);
 // TEXT INPUT HANDLING

const handleTextChange = (value) => {
  setText(value);
  setTranslatedText("");
  setDetectedLanguage("");
};

const restoreHistoryEntry = (item) => {
  setSourceLanguage(item.sourceLanguage);
  setTargetLanguage(item.targetLanguage);
  handleTextChange(item.text);
  sourceTextInputRef.current?.scrollIntoView({
    behavior: "smooth",
    block: "center",
  });
  sourceTextInputRef.current?.focus({ preventScroll: true });
};

const selectHistorySource = (item) => {
  restoreHistoryEntry(item);
  setExpandedHistorySourceIds((currentIds) => {
    const nextIds = new Set(currentIds);
    if (nextIds.has(item.id)) {
      nextIds.delete(item.id);
    } else {
      nextIds.add(item.id);
    }
    return nextIds;
  });
};
  // LOCAL TEXT-TO-SPEECH USING THE FLASK MMS-TTS ENDPOINT

  const stopSpeech = useCallback(() => {
    activeSpeechTypeRef.current = null;
    if (generatedAudioRef.current) {
      generatedAudioRef.current.pause();
      generatedAudioRef.current.currentTime = 0;
    }
    setIsInputSpeechPlaying(false);
    setIsOutputSpeechPlaying(false);
    setIsPreviewingVoice(false);
  }, []);

  const synthesizeLocalSpeech = useCallback(async (
    content,
    language,
    isPreview = false,
    speechType = "output"
  ) => {
    if (!content || !content.trim()) {
      showToast("Please enter text to listen.", "warning");
      return;
    }

    if (isGeneratingSpeechRef.current) return;

    isGeneratingSpeechRef.current = true;
    stopSpeech();
    setVoiceError("");
    setIsGeneratingSpeech(true);
    setSpeechGenerationType(speechType);
    setIsPreviewingVoice(isPreview);
    setIsInputSpeechPlaying(false);
    setIsOutputSpeechPlaying(false);

    try {
      if (generatedAudioRef.current) {
        generatedAudioRef.current.pause();
        generatedAudioRef.current.removeAttribute("src");
        generatedAudioRef.current.load();
      }

      const previousAudioUrl = generatedAudioUrlRef.current;
      generatedAudioUrlRef.current = "";
      generatedSpeechTypeRef.current = null;
      generatedSpeechRequestRef.current = null;
      if (previousAudioUrl) URL.revokeObjectURL(previousAudioUrl);

      const response = await fetch("/api/tts", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          text: content.trim(),
          language,
          gender: voiceGender,
          accent: englishAccent,
        }),
      });

      if (!response.ok) {
        throw new Error(await getSpeechApiError(response));
      }

      const audioBlob = await response.blob();
      if (!audioBlob.size) throw new Error("The TTS service returned an empty audio file.");

      const nextUrl = URL.createObjectURL(audioBlob);
      generatedAudioUrlRef.current = nextUrl;
      generatedSpeechTypeRef.current = speechType;
      generatedSpeechRequestRef.current = {
        text: content.trim(),
        language,
        gender: voiceGender,
        accent: englishAccent,
        speechType,
      };
      generatedAudioIsPreviewRef.current = isPreview;
      setGeneratedSpeechLanguage(language);
      setGeneratedAudioUrl(nextUrl);
      showToast(isPreview ? "Voice preview generated." : "Speech generated successfully.");
    } catch (error) {
      activeSpeechTypeRef.current = null;
      setIsInputSpeechPlaying(false);
      setIsOutputSpeechPlaying(false);
      setVoiceError(error instanceof Error ? error.message : "Speech generation failed.");
      setIsPreviewingVoice(false);
      showToast(error instanceof Error ? error.message : "Speech generation failed.", "error");
    } finally {
      isGeneratingSpeechRef.current = false;
      setIsGeneratingSpeech(false);
      setSpeechGenerationType(null);
    }
  }, [showToast, stopSpeech, voiceGender, englishAccent]);

  useEffect(() => {
    if (!generatedAudioUrl || generatedAudioUrlRef.current !== generatedAudioUrl) return;
    const audio = generatedAudioRef.current;
    if (!audio) return;

    audio.load();
    audio.play().catch((error) => {
      if (generatedAudioUrlRef.current !== generatedAudioUrl) return;
      activeSpeechTypeRef.current = null;
      setIsInputSpeechPlaying(false);
      setIsOutputSpeechPlaying(false);
      setIsPreviewingVoice(false);
      if (error?.name === "NotAllowedError") {
        showToast("Speech is ready. Press Play in the audio player to start playback.", "warning");
      } else {
        setVoiceError("Speech was generated, but the audio could not be played.");
      }
    });
  }, [generatedAudioUrl, showToast]);

  const previewSelectedVoice = () => {
    const previewText = translatedText.trim() || text.trim();
    if (!previewText) {
      showToast("Translate or enter some text before previewing speech.", "warning");
      return;
    }
    synthesizeLocalSpeech(previewText, targetLanguage, true, "preview");
  };

  const stopVoicePreview = () => stopSpeech();
  const handleDocumentFileChange = (event) => {
  const file = event.target.files?.[0];
  if (!file) return;

  const extension = file.name.split(".").pop()?.toLowerCase();

  if (!["pdf", "docx", "pptx"].includes(extension)) {
    setDocumentError("Please upload a PDF, DOCX, or PPTX file.");
    setDocumentFile(null);
    event.target.value = "";
    return;
  }

  if (file.size > 25 * 1024 * 1024) {
    setDocumentError("File size must be below 25 MB.");
    setDocumentFile(null);
    event.target.value = "";
    return;
  }

  setDocumentFile(file);
  setDocumentError("");
};
const translateDocument = async () => {
  if (!documentFile) {
    setDocumentError("Please choose a document first.");
    return;
  }

  if (isDocumentTranslating) return;

  setIsDocumentTranslating(true);
  setDocumentError("");
  setDocumentProgress({
    stage: "uploading",
    progress: 0,
    pages_completed: 0,
    total_pages: 0,
  });

  try {
    const formData = new FormData();
    formData.append("file", documentFile, documentFile.name);
    formData.append("source_language", documentSourceLanguage);
    formData.append("target_language", documentTargetLanguage);

    const job = await uploadDocument(formData, (ratio) => {
      setDocumentProgress({
        stage: "uploading",
        progress: ratio * 5,
        pages_completed: 0,
        total_pages: 0,
      });
    });

    if (!job.status_url || !job.download_url) {
      throw new Error("The document translation job could not be started.");
    }

    let status;
    do {
      const statusResponse = await fetch(job.status_url);
      const statusData = await statusResponse.json().catch(() => ({}));
      if (!statusResponse.ok) {
        throw new Error(
          statusData.error || "Unable to check translation progress."
        );
      }

      status = statusData;
      setDocumentProgress({
        ...status,
        progress: Math.max(
          5,
          Math.min(100, 5 + 0.95 * (status.progress || 0))
        ),
      });
      if (status.status === "failed") {
        throw new Error(status.error || "Document translation failed.");
      }
      if (status.status !== "completed") {
        await wait(800);
      }
    } while (status.status !== "completed");

    const response = await fetch(job.download_url);
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(data.error || "Unable to download translated document.");
    }

    const blob = await response.blob();
    const downloadUrl = URL.createObjectURL(blob);
    const link = document.createElement("a");

    link.href = downloadUrl;
    link.download = `translated_${documentFile.name}`;
    document.body.appendChild(link);
    link.click();
    link.remove();

    window.setTimeout(() => URL.revokeObjectURL(downloadUrl), 1000);
    setDocumentProgress({
      ...status,
      stage: "completed",
      progress: 100,
    });
    showToast("Document translated successfully.");
  } catch (error) {
    setDocumentProgress((progress) => ({
      ...progress,
      stage: "failed",
    }));
    setDocumentError(
      error instanceof Error ? error.message : "Document translation failed."
    );
  } finally {
    setIsDocumentTranslating(false);
  }
};

  const handleAudioFileChange = (event) => {
    const file = event.target.files?.[0];
    if (!file) return;

    const extension = file.name.split(".").pop()?.toLowerCase() || "";
    const candidateMimes = [
      file.type,
      AUDIO_MIME_BY_EXTENSION[extension],
    ].filter(Boolean);
    const audioProbe = document.createElement("audio");
    const isSupported = candidateMimes.some(
      (mime) => {
        const support = audioProbe.canPlayType(mime);
        return support === "maybe" || support === "probably";
      }
    );

    if (!isSupported) {
      setAudioError(
        "This audio format is not supported by your browser. Try MP3, WAV, OGG, or M4A."
      );
      event.target.value = "";
      return;
    }

    audioElementRef.current?.pause();
    if (audioElementRef.current) {
      audioElementRef.current.currentTime = 0;
    }

    if (audioUrlRef.current) {
      URL.revokeObjectURL(audioUrlRef.current);
    }

    const nextUrl = URL.createObjectURL(file);
    audioUrlRef.current = nextUrl;
    setAudioFile(file);
    setAudioUrl(nextUrl);
    setAudioError("");
    setIsAudioPlaying(false);
  };

  const toggleUploadedAudio = async () => {
    const audio = audioElementRef.current;
    if (!audio || !audioUrl) return;

    try {
      if (audio.paused) {
        await audio.play();
      } else {
        audio.pause();
      }
    } catch {
      setAudioError("Unable to play this audio file.");
      setIsAudioPlaying(false);
    }
  };

  const transcribeUploadedAudio = async () => {
    if (!audioFile) {
      showToast("Choose an audio file first.", "warning");
      return;
    }
    if (isTranscribing) return;

    setIsTranscribing(true);
    setAudioError("");
    try {
      const formData = new FormData();
      formData.append("audio", audioFile, audioFile.name);
      formData.append("source_language", sourceLanguage);

      const response = await fetch("/api/transcribe", {
        method: "POST",
        body: formData,
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.error || "Audio transcription failed.");

      const recognized = (data.recognized_text || "").trim();
      if (!recognized) throw new Error("No speech was detected in the uploaded audio.");

      handleTextChange(recognized);
      showToast("Audio transcribed successfully.");
    } catch (error) {
      setAudioError(error instanceof Error ? error.message : "Audio transcription failed.");
    } finally {
      setIsTranscribing(false);
    }
  };

  const removeUploadedAudio = () => {
    audioElementRef.current?.pause();
    if (audioUrlRef.current) {
      URL.revokeObjectURL(audioUrlRef.current);
      audioUrlRef.current = "";
    }

    setAudioFile(null);
    setAudioUrl("");
    setAudioError("");
    setIsAudioPlaying(false);
    if (audioInputRef.current) audioInputRef.current.value = "";
  };

  // MICROPHONE INPUT RECORDED LOCALLY AND TRANSCRIBED BY WHISPER

  const startListening = async () => {
    if (listeningSessionRef.current) return;

    const session = {
      recorder: null,
      stream: null,
      cancelled: false,
      failed: false,
    };
    listeningSessionRef.current = session;
    setIsListening(true);
    let stream;

    try {
      if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
        throw new Error("Audio recording is not supported in this browser.");
      }

      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      session.stream = stream;

      if (listeningSessionRef.current !== session || session.cancelled) {
        stream.getTracks().forEach((track) => track.stop());
        if (listeningSessionRef.current === session) {
          listeningSessionRef.current = null;
        }
        return;
      }

      const mimeType = [
        "audio/webm;codecs=opus",
        "audio/webm",
        "audio/mp4",
      ].find((type) => MediaRecorder.isTypeSupported(type));

      const recorder = mimeType
        ? new MediaRecorder(stream, { mimeType })
        : new MediaRecorder(stream);

      session.recorder = recorder;

      const chunks = [];

      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) chunks.push(event.data);
      };

      recorder.onstop = async () => {
        session.stream?.getTracks().forEach((track) => track.stop());
        if (listeningSessionRef.current === session) {
          listeningSessionRef.current = null;
          setIsListening(false);
        }
        if (session.cancelled || session.failed) return;

        setIsTranscribing(true);
        try {
          const audioBlob = new Blob(chunks, {
            type: recorder.mimeType || "audio/webm",
          });

          if (!audioBlob.size) {
            throw new Error("No audio was recorded.");
          }

          const extension = recorder.mimeType.includes("mp4")
            ? "mp4"
            : "webm";

          const formData = new FormData();
          formData.append("audio", audioBlob, `recording.${extension}`);
          formData.append("source_language", sourceLanguage);

          showToast("Transcribing with local Whisper...");

          const response = await fetch("/api/transcribe", {
            method: "POST",
            body: formData,
          });

          const data = await response.json().catch(() => ({}));

          if (!response.ok) {
            throw new Error(data.error || "Transcription failed.");
          }

          handleTextChange(data.recognized_text || "");
          showToast("Speech recognized successfully!");
        } catch (error) {
          showToast(error.message || "Transcription failed.", "error");
        } finally {
          setIsTranscribing(false);
        }
      };

      recorder.onerror = () => {
        session.failed = true;
        session.stream?.getTracks().forEach((track) => track.stop());
        if (listeningSessionRef.current === session) {
          listeningSessionRef.current = null;
          setIsListening(false);
        }
        showToast("Audio recording failed.", "error");
      };

      recorder.start();
      showToast("Listening... Speak now.");
    } catch (error) {
      stream?.getTracks().forEach((track) => track.stop());
      if (listeningSessionRef.current === session) {
        listeningSessionRef.current = null;
        setIsListening(false);
      }
      if (session.cancelled) return;
      showToast(error.message || "Microphone access failed.", "error");
    }
  };

  const stopListening = useCallback(() => {
    const session = listeningSessionRef.current;
    if (!session) return;

    listeningSessionRef.current = null;
    setIsListening(false);

    if (!session.recorder) {
      session.cancelled = true;
      session.stream?.getTracks().forEach((track) => track.stop());
      return;
    }

    if (session.recorder.state !== "inactive") {
      session.recorder.stop();
    }
    session.stream?.getTracks().forEach((track) => track.stop());
  }, []);

  const toggleListening = () => {
    if (listeningSessionRef.current) {
      stopListening();
    } else {
      startListening();
    }
  };

  const toggleSpeechPlayback = (speechType, content, language) => {
    const isCurrentTypePlaying = speechType === "input"
      ? isInputSpeechPlaying
      : isOutputSpeechPlaying;

    if (isCurrentTypePlaying && activeSpeechTypeRef.current === speechType) {
      stopSpeech();
      return;
    }

    const request = {
      text: content.trim(),
      language,
      gender: voiceGender,
      accent: englishAccent,
      speechType,
    };
    const previousRequest = generatedSpeechRequestRef.current;
    const audio = generatedAudioRef.current;

    if (
      audio &&
      generatedAudioUrlRef.current &&
      previousRequest &&
      Object.keys(request).every((key) => request[key] === previousRequest[key])
    ) {
      stopSpeech();
      activeSpeechTypeRef.current = speechType;
      audio.play().catch((error) => {
        activeSpeechTypeRef.current = null;
        setIsInputSpeechPlaying(false);
        setIsOutputSpeechPlaying(false);
        if (error?.name === "NotAllowedError") {
          showToast("Speech is ready. Press Play in the audio player to start playback.", "warning");
        } else {
          setVoiceError("Speech was generated, but the audio could not be played.");
        }
      });
      return;
    }

    synthesizeLocalSpeech(content, language, false, speechType);
  };

  const toggleSourceSpeech = () => {
    toggleSpeechPlayback("input", text, sourceLanguage);
  };

  const toggleOutputSpeech = () => {
    toggleSpeechPlayback("output", translatedText, targetLanguage);
  };

  // LOGIN
const handleLogin = async (event) => {
  event.preventDefault();

  setEmailError("");
  setPasswordError("");

  if (!email.trim()) {
    setEmailError("Email address is required");
    return;
  }

  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) {
    setEmailError("Enter a valid email address");
    return;
  }

  if (!password.trim()) {
    setPasswordError("Password is required");
    return;
  }

  setIsLoading(true);

  try {
    const response = await fetch("/api/auth/login", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      credentials: "include",
      body: JSON.stringify({
        email: email.trim(),
        password: password,
      }),
    });

    const data = await response.json();

    if (!response.ok) {
      throw new Error(data.error || "Login failed.");
    }

    setIsLoggedIn(true);
    showToast("Welcome to TrioTalk!", "success");

  } catch (error) {
    console.error("Login error:", error);
    setPasswordError(error.message || "Could not connect to server.");
  } finally {
    setIsLoading(false);
  }
};
  // LOGOUT
const handleLogout = async () => {
  try {
    await fetch("/api/auth/logout", {
      method: "POST",
      credentials: "include",
    });
  } catch (error) {
    console.error("Logout error:", error);
  }

  stopSpeech();
  stopListening();

  setIsLoggedIn(false);
  setEmail("");
  setPassword("");
  setText("");
  setTranslatedText("");
  setEmailError("");
  setPasswordError("");
  setDetectedLanguage("");
  setTotalTranslations(0);
};
  // SWAP LANGUAGES

  const handleSwapLanguages = () => {
    stopSpeech();
    ;
    setSourceLanguage(targetLanguage);
    setTargetLanguage(sourceLanguage);
    setText("");
    setTranslatedText("");
    setDetectedLanguage("");

    showToast("Languages swapped!");
  };

  // TRANSLATION

  const handleTranslate = useCallback(async () => {
    if (!text.trim()) {
      setTranslatedText("");
      showToast("Please enter text to translate.", "warning");
      return;
    }

    if (isTranslating) return;

    const sourceForRequest = sourceLanguage;

    setIsTranslating(true);
    setTranslatedText("");

    try {
      const response = await fetch(
        "/api/translate",
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            text,
            source_language: sourceForRequest,
            target_language: targetLanguage,
          }),
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.error || "Translation failed.");
      }

      setTranslatedText(data.translated_text);
      setTotalTranslations((count) => count + 1);

      showToast(
        "Translation completed successfully!",
        "success"
      );
    } catch (error) {
      console.error("Translation error:", error);

      showToast(
        error.message ||
          "Could not connect to translation server.",
        "error"
      );
    } finally {
      setIsTranslating(false);
    }
  }, [
    isTranslating,
    showToast,
    text,
    sourceLanguage,
    targetLanguage,
  ]);

  const handleTranslateRef = useRef(handleTranslate);

  useEffect(() => {
    handleTranslateRef.current = handleTranslate;
  }, [handleTranslate]);

  // PASTE TEXT

  const pasteText = async () => {
    try {
      const clipboardText =
        await navigator.clipboard.readText();

      handleTextChange(clipboardText);

      showToast("Text pasted successfully!");
    } catch {
      showToast(
        "Unable to access clipboard. Please allow permission.",
        "error"
      );
    }
  };

  // CLEAR TEXT

  const clearText = () => {
    stopSpeech();
    stopListening();

    setText("");
    setTranslatedText("");
    setDetectedLanguage("");

    showToast("Text cleared successfully!");
  };

  // DELETE HISTORY ITEM

  const deleteHistoryItem = async (id) => {
    if (historyDeleteRequestsRef.current.has(id)) return;

    historyDeleteRequestsRef.current.add(id);
    setDeletingHistoryIds((currentIds) => new Set(currentIds).add(id));
    try {
      const response = await fetch(`/api/history/${encodeURIComponent(id)}`, {
        method: "DELETE",
        credentials: "include",
      });
      const data = await readHistoryResponse(
        response,
        "Could not delete history entry"
      );
      if (!response.ok) {
        throw new Error(data.error || "Could not delete history entry.");
      }

      setHistory((currentHistory) =>
        currentHistory.filter((item) => item.id !== id)
      );
      setExpandedHistorySourceIds((currentIds) => {
        const nextIds = new Set(currentIds);
        nextIds.delete(id);
        return nextIds;
      });
      try {
        const cachedHistory = JSON.parse(
          localStorage.getItem("translationHistory") || "[]"
        );
        localStorage.setItem(
          "translationHistory",
          JSON.stringify(cachedHistory.filter((item) => item.id !== id))
        );
      } catch (cacheError) {
        console.warn("Could not update cached translation history:", cacheError);
      }
      showToast(data.message || "History item deleted!");
    } catch (error) {
      console.error("History item deletion error:", error);
      showToast(error.message || "Could not delete history entry.", "error");
    } finally {
      historyDeleteRequestsRef.current.delete(id);
      setDeletingHistoryIds((currentIds) => {
        const nextIds = new Set(currentIds);
        nextIds.delete(id);
        return nextIds;
      });
    }
  };
// CLEAR HISTORY

const clearAllHistory = async () => {
  try {
    const response = await fetch("/api/history/clear", {
      method: "DELETE",
      credentials: "include",
    });

    const data = await readHistoryResponse(response, "Could not clear history");

    if (!response.ok) {
      throw new Error(data.error || "Could not clear history.");
    }

    setHistory([]);
    setExpandedHistorySourceIds(new Set());
    localStorage.removeItem("translationHistory");
    setShowClearConfirmation(false);

    showToast("All history cleared!");
  } catch (error) {
    console.error("Clear history error:", error);
    showToast(error.message || "Could not clear history.", "error");
  }
};

  // KEYBOARD SHORTCUTS

  useEffect(() => {
    const handleKeyboardShortcuts = (event) => {
      if (
        (event.ctrlKey || event.metaKey) &&
        event.key === "Enter"
      ) {
        event.preventDefault();

        if (isLoggedIn) {
          handleTranslateRef.current();
        }
      }

      if (event.key === "Escape") {
        stopSpeech();
        stopListening();
      }
    };

    window.addEventListener(
      "keydown",
      handleKeyboardShortcuts
    );

    return () => {
      window.removeEventListener(
        "keydown",
        handleKeyboardShortcuts
      );
    };
  }, [isLoggedIn, stopListening, stopSpeech]);

  useEffect(() => {
    const handleFullscreenChange = () => {
      setIsFullscreen(
        document.fullscreenElement === translatorCardRef.current
      );
    };

    document.addEventListener(
      "fullscreenchange",
      handleFullscreenChange
    );

    return () => {
      document.removeEventListener(
        "fullscreenchange",
        handleFullscreenChange
      );
    };
  }, []);

  const toggleFullscreen = async () => {
    try {
      if (document.fullscreenElement) {
        await document.exitFullscreen();
      } else if (
        translatorCardRef.current?.requestFullscreen
      ) {
        await translatorCardRef.current.requestFullscreen();
      } else {
        showToast(
          "Fullscreen is not supported in this browser.",
          "error"
        );
      }
    } catch {
      showToast(
        "Unable to open fullscreen mode.",
        "error"
      );
    }
  };

  // TRANSLATOR PAGE

  if (isLoggedIn) {
    return (
      <div className={`translation-page ${theme}-theme`}>
        {toast && (
          <div className={`toast-message ${toastType}`}>
            <span>
              {toastType === "success"
                ? "✓"
                : toastType === "error"
                ? "✕"
                : "⚠"}
            </span>
            {toast}
          </div>
        )}

        <nav className="navbar">
          <TrioTalkBrand />

          <div className="nav-right">
            <button
              type="button"
              className="theme-toggle"
              onClick={() =>
                setTheme((theme) =>
                  theme === "dark" ? "light" : "dark"
                )
              }
            >
              {theme === "dark" ? "☀ Light" : "☾ Dark"}
            </button>

            <button
              className="logout-button"
              onClick={handleLogout}
            >
              Logout ↗
            </button>
          </div>
        </nav>

        <main className="translator-container">
          <div className="translator-heading">
            <span className="form-tag">
              AI LANGUAGE WORKSPACE
            </span>

            <h1>Break Language Barriers.</h1>

            <p>
              Translate your words and connect with the world.
            </p>
          </div>

          <div
            className="stats-grid"
            aria-label="Translation statistics"
          >
            <div className="stat-card">
              <span className="stat-icon">↗</span>
              <div>
                <strong>{totalTranslations}</strong>
                <span>Total translations</span>
              </div>
            </div>

            <div className="stat-card">
              <span className="stat-icon">A</span>
              <div>
                <strong>
                  {text.trim()
                    ? text.trim().split(/\s+/).length
                    : 0}
                </strong>
                <span>Total words</span>
              </div>
            </div>

            <div className="stat-card">
              <span className="stat-icon">#</span>
              <div>
                <strong>{text.length}</strong>
                <span>Characters</span>
              </div>
            </div>

            <div className="stat-card">
              <span className="stat-icon">◷</span>
              <div>
                <strong>{history.length}</strong>
                <span>History count</span>
              </div>
            </div>
          </div>

          <div
            className={`translator-card ${
              isFullscreen ? "is-fullscreen" : ""
            }`}
            ref={translatorCardRef}
          >
            <button
              type="button"
              className="fullscreen-button"
              onClick={toggleFullscreen}
              aria-label={
                isFullscreen
                  ? "Exit fullscreen"
                  : "Enter fullscreen"
              }
              title={
                isFullscreen
                  ? "Exit fullscreen"
                  : "Expand workspace"
              }
            >
              {isFullscreen ? "×" : "⛶"}
            </button>

            <div className="language-support-note">
             
            </div>

            <div className="language-selector">
              <LanguagePicker
                label="From"
                value={sourceLanguage}
                recentLanguages={recentLanguages}
                disabledLanguage={targetLanguage}
                onChange={(language) => {
                  setSourceLanguage(language);
                  setDetectedLanguage("");
                  rememberLanguage(language);
                }}
              />

              <button
                type="button"
                className="swap-button"
                onClick={handleSwapLanguages}
                title="Swap languages"
                aria-label="Swap source and target languages"
              >
                ⇄
              </button>

              <LanguagePicker
                label="To"
                value={targetLanguage}
                recentLanguages={recentLanguages}
                disabledLanguage={sourceLanguage}
                onChange={(language) => {
                  stopSpeech();
                  ;
                  setTargetLanguage(language);
                  rememberLanguage(language);
                }}
              />
            </div>

            {detectedLanguage && text.trim() && (
              <div className="detected-language-message">
                🌐 Detected language: {detectedLanguage}
              </div>
            )}

            <div className="translation-inputs">
              <div className="text-input-container">
                <div className="panel-label">
                  <span>Source text</span>
                  <span>{sourceLanguage}</span>
                </div>

                <textarea
                  ref={sourceTextInputRef}
                  aria-label="Source text"
                  placeholder="Enter text to translate..."
                  value={text}
                  onChange={(event) =>
                    handleTextChange(event.target.value)
                  }
                />

                <div className="text-counter">
                  <span>
                    Words:{" "}
                    {text.trim()
                      ? text.trim().split(/\s+/).length
                      : 0}
                  </span>

                  <span>Characters: {text.length}</span>
                </div>

                <div className="speech-actions">
                  <VoiceWave active={isListening || isInputSpeechPlaying} />

                  <button
                    type="button"
                    className={`mic-button ${
                      isListening ? "listening" : ""
                    }`}
                    onClick={toggleListening}
                    aria-pressed={isListening}
                  >
                    {isListening ? (
                      <>
                        <span className="mic-pulse"></span>
                        Listening...
                      </>
                    ) : (
                      "🎤 Speak"
                    )}
                  </button>

                  <button
                    type="button"
                    className={`speak-button ${
                      isInputSpeechPlaying ? "speaking" : ""
                    }`}
                    onClick={toggleSourceSpeech}
                    disabled={isGeneratingSpeech}
                    aria-pressed={isInputSpeechPlaying}
                  >
                    {isGeneratingSpeech && speechGenerationType === "input"
                      ? "Generating speech..."
                      : isInputSpeechPlaying
                      ? "⏹ Stop Input"
                      : "🔊 Listen to Input"}
                  </button>

                </div>
              </div>

              <div className="text-input-container">
                <div className="panel-label">
                  <span>Translation</span>
                  <span>{targetLanguage}</span>
                </div>

                <textarea
                  aria-label="Translation result"
                  placeholder={
                    isTranslating
                      ? "Translating..."
                      : "Your translation will appear here..."
                  }
                  value={translatedText}
                  readOnly
                />

                {!translatedText && !isTranslating && (
                  <div
                    className="output-empty-state"
                    aria-hidden="true"
                  >
                    <span className="output-empty-icon">Aa</span>
                    <strong>Ready to translate</strong>
                    <p>Your translation will appear here.</p>
                  </div>
                )}

                {isTranslating && (
                  <div className="translation-loader">
                    <div className="loader-spinner"></div>
                    <span>Translating your text...</span>
                  </div>
                )}

                <div className="speech-actions">
                  <VoiceWave active={isOutputSpeechPlaying} />

                  <button
                    type="button"
                    className={`speak-button ${
                      isOutputSpeechPlaying ? "speaking" : ""
                    }`}
                    onClick={toggleOutputSpeech}
                    disabled={isGeneratingSpeech}
                    aria-pressed={isOutputSpeechPlaying}
                  >
                    {isGeneratingSpeech && speechGenerationType === "output"
                      ? "Generating speech..."
                      : isOutputSpeechPlaying
                      ? "⏹ Stop Output"
                      : "🔊 Listen to Output"}
                  </button>

                </div>
              </div>
            </div>

            <button
              type="button"
              className="sign-in-button translate-button"
              onClick={handleTranslate}
              disabled={isTranslating}
            >
              {isTranslating ? (
                <>
                  <span className="button-loading-spinner"></span>
                  Translating...
                </>
              ) : (
                "Translate →"
              )}
            </button>

            <div className="translation-actions">
              <button
                type="button"
                className="paste-button"
                onClick={pasteText}
              >
                📥 Paste
              </button>

              <button
                type="button"
                className="clear-button"
                onClick={clearText}
              >
                🗑️ Clear Text
              </button>

            </div>
          </div>

          <section className="media-tools-grid" aria-label="Voice and audio tools">
            <div className="media-tool-card voice-selection-card">
              <div className="media-tool-heading">
                <span className="media-tool-icon" aria-hidden="true">
                  ♫
                </span>
                <div>
                  <span className="form-tag">PERSONALIZE PLAYBACK</span>
                  <h2>Voice selection</h2>
                  
                </div>
              </div>
              <div className="voice-gender-selector">
                <span className="voice-gender-label" id="voice-gender-label">
                  Voice gender
                </span>
                <div
                  className="voice-gender-options"
                  role="radiogroup"
                  aria-labelledby="voice-gender-label"
                >
                  {["Female", "Male"].map((gender) => (
                    <label
                      key={gender}
                      className={`voice-gender-option ${voiceGender === gender ? "active" : ""}`}
                    >
                      <input
                        type="radio"
                        name="voice-gender"
                        value={gender}
                        checked={voiceGender === gender}
                        onChange={() => setVoiceGender(gender)}
                      />
                      {gender}
                    </label>
                  ))}
                </div>
              </div>
             {targetLanguage === "English" && (
  <div className="voice-accent-selector">
    <span className="voice-accent-label" id="voice-accent-label">
      English accent
    </span>
    <div
      className="voice-accent-options"
      role="radiogroup"
      aria-labelledby="voice-accent-label"
    >
      {["Indian", "American", "British", "Australian"].map((accent) => (
        <label
          key={accent}
          className={`voice-gender-option voice-accent-option ${englishAccent === accent ? "active" : ""}`}
        >
          <input
            type="radio"
            name="english-accent"
            value={accent}
            checked={englishAccent === accent}
            onChange={() => setEnglishAccent(accent)}
          />
          <span className="voice-accent-indicator" aria-hidden="true" />
          {accent}
        </label>
      ))}
    </div>
  </div>
)}
             
              {voiceError && (
                <p className="media-error-message" role="alert">
                  {voiceError}
                </p>
              )}
              {generatedAudioUrl && (
                <div className="generated-speech-player">
                  <span className="media-field-label">
                    Generated {generatedSpeechLanguage} speech
                  </span>
                  <audio
                    ref={generatedAudioRef}
                    src={generatedAudioUrl}
                    controls
                    preload="none"
                    aria-label={`Generated ${generatedSpeechLanguage} speech`}
                    onPlay={() => {
                      const speechType = generatedSpeechTypeRef.current;
                      activeSpeechTypeRef.current = speechType;
                      setIsInputSpeechPlaying(speechType === "input");
                      setIsOutputSpeechPlaying(speechType === "output");
                      setIsPreviewingVoice(generatedAudioIsPreviewRef.current);
                    }}
                    onPause={() => {
                      const speechType =
                        activeSpeechTypeRef.current ||
                        generatedSpeechTypeRef.current;
                      activeSpeechTypeRef.current = null;
                      if (speechType === "input") {
                        setIsInputSpeechPlaying(false);
                      }
                      if (speechType === "output") {
                        setIsOutputSpeechPlaying(false);
                      }
                      setIsPreviewingVoice(false);
                    }}
                    onEnded={() => {
                      const speechType =
                        activeSpeechTypeRef.current ||
                        generatedSpeechTypeRef.current;
                      activeSpeechTypeRef.current = null;
                      if (speechType === "input") {
                        setIsInputSpeechPlaying(false);
                      }
                      if (speechType === "output") {
                        setIsOutputSpeechPlaying(false);
                      }
                      setIsPreviewingVoice(false);
                    }}
                    onError={() => {
                      if (generatedAudioUrlRef.current) {
                        activeSpeechTypeRef.current = null;
                        setIsInputSpeechPlaying(false);
                        setIsOutputSpeechPlaying(false);
                        setIsPreviewingVoice(false);
                        setVoiceError(
                          "Generated speech audio could not be played."
                        );
                      }
                    }}
                  />
                </div>
              )}
            </div>

            <div className="media-tool-card audio-upload-card">
              <div className="media-tool-heading">
                <span className="media-tool-icon audio-tool-icon" aria-hidden="true">
                  ↑
                </span>
                <div>
                  <span className="form-tag">PLAY A LOCAL RECORDING</span>
                  <h2>Upload audio</h2>
                  <p>Upload an audio file to listen to it.</p>
                </div>
              </div>

              <input
                ref={audioInputRef}
                className="visually-hidden-file-input"
                type="file"
                accept="audio/*,.mp3,.wav,.ogg,.oga,.m4a,.mp4,.aac,.flac,.webm"
                aria-label="Choose an audio file"
                onChange={handleAudioFileChange}
              />
              <div className="audio-file-row">
                <button
                  type="button"
                  className="media-primary-button"
                  onClick={() => audioInputRef.current?.click()}
                >
                  ↑ Upload audio
                </button>
                {audioFile && (
                  <div className="audio-file-details">
                    <strong title={audioFile.name}>{audioFile.name}</strong>
                    <span>
                      {(audioFile.name.split(".").pop() || "Audio").toUpperCase()}
                      {audioFile.type ? ` · ${audioFile.type}` : ""}
                    </span>
                  </div>
                )}
              </div>

              {audioUrl && (
                <div className="uploaded-audio-player">
                  <audio
                    ref={audioElementRef}
                    src={audioUrl}
                    controls
                    onPlay={() => setIsAudioPlaying(true)}
                    onPause={() => setIsAudioPlaying(false)}
                    onEnded={() => setIsAudioPlaying(false)}
                    onError={() => {
                      setAudioError("This audio file could not be played.");
                      setIsAudioPlaying(false);
                    }}
                  >
                    Your browser does not support audio playback.
                  </audio>
                  <div className="media-tool-actions audio-actions">
                    <button
                      type="button"
                      className="media-primary-button"
                      onClick={toggleUploadedAudio}
                    >
                      {isAudioPlaying ? "Ⅱ Pause" : "▶ Play"}
                    </button>
                    <button
                      type="button"
                      className="media-primary-button"
                      onClick={transcribeUploadedAudio}
                      disabled={isTranscribing}
                    >
                      {isTranscribing ? "Transcribing…" : "Transcribe audio"}
                    </button>
                    <button
                      type="button"
                      className="media-secondary-button"
                      onClick={removeUploadedAudio}
                    >
                      × Remove audio
                    </button>
                  </div>
                </div>
              )}

              {audioError && (
                <p className="media-error-message" role="alert">
                  {audioError}
                </p>
              )}
              {!audioFile && !audioError && (
                <p className="media-format-note">
                  Supports browser-playable formats including MP3, WAV, OGG, and M4A.
                </p>
              )}
                       </div>

            {/* DOCUMENT TRANSLATOR */}
            <div className="media-tool-card document-upload-card">
              <div className="media-tool-heading">
                <span className="media-tool-icon">📄</span>
                <div>
                  <span className="form-tag">TRANSLATE A DOCUMENT</span>
                  <h2>Document Translator</h2>
                  <p>Upload a PDF, Word, or PowerPoint file </p>
                </div>
              </div>

              <input
                type="file"
                accept=".pdf,.docx,.pptx"
                className="visually-hidden-file-input"
                aria-label="Choose a document"
                onChange={handleDocumentFileChange}
              />

              {documentFile && <p>Selected: {documentFile.name}</p>}
                <div className="language-selector">
  <LanguagePicker
    label="From"
    value={documentSourceLanguage}
    recentLanguages={recentLanguages}
    onChange={setDocumentSourceLanguage}
  />

  <LanguagePicker
    label="To"
    value={documentTargetLanguage}
    onChange={setDocumentTargetLanguage}
    disabledLanguage={documentSourceLanguage}
  />
</div>
              <div className="media-tool-actions">
                <button
                  type="button"
                  className="media-primary-button"
                  onClick={() =>
                    document.querySelector(
                      '.document-upload-card input[type="file"]'
                    )?.click()
                  }
                >
                  ↑ Choose document
                </button>

                <button
                  type="button"
                  className="media-primary-button"
                  onClick={translateDocument}
                  disabled={!documentFile || isDocumentTranslating}
                >
                  {isDocumentTranslating ? "Translating…" : "Translate document"}
                </button>
              </div>

              {documentProgress && (
                <div
                  className="document-progress"
                  role="status"
                  aria-live="polite"
                >
                  <div className="document-progress-heading">
                    <span>
                      {{
                        uploading: "Uploading document",
                        queued: "Queued for translation",
                        extracting: "Extracting document text",
                        detecting_structure: "Detecting document structure",
                        translating: "Translating content",
                        reconstructing_document: "Reconstructing document",
                        generating_pdf: "Generating translated PDF",
                        generating_document: "Generating translated document",
                        reconstructing_document: "Rebuilding presentation",
                        completed: "Translation completed",
                        failed: "Translation failed",
                      }[documentProgress.stage] || "Preparing document"}
                    </span>
                    <strong>
                      {Math.floor(documentProgress.progress || 0)}%
                    </strong>
                  </div>
                  <progress
                    value={documentProgress.progress || 0}
                    max="100"
                    aria-label="Document translation progress"
                  />
                  {(documentProgress.total_pages > 0
                    || documentProgress.total_segments > 0) && (
                    <small>
                      {documentProgress.total_pages > 0
                        ? `${documentFile?.name.toLowerCase().endsWith(".pptx") ? "Slides" : "Pages"} ${documentProgress.pages_completed || 0} / ${documentProgress.total_pages}`
                        : ""}
                      {documentProgress.total_pages > 0
                        && documentProgress.total_segments > 0
                        ? " · "
                        : ""}
                      {documentProgress.total_segments > 0
                        ? `Segments ${documentProgress.segments_completed || 0} / ${documentProgress.total_segments}`
                        : ""}
                    </small>
                  )}
                  {documentProgress.status === "completed"
                    && documentProgress.timings_seconds && (
                      <small>
                        {formatDocumentTimings(
                          documentProgress.timings_seconds
                        )}
                      </small>
                  )}
                </div>
              )}

              {documentError && (
                <p className="media-error-message" role="alert">
                  {documentError}
                </p>
              )}
            </div>
          </section>

          <div className="history-section">
          

        
            <div className="history-title-row">
              <h2>📜 Translation History</h2>

              {history.length > 0 && (
                <button
                  type="button"
                  className="clear-history-button"
                  onClick={() =>
                    setShowClearConfirmation(true)
                  }
                >
                  🗑️ Clear All
                </button>
              )}
            </div>

            {history.length === 0 ? (
              <div className="history-empty-state">
                <span>◷</span>
                <strong>No translations saved yet</strong>
                <p>Your saved translations will appear here.</p>
              </div>
            ) : (
              history.map((item) => (
                <div className="history-item" key={item.id}>
                  <div className="history-header">
                    <span>
                      {item.sourceLanguage} →{" "}
                      {item.targetLanguage}
                    </span>

                    <span>{item.date}</span>
                  </div>

                  <div className="history-text-section">
                    <span className="history-text-label">Source Text</span>
                    <button
                      type="button"
                      className={`history-entry-text history-source-trigger ${expandedHistorySourceIds.has(item.id) ? "expanded" : ""}`}
                      onClick={() => selectHistorySource(item)}
                      disabled={!item.text}
                      aria-expanded={expandedHistorySourceIds.has(item.id)}
                      aria-label={`Restore source text from this ${item.sourceLanguage} to ${item.targetLanguage} translation`}
                    >
                      {item.text || "No source text saved"}
                    </button>
                  </div>

                  <div className="history-text-section">
                    <span className="history-text-label">Translated Text</span>
                    <div className="history-entry-text history-translated-text">
                      {item.translatedText || "No translated output saved"}
                    </div>
                  </div>

                  <button
                    type="button"
                    className="history-delete-button"
                    disabled={deletingHistoryIds.has(item.id)}
                    onClick={() =>
                      deleteHistoryItem(item.id)
                    }
                  >
                    🗑️ Delete
                  </button>
                </div>
              ))
            )}
          </div>

          {showClearConfirmation && (
            <div className="confirmation-overlay">
              <div className="confirmation-box">
                <h2>Clear All History?</h2>

                <p>
                  Are you sure you want to delete all your
                  saved history?
                </p>

                <div className="confirmation-actions">
                  <button
                    type="button"
                    className="cancel-confirmation-button"
                    onClick={() =>
                      setShowClearConfirmation(false)
                    }
                  >
                    Cancel
                  </button>

                  <button
                    type="button"
                    className="confirm-delete-button"
                    onClick={clearAllHistory}
                  >
                    Delete All
                  </button>
                </div>
              </div>
            </div>
          )}
        </main>
      </div>
    );
  }

  // LOGIN PAGE

  return (
    <div className={`login-page ${theme}-theme`}>
      {toast && (
        <div className={`toast-message ${toastType}`}>
          <span>
            {toastType === "success"
              ? "✓"
              : toastType === "error"
              ? "✕"
              : "⚠"}
          </span>
          {toast}
        </div>
      )}

      <nav className="navbar">
        <TrioTalkBrand />

        <div className="nav-right">
          <button
            type="button"
            className="theme-toggle"
            onClick={() =>
              setTheme((theme) =>
                theme === "dark" ? "light" : "dark"
              )
            }
          >
            {theme === "dark" ? "☀️ Light" : "🌙 Dark"}
          </button>

          <span className="language-label">EN</span>
          <span className="nav-divider">|</span>
          <a href="#help">Help</a>
        </div>
      </nav>

      <main className="login-container">
        <section className="brand-section">
          <div className="eyebrow">
            <span className="status-dot"></span>
            LANGUAGE WITHOUT LIMITS
          </div>

          <h1>
            Every voice
            <br />
            deserves to
            <br />
            <span>be understood.</span>
          </h1>

          <p className="brand-description">
            Speak naturally. Connect globally.
            <br />
            Let language become a bridge,
            <br />
            not a boundary.
          </p>

          <div className="voice-artwork">
            <div className="voice-orbit orbit-one"></div>
            <div className="voice-orbit orbit-two"></div>
            <div className="voice-orbit orbit-three"></div>

            <div className="voice-core">
              <div className="core-glow"></div>

              <div className="wave-bars">
                {[18, 32, 48, 26, 60, 38, 70, 45, 28, 55, 36, 22].map(
                  (height, index) => (
                    <span
                      key={index}
                      style={{ height: `${height}px` }}
                    ></span>
                  )
                )}
              </div>
            </div>

            <div className="floating-language lang-one">
              English
            </div>

            <div className="floating-language lang-two">
              தமிழ்
            </div>

            <div className="floating-language lang-three">
              Español
            </div>
          </div>
        </section>

        <section className="login-form-section" id="help">
          <div className="login-form-card">
            <span className="form-tag">WELCOME BACK</span>
            <h2>Sign in to TrioTalk</h2>
            <p className="login-form-description">
              Access your personal translation workspace.
            </p>

            <form className="login-form" onSubmit={handleLogin} noValidate>
              <div className="form-group">
                <label htmlFor="login-email">Email address</label>
                <input
                  id="login-email"
                  className="form-input"
                  type="email"
                  autoComplete="username"
                  placeholder="Enter your email"
                  value={email}
                  onChange={(event) => {
                    setEmail(event.target.value);
                    setEmailError("");
                  }}
                  aria-invalid={Boolean(emailError)}
                />
                {emailError && <p className="error-message">{emailError}</p>}
              </div>

              <div className="form-group">
                <label htmlFor="login-password">Password</label>
                <div className="password-input-wrapper">
                  <input
                    id="login-password"
                    className="form-input"
                    type={showPassword ? "text" : "password"}
                    autoComplete="current-password"
                    placeholder="Enter your password"
                    value={password}
                    onChange={(event) => {
                      setPassword(event.target.value);
                      setPasswordError("");
                    }}
                    aria-invalid={Boolean(passwordError)}
                  />
                  <button
                    type="button"
                    className="password-toggle"
                    onClick={() => setShowPassword((visible) => !visible)}
                    aria-label={showPassword ? "Hide password" : "Show password"}
                  >
                    {showPassword ? "Hide" : "Show"}
                  </button>
                </div>
                {passwordError && <p className="error-message">{passwordError}</p>}
              </div>

              <button
                type="submit"
                className="sign-in-button"
                disabled={isLoading}
              >
                {isLoading ? (
                  <>
                    <span className="button-loading-spinner"></span>
                    Signing in…
                  </>
                ) : (
                  "Sign In →"
                )}
              </button>
            </form>
            
          </div>
        </section>
      </main>
    </div>
  );
}
export default App;
