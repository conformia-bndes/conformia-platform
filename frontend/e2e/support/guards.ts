import type { Page, Request, Response } from '@playwright/test';

export interface ExpectedHttpError {
  status: number;
  method: string;
  urlPattern: RegExp;
}

/**
 * Coleta erros de navegador (pageerror, console.error), respostas 4xx/5xx e falhas de rede.
 * Qualquer item fora da allowlist explicita do teste faz o teste falhar.
 */
export class BrowserGuard {
  private readonly problems: string[] = [];
  private readonly allowances: ExpectedHttpError[] = [];

  track(page: Page): void {
    page.on('pageerror', (error) => {
      this.problems.push(`erro nao tratado na pagina: ${error.message}`);
    });
    page.on('console', (message) => {
      if (message.type() !== 'error') return;
      // Erros "Failed to load resource" sao cobertos por page.on('response') com status verificado.
      if (message.text().startsWith('Failed to load resource')) return;
      this.problems.push(`console.error: ${message.text()}`);
    });
    page.on('response', (response: Response) => {
      const status = response.status();
      if (status < 400) return;
      const request = response.request();
      if (this.isAllowed(status, request)) return;
      this.problems.push(`HTTP ${status} em ${request.method()} ${safePath(response.url())}`);
    });
    page.on('requestfailed', (request: Request) => {
      const reason = request.failure()?.errorText ?? 'desconhecido';
      if (reason.includes('ERR_ABORTED')) return; // navegacao/recarga cancelou a requisicao
      this.problems.push(`falha de rede em ${request.method()} ${safePath(request.url())}: ${reason}`);
    });
  }

  allow(allowance: ExpectedHttpError): void {
    this.allowances.push(allowance);
  }

  assertClean(): void {
    if (this.problems.length > 0) {
      throw new Error(`Erros inesperados no navegador/rede:\n- ${this.problems.join('\n- ')}`);
    }
  }

  private isAllowed(status: number, request: Request): boolean {
    return this.allowances.some(
      (a) => a.status === status && a.method === request.method() && a.urlPattern.test(request.url()),
    );
  }
}

function safePath(url: string): string {
  try {
    const parsed = new URL(url);
    return `${parsed.host}${parsed.pathname}`;
  } catch {
    return '[url invalida]';
  }
}
