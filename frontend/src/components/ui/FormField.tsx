import { useId, type ReactNode } from 'react';

/** Atributos que o controle filho (input, select ou textarea) deve receber via spread. */
export interface FieldControlProps {
  id: string;
  'aria-describedby'?: string;
  'aria-invalid'?: true;
}

interface FormFieldProps {
  label: string;
  /** Texto de apoio ligado ao controle por aria-describedby. */
  description?: ReactNode;
  /** Erro ligado ao controle por aria-describedby, com aria-invalid e anuncio imediato. */
  error?: string | null;
  /** Conteudo alinhado a direita da linha do rotulo (ex.: contador de caracteres). */
  meta?: ReactNode;
  className?: string;
  children: (control: FieldControlProps) => ReactNode;
}

/** Campo de formulario com rotulo associado e descricao/erro programaticamente vinculados. */
export function FormField({ label, description, error, meta, className = '', children }: FormFieldProps) {
  const baseId = useId();
  const id = `${baseId}-control`;
  const descriptionId = description ? `${baseId}-description` : undefined;
  const errorId = error ? `${baseId}-error` : undefined;
  const describedBy = [descriptionId, errorId].filter(Boolean).join(' ') || undefined;

  return (
    <div className={`grid min-w-0 gap-1 ${className}`}>
      <div className="flex min-w-0 items-center justify-between gap-2">
        <label htmlFor={id} className="text-xs font-semibold text-bndes-ink">
          {label}
        </label>
        {meta && <span className="text-[11px] text-bndes-ink-muted">{meta}</span>}
      </div>
      {description && (
        <p id={descriptionId} className="text-xs leading-relaxed text-bndes-ink-secondary">
          {description}
        </p>
      )}
      {children({ id, 'aria-describedby': describedBy, 'aria-invalid': error ? true : undefined })}
      {error && (
        <p id={errorId} role="alert" className="text-xs font-medium text-bndes-orange-ink">
          {error}
        </p>
      )}
    </div>
  );
}
