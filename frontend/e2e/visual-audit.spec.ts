import { mkdirSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { expect, test } from './support/fixtures';
import { MODULE_LABELS, gotoModule, type ModuleId } from './support/ui';

const FRONTEND_DIR = path.resolve(fileURLToPath(new URL('.', import.meta.url)), '..');
const EVIDENCE_DIR = path.resolve(FRONTEND_DIR, '..', 'reports', 'demo-readiness', 'evidence');
const WIDTHS = [390, 768, 1366, 1920] as const;
const MODULE_IDS = Object.keys(MODULE_LABELS) as ModuleId[];

interface PageMeasures {
  width: number;
  module: ModuleId;
  documentOverflowPx: number;
  elementsBeyondViewport: string[];
  clippedText: string[];
  iconOnlyButtonsWithoutName: number;
  animatedWithoutReducedMotion: number;
  loadingOrEmptyText: string[];
}

interface MeasureContext {
  readonly viewportWidth: number;
}

// Medicao real no navegador: nada aqui e estimado.
function collectMeasures(context: MeasureContext): Omit<PageMeasures, 'width' | 'module'> {
  const describe = (el: Element): string => {
    const label = el.id ? `#${el.id}` : el.tagName.toLowerCase();
    const cls = typeof el.className === 'string' ? el.className.split(/\s+/).slice(0, 3).join('.') : '';
    const text = (el.textContent ?? '').trim().slice(0, 50);
    return `${label}${cls ? `.${cls}` : ''} "${text}"`;
  };
  const all = Array.from(document.querySelectorAll('body *'));
  const root = document.documentElement;
  const beyond = all
    .filter((el) => {
      const rect = el.getBoundingClientRect();
      return rect.width > 0 && rect.right > context.viewportWidth + 1;
    })
    .slice(0, 15)
    .map(describe);
  const clipped = all
    .filter((el) => {
      const style = getComputedStyle(el);
      const clips = style.overflow === 'hidden' || style.textOverflow === 'ellipsis';
      return clips && el.clientWidth > 0 && el.scrollWidth > el.clientWidth + 1;
    })
    .slice(0, 15)
    .map(describe);
  const buttonsWithoutName = Array.from(document.querySelectorAll('button')).filter((button) => {
    if (button.offsetParent === null) return false;
    const name = button.getAttribute('aria-label') || button.textContent?.trim() || button.title;
    return !name;
  }).length;
  const animated = Array.from(document.querySelectorAll('[class*="animate-"]')).filter(
    (el) => !/motion-reduce:animate-none/.test(String(el.className)),
  ).length;
  const loading = Array.from(document.querySelectorAll('[role=status], p, div'))
    .map((el) => el.textContent?.trim() ?? '')
    .filter((text) => /^Carregando/.test(text) && text.length < 80)
    .slice(0, 5);
  return {
    documentOverflowPx: root.scrollWidth - root.clientWidth,
    elementsBeyondViewport: beyond,
    clippedText: clipped,
    iconOnlyButtonsWithoutName: buttonsWithoutName,
    animatedWithoutReducedMotion: animated,
    loadingOrEmptyText: loading,
  };
}

test.describe('auditoria visual inicial', () => {
  test('captura todos os modulos em 390, 768, 1366 e 1920 px', async ({ page }, testInfo) => {
    test.skip(testInfo.project.name !== 'chromium', 'auditoria executa uma vez, no projeto chromium');
    test.setTimeout(600_000);
    const measures: PageMeasures[] = [];

    for (const width of WIDTHS) {
      await page.setViewportSize({ width, height: 900 });
      for (const moduleId of MODULE_IDS) {
        await gotoModule(page, moduleId);
        await expect(page.getByRole('tabpanel', { name: MODULE_LABELS[moduleId] })).toBeVisible();
        await page.waitForLoadState('networkidle');
        const dir = path.join(EVIDENCE_DIR, 'ui-before', String(width));
        mkdirSync(dir, { recursive: true });
        await page.screenshot({ path: path.join(dir, `${moduleId}.png`), fullPage: true });
        const data = await page.evaluate(collectMeasures, { viewportWidth: width });
        measures.push({ width, module: moduleId, ...data });
      }
    }

    mkdirSync(path.join(EVIDENCE_DIR, 'ui-before'), { recursive: true });
    writeFileSync(
      path.join(EVIDENCE_DIR, 'ui-before', 'measures.json'),
      `${JSON.stringify(measures, null, 2)}\n`,
      'utf8',
    );
    expect(measures).toHaveLength(WIDTHS.length * MODULE_IDS.length);
  });
});
