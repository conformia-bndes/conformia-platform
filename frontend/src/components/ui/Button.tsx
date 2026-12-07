import type { ButtonHTMLAttributes, ReactNode } from 'react';

export type ButtonVariant = 'primary' | 'secondary';

const VARIANT_CLASSES: Record<ButtonVariant, string> = {
  primary: 'bg-bndes-blue text-white border-transparent hover:bg-bndes-blue-3',
  secondary:
    'bg-white text-bndes-blue border-bndes-border-strong hover:bg-bndes-blue-tint hover:border-bndes-blue',
};

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  /** Icone decorativo; o chamador deve marca-lo com aria-hidden. */
  icon?: ReactNode;
}

/** Botao padrao: alvo de toque de 44 px no mobile, foco visivel e estado desabilitado. */
export function Button({
  variant = 'secondary',
  icon,
  className = '',
  type = 'button',
  children,
  ...rest
}: ButtonProps) {
  return (
    <button
      type={type}
      className={`inline-flex min-h-11 sm:min-h-9 items-center justify-center gap-1.5 rounded border px-3.5 py-2 text-xs font-semibold transition-colors cursor-pointer disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bndes-blue-2 ${VARIANT_CLASSES[variant]} ${className}`}
      {...rest}
    >
      {icon}
      {children}
    </button>
  );
}
