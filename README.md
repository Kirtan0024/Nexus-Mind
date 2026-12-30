# NexusMind v1.0.0

**Multilingual AI Assistant Web Application** built with **Python (FastAPI)**, **SQLAlchemy**, **SQLite**, and a modern **HTML5 / CSS3 / JavaScript** interface.

NexusMind v1.0.0 establishes a clean, modular, secure foundation for an all-in-one AI assistant platform, enabling users to ask questions naturally in **English**, **Hindi (हिन्दी)**, and **Gujarati (ગુજરાતી)** — with persistent chat history, configurable AI providers, and a refined dark navy/purple and light interface.

---

## Table of Contents

- [Project Objectives](#project-objectives)
- [Features (v1.0.0)](#features-v100)
- [Technology Stack](#technology-stack)
- [Architecture](#architecture)
- [Folder Structure](#folder-structure)
- [Installation Guide (Windows)](#installation-guide-windows)
- [API Configuration](#api-configuration)
- [Running Locally](#running-locally)
- [API Documentation](#api-documentation)
- [Testing](#testing)
- [Screenshots](#screenshots)
- [Future Development Roadmap](#future-development-roadmap)
- [Version Information](#version-information)

---

## Project Objectives

1. Provide a fast, understandable AI assistant accessible to users who prefer their native language (**English**, **Hindi**, or **Gujarati**).
2. Keep the backend cleanly modularized so future capabilities (PostgreSQL, authentication, voice, PDF/document analysis, image understanding, web search, plugins, mobile apps) plug in without rebuilding the core.
3. Follow security best practices from day one: secret management via environment variables, safe logging, strict validation, rate limiting, timeouts, and XSS-safe rendering.

---

## Features (v1.0.0)

- **Intelligent AI Chatbot** — Real API-powered answers across general knowledge, education, science, technology, and math, with full conversation context and graceful error handling.
- **Multilingual Support** — English, Hindi (`हिन्दी`), and Gujarati (`ગુજરાતી`) with automatic Unicode script detection, manual language selector, Romanized Hindi/Gujarati hints, and context preservation when switching languages mid-chat.
- **Chat History Management** — Create new chats, auto-title conversations, grouped history sidebar (`Today`, `Yesterday`, `Previous 7 Days`, `Earlier`), reopen previous threads with full context, message timestamps, and custom delete confirmation modal.
- **Polished AI Response Experience** — Animated typing indicator, XSS-safe Markdown rendering (headings, lists, tables, blockquotes, inline & fenced code blocks), copy response and copy code buttons, and inline **Retry** on failed requests.
- **Modern Responsive UI** — Custom NexusMind SVG branding, default **Dark Navy/Purple** theme + **Light Mode**, desktop collapsible sidebar, mobile slide-over drawer, and crisp Unicode typography (`Inter`, `Noto Sans Devanagari`, `Noto Sans Gujarati`, `JetBrains Mono`).
- **Atomic Persistence** — Failed AI requests never create duplicate user messages or orphan conversations, making retries clean and reliable.

---

## Technology Stack

| Layer | Technology |
| --- | --- |
| Backend | Python 3.11+, FastAPI, Uvicorn |
| Validation & Config | Pydantic v2, pydantic-settings |
| Database / ORM | SQLAlchemy 2.0, SQLite (local dev), PostgreSQL-ready |
| AI Integration | `httpx` async client (Google Gemini, OpenAI, OpenAI-compatible APIs) |
| Frontend | HTML5, CSS3, Vanilla JavaScript (no build step required) |
| Testing | pytest, pytest-asyncio |
| Source Control | Git & GitHub |

---

## Architecture

```text
Browser (HTML / CSS / JS)
   │
   ├── GET  /                              → Serves NexusMind frontend
   ├── GET  /api/health                    → Service health & safe config status
   ├── POST /api/chat                      → Rate-limited AI chat endpoint
   └── /api/chats/*                        → Conversation history CRUD endpoints
         │
         ▼
FastAPI Routes (backend/routes/)
   │
   ▼
Chat Service (backend/chat_service.py)
   ├── Language Module (backend/language.py)  → Detection + system prompt
   ├── AI Service (backend/ai_service.py)     → Gemini / OpenAI / Compatible API
   └── Database (backend/database.py, models.py) → SQLite / PostgreSQL via SQLAlchemy
```

### Key Architectural Decisions

- **Provider Abstraction**: `BaseAIProvider` in `backend/ai_service.py` isolates external LLM HTTP calls from route handlers. Switch providers purely through `.env`.
- **PostgreSQL Readiness**: UUID string primary keys, timezone-aware UTC timestamps, `pool_pre_ping=True`, and environment-driven `DATABASE_URL` allow migrating from SQLite to PostgreSQL without rewriting models.
- **Security Controls**: `SecretStr` keeps API keys masked, `SecretRedactingFilter` strips secrets from logs, Gemini keys are sent in the `x-goog-api-key` header (never in URLs), and no user code is ever executed.

---

## Folder Structure

```text
NexusMind/
├── backend/
│   ├── __init__.py
│   ├── main.py              # FastAPI app factory, lifespan, middleware, static mount
│   ├── version.py           # Single source of truth for version 1.0.0
│   ├── config.py            # Environment-based Pydantic Settings
│   ├── database.py          # SQLAlchemy engine, sessions, SQLite/PostgreSQL setup
│   ├── models.py            # Conversation & Message ORM models
│   ├── schemas.py           # Request/response schemas & validation
│   ├── language.py          # English/Hindi/Gujarati detection & prompt builder
│   ├── ai_service.py        # Configurable AI provider clients
│   ├── chat_service.py      # Conversation & chat orchestration logic
│   ├── exceptions.py        # Custom exceptions, JSON error handlers, safe logging
│   ├── rate_limiter.py      # Sliding-window API rate limiter
│   └── routes/
│       ├── __init__.py
│       ├── chat.py          # GET /api/health, POST /api/chat
│       └── conversations.py # /api/chats CRUD endpoints
├── frontend/
│   ├── favicon.svg
│   ├── index.html
│   ├── style.css
│   └── script.js
├── data/
│   └── .gitkeep             # Stores nexusmind.db locally (gitignored)
├── tests/
│   ├── __init__.py
│   ├── conftest.py
│   ├── test_health.py
│   ├── test_language.py
│   ├── test_conversations.py
│   ├── test_chat.py
│   ├── test_ai_service.py
│   └── test_integration_live.py
├── .env                     # Local secrets (gitignored)
├── .env.example             # Committed configuration template
├── .gitignore
├── requirements.txt
├── README.md
└── CHANGELOG.md
```

---

## Installation Guide (Windows)

Open **PowerShell** inside VS Code in the `NexusMind` folder:

```powershell
# 1. Create a virtual environment
python -m venv .venv

# 2. Activate the virtual environment
.\.venv\Scripts\Activate.ps1

# 3. Upgrade pip and install dependencies
python -m pip install --upgrade pip
pip install -r requirements.txt

# 4. Create your local .env file (if not already present)
Copy-Item .env.example .env
```

> **Note:** If PowerShell blocks script execution when activating `.venv`, run:
> `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned`

---

## API Configuration

Open `.env` and add your real API key. **Never commit `.env` to GitHub.**

### Option 1: Google Gemini (Default)
Get a key from Google AI Studio (`https://aistudio.google.com/apikey`):
```env
AI_PROVIDER=gemini
AI_API_KEY=your_real_gemini_api_key
AI_MODEL=gemini-3.5-flash-lite
AI_BASE_URL=
```

### Option 2: OpenAI
```env
AI_PROVIDER=openai
AI_API_KEY=sk-your_real_openai_api_key
AI_MODEL=gpt-4o-mini
AI_BASE_URL=https://api.openai.com/v1
```

### Option 3: OpenAI-Compatible (Groq, OpenRouter, Ollama, etc.)
```env
AI_PROVIDER=openai_compatible
AI_API_KEY=your_real_provider_key
AI_MODEL=llama-3.3-70b-versatile
AI_BASE_URL=https://api.groq.com/openai/v1
```

---

## Running Locally

With `.venv` activated:

```powershell
uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

Then open your browser at:
- **NexusMind App:** http://127.0.0.1:8000
- **Interactive API Docs (Swagger):** http://127.0.0.1:8000/api/docs
- **Health Check:** http://127.0.0.1:8000/api/health

---

## API Documentation

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/api/health` | Check server health, version, DB connection, and safe AI config status |
| `POST` | `/api/chat` | Send a message (`message`, optional `conversation_id`, `language`) and receive an AI reply |
| `POST` | `/api/chats` | Create a new empty conversation |
| `GET` | `/api/chats` | List all saved conversations ordered by most recently updated |
| `GET` | `/api/chats/{conversation_id}` | Retrieve a single conversation with all messages |
| `GET` | `/api/chats/{conversation_id}/messages` | Retrieve chronological messages for a conversation |
| `DELETE` | `/api/chats/{conversation_id}` | Permanently delete a conversation and its messages |

### Example `POST /api/chat` Request
```json
{
  "message": "सौरमंडल के बारे में सरल शब्दों में बताइए।",
  "conversation_id": null,
  "language": "auto"
}
```

---

## Testing

Run the automated test suite (uses an isolated temporary SQLite database and mocked AI provider — no API credits required):

```powershell
pytest -v
```

To run the optional live AI API integration test after setting `AI_API_KEY` in `.env`:

```powershell
$env:RUN_LIVE_AI_TESTS="1"
pytest tests/test_integration_live.py -v
```

---

## Screenshots

_Add screenshots of the Dark Navy/Purple theme, Light Mode, multilingual chat (English/Hindi/Gujarati), and mobile layout after launching locally._

---

## Future Development Roadmap

Planned for versions after v1.0.0 (not implemented in v1.0.0):
- User authentication & multi-user accounts (`user_id` scoping)
- PostgreSQL + Alembic database migrations
- Streaming responses (SSE)
- Voice input & text-to-speech output
- PDF & document analysis
- Image understanding
- Web search integration
- Entertainment discovery (movies, trailers, music playlists)
- Custom assistants & plugin ecosystem
- Mobile applications (Android / iOS)

---

## Version Information

- **Application:** NexusMind
- **Current Version:** `1.0.0` (Semantic Versioning)
- **Changelog:** See [CHANGELOG.md](CHANGELOG.md)
"# Nexus-Mind" 
