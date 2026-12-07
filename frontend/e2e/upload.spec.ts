import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { requireSecretEnv } from './support/env';
import { expect, test } from './support/fixtures';
import { sampleBytes } from './support/api';
import { applyApiKey, gotoModule } from './support/ui';

// CND federal sem LLM: RULE-BNDES-001 deterministica; demais regras NAO_APLICAVEL.
const SAMPLE_PDF = 'cnd_federal_realista_bndes.pdf';
const PROCESSING_TIMEOUT_MS = 180_000;

function uniqueName(prefix: string): string {
  return `${prefix}-${Date.now()}.pdf`;
}

function documentRowFor(page: import('@playwright/test').Page, fileName: string) {
  return page.locator('div.p-5', { has: page.getByText(fileName, { exact: true }) }).first();
}

test.describe('ingestao documental', () => {
  test.beforeEach(async ({ page }) => {
    await gotoModule(page, 'upload');
    await applyApiKey(page, requireSecretEnv('E2E_MAKER_KEY'));
  });

  test('PDF valido e recebido e o status acompanha ate estado terminal', async ({ page }) => {
    const fileName = uniqueName('e2e-upload');
    await page.locator('input[type=file][accept=".pdf"]').setInputFiles({
      name: fileName,
      mimeType: 'application/pdf',
      buffer: sampleBytes(SAMPLE_PDF),
    });

    await expect(page.getByRole('status').filter({ hasText: /Documento recebido/ }).or(
      page.getByRole('alert').filter({ hasText: /Documento recebido/ }),
    ).first()).toBeVisible();

    const row = documentRowFor(page, fileName);
    await expect(row).toBeVisible();
    await expect(row).toContainText(/Processando OCR\/IDP|Na Fila|Concluído|Falhou|Falha na Extração/);
    await expect(row).toContainText(/Concluído|Falhou|Falha na Extração/, { timeout: PROCESSING_TIMEOUT_MS });
    await expect(row).toContainText('Concluído');
    await expect(row.getByRole('button', { name: 'Verificar Conformidade' })).toBeEnabled();
  });

  test('tipo de arquivo invalido e arquivo vazio mostram erro claro sem envio', async ({ page }) => {
    const input = page.locator('input[type=file][accept=".pdf"]');

    await input.setInputFiles({ name: 'planilha.txt', mimeType: 'text/plain', buffer: Buffer.from('a;b;c') });
    await expect(page.getByRole('alert').filter({ hasText: 'Selecione um arquivo no formato PDF.' })).toBeVisible();

    await input.setInputFiles({ name: 'vazio.pdf', mimeType: 'application/pdf', buffer: Buffer.alloc(0) });
    await expect(page.getByRole('alert').filter({ hasText: 'O arquivo PDF selecionado está vazio.' })).toBeVisible();
  });

  test('PDF com assinatura invalida e rejeitado pela API com mensagem clara', async ({ page, guard }) => {
    guard.allow({ status: 415, method: 'POST', urlPattern: /\/api\/v1\/documents\/upload$/ });

    await page.locator('input[type=file][accept=".pdf"]').setInputFiles({
      name: 'falso.pdf',
      mimeType: 'application/pdf',
      buffer: Buffer.from('conteudo que nao e pdf'),
    });
    await expect(
      page.getByRole('alert').filter({ hasText: 'Arquivo fornecido nao e um PDF valido.' }),
    ).toBeVisible();
  });

  test('arquivo acima de 50 MB e recusado antes do envio', async ({ page }) => {
    // Playwright limita buffers inline a 50 MB: o arquivo e gravado em diretorio temporario.
    const dir = mkdtempSync(path.join(tmpdir(), 'conformia-e2e-'));
    const largeFile = path.join(dir, 'grande.pdf');
    writeFileSync(largeFile, Buffer.alloc(50 * 1024 * 1024 + 1));
    try {
      await page.locator('input[type=file][accept=".pdf"]').setInputFiles(largeFile);
      await expect(page.getByRole('alert').filter({ hasText: 'excede o limite máximo de 50 MB' })).toBeVisible();
    } finally {
      rmSync(dir, { recursive: true, force: true });
    }
  });

  test('recarregar durante o processamento restaura a lista e conclui o status', async ({ page }) => {
    const fileName = uniqueName('e2e-reload');
    await page.locator('input[type=file][accept=".pdf"]').setInputFiles({
      name: fileName,
      mimeType: 'application/pdf',
      buffer: sampleBytes(SAMPLE_PDF),
    });
    const row = documentRowFor(page, fileName);
    await expect(row).toBeVisible();
    // O PDF de amostra pode concluir antes desta asercao: o teste prova a restauracao pos-recarga,
    // nao a janela de processamento, que nao e garantida em tempo de execucao.
    await expect(row).toContainText(/Processando OCR\/IDP|Na Fila|Concluído|Falhou|Falha na Extração/);

    await page.reload();
    await expect(page).toHaveURL(/#upload$/);
    // A chave e mantida apenas em memoria: apos recarga a lista exige nova identificacao do analista.
    await expect(page.getByText('Informe sua chave pessoal para acessar este módulo.')).toBeVisible();
    await applyApiKey(page, requireSecretEnv('E2E_MAKER_KEY'));
    const restored = documentRowFor(page, fileName);
    await expect(restored).toBeVisible();
    await expect(restored).toContainText(/Concluído|Falhou|Falha na Extração/, { timeout: PROCESSING_TIMEOUT_MS });
    await expect(restored).toContainText('Concluído');
  });
});
