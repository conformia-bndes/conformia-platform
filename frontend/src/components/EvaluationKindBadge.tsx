import { Braces, ShieldCheck, Sparkles, UserCheck, Workflow, type LucideIcon } from 'lucide-react';
import { EVALUATION_KIND_LABELS, type EvaluationKind } from '../services/harness';

interface KindPresentation {
  icon: LucideIcon;
  classes: string;
}

// Cores e icones distintos por tipo: a categoria nunca depende so da cor (o rotulo e sempre texto).
const KIND_PRESENTATION: Record<EvaluationKind, KindPresentation> = {
  DETERMINISTIC: {
    icon: Braces,
    classes: 'bg-bndes-blue-tint text-bndes-blue border-bndes-blue-border',
  },
  HYBRID: {
    icon: Sparkles,
    classes: 'bg-bndes-purple-tint text-bndes-purple-ink border-bndes-purple-border',
  },
  ALGORITHMIC_VALIDATION: {
    icon: ShieldCheck,
    classes: 'bg-bndes-green-tint text-bndes-green-ink border-bndes-green-border',
  },
  HUMAN_REVIEW: {
    icon: UserCheck,
    classes: 'bg-bndes-ochre-tint text-bndes-ochre-ink border-bndes-ochre-border',
  },
  PIPELINE: {
    icon: Workflow,
    classes: 'bg-bndes-surface-muted text-bndes-ink-secondary border-bndes-border',
  },
};

interface EvaluationKindBadgeProps {
  kind: EvaluationKind;
}

/** Rotulo do tipo de avaliacao (deterministica, hibrida com IA, validacao algoritmica, revisao humana). */
export function EvaluationKindBadge({ kind }: EvaluationKindBadgeProps) {
  const { icon: Icon, classes } = KIND_PRESENTATION[kind];
  return (
    <span
      className={`inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[11px] font-semibold ${classes}`}
    >
      <Icon className="h-3 w-3 shrink-0" aria-hidden="true" />
      <span>{EVALUATION_KIND_LABELS[kind]}</span>
    </span>
  );
}
