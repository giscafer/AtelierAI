# Atelier AI

Atelier AI is a modular, multi-agent system that turns fashion design ideas into visual concepts. It combines historical inspiration retrieval, web search, prompt synthesis, image generation, and optional runway-video generation behind a web interface.

Built with [Agent Development Kit (ADK)](https://google.github.io/adk-docs/) and Google Cloud services, the project includes:

- **Design Studio**: multi-agent pipeline from a design brief to moodboard, editorial images, and copy.
- **Panorama Weaver**: fabric swatch analysis, garment rendering, pattern variations, garment CAD, virtual try-on, and runway video.
- **Garment Three Views**: front/side/back technical views from a reference image.
- **Library**: searchable, session-grouped media archive with optional public sharing.
- **User system**: optional Firebase Authentication + Firestore integration, admin tools, feedback, and credits.

## Features

| Workflow | Description |
|----------|-------------|
| **Design Studio** | Full multi-agent pipeline: MET RAG → web search → prompt synthesis → image → optional video |
| **Panorama Weaver** | Upload fabric references, analyze pattern scale, render garments, create pattern variations, and generate motion |
| **Garment Three Views** | Produce front, side, and back technical views from a garment reference |
| **Virtual Try-On** | Dress a model photo with a selected garment using Replicate IDM-VTON |
| **Library** | Save and organize generated images and videos by design session |

Workflows use **REST + Server-Sent Events (SSE)**: start a job with `POST /api/workflows/*`, then stream events from `GET /api/jobs/{id}/events`.

## How It Works

The system coordinates specialized agents that operate asynchronously:

1. **Input analysis** interprets the user's design brief, fabric image, or garment image.
2. **Visual reference retrieval** searches The Metropolitan Museum of Art's open-access collection through BigQuery RAG and embeddings.
3. **Web search expansion** adds contemporary fashion references with Google Search grounding.
4. **Prompt synthesis** combines retrieved evidence into a structured image-generation prompt.
5. **Generation** produces images and optional video through Gemini, Imagen, Veo, and Replicate.
6. **Archival** saves key artifacts to the library and groups them by design session.

## Technology Stack

- [Agent Development Kit (ADK)](https://google.github.io/adk-docs/) — agent orchestration
- [Google Gen AI SDK](https://googleapis.github.io/python-genai/) — Gemini, Imagen, and Veo clients
- **FastAPI + SSE** — job submission and streaming events
- **Google Cloud** — Vertex AI, BigQuery, Cloud Storage
- **React 19 + Vite + Tailwind CSS + shadcn/ui** — frontend
- **Firebase Auth + Firestore** — optional authentication and user data
- **Replicate** — virtual try-on

## Architecture

### Multi-Agent Pipeline

![Multi-Agent Architecture](images/agents-architecture.png)

Design Studio runs a sequential and parallel agent graph:

1. Input analysis
2. Visual reference retrieval (`met_rag_agent`)
3. Web search (`search_agent`)
4. Prompt generation (`prompt_writer_agent` and `fashion_design_agent`)
5. Image and video generation (`marketing_agent`)

### Real-Time Communication

Each workflow run follows the same protocol:

1. Client sends `POST /api/workflows/<name>` with a JSON body.
2. Server creates a job and returns a job identifier.
3. Client subscribes to `GET /api/jobs/{job_id}/events` for `text/event-stream` events.
4. Events include agent logs, function calls, text responses, artifacts, and state updates.

Health check: `GET /api/`.

### Project Layout

```
src/ai_fashion_house/
├── agents/
│   ├── fashion_design_agent/
│   ├── fabric_weaver_agent/
│   ├── garment_three_view_agent/
│   ├── marketing_agent/
│   ├── met_rag_agent/
│   └── search_agent/
├── utils/
│   ├── genai_client.py
│   └── gcp_utils.py
└── web/
    ├── api.py
    └── static/                 # built frontend output
ui/                             # React frontend (Vite)
tests/                          # backend tests
```

## Installation

### Prerequisites

1. **Google Cloud SDK** — for authentication and GCP resources.
2. **Python 3.11.11+** — see `.python-version`.
3. **Node.js 18+** — for the frontend.
4. Access to **BigQuery**, **Vertex AI**, **Gemini**, **Imagen**, and **Veo**.
5. Optional: a **Replicate** token for virtual try-on.

Authenticate and select your project:

```bash
gcloud init
gcloud auth application-default login
```

Enable required APIs if needed:

```bash
gcloud services enable aiplatform.googleapis.com bigquery.googleapis.com bigqueryconnection.googleapis.com \
  --project=<your-google-cloud-project-id>
```

Create a bucket for generated media:

```bash
gsutil mb -l us-central1 gs://<your-bucket-name>
```

### Install from source

This project uses [uv](https://docs.astral.sh/uv/) for dependency management:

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
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install atelier-ai
```

### Configure environment variables

Copy the templates and fill in your own values:

```bash
cp .env.example .env
cp ui/.env.example ui/.env   # required when Firebase auth is enabled
```

A minimal backend configuration:

```env
GOOGLE_GENAI_USE_VERTEXAI=1
GOOGLE_API_KEY=<your-google-api-key>
GOOGLE_CLOUD_PROJECT=<your-google-cloud-project-id>
GOOGLE_CLOUD_LOCATION=us-central1

# Optional: dedicated Vertex region for image generation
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

# Image and video models
VEO2_MODEL_ID=veo-3.0-generate-preview
IMAGEN_MODEL_ID=gemini-2.5-flash-image

MEDIA_FILES_BUCKET_GCS_URI=gs://<your-bucket-name>
```

Replace the placeholders:

- `GOOGLE_API_KEY` — from [Google AI Studio](https://aistudio.google.com/app/apikey), when not using Vertex AI.
- `GOOGLE_CLOUD_PROJECT` — your GCP project ID.
- `MEDIA_FILES_BUCKET_GCS_URI` — the bucket created above.

#### Image model options

| Value | API used |
|-------|----------|
| `gemini-2.5-flash-image` | `generate_content` with `response_modalities=["IMAGE"]` (default) |
| `imagen-4.0-generate-001` | `generate_images` |
| `imagen-4.0-fast-generate-001` | `generate_images` (faster variant) |

Use `gemini-2.5-flash` for `BIGQUERY_CAPTIONING_MODEL`.

### Set up MET RAG

The `setup-rag` command configures the BigQuery dataset, connection, models, and vector index used by `met_rag_agent`:

```bash
uv run atelier-ai setup-rag
```

This step requires a valid `.env` and Application Default Credentials. It may take several minutes. If automated setup fails, use the SQL scripts in `scripts/`.

## Running Locally

### Development mode

Run the backend and frontend in two terminals.

**Terminal 1 — backend:**

```bash
uv run atelier-ai start --reload --workers 1
```

API: [http://localhost:8080](http://localhost:8080) — verify that [http://localhost:8080/api/](http://localhost:8080/api/) returns 200.

> Use `--workers 1`. Job state and SSE streams live in a single process.

**Terminal 2 — frontend:**

```bash
cd ui
npm run dev
```

Open [http://localhost:5173](http://localhost:5173).

### Build the frontend for the backend

The backend serves the production UI build from `src/ai_fashion_house/web/static/`:

```bash
cd ui
npm run build
```

Then start the backend:

```bash
uv run atelier-ai start --reload --workers 1
```

Open [http://localhost:8080](http://localhost:8080).

### Docker (local smoke test)

```bash
docker build -t atelier-ai:local .
docker run --rm -p 8080:8080 --env-file .env atelier-ai:local
```

The Docker build compiles the frontend and installs the Python dependencies. The `.env` file is not baked into the image.

## Tests

Run the backend test suite:

```bash
uv sync --group dev
uv run pytest tests/ -q
```

Run frontend lint and build:

```bash
cd ui
npm run lint
npm run build
```

## Troubleshooting

| Symptom | Cause | Fix |
|---------|-------|-----|
| `setup-rag` fails with `/projects//datasets` | `GOOGLE_CLOUD_PROJECT` is empty | Set it in `.env` |
| `Cloud AI API is not enabled` | Vertex AI API not enabled | Enable the API in your GCP project |
| `Publisher model gemini-2.0-flash was not found` | Outdated model name | Use `gemini-2.5-flash` and restart the backend |
| `429 RESOURCE_EXHAUSTED` on image generation | Region quota saturated | Set `GOOGLE_CLOUD_IMAGE_LOCATION=us-east4` or another supported region |
| `Using SOCKS proxy...` | Missing SOCKS support | Re-run `uv sync` (includes `httpx[socks]`) |
| Start Design button is disabled | Backend not reachable | Confirm `GET http://localhost:8080/api/` returns 200 |
| `[Errno 48] Address already in use` | Port 8080 is occupied | Stop the process using port 8080 and restart |
| `gemini-2.5-flash-image` errors | Called through the legacy Imagen predict path | Use the built-in Gen AI SDK client in `genai_client.py` |

## Contributing

Contributions are welcome:

1. Fork the repository.
2. Create a branch for your feature or fix.
3. Commit your changes with clear messages.
4. Open a pull request against `main`.

## Credits

This project builds on the open-source AI Fashion House example. See the Git history for contributor attribution.
