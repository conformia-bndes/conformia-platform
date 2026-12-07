import { requireSecretEnv } from './support/env';
import type { APIRequestContext } from '@playwright/test';
import { expect, test, type Page } from './support/fixtures';
import { API_BASE, sampleBytes } from './support/api';
import { applyApiKey, gotoModule, openReportFromList } from './support/ui';

// CND federal sem LLM: RULE-BNDES-001 deterministica; demais regras NAO_APLICAVEL.
const SAMPLE_PDF = 'cnd_federal_realista_bndes.pdf';
const RUN_TIMEOUT_MS = 180_000;
// Subsequencia obrigatoria da execucao de um documento sem IA (outras etapas podem ocorrer entre elas).
const EXPECTED_STAGE_ORDER = [
  'INGEST',
  'STORE',
  'QUEUE',
  'EXTRACT',
  'CLASSIFY',
  'RULES_DETERMINISTIC',
  'VALIDATE',
  'PERSIST',
] as const;
const REPORT_STATUS_LABELS: Record<string, string> = {
  COMPLIANT: 'Conforme',
  NON_COMPLIANT: 'Não Conforme',
  MANUAL_REVIEW_REQUIRED: 'Revisão Manual',
  NOT_APPLICABLE: 'Não Aplicável',
};

function uniqueName(prefix: string): string {
  return `${prefix}-${Date.now()}.pdf`;
}

function executionPanel(page: Page) {
  return page.getByRole('region', { name: 'Execução do pipeline' });
}

function timelineItems(page: Page) {
  return page.locator('ol[aria-label="Linha do tempo da execução"] > li[data-stage]');
}

async function stagesShown(page: Page): Promise<string[]> {
  return timelineItems(page).evaluateAll((items) =>
    items.map((item) => item.getAttribute('data-stage') ?? ''),
  );
}

/** Verdadeiro quando `expected` aparece em `actual` na mesma ordem relativa. */
function isOrderedSubsequence(actual: readonly string[], expected: readonly string[]): boolean {
  let position = 0;
  for (const stage of actual) {
    if (stage === expected[position]) position += 1;
    if (position === expected.length) return true;
  }
  return position === expected.length;
}

async function uploadCnd(page: Page, fileName: string): Promise<void> {
  await page.locator('input[type=file][accept=".pdf"]').setInputFiles({
    name: fileName,
    mimeType: 'application/pdf',
    buffer: sampleBytes(SAMPLE_PDF),
  });
}

test.describe('harness: execução do pipeline', () => {
  test.beforeEach(async ({ page }) => {
    await gotoModule(page, 'upload');
    await applyApiKey(page, requireSecretEnv('E2E_MAKER_KEY'));
  });

  test('timeline mostra as etapas em ordem e termina no mesmo estado do laudo', async ({ page, request }) => {
    const maker = requireSecretEnv('E2E_MAKER_KEY');
    const fileName = uniqueName('e2e-harness');
    await uploadCnd(page, fileName);

    const panel = executionPanel(page);
    await expect(panel).toBeVisible();
    await expect(timelineItems(page).first()).toBeVisible({ timeout: RUN_TIMEOUT_MS });
    // Falha se a execucao ficar presa em RUNNING ou terminar fora de COMPLETED.
    await expect(panel.getByText('Execução concluída.')).toBeVisible({ timeout: RUN_TIMEOUT_MS });

    const stages = await stagesShown(page);
    expect(stages.length).toBeGreaterThan(0);
    expect(isOrderedSubsequence(stages, EXPECTED_STAGE_ORDER), `etapas exibidas: ${stages.join(' > ')}`).toBe(true);

    // O estado final do pipeline coincide com o estado do laudo gerado pela API.
    await expect(page.locator('li[data-stage="PERSIST"][data-status="SUCCEEDED"]')).toBeVisible();
    const listRow = page.locator('div.p-5', { has: page.getByText(fileName, { exact: true }) }).first();
    await expect(listRow).toContainText('Concluído', { timeout: RUN_TIMEOUT_MS });

    // O laudo e gerado pela interface; depois da abertura a API ja o devolve.
    await openReportFromList(page, fileName);
    const documentId = await documentIdFor(request, maker, fileName);
    const reportResponse = await request.get(`${API_BASE}/compliance/results/${documentId}`, {
      headers: { 'X-API-Key': maker },
    });
    expect(reportResponse.ok()).toBe(true);
    const report = (await reportResponse.json()) as { overall_status: string };
    const expectedLabel = REPORT_STATUS_LABELS[report.overall_status];
    expect(expectedLabel, `status de laudo desconhecido: ${report.overall_status}`).toBeDefined();
    await expect(page.locator('h3', { hasText: 'Laudo de Conformidade' })).toBeVisible();
    await expect(page.getByText(expectedLabel, { exact: true }).first()).toBeVisible();
  });

  test('recarregar durante o processamento restaura a timeline a partir da última execução', async ({ page }) => {
    const fileName = uniqueName('e2e-harness-reload');
    await uploadCnd(page, fileName);

    await expect(timelineItems(page).first()).toBeVisible({ timeout: RUN_TIMEOUT_MS });
    const before = await stagesShown(page);

    await page.reload();
    await expect(page).toHaveURL(/#upload$/);
    // A chave fica somente em memoria: apos a recarga o analista se identifica de novo.
    await applyApiKey(page, requireSecretEnv('E2E_MAKER_KEY'));
    await page.getByRole('button', { name: `Acompanhar execução de ${fileName}` }).click();

    const panel = executionPanel(page);
    await expect(panel).toBeVisible();
    await expect(timelineItems(page).first()).toBeVisible({ timeout: RUN_TIMEOUT_MS });
    const restored = await stagesShown(page);
    expect(restored.length).toBeGreaterThanOrEqual(before.length);
    expect(restored.slice(0, before.length)).toEqual(before);

    await expect(panel.getByText('Execução concluída.')).toBeVisible({ timeout: RUN_TIMEOUT_MS });
    expect(isOrderedSubsequence(await stagesShown(page), EXPECTED_STAGE_ORDER)).toBe(true);
  });
});

async function documentIdFor(
  request: APIRequestContext,
  apiKey: string,
  fileName: string,
): Promise<string> {
  const response = await request.get(`${API_BASE}/documents`, {
    headers: { 'X-API-Key': apiKey },
    params: { search: fileName, limit: 1, skip: 0, filter_by: 'ALL', order: 'newest' },
  });
  if (!response.ok()) throw new Error(`Listagem de documentos falhou com HTTP ${response.status()}`);
  const body = (await response.json()) as { items: Array<{ id: string; original_filename: string }> };
  const match = body.items.find((item) => item.original_filename === fileName);
  if (!match) throw new Error('Documento enviado nao encontrado na listagem.');
  return match.id;
}
