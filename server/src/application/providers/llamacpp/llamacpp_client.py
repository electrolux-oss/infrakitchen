from contextlib import AbstractAsyncContextManager
from typing import Any

import httpx

# a local model can take minutes to read a long prompt before the first token
DEFAULT_TIMEOUT = httpx.Timeout(connect=10.0, read=900.0, write=60.0, pool=10.0)


class LlamaCppClient:
    """The endpoints of a llama.cpp server (llama-server) that AI assist uses.

    One connection pool is kept for the client's lifetime, so the streamed model calls of a response
    reuse it; ``aclose`` closes it. Responses are returned as they are: the provider reads their errors.
    """

    def __init__(
        self,
        base_url: str,
        api_key: str | None = None,
        verify_tls: bool = True,
        timeout: httpx.Timeout = DEFAULT_TIMEOUT,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        self.http: httpx.AsyncClient = httpx.AsyncClient(
            base_url=base_url, headers=headers, timeout=timeout, verify=verify_tls, transport=transport
        )

    async def health(self) -> httpx.Response:
        """Public; answers 503 while the server loads its model."""
        return await self.http.get("/health")

    async def tokenize(self, content: str, model: str | None = None) -> httpx.Response:
        """Needs the API key but runs no inference, so it checks the key cheaply."""
        body: dict[str, Any] = {"content": content}
        if model:
            body["model"] = model
        return await self.http.post("/tokenize", json=body)

    async def list_models(self) -> list[Any]:
        """The `data` entries of `/v1/models`. Raises ``httpx.HTTPStatusError`` or ``ValueError`` (not JSON)."""
        response = await self.http.get("/v1/models")
        _ = response.raise_for_status()
        return response.json().get("data") or []

    def stream_chat_completion(self, body: dict[str, Any]) -> AbstractAsyncContextManager[httpx.Response]:
        """`POST /v1/chat/completions` as a streamed response, for a body with ``"stream": true``."""
        return self.http.stream("POST", "/v1/chat/completions", json=body)

    async def aclose(self) -> None:
        await self.http.aclose()
