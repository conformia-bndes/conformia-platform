import { test as base, expect, type Page } from '@playwright/test';
import { BrowserGuard } from './guards';

export interface GuardedFixtures {
  guard: BrowserGuard;
  page: Page;
}

// O nome "use" do fixture do Playwright e confundido pelo plugin react-hooks; usa-se runFixture.
export const test = base.extend<GuardedFixtures>({
  // Playwright exige desestruturacao de objeto no primeiro argumento de fixtures.
  // eslint-disable-next-line no-empty-pattern
  guard: async ({}, runFixture) => {
    const guard = new BrowserGuard();
    await runFixture(guard);
    guard.assertClean();
  },
  page: async ({ page, guard }, runFixture) => {
    guard.track(page);
    await runFixture(page);
  },
});

export { expect };
