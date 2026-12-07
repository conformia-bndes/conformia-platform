#!/usr/bin/env python3
"""Gera ou atualiza o .env da demonstracao sem exibir nenhum valor sensivel.

Substitui `make env` (bash) por um fluxo que roda em PowerShell, Git Bash e WSL. Usa apenas a
biblioteca padrao e funciona sem `make`.

Uso, a partir da raiz do repositorio:
    python scripts/demo_env.py                  cria o .env ou acrescenta chaves ausentes
    python scripts/demo_env.py --rotate-analysts  reemite as chaves dos analistas da demo
    python scripts/demo_env.py --force          regenera o .env inteiro (novos segredos)

Regras:
- Cada CHANGE_ME de .env.example recebe um segredo aleatorio. Um .env existente nunca e
  sobrescrito sem --force; sem --force so as chaves ausentes sao acrescentadas.
- DEBUG=False e ALLOW_ANONYMOUS_ACCESS=false sao gravados em todo .env gerado ou atualizado,
  mesmo que o modelo ou o .env existente os tragam ligados. ENVIRONMENT nao e alterado.
- Os analistas demo.analista1 e demo.analista2 (ANALISTA, distintos) ficam em API_USERS. O .env
  guarda apenas o hash PBKDF2-HMAC-SHA256 com sal proprio, no formato aceito pelo servidor.
- A chave em texto ("<user_id>:<segredo>") vai para <user_id>.key num diretorio FORA do
  repositorio: %LOCALAPPDATA%\\conformia-demo\\keys no Windows e
  ~/.config/conformia-demo/keys nos demais. CONFORMIA_DEMO_KEYS_DIR substitui o caminho.
  O arquivo e criado com permissao restrita e nunca e impresso.
- Nenhum valor e impresso: a saida lista apenas nomes de chaves alteradas e caminhos de arquivo.

Codigos de saida: 0 sucesso; 1 erro (ex.: chave de analista ausente ou divergente do .env).
"""

import argparse
import hashlib
import hmac
import json
import os
import re
import secrets
import sys
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parents[1]
ENV_PATH = REPO_ROOT / ".env"
EXAMPLE_PATH = REPO_ROOT / ".env.example"
DEMO_ANALYSTS = ("demo.analista1", "demo.analista2")
PBKDF2_ITERATIONS = 200_000
# Valores seguros da demonstracao: prevalecem sobre o modelo e sobre um .env existente.
DEMO_SAFE_FLAGS = {"DEBUG": "False", "ALLOW_ANONYMOUS_ACCESS": "false"}
PLACEHOLDER = "CHANGE_ME"
ASSIGNMENT = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=(.*)$")
USER_ID = re.compile(r"^[a-z0-9._-]{3,64}$")


class DemoEnvError(Exception):
    """Erro esperado de configuracao; a mensagem nunca contem valores sensiveis."""


def fresh_secret() -> str:
    return secrets.token_hex(16)


def fill_placeholders(line: str) -> str:
    while PLACEHOLDER in line:
        line = line.replace(PLACEHOLDER, fresh_secret(), 1)
    return line


def unquote(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1]
    return value


def read_assignments(lines: List[str]) -> Dict[str, str]:
    values: Dict[str, str] = {}
    for raw in lines:
        match = ASSIGNMENT.match(raw.rstrip("\r"))
        if match:
            values[match.group(1)] = unquote(match.group(2).strip())
    return values


def example_assignments() -> List[Tuple[str, str]]:
    pairs = []
    for raw in EXAMPLE_PATH.read_text(encoding="utf-8").splitlines():
        match = ASSIGNMENT.match(raw.rstrip("\r"))
        if match:
            pairs.append((match.group(1), raw.rstrip("\r")))
    return pairs


def hash_key(secret: str, salt: Optional[bytes] = None) -> str:
    salt = salt or os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", secret.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def key_matches(secret: str, encoded: str) -> bool:
    try:
        _, iterations, salt_hex, digest_hex = encoded.split("$")
        candidate = hashlib.pbkdf2_hmac(
            "sha256", secret.encode("utf-8"), bytes.fromhex(salt_hex), int(iterations)
        )
    except ValueError:
        return False
    return hmac.compare_digest(candidate.hex(), digest_hex)


def default_keys_dir() -> Path:
    override = os.environ.get("CONFORMIA_DEMO_KEYS_DIR")
    if override:
        return Path(override).expanduser()
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "conformia-demo" / "keys"


def resolve_keys_dir() -> Path:
    keys_dir = default_keys_dir().resolve()
    if keys_dir == REPO_ROOT or REPO_ROOT in keys_dir.parents:
        raise DemoEnvError("o diretorio de chaves nao pode estar dentro do repositorio")
    keys_dir.mkdir(parents=True, exist_ok=True)
    return keys_dir


def write_new_key_file(path: Path, content: str) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(content + "\n")


def replace_key_file(path: Path, content: str) -> None:
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(content + "\n")
    os.replace(tmp_name, path)


def issue_analyst(user_id: str) -> Tuple[Dict[str, str], str]:
    """Gera (entrada para API_USERS, chave em texto) com segredo novo."""
    if not USER_ID.match(user_id):
        raise DemoEnvError(f"user_id invalido: {user_id}")
    secret = secrets.token_urlsafe(32)
    entry = {"user_id": user_id, "role": "ANALISTA", "key_hash": hash_key(secret)}
    if not key_matches(secret, entry["key_hash"]):
        raise DemoEnvError("autoverificacao do hash PBKDF2 falhou")
    return entry, f"{user_id}:{secret}"


def load_users(assignments: Dict[str, str]) -> List[dict]:
    raw = assignments.get("API_USERS", "").strip()
    if not raw:
        return []
    try:
        users = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise DemoEnvError("API_USERS nao e um JSON valido") from exc
    if not isinstance(users, list):
        raise DemoEnvError("API_USERS deve ser uma lista JSON")
    return users


def ensure_demo_analysts(
    users: List[dict], keys_dir: Path, rotate: bool, changed: List[str], notes: List[str]
) -> List[dict]:
    by_id = {u.get("user_id"): u for u in users if isinstance(u, dict)}
    for user_id in DEMO_ANALYSTS:
        key_path = keys_dir / f"{user_id}.key"
        existing = by_id.get(user_id)
        if existing is None or rotate:
            entry, key_line = issue_analyst(user_id)
            if key_path.exists() and not rotate:
                raise DemoEnvError(
                    f"arquivo de chave orfao em {key_path}; remova-o ou use --rotate-analysts"
                )
            if rotate and key_path.exists():
                replace_key_file(key_path, key_line)
            else:
                write_new_key_file(key_path, key_line)
            by_id[user_id] = entry
            changed.append(f"API_USERS[{user_id}]")
            notes.append(f"chave de {user_id} emitida em {key_path} (conteudo oculto)")
            continue
        if not key_path.is_file():
            raise DemoEnvError(f"chave de {user_id} ausente em {key_path}; use --rotate-analysts")
        presented = key_path.read_text(encoding="utf-8").strip()
        user_part, _, secret = presented.partition(":")
        if user_part != user_id or not key_matches(secret, existing.get("key_hash", "")):
            raise DemoEnvError(f"chave de {user_id} nao corresponde ao .env; use --rotate-analysts")
        notes.append(f"chave de {user_id} confere com o .env (conteudo oculto)")
    ordered = [u for u in users if isinstance(u, dict) and u.get("user_id") not in DEMO_ANALYSTS]
    ordered.extend(by_id[user_id] for user_id in DEMO_ANALYSTS)
    return ordered


def render_api_users(users: List[dict]) -> str:
    return f"API_USERS='{json.dumps(users, separators=(',', ':'))}'"


def build_env(existing: Optional[List[str]], force: bool, changed: List[str]) -> List[str]:
    """Monta as linhas do .env: do zero (force/novo) ou acrescentando chaves ausentes."""
    if existing is None or force:
        lines = []
        for key, raw in example_assignments():
            filled = fill_placeholders(raw)
            if filled != raw:
                changed.append(key)
            lines.append(filled)
        return lines
    present = read_assignments(existing)
    lines = list(existing)
    for key, raw in example_assignments():
        if key not in present:
            filled = fill_placeholders(raw)
            lines.append(filled)
            changed.append(key)
    return lines


def enforce_safe_flags(lines: List[str], changed: List[str]) -> List[str]:
    """Grava os valores seguros em toda ocorrencia da chave e acrescenta as ausentes."""
    out: List[str] = []
    seen = set()
    for raw in lines:
        match = ASSIGNMENT.match(raw.rstrip("\r"))
        if match and match.group(1) in DEMO_SAFE_FLAGS:
            key = match.group(1)
            seen.add(key)
            rendered = f"{key}={DEMO_SAFE_FLAGS[key]}"
            if raw.rstrip("\r") != rendered:
                changed.append(key)
            out.append(rendered)
        else:
            out.append(raw)
    for key, value in DEMO_SAFE_FLAGS.items():
        if key not in seen:
            out.append(f"{key}={value}")
            changed.append(key)
    return out


def write_env(lines: List[str]) -> None:
    fd, tmp_name = tempfile.mkstemp(dir=ENV_PATH.parent, prefix=".env.", suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")
    os.replace(tmp_name, ENV_PATH)
    try:
        os.chmod(ENV_PATH, 0o600)
    except OSError:
        pass


def set_api_users(lines: List[str], users: List[dict]) -> List[str]:
    rendered = render_api_users(users)
    out = []
    replaced = False
    for raw in lines:
        if ASSIGNMENT.match(raw.rstrip("\r")) and raw.startswith("API_USERS="):
            if not replaced:
                out.append(rendered)
                replaced = True
            continue
        out.append(raw)
    if not replaced:
        out.append(rendered)
    return out


def run(force: bool, rotate: bool) -> int:
    changed: List[str] = []
    notes: List[str] = []
    keys_dir = resolve_keys_dir()

    existing = None
    if ENV_PATH.is_file() and not force:
        existing = ENV_PATH.read_text(encoding="utf-8").splitlines()

    lines = build_env(existing, force, changed)
    lines = enforce_safe_flags(lines, changed)
    assignments = read_assignments(lines)
    users = load_users(assignments)
    rotate_now = rotate or force or existing is None
    users = ensure_demo_analysts(users, keys_dir, rotate_now, changed, notes)
    lines = set_api_users(lines, users)
    if "API_USERS" not in assignments:
        changed.append("API_USERS")

    write_env(lines)
    print("Arquivo .env atualizado (valores ocultos).")
    print("Chaves alteradas: " + (", ".join(sorted(set(changed))) or "nenhuma"))
    for note in notes:
        print(note)
    return 0


def main(argv: List[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--force", action="store_true", help="regenera o .env inteiro")
    parser.add_argument(
        "--rotate-analysts", action="store_true", help="reemite as chaves dos analistas da demo"
    )
    args = parser.parse_args(argv)
    try:
        return run(force=args.force, rotate=args.rotate_analysts)
    except DemoEnvError as exc:
        print(f"ERRO: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
