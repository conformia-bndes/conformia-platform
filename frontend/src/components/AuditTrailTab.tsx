import React, { useState } from 'react';
import { RefreshCw, ChevronDown } from 'lucide-react';
import { AuditLogItem } from '../services/api';
import { presentAuditAction, presentAuditEntity } from '../services/presentation';
import { Button } from './ui/Button';
import { DataTable, type DataTableStatus } from './ui/DataTable';

interface AuditTrailTabProps {
  auditLogs: AuditLogItem[];
  loadingAudit: boolean;
  loadError: string | null;
  onRefreshAudit: () => void;
}

const COLUMNS = ['Data / Hora', 'Ação', 'Entidade', 'Agente Responsável', 'Detalhes'];

export function AuditTrailTab({ auditLogs, loadingAudit, loadError, onRefreshAudit }: AuditTrailTabProps) {
  const [expandedLogId, setExpandedLogId] = useState<string | null>(null);

  const toggleExpand = (id: string) => {
    setExpandedLogId((prev) => (prev === id ? null : id));
  };

  const status: DataTableStatus =
    loadingAudit && auditLogs.length === 0
      ? { kind: 'loading', label: 'Carregando trilha de auditoria...' }
      : loadError && auditLogs.length === 0
        ? { kind: 'error', message: loadError, onRetry: onRefreshAudit }
        : auditLogs.length === 0
          ? { kind: 'empty', message: 'Nenhum evento de auditoria registrado até o momento.' }
          : { kind: 'ready' };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap justify-between items-center gap-4">
        <div>
          <h3 className="text-lg font-bold text-bndes-blue tracking-tight">Trilha de Auditoria Imutável</h3>
          <p className="text-sm text-bndes-ink-secondary">
            Registro cronológico de todas as decisões automatizadas, avaliações Maker-Checker e uploads.
          </p>
        </div>
        <Button
          onClick={onRefreshAudit}
          icon={
            <RefreshCw
              className={`w-3.5 h-3.5 ${loadingAudit ? 'animate-spin motion-reduce:animate-none' : ''}`}
              aria-hidden="true"
            />
          }
        >
          Atualizar Logs
        </Button>
      </div>

      <DataTable caption="Trilha de auditoria" columns={COLUMNS} status={status}>
        {auditLogs.map((log) => {
          const isExpanded = expandedLogId === log.id;
          return (
            <React.Fragment key={log.id}>
              <tr>
                <td className="px-4 py-3 text-xs font-mono text-bndes-ink-muted whitespace-nowrap">
                  {new Date(log.timestamp).toLocaleString('pt-BR')}
                </td>
                <td className="px-4 py-3 whitespace-nowrap">
                  <span className="px-2 py-0.5 rounded text-xs font-semibold bg-bndes-blue-tint text-bndes-blue border border-bndes-blue-border">
                    {presentAuditAction(log.action)}
                  </span>
                </td>
                <td className="px-4 py-3 text-xs font-mono font-medium text-bndes-ink whitespace-nowrap">
                  {presentAuditEntity(log.entity_type)}: {log.entity_id}
                </td>
                <td className="px-4 py-3 text-xs text-bndes-ink-secondary whitespace-nowrap">
                  {log.performed_by}
                </td>
                <td className="px-4 py-3 text-xs">
                  <button
                    type="button"
                    onClick={() => toggleExpand(log.id)}
                    aria-expanded={isExpanded}
                    className="inline-flex min-h-11 sm:min-h-0 items-center space-x-1 px-2.5 py-1 rounded border border-bndes-border bg-bndes-surface-muted hover:bg-bndes-blue-tint text-bndes-blue font-semibold transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bndes-blue-2"
                  >
                    <span>{isExpanded ? 'Ocultar' : 'Ver detalhes'}</span>
                    <ChevronDown className="audit-chevron w-3.5 h-3.5" aria-hidden="true" />
                  </button>
                </td>
              </tr>
              {isExpanded && (
                <tr className="bg-bndes-bg/80">
                  <td colSpan={5} className="px-4 py-3">
                    <pre className="detail-enter p-3 rounded bg-white border border-bndes-border text-xs font-mono text-bndes-ink overflow-x-auto whitespace-pre-wrap break-all">
                      {JSON.stringify(log.details, null, 2)}
                    </pre>
                  </td>
                </tr>
              )}
            </React.Fragment>
          );
        })}
      </DataTable>
    </div>
  );
}
