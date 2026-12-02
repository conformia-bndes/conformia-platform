import { BellRing, ChartNoAxesColumn, History, Landmark, ListFilter, UploadCloud } from 'lucide-react';

export const MODULES = [
  { id: 'upload', label: 'Ingestão Documental', Icon: UploadCloud },
  { id: 'checklist', label: 'Checklist de Regras', Icon: ListFilter },
  { id: 'alerts', label: 'Alertas e carteira', Icon: BellRing },
  { id: 'government', label: 'Fontes oficiais', Icon: Landmark },
  { id: 'analytics', label: 'Indicadores', Icon: ChartNoAxesColumn },
  { id: 'audit', label: 'Trilha de Auditoria', Icon: History },
] as const;

export type ActiveTab = typeof MODULES[number]['id'];

export function tabFromHash(hash: string): ActiveTab {
  return MODULES.find(({ id }) => hash === `#${id}`)?.id ?? 'upload';
}
