import logging
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException

logger = logging.getLogger(__name__)
web = FastAPI()
web.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

ROOT_DIR = Path(__file__).resolve().parent
SITE_DIR = Path(ROOT_DIR, "static")


class SPAStaticFiles(StaticFiles):
    """
    Serve built Vite assets and fall back to index.html for HTML5 client routes.

    Starlette's html=True only handles directory URLs and optional 404.html — it does
    not rewrite unknown paths (e.g. /design-studio) to index.html.
    """

    async def get_response(self, path: str, scope):
        try:
            return await super().get_response(path, scope)
        except HTTPException as exc:
            if exc.status_code != 404 or not self._should_spa_fallback(path):
                raise
            return await super().get_response("index.html", scope)

    def _should_spa_fallback(self, path: str) -> bool:
        if not self.html:
            return False
        basename = path.rsplit("/", 1)[-1]
        # Missing static assets (.js, .png, …) should remain 404.
        return "." not in basename


web.mount("/", SPAStaticFiles(directory=SITE_DIR, html=True), name="static")
