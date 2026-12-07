interface SkeletonProps {
  className?: string;
}

/** Bloco de espera estatico (sem animacao): ocupa o espaco do conteudo ainda nao recebido da API. */
export function Skeleton({ className = '' }: SkeletonProps) {
  return <div aria-hidden="true" className={`rounded bg-bndes-surface-muted ${className}`} />;
}
