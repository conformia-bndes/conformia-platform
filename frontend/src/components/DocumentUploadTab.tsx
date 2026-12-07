import React, { useState } from 'react';
import { ErrorState } from './ui/ErrorState';
import { LoadingState } from './ui/LoadingState';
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
  Workflow,
} from 'lucide-react';
import { DocumentPage } from '../services/api';
import { PollingSnapshot } from '../services/polling';
import {
  DocumentFilter,
  DocumentSortOrder,
  presentDocumentStatus,
  presentReviewState,
  presentStatus,
  TONE_CLASSES,
} from '../services/presentation';
import { HarnessRunPanel } from './HarnessRunPanel';

export interface HarnessDocumentRef {
  id: string;
  name: string;
}

interface DocumentUploadTabProps {
  page: DocumentPage | null;
  error: string | null;
  loadingDocs: boolean;
  uploading: boolean;
  verifyingId: string | null;
  selectedDocumentId?: string | null;
  apiKeyLabel: string | null;
  /** Documento cuja execucao do pipeline esta em acompanhamento (nulo = painel fechado). */
  harnessDocument: HarnessDocumentRef | null;
  /** Identidade da sessao: trocar a chave remonta o painel e descarta a execucao anterior. */
  harnessIdentity: number;
  onOpenHarness: (document: HarnessDocumentRef) => void;
  onCloseHarness: () => void;
  pollingState?: PollingSnapshot | null;
  activeFilter: DocumentFilter;
  searchQuery: string;
  sortOrder: DocumentSortOrder;
  pageSize: number;
  currentPage: number;
  onFilterChange: (filter: DocumentFilter) => void;
  onSearchChange: (query: string) => void;
  onSortOrderChange: (order: DocumentSortOrder) => void;
  onPageSizeChange: (size: number) => void;
  onPageChange: (page: number) => void;
  onFileUpload: (event: React.ChangeEvent<HTMLInputElement>) => void;
  onFileDrop: (file: File) => void;
  onRefreshDocuments: () => void;
  onVerifyCompliance: (docId: string, filename: string) => void;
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
  page,
  error,
  loadingDocs,
  uploading,
  verifyingId,
  selectedDocumentId,
  apiKeyLabel,
  harnessDocument,
  harnessIdentity,
  onOpenHarness,
  onCloseHarness,
  pollingState,
  activeFilter,
  searchQuery,
  sortOrder,
  pageSize,
  currentPage,
  onFilterChange,
  onSearchChange,
  onSortOrderChange,
  onPageSizeChange,
  onPageChange,
  onFileUpload,
  onFileDrop,
  onRefreshDocuments,
  onVerifyCompliance,
}: DocumentUploadTabProps) {
  const [isDragging, setIsDragging] = useState<boolean>(false);

  const totalItems = page?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(totalItems / pageSize));
  const startIndex = totalItems ? (currentPage - 1) * pageSize + 1 : 0;
  const endIndex = Math.min(currentPage * pageSize, totalItems);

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
                Informe sua chave pessoal de analista no botão <strong>Informar Chave</strong> do cabeçalho para habilitar o upload de novos PDFs.
              </p>
            </div>
          </div>
        </div>
      )}

      {apiKeyLabel && harnessDocument && (
        <HarnessRunPanel
          key={`${harnessIdentity}:${harnessDocument.id}`}
          documentId={harnessDocument.id}
          documentName={harnessDocument.name}
          onClose={onCloseHarness}
        />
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
            className="inline-flex min-h-11 min-w-11 sm:min-h-0 sm:min-w-0 items-center justify-center p-2 text-bndes-ink-secondary hover:text-bndes-blue rounded hover:bg-bndes-blue-tint transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bndes-blue-2"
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
              const count = page?.counts[opt.id] ?? 0;
              const isActive = activeFilter === opt.id;
              const isHighlighted = Boolean(opt.highlight && count > 0);
              return (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => {
                    onFilterChange(opt.id);
                    onPageChange(1);
                  }}
                  aria-pressed={isActive}
                  className={`inline-flex min-h-11 sm:min-h-0 items-center space-x-1.5 px-3 py-1.5 rounded-full text-xs font-semibold border transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bndes-blue-2 ${
                    isActive
                      ? isHighlighted
                        ? 'bg-bndes-ochre-ink text-white border-bndes-ochre-ink'
                        : 'bg-bndes-blue text-white border-bndes-blue'
                      : isHighlighted
                        ? 'bg-bndes-ochre-tint text-bndes-ochre-ink border-bndes-ochre-border hover:bg-[#F7E7C8]'
                        : 'bg-bndes-surface-muted text-bndes-ink-secondary border-bndes-border hover:bg-bndes-blue-tint hover:text-bndes-blue'
                  }`}
                >
                  <span>{opt.label}</span>
                  <span
                    className={`px-1.5 py-px rounded-full text-[10px] font-bold ${
                      isActive
                        ? isHighlighted
                          ? 'bg-white text-bndes-ochre-ink'
                          : 'bg-[#336EA5] text-white'
                        : isHighlighted
                          ? 'bg-bndes-ochre-ink text-white'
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
                  onSearchChange(e.target.value);
                  onPageChange(1);
                }}
                placeholder="Buscar por nome do arquivo..."
                aria-label="Buscar documentos por nome do arquivo"
                className="w-full min-h-11 sm:min-h-0 pl-9 pr-8 py-1.5 text-xs bg-bndes-bg border border-bndes-border-strong rounded focus:outline-none focus:ring-2 focus:ring-bndes-blue-2 focus:border-bndes-blue-2 text-bndes-ink"
              />
              {searchQuery && (
                <button
                  type="button"
                  onClick={() => {
                    onSearchChange('');
                    onPageChange(1);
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
                    onSortOrderChange(e.target.value as DocumentSortOrder);
                    onPageChange(1);
                  }}
                  aria-label="Ordenar documentos por data"
                  className="min-h-11 sm:min-h-0 px-2.5 py-1.5 rounded border border-bndes-border-strong bg-bndes-bg text-bndes-ink font-medium focus:outline-none focus:ring-2 focus:ring-bndes-blue-2 cursor-pointer"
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
                    onPageSizeChange(Number(e.target.value));
                    onPageChange(1);
                  }}
                  aria-label="Quantidade de documentos por página"
                  className="min-h-11 sm:min-h-0 px-2.5 py-1.5 rounded border border-bndes-border-strong bg-bndes-bg text-bndes-ink font-medium focus:outline-none focus:ring-2 focus:ring-bndes-blue-2 cursor-pointer"
                >
                  <option value={10}>10</option>
                  <option value={20}>20</option>
                  <option value={50}>50</option>
                </select>
              </label>
            </div>
          </div>
        </div>

        {error ? (
          <div className="p-4">
            <ErrorState message={error} onRetry={onRefreshDocuments} />
          </div>
        ) : loadingDocs || !page ? (
          <LoadingState label="Carregando documentos..." rows={4} />
        ) : page.counts.ALL === 0 && !searchQuery ? (
          <div className="p-8 text-center text-bndes-ink-muted text-sm">
            Nenhum documento ingerido até o momento.
          </div>
        ) : totalItems === 0 ? (
          <div className="p-8 text-center text-bndes-ink-muted text-sm space-y-2">
            <p>Nenhum documento encontrado para este filtro.</p>
            <button
              type="button"
              onClick={() => {
                onFilterChange('ALL');
                onSearchChange('');
                onPageChange(1);
              }}
              className="text-xs font-semibold text-bndes-blue hover:underline cursor-pointer"
            >
              Limpar filtros
            </button>
          </div>
        ) : (
          <>
            <div className="divide-y divide-bndes-border">
              {page.items.map((doc) => {
                const statusInfo = presentDocumentStatus(doc.status);
                const reviewInfo = doc.review_state ? presentReviewState(doc.review_state) : null;
                const overallInfo = doc.overall_status ? presentStatus(doc.overall_status) : null;
                const isCompleted = doc.status === 'COMPLETED';
                const isSelected = selectedDocumentId === doc.id;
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

                    <div className="flex flex-wrap items-center gap-2 sm:shrink-0">
                      {apiKeyLabel && (
                        <button
                          type="button"
                          onClick={() => onOpenHarness({ id: doc.id, name: doc.original_filename })}
                          aria-label={`Acompanhar execução de ${doc.original_filename}`}
                          aria-pressed={harnessDocument?.id === doc.id}
                          className="min-h-11 sm:min-h-0 justify-center px-3 py-2 rounded text-xs font-semibold text-bndes-ink-secondary bg-white hover:bg-bndes-blue-tint border border-bndes-border-strong flex items-center gap-1.5 transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bndes-blue-2"
                        >
                          <Workflow className="w-3.5 h-3.5" aria-hidden="true" />
                          <span>Execução</span>
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => onVerifyCompliance(doc.id, doc.original_filename)}
                        disabled={!isCompleted || verifyingId === doc.id}
                        title={
                          isCompleted
                            ? 'Executar ou abrir laudo de conformidade'
                            : 'Aguarde a conclusão do processamento para verificar a conformidade'
                        }
                        className="w-full sm:w-auto min-h-11 sm:min-h-0 justify-center px-4 py-2 rounded text-xs font-semibold text-bndes-blue bg-bndes-blue-tint hover:bg-[#DCEAF7] border border-bndes-blue-border flex items-center space-x-1.5 transition-colors cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bndes-blue-2"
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
                Mostrando <strong>{startIndex}</strong>–<strong>{endIndex}</strong> de{' '}
                <strong>{totalItems}</strong> documento(s)
              </span>

              <div className="flex items-center space-x-2">
                <button
                  type="button"
                  onClick={() => onPageChange(Math.max(1, currentPage - 1))}
                  disabled={currentPage <= 1}
                  aria-label="Página anterior"
                  className="inline-flex min-h-11 sm:min-h-0 items-center space-x-1 px-2.5 py-1.5 rounded border border-bndes-border-strong bg-white text-bndes-blue font-semibold hover:bg-bndes-blue-tint disabled:opacity-45 disabled:cursor-not-allowed transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bndes-blue-2"
                >
                  <ChevronLeft className="w-3.5 h-3.5" aria-hidden="true" />
                  <span>Anterior</span>
                </button>

                <span className="px-2 font-medium text-bndes-ink">
                  Página {currentPage} de {totalPages}
                </span>

                <button
                  type="button"
                  onClick={() =>
                    onPageChange(Math.min(totalPages, currentPage + 1))
                  }
                  disabled={currentPage >= totalPages}
                  aria-label="Próxima página"
                  className="inline-flex min-h-11 sm:min-h-0 items-center space-x-1 px-2.5 py-1.5 rounded border border-bndes-border-strong bg-white text-bndes-blue font-semibold hover:bg-bndes-blue-tint disabled:opacity-45 disabled:cursor-not-allowed transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bndes-blue-2"
                >
                  <span>Próxima</span>
                  <ChevronRight className="w-3.5 h-3.5" aria-hidden="true" />
                </button>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
