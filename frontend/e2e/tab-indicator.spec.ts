import type { Page } from '@playwright/test';
import { expect, test } from './support/fixtures';
import { gotoModule } from './support/ui';

const ACTIVE_TAB = '[role="tab"][aria-selected="true"]';
const ACTIVE_INDICATOR = `${ACTIVE_TAB} .tab-indicator`;
const FULLY_SCALED = 'matrix(1, 0, 0, 1, 0, 0)';

interface IndicatorStyle {
  animationName: string;
  transform: string;
  position: string;
  tabBorderBottomColor: string;
}

async function readIndicator(page: Page): Promise<IndicatorStyle> {
  return page.locator(ACTIVE_INDICATOR).evaluate((indicator) => {
    const tab = indicator.closest('[role="tab"]');
    const style = getComputedStyle(indicator);
    return {
      animationName: style.animationName,
      transform: style.transform,
      position: style.position,
      tabBorderBottomColor: tab ? getComputedStyle(tab).borderBottomColor : '',
    };
  });
}

test.describe('indicador da aba ativa com movimento reduzido', () => {
  test.use({ reducedMotion: 'reduce' });

  test('a barra aparece estatica, em escala total e sem animacao', async ({ page }) => {
    await gotoModule(page, 'checklist');
    const style = await readIndicator(page);
    expect(style.animationName).toBe('none');
    expect(style.transform).toBe(FULLY_SCALED);
    expect(style.position).toBe('absolute');
    expect(style.tabBorderBottomColor).toBe('rgba(0, 0, 0, 0)');
  });
});

test.describe('indicador da aba ativa com movimento permitido', () => {
  test.use({ reducedMotion: 'no-preference' });

  test('a barra cresce por transform com a animacao tab-underline', async ({ page }) => {
    await gotoModule(page, 'checklist');
    const style = await readIndicator(page);
    expect(style.animationName).toBe('tab-underline');
    expect(style.position).toBe('absolute');
    await expect.poll(async () => (await readIndicator(page)).transform).toBe(FULLY_SCALED);
  });
});
