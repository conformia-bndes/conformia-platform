import { Component, Suspense, type ReactNode } from 'react';
import type { ActiveTab } from '../services/navigation';

interface ModulePanelProps {
  tab: ActiveTab;
  title: string;
  children: ReactNode;
}

export class ModulePanel extends Component<ModulePanelProps, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  render() {
    const { children, tab, title } = this.props;
    return (
      <div id="module-panel" role="tabpanel" aria-labelledby={`tab-${tab}`} tabIndex={0}>
        {this.state.failed ? (
          <div className="space-y-3">
            <p role="alert">Não foi possível abrir este módulo.</p>
            <button
              type="button"
              className="font-semibold text-bndes-blue underline"
              onClick={() => window.location.reload()}
            >
              Recarregar página
            </button>
          </div>
        ) : (
          <Suspense fallback={<p role="status">Carregando {title}…</p>}>{children}</Suspense>
        )}
      </div>
    );
  }
}
