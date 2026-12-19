"""HTTP client wrapper for a local Ollama server."""

import httpx

from app.core.config import Settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class OllamaService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def is_available(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=2.0) as client:
                response = await client.get(f"{self.settings.ollama_base_url}/api/tags")
                return response.status_code == 200
        except httpx.HTTPError as exc:
            logger.info("ollama_unavailable", error=str(exc))
            return False

    async def generate(self, prompt: str) -> str:
        """Generate a completion from the local Ollama model."""

        payload = {"model": self.settings.ollama_model, "prompt": prompt, "stream": False}
        async with httpx.AsyncClient(timeout=self.settings.ollama_timeout_seconds) as client:
            response = await client.post(f"{self.settings.ollama_base_url}/api/generate", json=payload)
            response.raise_for_status()
            data = response.json()
            return str(data.get("response", ""))
