import { requireSecretEnv } from './support/env';
import { expect, test } from './support/fixtures';
import { applyApiKey, clickModuleTab, gotoModule, splitApiKey } from './support/ui';
import { sampleBytes } from './support/api';

// CND federal sem LLM: RULE-BNDES-001 deterministica; demais regras NAO_APLICAVEL.
const SAMPLE_PDF = 'cnd_federal_realista_bndes.pdf';

test.describe('autenticacao por chave pessoal', () => {
  test('chave invalida gera erro sem vazar detalhes; chave valida libera o envio', async ({ page, guard }) => {
    const maker = requireSecretEnv('E2E_MAKER_KEY');
    const { userId, secret } = splitApiKey(maker);
    const wrongKey = `${userId}:chave-invalida-e2e-000`;
    // O backend recusa a chave com 401 nas consultas e no envio: falhas esperadas deste teste.
    guard.allow({ status: 401, method: 'GET', urlPattern: /\/api\/v1\/documents/ });
    guard.allow({ status: 401, method: 'POST', urlPattern: /\/api\/v1\/documents\/upload$/ });

    await gotoModule(page, 'upload');
    await applyApiKey(page, wrongKey);
    const uploadResponse = page.waitForResponse(
      (response) => response.request().method() === 'POST' && response.url().endsWith('/api/v1/documents/upload'),
    );
    await page.locator('input[type=file][accept=".pdf"]').setInputFiles({
      name: 'auth-invalida.pdf',
      mimeType: 'application/pdf',
      buffer: sampleBytes(SAMPLE_PDF),
    });
    expect((await uploadResponse).status()).toBe(401);

    const alert = page.getByRole('alert').last();
    await expect(alert).toBeVisible();
    const alertText = (await alert.innerText()).trim();
    expect(alertText.length).toBeGreaterThan(0);
    expect(alertText).not.toContain(wrongKey);
    expect(alertText).not.toMatch(/Traceback|sqlalchemy|stack|Exception|Errno/i);

    // Regressao do achado de UX: com o aviso de erro visivel, o botao do cabecalho continua
    // recebendo o clique em 1366 px (o aviso fica no canto inferior direito). O trial falha se
    // outro elemento interceptar o ponteiro sobre o botao.
    const headerKeyButton = page.getByRole('button', { name: /Informar Chave|Chave de sess.o ativa|Analista:/ }).first();
    await headerKeyButton.click({ trial: true });

    // O aviso continua fechavel pelo proprio controle da interface.
    const closeToast = page.getByRole('button', { name: 'Fechar aviso' });
    await closeToast.click();
    await expect(closeToast).toBeHidden();

    // Formato invalido e bloqueado na propria interface, sem chamada de rede.
    await page.getByRole('button', { name: /Informar Chave|Chave de sess.o ativa|Analista:/ }).first().click();
    const dialog = page.getByRole('dialog', { name: /Identificação do Analista/ });
    await dialog.getByLabel('Chave Pessoal').fill('sem-separador');
    await dialog.getByRole('button', { name: 'Aplicar na Sessão' }).click();
    await expect(dialog.getByRole('alert')).toContainText('Formato inválido');
    await dialog.getByRole('button', { name: 'Cancelar' }).click();
    await expect(dialog).toBeHidden();

    await applyApiKey(page, maker);
    await expect(page.getByRole('heading', { name: 'Autenticação necessária para envio de documentos' })).toBeHidden();
    await expect(page.getByText('Selecionar Arquivo PDF')).toBeVisible();

    // A chave fica apenas em memoria: nao pode aparecer no DOM nem na URL.
    const html = await page.content();
    expect(html).not.toContain(secret);
    expect(page.url()).not.toContain(secret);
  });

  test('dialogo de identificacao prende o foco, fecha com Esc e devolve o foco ao gatilho', async ({ page }) => {
    await page.goto('/#upload');
    const trigger = page.getByRole('button', { name: /Informar Chave|Chave de sess.o ativa|Analista:/ }).first();
    await trigger.click();
    const dialog = page.getByRole('dialog', { name: /Identificação do Analista/ });
    await expect(dialog).toBeVisible();
    await expect(dialog.getByLabel('Chave Pessoal')).toBeFocused();

    // Tab repetido nunca deixa o foco sair do dialogo enquanto ele estiver aberto.
    for (let step = 0; step < 8; step += 1) {
      await page.keyboard.press('Tab');
      const insideDialog = await page.evaluate(() => Boolean(document.activeElement?.closest('[role="dialog"]')));
      expect(insideDialog).toBe(true);
    }

    await page.keyboard.press('Escape');
    await expect(dialog).toBeHidden();
    await expect(trigger).toBeFocused();
  });

  test('chave pessoal de analista e aceita e a sessao mostra o usuario identificado', async ({ page }) => {
    const maker = requireSecretEnv('E2E_MAKER_KEY');
    const { userId } = splitApiKey(maker);

    await gotoModule(page, 'upload');
    await applyApiKey(page, maker);
    await clickModuleTab(page, 'audit');
    await clickModuleTab(page, 'upload');
    await expect(page.getByRole('heading', { name: 'Autenticação necessária para envio de documentos' })).toBeHidden();
    await expect(page.getByText(userId, { exact: false }).first()).toBeVisible();
  });
});
