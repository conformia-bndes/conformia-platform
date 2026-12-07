import { expect, type Locator, type Page } from '@playwright/test';

export const MODULE_LABELS = {
  upload: 'Ingestão Documental',
  checklist: 'Checklist de Regras',
  alerts: 'Alertas e carteira',
  government: 'Fontes oficiais',
  analytics: 'Indicadores',
  audit: 'Trilha de Auditoria',
} as const;

export type ModuleId = keyof typeof MODULE_LABELS;

/** Separa "user_id:segredo" sem nunca expor o segredo em mensagens. */
export function splitApiKey(apiKey: string): { userId: string; secret: string } {
  const index = apiKey.indexOf(':');
  if (index <= 0 || index === apiKey.length - 1) {
    throw new Error('Chave de E2E fora do formato user_id:segredo.');
  }
  return { userId: apiKey.slice(0, index), secret: apiKey.slice(index + 1) };
}

export async function gotoModule(page: Page, module: ModuleId): Promise<void> {
  await page.goto(`/#${module}`);
  await expect(page.getByRole('tab', { name: MODULE_LABELS[module] })).toHaveAttribute('aria-selected', 'true');
}

export async function clickModuleTab(page: Page, module: ModuleId): Promise<void> {
  await page.getByRole('tab', { name: MODULE_LABELS[module] }).click();
  await expect(page.getByRole('tab', { name: MODULE_LABELS[module] })).toHaveAttribute('aria-selected', 'true');
}

/** Aplica a chave pessoal na sessao pelo dialogo oficial da interface. */
export async function applyApiKey(page: Page, apiKey: string): Promise<void> {
  // Com chave ativa o cabecalho mostra "Analista: <id>" em vez de "Informar Chave".
  await page.getByRole('button', { name: /Informar Chave|Chave de sess.o ativa|Analista:/ }).first().click();
  const dialog = page.getByRole('dialog', { name: /Identificação do Analista/ });
  await expect(dialog).toBeVisible();
  await dialog.getByLabel('Chave Pessoal').fill(apiKey);
  await dialog.getByRole('button', { name: 'Aplicar na Sessão' }).click();
  await expect(dialog).toBeHidden();
}

export function documentRow(page: Page, fileName: string): Locator {
  return page.locator('div.p-5').filter({ has: page.getByText(fileName, { exact: true }) }).first();
}

/** Filtra a lista pelo nome do arquivo e abre o laudo do primeiro resultado. */
export async function openReportFromList(page: Page, fileName: string): Promise<void> {
  await page.getByRole('searchbox', { name: 'Buscar documentos por nome do arquivo' }).fill(fileName);
  await expect(page.getByText(fileName, { exact: true }).first()).toBeVisible();
  await page.getByRole('button', { name: 'Verificar Conformidade' }).first().click();
  await expect(page.getByRole('heading', { name: `Laudo de Conformidade: ${fileName}` })).toBeVisible();
}
