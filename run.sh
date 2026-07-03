lsof -ti :8000 | xargs -r kill -9 && uv run atelier-ai start --workers 1
