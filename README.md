# Atelier AI

Site: https://example.com

**Atelier AI** is a project created for the [ADK Hackathon with Google Cloud](https://devpost.com/software/fashion-olu3gj).
It's a modular, multi-agent system that transforms fashion design ideas into beautiful visuals.
It automates the entire creative pipeline — from finding design inspirations to generating fashion images and cinematic runway
videos — by coordinating a set of specialized, intelligent agents. It's built with [ADK](https://google.github.io/adk-docs/) and various Google Cloud tech.
Read [our blog post for the project on Medium](https://medium.com/google-cloud/ai-fashion-house-adk-google-cloud-d12983cd3393)
for details on how we built the project.

## Features

| Workflow | Description |
|----------|-------------|
| **Start Design** | Full multi-agent pipeline: MET RAG → web search → prompt synthesis → Imagen/Gemini image → Veo video |
| **Panorama Weaver** (全景织造师) | Upload fabric reference photos; Gemini analyzes pattern scale and generates 2 editorial garment images, then an optional runway video |

Both workflows use **SSE (Server-Sent Events) + REST** — each job is started via `POST /api/workflows/*` and streams events from `GET /api/jobs/{id}/events`.

## How It Works

The system relies on a multi-agent framework, where each agent handles a specific step in the creative process. These agents operate asynchronously, enabling a flexible and dynamic design workflow:

1. **Input Analysis**
   Interprets user input to identify themes, fashion concepts, and stylistic cues.

2. **Visual Reference Retrieval**
   The `met_rag_agent` searches the Metropolitan Museum of Art's open-access archive (over 500,000 images) to retrieve relevant historical design references.

   * **BigQuery RAG**: Performs semantic retrieval using Retrieval-Augmented Generation (RAG) with BigQuery.
   * **GenAI Embeddings**: Embeds captions using the `text-embedding-005` model for similarity comparison (image search).
   * **Gemini Multimodal Analysis**: Processes both images and text to extract stylistic and structural fashion details.

3. **Internet Search Expansion**
   The `search_agent` uses Google Search Grounding to retrieve contemporary fashion references from the web.

4. **Style Prompt Generation**
   The `prompt_writer_agent` and `fashion_design_agent` organize visual data using a sequential pattern and combine it via an aggregator assistant to produce a detailed, fashion-specific prompt.

5. **Artifact Creation and Orchestration**
   The `marketing_agent` uses the style prompt to generate visual outputs:

   * **Gemini / Imagen** produces high-quality fashion images (`gemini-2.5-flash-image` or `imagen-4.0-generate-001`).
   * **Veo 3** generates stylized runway videos.
   * **Gemini** writes social media posts.

6. **Panorama Weaver** (`fabric_weaver_agent`)
   A standalone workflow (also available in the UI) that:

   * Uploads fabric reference image(s) to GCS
   * Uses **Gemini 2.5 Flash** vision to analyze pattern scale, density, and texture
   * Generates **2 editorial garment images** via **Gemini 2.5 Flash Image**
   * Generates a **cinematic runway video** via **Veo 3** from a selected garment image

## Target Audience

* Fashion designers seeking design inspirations and showcase their designs visually
* Educators or students in fashion design education
* Archivists or curators seeking to combine design history with generative AI
* Creators and developers interested in visual storytelling and AI-powered prototyping

## Technology Stack

* [Agent Development Kit (ADK)](https://google.github.io/adk-docs/) — multi-agent orchestration
* [Google Gen AI SDK](https://googleapis.github.io/python-genai/) (`google-genai`) — unified client for Gemini, Imagen, and Veo
* **FastAPI + SSE** — REST job submission + per-workflow event streams
* **Google Cloud** — Vertex AI, BigQuery, Cloud Storage
* **React 19 + Vite + shadcn/ui + Tailwind CSS** — frontend with i18n (English / 中文)

## Architecture

### Multi-Agent Pipeline

![Multi-Agent Architecture](https://raw.githubusercontent.com/margaretmz/ai-fashion-house/main/images/agents-architecture.png)

Each step of the **Start Design** workflow is managed by a dedicated agent:

1. Input Analysis
2. Visual Reference Retrieval (`met_rag_agent`)
   * BigQuery-based semantic search
   * Embedding generation and filtering
   * Multimodal image analysis
3. Web Search (`search_agent`)
4. Prompt Generation (`fashion_design_agent` and aggregator)
5. Visual and Video Generation (`marketing_agent` using Gemini/Imagen and Veo 3)

### Real-Time Communication (SSE + REST)

Each workflow run:

1. **Client → Server**: `POST /api/workflows/<name>` (JSON body with prompt or images)
2. **Server → Client**: `GET /api/jobs/{job_id}/events` (`text/event-stream`)

Events include agent logs, function calls, text responses, artifacts (Base64), and session state. Health check: `GET /api/`.

See [docs/SSE_MIGRATION_EVALUATION.md](docs/SSE_MIGRATION_EVALUATION.md) for the full protocol RFC.

### Gen AI & fal.ai Layer

Text and vision analysis use `src/ai_fashion_house/utils/genai_client.py` (Google Gen AI SDK). **Image and video generation** use `src/ai_fashion_house/utils/fal_client.py` (fal.ai), with model keys defined in `src/ai_fashion_house/config/media_models.py` and selectable in the UI.

| Helper | Provider | Purpose |
|--------|----------|---------|
| `generate_text()` | Google Gen AI | LLM text |
| `generate_vision_from_gcs()` | Google Gen AI | Fabric/garment analysis |
| `generate_image_from_prompt()` | fal.ai | Moodboard, garment, pattern, CAD images |
| `generate_video_with_fallback()` | fal.ai | Runway / library motion video |

Set `FAL_KEY` in `.env`. Defaults: `DEFAULT_IMAGE_MODEL=flux-2-pro`, `DEFAULT_VIDEO_MODEL=seedance-2-fast`. List available models: `GET /api/media-models`.

When `GOOGLE_GENAI_USE_VERTEXAI=1`, the Gen AI client is initialized as:

```python
genai.Client(vertexai=True, project=..., location=GOOGLE_CLOUD_LOCATION)
```

BigQuery RAG and embeddings continue to use `GOOGLE_CLOUD_LOCATION` / `BIGQUERY_REGION`.

### Project Layout

```
src/ai_fashion_house/
├── agents/
│   ├── fashion_design_agent/
│   ├── fabric_weaver_agent/    # Fabric reference → garment images → video (Panorama Weaver)
│   ├── marketing_agent/        # Imagen/Gemini image + Veo video + copy
│   ├── met_rag_agent/          # BigQuery RAG over MET collection
│   └── search_agent/
├── utils/
│   ├── genai_client.py         # Google Gen AI SDK (text/vision)
│   ├── fal_client.py           # fal.ai image/video generation
│   └── gcp_utils.py            # GCS upload/download helpers
└── web/
    ├── api.py                  # REST workflows + SSE job streams
    └── static/                 # Production UI build output

ui/                             # React frontend (Vite dev server in development)
```

## Installation

### Prerequisites

1. **Google Cloud SDK** ([gcloud CLI](https://cloud.google.com/sdk/docs/install)) for authentication.
2. **Python 3.11.11+** (see `.python-version`).
3. **Node.js 18+** (only needed for local frontend development).
4. GCP access to **BigQuery**, **Vertex AI**, **Gemini**, **Imagen 4**, and **Veo 3**.

Authenticate and select your project:

```bash
gcloud init
gcloud auth application-default login
```

Enable required APIs (if `setup-rag` fails with API errors):

```bash
gcloud services enable aiplatform.googleapis.com bigquery.googleapis.com bigqueryconnection.googleapis.com \
  --project=<your_google_cloud_project_id>
```

Create a GCS bucket for generated media:

```bash
gsutil mb -l us-central1 gs://<your-bucket-name>
```

### Install from source (recommended for development)

This repo uses [uv](https://docs.astral.sh/uv/) for dependency management:

```bash
uv python install 3.11.11
uv venv --python 3.11.11
source .venv/bin/activate   # Windows: .venv\Scripts\activate
uv sync
uv pip install -e .
```

### Install from PyPI

```bash
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install atelier-ai
```

### Configure environment variables

Copy the templates and fill in your values:

```bash
cp .env.example .env
cp ui/.env.example ui/.env   # required when Firebase auth is enabled
```

Create a `.env` file in the project root (or edit the copy above):

```env
GOOGLE_GENAI_USE_VERTEXAI=1
GOOGLE_API_KEY=<your_google_api_key>
GOOGLE_CLOUD_PROJECT=<your_google_cloud_project_id>
GOOGLE_CLOUD_LOCATION=us-central1
# Optional: dedicated Vertex region for image generation (avoids 429 in busy regions)
GOOGLE_CLOUD_IMAGE_LOCATION=us-east4

# RAG settings
BIGQUERY_DATASET_ID=met_data
BIGQUERY_CONNECTION_ID=met_data_conn
BIGQUERY_REGION=US

# Embeddings and captioning models
BIGQUERY_EMBEDDINGS_MODEL_ID=embeddings_model
BIGQUERY_EMBEDDINGS_MODEL=text-embedding-005
BIGQUERY_CAPTIONING_MODEL_ID=gemini_model
BIGQUERY_CAPTIONING_MODEL=gemini-2.5-flash
BIGQUERY_TABLE_ID=fashion_ai_met
BIGQUERY_VECTOR_INDEX_ID=met_data_index

# fal.ai image/video generation
FAL_KEY=<your-fal-api-key>
DEFAULT_IMAGE_MODEL=flux-2-pro
DEFAULT_VIDEO_MODEL=seedance-2-fast

MEDIA_FILES_BUCKET_GCS_URI=gs://<your-bucket-name>
```

Replace:

* `GOOGLE_API_KEY` — from [Google AI Studio](https://aistudio.google.com/app/apikey) (used when `GOOGLE_GENAI_USE_VERTEXAI` is not set)
* `GOOGLE_CLOUD_PROJECT` — your GCP project ID (must match `gcloud init`)
* `FAL_KEY` — from [fal.ai](https://fal.ai) dashboard
* `MEDIA_FILES_BUCKET_GCS_URI` — the GCS bucket created above

**Image/video model options** (UI-selectable; see `GET /api/media-models`):

| Key | Use case |
|-----|----------|
| `flux-2-pro` | Default T2I garment renders |
| `flux-kontext-pro` / `flux-kontext-max` | Reference-based editing |
| `nano-banana-pro` | Multi-reference / typography |
| `seedance-2-fast` | Default fast I2V video |
| `kling-v3-pro` | Cinematic video |

> **Note:** Use `gemini-2.5-flash` for `BIGQUERY_CAPTIONING_MODEL`. The older `gemini-2.0-flash` value is no longer supported by BigQuery remote models.

### Set up MET RAG (Retrieval-Augmented Generation)

The `setup-rag` command configures the BigQuery dataset, connection, models, and vector index used by `met_rag_agent`:

```bash
uv run atelier-ai setup-rag
```

This step requires a valid `.env` with `GOOGLE_CLOUD_PROJECT` set and Application Default Credentials from `gcloud auth application-default login`. It may take several minutes.

If automated setup fails, use the SQL scripts in `scripts/`.

---

## Running locally

The CLI command is **`atelier-ai`**. Use `uv run` so you do not need to activate the virtual environment manually.

**First-time setup** (after [install from source](#install-from-source-recommended-for-development)):

```bash
cp .env.example .env          # fill GOOGLE_CLOUD_PROJECT, MEDIA_FILES_BUCKET_GCS_URI, etc.
cp ui/.env.example ui/.env    # fill VITE_FIREBASE_* when auth is enabled
cd ui && npm install && cd ..
gcloud auth application-default login   # Vertex AI / GCS from your machine
```

### Development mode (recommended)

Run the backend and React frontend in **two terminals**. Vite proxies `/api` to the backend.

**Terminal 1 — backend** (project root):

```bash
uv run atelier-ai start --reload --workers 1
```

API: [http://localhost:8080](http://localhost:8080) — verify [http://localhost:8080/api/](http://localhost:8080/api/) returns 200.

> Use **`--workers 1`**. Job state and SSE streams live in a single process; multiple workers break local workflows.

**Terminal 2 — frontend**:

```bash
cd ui
npm run dev
```

Open [http://localhost:5173](http://localhost:5173). The sidebar should show **API connected** once the backend is up.

**Alternative** (with venv activated):

```bash
source .venv/bin/activate
atelier-ai start --reload --workers 1
```

**Proxy** (if needed before starting the backend):

```bash
export https_proxy=http://127.0.0.1:7890 http_proxy=http://127.0.0.1:7890
# SOCKS: project includes httpx[socks]; or unset all_proxy and use HTTP proxy only
unset all_proxy
```

The UI uses **shadcn/ui** + Tailwind CSS. **Internationalization**: default language follows the browser; users can switch **English / 中文** from the sidebar (`localStorage` key: `atelier-ai-lang`).

> The **Start Design** button stays disabled until `GET /api/` succeeds. Ensure the backend is on port 8080, then refresh the page.

### Quick start (backend only)

Serves the last production build embedded in the backend (no Vite dev server):

```bash
uv run atelier-ai start --reload --workers 1
```

Open [http://localhost:8080](http://localhost:8080). After UI changes, rebuild first:

```bash
cd ui && npm run build
```

Output goes to `src/ai_fashion_house/web/static/`.

### Docker (local smoke test)

```bash
docker build -t atelier-ai:local .
docker run --rm -p 8080:8080 --env-file .env atelier-ai:local
```

> The UI is a [React.js](https://reactjs.org/) app using [Vite](https://vite.dev/). For GCP deployment see [DEPLOY.md](DEPLOY.md) (`./scripts/deploy-gcp.sh`).

---

## GCP Deployment

**First-time setup** (project, APIs, GCS bucket, Service Account, RAG, Dockerfile): see the full guide in [DEPLOY.md](DEPLOY.md).

After the initial deployment, use the deploy script to **rebuild and redeploy** when you change application code. It reads all runtime config from your project root `.env` — no manual `export` needed.

### Quick redeploy

```bash
./scripts/deploy-gcp.sh
```

This will:

1. Build and push the Docker image via Cloud Build
2. Deploy to Cloud Run with env vars from `.env`
3. Run a health check against `/api/`

Other modes:

```bash
./scripts/deploy-gcp.sh --build       # build image only
./scripts/deploy-gcp.sh --deploy      # deploy existing image only
./scripts/deploy-gcp.sh --verify      # health check only
./scripts/deploy-gcp.sh --no-verify   # build + deploy, skip health check
./scripts/deploy-gcp.sh --env-file /path/to/.env
```

Required in `.env`:

| Variable | Example |
|----------|---------|
| `GOOGLE_CLOUD_PROJECT` | `my-gcp-project` |
| `GOOGLE_CLOUD_LOCATION` | `us-central1` |
| `MEDIA_FILES_BUCKET_GCS_URI` | `gs://my-bucket` |

Optional overrides (env file or shell):

| Variable | Default |
|----------|---------|
| `GCP_SERVICE_NAME` | `atelier-ai` |
| `GCP_SA_NAME` | `atelier-ai-sa` |
| `GCP_MEMORY` / `GCP_CPU` | `2Gi` / `2` |
| `GCP_TIMEOUT` | `3600` |

> **Note:** The container runs with `--workers 1` (set in `Dockerfile`) because `InMemoryRunner` session state is not shared across processes. Do not increase workers on Cloud Run.

### Manual redeploy (alternative)

If you prefer running `gcloud` directly, set `PROJECT_ID`, `REGION`, `BUCKET_NAME`, and `SA` yourself — see [DEPLOY.md](DEPLOY.md) or inspect `scripts/deploy-gcp.sh` for the exact flags.

### Update environment variables only

Change values in `.env`, then redeploy:

```bash
./scripts/deploy-gcp.sh --deploy --no-verify
```

Or update a single var without rebuilding the image:

```bash
gcloud run services update atelier-ai \
  --region $REGION \
  --update-env-vars KEY=VALUE \
  --project $PROJECT_ID
```

For secrets (e.g. `GOOGLE_API_KEY`), use [Secret Manager](https://cloud.google.com/run/docs/configuring/secrets) with `--set-secrets` — see [DEPLOY.md](DEPLOY.md#第十步环境变量与密钥管理).

### GitHub Actions (CI)

Workflow: [`.github/workflows/test.yml`](.github/workflows/test.yml) — runs on **every push and pull request**:

| Job | Command |
|-----|---------|
| Backend | `uv sync --group dev` → `uv run pytest tests/` |
| Frontend | `yarn lint` + `yarn build` in `ui/` |

No GCP secrets required. Enable **branch protection** → require the **Test** workflow to pass before merge (optional).

### GitHub Actions (manual deploy)

Workflow: [`.github/workflows/deploy-gcp.yml`](.github/workflows/deploy-gcp.yml) — trigger from **Actions → Deploy to GCP (Cloud Run) → Run workflow**.

**One-time setup**

1. Create a deploy service account and Workload Identity Federation (no JSON keys — works with org policy `iam.disableServiceAccountKeyCreation`):

   ```bash
   ./scripts/setup-github-actions-sa.sh
   ```

2. In GitHub (**Settings → Secrets and variables → Actions**), add:

   | Secret | Value |
   |--------|--------|
   | `GCP_WORKLOAD_IDENTITY_PROVIDER` | Provider resource name printed by the script |
   | `GCP_SERVICE_ACCOUNT` | Deploy SA email printed by the script |
   | `GCP_ENV_FILE` | Full contents of your local `.env` (same vars as `./scripts/deploy-gcp.sh`) |

**Run workflow**

- **mode `full`** — build image + deploy + health check (default)
- **mode `build`** — Cloud Build only
- **mode `deploy`** — redeploy existing image (e.g. after editing `.env` in `GCP_ENV_FILE`)
- **skip_verify** — skip `/api/` health check

### Verify deployment

```bash
./scripts/deploy-gcp.sh --verify
```

Or manually:

```bash
source .env
export SERVICE_URL=$(gcloud run services describe atelier-ai \
  --region "$GOOGLE_CLOUD_LOCATION" --format='value(status.url)' --project="$GOOGLE_CLOUD_PROJECT")
curl -s "$SERVICE_URL/api/"
gcloud run services logs read atelier-ai --region "$GOOGLE_CLOUD_LOCATION" --limit 50
```

In the browser:

1. Open `$SERVICE_URL` — UI loads
2. **Start Design** button is enabled (API health OK)
3. Submit a prompt and confirm agent logs and media artifacts appear

### Production checklist

Before deploying, confirm:

| Item | Requirement |
|------|-------------|
| API health | `GET /api/` returns 200; sidebar shows **API connected** |
| Uvicorn workers | `--workers 1` in `Dockerfile` CMD |
| Frontend build | Runs inside Docker (`yarn build` → `src/ai_fashion_house/web/static/`) |
| RAG | `atelier-ai setup-rag` completed once per project |
| `.env` | Never baked into the Docker image |

---

## Troubleshooting

| Symptom | Cause | Fix |
|--------|-------|-----|
| `setup-rag` fails with `/projects//datasets` | `GOOGLE_CLOUD_PROJECT` is empty in `.env` | Set it to your GCP project ID |
| `Cloud AI API is not enabled` | Vertex AI API not enabled | Run the `gcloud services enable` command above |
| `Publisher model gemini-2.0-flash was not found` | Outdated Gemini model in agents or `.env` | Agents use `gemini-2.5-flash`; set `BIGQUERY_CAPTIONING_MODEL=gemini-2.5-flash` and restart the backend |
| `Gemini cannot be accessed through Vertex Predict/RawPredict API` | `gemini-2.5-flash-image` called via Imagen `predict` | Use `IMAGEN_MODEL_ID=gemini-2.5-flash-image` (handled by `genai_client.py`) or switch to `imagen-4.0-generate-001` |
| `429 RESOURCE_EXHAUSTED` on image generation | Region quota saturated (common in `us-central1`) | Set `GOOGLE_CLOUD_IMAGE_LOCATION=us-east4` (or another [supported region](https://cloud.google.com/vertex-ai/generative-ai/docs/learn/locations)); optional `IMAGE_GEN_MAX_RETRIES=3` |
| `Publisher model imagen-4.0-generate-preview-06-06 was not found` | Imagen 4 preview models discontinued | Set `IMAGEN_MODEL_ID=gemini-2.5-flash-image` or `imagen-4.0-generate-001` and restart the backend |
| `Using SOCKS proxy, but the 'socksio' package is not installed` | `all_proxy=socks5://...` without SOCKS support | Re-run `uv sync` (includes `httpx[socks]`) or `pip install httpx[socks]` |
| **Start Design** button is greyed out | Backend not running or API unreachable | Run `uv run atelier-ai start --reload --workers 1`, confirm [http://localhost:8080/api/](http://localhost:8080/api/) returns 200, refresh the frontend |
| `[Errno 48] Address already in use` | Port 8080 occupied by a crashed process | `lsof -ti :8080 \| xargs kill -9`, then restart the backend |
| `gcloud auth application-default login` consent error | Cloud Platform scope not granted | Re-run the command and accept all requested permissions in the browser |
| Cloud Run: `atelier-ai: not found` | CLI not on `PATH` inside container | Ensure `Dockerfile` sets `ENV PATH="/app/.venv/bin:$PATH"` |
| Cloud Build: `Could not load .../src/lib/utils` | `lib/` in `.gitignore` excludes `ui/src/lib/` | Use `/lib/` in `.gitignore` (root only) so `ui/src/lib/utils.js` is included |
| Cloud Run: **Start Design** greyed out | API health check failing | Confirm `$SERVICE_URL/api/` returns 200; check Cloud Run logs |
| Cloud Run request timeout | Default timeout too short for Veo pipeline | Deploy with `--timeout 3600` |

---

### 🤝 Contributing

Contributions are welcome and appreciated! To contribute:

1. **Fork** this repository.
2. **Create a new branch** for your feature or fix.
3. **Commit** your changes with clear messages.
4. **Push** to your forked repository.
5. **Open a Pull Request (PR)** to the `main` branch with a description of your changes and any relevant context.

---
