import { requireSecretEnv } from './support/env';
import { expect, test } from './support/fixtures';
import { sampleBytes, uploadPdfByApi } from './support/api';
import { applyApiKey, clickModuleTab, gotoModule } from './support/ui';

test.describe('trilha de auditoria', () => {
  test('lista eventos registrados apos uma operacao real', async ({ page, request }) => {
    const maker = requireSecretEnv('E2E_MAKER_KEY');
    const fileName = `e2e-audit-${Date.now()}.pdf`;
    await uploadPdfByApi(request, maker, fileName, sampleBytes('cnd_federal_realista_bndes.pdf'));

    // A trilha exige identificacao do analista (rota protegida por require_audit_access).
    await gotoModule(page, 'audit');
    await applyApiKey(page, requireSecretEnv('E2E_MAKER_KEY'));
    await clickModuleTab(page, 'audit');
    await expect(page.getByText('Carregando trilha de auditoria...')).toBeHidden({ timeout: 15_000 });
    const panel = page.getByRole('tabpanel', { name: 'Trilha de Auditoria' });
    await expect(panel.getByText('Documento Enviado').first()).toBeVisible();

    await panel.getByRole('button', { name: 'Atualizar Logs' }).click();
    await expect(panel.getByText('Documento Enviado').first()).toBeVisible();
    await expect(panel.getByRole('alert')).toHaveCount(0);
  });

  test('registro de auditoria exige identificacao do analista na interface', async ({ page }) => {
    await gotoModule(page, 'audit');
    await applyApiKey(page, requireSecretEnv('E2E_MAKER_KEY'));
    await clickModuleTab(page, 'audit');
    await expect(page.getByText('Carregando trilha de auditoria...')).toBeHidden({ timeout: 15_000 });
    await expect(page.getByRole('tabpanel', { name: 'Trilha de Auditoria' }).getByRole('alert')).toHaveCount(0);
  });
});
