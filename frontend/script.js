/* ============================================================
   NexusMind v1.1.0 — Frontend Application Logic
   Vanilla JS with XSS-safe Markdown rendering, photo/video
   uploads, voice input (STT) & read-aloud output (TTS),
   multilingual preferences, persistent history, and themes.
   ============================================================ */

(() => {
  "use strict";

  const STORAGE_KEYS = {
    theme: "nexusmind_theme",
    language: "nexusmind_language",
    activeChatId: "nexusmind_active_chat_id",
  };

  const MAX_MESSAGE_LENGTH = 8000;
  const MAX_IMAGE_BYTES = 10 * 1024 * 1024;
  const MAX_VIDEO_BYTES = 25 * 1024 * 1024;

  const ALLOWED_IMAGE_TYPES = new Set(["image/jpeg", "image/jpg", "image/png", "image/webp", "image/gif"]);
  const ALLOWED_VIDEO_TYPES = new Set(["video/mp4", "video/webm", "video/quicktime"]);

  const LANGUAGE_LABELS = {
    en: "English",
    hi: "हिन्दी",
    gu: "ગુજરાતી",
  };

  const SPEECH_LOCALES = {
    en: "en-IN",
    hi: "hi-IN",
    gu: "gu-IN",
    auto: "en-IN",
  };

  const API_BASE = "";

  const state = {
    currentUser: null,
    conversations: [],
    activeConversationId: null,
    activeTitle: "New Chat",
    isSending: false,
    pendingDeleteId: null,
    health: null,
    selectedFile: null,
    selectedPreviewUrl: null,
    recognition: null,
    isListening: false,
    speechBaseText: "",
    activeSpeakBtn: null,
  };

  // DOM References
  const el = {
    authScreen: document.getElementById("authScreen"),
    authThemeToggle: document.getElementById("authThemeToggle"),
    authVersionBadge: document.getElementById("authVersionBadge"),
    tabLogin: document.getElementById("tabLogin"),
    tabRegister: document.getElementById("tabRegister"),
    authError: document.getElementById("authError"),
    loginForm: document.getElementById("loginForm"),
    loginEmail: document.getElementById("loginEmail"),
    loginPassword: document.getElementById("loginPassword"),
    loginSubmitBtn: document.getElementById("loginSubmitBtn"),
    registerForm: document.getElementById("registerForm"),
    registerName: document.getElementById("registerName"),
    registerEmail: document.getElementById("registerEmail"),
    registerPassword: document.getElementById("registerPassword"),
    registerSubmitBtn: document.getElementById("registerSubmitBtn"),
    userAvatar: document.getElementById("userAvatar"),
    userNameDisplay: document.getElementById("userNameDisplay"),
    userEmailDisplay: document.getElementById("userEmailDisplay"),
    logoutBtn: document.getElementById("logoutBtn"),
    appShell: document.getElementById("appShell"),
    sidebar: document.getElementById("sidebar"),
    sidebarBackdrop: document.getElementById("sidebarBackdrop"),
    sidebarCollapseBtn: document.getElementById("sidebarCollapseBtn"),
    menuOpenBtn: document.getElementById("menuOpenBtn"),
    brandHome: document.getElementById("brandHome"),
    newChatBtn: document.getElementById("newChatBtn"),
    conversationList: document.getElementById("conversationList"),
    emptyHistory: document.getElementById("emptyHistory"),
    appVersionBadge: document.getElementById("appVersionBadge"),
    statusDot: document.getElementById("statusDot"),
    statusText: document.getElementById("statusText"),
    sidebarThemeToggle: document.getElementById("sidebarThemeToggle"),
    topbarThemeToggle: document.getElementById("topbarThemeToggle"),
    themeLabel: document.getElementById("themeLabel"),
    chatTitle: document.getElementById("chatTitle"),
    languageSelect: document.getElementById("languageSelect"),
    configBanner: document.getElementById("configBanner"),
    dismissBannerBtn: document.getElementById("dismissBannerBtn"),
    chatStage: document.getElementById("chatStage"),
    welcomeView: document.getElementById("welcomeView"),
    messagesList: document.getElementById("messagesList"),
    chatForm: document.getElementById("chatForm"),
    mediaInput: document.getElementById("mediaInput"),
    attachBtn: document.getElementById("attachBtn"),
    attachmentPreviewBar: document.getElementById("attachmentPreviewBar"),
    attachmentThumbWrap: document.getElementById("attachmentThumbWrap"),
    attachmentName: document.getElementById("attachmentName"),
    attachmentSub: document.getElementById("attachmentSub"),
    removeAttachmentBtn: document.getElementById("removeAttachmentBtn"),
    voiceStatusBar: document.getElementById("voiceStatusBar"),
    voiceStatusText: document.getElementById("voiceStatusText"),
    voiceStopBtn: document.getElementById("voiceStopBtn"),
    micBtn: document.getElementById("micBtn"),
    messageInput: document.getElementById("messageInput"),
    sendBtn: document.getElementById("sendBtn"),
    charCounter: document.getElementById("charCounter"),
    deleteModal: document.getElementById("deleteModal"),
    cancelDeleteBtn: document.getElementById("cancelDeleteBtn"),
    confirmDeleteBtn: document.getElementById("confirmDeleteBtn"),
    imageLightbox: document.getElementById("imageLightbox"),
    closeLightboxBtn: document.getElementById("closeLightboxBtn"),
    lightboxImg: document.getElementById("lightboxImg"),
    toastContainer: document.getElementById("toastContainer"),
  };

  // ---------- Utility & Security Helpers ----------

  function escapeHtml(text) {
    return String(text ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function sanitizeUrl(rawUrl) {
    const trimmed = String(rawUrl || "").trim();
    if (/^https?:\/\//i.test(trimmed)) {
      return trimmed;
    }
    return null;
  }

  function formatFileSize(bytes) {
    if (!Number.isFinite(bytes) || bytes <= 0) return "0 KB";
    if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  }

  function formatTime(isoString) {
    if (!isoString) return "";
    const date = new Date(isoString);
    if (Number.isNaN(date.getTime())) return "";
    return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  }

  function formatShortDate(isoString) {
    if (!isoString) return "";
    const date = new Date(isoString);
    if (Number.isNaN(date.getTime())) return "";
    const now = new Date();
    const sameDay = date.toDateString() === now.toDateString();
    if (sameDay) {
      return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    }
    return date.toLocaleDateString([], { month: "short", day: "numeric" });
  }

  function getHistoryGroupLabel(isoString) {
    const date = new Date(isoString);
    if (Number.isNaN(date.getTime())) return "Earlier";
    const now = new Date();
    const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate());
    const startOfDate = new Date(date.getFullYear(), date.getMonth(), date.getDate());
    const diffDays = Math.floor((startOfToday - startOfDate) / 86400000);
    if (diffDays <= 0) return "Today";
    if (diffDays === 1) return "Yesterday";
    if (diffDays <= 7) return "Previous 7 Days";
    return "Earlier";
  }

  function showToast(message) {
    const toast = document.createElement("div");
    toast.className = "toast";
    toast.textContent = message;
    el.toastContainer.appendChild(toast);
    setTimeout(() => {
      toast.style.opacity = "0";
      toast.style.transition = "opacity 200ms ease";
      setTimeout(() => toast.remove(), 220);
    }, 2600);
  }

  async function copyToClipboard(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(text);
      return;
    }
    const helper = document.createElement("textarea");
    helper.value = text;
    helper.setAttribute("readonly", "");
    helper.style.position = "fixed";
    helper.style.opacity = "0";
    document.body.appendChild(helper);
    helper.select();
    document.execCommand("copy");
    helper.remove();
  }

  function isMobile() {
    return window.matchMedia("(max-width: 860px)").matches;
  }

  function scrollToBottom(force = false) {
    const stage = el.chatStage;
    const distanceFromBottom = stage.scrollHeight - stage.scrollTop - stage.clientHeight;
    if (force || distanceFromBottom < 180) {
      requestAnimationFrame(() => {
        stage.scrollTop = stage.scrollHeight;
      });
    }
  }

  function detectMediaKind(file) {
    if (!file) return null;
    const type = (file.type || "").toLowerCase();
    if (ALLOWED_IMAGE_TYPES.has(type)) return "image";
    if (ALLOWED_VIDEO_TYPES.has(type)) return "video";

    const name = (file.name || "").toLowerCase();
    if (/\.(jpg|jpeg|png|webp|gif)$/.test(name)) return "image";
    if (/\.(mp4|webm|mov)$/.test(name)) return "video";
    return null;
  }

  function stripMarkdownForSpeech(markdown) {
    return String(markdown ?? "")
      .replace(/```[\s\S]*?```/g, " Code snippet omitted. ")
      .replace(/`([^`]+)`/g, "$1")
      .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
      .replace(/^#{1,6}\s+/gm, "")
      .replace(/[*_~>|]/g, " ")
      .replace(/\s+/g, " ")
      .trim();
  }

  function guessSpeechLocale(text, preferredLang) {
    if (preferredLang && preferredLang !== "auto") {
      return SPEECH_LOCALES[preferredLang] || "en-IN";
    }
    if (/[\u0A80-\u0AFF]/.test(text)) return "gu-IN";
    if (/[\u0900-\u097F]/.test(text)) return "hi-IN";
    return "en-IN";
  }

  // ---------- Safe Markdown Renderer ----------

  function renderInlineMarkdown(escapedText) {
    let html = escapedText;

    const inlineCodes = [];
    html = html.replace(/`([^`\n]+)`/g, (_, code) => {
      const idx = inlineCodes.length;
      inlineCodes.push(`<code class="inline-code">${code}</code>`);
      return `\u0000IC${idx}\u0000`;
    });

    html = html.replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (match, label, url) => {
      const unescapedUrl = url.replace(/&amp;/g, "&");
      const safe = sanitizeUrl(unescapedUrl);
      if (!safe) return match;
      return `<a href="${escapeHtml(safe)}" target="_blank" rel="noopener noreferrer">${label}</a>`;
    });

    html = html.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    html = html.replace(/__([^_]+)__/g, "<strong>$1</strong>");
    html = html.replace(/~~([^~]+)~~/g, "<del>$1</del>");
    html = html.replace(/(^|[^*])\*([^*\n]+)\*/g, "$1<em>$2</em>");

    html = html.replace(/\u0000IC(\d+)\u0000/g, (_, idx) => inlineCodes[Number(idx)] || "");
    return html;
  }

  function renderMarkdown(rawText) {
    const source = String(rawText ?? "").replace(/\r\n/g, "\n");
    const codeBlocks = [];
    const rawCodeTexts = [];

    const tokenized = source.replace(/```([a-zA-Z0-9_+#.-]*)\n?([\s\S]*?)```/g, (_, lang, code) => {
      const idx = codeBlocks.length;
      const safeLang = escapeHtml((lang || "text").trim() || "text");
      const cleanCode = code.replace(/\n$/, "");
      rawCodeTexts.push(cleanCode);
      codeBlocks.push(
        `<div class="code-block">` +
        `<div class="code-block-header">` +
        `<span>${safeLang}</span>` +
        `<button type="button" class="code-copy-btn" data-copy-code="${idx}">Copy code</button>` +
        `</div>` +
        `<pre><code>${escapeHtml(cleanCode)}</code></pre>` +
        `</div>`
      );
      return `\n\u0000CB${idx}\u0000\n`;
    });

    const lines = tokenized.split("\n");
    const output = [];
    let i = 0;

    while (i < lines.length) {
      const line = lines[i];
      const trimmed = line.trim();

      if (!trimmed) {
        i += 1;
        continue;
      }

      const cbMatch = trimmed.match(/^\u0000CB(\d+)\u0000$/);
      if (cbMatch) {
        output.push(codeBlocks[Number(cbMatch[1])] || "");
        i += 1;
        continue;
      }

      if (/^(\*{3,}|-{3,}|_{3,})$/.test(trimmed)) {
        output.push("<hr />");
        i += 1;
        continue;
      }

      const headingMatch = trimmed.match(/^(#{1,4})\s+(.+)$/);
      if (headingMatch) {
        const level = headingMatch[1].length;
        output.push(`<h${level}>${renderInlineMarkdown(escapeHtml(headingMatch[2]))}</h${level}>`);
        i += 1;
        continue;
      }

      if (trimmed.startsWith(">")) {
        const quoteLines = [];
        while (i < lines.length && lines[i].trim().startsWith(">")) {
          quoteLines.push(lines[i].trim().replace(/^>\s?/, ""));
          i += 1;
        }
        const quoteHtml = quoteLines
          .map((ql) => renderInlineMarkdown(escapeHtml(ql)))
          .join("<br />");
        output.push(`<blockquote>${quoteHtml}</blockquote>`);
        continue;
      }

      if (
        trimmed.includes("|") &&
        i + 1 < lines.length &&
        /^\|?\s*[:\-]+[\s|:\-]+\|?$/.test(lines[i + 1].trim())
      ) {
        const parseRow = (rowLine) =>
          rowLine
            .trim()
            .replace(/^\|/, "")
            .replace(/\|$/, "")
            .split("|")
            .map((cell) => renderInlineMarkdown(escapeHtml(cell.trim())));

        const headers = parseRow(trimmed);
        i += 2;
        const bodyRows = [];
        while (i < lines.length && lines[i].trim().includes("|") && lines[i].trim() !== "") {
          bodyRows.push(parseRow(lines[i]));
          i += 1;
        }

        const thead = `<thead><tr>${headers.map((h) => `<th>${h}</th>`).join("")}</tr></thead>`;
        const tbody = bodyRows.length
          ? `<tbody>${bodyRows
            .map((row) => `<tr>${row.map((c) => `<td>${c}</td>`).join("")}</tr>`)
            .join("")}</tbody>`
          : "";
        output.push(`<div class="table-wrap"><table>${thead}${tbody}</table></div>`);
        continue;
      }

      if (/^[-*+]\s+/.test(trimmed)) {
        const items = [];
        while (i < lines.length && /^[-*+]\s+/.test(lines[i].trim())) {
          items.push(
            `<li>${renderInlineMarkdown(escapeHtml(lines[i].trim().replace(/^[-*+]\s+/, "")))}</li>`
          );
          i += 1;
        }
        output.push(`<ul>${items.join("")}</ul>`);
        continue;
      }

      if (/^\d+\.\s+/.test(trimmed)) {
        const items = [];
        while (i < lines.length && /^\d+\.\s+/.test(lines[i].trim())) {
          items.push(
            `<li>${renderInlineMarkdown(escapeHtml(lines[i].trim().replace(/^\d+\.\s+/, "")))}</li>`
          );
          i += 1;
        }
        output.push(`<ol>${items.join("")}</ol>`);
        continue;
      }

      const paraLines = [];
      while (i < lines.length) {
        const current = lines[i].trim();
        if (
          !current ||
          /^\u0000CB\d+\u0000$/.test(current) ||
          /^(#{1,4})\s+/.test(current) ||
          /^[-*+]\s+/.test(current) ||
          /^\d+\.\s+/.test(current) ||
          current.startsWith(">") ||
          /^(\*{3,}|-{3,}|_{3,})$/.test(current)
        ) {
          break;
        }
        paraLines.push(renderInlineMarkdown(escapeHtml(lines[i])));
        i += 1;
      }
      output.push(`<p>${paraLines.join("<br />")}</p>`);
    }

    return { html: output.join("\n"), rawCodeTexts };
  }

  // ---------- Theme & Language ----------

  function applyTheme(theme) {
    const valid = theme === "light" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", valid);
    localStorage.setItem(STORAGE_KEYS.theme, valid);
    el.themeLabel.textContent = valid === "dark" ? "Light Mode" : "Dark Mode";
    const metaTheme = document.querySelector('meta[name="theme-color"]');
    if (metaTheme) {
      metaTheme.setAttribute("content", valid === "dark" ? "#0A0E1C" : "#F5F7FC");
    }
  }

  function toggleTheme() {
    const current = document.documentElement.getAttribute("data-theme") || "dark";
    applyTheme(current === "dark" ? "light" : "dark");
  }

  function initPreferences() {
    const savedTheme = localStorage.getItem(STORAGE_KEYS.theme) || "dark";
    applyTheme(savedTheme);

    const savedLang = localStorage.getItem(STORAGE_KEYS.language) || "auto";
    if (["auto", "en", "hi", "gu"].includes(savedLang)) {
      el.languageSelect.value = savedLang;
    }
  }

  // ---------- Sidebar Control ----------

  function toggleSidebar() {
    if (isMobile()) {
      el.appShell.classList.toggle("mobile-sidebar-open");
    } else {
      el.appShell.classList.toggle("sidebar-collapsed");
    }
  }

  function closeMobileSidebar() {
    el.appShell.classList.remove("mobile-sidebar-open");
  }

  // ---------- Voice Output (Text-to-Speech) ----------

  function stopSpeaking() {
    if ("speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    if (state.activeSpeakBtn) {
      state.activeSpeakBtn.classList.remove("speaking");
      const label = state.activeSpeakBtn.querySelector("span");
      if (label) label.textContent = "Listen";
      state.activeSpeakBtn = null;
    }
  }

  function toggleSpeakMessage(text, buttonEl, languageHint) {
    if (!("speechSynthesis" in window)) {
      showToast("Your browser does not support voice playback.");
      return;
    }

    if (state.activeSpeakBtn === buttonEl) {
      stopSpeaking();
      return;
    }

    stopSpeaking();

    const cleanText = stripMarkdownForSpeech(text);
    if (!cleanText) return;

    const utterance = new SpeechSynthesisUtterance(cleanText);
    const locale = guessSpeechLocale(cleanText, languageHint);
    utterance.lang = locale;
    utterance.rate = 0.98;

    const voices = window.speechSynthesis.getVoices();
    const langPrefix = locale.slice(0, 2).toLowerCase();
    const matchedVoice =
      voices.find((v) => v.lang.toLowerCase() === locale.toLowerCase()) ||
      voices.find((v) => v.lang.toLowerCase().startsWith(langPrefix));
    if (matchedVoice) {
      utterance.voice = matchedVoice;
    }

    state.activeSpeakBtn = buttonEl;
    buttonEl.classList.add("speaking");
    const label = buttonEl.querySelector("span");
    if (label) label.textContent = "Stop";

    utterance.onend = () => {
      if (state.activeSpeakBtn === buttonEl) stopSpeaking();
    };
    utterance.onerror = () => {
      if (state.activeSpeakBtn === buttonEl) stopSpeaking();
    };

    window.speechSynthesis.speak(utterance);
  }

  // ---------- Voice Input (Speech-to-Text) ----------

  function stopListening() {
    state.isListening = false;
    el.micBtn.classList.remove("listening");
    el.voiceStatusBar.hidden = true;
    if (state.recognition) {
      try {
        state.recognition.stop();
      } catch {
        // Ignore already-stopped recognition
      }
      state.recognition = null;
    }
  }

  function startListening() {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
      showToast("Voice input requires Chrome or Edge browser.");
      return;
    }

    stopSpeaking();

    const recognition = new SpeechRecognition();
    const selectedLang = el.languageSelect.value || "auto";
    recognition.lang = SPEECH_LOCALES[selectedLang] || "en-IN";
    recognition.interimResults = true;
    recognition.continuous = false;

    state.recognition = recognition;
    state.isListening = true;
    state.speechBaseText = el.messageInput.value.trim();

    el.micBtn.classList.add("listening");
    el.voiceStatusBar.hidden = false;
    const langName =
      selectedLang === "hi"
        ? "हिन्दी"
        : selectedLang === "gu"
          ? "ગુજરાતી"
          : "English";
    el.voiceStatusText.textContent = `Listening (${langName})... Speak now`;

    recognition.onresult = (event) => {
      let transcript = "";
      for (let i = 0; i < event.results.length; i += 1) {
        transcript += event.results[i][0].transcript;
      }
      const prefix = state.speechBaseText ? `${state.speechBaseText} ` : "";
      el.messageInput.value = `${prefix}${transcript.trim()}`;
      autoResizeInput();
    };

    recognition.onerror = (event) => {
      if (event.error === "not-allowed" || event.error === "service-not-allowed") {
        showToast("Microphone access denied. Allow mic permission in browser settings.");
      } else if (event.error === "no-speech") {
        showToast("No speech detected. Try speaking again.");
      } else if (event.error !== "aborted") {
        showToast("Voice recognition error. Please try again.");
      }
      stopListening();
    };

    recognition.onend = () => {
      stopListening();
      el.messageInput.focus();
    };

    try {
      recognition.start();
    } catch {
      stopListening();
      showToast("Could not start microphone.");
    }
  }

  function toggleListening() {
    if (state.isListening) {
      stopListening();
    } else {
      startListening();
    }
  }

  // ---------- Photo / Video Upload Selection ----------

  function clearSelectedAttachment() {
    if (state.selectedPreviewUrl) {
      URL.revokeObjectURL(state.selectedPreviewUrl);
      state.selectedPreviewUrl = null;
    }
    state.selectedFile = null;
    el.mediaInput.value = "";
    el.attachmentPreviewBar.hidden = true;
    el.attachmentThumbWrap.innerHTML = "";
    autoResizeInput();
  }

  function selectMediaFile(file) {
    if (!file) return;

    const kind = detectMediaKind(file);
    if (!kind) {
      showToast("Please upload a photo (JPG, PNG, WEBP, GIF) or video (MP4, WEBM, MOV).");
      return;
    }

    const limit = kind === "video" ? MAX_VIDEO_BYTES : MAX_IMAGE_BYTES;
    if (file.size > limit) {
      const limitMb = kind === "video" ? 25 : 10;
      showToast(`File is too large. Max ${kind} size is ${limitMb} MB.`);
      return;
    }

    clearSelectedAttachment();

    state.selectedFile = file;
    const previewUrl = URL.createObjectURL(file);
    state.selectedPreviewUrl = previewUrl;

    el.attachmentThumbWrap.innerHTML = "";
    if (kind === "video") {
      const video = document.createElement("video");
      video.src = previewUrl;
      video.muted = true;
      video.playsInline = true;
      el.attachmentThumbWrap.appendChild(video);
    } else {
      const img = document.createElement("img");
      img.src = previewUrl;
      img.alt = "Selected photo preview";
      el.attachmentThumbWrap.appendChild(img);
    }

    el.attachmentName.textContent = file.name || (kind === "video" ? "video" : "photo");
    el.attachmentSub.textContent = `${kind === "video" ? "Video" : "Photo"} · ${formatFileSize(file.size)}`;
    el.attachmentPreviewBar.hidden = false;

    autoResizeInput();
    el.messageInput.focus();
  }

  // ---------- Image Lightbox ----------

  function openLightbox(url) {
    el.lightboxImg.src = url;
    el.imageLightbox.hidden = false;
  }

  function closeLightbox() {
    el.imageLightbox.hidden = true;
    el.lightboxImg.src = "";
  }

  function userChatStorageKey() {
    return state.currentUser
      ? `${STORAGE_KEYS.activeChatId}_${state.currentUser.id}`
      : STORAGE_KEYS.activeChatId;
  }

  function getInitials(name) {
    const parts = String(name || "U").trim().split(/\s+/);
    if (parts.length >= 2) {
      return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
    }
    return (parts[0] || "U").slice(0, 2).toUpperCase();
  }

  function setAuthError(message) {
    if (!message) {
      el.authError.textContent = "";
      el.authError.hidden = true;
      return;
    }
    el.authError.textContent = message;
    el.authError.hidden = false;
  }

  function switchAuthTab(mode) {
    const isLogin = mode === "login";
    setAuthError("");
    el.tabLogin.classList.toggle("active", isLogin);
    el.tabLogin.setAttribute("aria-selected", String(isLogin));
    el.tabRegister.classList.toggle("active", !isLogin);
    el.tabRegister.setAttribute("aria-selected", String(!isLogin));
    el.loginForm.hidden = !isLogin;
    el.registerForm.hidden = isLogin;
    (isLogin ? el.loginEmail : el.registerName).focus();
  }

  function showAuthScreen(mode = "login") {
    stopSpeaking();
    stopListening();
    clearSelectedAttachment();
    state.currentUser = null;
    state.conversations = [];
    state.activeConversationId = null;
    el.conversationList.innerHTML = "";
    el.messagesList.innerHTML = "";
    showWelcomeView();
    el.appShell.hidden = true;
    el.authScreen.hidden = false;
    switchAuthTab(mode);
  }

  async function enterAuthenticatedApp(user) {
    state.currentUser = user;
    el.userAvatar.textContent = getInitials(user.name);
    el.userNameDisplay.textContent = user.name;
    el.userEmailDisplay.textContent = user.email;
    el.authScreen.hidden = true;
    el.appShell.hidden = false;
    setAuthError("");

    await checkHealth();
    await loadConversations();

    const savedChatId = localStorage.getItem(userChatStorageKey());
    if (savedChatId && state.conversations.some((c) => c.id === savedChatId)) {
      await openConversation(savedChatId);
    } else {
      startNewChat();
    }
  }

  async function handleLoginSubmit(e) {
    e.preventDefault();
    setAuthError("");
    const email = el.loginEmail.value.trim();
    const password = el.loginPassword.value;
    if (!email || !password) {
      setAuthError("Please enter both your email and password.");
      return;
    }

    el.loginSubmitBtn.disabled = true;
    try {
      const data = await apiRequest("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
        skipAuthRedirect: true,
      });
      el.loginForm.reset();
      await enterAuthenticatedApp(data.user);
      showToast(`Welcome back, ${data.user.name}!`);
    } catch (err) {
      setAuthError(err.message || "Could not sign in.");
    } finally {
      el.loginSubmitBtn.disabled = false;
    }
  }

  async function handleRegisterSubmit(e) {
    e.preventDefault();
    setAuthError("");
    const name = el.registerName.value.trim();
    const email = el.registerEmail.value.trim();
    const password = el.registerPassword.value;
    if (name.length < 2) {
      setAuthError("Please enter your name (at least 2 characters).");
      return;
    }
    if (!email || !email.includes("@")) {
      setAuthError("Please enter a valid email address.");
      return;
    }
    if (password.length < 6) {
      setAuthError("Password must be at least 6 characters long.");
      return;
    }

    el.registerSubmitBtn.disabled = true;
    try {
      const data = await apiRequest("/api/auth/register", {
        method: "POST",
        body: JSON.stringify({ name, email, password }),
        skipAuthRedirect: true,
      });
      el.registerForm.reset();
      await enterAuthenticatedApp(data.user);
      showToast(`Account created! Welcome, ${data.user.name}.`);
    } catch (err) {
      setAuthError(err.message || "Could not create account.");
    } finally {
      el.registerSubmitBtn.disabled = false;
    }
  }

  async function handleLogout() {
    try {
      await apiRequest("/api/auth/logout", {
        method: "POST",
        skipAuthRedirect: true,
      });
    } catch {
      // Clear local UI even if network fails
    }
    showAuthScreen("login");
    showToast("Signed out.");
  }

  // ---------- API Client ----------

  async function apiRequest(path, options = {}) {
    const { skipAuthRedirect = false, ...fetchOptions } = options;
    const isFormData = fetchOptions.body instanceof FormData;
    const headers = isFormData
      ? { ...(fetchOptions.headers || {}) }
      : { "Content-Type": "application/json", ...(fetchOptions.headers || {}) };

    const response = await fetch(`${API_BASE}${path}`, {
      credentials: "same-origin",
      ...fetchOptions,
      headers,
    });

    let data = null;
    try {
      data = await response.json();
    } catch {
      data = null;
    }

    if (!response.ok) {
      if (response.status === 401 && !skipAuthRedirect) {
        showAuthScreen("login");
        showToast("Please sign in to continue.");
      }
      const errorMessage =
        data?.error?.message ||
        data?.detail ||
        `Request failed with status ${response.status}.`;
      const error = new Error(errorMessage);
      error.status = response.status;
      error.code = data?.error?.code || "API_ERROR";
      throw error;
    }

    return data;
  }

  async function checkHealth() {
    try {
      const data = await apiRequest("/api/health", { skipAuthRedirect: true });
      state.health = data;
      el.appVersionBadge.textContent = `v${data.version}`;
      if (el.authVersionBadge) el.authVersionBadge.textContent = `v${data.version}`;

      if (data.database !== "connected") {
        el.statusDot.className = "status-dot offline";
        el.statusText.textContent = "Database issue";
        return;
      }

      if (data.ai_configured) {
        el.statusDot.className = "status-dot online";
        const labelProvider =
          data.ai_provider === "gemini"
            ? "Gemini"
            : data.ai_provider === "openai"
              ? "OpenAI"
              : "AI Ready";
        el.statusText.textContent = `Ready · ${labelProvider}`;
        el.configBanner.hidden = true;
      } else {
        el.statusDot.className = "status-dot warn";
        el.statusText.textContent = "Setup API key";
        el.configBanner.hidden = false;
      }
    } catch {
      el.statusDot.className = "status-dot offline";
      el.statusText.textContent = "Backend offline";
    }
  }

  // ---------- Sidebar History Rendering ----------

  async function loadConversations() {
    try {
      const list = await apiRequest("/api/chats");
      state.conversations = Array.isArray(list) ? list : [];
      renderConversationList();
    } catch (err) {
      showToast(err.message || "Could not load chat history.");
    }
  }

  function renderConversationList() {
    el.conversationList.innerHTML = "";
    if (!state.conversations.length) {
      el.emptyHistory.hidden = false;
      return;
    }
    el.emptyHistory.hidden = true;

    let lastGroup = "";
    for (const conv of state.conversations) {
      const group = getHistoryGroupLabel(conv.updated_at);
      if (group !== lastGroup) {
        const groupHeading = document.createElement("div");
        groupHeading.className = "history-group-label";
        groupHeading.textContent = group;
        el.conversationList.appendChild(groupHeading);
        lastGroup = group;
      }

      const item = document.createElement("div");
      item.className = "history-item";
      item.setAttribute("role", "listitem");
      if (conv.id === state.activeConversationId) {
        item.classList.add("active");
      }

      const openBtn = document.createElement("button");
      openBtn.type = "button";
      openBtn.className = "history-open-btn";
      openBtn.title = conv.title;
      openBtn.addEventListener("click", () => openConversation(conv.id));

      const titleSpan = document.createElement("span");
      titleSpan.className = "history-title";
      titleSpan.textContent = conv.title;

      const metaSpan = document.createElement("span");
      metaSpan.className = "history-meta";
      const countText = conv.message_count === 1 ? "1 msg" : `${conv.message_count} msgs`;
      metaSpan.textContent = `${formatShortDate(conv.updated_at)} · ${countText}`;

      openBtn.appendChild(titleSpan);
      openBtn.appendChild(metaSpan);

      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "history-delete-btn";
      delBtn.setAttribute("aria-label", `Delete conversation ${conv.title}`);
      delBtn.title = "Delete chat";
      delBtn.innerHTML = `
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
          <polyline points="3 6 5 6 21 6"></polyline>
          <path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"></path>
          <path d="M10 11v6"></path>
          <path d="M14 11v6"></path>
          <path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"></path>
        </svg>
      `;
      delBtn.addEventListener("click", (e) => {
        e.stopPropagation();
        requestDeleteConversation(conv.id);
      });

      item.appendChild(openBtn);
      item.appendChild(delBtn);
      el.conversationList.appendChild(item);
    }
  }

  // ---------- Message Rendering ----------

  function createAssistantAvatar() {
    const avatar = document.createElement("div");
    avatar.className = "assistant-avatar";
    avatar.setAttribute("aria-hidden", "true");
    avatar.innerHTML = `
      <svg viewBox="0 0 32 32" fill="none">
        <path d="M8 23V9L16 18L24 9V23" stroke="#FFFFFF" stroke-width="2.7" stroke-linecap="round" stroke-linejoin="round"/>
        <circle cx="16" cy="7" r="1.9" fill="#38BDF8"/>
      </svg>
    `;
    return avatar;
  }

  function showThreadView() {
    el.welcomeView.hidden = true;
    el.messagesList.hidden = false;
  }

  function showWelcomeView() {
    el.messagesList.innerHTML = "";
    el.messagesList.hidden = true;
    el.welcomeView.hidden = false;
  }

  function buildAttachmentsElement(attachments) {
    const container = document.createElement("div");
    container.className = "message-attachments";

    for (const att of attachments) {
      if (att.media_type === "video") {
        const video = document.createElement("video");
        video.className = "msg-media-video";
        video.src = att.url;
        video.controls = true;
        video.preload = "metadata";
        container.appendChild(video);
      } else {
        const img = document.createElement("img");
        img.className = "msg-media-image";
        img.src = att.url;
        img.alt = att.original_filename || "Uploaded photo";
        img.loading = "lazy";
        img.addEventListener("click", () => openLightbox(att.url));
        container.appendChild(img);
      }
    }
    return container;
  }

  function appendUserMessage(content, createdAt, attachments = []) {
    showThreadView();
    const row = document.createElement("div");
    row.className = "message-row user";

    const body = document.createElement("div");
    body.className = "message-body";

    const bubble = document.createElement("div");
    bubble.className = "message-bubble user";

    if (attachments && attachments.length > 0) {
      bubble.appendChild(buildAttachmentsElement(attachments));
    }

    if (content && content.trim()) {
      const textDiv = document.createElement("div");
      textDiv.textContent = content;
      bubble.appendChild(textDiv);
    }

    const meta = document.createElement("div");
    meta.className = "message-meta";
    if (createdAt) {
      const timeSpan = document.createElement("span");
      timeSpan.textContent = formatTime(createdAt);
      meta.appendChild(timeSpan);
    }

    body.appendChild(bubble);
    body.appendChild(meta);
    row.appendChild(body);
    el.messagesList.appendChild(row);
    return row;
  }

  function appendAssistantMessage(content, { createdAt = null, languageUsed = null } = {}) {
    showThreadView();
    const row = document.createElement("div");
    row.className = "message-row assistant";
    row.appendChild(createAssistantAvatar());

    const body = document.createElement("div");
    body.className = "message-body";

    const bubble = document.createElement("div");
    bubble.className = "message-bubble assistant";
    const rendered = renderMarkdown(content);
    bubble.innerHTML = rendered.html;

    bubble.querySelectorAll(".code-copy-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const idx = Number(btn.getAttribute("data-copy-code"));
        const codeText = rendered.rawCodeTexts[idx] ?? "";
        try {
          await copyToClipboard(codeText);
          btn.textContent = "Copied!";
          setTimeout(() => {
            btn.textContent = "Copy code";
          }, 1600);
        } catch {
          showToast("Could not copy code.");
        }
      });
    });

    const meta = document.createElement("div");
    meta.className = "message-meta";

    if (languageUsed && LANGUAGE_LABELS[languageUsed]) {
      const badge = document.createElement("span");
      badge.className = "lang-tag";
      badge.textContent = LANGUAGE_LABELS[languageUsed];
      meta.appendChild(badge);
    }

    if (createdAt) {
      const timeSpan = document.createElement("span");
      timeSpan.textContent = formatTime(createdAt);
      meta.appendChild(timeSpan);
    }

    // Listen / Speak button (Text-to-Speech)
    const speakBtn = document.createElement("button");
    speakBtn.type = "button";
    speakBtn.className = "msg-action-btn";
    speakBtn.innerHTML = `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"></polygon>
        <path d="M15.54 8.46a5 5 0 0 1 0 7.07"></path>
        <path d="M19.07 4.93a10 10 0 0 1 0 14.14"></path>
      </svg>
      <span>Listen</span>
    `;
    speakBtn.addEventListener("click", () => {
      toggleSpeakMessage(content, speakBtn, languageUsed || "auto");
    });
    meta.appendChild(speakBtn);

    // Copy button
    const copyBtn = document.createElement("button");
    copyBtn.type = "button";
    copyBtn.className = "msg-action-btn";
    copyBtn.innerHTML = `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <rect x="9" y="9" width="13" height="13" rx="2"></rect>
        <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path>
      </svg>
      <span>Copy</span>
    `;
    copyBtn.addEventListener("click", async () => {
      try {
        await copyToClipboard(content);
        const label = copyBtn.querySelector("span");
        label.textContent = "Copied!";
        showToast("Response copied to clipboard.");
        setTimeout(() => {
          label.textContent = "Copy";
        }, 1600);
      } catch {
        showToast("Unable to copy response.");
      }
    });
    meta.appendChild(copyBtn);

    body.appendChild(bubble);
    body.appendChild(meta);
    row.appendChild(body);
    el.messagesList.appendChild(row);
    return row;
  }

  function appendTypingIndicator(labelText = "NexusMind is thinking...") {
    showThreadView();
    const row = document.createElement("div");
    row.className = "message-row assistant";
    row.id = "typingIndicatorRow";
    row.appendChild(createAssistantAvatar());

    const body = document.createElement("div");
    body.className = "message-body";

    const indicator = document.createElement("div");
    indicator.className = "typing-indicator";
    indicator.innerHTML = `
      <div class="typing-dots" aria-hidden="true">
        <span></span><span></span><span></span>
      </div>
      <span>${escapeHtml(labelText)}</span>
    `;

    body.appendChild(indicator);
    row.appendChild(body);
    el.messagesList.appendChild(row);
    scrollToBottom(true);
    return row;
  }

  function removeTypingIndicator() {
    const existing = document.getElementById("typingIndicatorRow");
    if (existing) existing.remove();
  }

  function appendErrorMessage(messageText, onRetry) {
    showThreadView();
    const row = document.createElement("div");
    row.className = "message-row assistant error-row";
    row.appendChild(createAssistantAvatar());

    const body = document.createElement("div");
    body.className = "message-body";

    const bubble = document.createElement("div");
    bubble.className = "message-bubble error";
    bubble.innerHTML = `
      <div class="error-header">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
          <circle cx="12" cy="12" r="10"></circle>
          <line x1="12" y1="8" x2="12" y2="12"></line>
          <line x1="12" y1="16" x2="12.01" y2="16"></line>
        </svg>
        <span>Could not generate a response</span>
      </div>
      <div>${escapeHtml(messageText)}</div>
    `;

    const meta = document.createElement("div");
    meta.className = "message-meta";

    if (typeof onRetry === "function") {
      const retryBtn = document.createElement("button");
      retryBtn.type = "button";
      retryBtn.className = "msg-action-btn retry";
      retryBtn.innerHTML = `
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
          <polyline points="23 4 23 10 17 10"></polyline>
          <path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"></path>
        </svg>
        <span>Retry</span>
      `;
      retryBtn.addEventListener("click", () => {
        onRetry();
      });
      meta.appendChild(retryBtn);
    }

    body.appendChild(bubble);
    body.appendChild(meta);
    row.appendChild(body);
    el.messagesList.appendChild(row);
    scrollToBottom(true);
    return row;
  }

  // ---------- Conversation Actions ----------

  function startNewChat() {
    stopSpeaking();
    stopListening();
    clearSelectedAttachment();
    state.activeConversationId = null;
    state.activeTitle = "New Chat";
    localStorage.removeItem(userChatStorageKey());
    el.chatTitle.textContent = "New Chat";
    showWelcomeView();
    renderConversationList();
    closeMobileSidebar();
    el.messageInput.focus();
  }

  async function openConversation(conversationId) {
    stopSpeaking();
    stopListening();
    try {
      const detail = await apiRequest(`/api/chats/${encodeURIComponent(conversationId)}`);
      state.activeConversationId = detail.id;
      state.activeTitle = detail.title;
      localStorage.setItem(userChatStorageKey(), detail.id);
      el.chatTitle.textContent = detail.title;

      el.messagesList.innerHTML = "";
      if (!detail.messages || detail.messages.length === 0) {
        showWelcomeView();
      } else {
        for (const msg of detail.messages) {
          if (msg.role === "user") {
            appendUserMessage(msg.content, msg.created_at, msg.attachments || []);
          } else {
            appendAssistantMessage(msg.content, { createdAt: msg.created_at });
          }
        }
        scrollToBottom(true);
      }

      renderConversationList();
      closeMobileSidebar();
    } catch (err) {
      if (err.status === 404) {
        localStorage.removeItem(userChatStorageKey());
        startNewChat();
        await loadConversations();
      } else {
        showToast(err.message || "Could not open conversation.");
      }
    }
  }

  function requestDeleteConversation(conversationId) {
    state.pendingDeleteId = conversationId;
    el.deleteModal.hidden = false;
    el.confirmDeleteBtn.focus();
  }

  function closeDeleteModal() {
    state.pendingDeleteId = null;
    el.deleteModal.hidden = true;
  }

  async function confirmDeleteConversation() {
    const idToDelete = state.pendingDeleteId;
    if (!idToDelete) return;
    closeDeleteModal();

    try {
      await apiRequest(`/api/chats/${encodeURIComponent(idToDelete)}`, {
        method: "DELETE",
      });
      if (state.activeConversationId === idToDelete) {
        startNewChat();
      }
      await loadConversations();
      showToast("Conversation deleted.");
    } catch (err) {
      showToast(err.message || "Failed to delete conversation.");
    }
  }

  // ---------- Sending Messages & Retry ----------

  function autoResizeInput() {
    const input = el.messageInput;
    input.style.height = "auto";
    input.style.height = `${Math.min(input.scrollHeight, 180)}px`;

    const len = input.value.length;
    if (len > MAX_MESSAGE_LENGTH * 0.75) {
      el.charCounter.hidden = false;
      el.charCounter.textContent = `${len} / ${MAX_MESSAGE_LENGTH}`;
      el.charCounter.classList.toggle("limit", len >= MAX_MESSAGE_LENGTH);
    } else {
      el.charCounter.hidden = true;
    }

    const hasContent = input.value.trim().length > 0 || state.selectedFile !== null;
    el.sendBtn.disabled = state.isSending || !hasContent;
  }

  function setSendingState(sending) {
    state.isSending = sending;
    el.sendBtn.classList.toggle("loading", sending);
    el.attachBtn.disabled = sending;
    el.micBtn.disabled = sending;
    el.messageInput.disabled = sending;
    autoResizeInput();
  }

  async function sendMessage(
    text,
    { existingUserRow = null, existingErrorRow = null, languageOverride = null, fileOverride = null } = {}
  ) {
    if (state.isSending) return;
    stopListening();

    const trimmed = String(text || "").trim();
    const attachedFile = fileOverride || state.selectedFile;

    if (!trimmed && !attachedFile) return;

    if (trimmed.length > MAX_MESSAGE_LENGTH) {
      showToast(`Message exceeds ${MAX_MESSAGE_LENGTH} characters.`);
      return;
    }

    if (existingErrorRow) {
      existingErrorRow.remove();
    }

    // Build instant local preview attachment for optimistic rendering
    let localAttachments = [];
    let tempObjectUrl = null;
    if (!existingUserRow && attachedFile) {
      const kind = detectMediaKind(attachedFile) || "image";
      tempObjectUrl = URL.createObjectURL(attachedFile);
      localAttachments = [
        {
          media_type: kind,
          url: tempObjectUrl,
          original_filename: attachedFile.name,
        },
      ];
    }

    const userRow =
      existingUserRow || appendUserMessage(trimmed, new Date().toISOString(), localAttachments);

    if (!existingUserRow) {
      el.messageInput.value = "";
      clearSelectedAttachment();
      autoResizeInput();
    }

    setSendingState(true);
    const mediaKind = attachedFile ? detectMediaKind(attachedFile) : null;
    const loadingText =
      mediaKind === "video"
        ? "Analyzing your video..."
        : mediaKind === "image"
          ? "Analyzing your photo..."
          : "NexusMind is thinking...";
    appendTypingIndicator(loadingText);

    const selectedLanguage = languageOverride || el.languageSelect.value || "auto";

    try {
      let result;
      if (attachedFile) {
        const formData = new FormData();
        formData.append("file", attachedFile);
        formData.append("message", trimmed);
        formData.append("language", selectedLanguage);
        if (state.activeConversationId) {
          formData.append("conversation_id", state.activeConversationId);
        }
        result = await apiRequest("/api/chat/multimodal", {
          method: "POST",
          body: formData,
        });
      } else {
        result = await apiRequest("/api/chat", {
          method: "POST",
          body: JSON.stringify({
            message: trimmed,
            conversation_id: state.activeConversationId,
            language: selectedLanguage,
          }),
        });
      }

      removeTypingIndicator();

      const userTimeEl = userRow.querySelector(".message-meta span");
      if (userTimeEl && result.user_message?.created_at) {
        userTimeEl.textContent = formatTime(result.user_message.created_at);
      }

      // Swap temporary blob preview with persistent backend attachment URL
      if (result.user_message?.attachments?.length) {
        const bubble = userRow.querySelector(".message-bubble.user");
        if (bubble) {
          const oldMedia = bubble.querySelector(".message-attachments");
          const freshMedia = buildAttachmentsElement(result.user_message.attachments);
          if (oldMedia) {
            bubble.replaceChild(freshMedia, oldMedia);
          } else {
            bubble.insertBefore(freshMedia, bubble.firstChild);
          }
        }
      }
      if (tempObjectUrl) {
        URL.revokeObjectURL(tempObjectUrl);
      }

      state.activeConversationId = result.conversation_id;
      state.activeTitle = result.conversation_title;
      el.chatTitle.textContent = result.conversation_title;
      localStorage.setItem(userChatStorageKey(), result.conversation_id);

      appendAssistantMessage(result.assistant_message.content, {
        createdAt: result.assistant_message.created_at,
        languageUsed: result.language_used,
      });
      scrollToBottom(true);

      await loadConversations();
    } catch (err) {
      removeTypingIndicator();
      const errorRow = appendErrorMessage(err.message || "Unable to reach NexusMind server.", () => {
        sendMessage(trimmed, {
          existingUserRow: userRow,
          existingErrorRow: errorRow,
          languageOverride: selectedLanguage,
          fileOverride: attachedFile,
        });
      });
      scrollToBottom(true);
    } finally {
      setSendingState(false);
      el.messageInput.focus();
    }
  }

  // ---------- Event Bindings ----------

  function bindEvents() {
    el.authThemeToggle.addEventListener("click", toggleTheme);
    el.tabLogin.addEventListener("click", () => switchAuthTab("login"));
    el.tabRegister.addEventListener("click", () => switchAuthTab("register"));
    el.loginForm.addEventListener("submit", handleLoginSubmit);
    el.registerForm.addEventListener("submit", handleRegisterSubmit);
    el.logoutBtn.addEventListener("click", handleLogout);

    document.querySelectorAll(".pw-toggle-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const targetId = btn.getAttribute("data-toggle-pw");
        const input = document.getElementById(targetId);
        if (!input) return;
        const showing = input.type === "text";
        input.type = showing ? "password" : "text";
        btn.textContent = showing ? "Show" : "Hide";
      });
    });

    el.sidebarCollapseBtn.addEventListener("click", toggleSidebar);
    el.menuOpenBtn.addEventListener("click", toggleSidebar);
    el.sidebarBackdrop.addEventListener("click", closeMobileSidebar);

    el.brandHome.addEventListener("click", (e) => {
      e.preventDefault();
      startNewChat();
    });

    el.newChatBtn.addEventListener("click", startNewChat);
    el.sidebarThemeToggle.addEventListener("click", toggleTheme);
    el.topbarThemeToggle.addEventListener("click", toggleTheme);

    el.languageSelect.addEventListener("change", () => {
      localStorage.setItem(STORAGE_KEYS.language, el.languageSelect.value);
      const selectedText = el.languageSelect.options[el.languageSelect.selectedIndex].text;
      showToast(`Reply language: ${selectedText}`);
    });

    el.dismissBannerBtn.addEventListener("click", () => {
      el.configBanner.hidden = true;
    });

    // Media upload controls
    el.attachBtn.addEventListener("click", () => {
      if (!state.isSending) el.mediaInput.click();
    });
    el.mediaInput.addEventListener("change", () => {
      const file = el.mediaInput.files && el.mediaInput.files[0];
      if (file) selectMediaFile(file);
    });
    el.removeAttachmentBtn.addEventListener("click", clearSelectedAttachment);

    // Drag & drop photo/video onto composer
    ["dragenter", "dragover"].forEach((evtName) => {
      el.chatForm.addEventListener(evtName, (e) => {
        e.preventDefault();
        el.chatForm.classList.add("drag-over");
      });
    });
    ["dragleave", "drop"].forEach((evtName) => {
      el.chatForm.addEventListener(evtName, (e) => {
        e.preventDefault();
        el.chatForm.classList.remove("drag-over");
      });
    });
    el.chatForm.addEventListener("drop", (e) => {
      const file = e.dataTransfer?.files?.[0];
      if (file) selectMediaFile(file);
    });

    // Paste image screenshot directly into message box
    el.messageInput.addEventListener("paste", (e) => {
      const items = e.clipboardData?.items;
      if (!items) return;
      for (const item of items) {
        if (item.kind === "file" && (item.type.startsWith("image/") || item.type.startsWith("video/"))) {
          const pastedFile = item.getAsFile();
          if (pastedFile) {
            e.preventDefault();
            selectMediaFile(pastedFile);
            break;
          }
        }
      }
    });

    // Voice input controls
    el.micBtn.addEventListener("click", toggleListening);
    el.voiceStopBtn.addEventListener("click", stopListening);

    // Starter prompt cards
    document.querySelectorAll(".starter-card").forEach((card) => {
      card.addEventListener("click", () => {
        const prompt = card.getAttribute("data-prompt");
        if (prompt) {
          sendMessage(prompt);
        }
      });
    });

    // Message input & submit
    el.messageInput.addEventListener("input", autoResizeInput);
    el.messageInput.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        if (!el.sendBtn.disabled) {
          el.chatForm.requestSubmit();
        }
      }
    });

    el.chatForm.addEventListener("submit", (e) => {
      e.preventDefault();
      sendMessage(el.messageInput.value);
    });

    // Delete modal controls
    el.cancelDeleteBtn.addEventListener("click", closeDeleteModal);
    el.confirmDeleteBtn.addEventListener("click", confirmDeleteConversation);
    el.deleteModal.addEventListener("click", (e) => {
      if (e.target === el.deleteModal) {
        closeDeleteModal();
      }
    });

    // Image lightbox controls
    el.closeLightboxBtn.addEventListener("click", closeLightbox);
    el.imageLightbox.addEventListener("click", (e) => {
      if (e.target === el.imageLightbox) {
        closeLightbox();
      }
    });

    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        if (!el.imageLightbox.hidden) closeLightbox();
        if (!el.deleteModal.hidden) closeDeleteModal();
        closeMobileSidebar();
      }
    });

    // Preload speech synthesis voices
    if ("speechSynthesis" in window) {
      window.speechSynthesis.getVoices();
    }
  }

  // ---------- Bootstrap ----------

  async function init() {
    initPreferences();
    bindEvents();
    autoResizeInput();

    await checkHealth();

    try {
      const user = await apiRequest("/api/auth/me", { skipAuthRedirect: true });
      await enterAuthenticatedApp(user);
    } catch {
      showAuthScreen("login");
    }
  }

  init();
})();
