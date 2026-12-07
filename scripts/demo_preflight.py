#!/usr/bin/env python3
"""Preflight da demonstracao: valida Docker, portas, .env e prontidao antes de apresentar.

Nao altera a stack: so le o estado do Docker, sonda portas e consulta GET /api/v1/readiness.
Nenhum valor do .env e impresso ou gravado no relatorio; apenas nomes de chaves e estados.

Uso, a partir da raiz do repositorio (somente biblioteca padrao):
    python scripts/demo_preflight.py                antes de apresentar (stack no ar)
    python scripts/demo_preflight.py --before-up    antes do primeiro "up" (portas livres aceitas)
    python scripts/demo_preflight.py --no-wait      nao espera o ciclo de 60 s do beat

Codigos de saida:
    0  OK: todas as verificacoes passam e a prontidao geral e OPERATIONAL
    1  BLOQUEADO: Docker, portas, .env ou prontidao impedem a demonstracao
                  (inclui DEBUG ou ALLOW_ANONYMOUS_ACCESS ligados no .env)
    2  DEGRADADO: a stack responde, mas algum componente esta DEGRADED ou NOT_VERIFIED

O relatorio Markdown fica em reports/demo-readiness/evidence/preflight-<UTC>.md (pasta ignorada
pelo git). Para o beat, a prontidao e consultada duas vezes com 65 s de intervalo quando o estado
for NOT_VERIFIED, pois a primeira observacao do agendamento nao tem referencia anterior.
"""

import argparse
import json
import re
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import demo_env

REPO_ROOT = Path(__file__).resolve().parents[1]
ENV_PATH = REPO_ROOT / ".env"
REPORT_DIR = REPO_ROOT / "reports" / "demo-readiness" / "evidence"
PROJECT = "conformia-demo"
RELEASE112_PORTS = frozenset({38000, 38080})
REQUIRED_ENV_KEYS = (
    "ENVIRONMENT",
    "SECRET_KEY",
    "API_KEY",
    "POSTGRES_PASSWORD",
    "REDIS_PASSWORD",
    "MINIO_ROOT_USER",
    "MINIO_ROOT_PASSWORD",
)
PORT_KEYS = {
    "backend": ("BACKEND_PORT", 8000),
    "frontend": ("FRONTEND_PORT", 5173),
    "postgres": ("POSTGRES_PORT", 5432),
    "redis": ("REDIS_PORT", 6380),
    "minio": ("MINIO_PORT", 9000),
    "minio-console": ("MINIO_CONSOLE_PORT", 9001),
}
MIN_ANALYSTS = 2
# Valores aceitos pelo pydantic para bool verdadeiro; ligados bloqueiam a demonstracao.
UNSAFE_FLAGS = ("DEBUG", "ALLOW_ANONYMOUS_ACCESS")
TRUTHY_VALUES = frozenset({"1", "t", "true", "y", "yes", "on"})
BEAT_WAIT_SECONDS = 65

PASS, DEGRADED, BLOCKED = "PASS", "DEGRADED", "BLOCKED"
EXIT_CODES = {PASS: 0, DEGRADED: 2, BLOCKED: 1}
SEVERITY = {PASS: 0, DEGRADED: 1, BLOCKED: 2}


@dataclass
class Check:
    name: str
    status: str
    detail: str


@dataclass
class Report:
    checks: List[Check] = field(default_factory=list)
    components: List[Tuple[str, str, str]] = field(default_factory=list)
    readiness_status: str = "NAO CONSULTADA"

    def add(self, name: str, status: str, detail: str) -> None:
        self.checks.append(Check(name, status, detail))

    @property
    def exit_code(self) -> int:
        worst = max((c.status for c in self.checks), key=SEVERITY.__getitem__, default=PASS)
        return EXIT_CODES[worst]


Runner = Callable[..., subprocess.CompletedProcess]


def run_command(args: Sequence[str], timeout: int = 20) -> subprocess.CompletedProcess:
    return subprocess.run(list(args), capture_output=True, text=True, timeout=timeout, check=False)


def port_listening(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            return True
    except OSError:
        return False


def check_docker(run: Runner) -> Check:
    try:
        result = run(["docker", "info", "--format", "{{.ServerVersion}}"])
    except (OSError, subprocess.TimeoutExpired):
        return Check("docker", BLOCKED, "Docker nao respondeu (daemon parado ou CLI ausente)")
    if result.returncode != 0:
        return Check("docker", BLOCKED, "Docker nao respondeu (daemon parado ou CLI ausente)")
    return Check("docker", PASS, f"daemon ativo, versao {result.stdout.strip()}")


def parse_published(listing: str) -> Dict[int, List[Tuple[str, str]]]:
    """Mapeia porta do host -> [(container, projeto Compose)] a partir de `docker ps`."""
    published: Dict[int, List[Tuple[str, str]]] = {}
    for line in listing.splitlines():
        parts = line.split("\t")
        if len(parts) != 3:
            continue
        name, ports, labels = parts
        project = ""
        for label in labels.split(","):
            key, _, value = label.partition("=")
            if key == "com.docker.compose.project":
                project = value
        for port in expand_published_ports(ports):
            owners = published.setdefault(port, [])
            if (name, project) not in owners:
                owners.append((name, project))
    return published


def expand_published_ports(ports: str) -> set:
    """Portas do host publicadas, incluindo faixas como '0.0.0.0:9000-9001->9000-9001/tcp'."""
    expanded = set()
    for first, last in re.findall(r":(\d+)(?:-(\d+))?->", ports):
        start = int(first)
        end = int(last) if last else start
        expanded.update(range(start, end + 1))
    return expanded


def list_published(run: Runner) -> Dict[int, List[Tuple[str, str]]]:
    result = run(["docker", "ps", "--format", "{{.Names}}\t{{.Ports}}\t{{.Labels}}"])
    if result.returncode != 0:
        raise RuntimeError("docker ps falhou")
    return parse_published(result.stdout)


def check_ports(
    published: Dict[int, List[Tuple[str, str]]],
    ports: Dict[str, int],
    before_up: bool,
    listening: Callable[[int], bool],
) -> List[Check]:
    checks = []
    for service, port in sorted(ports.items(), key=lambda item: item[1]):
        owners = published.get(port, [])
        if port in RELEASE112_PORTS:
            checks.append(
                Check(f"porta {port} ({service})", BLOCKED, "porta reservada ao release112")
            )
        elif any(project == PROJECT for _, project in owners):
            checks.append(Check(f"porta {port} ({service})", PASS, "publicada por conformia-demo"))
        elif owners:
            foreign = sorted({project or "sem projeto" for _, project in owners})
            checks.append(
                Check(
                    f"porta {port} ({service})",
                    BLOCKED,
                    f"ocupada por outro projeto: {', '.join(foreign)}",
                )
            )
        elif listening(port):
            checks.append(
                Check(f"porta {port} ({service})", BLOCKED, "ocupada por processo fora do Docker")
            )
        elif before_up:
            checks.append(Check(f"porta {port} ({service})", PASS, "livre"))
        else:
            checks.append(
                Check(f"porta {port} ({service})", BLOCKED, "livre: stack nao publica esta porta")
            )
    return checks


def read_env_values(path: Path) -> Optional[Dict[str, str]]:
    if not path.is_file():
        return None
    return demo_env.read_assignments(path.read_text(encoding="utf-8").splitlines())


def check_env(values: Optional[Dict[str, str]]) -> List[Check]:
    if values is None:
        return [Check(".env", BLOCKED, "arquivo ausente: execute python scripts/demo_env.py")]
    checks = []
    for key in REQUIRED_ENV_KEYS:
        value = values.get(key, "")
        if not value:
            state, status = "ausente ou vazia", BLOCKED
        elif demo_env.PLACEHOLDER in value:
            state, status = "ainda com placeholder", BLOCKED
        else:
            state, status = "presente", PASS
        checks.append(Check(f"env {key}", status, state))
    for key in UNSAFE_FLAGS:
        if key not in values:
            checks.append(Check(f"env {key}", PASS, "ausente (padrao do codigo: desligado)"))
        elif values[key].strip().lower() in TRUTHY_VALUES:
            checks.append(Check(f"env {key}", BLOCKED, "ligado: a demonstracao exige desligado"))
        else:
            checks.append(Check(f"env {key}", PASS, "desligado"))
    analysts = analyst_ids(values.get("API_USERS", ""))
    if len(analysts) >= MIN_ANALYSTS:
        checks.append(Check("analistas", PASS, f"{len(analysts)} analistas distintos em API_USERS"))
    else:
        checks.append(
            Check(
                "analistas",
                BLOCKED,
                f"{len(analysts)} analista(s) distinto(s); exigido {MIN_ANALYSTS}",
            )
        )
    return checks


def analyst_ids(raw_users: str) -> List[str]:
    try:
        users = json.loads(raw_users or "[]")
    except json.JSONDecodeError:
        return []
    if not isinstance(users, list):
        return []
    return sorted(
        {
            str(user.get("user_id"))
            for user in users
            if isinstance(user, dict) and user.get("role") == "ANALISTA" and user.get("user_id")
        }
    )


def check_git_ignore(run: Runner) -> Check:
    try:
        result = run(["git", "-C", str(REPO_ROOT), "check-ignore", "-q", ".env"])
    except (OSError, subprocess.TimeoutExpired):
        return Check("git .env", BLOCKED, "git indisponivel para confirmar que .env e ignorado")
    if result.returncode == 0:
        return Check("git .env", PASS, ".env ignorado pelo git")
    return Check("git .env", BLOCKED, ".env NAO esta ignorado pelo git")


Fetcher = Callable[[str, str], Tuple[int, str]]


def fetch_readiness(url: str, api_key: str) -> Tuple[int, str]:
    request = urllib.request.Request(url, headers={"X-API-Key": api_key})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        return exc.code, ""
    except (urllib.error.URLError, OSError):
        return 0, ""


def evaluate_readiness(report: Report, body: dict) -> None:
    overall = str(body.get("status", ""))
    report.readiness_status = overall
    for name, component in sorted(body.get("components", {}).items()):
        report.components.append((name, component.get("state", "?"), component.get("reason", "")))
    if overall == "OPERATIONAL":
        report.add("prontidao geral", PASS, "OPERATIONAL")
    elif overall in ("DEGRADED", "NOT_VERIFIED"):
        report.add("prontidao geral", DEGRADED, overall)
    else:
        report.add("prontidao geral", BLOCKED, overall or "estado desconhecido")


def consult_readiness(
    report: Report,
    base_url: str,
    api_key: str,
    fetch: Fetcher,
    sleep: Callable[[float], None],
    wait_beat: bool,
) -> None:
    url = f"{base_url}/api/v1/readiness"
    code, raw = fetch(url, api_key)
    if code == 0:
        report.add("readiness", BLOCKED, "backend nao respondeu em " + base_url)
        return
    if code != 200:
        report.add("readiness", BLOCKED, f"HTTP {code} na consulta de prontidao")
        return
    body = parse_body(raw)
    if body is None:
        report.add("readiness", BLOCKED, "resposta de prontidao invalida")
        return
    if wait_beat and body.get("components", {}).get("beat", {}).get("state") == "NOT_VERIFIED":
        sleep(BEAT_WAIT_SECONDS)
        code, raw = fetch(url, api_key)
        retried = parse_body(raw) if code == 200 else None
        if retried is not None:
            body = retried
    evaluate_readiness(report, body)


def parse_body(raw: str) -> Optional[dict]:
    try:
        body = json.loads(raw)
    except ValueError:
        return None
    return body if isinstance(body, dict) else None


def write_report(report: Report, now: datetime) -> Path:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    path = REPORT_DIR / f"preflight-{now.strftime('%Y%m%dT%H%M%SZ')}.md"
    lines = [
        "# Preflight da demonstracao",
        "",
        f"- Data (UTC): {now.strftime('%Y-%m-%d %H:%M:%S')}",
        f"- Projeto Compose: {PROJECT}",
        f"- Prontidao geral: {report.readiness_status}",
        f"- Codigo de saida: {report.exit_code}",
        "",
        "## Verificacoes",
        "",
        "| Verificacao | Resultado | Detalhe |",
        "| --- | --- | --- |",
    ]
    lines += [f"| {c.name} | {c.status} | {c.detail} |" for c in report.checks]
    if report.components:
        lines += [
            "",
            "## Componentes da prontidao",
            "",
            "| Componente | Estado | Motivo |",
            "| --- | --- | --- |",
        ]
        lines += [f"| {n} | {s} | {r} |" for n, s, r in report.components]
    lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def gather(
    report: Report,
    run: Runner,
    env_path: Path,
    before_up: bool,
    wait_beat: bool,
    fetch: Fetcher,
    listening: Callable[[int], bool],
    sleep: Callable[[float], None],
) -> None:
    docker = check_docker(run)
    report.checks.append(docker)
    values = read_env_values(env_path)
    report.checks.extend(check_env(values))
    report.checks.append(check_git_ignore(run))

    ports = {}
    for service, (key, default) in PORT_KEYS.items():
        raw = (values or {}).get(key, "")
        ports[service] = int(raw) if raw.isdigit() else default
    if docker.status == PASS:
        try:
            published = list_published(run)
        except (RuntimeError, OSError, subprocess.TimeoutExpired):
            published = {}
            report.add("portas", BLOCKED, "nao foi possivel listar as portas publicadas")
        else:
            report.checks.extend(check_ports(published, ports, before_up, listening))
    else:
        report.add("portas", BLOCKED, "Docker indisponivel: portas nao verificadas")

    api_key = (values or {}).get("API_KEY", "")
    if values is None or not api_key:
        report.add("readiness", BLOCKED, "API_KEY ausente: consulta de prontidao impossivel")
        return
    base_url = f"http://127.0.0.1:{ports['backend']}"
    consult_readiness(report, base_url, api_key, fetch, sleep, wait_beat)


def main(argv: List[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--before-up", action="store_true", help="aceita portas livres")
    parser.add_argument("--no-wait", action="store_true", help="nao espera o ciclo do beat")
    args = parser.parse_args(argv)

    report = Report()
    gather(
        report,
        run=run_command,
        env_path=ENV_PATH,
        before_up=args.before_up,
        wait_beat=not args.no_wait,
        fetch=fetch_readiness,
        listening=port_listening,
        sleep=time.sleep,
    )
    now = datetime.now(timezone.utc)
    path = write_report(report, now)
    for check in report.checks:
        print(f"[{check.status}] {check.name}: {check.detail}")
    print(f"Prontidao geral: {report.readiness_status}")
    print(f"Relatorio: {path}")
    return report.exit_code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
