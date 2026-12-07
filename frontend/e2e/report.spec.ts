import { requireSecretEnv } from './support/env';
import { expect, test } from './support/fixtures';
import { sampleBytes, uploadPdfByApi, waitForTerminalStatus } from './support/api';
import { applyApiKey, gotoModule, openReportFromList } from './support/ui';

// CND federal sem LLM: RULE-BNDES-001 deterministica; demais regras NAO_APLICAVEL.
const SAMPLE_PDF = 'cnd_federal_realista_bndes.pdf';
const EXPECTED_RULE_IDS = ['RULE-BNDES-001', 'RULE-BNDES-002', 'RULE-BNDES-003', 'RULE-BNDES-004', 'RULE-BNDES-005', 'RULE-BNDES-006'];

test.describe('laudo de conformidade', () => {
  test('laudo exibe status, regras e justificativas de um documento processado', async ({ page, request }) => {
    const maker = requireSecretEnv('E2E_MAKER_KEY');
    const fileName = `e2e-laudo-${Date.now()}.pdf`;
    const doc = await uploadPdfByApi(request, maker, fileName, sampleBytes(SAMPLE_PDF));
    expect(await waitForTerminalStatus(request, maker, doc.id)).toBe('COMPLETED');

    await gotoModule(page, 'upload');
    await applyApiKey(page, maker);
    await openReportFromList(page, fileName);

    await expect(page.getByText('Score de Conformidade')).toBeVisible();
    await expect(page.getByText('Regras Conformes / Aplicáveis')).toBeVisible();
    await expect(page.getByText('Tipologia Identificada')).toBeVisible();
    // O status geral vem do motor de regras: deve ser um dos estados conhecidos da interface.
    await expect(
      page.getByText(/^(Conforme|Não Conforme|Revisão Manual|Não Aplicável)$/).first(),
    ).toBeVisible();

    await expect(page.getByRole('button', { name: /Detalhamento dos Critérios BNDES \(6\)/ })).toBeVisible();
    for (const ruleId of EXPECTED_RULE_IDS) {
      await expect(page.getByText(ruleId, { exact: false }).first()).toBeVisible();
    }
    // Cada regra traz justificativa calculada pelo sistema (criterio atendido/nao atendido ou motivo do encaminhamento).
    // O texto livre do modelo nao e exibido.
    const justifications = page.locator('#report-checks-list').getByText(
      /Regra aplicavel a tipologia|Todos os criterios deterministicos|Critério atendido|Critério não atendido|Avaliação semântica não executada|Proposta não atendeu aos critérios/,
    );
    await expect(justifications).toHaveCount(6);
    await expect(page.getByRole('button', { name: /Evidências e Campos Extraídos por Página/ })).toBeVisible();
  });

  test('visualizador abre o PDF original na pagina do documento', async ({ page, request }) => {
    const maker = requireSecretEnv('E2E_MAKER_KEY');
    const fileName = `e2e-pdf-${Date.now()}.pdf`;
    const doc = await uploadPdfByApi(request, maker, fileName, sampleBytes(SAMPLE_PDF));
    expect(await waitForTerminalStatus(request, maker, doc.id)).toBe('COMPLETED');

    await gotoModule(page, 'upload');
    await applyApiKey(page, maker);
    await openReportFromList(page, fileName);

    await page.getByRole('button', { name: 'Visualizar PDF' }).click();
    const region = page.getByRole('region', { name: /Página \d+ do PDF original/ });
    await expect(region).toBeVisible();
    const canvas = region.locator('canvas');
    await expect(canvas).toBeVisible();
    await expect.poll(async () => canvas.evaluate((node) => (node as HTMLCanvasElement).width)).toBeGreaterThan(0);

    await page.getByRole('button', { name: 'Fechar visualizador de PDF' }).click();
    await expect(region).toBeHidden();
  });
});
