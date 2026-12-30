"""Runs inside the container. Makes the key of the clients known to LiteLLM.

This key may ask the models and nothing else. The master key, which may change
the limit, stays inside the container. A second call changes nothing.
"""

import json
import urllib.error
import urllib.request
from pathlib import Path

SECRETS = Path("/run/secrets")
RIGHTS = {
    "models": [
        "anthropic/haiku",
        "anthropic/sonnet",
        "anthropic/opus",
        "anthropic/fable",
        "hetzner/glm-5.3",
        "hetzner/glm-5.3-flash",
        "hetzner/bienenelfe-1",
        "hetzner/qwen4-35b",
        "hetzner/bge-m3",
    ],
    # The ways to ask a model. The group of all such ways in LiteLLM has one for a
    # batch at the provider too. LiteLLM does not look for the models in there.
    "allowed_routes": [
        "/v1/messages",
        "/chat/completions",
        "/v1/chat/completions",
        "/embeddings",
        "/v1/embeddings",
        "/v1/models",
    ],
}


def ask(path: str, content: dict[str, object]) -> None:
    """Send a request with the master key."""
    master = (SECRETS / "master_key").read_text().strip()
    request = urllib.request.Request(
        f"http://127.0.0.1:4000{path}",
        data=json.dumps(content).encode(),
        headers={
            "Authorization": f"Bearer {master}",
            "Content-Type": "application/json",
        },
    )
    urllib.request.urlopen(request, timeout=30).close()


client = (SECRETS / "client_key").read_text().strip()
try:
    ask("/key/update", {"key": client, **RIGHTS})
except urllib.error.HTTPError as error:
    if error.code != 404:
        raise SystemExit(f"LiteLLM refused the key with {error.code}.") from None
    ask("/key/generate", {"key": client, "key_alias": "worker", **RIGHTS})
