import { RefreshCw } from 'lucide-react';
import { Skeleton } from './Skeleton';

interface LoadingStateProps {
  label: string;
  /** Quantidade de blocos de espera exibidos abaixo do rotulo. */
  rows?: number;
}

/** Estado de carregamento anunciado a leitores de tela; so e exibido enquanto a API responde. */
export function LoadingState({ label, rows = 0 }: LoadingStateProps) {
  return (
    <div role="status" aria-live="polite" className="space-y-4 p-6 text-sm text-bndes-ink-muted">
      <p className="inline-flex items-center gap-2">
        <RefreshCw className="w-3.5 h-3.5 animate-spin motion-reduce:animate-none" aria-hidden="true" />
        <span>{label}</span>
      </p>
      {rows > 0 && (
        <div className="space-y-2">
          {Array.from({ length: rows }, (_, index) => (
            <Skeleton key={index} className="h-4 w-full" />
          ))}
        </div>
      )}
    </div>
  );
}
