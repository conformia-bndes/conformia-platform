interface EmptyStateProps {
  message: string;
}

/** Estado vazio explicito: a API respondeu sem registros. */
export function EmptyState({ message }: EmptyStateProps) {
  return <div className="p-8 text-center text-sm text-bndes-ink-muted">{message}</div>;
}
