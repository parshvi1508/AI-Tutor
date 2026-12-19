"""HTTP client for embedding_service/, shared by the embedder and reranker."""

from src.config import settings

TIMEOUT_SECONDS = 60.0


def post_json(base_url: str, path: str, payload: dict, api_key: str | None = None) -> dict:
    import httpx

    key = settings.EMBEDDING_SERVICE_API_KEY if api_key is None else api_key
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    with httpx.Client(timeout=TIMEOUT_SECONDS) as client:
        response = client.post(f"{base_url.rstrip('/')}{path}", json=payload, headers=headers)
        response.raise_for_status()
        body: dict = response.json()
        return body
