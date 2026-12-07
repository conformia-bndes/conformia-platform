import { existsSync, readFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const FRONTEND_DIR = path.resolve(fileURLToPath(new URL('.', import.meta.url)), '..', '..');
const REPO_ROOT = path.resolve(FRONTEND_DIR, '..');

function isInsideRepo(absolutePath: string): boolean {
  const relative = path.relative(REPO_ROOT, absolutePath);
  return relative !== '' && !relative.startsWith('..') && !path.isAbsolute(relative);
}

/**
 * Carrega apenas variaveis E2E_* de um arquivo indicado por E2E_ENV_FILE.
 * O arquivo deve ficar fora do repositorio; valores ja definidos no ambiente prevalecem.
 * Nunca imprime valores.
 */
export function loadE2eEnvFile(): void {
  const declared = process.env.E2E_ENV_FILE;
  if (!declared) return;
  const absolute = path.resolve(declared);
  if (isInsideRepo(absolute)) {
    throw new Error('E2E_ENV_FILE nao pode estar dentro do repositorio: mova o arquivo para fora.');
  }
  if (!existsSync(absolute)) {
    throw new Error(`E2E_ENV_FILE aponta para arquivo inexistente (${path.basename(absolute)}).`);
  }
  for (const line of readFileSync(absolute, 'utf8').split(/\r?\n/)) {
    const match = /^\s*(E2E_[A-Z0-9_]+)\s*=\s*(.*?)\s*$/.exec(line);
    if (match && process.env[match[1]] === undefined) {
      process.env[match[1]] = match[2];
    }
  }
}

/** Le um segredo de E2E; falha explicitamente se ausente (nunca pula o teste). */
export function requireSecretEnv(name: string): string {
  const value = process.env[name];
  if (!value) {
    throw new Error(
      `Variavel ${name} ausente. Defina-a no ambiente ou aponte E2E_ENV_FILE para um arquivo fora do repositorio.`,
    );
  }
  return value;
}
