"""Start the local stores and verify Qdrant and worker-store connectivity."""

import os
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

ENV_FILE = Path(".env")
ENV_EXAMPLE = Path(".env.example")
COMPOSE_FILE = Path("deploy/docker-compose.dev.yml")
QDRANT_URL_KEY = "BUSMORA_AI_QDRANT__URL"


def ensure_env_file(path: Path = ENV_FILE, example: Path = ENV_EXAMPLE) -> None:
    if not path.exists():
        shutil.copyfile(example, path)
        sys.stdout.write("Created .env from .env.example.\n")
        return

    content = path.read_text(encoding="utf-8")
    defaults = _env_values(example.read_text(encoding="utf-8"))
    additions = [
        f"{key}={value}" for key, value in defaults.items() if not _has_env_key(content, key)
    ]
    if not additions:
        return
    with path.open("a", encoding="utf-8") as env_file:
        if content and not content.endswith("\n"):
            env_file.write("\n")
        env_file.write("\n".join(additions) + "\n")
    sys.stdout.write("Added missing local settings to .env without replacing existing values.\n")


def _has_env_key(content: str, key: str) -> bool:
    return any(line.split("=", 1)[0].strip() == key for line in content.splitlines() if "=" in line)


def _env_values(content: str) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in content.splitlines():
        if not line or line.lstrip().startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        values[name.strip()] = value.strip()
    return values


def validate_local_qdrant_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme != "http" or parsed.hostname not in {"localhost", "127.0.0.1"}:
        raise RuntimeError("Qdrant init only accepts a localhost Qdrant URL.")
    if parsed.port != 6333:
        raise RuntimeError("Qdrant init expects the local Qdrant service on port 6333.")


def main() -> None:
    ensure_env_file()
    for key, value in _read_env(ENV_FILE).items():
        os.environ.setdefault(key, value)

    qdrant_url = os.environ.get(QDRANT_URL_KEY)
    if not qdrant_url:
        raise RuntimeError(f"{QDRANT_URL_KEY} is missing from .env.")
    validate_local_qdrant_url(qdrant_url)

    docker = shutil.which("docker")
    if docker is None:
        raise RuntimeError("Docker is required to initialize local Qdrant.")
    # Fixed executable and arguments; user-controlled values are only validated URLs.
    subprocess.run([docker, "compose", "-f", str(COMPOSE_FILE), "up", "-d", "--wait"], check=True)  # noqa: S603
    subprocess.run([sys.executable, "-m", "pytest", "-m", "integration"], check=True)

    sys.stdout.write("Qdrant and local AI store connection tests passed.\n")


def _read_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.lstrip().startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip("\"'")
    return values


if __name__ == "__main__":
    main()
