import { useEffect, useRef, type KeyboardEvent, type MouseEvent, type ReactNode } from 'react';

const DEFAULT_OVERLAY =
  'fixed inset-0 z-50 flex items-center justify-center bg-bndes-ink/60 p-4';

const FOCUSABLE =
  'a[href], button:not([disabled]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

export interface ModalProps {
  /** Id do titulo visivel que rotula o dialogo (aria-labelledby). */
  labelledBy?: string;
  /** Rotulo textual quando nao ha titulo visivel (aria-label). */
  label?: string;
  onClose: () => void;
  /**
   * Quando verdadeiro: papel de dialogo, aria-modal, foco preso dentro do dialogo, Esc fecha
   * e o foco volta ao elemento que estava ativo na abertura. Falso: apenas contentor de layout.
   */
  modal?: boolean;
  /** Classes do overlay; o padrao cobre a tela inteira com fundo escurecido. */
  className?: string;
  children: ReactNode;
}

function visibleFocusables(root: HTMLElement): HTMLElement[] {
  return Array.from(root.querySelectorAll<HTMLElement>(FOCUSABLE)).filter(
    (element) => element.getClientRects().length > 0,
  );
}

/**
 * Dialogo modal sem dependencias. Marque o controle que deve receber o foco inicial com
 * `data-autofocus`; sem marcacao, o primeiro controle focavel recebe o foco.
 */
export function Modal({
  labelledBy,
  label,
  onClose,
  modal = true,
  className = DEFAULT_OVERLAY,
  children,
}: ModalProps) {
  const rootRef = useRef<HTMLDivElement>(null);
  const onCloseRef = useRef(onClose);

  useEffect(() => {
    onCloseRef.current = onClose;
  });

  useEffect(() => {
    const root = rootRef.current;
    if (!modal || !root) return;
    const returnFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const initial = root.querySelector<HTMLElement>('[data-autofocus]') ?? visibleFocusables(root)[0] ?? root;
    initial.focus();

    const keepFocusInside = (event: FocusEvent) => {
      if (event.target instanceof Node && root.contains(event.target)) return;
      (visibleFocusables(root)[0] ?? root).focus();
    };
    document.addEventListener('focusin', keepFocusInside);
    return () => {
      document.removeEventListener('focusin', keepFocusInside);
      if (returnFocus?.isConnected) returnFocus.focus();
    };
  }, [modal]);

  const handleKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (!modal) return;
    if (event.key === 'Escape') {
      event.preventDefault();
      onCloseRef.current();
      return;
    }
    if (event.key !== 'Tab') return;
    const root = rootRef.current;
    if (!root) return;
    const items = visibleFocusables(root);
    const first = items[0];
    const last = items[items.length - 1];
    if (!first || !last) {
      event.preventDefault();
      root.focus();
      return;
    }
    const active = document.activeElement;
    if (event.shiftKey && (active === first || active === root)) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && active === last) {
      event.preventDefault();
      first.focus();
    }
  };

  const handleBackdropClick = (event: MouseEvent<HTMLDivElement>) => {
    if (modal && event.target === event.currentTarget) onCloseRef.current();
  };

  return (
    <div
      ref={rootRef}
      className={className}
      role={modal ? 'dialog' : undefined}
      aria-modal={modal || undefined}
      aria-labelledby={modal ? labelledBy : undefined}
      aria-label={modal ? label : undefined}
      tabIndex={modal ? -1 : undefined}
      onKeyDown={handleKeyDown}
      onClick={handleBackdropClick}
    >
      {children}
    </div>
  );
}
