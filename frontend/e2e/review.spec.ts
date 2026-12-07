import { requireSecretEnv } from './support/env';
import { expect, test } from './support/fixtures';
import { API_BASE, sampleBytes, uploadPdfByApi, waitForTerminalStatus } from './support/api';
import { applyApiKey, gotoModule, openReportFromList, splitApiKey } from './support/ui';

// CND federal sem LLM: RULE-BNDES-001 deterministica; demais regras NAO_APLICAVEL.
const SAMPLE_PDF = 'cnd_federal_realista_bndes.pdf';

interface ReviewState {
  state: string;
  pending_proposal_id: string | null;
}

test.describe('revisao humana maker-checker', () => {
  test('analista nao confirma a propria proposta; segundo analista confirma', async ({ browser, request, guard }) => {
    const maker = requireSecretEnv('E2E_MAKER_KEY');
    const checker = requireSecretEnv('E2E_CHECKER_KEY');
    expect(splitApiKey(maker).userId).not.toBe(splitApiKey(checker).userId);

    const fileName = `e2e-review-${Date.now()}.pdf`;
    const doc = await uploadPdfByApi(request, maker, fileName, sampleBytes(SAMPLE_PDF));
    expect(await waitForTerminalStatus(request, maker, doc.id)).toBe('COMPLETED');

    // Etapa 1: Maker abre o laudo e propoe a decisao.
    const makerPage = await browser.newPage();
    guard.track(makerPage);
    await gotoModule(makerPage, 'upload');
    await applyApiKey(makerPage, maker);
    await openReportFromList(makerPage, fileName);
    await makerPage.getByRole('button', { name: 'Aprovar Laudo' }).click();
    await makerPage.getByLabel(/Justificativa Técnica/).fill('Parecer E2E: documento conferido contra as regras aplicaveis.');
    await makerPage.getByRole('button', { name: 'Enviar Proposta (Maker)' }).click();
    await expect(makerPage.getByText('Proposta Pendente de Verificação (2º Analista - Checker)')).toBeVisible();
    await expect(makerPage.getByText('Aguardando 2º Analista').first()).toBeVisible();

    // Etapa 2: o proprio autor nao pode confirmar (bloqueio na interface e no servidor).
    await expect(makerPage.getByText(/Segregação de funções/)).toBeVisible();
    await expect(makerPage.getByRole('button', { name: 'Confirmar Proposta' })).toBeDisabled();

    const reviewUrl = `${API_BASE}/compliance/reviews/${doc.id}`;
    const stateResponse = await request.get(reviewUrl, { headers: { 'X-API-Key': maker } });
    expect(stateResponse.status()).toBe(200);
    const state = (await stateResponse.json()) as ReviewState;
    expect(state.state).toBe('PENDING_CHECK');
    expect(state.pending_proposal_id).toBeTruthy();
    const forbidden = await request.post(`${reviewUrl}/${state.pending_proposal_id}/confirm`, {
      headers: { 'X-API-Key': maker },
      data: { comment: 'Tentativa de confirmacao pelo proprio autor.' },
    });
    expect(forbidden.status()).toBe(403);

    // Etapa 3: o segundo analista confirma a proposta.
    const checkerContext = await browser.newContext();
    const checkerPage = await checkerContext.newPage();
    guard.track(checkerPage);
    await gotoModule(checkerPage, 'upload');
    await applyApiKey(checkerPage, checker);
    await openReportFromList(checkerPage, fileName);
    await expect(checkerPage.getByText('Proposta Pendente de Verificação (2º Analista - Checker)')).toBeVisible();
    await checkerPage.getByLabel(/Parecer do Revisor/).fill('Parecer E2E do segundo analista.');
    await checkerPage.getByRole('button', { name: 'Confirmar Proposta' }).click();
    await expect(checkerPage.getByText('Revisão Concluída').first()).toBeVisible();
    await expect(checkerPage.getByText('Confirmada').first()).toBeVisible();
    await checkerContext.close();
    await makerPage.close();
  });
});
