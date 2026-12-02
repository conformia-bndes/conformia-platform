import React, { useState, useEffect, useRef, useCallback } from 'react';
import { isAxiosError } from 'axios';
import {
  CheckCircle2,
  XCircle,
  Info,
  X,
  ArrowLeft,
  ChevronLeft,
  ChevronRight,
  RefreshCw,
} from 'lucide-react';
import {
  apiService,
  setApiKey,
  getApiKeyLabel,
  HealthResponse,
  DocumentPage,
  ComplianceRule,
  ComplianceReport,
  AuditLogItem,
} from './services/api';
import {
  describeApiError,
  DocumentFilter,
  DocumentSortOrder,
} from './services/presentation';
import { createDocumentPoller, PollingSnapshot } from './services/polling';
import { Header, ActiveTab } from './components/Header';
import { Footer } from './components/Footer';
import { DocumentUploadTab } from './components/DocumentUploadTab';
import { ComplianceReportPanel } from './components/ComplianceReportPanel';
import { ChecklistTab } from './components/ChecklistTab';
import { AuditTrailTab } from './components/AuditTrailTab';
import { GovernmentTab } from './components/GovernmentTab';
import { AnalyticsTab } from './components/AnalyticsTab';
import { PortfolioAlertsPanel } from './components/PortfolioAlertsPanel';

function tabFromHash(hash: string): ActiveTab {
  switch (hash) {
    case '#government': return 'government';
    case '#analytics': return 'analytics';
    case '#alerts': return 'alerts';
    case '#audit': return 'audit';
    case '#checklist': return 'checklist';
    default: return 'upload';
  }
}
import { ApiKeyModal } from './components/ApiKeyModal';

export default function App() {
  const [activeTab, setActiveTab] = useState<ActiveTab>(() =>
    tabFromHash(window.location.hash),
  );
  const [credentialRevision, setCredentialRevision] = useState(0);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthLoading, setHealthLoading] = useState<boolean>(true);
  const [healthError, setHealthError] = useState<boolean>(false);

  // Estados dos Módulos
  const [documentPage, setDocumentPage] = useState<DocumentPage | null>(null);
  const [listError, setListError] = useState<string | null>(null);
  const listSequence = useRef(0);
  const [loadingDocs, setLoadingDocs] = useState<boolean>(false);
  const [uploading, setUploading] = useState<boolean>(false);

  const [rules, setRules] = useState<ComplianceRule[]>([]);
  const [loadingRules, setLoadingRules] = useState<boolean>(false);

  const [auditLogs, setAuditLogs] = useState<AuditLogItem[]>([]);
  const [loadingAudit, setLoadingAudit] = useState<boolean>(false);

  const [activeReport, setActiveReport] = useState<ComplianceReport | null>(null);
  const [verifyingId, setVerifyingId] = useState<string | null>(null);

  // Estado da lista preservado ao navegar para a página de Resultado da Avaliação
  const [activeFilter, setActiveFilter] = useState<DocumentFilter>('ALL');
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [sortOrder, setSortOrder] = useState<DocumentSortOrder>('newest');
  const [pageSize, setPageSize] = useState<number>(10);
  const [currentPage, setCurrentPage] = useState<number>(1);

  // Chave pessoal do analista mantida apenas em memória na sessão.
  const [sessionKey, setSessionKey] = useState<string | null>(null);
  const [apiKeyModalOpen, setApiKeyModalOpen] = useState<boolean>(false);

  // Falhas e avisos sao exibidos em toast flutuante; a interface nunca substitui a resposta da API por dados simulados.
  type ToastTone = 'success' | 'info' | 'error';
  interface ToastState {
    id: number;
    tone: ToastTone;
    message: string;
  }
  const [toast, setToast] = useState<ToastState | null>(null);
  const [pollingState, setPollingState] = useState<PollingSnapshot | null>(null);
  const [pollingResetCount, setPollingResetCount] = useState<number>(0);
  const toastTimerRef = useRef<number | null>(null);
  const latestVerifySeqRef = useRef<number>(0);

  const clearToastTimer = useCallback(() => {
    if (toastTimerRef.current !== null) {
      window.clearTimeout(toastTimerRef.current);
      toastTimerRef.current = null;
    }
  }, []);

  const dismissToast = useCallback(() => {
    clearToastTimer();
    setToast(null);
  }, [clearToastTimer]);

  const showToast = useCallback(
    (tone: ToastTone, message: string, autoHideMs?: number) => {
      clearToastTimer();
      const id = Date.now();
      setToast({ id, tone, message });
      if (autoHideMs && autoHideMs > 0) {
        toastTimerRef.current = window.setTimeout(() => {
          setToast((current) => (current?.id === id ? null : current));
          toastTimerRef.current = null;
        }, autoHideMs);
      }
    },
    [clearToastTimer],
  );

  useEffect(() => {
    return () => {
      clearToastTimer();
    };
  }, [clearToastTimer]);

  const reportId = activeReport?.document_id;
  const hasProcessingDocs = Boolean(documentPage?.counts.PROCESSING);
  const readPage = useCallback(async () => {
    const sequence = ++listSequence.current;
    const page = await apiService.listDocuments({
      skip: (currentPage - 1) * pageSize, limit: pageSize, filter_by: activeFilter,
      search: searchQuery, order: sortOrder, active_document_id: reportId,
    });
    if (sequence !== listSequence.current) return;
    setDocumentPage(page);
    setListError(null);
    if (currentPage > Math.max(1, Math.ceil(page.total / pageSize))) {
      setCurrentPage(Math.max(1, Math.ceil(page.total / pageSize)));
    }
  }, [currentPage, pageSize, activeFilter, searchQuery, sortOrder, reportId]);

  const loadDocuments = useCallback(async () => {
    setLoadingDocs(true);
    const request = readPage();
    const sequence = listSequence.current;
    try {
      await request;
    } catch (error) {
      if (sequence === listSequence.current) {
        setListError(describeApiError(error, 'Não foi possível carregar os documentos.'));
        setDocumentPage(null);
      }
    } finally {
      if (sequence === listSequence.current) setLoadingDocs(false);
    }
  }, [readPage]);

  useEffect(() => {
    if (activeTab !== 'upload') return;
    // Agrupa digitação rápida e cancela atualizações de consultas substituídas.
    const timer = window.setTimeout(() => { void loadDocuments(); }, 120);
    return () => { window.clearTimeout(timer); listSequence.current += 1; };
  }, [activeTab, loadDocuments]);

  useEffect(() => {
    if (!hasProcessingDocs || activeTab !== 'upload') return;
    const poller = createDocumentPoller({
      poll: readPage,
      onSuccess: () => { setLoadingDocs(false); },
      onStateChange: (snapshot) => {
        setPollingState(snapshot);
      },
    });

    const onVisibilityChange = () => poller.handleVisibilityChange();
    document.addEventListener('visibilitychange', onVisibilityChange);
    poller.start();

    return () => {
      document.removeEventListener('visibilitychange', onVisibilityChange);
      poller.stop();
      setPollingState(null);
    };
  }, [activeTab, hasProcessingDocs, pollingResetCount, readPage]);

  const handleSaveApiKey = (newKey: string | null) => {
    latestVerifySeqRef.current += 1;
    setVerifyingId(null);
    setActiveReport(null);
    setApiKey(newKey);
    setSessionKey(newKey);
    setCredentialRevision((value) => value + 1);
    dismissToast();
    if (activeTab === 'upload') loadDocuments();
    if (activeTab === 'checklist') loadRules();
    if (activeTab === 'audit') loadAuditLogs();
  };

  // Checagem de Saúde do Backend
  const checkHealthStatus = async () => {
    try {
      setHealthLoading(true);
      const data = await apiService.getHealth();
      setHealth(data);
      setHealthError(false);
    } catch {
      setHealthError(true);
      setHealth(null);
    } finally {
      setHealthLoading(false);
    }
  };

  const handleManualRefreshDocuments = async () => {
    setPollingState(null);
    setPollingResetCount((prev) => prev + 1);
    await loadDocuments();
  };

  useEffect(() => {
    let isMounted = true;

    apiService
      .getHealth()
      .then((data) => {
        if (isMounted) {
          setHealth(data);
          setHealthError(false);
        }
      })
      .catch(() => {
        if (isMounted) {
          setHealthError(true);
          setHealth(null);
        }
      })
      .finally(() => {
        if (isMounted) setHealthLoading(false);
      });

    return () => {
      isMounted = false;
    };
  }, [showToast]);

  const loadRules = async () => {
    try {
      setLoadingRules(true);
      const res = await apiService.getRules();
      setRules(res.rules || []);
      dismissToast();
    } catch (error) {
      setRules([]);
      showToast('error', describeApiError(error, 'Não foi possível carregar o checklist de regras.'));
    } finally {
      setLoadingRules(false);
    }
  };

  const loadAuditLogs = async () => {
    try {
      setLoadingAudit(true);
      const res = await apiService.getAuditTrail();
      setAuditLogs(res.items || []);
      dismissToast();
    } catch (error) {
      setAuditLogs([]);
      showToast('error', describeApiError(error, 'Não foi possível carregar a trilha de auditoria.'));
    } finally {
      setLoadingAudit(false);
    }
  };

  const openReportView = useCallback((report: ComplianceReport) => {
    setActiveReport(report);
    const targetHash = `#/documento/${report.document_id}`;
    if (window.location.hash !== targetHash) {
      window.history.pushState({ reportDocId: report.document_id }, '', targetHash);
    }
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }, []);

  const closeReportView = useCallback(() => {
    latestVerifySeqRef.current += 1;
    setVerifyingId(null);
    setActiveReport(null);
    if (window.location.hash.startsWith('#/documento/')) {
      window.history.replaceState(null, '', window.location.pathname + window.location.search);
    }
  }, []);

  useEffect(() => {
    let mounted = true;
    const syncReportFromHash = async () => {
      const seq = ++latestVerifySeqRef.current;
      const match = window.location.hash.match(/^#\/documento\/([^/]+)$/);
      setActiveReport(null);
      setActiveTab(tabFromHash(window.location.hash));
      if (!match) return;
      setActiveTab('upload');
      try {
        const report = await apiService.getComplianceResults(decodeURIComponent(match[1]));
        if (mounted && seq === latestVerifySeqRef.current) setActiveReport(report);
      } catch (error) {
        if (mounted && seq === latestVerifySeqRef.current) {
          showToast('error', describeApiError(error, 'Não foi possível abrir o laudo.'));
        }
      }
    };

    if (window.location.hash.startsWith('#/documento/')) {
      syncReportFromHash();
    }

    window.addEventListener('popstate', syncReportFromHash);
    return () => {
      mounted = false;
      window.removeEventListener('popstate', syncReportFromHash);
    };
  }, [showToast, sessionKey]);

  useEffect(() => {
    if (activeTab === 'checklist') void loadRules();
    if (activeTab === 'audit') void loadAuditLogs();
    // These loaders refresh when a tab is activated. Credentials trigger a separate reload.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeTab]);

  const handleTabChange = (tab: ActiveTab) => {
    setActiveTab(tab);
    if (activeReport) {
      closeReportView();
    }
    const targetHash = tab === 'upload' ? '#upload' : `#${tab}`;
    if (window.location.hash !== targetHash) window.history.pushState(null, '', targetHash);
  };

  const uploadPdfFile = async (file: File) => {
    if (!file.name.toLowerCase().endsWith('.pdf')) {
      showToast('error', 'Selecione um arquivo no formato PDF.');
      return;
    }

    if (file.size === 0) {
      showToast('error', 'O arquivo PDF selecionado está vazio.');
      return;
    }

    const MAX_PDF_BYTES = 50 * 1024 * 1024;
    if (file.size > MAX_PDF_BYTES) {
      showToast('error', 'O arquivo excede o limite máximo de 50 MB.');
      return;
    }

    try {
      setUploading(true);
      showToast('info', 'Enviando documento para a fila de processamento OCR/IDP...');
      await apiService.uploadDocument(file);
      setPollingResetCount((prev) => prev + 1);
      await loadDocuments();
      showToast(
        'success',
        'Documento recebido e enviado para processamento. O status será atualizado automaticamente.',
        4500,
      );
    } catch (error) {
      showToast('error', describeApiError(error, 'Falha no envio do documento.'));
    } finally {
      setUploading(false);
    }
  };

  const handleFileUpload = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) return;
    try {
      await uploadPdfFile(file);
    } finally {
      // Permite reenviar o mesmo arquivo apos uma falha.
      event.target.value = '';
    }
  };

  const handleVerifyCompliance = async (docId: string, filename: string) => {
    const seq = ++latestVerifySeqRef.current;
    try {
      setVerifyingId(docId);
      dismissToast();
      let report: ComplianceReport;
      try {
        report = await apiService.getComplianceResults(docId);
      } catch (error) {
        if (!isAxiosError(error) || error.response?.status !== 404) throw error;
        report = await apiService.verifyCompliance(docId);
      }
      if (seq === latestVerifySeqRef.current) openReportView(report);
    } catch (error) {
      if (seq !== latestVerifySeqRef.current) return;
      // Sem laudo real nao ha laudo: nunca exibir resultado de conformidade simulado.
      closeReportView();
      showToast(
        'error',
        describeApiError(error, `Não foi possível avaliar a conformidade de ${filename}.`),
      );
    } finally {
      if (seq === latestVerifySeqRef.current) {
        setVerifyingId(null);
      }
    }
  };

  const queueNav = documentPage?.queue;

  return (
    <div className="min-h-screen flex flex-col bg-bndes-bg text-bndes-ink">
      <Header
        activeTab={activeTab}
        onTabChange={handleTabChange}
        health={health}
        healthLoading={healthLoading}
        healthError={healthError}
        onRefreshHealth={checkHealthStatus}
        apiKeyLabel={getApiKeyLabel(sessionKey)}
        onOpenApiKeyModal={() => setApiKeyModalOpen(true)}
      />

      {apiKeyModalOpen && (
        <ApiKeyModal
          isOpen={apiKeyModalOpen}
          currentKey={sessionKey}
          onSave={handleSaveApiKey}
          onClose={() => setApiKeyModalOpen(false)}
        />
      )}

      {/* Conteúdo Principal */}
      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-8">
        {activeTab === 'upload' && (
          <div id="panel-upload" role="tabpanel" aria-labelledby="tab-upload">
            {activeReport ? (
              <div className="space-y-5">
                <div className="flex flex-wrap items-center justify-between gap-3 bg-white px-4 py-3 rounded-md border border-bndes-border shadow-(--shadow-bndes-card)">
                  <button
                    type="button"
                    onClick={closeReportView}
                    className="inline-flex items-center space-x-2 px-3.5 py-2 rounded text-xs font-semibold text-bndes-blue bg-bndes-blue-tint hover:bg-[#DCEAF7] border border-bndes-blue-border transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bndes-blue-2"
                  >
                    <ArrowLeft className="w-4 h-4" aria-hidden="true" />
                    <span>Voltar para a Lista de Documentos</span>
                  </button>

                  <div className="flex flex-wrap items-center gap-3">
                    {queueNav && queueNav.total > 0 && (
                      <div className="flex items-center space-x-1.5" role="group" aria-label="Navegação na fila de revisão">
                        <button
                          type="button"
                          onClick={() => {
                            if (queueNav.previous_doc) {
                              handleVerifyCompliance(
                                queueNav.previous_doc.id,
                                queueNav.previous_doc.original_filename,
                              );
                            }
                          }}
                          disabled={!queueNav.previous_doc || verifyingId !== null}
                          title={
                            queueNav.previous_doc
                              ? `Abrir anterior: ${queueNav.previous_doc.original_filename}`
                              : 'Primeiro documento da fila'
                          }
                          className="inline-flex items-center space-x-1 px-2.5 py-1.5 rounded border border-bndes-border-strong bg-white text-bndes-blue text-xs font-semibold hover:bg-bndes-blue-tint disabled:opacity-45 disabled:cursor-not-allowed transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bndes-blue-2"
                        >
                          <ChevronLeft className="w-3.5 h-3.5" aria-hidden="true" />
                          <span>Anterior</span>
                        </button>

                        <span className="px-2 text-xs font-medium text-bndes-ink-secondary">
                          {verifyingId ? (
                            <span className="inline-flex items-center space-x-1 text-bndes-blue">
                              <RefreshCw className="w-3.5 h-3.5 animate-spin motion-reduce:animate-none" aria-hidden="true" />
                              <span>Carregando...</span>
                            </span>
                          ) : queueNav.current_index >= 0 ? (
                            <span>
                              Fila: <strong>{queueNav.current_index + 1}</strong> de{' '}
                              <strong>{queueNav.total}</strong>
                            </span>
                          ) : (
                            <span>Fora do filtro ({queueNav.total} na fila)</span>
                          )}
                        </span>

                        <button
                          type="button"
                          onClick={() => {
                            if (queueNav.next_doc) {
                              handleVerifyCompliance(
                                queueNav.next_doc.id,
                                queueNav.next_doc.original_filename,
                              );
                            }
                          }}
                          disabled={!queueNav.next_doc || verifyingId !== null}
                          title={
                            queueNav.next_doc
                              ? `Abrir próximo: ${queueNav.next_doc.original_filename}`
                              : 'Último documento da fila'
                          }
                          className="inline-flex items-center space-x-1 px-2.5 py-1.5 rounded border border-bndes-border-strong bg-white text-bndes-blue text-xs font-semibold hover:bg-bndes-blue-tint disabled:opacity-45 disabled:cursor-not-allowed transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bndes-blue-2"
                        >
                          <span>Próximo da Fila</span>
                          <ChevronRight className="w-3.5 h-3.5" aria-hidden="true" />
                        </button>
                      </div>
                    )}

                    <nav aria-label="Localização atual" className="hidden sm:flex text-xs text-bndes-ink-secondary items-center space-x-1.5 border-l border-bndes-border pl-3">
                      <button
                        type="button"
                        onClick={closeReportView}
                        className="hover:text-bndes-blue hover:underline cursor-pointer font-medium"
                      >
                        Documentos
                      </button>
                      <span>/</span>
                      <span className="font-semibold text-bndes-blue">Resultado da Avaliação</span>
                    </nav>
                  </div>
                </div>

                <ComplianceReportPanel
                  key={activeReport.document_id}
                  report={activeReport}
                  apiKeyLabel={getApiKeyLabel(sessionKey)}
                  onOpenApiKeyModal={() => setApiKeyModalOpen(true)}
                  onReviewStateChanged={loadDocuments}
                />
              </div>
            ) : (
              <DocumentUploadTab
                page={documentPage}
                error={listError}
                loadingDocs={loadingDocs}
                uploading={uploading}
                verifyingId={verifyingId}
                apiKeyLabel={getApiKeyLabel(sessionKey)}
                pollingState={hasProcessingDocs ? pollingState : null}
                activeFilter={activeFilter}
                searchQuery={searchQuery}
                sortOrder={sortOrder}
                pageSize={pageSize}
                currentPage={currentPage}
                onFilterChange={setActiveFilter}
                onSearchChange={setSearchQuery}
                onSortOrderChange={setSortOrder}
                onPageSizeChange={setPageSize}
                onPageChange={setCurrentPage}
                onFileUpload={handleFileUpload}
                onFileDrop={uploadPdfFile}
                onRefreshDocuments={handleManualRefreshDocuments}
                onVerifyCompliance={handleVerifyCompliance}
                onOpenApiKeyModal={() => setApiKeyModalOpen(true)}
              />
            )}
          </div>
        )}

        {activeTab === 'checklist' && (
          <div id="panel-checklist" role="tabpanel" aria-labelledby="tab-checklist">
            <ChecklistTab
              rules={rules}
              loadingRules={loadingRules}
              onRefreshRules={loadRules}
            />
          </div>
        )}

        {activeTab === 'alerts' && (
          <div id="panel-alerts" role="tabpanel" aria-labelledby="tab-alerts">
            <PortfolioAlertsPanel key={credentialRevision} />
          </div>
        )}

        {activeTab === 'government' && (
          <div id="panel-government" role="tabpanel" aria-labelledby="tab-government">
            <GovernmentTab key={credentialRevision} credentialRevision={credentialRevision} />
          </div>
        )}

        {activeTab === 'analytics' && (
          <div id="panel-analytics" role="tabpanel" aria-labelledby="tab-analytics">
            <AnalyticsTab credentialRevision={credentialRevision} />
          </div>
        )}

        {activeTab === 'audit' && (
          <div id="panel-audit" role="tabpanel" aria-labelledby="tab-audit">
            <AuditTrailTab
              auditLogs={auditLogs}
              loadingAudit={loadingAudit}
              onRefreshAudit={loadAuditLogs}
            />
          </div>
        )}
      </main>

      <Footer />

      {/* Toast flutuante no canto superior direito */}
      {toast && (
        <div
          key={toast.id}
          role={toast.tone === 'error' ? 'alert' : 'status'}
          aria-live={toast.tone === 'error' ? 'assertive' : 'polite'}
          className={`toast-enter fixed top-5 right-5 z-50 max-w-md w-[calc(100%-2.5rem)] p-4 rounded-md border border-l-4 text-sm flex items-start justify-between gap-3 shadow-(--shadow-bndes-elevated) ${
            toast.tone === 'error'
              ? 'bg-bndes-orange-tint border-bndes-orange-border border-l-bndes-orange text-bndes-orange-ink'
              : toast.tone === 'info'
                ? 'bg-bndes-blue-tint border-bndes-blue-border border-l-bndes-blue text-bndes-blue'
                : 'bg-bndes-green-tint border-bndes-green-border border-l-bndes-green text-bndes-green-ink'
          }`}
        >
          <div className="flex items-start space-x-2.5 min-w-0">
            {toast.tone === 'error' ? (
              <XCircle className="w-5 h-5 text-bndes-orange shrink-0 mt-0.5" aria-hidden="true" />
            ) : toast.tone === 'info' ? (
              <Info className="w-5 h-5 text-bndes-blue shrink-0 mt-0.5" aria-hidden="true" />
            ) : (
              <CheckCircle2 className="w-5 h-5 text-bndes-green shrink-0 mt-0.5" aria-hidden="true" />
            )}
            <span className="font-medium leading-snug">{toast.message}</span>
          </div>
          <button
            type="button"
            onClick={dismissToast}
            className="opacity-75 hover:opacity-100 p-1 rounded transition-opacity cursor-pointer shrink-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bndes-blue-2"
            title="Fechar aviso"
            aria-label="Fechar aviso"
          >
            <X className="w-4 h-4" aria-hidden="true" />
          </button>
        </div>
      )}
    </div>
  );
}
