import { requireSecretEnv } from '../support/env';
import { expect, test } from '../support/fixtures';
import { sampleBytes, uploadPdfByApi, waitForTerminalStatus, API_BASE } from '../support/api';
import { applyApiKey, gotoModule, openReportFromList } from '../support/ui';

// @ai: depende do provedor LLM configurado no backend. Nao roda por padrao (projeto "ai").
test.describe('avaliacao semantica via LLM @ai', () => {
  test('regra semantica RULE-BNDES-005 e avaliada pelo provedor, sem indisponibilidade', async ({ page, request }) => {
    const maker = requireSecretEnv('E2E_MAKER_KEY');
    const fileName = `e2e-ai-${Date.now()}.pdf`;
    const doc = await uploadPdfByApi(request, maker, fileName, sampleBytes('licenca_ambiental_revisao_manual.pdf'));
    expect(await waitForTerminalStatus(request, maker, doc.id)).toBe('COMPLETED');

    await gotoModule(page, 'upload');
    await applyApiKey(page, maker);
    await openReportFromList(page, fileName);

    await expect(page.getByText('LLM_UNAVAILABLE')).toBeHidden();
    await expect(page.getByText(/Avaliacao semantica nao executada/)).toBeHidden();

    const result = await request.get(`${API_BASE}/compliance/results/${doc.id}`, { headers: { 'X-API-Key': maker } });
    expect(result.status()).toBe(200);
    const body = JSON.stringify(await result.json());
    expect(body).not.toContain('LLM_UNAVAILABLE');
  });
});
