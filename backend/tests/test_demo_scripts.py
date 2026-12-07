"""Scripts da demonstracao: setup do .env (demo_env.py) e preflight (demo_preflight.py).

Os scripts sao exercitados com diretorios temporarios, Docker e HTTP falsos. Nenhum valor real
de .env e lido: os testes usam segredos descartaveis gerados na propria execucao.
"""

import json
import secrets
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import demo_env  # noqa: E402
import demo_preflight  # noqa: E402


def _secret_from_key_line(line: str) -> str:
    return line.split(":", 1)[1]


@pytest.fixture
def demo_env_paths(monkeypatch, tmp_path):
    env_path = tmp_path / "repo" / ".env"
    example_path = tmp_path / "repo" / ".env.example"
    example_path.parent.mkdir()
    example_path.write_text(
        "\n".join(
            [
                "ENVIRONMENT=development",
                "SECRET_KEY=CHANGE_ME",
                "API_KEY=CHANGE_ME",
                "POSTGRES_PASSWORD=CHANGE_ME",
                "REDIS_PASSWORD=CHANGE_ME",
                "MINIO_ROOT_USER=CHANGE_ME",
                "MINIO_ROOT_PASSWORD=CHANGE_ME",
                "API_USERS=[]",
                "",
            ]
        ),
        encoding="utf-8",
    )
    keys_dir = tmp_path / "keys"
    monkeypatch.setattr(demo_env, "ENV_PATH", env_path)
    monkeypatch.setattr(demo_env, "EXAMPLE_PATH", example_path)
    monkeypatch.setattr(demo_env, "REPO_ROOT", tmp_path / "repo")
    monkeypatch.setenv("CONFORMIA_DEMO_KEYS_DIR", str(keys_dir))
    return env_path, keys_dir


def _users_from_env(env_path: Path) -> list:
    values = demo_env.read_assignments(env_path.read_text(encoding="utf-8").splitlines())
    return json.loads(values["API_USERS"])


# --- demo_env.py ------------------------------------------------------------------------


def test_fill_placeholders_gives_each_placeholder_its_own_secret():
    line = "POSTGRES_PASSWORD=CHANGE_ME-CHANGE_ME"
    filled = demo_env.fill_placeholders(line)
    assert "CHANGE_ME" not in filled
    first, second = filled.split("=", 1)[1].split("-")
    assert first != second and len(first) == 32


def test_fresh_env_creates_secrets_and_two_demo_analysts(demo_env_paths, capsys):
    env_path, keys_dir = demo_env_paths
    assert demo_env.run(force=False, rotate=False) == 0

    lines = env_path.read_text(encoding="utf-8").splitlines()
    values = demo_env.read_assignments(lines)
    assert "CHANGE_ME" not in env_path.read_text(encoding="utf-8")
    assert values["SECRET_KEY"] and values["API_KEY"] != values["SECRET_KEY"]

    users = _users_from_env(env_path)
    analysts = {u["user_id"]: u for u in users if u["role"] == "ANALISTA"}
    assert set(analysts) == {"demo.analista1", "demo.analista2"}
    for user_id, entry in analysts.items():
        key_line = (keys_dir / f"{user_id}.key").read_text(encoding="utf-8").strip()
        assert key_line.startswith(f"{user_id}:")
        assert demo_env.key_matches(_secret_from_key_line(key_line), entry["key_hash"])


def test_run_never_prints_secret_values(demo_env_paths, capsys):
    env_path, keys_dir = demo_env_paths
    demo_env.run(force=False, rotate=False)
    printed = capsys.readouterr().out
    values = demo_env.read_assignments(env_path.read_text(encoding="utf-8").splitlines())
    for key in ("SECRET_KEY", "API_KEY", "POSTGRES_PASSWORD"):
        assert values[key] not in printed
    for user_id in demo_env.DEMO_ANALYSTS:
        secret = _secret_from_key_line((keys_dir / f"{user_id}.key").read_text().strip())
        assert secret not in printed
    assert "demo.analista1" in printed


def test_second_run_is_idempotent_and_keeps_secrets(demo_env_paths):
    env_path, keys_dir = demo_env_paths
    demo_env.run(force=False, rotate=False)
    before_env = env_path.read_text(encoding="utf-8")
    before_keys = {p.name: p.read_text() for p in keys_dir.glob("*.key")}

    assert demo_env.run(force=False, rotate=False) == 0

    assert env_path.read_text(encoding="utf-8") == before_env
    assert {p.name: p.read_text() for p in keys_dir.glob("*.key")} == before_keys


def test_existing_env_keeps_custom_values_and_adds_missing_users(demo_env_paths):
    env_path, _ = demo_env_paths
    env_path.write_text(
        "SECRET_KEY=valor-antigo-mantido\nENVIRONMENT=development\n", encoding="utf-8"
    )
    demo_env.run(force=False, rotate=False)
    values = demo_env.read_assignments(env_path.read_text(encoding="utf-8").splitlines())
    assert values["SECRET_KEY"] == "valor-antigo-mantido"
    assert {u["user_id"] for u in _users_from_env(env_path)} == set(demo_env.DEMO_ANALYSTS)


def test_missing_key_file_for_existing_user_is_an_error(demo_env_paths, capsys):
    _, keys_dir = demo_env_paths
    demo_env.run(force=False, rotate=False)
    (keys_dir / "demo.analista2.key").unlink()
    assert demo_env.main([]) == 1
    assert "use --rotate-analysts" in capsys.readouterr().err


def test_rotate_analysts_replaces_hashes_and_key_files(demo_env_paths):
    env_path, keys_dir = demo_env_paths
    demo_env.run(force=False, rotate=False)
    old_hashes = {u["user_id"]: u["key_hash"] for u in _users_from_env(env_path)}

    assert demo_env.run(force=False, rotate=True) == 0

    new_users = {u["user_id"]: u for u in _users_from_env(env_path)}
    for user_id in demo_env.DEMO_ANALYSTS:
        assert new_users[user_id]["key_hash"] != old_hashes[user_id]
        key_line = (keys_dir / f"{user_id}.key").read_text(encoding="utf-8").strip()
        assert demo_env.key_matches(_secret_from_key_line(key_line), new_users[user_id]["key_hash"])


def test_keys_dir_inside_repository_is_refused(demo_env_paths, monkeypatch, capsys):
    monkeypatch.setenv("CONFORMIA_DEMO_KEYS_DIR", str(demo_env.REPO_ROOT / "chaves"))
    assert demo_env.main([]) == 1
    assert "dentro do repositorio" in capsys.readouterr().err


def test_invalid_api_users_json_is_rejected(demo_env_paths, capsys):
    env_path, _ = demo_env_paths
    env_path.write_text("API_USERS=[nao-e-json\n", encoding="utf-8")
    assert demo_env.main([]) == 1
    assert "API_USERS" in capsys.readouterr().err


def test_force_regenerates_all_secrets(demo_env_paths):
    env_path, _ = demo_env_paths
    demo_env.run(force=False, rotate=False)
    first = demo_env.read_assignments(env_path.read_text(encoding="utf-8").splitlines())
    demo_env.run(force=True, rotate=False)
    second = demo_env.read_assignments(env_path.read_text(encoding="utf-8").splitlines())
    assert first["SECRET_KEY"] != second["SECRET_KEY"]


def test_prepare_writes_safe_flags_even_when_template_enables_them(demo_env_paths, capsys):
    env_path, _ = demo_env_paths
    example = env_path.parent / ".env.example"
    example.write_text(
        example.read_text(encoding="utf-8") + "DEBUG=True\nALLOW_ANONYMOUS_ACCESS=true\n",
        encoding="utf-8",
    )
    assert demo_env.run(force=False, rotate=False) == 0
    values = demo_env.read_assignments(env_path.read_text(encoding="utf-8").splitlines())
    assert values["DEBUG"] == "False"
    assert values["ALLOW_ANONYMOUS_ACCESS"] == "false"
    assert "ALLOW_ANONYMOUS_ACCESS" in capsys.readouterr().out


def test_prepare_overrides_unsafe_flags_in_existing_env_and_keeps_other_values(demo_env_paths):
    env_path, _ = demo_env_paths
    env_path.write_text(
        "DEBUG=true\nALLOW_ANONYMOUS_ACCESS=true\nSECRET_KEY=mantido\n", encoding="utf-8"
    )
    assert demo_env.run(force=False, rotate=False) == 0
    values = demo_env.read_assignments(env_path.read_text(encoding="utf-8").splitlines())
    assert values["DEBUG"] == "False"
    assert values["ALLOW_ANONYMOUS_ACCESS"] == "false"
    assert values["SECRET_KEY"] == "mantido"


# --- demo_preflight.py ------------------------------------------------------------------

LISTING = (
    "conformia-backend\t0.0.0.0:8000->8000/tcp, [::]:8000->8000/tcp\t"
    "com.docker.compose.project=conformia-demo,com.docker.compose.service=backend\n"
    "conformia-release112-backend\t127.0.0.1:38000->8000/tcp\t"
    "com.docker.compose.project=conformia-release112\n"
)


def _ok_run(args, **kwargs):
    return subprocess.CompletedProcess(args=args, returncode=0, stdout="26.1\n", stderr="")


def test_parse_published_maps_host_ports_to_projects():
    published = demo_preflight.parse_published(LISTING)
    assert published[8000] == [("conformia-backend", "conformia-demo")]
    assert published[38000] == [("conformia-release112-backend", "conformia-release112")]


def test_published_port_range_is_expanded_and_attributed():
    listing = (
        "conformia-minio\t0.0.0.0:9000-9001->9000-9001/tcp, [::]:9000-9001->9000-9001/tcp\t"
        "com.docker.compose.project=conformia-demo\n"
    )
    published = demo_preflight.parse_published(listing)
    assert set(published) == {9000, 9001}
    assert published[9001] == [("conformia-minio", "conformia-demo")]


def test_ports_published_by_demo_stack_pass():
    published = demo_preflight.parse_published(LISTING)
    checks = demo_preflight.check_ports(
        published, {"backend": 8000}, before_up=False, listening=lambda p: True
    )
    assert checks[0].status == demo_preflight.PASS


def test_port_owned_by_other_project_is_blocked():
    published = {8000: [("conformia-release112-backend", "conformia-release112")]}
    checks = demo_preflight.check_ports(
        published, {"backend": 8000}, before_up=False, listening=lambda p: True
    )
    assert checks[0].status == demo_preflight.BLOCKED
    assert "conformia-release112" in checks[0].detail


def test_release112_reserved_port_is_always_blocked():
    checks = demo_preflight.check_ports(
        {}, {"frontend": 38080}, before_up=True, listening=lambda p: False
    )
    assert checks[0].status == demo_preflight.BLOCKED


def test_free_port_is_blocked_when_stack_should_be_up_and_ok_before_up():
    assert (
        demo_preflight.check_ports({}, {"redis": 6380}, before_up=False, listening=lambda p: False)[
            0
        ].status
        == demo_preflight.BLOCKED
    )
    assert (
        demo_preflight.check_ports({}, {"redis": 6380}, before_up=True, listening=lambda p: False)[
            0
        ].status
        == demo_preflight.PASS
    )


def test_process_outside_docker_on_port_is_blocked():
    checks = demo_preflight.check_ports(
        {}, {"postgres": 5432}, before_up=True, listening=lambda p: True
    )
    assert checks[0].status == demo_preflight.BLOCKED


def test_docker_unavailable_is_blocked():
    def broken(args, **kwargs):
        raise OSError("docker ausente")

    assert demo_preflight.check_docker(broken).status == demo_preflight.BLOCKED
    assert demo_preflight.check_docker(_ok_run).status == demo_preflight.PASS


def test_env_placeholders_and_missing_keys_are_blocked_without_values():
    checks = demo_preflight.check_env(
        {"SECRET_KEY": "CHANGE_ME", "API_USERS": "[]", "ENVIRONMENT": "development"}
    )
    blocked = {c.name for c in checks if c.status == demo_preflight.BLOCKED}
    assert "env SECRET_KEY" in blocked
    assert "env API_KEY" in blocked
    assert "analistas" in blocked
    assert all("CHANGE_ME" not in c.detail for c in checks)


def _preflight_env_text(overrides):
    """Monta um .env descartavel com segredos gerados na execucao (nunca o .env real)."""
    values = {
        "ENVIRONMENT": "production",
        "SECRET_KEY": secrets.token_hex(16),
        "API_KEY": secrets.token_hex(16),
        "POSTGRES_PASSWORD": secrets.token_hex(16),
        "REDIS_PASSWORD": secrets.token_hex(16),
        "MINIO_ROOT_USER": "minio-teste",
        "MINIO_ROOT_PASSWORD": secrets.token_hex(16),
        "DEBUG": "False",
        "ALLOW_ANONYMOUS_ACCESS": "false",
        "API_USERS": json.dumps(
            [
                {"user_id": "demo.analista1", "role": "ANALISTA"},
                {"user_id": "demo.analista2", "role": "ANALISTA"},
            ]
        ),
    }
    values.update(overrides)
    return "\n".join(f"{key}={value}" for key, value in values.items()) + "\n"


def _preflight_fake_run(args, **kwargs):
    stdout = "26.1\n" if args[:2] == ["docker", "info"] else ""
    return subprocess.CompletedProcess(args=args, returncode=0, stdout=stdout, stderr="")


def _preflight_fetch(url, api_key):
    return 200, json.dumps({"status": "OPERATIONAL", "components": {}})


def _gather_with_env(tmp_path, overrides):
    env_text = _preflight_env_text(overrides)
    env_file = tmp_path / ".env"
    env_file.write_text(env_text, encoding="utf-8")
    report = demo_preflight.Report()
    demo_preflight.gather(
        report,
        run=_preflight_fake_run,
        env_path=env_file,
        before_up=True,
        wait_beat=False,
        fetch=_preflight_fetch,
        listening=lambda port: False,
        sleep=lambda seconds: None,
    )
    return report, env_text


FLAG_CASES = [
    ("DEBUG", "true"),
    ("DEBUG", "True"),
    ("ALLOW_ANONYMOUS_ACCESS", "true"),
    ("ALLOW_ANONYMOUS_ACCESS", "1"),
]


@pytest.mark.parametrize(("key", "value"), FLAG_CASES)
def test_preflight_blocks_when_debug_or_anonymous_access_is_on(tmp_path, key, value):
    report, _ = _gather_with_env(tmp_path, {key: value})
    blocked = {c.name for c in report.checks if c.status == demo_preflight.BLOCKED}
    assert f"env {key}" in blocked
    assert report.exit_code == 1


def test_preflight_report_never_contains_secret_values(tmp_path):
    report, env_text = _gather_with_env(tmp_path, {"ALLOW_ANONYMOUS_ACCESS": "true"})
    text = " ".join(f"{c.name} {c.detail}" for c in report.checks)
    secret_keys = ("SECRET_KEY", "API_KEY", "POSTGRES_PASSWORD", "REDIS_PASSWORD")
    for line in env_text.splitlines():
        key, _, value = line.partition("=")
        if key in secret_keys:
            assert value not in text


def test_preflight_passes_when_debug_and_anonymous_access_are_off(tmp_path):
    report, _ = _gather_with_env(tmp_path, {})
    statuses = {c.name: c.status for c in report.checks}
    assert statuses["env DEBUG"] == demo_preflight.PASS
    assert statuses["env ALLOW_ANONYMOUS_ACCESS"] == demo_preflight.PASS
    assert report.exit_code == 0


def test_env_absent_is_blocked():
    checks = demo_preflight.check_env(None)
    assert [c.status for c in checks] == [demo_preflight.BLOCKED]


def test_two_distinct_analysts_pass_env_analyst_check():
    users = json.dumps(
        [
            {"user_id": "demo.analista1", "role": "ANALISTA", "key_hash": "x"},
            {"user_id": "demo.analista2", "role": "ANALISTA", "key_hash": "y"},
            {"user_id": "aud.um", "role": "AUDITOR", "key_hash": "z"},
        ]
    )
    checks = demo_preflight.check_env({"API_USERS": users})
    analyst = next(c for c in checks if c.name == "analistas")
    assert analyst.status == demo_preflight.PASS


def test_readiness_status_maps_to_exit_codes():
    def exit_for(status):
        report = demo_preflight.Report()
        demo_preflight.evaluate_readiness(report, {"status": status, "components": {}})
        return report.exit_code

    assert exit_for("OPERATIONAL") == 0
    assert exit_for("DEGRADED") == 2
    assert exit_for("NOT_VERIFIED") == 2
    assert exit_for("UNAVAILABLE") == 1
    assert exit_for("NOT_CONFIGURED") == 1


def test_unauthorized_readiness_is_blocked():
    report = demo_preflight.Report()
    demo_preflight.consult_readiness(
        report,
        "http://127.0.0.1:8000",
        "chave",
        fetch=lambda url, key: (401, ""),
        sleep=lambda s: None,
        wait_beat=False,
    )
    assert report.exit_code == 1


def test_unreachable_backend_is_blocked():
    report = demo_preflight.Report()
    demo_preflight.consult_readiness(
        report,
        "http://127.0.0.1:8000",
        "chave",
        fetch=lambda url, key: (0, ""),
        sleep=lambda s: None,
        wait_beat=False,
    )
    assert report.exit_code == 1


def test_not_verified_beat_waits_one_cycle_and_refetches():
    calls = []
    first = {"status": "NOT_VERIFIED", "components": {"beat": {"state": "NOT_VERIFIED"}}}
    second = {"status": "OPERATIONAL", "components": {"beat": {"state": "OPERATIONAL"}}}
    responses = [json.dumps(first), json.dumps(second)]

    def fetch(url, key):
        calls.append(url)
        return 200, responses.pop(0)

    slept = []
    report = demo_preflight.Report()
    demo_preflight.consult_readiness(
        report,
        "http://127.0.0.1:8000",
        "chave",
        fetch=fetch,
        sleep=slept.append,
        wait_beat=True,
    )
    assert slept == [demo_preflight.BEAT_WAIT_SECONDS]
    assert len(calls) == 2
    assert report.readiness_status == "OPERATIONAL"
    assert report.exit_code == 0


def test_report_never_contains_api_key_value(tmp_path, monkeypatch):
    monkeypatch.setattr(demo_preflight, "REPORT_DIR", tmp_path / "evidence")
    api_key = "chave-de-teste-nao-vazar-9k2"
    env_values = {
        "API_KEY": api_key,
        "SECRET_KEY": "segredo-de-teste",
        "POSTGRES_PASSWORD": "senha-de-teste",
        "REDIS_PASSWORD": "redis-de-teste",
        "MINIO_ROOT_USER": "minio-user-teste",
        "MINIO_ROOT_PASSWORD": "minio-pass-teste",
        "ENVIRONMENT": "development",
        "API_USERS": json.dumps(
            [
                {"user_id": "demo.analista1", "role": "ANALISTA", "key_hash": "h1"},
                {"user_id": "demo.analista2", "role": "ANALISTA", "key_hash": "h2"},
            ]
        ),
    }
    report = demo_preflight.Report()
    report.checks.extend(demo_preflight.check_env(env_values))

    def fetch(url, key):
        assert key == api_key
        return 200, json.dumps(
            {
                "status": "OPERATIONAL",
                "components": {"ocr": {"state": "OPERATIONAL", "reason": "tesseract ok"}},
            }
        )

    demo_preflight.consult_readiness(
        report,
        "http://127.0.0.1:8000",
        api_key,
        fetch=fetch,
        sleep=lambda s: None,
        wait_beat=False,
    )
    from datetime import datetime, timezone

    path = demo_preflight.write_report(report, datetime(2026, 12, 7, tzinfo=timezone.utc))
    content = path.read_text(encoding="utf-8")
    for secret in (api_key, "segredo-de-teste", "senha-de-teste", "redis-de-teste"):
        assert secret not in content
    assert "OPERATIONAL" in content
