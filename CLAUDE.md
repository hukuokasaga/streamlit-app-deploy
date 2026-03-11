# CLAUDE.md

This file provides guidance for AI assistants working in this repository.

## Project Overview

`streamlit-app-deploy` is a Streamlit web application project. The codebase is in early development — `app.py` is the application entry point and is currently empty, ready for implementation.

**Repository**: https://github.com/hukuokasaga/streamlit-app-deploy.git
**Author**: hukuokasaga
**Python version**: 3.11

## Repository Structure

```
streamlit-app-deploy/
├── app.py              # Main Streamlit application entry point (currently empty)
├── requirements.txt    # Pinned Python dependencies
├── README.md           # Project README
├── .gitignore          # Python gitignore (covers venv, cache, IDE files, etc.)
└── CLAUDE.md           # This file
```

**Note**: A file named `t commit.` was accidentally committed in the git history — it contains local git configuration and has no application relevance. It is not present in the working tree.

## Tech Stack

| Library | Version | Purpose |
|---|---|---|
| `streamlit` | 1.41.1 | Web UI framework — the core dependency |
| `pandas` | 2.3.3 | Data manipulation and analysis |
| `numpy` | 2.3.4 | Numerical computing |
| `altair` | 5.5.0 | Declarative statistical visualization |
| `pydeck` | 0.9.1 | Map and geospatial visualization |
| `pillow` | 11.3.0 | Image processing |
| `pyarrow` | 21.0.0 | Columnar in-memory data |
| `GitPython` | 3.1.45 | Git repository interaction from Python |
| `requests` | 2.32.5 | HTTP client |
| `rich` | 13.9.4 | Rich terminal output |
| `tornado` | 6.5.2 | Async networking (Streamlit's web server) |
| `watchdog` | 6.0.0 | File system event monitoring (hot reload) |

All dependencies are pinned to exact versions in `requirements.txt`.

## Development Setup

```bash
# Create and activate a virtual environment
python3 -m venv .venv
source .venv/bin/activate   # Linux/macOS
# .venv\Scripts\activate    # Windows

# Install dependencies
pip install -r requirements.txt
```

## Running the Application

```bash
# Start the Streamlit dev server (hot-reload enabled by default)
streamlit run app.py
```

The app will be available at `http://localhost:8501` by default.

## Key Streamlit Conventions

- **Entry point is always `app.py`** — Streamlit apps run as scripts top-to-bottom on every user interaction.
- **State management**: Use `st.session_state` for persistent state between reruns.
- **Caching**: Use `@st.cache_data` for data-loading functions and `@st.cache_resource` for shared resources (DB connections, ML models).
- **Layout**: Organize UI with `st.sidebar`, `st.columns()`, `st.tabs()`, and `st.container()`.
- **Secrets**: Store secrets in `.streamlit/secrets.toml` (gitignored) — access via `st.secrets["key"]`. Never hardcode credentials.

## Git Workflow

- **Main branch**: `master`
- **Feature branches**: Use descriptive names, e.g. `feature/add-data-table`, `fix/chart-rendering`
- Commit messages should be concise and in the imperative mood (e.g. `Add user authentication`)
- Do not commit `.env`, `.venv/`, `__pycache__/`, or any secrets

## File Conventions

- Application code goes in `app.py` (or in a `pages/` directory for multi-page apps)
- For larger apps, split logic into modules under a `src/` or `utils/` directory and import into `app.py`
- Keep `requirements.txt` pinned (`==`) for reproducible deployments
- Static assets (images, CSS) should be placed in a top-level `static/` directory

## Deployment Notes

Streamlit apps can be deployed to:
- **Streamlit Community Cloud** — Connect the GitHub repo at share.streamlit.io; set `app.py` as the entry file
- **Docker** — Use `streamlit run app.py --server.port 8501 --server.address 0.0.0.0` as the container command
- **Other platforms** (Heroku, Railway, Render) — Expose port 8501 and run `streamlit run app.py`

For Streamlit Community Cloud, secrets are configured in the dashboard (not in `secrets.toml`).

## What AI Assistants Should Know

- `app.py` is empty — all new application logic starts here.
- `requirements.txt` uses wide-character encoding (UTF-16); do not modify its encoding. When adding new dependencies, append to it in the same format or regenerate with `pip freeze > requirements.txt` after installing.
- There are no tests, linters, or CI configuration yet — these can be added as the project grows.
- The `.gitignore` already covers all standard Python build artifacts, virtual environments, and common IDE files.
- Avoid modifying `.gitignore` unless a new tool or framework is introduced that requires additional ignore patterns.
