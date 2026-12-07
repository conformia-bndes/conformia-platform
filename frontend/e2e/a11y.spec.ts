import { mkdirSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import AxeBuilder from '@axe-core/playwright';
import { expect, test } from './support/fixtures';
import { MODULE_LABELS, gotoModule, type ModuleId } from './support/ui';

const FRONTEND_DIR = path.resolve(fileURLToPath(new URL('.', import.meta.url)), '..');
const EVIDENCE_DIR = path.resolve(FRONTEND_DIR, '..', 'reports', 'demo-readiness', 'evidence');
const MODULE_IDS = Object.keys(MODULE_LABELS) as ModuleId[];
const BLOCKING_IMPACTS = ['critical', 'serious'];

test.describe('acessibilidade basica (axe)', () => {
  for (const moduleId of MODULE_IDS) {
    test(`modulo ${MODULE_LABELS[moduleId]} sem violacoes criticas ou serias`, async ({ page }, testInfo) => {
      test.skip(testInfo.project.name !== 'chromium', 'axe executa no projeto chromium');
      await gotoModule(page, moduleId);
      await expect(page.getByRole('tabpanel', { name: MODULE_LABELS[moduleId] })).toBeVisible();
      await page.waitForLoadState('networkidle');

      const results = await new AxeBuilder({ page })
        .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
        .analyze();

      const summary = results.violations.map((violation) => ({
        id: violation.id,
        impact: violation.impact ?? 'unknown',
        help: violation.help,
        nodes: violation.nodes.length,
        targets: violation.nodes.slice(0, 5).map((node) => node.target.join(' ')),
      }));
      const dir = path.join(EVIDENCE_DIR, 'a11y-before');
      mkdirSync(dir, { recursive: true });
      writeFileSync(path.join(dir, `${moduleId}.json`), `${JSON.stringify(summary, null, 2)}\n`, 'utf8');

      const blocking = summary.filter((item) => BLOCKING_IMPACTS.includes(item.impact));
      expect(blocking, 'violacoes critical/serious').toEqual([]);
    });
  }
});
