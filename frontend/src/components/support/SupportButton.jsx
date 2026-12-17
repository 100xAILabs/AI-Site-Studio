"use client";

import { useState, useCallback, useRef, useEffect, useMemo } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import {
  Send,
  Mic,
  MicOff,
  Volume2,
  VolumeX,
  X,
  Sparkles,
  Loader2,
  AlertCircle,
  RotateCcw,
  ArrowRight,
  Copy,
  Check,
  LifeBuoy,
} from "lucide-react";
import { api } from "../../lib/api";
import "./SupportButton.css";

const SESSION_KEY = "site_studio_support_chat_v2";

function getRouteContext(pathname) {
  const path = String(pathname || "/");
  if (path.startsWith("/creator/setup")) {
    return {
      badge: "Creator Setup",
      starters: [
        "Connect Razorpay or Stripe",
        "How custom slugs deactivate old links",
        "Check my storefront readiness",
      ],
    };
  }
  if (path.startsWith("/creator/")) {
    return {
      badge: "Storefront",
      starters: [
        "How do direct purchases work?",
        "Included source code & license",
        "Deploy after purchase",
      ],
    };
  }
  if (path.startsWith("/marketplace")) {
    return {
      badge: "Marketplace",
      starters: [
        "Recommend a SaaS template",
        "What comes in the source ZIP?",
        "Preview vs AI Studio edit",
      ],
    };
  }
  if (path.startsWith("/studio")) {
    return {
      badge: "AI Studio",
      starters: [
        "Customize copy & color scheme",
        "How to deploy live website",
        "Check AI credit usage",
      ],
    };
  }
  if (path.startsWith("/dashboard") || path.startsWith("/deployments")) {
    return {
      badge: "Dashboard",
      starters: [
        "Verify custom domain DNS",
        "Download my purchased ZIPs",
        "Check live deployments",
      ],
    };
  }
  if (path.startsWith("/pricing") || path.startsWith("/subscribe")) {
    return {
      badge: "Pricing",
      starters: [
        "What does Extreme Plan include?",
        "Compare plans & AI credits",
        "Start selling templates",
      ],
    };
  }
  return {
    badge: "Concierge",
    starters: [
      "Recommend a template for me",
      "Verify custom domain DNS",
      "Set up Creator Storefront",
    ],
  };
}

function getAssistantVoice() {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) return null;
  const voices = window.speechSynthesis.getVoices();
  const preferred = [
    "Google US English",
    "Google UK English Female",
    "Samantha",
    "Microsoft Zira Desktop",
    "Victoria",
  ];
  for (const name of preferred) {
    const match = voices.find((v) => v.name.includes(name));
    if (match) return match;
  }
  return voices.find((v) => v.lang?.startsWith("en")) || voices[0] || null;
}

function loadStoredMessages() {
  if (typeof window === "undefined") return [];
  try {
    const raw = window.sessionStorage.getItem(SESSION_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed.slice(-24) : [];
  } catch {
    return [];
  }
}

export default function SupportButton() {
  const location = useLocation();
  const navigate = useNavigate();

  const isHiddenRoute =
    location.pathname.includes("/receipt") ||
    location.pathname.includes("preview") ||
    location.pathname.startsWith("/storybook");

  const [open, setOpen] = useState(false);
  const [message, setMessage] = useState("");
  const [messages, setMessages] = useState(loadStoredMessages);
  const [loading, setLoading] = useState(false);
  const [isListening, setIsListening] = useState(false);
  const [isSpeaking, setIsSpeaking] = useState(false);
  const [voiceReplies, setVoiceReplies] = useState(false);
  const [micError, setMicError] = useState("");
  const [copiedIdx, setCopiedIdx] = useState(null);

  const inputRef = useRef(null);
  const panelRef = useRef(null);
  const msgsContainerRef = useRef(null);
  const recognitionRef = useRef(null);
  const silenceTimerRef = useRef(null);
  const audioRef = useRef(null);

  const isListeningRef = useRef(isListening);
  const isSpeakingRef = useRef(isSpeaking);
  const loadingRef = useRef(loading);
  const handleSendRef = useRef(null);

  useEffect(() => { isListeningRef.current = isListening; }, [isListening]);
  useEffect(() => { isSpeakingRef.current = isSpeaking; }, [isSpeaking]);
  useEffect(() => { loadingRef.current = loading; }, [loading]);

  // Persist thread across SPA page switches
  useEffect(() => {
    if (typeof window === "undefined") return;
    try {
      window.sessionStorage.setItem(SESSION_KEY, JSON.stringify(messages.slice(-24)));
    } catch {
      // Ignore storage quota errors
    }
  }, [messages]);

  const routeContext = useMemo(() => getRouteContext(location.pathname), [location.pathname]);

  const stopAudioPlayback = useCallback(() => {
    if (audioRef.current) {
      try {
        audioRef.current.pause();
      } catch {
        // Ignore audio pause errors
      }
      audioRef.current = null;
    }
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    setIsSpeaking(false);
  }, []);

  const speakText = useCallback((text, onComplete) => {
    if (!text || typeof window === "undefined" || !("speechSynthesis" in window)) {
      if (onComplete) onComplete();
      return;
    }
    stopAudioPlayback();

    const utterance = new SpeechSynthesisUtterance(text);
    utterance.rate = 1.02;
    utterance.pitch = 1.02;
    const voice = getAssistantVoice();
    if (voice) utterance.voice = voice;

    setIsSpeaking(true);
    utterance.onend = () => {
      setIsSpeaking(false);
      if (onComplete) onComplete();
    };
    utterance.onerror = () => {
      setIsSpeaking(false);
      if (onComplete) onComplete();
    };

    window.speechSynthesis.speak(utterance);
  }, [stopAudioPlayback]);

  const startRecognitionSafely = useCallback(() => {
    if (!recognitionRef.current) return;
    try {
      recognitionRef.current.start();
    } catch {
      // Ignore already-started errors
    }
  }, []);

  const stopRecognitionSafely = useCallback(() => {
    if (silenceTimerRef.current) {
      clearTimeout(silenceTimerRef.current);
      silenceTimerRef.current = null;
    }
    if (!recognitionRef.current) return;
    try {
      recognitionRef.current.stop();
    } catch {
      // Ignore stop errors
    }
  }, []);

  const initSpeechRecognition = useCallback(async () => {
    if (typeof window === "undefined") return false;
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
      setMicError("Voice input requires Chrome, Edge, or Safari.");
      return false;
    }

    try {
      if (navigator.mediaDevices?.getUserMedia) {
        await navigator.mediaDevices.getUserMedia({ audio: true });
      }
    } catch {
      setMicError("Microphone permission denied. Allow mic access or type below.");
      return false;
    }

    setMicError("");
    if (!recognitionRef.current) {
      const recognition = new SpeechRecognition();
      recognition.continuous = true;
      recognition.interimResults = true;
      recognition.lang = "en-US";
      recognition.maxAlternatives = 1;

      recognition.onresult = (event) => {
        if (isSpeakingRef.current || loadingRef.current) return;
        let transcript = "";
        for (let i = 0; i < event.results.length; i++) {
          transcript += `${event.results[i][0].transcript} `;
        }
        const trimmed = transcript.trim();
        if (trimmed) {
          setMessage(trimmed);
          if (silenceTimerRef.current) clearTimeout(silenceTimerRef.current);
          silenceTimerRef.current = setTimeout(() => {
            if (isListeningRef.current && !loadingRef.current) {
              handleSendRef.current?.(trimmed, true);
            }
          }, 1600);
        }
      };

      recognition.onend = () => {
        if (isListeningRef.current && !isSpeakingRef.current && !loadingRef.current) {
          setTimeout(() => {
            if (isListeningRef.current && !isSpeakingRef.current) {
              startRecognitionSafely();
            }
          }, 200);
        }
      };

      recognition.onerror = (event) => {
        if (event.error === "no-speech" || event.error === "aborted") return;
        setMicError("Voice capture paused. You can continue typing below.");
        setIsListening(false);
      };

      recognitionRef.current = recognition;
    }

    return true;
  }, [startRecognitionSafely]);

  const toggleListening = async () => {
    if (isListening) {
      setIsListening(false);
      stopRecognitionSafely();
    } else {
      stopAudioPlayback();
      const ok = await initSpeechRecognition();
      if (ok) {
        setVoiceReplies(true);
        setIsListening(true);
        startRecognitionSafely();
      }
    }
  };

  const openModal = useCallback(() => {
    setOpen(true);
    setTimeout(() => inputRef.current?.focus(), 220);
  }, []);

  const closeModal = useCallback(() => {
    setOpen(false);
    setIsListening(false);
    stopRecognitionSafely();
    stopAudioPlayback();
    setMicError("");
  }, [stopRecognitionSafely, stopAudioPlayback]);

  const clearConversation = () => {
    stopAudioPlayback();
    setMessages([]);
    setMicError("");
    setMessage("");
    if (typeof window !== "undefined") {
      try {
        window.sessionStorage.removeItem(SESSION_KEY);
      } catch {
        // Ignore
      }
    }
  };

  useEffect(() => {
    if (!open) return;
    const el = msgsContainerRef.current;
    if (!el) return;
    el.scrollTo({
      top: el.scrollHeight,
      behavior: messages.length > 0 ? "smooth" : "auto",
    });
  }, [messages, loading, open]);

  // Keep wheel scrolling trapped inside the assistant panel so the background page never scrolls
  useEffect(() => {
    const panel = panelRef.current;
    if (!open || !panel) return undefined;

    const handleWheel = (e) => {
      if (e.ctrlKey || e.deltaY === 0) return;
      const msgs = msgsContainerRef.current;
      if (msgs && msgs.contains(e.target)) {
        const canScroll = msgs.scrollHeight > msgs.clientHeight;
        if (canScroll) {
          const atTop = msgs.scrollTop <= 0;
          const atBottom = msgs.scrollTop + msgs.clientHeight >= msgs.scrollHeight - 1;
          if ((e.deltaY < 0 && !atTop) || (e.deltaY > 0 && !atBottom)) {
            return;
          }
        }
      }
      e.preventDefault();
    };

    panel.addEventListener("wheel", handleWheel, { passive: false });
    return () => panel.removeEventListener("wheel", handleWheel);
  }, [open]);

  const playReplyAudio = async (replyData, spokenOverride = null) => {
    const textToSpeak = spokenOverride || replyData?.spoken_summary || replyData?.text || replyData?.reply;
    if (!textToSpeak) return;

    if (replyData?.audio) {
      stopAudioPlayback();
      setIsSpeaking(true);
      try {
        const audio = new Audio(`data:audio/wav;base64,${replyData.audio}`);
        audioRef.current = audio;
        audio.onended = () => setIsSpeaking(false);
        audio.onerror = () => speakText(textToSpeak);
        await audio.play();
        return;
      } catch {
        // Fallback to Web Speech Synthesis
      }
    }
    speakText(textToSpeak);
  };

  const handleSend = async (customText = null, spokenInput = false) => {
    const textToSend = (customText !== null ? customText : message).trim();
    if (!textToSend || loading) return;

    stopRecognitionSafely();
    setIsListening(false);
    stopAudioPlayback();
    setMicError("");
    setMessage("");

    const priorHistory = messages.slice(-8).map((m) => ({
      role: m.from === "user" ? "user" : "assistant",
      content: m.text,
    }));

    setMessages((prev) => [...prev, { text: textToSend, from: "user" }]);
    setLoading(true);

    const wantsAudio = voiceReplies || spokenInput;
    try {
      const res = await api.post("/ai/chat", {
        message: textToSend,
        history: priorHistory,
        current_path: location.pathname,
        page_title: typeof document !== "undefined" ? document.title : "AI Site Studio",
        include_audio: wantsAudio,
      }, null, { timeoutMs: 60000 });

      const botMsg = {
        from: "bot",
        text: res?.reply || "I'm here to help with Site Studio templates, domains, and Creator Storefronts.",
        spoken_summary: res?.spoken_summary || res?.reply || "",
        actions: Array.isArray(res?.actions) ? res.actions : [],
        suggested_templates: Array.isArray(res?.suggested_templates) ? res.suggested_templates : [],
        follow_ups: Array.isArray(res?.follow_ups) ? res.follow_ups : [],
        audio: res?.audio || null,
      };

      setMessages((prev) => [...prev, botMsg]);
      if (wantsAudio) {
        playReplyAudio(botMsg);
      }
    } catch (err) {
      const fallbackText =
        err?.status === 429
          ? "You've reached the quick chat limit for now. You can browse the Marketplace or reach our team via Contact Support."
          : "I couldn't complete that request right now. Please try again in a moment or reach our Support team.";
      setMessages((prev) => [
        ...prev,
        {
          from: "bot",
          text: fallbackText,
          actions: [{ label: "Contact Support", href: "/contact" }],
          suggested_templates: [],
          follow_ups: ["Browse Marketplace"],
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    handleSendRef.current = handleSend;
  });

  const handleNavigate = (href) => {
    if (!href) return;
    navigate(href);
  };

  const handleCopyMessage = (idx, text) => {
    if (!text || typeof navigator === "undefined" || !navigator.clipboard) return;
    navigator.clipboard.writeText(text);
    setCopiedIdx(idx);
    setTimeout(() => setCopiedIdx(null), 1800);
  };

  const handleKeyDown = (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  if (isHiddenRoute) {
    return null;
  }

  const panelState = loading
    ? "thinking"
    : isSpeaking
      ? "speaking"
      : isListening
        ? "listening"
        : "idle";

  const statusText = loading
    ? "Searching platform context…"
    : isSpeaking
      ? "Speaking reply…"
      : isListening
        ? "Listening live…"
        : "Ready to help";

  const latestBotIndex = (() => {
    for (let i = messages.length - 1; i >= 0; i--) {
      if (messages[i].from === "bot") return i;
    }
    return -1;
  })();

  return (
    <>
      {/* Floating Editorial Concierge Button */}
      <button
        type="button"
        className={`sb-fab ${open ? "is-open" : ""}`}
        onClick={open ? closeModal : openModal}
        aria-label={open ? "Close Support Concierge" : "Open Support Concierge"}
      >
        <span className="sb-fab-ring" aria-hidden="true" />
        <span className="sb-fab-core">
          <img
            src="/logo.png"
            alt="Site Studio Concierge"
            className="sb-fab-logo"
            width={34}
            height={34}
          />
          <X size={20} className="sb-fab-close" />
        </span>
        {!open && <span className="sb-fab-badge" aria-hidden="true" />}
      </button>

      {/* Support AI Panel */}
      {open && (
        <div
          ref={panelRef}
          className="sb-panel"
          data-state={panelState}
          data-lenis-prevent
          role="dialog"
          aria-label="Site Studio Support Assistant"
        >
          {/* Header */}
          <div className="sb-header">
            <div className="sb-avatar">
              <Sparkles size={17} />
            </div>
            <div className="sb-header-text">
              <div className="sb-title-row">
                <span className="sb-title">Support Concierge</span>
                <span className="sb-context-pill">{routeContext.badge}</span>
              </div>
              <span className="sb-status" data-state={panelState}>
                <i />
                <span>{statusText}</span>
              </span>
            </div>

            <div className="sb-header-actions">
              <button
                type="button"
                className={`sb-icon-btn ${voiceReplies ? "is-active" : ""}`}
                onClick={() => {
                  const next = !voiceReplies;
                  setVoiceReplies(next);
                  if (!next) stopAudioPlayback();
                }}
                title={voiceReplies ? "Mute voice replies" : "Enable voice replies"}
                aria-label={voiceReplies ? "Mute voice replies" : "Enable voice replies"}
              >
                {voiceReplies ? <Volume2 size={15} /> : <VolumeX size={15} />}
              </button>

              {messages.length > 0 && (
                <button
                  type="button"
                  className="sb-icon-btn"
                  onClick={clearConversation}
                  title="New conversation"
                  aria-label="New conversation"
                >
                  <RotateCcw size={14} />
                </button>
              )}

              <button
                type="button"
                className="sb-icon-btn"
                onClick={closeModal}
                title="Close concierge"
                aria-label="Close concierge"
              >
                <X size={16} />
              </button>
            </div>
          </div>

          {/* Messages Stream */}
          <div ref={msgsContainerRef} className="sb-msgs" data-lenis-prevent>
            {messages.length === 0 && (
              <div className="sb-welcome-card">
                <h4 className="sb-welcome-title">How can I help on {routeContext.badge}?</h4>
                <p className="sb-welcome-copy">
                  Ask about templates, AI Studio edits, custom domains, payouts, or your orders.
                </p>
                <div className="sb-starter-grid">
                  {routeContext.starters.map((prompt) => (
                    <button
                      key={prompt}
                      type="button"
                      className="sb-starter-chip"
                      onClick={() => handleSend(prompt)}
                    >
                      {prompt}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {messages.map((m, idx) => (
              <div key={idx} className="flex flex-col gap-1.5">
                <div
                  className={`sb-msg-row ${m.from === "user" ? "sb-from-user" : "sb-from-bot"}`}
                >
                  {m.from === "bot" && (
                    <div className="sb-msg-avatar">
                      <Sparkles size={12} />
                    </div>
                  )}

                  <div className="sb-msg-stack">
                    <div className={`sb-msg ${m.from === "user" ? "sb-msg-user" : "sb-msg-bot"}`}>
                      {m.text}
                    </div>

                    {m.from === "bot" && Array.isArray(m.suggested_templates) && m.suggested_templates.length > 0 && (
                      <div className="sb-tpl-list">
                        {m.suggested_templates.map((tpl) => (
                          <button
                            key={tpl.slug}
                            type="button"
                            className="sb-tpl-card"
                            onClick={() => handleNavigate(tpl.url)}
                          >
                            {tpl.thumbnail_url && (
                              <img
                                src={tpl.thumbnail_url}
                                alt={tpl.title}
                                className="sb-tpl-thumb"
                              />
                            )}
                            <span className="sb-tpl-info">
                              <span className="sb-tpl-name">{tpl.title}</span>
                              <span className="sb-tpl-meta">{tpl.framework}</span>
                            </span>
                            <span className="sb-tpl-price">
                              {tpl.price > 0 ? `$${tpl.price}` : "Free"}
                            </span>
                          </button>
                        ))}
                      </div>
                    )}

                    {m.from === "bot" && Array.isArray(m.actions) && m.actions.length > 0 && (
                      <div className="sb-action-row">
                        {m.actions.map((act) => (
                          <button
                            key={act.href}
                            type="button"
                            className="sb-action-pill"
                            onClick={() => handleNavigate(act.href)}
                          >
                            <span>{act.label}</span>
                            <ArrowRight size={11} />
                          </button>
                        ))}
                      </div>
                    )}

                    {m.from === "bot" && (
                      <div className="sb-msg-tools">
                        <button
                          type="button"
                          className="sb-mini-tool"
                          onClick={() => handleCopyMessage(idx, m.text)}
                          title="Copy answer"
                        >
                          {copiedIdx === idx ? <Check size={11} /> : <Copy size={11} />}
                          <span>{copiedIdx === idx ? "Copied" : "Copy"}</span>
                        </button>
                        <button
                          type="button"
                          className="sb-mini-tool"
                          onClick={() => playReplyAudio(m)}
                          title="Read reply aloud"
                        >
                          <Volume2 size={11} />
                          <span>Listen</span>
                        </button>
                      </div>
                    )}
                  </div>
                </div>

                {idx === latestBotIndex &&
                  !loading &&
                  Array.isArray(m.follow_ups) &&
                  m.follow_ups.length > 0 && (
                    <div className="sb-followup-row">
                      {m.follow_ups.map((q) => (
                        <button
                          key={q}
                          type="button"
                          className="sb-followup-chip"
                          onClick={() => handleSend(q)}
                        >
                          {q}
                        </button>
                      ))}
                    </div>
                  )}
              </div>
            ))}

            {loading && (
              <div className="sb-msg-row sb-from-bot">
                <div className="sb-msg-avatar">
                  <Sparkles size={12} />
                </div>
                <div className="sb-msg sb-msg-bot sb-typing">
                  <span />
                  <span />
                  <span />
                </div>
              </div>
            )}

            {micError && (
              <div className="sb-error">
                <AlertCircle size={14} />
                <span>{micError}</span>
              </div>
            )}
          </div>

          {/* Input Composer or Voice Mode */}
          <div className="sb-footer">
            {isListening ? (
              <div className="sb-voice">
                <div className="sb-orb-wrap">
                  <span className="sb-orb-halo" aria-hidden="true" />
                  <span className="sb-orb-core">
                    {isSpeaking ? <Volume2 size={22} /> : <Mic size={22} />}
                  </span>
                </div>
                <span className="sb-voice-label">
                  {isSpeaking ? "Speaking…" : loading ? "Processing…" : "Listening…"}
                </span>
                <p className={`sb-transcript ${message.trim() ? "has-text" : ""}`}>
                  {message.trim() ? message : "Speak naturally — I'll send automatically when you pause."}
                </p>
                <div className="sb-voice-actions">
                  <button
                    type="button"
                    onClick={() => handleSend(null, true)}
                    disabled={!message.trim() || loading}
                    className="sb-pill sb-pill-primary"
                  >
                    <span>Send Voice</span>
                    <Send size={12} />
                  </button>
                  <button
                    type="button"
                    onClick={toggleListening}
                    className="sb-pill sb-pill-ghost"
                  >
                    <MicOff size={13} />
                    <span>Cancel</span>
                  </button>
                </div>
              </div>
            ) : (
              <>
                <div className="sb-composer">
                  <input
                    id="support-message"
                    name="support-message"
                    ref={inputRef}
                    className="sb-input"
                    placeholder={`Ask about ${routeContext.badge.toLowerCase()}…`}
                    value={message}
                    disabled={loading}
                    onChange={(e) => setMessage(e.target.value)}
                    onKeyDown={handleKeyDown}
                  />
                  <button
                    type="button"
                    className="sb-mic"
                    onClick={toggleListening}
                    disabled={loading}
                    title="Speak instead of typing"
                    aria-label="Start voice input"
                  >
                    <Mic size={16} />
                  </button>
                  <button
                    type="button"
                    className="sb-send"
                    onClick={() => handleSend()}
                    disabled={!message.trim() || loading}
                    title="Send message"
                    aria-label="Send message"
                  >
                    {loading ? <Loader2 size={15} className="animate-spin" /> : <Send size={14} />}
                  </button>
                </div>
                <div className="sb-footer-meta">
                  <span>Powered by Site Studio AI</span>
                  <button
                    type="button"
                    className="sb-escalate-link"
                    onClick={() => handleNavigate("/contact")}
                  >
                    <LifeBuoy size={11} />
                    <span>Human Support</span>
                  </button>
                </div>
              </>
            )}
          </div>
        </div>
      )}
    </>
  );
}
