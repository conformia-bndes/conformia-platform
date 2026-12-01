import React, { useEffect, useRef, useState } from 'react';
import {
  FileText,
  UploadCloud,
  ShieldCheck,
  RefreshCw,
  AlertTriangle,
  Clock,
  Search,
  X,
  KeyRound,
  ChevronLeft,
  ChevronRight,
} from 'lucide-react';
import { DocumentItem, ComplianceReport } from '../services/api';
import { PollingSnapshot } from '../services/polling';
import {
  countDocumentsByFilter,
  DocumentFilter,
  DocumentSortOrder,
  filterDocuments,
  paginateDocuments,
  presentDocumentStatus,
  presentReviewState,
  presentStatus,
  sortDocuments,
  TONE_CLASSES,
} from '../services/presentation';
import { ComplianceReportPanel } from './ComplianceReportPanel';

interface DocumentUploadTabProps {
  documents: DocumentItem[];
  loadingDocs: boolean;
  uploading: boolean;
  verifyingId: string | null;
  activeReport: ComplianceReport | null;
  apiKeyLabel: string | null;
  pollingState?: PollingSnapshot | null;
  onFileUpload: (event: React.ChangeEvent<HTMLInputElement>) => void;
  onFileDrop: (file: File) => void;
  onRefreshDocuments: () => void;
  onRefreshDocumentsSilent?: () => void;
  onVerifyCompliance: (docId: string, filename: string) => void;
  onOpenApiKeyModal: () => void;
  onCloseReport: () => void;
}

const FILTER_OPTIONS: Array<{ id: DocumentFilter; label: string; highlight?: boolean }> = [
  { id: 'ALL', label: 'Todos' },
  { id: 'PENDING_CHECK', label: 'Aguardando 2ª Confirmação', highlight: true },
  { id: 'RETURNED', label: 'Devolvidos' },
  { id: 'NO_REVIEW', label: 'Sem Revisão' },
  { id: 'FINAL', label: 'Revisão Concluída' },
  { id: 'PROCESSING', label: 'Em Processamento' },
  { id: 'FAILED', label: 'Com Falha' },
];

export function DocumentUploadTab({
  documents,
  loadingDocs,
  uploading,
  verifyingId,
  activeReport,
  apiKeyLabel,
  pollingState,
  onFileUpload,
  onFileDrop,
  onRefreshDocuments,
  onRefreshDocumentsSilent,
  onVerifyCompliance,
  onOpenApiKeyModal,
  onCloseReport,
}: DocumentUploadTabProps) {
  const [isDragging, setIsDragging] = useState<boolean>(false);
  const [activeFilter, setActiveFilter] = useState<DocumentFilter>('ALL');
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [sortOrder, setSortOrder] = useState<DocumentSortOrder>('newest');
  const [pageSize, setPageSize] = useState<number>(10);
  const [currentPage, setCurrentPage] = useState<number>(1);
  const reportSectionRef = useRef<HTMLDivElement | null>(null);

  const filterCounts = countDocumentsByFilter(documents);
  const filteredDocuments = filterDocuments(documents, activeFilter, searchQuery);
  const sortedDocuments = sortDocuments(filteredDocuments, sortOrder);
  const pagination = paginateDocuments(sortedDocuments, currentPage, pageSize);

  useEffect(() => {
    if (activeReport?.document_id) {
      reportSectionRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  }, [activeReport?.document_id]);

  const handleDragOver = (event: React.DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    if (!uploading) setIsDragging(true);
  };

  const handleDragLeave = (event: React.DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setIsDragging(false);
  };

  const handleDrop = (event: React.DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setIsDragging(false);
    if (uploading) return;
    const droppedFile = event.dataTransfer.files?.[0];
    if (droppedFile) {
      onFileDrop(droppedFile);
    }
  };

  return (
    <div className="space-y-8">
      {/* Área de Ingestão de Documentos (visível apenas quando autenticado) */}
      {apiKeyLabel ? (
        <div
          onDragOver={handleDragOver}
          onDragLeave={handleDragLeave}
          onDrop={handleDrop}
          className={`rounded-md shadow-(--shadow-bndes-card) border border-t-[3px] border-t-bndes-blue p-8 transition-colors ${
            isDragging
              ? 'bg-bndes-blue-tint/50 border-bndes-blue border-dashed'
              : 'bg-white border-bndes-border'
          }`}
        >
          <div className="max-w-2xl mx-auto text-center">
            <div className="w-14 h-14 bg-bndes-blue-tint text-bndes-blue border border-bndes-blue-border rounded-md flex items-center justify-center mx-auto mb-4">
              <FileText className="w-7 h-7" aria-hidden="true" />
            </div>
            <h3 className="text-lg font-bold text-bndes-blue tracking-tight mb-1.5">
              Ingestão Inteligente de Documentos PDF
            </h3>
            <p className="text-sm text-bndes-ink-secondary mb-6">
              Arraste e solte um PDF aqui ou selecione o arquivo para OCR, extração e avaliação.
            </p>

            <label className="inline-flex items-center px-5 py-2.5 rounded shadow-xs text-sm font-semibold text-white bg-bndes-blue hover:bg-bndes-blue-3 active:bg-bndes-blue-deep focus-within:ring-2 focus-within:ring-offset-2 focus-within:ring-bndes-blue-2 cursor-pointer transition-colors">
              <UploadCloud className="w-4 h-4 mr-2" aria-hidden="true" />
              {uploading ? 'Processando Documento...' : 'Selecionar Arquivo PDF'}
              <input
                type="file"
                accept=".pdf"
                className="hidden"
                disabled={uploading}
                onChange={onFileUpload}
              />
            </label>
            <div className="mt-2.5 text-xs text-bndes-ink-muted">
              Suporte a OCR Tesseract (PT-BR) e extração tabular nativa
            </div>
          </div>
        </div>
      ) : (
        <div className="bg-white rounded-md shadow-(--shadow-bndes-card) border border-bndes-border border-l-4 border-l-bndes-ochre p-5 flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center space-x-3">
            <div className="p-2.5 rounded bg-bndes-ochre-tint text-bndes-ochre-ink border border-bndes-ochre-border shrink-0">
              <KeyRound className="w-5 h-5" aria-hidden="true" />
            </div>
            <div>
              <h3 className="text-sm font-bold text-bndes-blue">
                Autenticação necessária para envio de documentos
              </h3>
              <p className="text-xs text-bndes-ink-secondary mt-0.5">
                Informe sua chave pessoal de analista para habilitar o upload de novos PDFs.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onOpenApiKeyModal}
            className="w-full sm:w-auto justify-center inline-flex items-center space-x-1.5 px-4 py-2 rounded text-xs font-semibold text-white bg-bndes-blue hover:bg-bndes-blue-3 transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bndes-blue-2"
          >
            <KeyRound className="w-3.5 h-3.5" aria-hidden="true" />
            <span>Informar Chave</span>
          </button>
        </div>
      )}

      {/* Lista de Documentos Ingeridos */}
      <div className="bg-white rounded-md shadow-(--shadow-bndes-card) border border-bndes-border overflow-hidden">
        <div className="p-5 border-b border-bndes-border flex justify-between items-center bg-bndes-surface-muted/65">
          <div>
            <h4 className="font-bold text-bndes-blue">Documentos em Fila / Processados</h4>
            <p className="text-xs text-bndes-ink-secondary">Documentos prontos para laudo de conformidade</p>
          </div>
          <button
            type="button"
            onClick={onRefreshDocuments}
            className="p-2 text-bndes-ink-secondary hover:text-bndes-blue rounded hover:bg-bndes-blue-tint transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bndes-blue-2"
            title="Atualizar lista"
            aria-label="Atualizar lista de documentos"
          >
            <RefreshCw className={`w-4 h-4 ${loadingDocs ? 'animate-spin motion-reduce:animate-none' : ''}`} aria-hidden="true" />
          </button>
        </div>

        {pollingState?.exhausted && (
          <div
            role="status"
            aria-live="polite"
            className="px-5 py-3 bg-bndes-ochre-tint border-b border-bndes-ochre-border text-bndes-ochre-ink text-xs flex flex-wrap items-center justify-between gap-2"
          >
            <div className="flex items-center space-x-2">
              <Clock className="w-4 h-4 text-bndes-ochre shrink-0" />
              <span>
                O processamento está demorando mais que o esperado. A atualização automática foi pausada após{' '}
                {pollingState.maxAttempts} tentativas.
                {pollingState.consecutiveErrors >= 2 && (
                  <>
                    {' '}As últimas {pollingState.consecutiveErrors} consultas de status falharam.
                  </>
                )}
              </span>
            </div>
            <button
              type="button"
              onClick={onRefreshDocuments}
              className="px-3 py-1 rounded font-semibold bg-bndes-ochre hover:bg-bndes-ochre-ink text-white transition-colors cursor-pointer"
            >
              Atualizar manualmente
            </button>
          </div>
        )}

        {pollingState && !pollingState.exhausted && pollingState.consecutiveErrors >= 2 && (
          <div
            role="status"
            aria-live="polite"
            className="px-5 py-3 bg-bndes-orange-tint border-b border-bndes-orange-border text-bndes-orange-ink text-xs flex flex-wrap items-center justify-between gap-2"
          >
            <div className="flex items-center space-x-2">
              <AlertTriangle className="w-4 h-4 text-bndes-orange shrink-0" />
              <span>
                Falha ao atualizar o status automaticamente ({pollingState.consecutiveErrors} tentativas
                consecutivas falharam). Nova tentativa em andamento ou atualize manualmente.
              </span>
            </div>
            <button
              type="button"
              onClick={onRefreshDocuments}
              className="px-3 py-1 rounded font-semibold bg-bndes-orange hover:bg-bndes-orange-ink text-white transition-colors cursor-pointer"
            >
              Atualizar manualmente
            </button>
          </div>
        )}

        {/* Barra de Filtros e Busca */}
        <div className="px-5 py-3.5 border-b border-bndes-border bg-white space-y-3">
          <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Filtrar documentos">
            {FILTER_OPTIONS.map((opt) => {
              const count = filterCounts[opt.id];
              const isActive = activeFilter === opt.id;
              const isHighlighted = Boolean(opt.highlight && count > 0);
              return (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => {
                    setActiveFilter(opt.id);
                    setCurrentPage(1);
                  }}
                  aria-pressed={isActive}
                  className={`inline-flex items-center space-x-1.5 px-3 py-1.5 rounded-full text-xs font-semibold border transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bndes-blue-2 ${
                    isActive
                      ? isHighlighted
                        ? 'bg-bndes-ochre text-white border-bndes-ochre'
                        : 'bg-bndes-blue text-white border-bndes-blue'
                      : isHighlighted
                        ? 'bg-bndes-ochre-tint text-bndes-ochre-ink border-bndes-ochre-border hover:bg-[#F7E7C8]'
                        : 'bg-bndes-surface-muted text-bndes-ink-secondary border-bndes-border hover:bg-bndes-blue-tint hover:text-bndes-blue'
                  }`}
                >
                  <span>{opt.label}</span>
                  <span
                    className={`px-1.5 py-0.2 rounded-full text-[10px] font-bold ${
                      isActive
                        ? 'bg-white/20 text-white'
                        : isHighlighted
                          ? 'bg-bndes-ochre text-white'
                          : 'bg-white text-bndes-ink-secondary border border-bndes-border'
                    }`}
                  >
                    {count}
                  </span>
                </button>
              );
            })}
          </div>

          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div className="relative w-full sm:max-w-sm">
              <Search
                className="w-4 h-4 text-bndes-ink-muted absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none"
                aria-hidden="true"
              />
              <input
                type="search"
                value={searchQuery}
                onChange={(e) => {
                  setSearchQuery(e.target.value);
                  setCurrentPage(1);
                }}
                placeholder="Buscar por nome do arquivo..."
                aria-label="Buscar documentos por nome do arquivo"
                className="w-full pl-9 pr-8 py-1.5 text-xs bg-bndes-bg border border-bndes-border-strong rounded focus:outline-none focus:ring-2 focus:ring-bndes-blue-2 focus:border-bndes-blue-2 text-bndes-ink"
              />
              {searchQuery && (
                <button
                  type="button"
                  onClick={() => {
                    setSearchQuery('');
                    setCurrentPage(1);
                  }}
                  aria-label="Limpar busca"
                  className="absolute right-2 top-1/2 -translate-y-1/2 text-bndes-ink-muted hover:text-bndes-ink p-0.5 cursor-pointer"
                >
                  <X className="w-3.5 h-3.5" aria-hidden="true" />
                </button>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-3 text-xs text-bndes-ink-secondary">
              <label className="inline-flex items-center space-x-1.5">
                <span className="font-medium">Ordenar:</span>
                <select
                  value={sortOrder}
                  onChange={(e) => {
                    setSortOrder(e.target.value as DocumentSortOrder);
                    setCurrentPage(1);
                  }}
                  aria-label="Ordenar documentos por data"
                  className="px-2.5 py-1.5 rounded border border-bndes-border-strong bg-bndes-bg text-bndes-ink font-medium focus:outline-none focus:ring-2 focus:ring-bndes-blue-2 cursor-pointer"
                >
                  <option value="newest">Mais recentes</option>
                  <option value="oldest">Mais antigos</option>
                </select>
              </label>

              <label className="inline-flex items-center space-x-1.5">
                <span className="font-medium">Por página:</span>
                <select
                  value={pageSize}
                  onChange={(e) => {
                    setPageSize(Number(e.target.value));
                    setCurrentPage(1);
                  }}
                  aria-label="Quantidade de documentos por página"
                  className="px-2.5 py-1.5 rounded border border-bndes-border-strong bg-bndes-bg text-bndes-ink font-medium focus:outline-none focus:ring-2 focus:ring-bndes-blue-2 cursor-pointer"
                >
                  <option value={10}>10</option>
                  <option value={20}>20</option>
                  <option value={50}>50</option>
                </select>
              </label>
            </div>
          </div>
        </div>

        {documents.length === 0 ? (
          <div className="p-8 text-center text-bndes-ink-muted text-sm">
            Nenhum documento ingerido até o momento.
          </div>
        ) : pagination.totalItems === 0 ? (
          <div className="p-8 text-center text-bndes-ink-muted text-sm space-y-2">
            <p>Nenhum documento encontrado para este filtro.</p>
            <button
              type="button"
              onClick={() => {
                setActiveFilter('ALL');
                setSearchQuery('');
                setCurrentPage(1);
              }}
              className="text-xs font-semibold text-bndes-blue hover:underline cursor-pointer"
            >
              Limpar filtros
            </button>
          </div>
        ) : (
          <>
            <div className="divide-y divide-bndes-border">
              {pagination.items.map((doc) => {
                const statusInfo = presentDocumentStatus(doc.status);
                const reviewInfo = doc.review_state ? presentReviewState(doc.review_state) : null;
                const overallInfo = doc.overall_status ? presentStatus(doc.overall_status) : null;
                const isCompleted = doc.status === 'COMPLETED';
                const isSelected = activeReport?.document_id === doc.id;
                return (
                  <div
                    key={doc.id}
                    className={`p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4 transition-colors ${
                      isSelected
                        ? 'bg-bndes-blue-tint/45 border-l-4 border-l-bndes-blue'
                        : 'hover:bg-bndes-bg/70'
                    }`}
                  >
                    <div className="flex items-center space-x-3 min-w-0">
                      <div className="p-2 rounded bg-bndes-blue-tint text-bndes-blue border border-bndes-blue-border/60 shrink-0">
                        <FileText className="w-5 h-5" aria-hidden="true" />
                      </div>
                      <div className="min-w-0">
                        <p className="text-sm font-semibold text-bndes-ink truncate">{doc.original_filename}</p>
                        <div className="flex flex-wrap items-center gap-2 text-xs text-bndes-ink-secondary mt-1">
                          <span>Tamanho: {(doc.file_size / 1024).toFixed(1)} KB</span>
                          <span>•</span>
                          <span>Páginas: {doc.total_pages || 1}</span>
                          {doc.created_at && (
                            <>
                              <span>•</span>
                              <span>{new Date(doc.created_at).toLocaleString('pt-BR')}</span>
                            </>
                          )}
                          <span>•</span>
                          <span
                            className={`px-2 py-0.5 rounded text-[11px] font-semibold ${TONE_CLASSES[statusInfo.tone]}`}
                          >
                            {statusInfo.label}
                          </span>
                          {overallInfo && (
                            <span
                              className={`px-2 py-0.5 rounded text-[11px] font-semibold ${TONE_CLASSES[overallInfo.tone]}`}
                            >
                              {overallInfo.label}
                            </span>
                          )}
                          {reviewInfo && (
                            <span
                              className={`px-2 py-0.5 rounded text-[11px] font-semibold ${TONE_CLASSES[reviewInfo.tone]}`}
                            >
                              {doc.review_state === 'PENDING_CHECK'
                                ? 'Aguardando 2ª Confirmação'
                                : reviewInfo.label}
                            </span>
                          )}
                        </div>
                      </div>
                    </div>

                    <div className="flex items-center sm:shrink-0">
                      <button
                        type="button"
                        onClick={() => onVerifyCompliance(doc.id, doc.original_filename)}
                        disabled={!isCompleted || verifyingId === doc.id}
                        title={
                          isCompleted
                            ? 'Executar ou abrir laudo de conformidade'
                            : 'Aguarde a conclusão do processamento para verificar a conformidade'
                        }
                        className="w-full sm:w-auto justify-center px-4 py-2 rounded text-xs font-semibold text-bndes-blue bg-bndes-blue-tint hover:bg-[#DCEAF7] border border-bndes-blue-border flex items-center space-x-1.5 transition-colors cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bndes-blue-2"
                      >
                        {verifyingId === doc.id ? (
                          <>
                            <RefreshCw className="w-3.5 h-3.5 animate-spin motion-reduce:animate-none" aria-hidden="true" />
                            <span>Avaliando Regras...</span>
                          </>
                        ) : (
                          <>
                            <ShieldCheck className="w-3.5 h-3.5 text-bndes-green" aria-hidden="true" />
                            <span>{isSelected ? 'Laudo Aberto' : 'Verificar Conformidade'}</span>
                          </>
                        )}
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>

            {/* Rodapé de Paginação */}
            <div className="px-5 py-3.5 border-t border-bndes-border bg-bndes-surface-muted/50 flex flex-wrap items-center justify-between gap-3 text-xs text-bndes-ink-secondary">
              <span>
                Mostrando <strong>{pagination.startIndex}</strong>–<strong>{pagination.endIndex}</strong> de{' '}
                <strong>{pagination.totalItems}</strong> documento(s)
              </span>

              <div className="flex items-center space-x-2">
                <button
                  type="button"
                  onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
                  disabled={pagination.currentPage <= 1}
                  aria-label="Página anterior"
                  className="inline-flex items-center space-x-1 px-2.5 py-1.5 rounded border border-bndes-border-strong bg-white text-bndes-blue font-semibold hover:bg-bndes-blue-tint disabled:opacity-45 disabled:cursor-not-allowed transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bndes-blue-2"
                >
                  <ChevronLeft className="w-3.5 h-3.5" aria-hidden="true" />
                  <span>Anterior</span>
                </button>

                <span className="px-2 font-medium text-bndes-ink">
                  Página {pagination.currentPage} de {pagination.totalPages}
                </span>

                <button
                  type="button"
                  onClick={() => setCurrentPage((p) => Math.min(pagination.totalPages, p + 1))}
                  disabled={pagination.currentPage >= pagination.totalPages}
                  aria-label="Próxima página"
                  className="inline-flex items-center space-x-1 px-2.5 py-1.5 rounded border border-bndes-border-strong bg-white text-bndes-blue font-semibold hover:bg-bndes-blue-tint disabled:opacity-45 disabled:cursor-not-allowed transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bndes-blue-2"
                >
                  <span>Próxima</span>
                  <ChevronRight className="w-3.5 h-3.5" aria-hidden="true" />
                </button>
              </div>
            </div>
          </>
        )}
      </div>

      {/* Painel do Relatório de Conformidade Selecionado */}
      {activeReport && (
        <div ref={reportSectionRef} className="scroll-mt-6">
          <ComplianceReportPanel
            key={activeReport.document_id}
            report={activeReport}
            apiKeyLabel={apiKeyLabel}
            onOpenApiKeyModal={onOpenApiKeyModal}
            onReviewStateChanged={onRefreshDocumentsSilent}
            onClose={onCloseReport}
          />
        </div>
      )}
    </div>
  );
}
