import { Button } from './Button';

interface ErrorStateProps {
  /** Mensagem ja tratada por describeApiError: nunca contem corpo bruto de erro. */
  message: string;
  onRetry?: () => void;
  retryLabel?: string;
}

/** Erro anunciado imediatamente (role alert) com acao de nova tentativa quando houver. */
export function ErrorState({ message, onRetry, retryLabel = 'Tentar novamente' }: ErrorStateProps) {
  return (
    <div
      role="alert"
      className="flex flex-wrap items-center gap-3 rounded-md border border-bndes-orange-border bg-bndes-orange-tint p-4 text-sm text-bndes-orange-ink"
    >
      <p className="min-w-0 flex-1">{message}</p>
      {onRetry && (
        <Button variant="secondary" onClick={onRetry}>
          {retryLabel}
        </Button>
      )}
    </div>
  );
}
