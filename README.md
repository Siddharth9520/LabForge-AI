# 🔬 LabForge AI

> **AI Lab Manual & Experiment Generator for Engineering Mechanics**  
> Powered by IBM watsonx Orchestrate · RAG Architecture · Problem Statement PS-11

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.35%2B-red.svg)](https://streamlit.io)
[![IBM watsonx](https://img.shields.io/badge/IBM-watsonx%20Orchestrate-0062ff.svg)](https://www.ibm.com/products/watsonx-orchestrate)

---

## 📋 Table of Contents

1. [Overview](#overview)
2. [Architecture](#architecture)
3. [Project Structure](#project-structure)
4. [Quick Start](#quick-start)
5. [Configuration](#configuration)
6. [Features](#features)
7. [Deployment](#deployment)
8. [API Reference](#api-reference)
9. [Troubleshooting](#troubleshooting)

---

## Overview

**LabForge AI** is a production-ready Streamlit web application that serves as the frontend for a deployed **IBM watsonx Orchestrate** agent. It does **not** contain any AI model or backend logic of its own — it exclusively communicates with the live Orchestrate agent via REST API.

The agent uses **Retrieval-Augmented Generation (RAG)** to search a knowledge base of Engineering Mechanics lab manuals and generate:

- ✅ Complete, curriculum-aligned **Lab Manuals**
- ✅ **Viva voce questions** with detailed answers
- ✅ **Observation table** templates
- ✅ **Safety precautions** lists
- ✅ **Evaluation rubrics**
- ✅ **Virtual experiment** descriptions
- ✅ Custom queries against the lab manual knowledge base

---

## Technology Stack

| Layer | Technology |
|--------|------------|
| Frontend | Streamlit |
| Backend | IBM watsonx Orchestrate |
| Knowledge Layer | Retrieval-Augmented Generation (RAG) |
| Foundation Model | IBM Granite Foundation Model* |
| Programming Language | Python 3.11 |
| UI | HTML + CSS |
| PDF Generation | ReportLab |
| Authentication | IBM Cloud IAM |

*If IBM Granite was unavailable in the deployment region, the foundation model available through IBM watsonx Orchestrate was used.

## Architecture

```
┌──────────────────────────────────────────────────────────┐
│                    User's Browser                        │
│                                                          │
│   ┌──────────────────────────────────────────────────┐  │
│   │           LabForge AI — Streamlit App            │  │
│   │                                                  │  │
│   │  app.py ──► api.py ──► config.py ──► .env        │  │
│   │  utils.py (session, export, PDF)                 │  │
│   │  assets/css/style.css (custom UI theme)          │  │
│   └──────────────────┬───────────────────────────────┘  │
└──────────────────────┼───────────────────────────────────┘
                       │
                       │  HTTPS POST /v1/chat/completions
                       │  Authorization: Bearer <API_KEY>
                       │  Body: { agent_id, environment_id,
                       │          thread_id, messages }
                       ▼
        ┌──────────────────────────────────┐
        │   IBM watsonx Orchestrate        │
        │   Live Agent Endpoint            │
        │                                  │
        │   • ReAct Agent Style            │
        │   • Configured Behavior Prompt   │
        │   • Chat-with-Documents enabled  │
        │   • Tool routing                 │
        └──────────────┬───────────────────┘
                       │
                       │  Semantic vector search
                       │  (watsonx.ai embedding model)
                       ▼
        ┌──────────────────────────────────┐
        │   RAG Knowledge Base             │
        │                                  │
        │   Engineering Mechanics          │
        │   Lab Manuals & Documents        │
        │   (chunked + vectorised)         │
        └──────────────────────────────────┘
```

### Data Flow (per request)

1. **User types** a prompt in the Streamlit chat input.
2. **`app.py`** adds the message to session state, calls `api.chat()`.
3. **`api.py`** builds a JSON payload with `agent_id`, `live_environment_id`, `thread_id`, and the full conversation history, then POSTs to the Orchestrate endpoint with Bearer token auth.
4. **Orchestrate** routes the request through its ReAct agent, which searches the knowledge base (RAG) and generates a grounded response.
5. **`api.py`** parses the response, returns the assistant message string.
6. **`app.py`** stores the response in session state and re-renders the chat with full Markdown support.

---

## Project Structure

```
IBM Final Project/
├── app.py                  # Main Streamlit entry point — UI, routing, chat
├── api.py                  # IBM watsonx Orchestrate REST API client
├── config.py               # Environment variables & settings management
├── utils.py                # Session state, export, PDF, prompt helpers
├── requirements.txt        # Python dependencies
├── .env.example            # Credential template (copy → .env)
├── .gitignore
├── README.md
└── assets/
    └── css/
        └── style.css       # Custom UI theme (light/dark, gradients, cards)
```

---

## Quick Start

### Prerequisites

- Python 3.11+
- A **deployed** IBM watsonx Orchestrate agent with:
  - A populated knowledge base
  - A live environment (not draft)
  - Your `ORCHESTRATE_URL`, `ORCHESTRATE_API_KEY`, `AGENT_ID`, and `LIVE_ENVIRONMENT_ID`

### 1. Clone the repository

```bash
git clone https://github.com/your-username/labforge-ai.git
cd labforge-ai
```

### 2. Create a virtual environment

```bash
python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS / Linux
source .venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure credentials

```bash
cp .env.example .env
```

Edit `.env` and fill in your values:

```env
ORCHESTRATE_URL=https://your-orchestrate-instance-url.ibm.com
ORCHESTRATE_API_KEY=your_ibm_cloud_api_key_here
AGENT_ID=your_agent_id_here
LIVE_ENVIRONMENT_ID=your_live_environment_id_here
```

### 5. Run the application

```bash
streamlit run app.py
```

Open [http://localhost:8501](http://localhost:8501) in your browser.

---

## Configuration

All settings are managed in `config.py` and loaded from environment variables via `python-dotenv`.

| Variable | Required | Description |
|----------|----------|-------------|
| `ORCHESTRATE_URL` | ✅ | Base URL of your watsonx Orchestrate instance |
| `ORCHESTRATE_API_KEY` | ✅ | IBM Cloud API key for Bearer token auth |
| `AGENT_ID` | ✅ | ID of your deployed Orchestrate agent |
| `LIVE_ENVIRONMENT_ID` | ✅ | Live environment ID (not the draft environment) |

### Finding your credentials

| Credential | Where to find it |
|-----------|-----------------|
| `ORCHESTRATE_URL` | IBM Cloud → watsonx Orchestrate → Service credentials |
| `ORCHESTRATE_API_KEY` | IBM Cloud → Manage → Access (IAM) → API Keys |
| `AGENT_ID` | watsonx Orchestrate → Agents → Your Agent → Settings |
| `LIVE_ENVIRONMENT_ID` | watsonx Orchestrate → Agents → Your Agent → Environments → Live |

> ⚠️ **Always use the LIVE environment ID.** The `api.py` client explicitly sets `environment_id` in every request to ensure requests never hit the draft agent.

---

## Features

### Chat Interface
- 💬 **Multi-turn conversation** — thread_id maintained across all turns in the session
- 🔄 **Conversation reset** — clear history and start a new Orchestrate thread
- ✨ **Quick Actions** — 6 pre-built prompt buttons for common lab content requests
- 📋 **Markdown rendering** — tables, code blocks, LaTeX equations, headers
- 📤 **Export** — download full chat as `.txt` or `.md`
- 📄 **Per-response PDF** — download any assistant response as a formatted PDF
- 🌙 **Dark / Light theme** toggle

## IBM Technologies Used

- IBM watsonx Orchestrate
- IBM Granite Foundation Model*
- IBM Cloud IAM Authentication
- Retrieval-Augmented Generation (RAG)
- IBM BOB (used during frontend development)

*If Granite was unavailable in the deployment region, the available foundation model through Orchestrate was used.

### API Client (`api.py`)
- 🔐 Bearer token authentication
- 🔁 Retry logic with exponential backoff (configurable attempts + factor)
- ⏱️ Request timeout handling
- 📝 Structured logging of all requests and errors
- 🎯 Strict targeting of LIVE environment (never draft)
- 🧩 Typed function signatures (Python type hints throughout)

### Pages
- **Chat** — primary AI interface
- **About** — RAG architecture explanation and technology stack
- **Help** — usage guide and troubleshooting table
- **Contact** — team and project information

---

## Deployment

### Option 1: Streamlit Community Cloud (Recommended — Free)

1. Push the project to a **public** GitHub repository.
2. Go to [share.streamlit.io](https://share.streamlit.io) and sign in.
3. Click **New app** → select your repo → set **Main file path** to `app.py`.
4. Click **Advanced settings** → **Secrets** and add:
   ```toml
   ORCHESTRATE_URL = "https://your-url"
   ORCHESTRATE_API_KEY = "your-key"
   AGENT_ID = "your-agent-id"
   LIVE_ENVIRONMENT_ID = "your-env-id"
   ```
5. Click **Deploy**.

> Note: Streamlit Cloud reads `st.secrets` as well as environment variables. The `python-dotenv` loader in `config.py` will fall back to `os.environ`, which Streamlit Cloud populates from its secrets.

---

### Option 2: GitHub Codespaces

1. Open the repository on GitHub → **Code** → **Codespaces** → **New codespace**.
2. In the terminal:
   ```bash
   pip install -r requirements.txt
   cp .env.example .env
   # Edit .env with your credentials
   streamlit run app.py
   ```
3. Codespaces will prompt to open the forwarded port in your browser.

---

### Option 3: Render (Free tier)

1. Push to GitHub.
2. Create a new **Web Service** on [render.com](https://render.com).
3. Set:
   - **Runtime**: Python 3
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `streamlit run app.py --server.port $PORT --server.address 0.0.0.0`
4. Under **Environment Variables**, add all 4 credentials.
5. Click **Create Web Service**.

---

### Option 4: IBM Cloud Code Engine

1. Build and push a Docker image (see `Dockerfile` below).
2. In **IBM Cloud Console** → **Code Engine** → create a new **Application**.
3. Point to your container image.
4. Under **Environment variables**, add all 4 credentials.
5. Set **Port** to `8501`.

**Minimal Dockerfile:**
```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 8501
CMD ["streamlit", "run", "app.py", "--server.port=8501", "--server.address=0.0.0.0"]
```

---

### Option 5: Local Docker

```bash
docker build -t labforge-ai .
docker run -p 8501:8501 \
  -e ORCHESTRATE_URL="https://your-url" \
  -e ORCHESTRATE_API_KEY="your-key" \
  -e AGENT_ID="your-agent-id" \
  -e LIVE_ENVIRONMENT_ID="your-env-id" \
  labforge-ai
```

---

## API Reference

### `api.chat()`

```python
def chat(
    user_message: str,
    thread_id: str,
    conversation_history: list[dict[str, str]] | None = None,
    settings: OrchestrateSettings | None = None,
) -> dict[str, Any]
```

**Returns:**
```python
{
    "assistant_message": str,   # The agent's reply
    "thread_id": str,           # Confirmed thread_id
    "raw_response": dict,       # Full API JSON response
}
```

**Raises:**
- `OrchestrateAPIError(status_code, message)` — non-retryable HTTP error
- `OrchestrateTimeoutError(message)` — all retries exhausted

### Orchestrate Endpoint Payload

```json
{
  "agent_id": "<AGENT_ID>",
  "environment_id": "<LIVE_ENVIRONMENT_ID>",
  "thread_id": "<UUID4>",
  "messages": [
    {"role": "user", "content": "..."},
    {"role": "assistant", "content": "..."},
    {"role": "user", "content": "<current message>"}
  ],
  "stream": false
}
```

---

## Troubleshooting

| Symptom | Likely Cause | Fix |
|---------|-------------|-----|
| `RuntimeError: Missing required environment variables` | `.env` not created or variables missing | `cp .env.example .env` and fill all 4 values |
| `HTTP 401 Unauthorized` | Expired or invalid API key | Regenerate key in IBM Cloud IAM |
| `HTTP 404 Not Found` | Wrong `AGENT_ID` or `LIVE_ENVIRONMENT_ID` | Verify IDs in Orchestrate dashboard |
| `HTTP 429 Too Many Requests` | Rate limit hit | App auto-retries with backoff; wait and retry |
| `OrchestrateTimeoutError` | Agent cold start or network latency | Wait 30s and retry; check agent is active |
| Empty / blank response | Knowledge base not populated | Verify documents are ingested in Orchestrate |
| PDF download is empty | `fpdf2` not installed | `pip install fpdf2` |
| Dark mode not applying | Browser CSS cache | Hard refresh (`Ctrl+Shift+R`) |

---

## Future Scope

- Support additional engineering subjects
- Voice-enabled AI interaction
- Multi-language support
- LMS integration
- Cloud deployment with authentication
- Faculty analytics dashboard

## Contributing

1. Fork the repository.
2. Create a feature branch: `git checkout -b feature/your-feature`.
3. Commit your changes: `git commit -m "feat: description"`.
4. Push: `git push origin feature/your-feature`.
5. Open a Pull Request.

---

## License

MIT License — see `LICENSE` for details.

---

*Built with ❤️ using IBM watsonx Orchestrate, Streamlit, and Python · Problem Statement PS-11*
