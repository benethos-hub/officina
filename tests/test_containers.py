"""The Compose files keep to the rules, and the servers of the tests answer."""

from __future__ import annotations

import ast
import json
import re
import subprocess
from pathlib import Path
from typing import Any

import nats
import psycopg
import pytest
import yaml
from nats.aio.client import Client

ROOT = Path(__file__).resolve().parent.parent
CONTAINERS = ROOT / "containers"
COMPOSE_FILES = sorted(CONTAINERS.rglob("compose*.y*ml"))
DOCKERFILES = sorted(CONTAINERS.rglob("Dockerfile*"))

# A tag that begins with at least two numbers, such as 19.0-trixie or v1.2.3.
VERSIONED = re.compile(r"[^:]+(:\d+)?[^:]*:v?\d+\.\d+[\w.-]*(@sha256:[0-9a-f]{64})?")

each_compose_file = pytest.mark.parametrize(
    "file", COMPOSE_FILES, ids=lambda path: path.relative_to(ROOT).as_posix()
)


def _services(file: Path) -> dict[str, dict[str, Any]]:
    services = yaml.safe_load(file.read_text(encoding="utf-8"))["services"]
    assert isinstance(services, dict)
    return services


def _is_on_loopback(port: Any) -> bool:
    if isinstance(port, dict):
        return port.get("host_ip") == "127.0.0.1"
    return str(port).startswith("127.0.0.1:")


def test_there_are_compose_files_to_check() -> None:
    assert COMPOSE_FILES


@each_compose_file
def test_every_port_is_on_the_loopback_address(file: Path) -> None:
    for name, service in _services(file).items():
        assert service.get("network_mode") != "host", name
        for port in service.get("ports", []):
            assert _is_on_loopback(port), f"{name}: {port}"


@each_compose_file
def test_every_image_carries_a_version_and_a_digest(file: Path) -> None:
    for name, service in _services(file).items():
        assert VERSIONED.fullmatch(service["image"]), f"{name}: {service['image']}"
        # A tag can lead to another image later.
        assert "@sha256:" in service["image"], f"{name}: {service['image']}"


@each_compose_file
def test_git_ignores_the_secrets(file: Path) -> None:
    secret = file.parent / "secrets" / "password"
    ignored = subprocess.run(
        ["git", "check-ignore", "--quiet", str(secret)], cwd=ROOT, check=False
    )
    assert ignored.returncode == 0


@pytest.mark.parametrize(
    "file",
    DOCKERFILES,
    ids=lambda path: path.relative_to(ROOT).as_posix(),
)
def test_a_base_image_is_pinned_and_root_runs_nothing(file: Path) -> None:
    lines = file.read_text(encoding="utf-8").splitlines()
    images = [line.split()[1] for line in lines if line.startswith("FROM ")]
    assert images
    for image in images:
        assert VERSIONED.fullmatch(image), image
        assert "@sha256:" in image, image
    # An image that is named here is not pinned. A stage has a name instead.
    assert not [line for line in lines if re.match(r"COPY --from=\S*[/:@]", line)]
    users = [line.split()[1] for line in lines if line.startswith("USER ")]
    assert users
    assert users[-1] not in {"root", "0"}


def test_an_image_has_one_pin_in_all_dockerfiles() -> None:
    pins: dict[str, set[str]] = {}
    for file in DOCKERFILES:
        for line in file.read_text(encoding="utf-8").splitlines():
            if line.startswith("FROM "):
                image = line.split()[1]
                pins.setdefault(image.partition(":")[0], set()).add(image)
    assert all(len(found) == 1 for found in pins.values()), pins


def test_a_build_gets_what_it_copies_and_no_secret() -> None:
    lines = (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
    rules = [line for line in lines if line and not line.startswith("#")]
    # Everything stays out, unless a line lets it in.
    assert rules[0] == "**"
    let_in = [rule.removeprefix("!") for rule in rules if rule.startswith("!")]
    for file in DOCKERFILES:
        for line in file.read_text(encoding="utf-8").splitlines():
            if not line.startswith("COPY ") or "--from=" in line:
                continue
            for source in line.split()[1:-1]:
                assert any(
                    f"{source}/".startswith(f"{one}/") or one.startswith(f"{source}/")
                    for one in let_in
                ), f"{file.parent.name}: {source}"
    # The last line that fits counts, so these stand below those that let in.
    last = max(index for index, rule in enumerate(rules) if rule.startswith("!"))
    # The build of the pages reads .env.local too, when it finds one.
    kept_out = {"**/secrets", "**/.env", "**/.env.*", "**/*.env", "**/*.key"}
    assert kept_out <= set(rules[last:])


@pytest.mark.parametrize("file", DOCKERFILES, ids=lambda path: path.parent.name)
def test_an_image_is_named_for_its_folder(file: Path) -> None:
    name = file.parent.name
    script = (file.parent / "build.sh").read_text(encoding="utf-8")
    assert f"--file containers/images/{name}/Dockerfile" in script
    assert f"--tag benethos-officina-{name} ." in script
    assert (file.parent / "README.md").is_file()


def test_the_image_of_the_server_takes_the_built_pages_and_no_tool() -> None:
    file = CONTAINERS / "images" / "server" / "Dockerfile"
    *_, pages, runs = file.read_text(encoding="utf-8").split("\nFROM ")
    assert pages.startswith("node:")
    # The packages are those of the lock file, and none runs a script of its own.
    assert re.findall(r"^RUN (.+)$", pages, re.MULTILINE) == [
        "npm ci --ignore-scripts --no-audit --no-fund",
        "npm run build",
    ]
    assert runs.startswith("python:")
    taken = re.findall(r"^COPY --from=pages (\S+) (\S+)$", runs, re.MULTILINE)
    assert taken == [("/src/packages/frontend/dist", "/app/pages")]
    assert re.search(r"\bOFFICINA_SERVER_PAGES_FOLDER=/app/pages\s", runs)


@pytest.mark.parametrize(
    "file",
    sorted(CONTAINERS.rglob("setup.sh")),
    ids=lambda path: path.relative_to(ROOT).as_posix(),
)
def test_a_setup_stops_when_it_makes_no_secret(file: Path) -> None:
    text = file.read_text(encoding="utf-8")
    assert re.search(r"^set -eu$", text, re.MULTILINE)
    # The state of the command inside is lost there.
    assert not re.search(r"^\s*(echo|printf)\b.*\$\(\s*openssl", text, re.MULTILINE)


def test_both_nats_servers_give_the_same_rights() -> None:
    def rights(folder: str) -> str:
        text = (CONTAINERS / folder / "nats.conf").read_text(encoding="utf-8")
        return text[text.index("authorization {") :]

    # The tests use other first tokens and other names of streams.
    development = rights("development/server")
    for name, wildcard in (("officina.", "*."), (".TASKS.", ".*.")):
        development = development.replace(name, wildcard)
    assert development == rights("test-nats-server")


def test_the_git_server_asks_no_other_machine() -> None:
    file = CONTAINERS / "test-git-server" / "compose.yaml"
    server = _services(file)["git-server"]
    environment = server["environment"]
    assert environment["FORGEJO__service__DISABLE_REGISTRATION"] == "true"
    assert environment["FORGEJO__server__OFFLINE_MODE"] == "true"
    assert environment["FORGEJO__cron_0X2E_update_checker__ENABLED"] == "false"


def test_the_gateway_limits_what_is_spent() -> None:
    folder = CONTAINERS / "development" / "gateway"
    config = yaml.safe_load((folder / "config.yaml").read_text(encoding="utf-8"))
    limit = config["litellm_settings"]
    assert limit["max_budget"] == 30
    # The count must not start again while the project runs.
    assert limit["budget_duration"] == "3650d"
    # LiteLLM keeps the count in a database only, and without one it warns
    # and refuses nothing.
    services = _services(folder / "compose.yaml")
    assert "database" in services["gateway"]["depends_on"]
    assert services["database"]["volumes"] == ["database:/var/lib/postgresql"]


def test_the_admin_pages_of_the_gateway_have_a_password_from_a_file() -> None:
    folder = CONTAINERS / "development" / "gateway"
    content = yaml.safe_load((folder / "compose.yaml").read_text(encoding="utf-8"))
    gateway = content["services"]["gateway"]
    assert "admin_password" in gateway["secrets"]
    assert content["secrets"]["admin_password"] == {"file": "./secrets/admin_password"}
    # Without a password of its own LiteLLM takes the master key as one.
    assert "UI_PASSWORD" not in gateway["environment"]
    start = (folder / "start.sh").read_text(encoding="utf-8")
    assert re.search(r"^UI_PASSWORD=.*/run/secrets/admin_password", start, re.M)
    assert re.search(r"^export .*\bUI_PASSWORD\b", start, re.M)


def test_the_gateway_sends_nothing_about_passwords_or_its_use() -> None:
    folder = CONTAINERS / "development" / "gateway"
    config = yaml.safe_load((folder / "config.yaml").read_text(encoding="utf-8"))
    settings = config["general_settings"]
    assert settings["password_policy_check_breached_passwords"] is False
    environment = _services(folder / "compose.yaml")["gateway"]["environment"]
    assert environment["LITELLM_TELEMETRY_DISABLED"] == "true"


def test_the_gateway_keeps_the_headers_of_a_worker_to_itself() -> None:
    # They say for which run a request is made. The provider is not to see that.
    folder = CONTAINERS / "development" / "gateway"
    for name in ("config.yaml", "compose.yaml", "start.sh"):
        assert (
            "forward_client_headers" not in (folder / name).read_text("utf-8").lower()
        )


def _models_of_the_gateway() -> list[dict[str, Any]]:
    config = CONTAINERS / "development" / "gateway" / "config.yaml"
    models = yaml.safe_load(config.read_text(encoding="utf-8"))["model_list"]
    assert isinstance(models, list)
    return models


def test_the_gateway_names_each_model_with_its_provider() -> None:
    names = [model["model_name"] for model in _models_of_the_gateway()]
    assert len(names) == len(set(names))
    for name in names:
        assert re.fullmatch(r"[a-z0-9-]+/[a-z0-9.-]+", name), name


def _rights_of_a_worker() -> dict[str, list[str]]:
    script = CONTAINERS / "development" / "gateway" / "add_client.py"
    (rights,) = (
        ast.literal_eval(line.value)
        for line in ast.parse(script.read_text(encoding="utf-8")).body
        if isinstance(line, ast.Assign) and ast.unparse(line.targets[0]) == "RIGHTS"
    )
    assert isinstance(rights, dict)
    return rights


def test_a_worker_may_ask_the_models_of_the_gateway_and_no_other() -> None:
    offered = [model["model_name"] for model in _models_of_the_gateway()]
    assert _rights_of_a_worker()["models"] == offered


def test_a_worker_asks_only_where_the_gateway_looks_for_the_model() -> None:
    # A batch holds its models deeper. The gateway would pass on any of them.
    ways = _rights_of_a_worker()["allowed_routes"]
    asks = r"(/v1)?/(messages|chat/completions|embeddings|models)"
    assert ways
    assert [one for one in ways if not re.fullmatch(asks, one)] == []


def test_the_gateway_knows_the_price_of_every_model() -> None:
    known_to_the_image = {"anthropic/claude-haiku-5-5"}
    for model in _models_of_the_gateway():
        settings = model["litellm_params"]
        if settings["model"] not in known_to_the_image:
            assert settings["input_cost_per_token"] > 0, model["model_name"]
            # An embedding model has no output to pay for.
            if model.get("model_info", {}).get("mode") != "embedding":
                assert settings["output_cost_per_token"] > 0, model["model_name"]


def test_a_worker_knows_the_real_names_of_the_models() -> None:
    folder = CONTAINERS / "development" / "gateway"
    offered = {
        model["model_name"]: model["litellm_params"]["model"]
        for model in _models_of_the_gateway()
    }
    lines = (folder / "setup.sh").read_text(encoding="utf-8").splitlines()
    lines += (CONTAINERS.parent / ".env.example").read_text("utf-8").splitlines()
    tables = [one for one in lines if one.startswith("OFFICINA_WORKER_MODELS=")]
    assert len(tables) == 2
    assert tables[0] == tables[1]
    for entry in json.loads(tables[0].partition("=")[2].strip("'")).values():
        assert offered[entry["name"]] == f"{entry['protocol']}/{entry['model']}"


def test_the_database_server_answers(postgres_url: str) -> None:
    with psycopg.connect(postgres_url) as connection:
        assert connection.info.server_version >= 190000
        row = connection.execute("SELECT current_database()").fetchone()
    assert row is not None
    assert row[0].startswith("tests_")


@pytest.mark.parametrize("user", ["nats_worker", "nats_server"])
async def test_the_nats_server_answers_each_user(
    user: str, nats_address: str, request: pytest.FixtureRequest
) -> None:
    name, password = request.getfixturevalue(user)
    connection = await nats.connect(nats_address, user=name, password=password)
    try:
        assert connection.is_connected
    finally:
        await connection.close()


async def test_the_nats_server_refuses_a_client_without_a_user(
    nats_address: str,
) -> None:
    client = Client()
    try:
        with pytest.raises(nats.errors.Error, match="Authorization Violation"):
            await client.connect(nats_address, allow_reconnect=False)
    finally:
        # A connection that was refused still holds its socket.
        await client.close()
