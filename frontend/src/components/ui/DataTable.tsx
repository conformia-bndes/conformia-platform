import type { ReactNode } from 'react';
import { EmptyState } from './EmptyState';
import { ErrorState } from './ErrorState';
import { LoadingState } from './LoadingState';

export type DataTableStatus =
  | { kind: 'ready' }
  | { kind: 'loading'; label: string }
  | { kind: 'error'; message: string; onRetry?: () => void }
  | { kind: 'empty'; message: string };

const READY: DataTableStatus = { kind: 'ready' };

interface DataTableProps {
  /** Nome acessivel da tabela (regiao rolavel e sumario para leitores de tela). */
  caption: string;
  /** Rotulos dos cabecalhos de coluna, na ordem das celulas. */
  columns: readonly string[];
  /** Estado da lista: as linhas (children) so sao exibidas quando status e "ready". */
  status?: DataTableStatus;
  /** Linhas <tr> do corpo; o <tbody> e fornecido pelo componente. */
  children: ReactNode;
}

/** Tabela padrao: cabecalhos com escopo, estados de espera/erro/vazio e foco visivel nas linhas. */
export function DataTable({ caption, columns, status = READY, children }: DataTableProps) {
  return (
    <div className="overflow-hidden rounded-md border border-bndes-border bg-white shadow-(--shadow-bndes-card)">
      {status.kind === 'loading' && <LoadingState label={status.label} rows={4} />}
      {status.kind === 'error' && (
        <div className="p-4">
          <ErrorState message={status.message} onRetry={status.onRetry} />
        </div>
      )}
      {status.kind === 'empty' && <EmptyState message={status.message} />}
      {status.kind === 'ready' && (
        <div tabIndex={0} role="region" aria-label={caption} className="overflow-x-auto">
          <table className="w-full text-left text-sm text-bndes-ink-secondary">
            <caption className="sr-only">{caption}</caption>
            <thead className="border-b border-bndes-border bg-bndes-surface-muted text-xs font-bold uppercase tracking-wider text-bndes-blue">
              <tr>
                {columns.map((column) => (
                  <th key={column} scope="col" className="px-4 py-3 font-bold">
                    {column}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-bndes-border [&_tr:hover]:bg-bndes-bg/70 [&_tr:focus-within]:bg-bndes-blue-tint">
              {children}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
