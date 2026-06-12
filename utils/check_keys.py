import os
import json
import urllib.request
import urllib.error
from pathlib import Path


ENV_FILE = Path(".env")

KEYS = {
    "OPENAI_API_KEY": {
        "url": "https://api.openai.com/v1/models",
        "headers": lambda key: {"Authorization": f"Bearer {key}"},
    },
    "ANTHROPIC_API_KEY": {
        "url": "https://api.anthropic.com/v1/models",
        "headers": lambda key: {
            "x-api-key": key,
            "anthropic-version": "2023-06-01",
        },
    },
    "GOOGLE_API_KEY": {
        "url": lambda key: f"https://generativelanguage.googleapis.com/v1beta/models?key={key}",
        "headers": lambda key: {},
    },
    "DEEPSEEK_API_KEY": {
        "url": "https://api.deepseek.com/models",
        "headers": lambda key: {"Authorization": f"Bearer {key}"},
    },
    "GROQ_API_KEY": {
        "url": "https://api.groq.com/openai/v1/models",
        "headers": lambda key: {"Authorization": f"Bearer {key}"},
    },
    "OPENROUTER_API_KEY": {
        "url": "https://openrouter.ai/api/v1/key",
        "headers": lambda key: {"Authorization": f"Bearer {key}"},
    },
    "GROK_API_KEY": {
        "url": "https://api.x.ai/v1/models",
        "headers": lambda key: {"Authorization": f"Bearer {key}"},
    },
}


def load_dotenv(path: Path, override: bool = True) -> None:
    if not path.exists():
        return

    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue

        name, value = line.split("=", 1)
        name = name.strip()
        value = value.strip().strip('"').strip("'")

        if override:
            os.environ[name] = value
        else:
            os.environ.setdefault(name, value)


def mask_key(key: str) -> str:
    if len(key) <= 10:
        return "***"
    return f"{key[:6]}...{key[-4:]}"


def check_key(name: str, config: dict) -> tuple[bool, str]:
    key = os.getenv(name)

    if not key:
        return False, "missing"

    url = config["url"](key) if callable(config["url"]) else config["url"]
    headers = config["headers"](key)

    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": "claimledger-key-check/0.1",
            **headers,
        },
        method="GET",
    )

    try:
        with urllib.request.urlopen(req, timeout=20) as response:
            status = response.status
            body = response.read(500).decode("utf-8", errors="replace")

        if 200 <= status < 300:
            return True, f"valid ({status}) {mask_key(key)}"

        return False, f"unexpected status {status} {mask_key(key)}: {body[:120]}"

    except urllib.error.HTTPError as e:
        body = e.read(500).decode("utf-8", errors="replace")
        if e.code in (401, 403):
            return False, f"invalid/unauthorized ({e.code}) {mask_key(key)}"
        return False, f"http error {e.code} {mask_key(key)}: {body[:160]}"

    except Exception as e:
        return False, f"error {mask_key(key)}: {type(e).__name__}: {e}"


def main() -> None:
    load_dotenv(ENV_FILE, override=True)

    print("API key validity check\n")

    for name, config in KEYS.items():
        ok, msg = check_key(name, config)
        symbol = "✅" if ok else "❌"
        print(f"{symbol} {name}: {msg}")


if __name__ == "__main__":
    main()
