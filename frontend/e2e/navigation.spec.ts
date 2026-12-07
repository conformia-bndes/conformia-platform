import { expect, test } from './support/fixtures';
import { MODULE_LABELS, clickModuleTab, gotoModule, type ModuleId } from './support/ui';

const MODULE_IDS = Object.keys(MODULE_LABELS) as ModuleId[];

test.describe('navegacao entre modulos', () => {
  test('cada um dos 6 modulos abre pelo menu, pela URL e sem erros visiveis', async ({ page }) => {
    await gotoModule(page, 'upload');
    for (const moduleId of MODULE_IDS) {
      await clickModuleTab(page, moduleId);
      await expect(page).toHaveURL(new RegExp(`#${moduleId}$`));
      await expect(page).toHaveTitle(new RegExp(MODULE_LABELS[moduleId]));
      const panel = page.getByRole('tabpanel', { name: MODULE_LABELS[moduleId] });
      await expect(panel).toBeVisible();
      await expect(panel.getByRole('alert')).toHaveCount(0);
    }
  });

  test('todo botao visivel em cada modulo tem nome acessivel', async ({ page }) => {
    const unnamed: string[] = [];
    for (const moduleId of MODULE_IDS) {
      await gotoModule(page, moduleId);
      await expect(page.getByRole('tabpanel', { name: MODULE_LABELS[moduleId] })).toBeVisible();
      const buttons = page.getByRole('main').getByRole('button');
      const count = await buttons.count();
      for (let index = 0; index < count; index += 1) {
        const button = buttons.nth(index);
        if (!(await button.isVisible())) continue;
        const name = (await button.getAttribute('aria-label')) ?? (await button.innerText()).trim();
        if (name.length === 0) unnamed.push(`${moduleId}#${index}`);
      }
    }
    expect(unnamed, 'botoes sem nome acessivel').toEqual([]);
  });

  test('historico do navegador restaura o modulo anterior', async ({ page }) => {
    await gotoModule(page, 'upload');
    await clickModuleTab(page, 'checklist');
    await clickModuleTab(page, 'audit');
    await page.goBack();
    await expect(page.getByRole('tab', { name: MODULE_LABELS.checklist })).toHaveAttribute('aria-selected', 'true');
    await page.goBack();
    await expect(page.getByRole('tab', { name: MODULE_LABELS.upload })).toHaveAttribute('aria-selected', 'true');
  });
});
