import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOCKERFILE = (ROOT / "Dockerfile").read_text()
COMPOSE = (ROOT / "docker-compose.yml").read_text()
DOCKERIGNORE = [l.strip() for l in (ROOT / ".dockerignore").read_text().splitlines()]


def instructions(name: str) -> list[str]:
    return [l.strip() for l in DOCKERFILE.splitlines() if l.strip().upper().startswith(name)]


def test_image_runs_as_a_non_root_user() -> None:
    users = instructions("USER")
    assert users and users[-1].split()[1] not in {"root", "0"}
    assert DOCKERFILE.index("useradd") < DOCKERFILE.index("USER ")


def test_image_never_copies_environment_files() -> None:
    for line in instructions("COPY") + instructions("ADD"):
        assert ".env" not in line.replace(".env.example", "")
        assert not re.search(r"COPY\s+\.\s", line + " ")  # no blanket "COPY . ."


def test_dockerignore_excludes_secrets_and_dev_state() -> None:
    for entry in (".env", ".env.*", ".venv/", ".venv-ai02/", "venv/", ".git", "tests/"):
        assert entry in DOCKERIGNORE, entry
    assert "!.env.example" in DOCKERIGNORE
    assert DOCKERIGNORE.index("!.env.example") > DOCKERIGNORE.index(".env.*")


def test_image_has_a_healthcheck_on_the_public_endpoint() -> None:
    assert instructions("HEALTHCHECK")
    assert "/api/v1/health" in DOCKERFILE and "/api/v1/health/database" not in DOCKERFILE


def test_image_ships_only_the_forecast_artifacts() -> None:
    copy_models = [l for l in instructions("COPY") if "models/" in l]
    assert len(copy_models) == 1
    for name in ("enrollment_forecast.pkl", "enrollment_metadata.json", "forecast_training_report.json"):
        assert name in copy_models[0]
        assert (ROOT / "models" / name).exists()


def test_image_installs_odbc_driver_and_pins_ml_versions() -> None:
    assert "msodbcsql18" in DOCKERFILE and "ACCEPT_EULA=Y" in DOCKERFILE
    assert "-c constraints.txt" in DOCKERFILE


def test_image_defaults_to_production_and_binds_all_interfaces_inside() -> None:
    assert "APP_ENV=production" in DOCKERFILE
    assert '"--host", "0.0.0.0"' in DOCKERFILE and "EXPOSE 8001" in DOCKERFILE


def test_constraints_match_the_model_metadata() -> None:
    import json

    runtime = json.loads((ROOT / "models" / "enrollment_metadata.json").read_text())["runtime"]
    pins = dict(
        line.split("==") for line in (ROOT / "constraints.txt").read_text().splitlines()
        if "==" in line
    )
    assert pins["scikit-learn"] == runtime["scikit_learn"]
    assert pins["numpy"] == runtime["numpy"]
    assert pins["pandas"] == runtime["pandas"]


def test_compose_loads_secrets_from_env_file_not_inline() -> None:
    assert "env_file: .env" in COMPOSE
    assert not re.search(r"(?i)(password|api_key|database_url)\s*:", COMPOSE)


def test_compose_hardens_the_container() -> None:
    for expected in ("read_only: true", "cap_drop:", "- ALL", "no-new-privileges:true", "restart: unless-stopped"):
        assert expected in COMPOSE, expected


def test_compose_publishes_the_port_on_loopback_only() -> None:
    ports = re.findall(r'-\s*"([^"]+:\d+:\d+)"', COMPOSE)
    assert ports == ["127.0.0.1:8001:8001"]


def test_compose_redirects_the_report_file_to_writable_storage() -> None:
    assert "DATA_QUALITY_REPORT_PATH: /tmp/" in COMPOSE and "- /tmp" in COMPOSE


@pytest.mark.skipif(shutil.which("docker") is None, reason="docker not installed")
def test_compose_file_is_valid_when_compose_is_available(tmp_path) -> None:
    probe = subprocess.run(["docker", "compose", "version"], capture_output=True, text=True)
    if probe.returncode != 0:
        pytest.skip("docker compose plugin not available")
    env = tmp_path / ".env"
    env.write_text("AI_API_KEY=x\n")
    result = subprocess.run(
        ["docker", "compose", "-f", str(ROOT / "docker-compose.yml"), "config", "-q"],
        capture_output=True, text=True, cwd=ROOT,
    )
    assert result.returncode == 0, result.stderr
