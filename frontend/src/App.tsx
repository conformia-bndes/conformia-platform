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
  DocumentItem,
  ComplianceRule,
  ComplianceReport,
  AuditLogItem,
  ReviewState,
} from './services/api';
import {
  describeApiError,
  DocumentFilter,
  DocumentSortOrder,
  filterDocuments,
  getReviewQueueNavigation,
  sortDocuments,
} from './services/presentation';
import { createDocumentPoller, PollingSnapshot } from './services/polling';
import { Header, ActiveTab } from './components/Header';
import { Footer } from './components/Footer';
import { DocumentUploadTab } from './components/DocumentUploadTab';
import { ComplianceReportPanel } from './components/ComplianceReportPanel';
import { ChecklistTab } from './components/ChecklistTab';
import { AuditTrailTab } from './components/AuditTrailTab';
import { ApiKeyModal } from './components/ApiKeyModal';

async function fetchReviewStatesMap(items: DocumentItem[]): Promise<Record<string, ReviewState>> {
  const completedIds = items
    .filter((doc) => doc.status === 'COMPLETED')
    .map((doc) => doc.id);
  if (completedIds.length === 0) return {};

  const results = await Promise.allSettled(
    completedIds.map((id) => apiService.getReviewState(id)),
  );
  const byId: Record<string, ReviewState> = {};
  results.forEach((res, idx) => {
    if (res.status === 'fulfilled') {
      byId[completedIds[idx]] = res.value.state;
    }
  });
  return byId;
}

export default function App() {
  const [activeTab, setActiveTab] = useState<ActiveTab>('upload');
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthLoading, setHealthLoading] = useState<boolean>(true);
  const [healthError, setHealthError] = useState<boolean>(false);

  // Estados dos Módulos
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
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

  const hasProcessingDocs = documents.some(
    (doc) => doc.status === 'PENDING' || doc.status === 'PROCESSING',
  );

  useEffect(() => {
    if (!hasProcessingDocs) return;

    const poller = createDocumentPoller({
      poll: () => apiService.listDocuments(),
      onSuccess: (res) => {
        const items = res.items || [];
        setDocuments(items);
        void fetchReviewStatesMap(items).then((byId) => {
          if (Object.keys(byId).length === 0) return;
          setDocuments((prev) =>
            prev.map((doc) => (byId[doc.id] ? { ...doc, review_state: byId[doc.id] } : doc)),
          );
        });
      },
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
  }, [hasProcessingDocs, pollingResetCount]);

  const handleSaveApiKey = (newKey: string | null) => {
    setApiKey(newKey);
    setSessionKey(newKey);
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

  const applyReviewStates = useCallback((items: DocumentItem[]) => {
    void fetchReviewStatesMap(items).then((byId) => {
      if (Object.keys(byId).length === 0) return;
      setDocuments((prev) =>
        prev.map((doc) => (byId[doc.id] ? { ...doc, review_state: byId[doc.id] } : doc)),
      );
    });
  }, []);

  const loadDocuments = async () => {
    try {
      setLoadingDocs(true);
      const res = await apiService.listDocuments();
      const items = res.items || [];
      setDocuments(items);
      dismissToast();
      applyReviewStates(items);
    } catch (error) {
      showToast('error', describeApiError(error, 'Não foi possível carregar os documentos.'));
    } finally {
      setLoadingDocs(false);
    }
  };

  const handleManualRefreshDocuments = async () => {
    setPollingState(null);
    setPollingResetCount((prev) => prev + 1);
    await loadDocuments();
  };

  const refreshDocumentsSilent = useCallback(() => {
    apiService
      .listDocuments()
      .then((res) => {
        const items = res.items || [];
        setDocuments(items);
        void fetchReviewStatesMap(items).then((byId) => {
          if (Object.keys(byId).length === 0) return;
          setDocuments((prev) =>
            prev.map((doc) => (byId[doc.id] ? { ...doc, review_state: byId[doc.id] } : doc)),
          );
        });
      })
      .catch(() => {
        // Atualizacao silenciosa apos mudanca de revisao.
      });
  }, []);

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

    apiService
      .listDocuments()
      .then((res) => {
        if (isMounted) {
          const items = res.items || [];
          setDocuments(items);
          void fetchReviewStatesMap(items).then((byId) => {
            if (!isMounted || Object.keys(byId).length === 0) return;
            setDocuments((prev) =>
              prev.map((doc) => (byId[doc.id] ? { ...doc, review_state: byId[doc.id] } : doc)),
            );
          });
        }
      })
      .catch((error) => {
        if (isMounted) {
          showToast('error', describeApiError(error, 'Não foi possível carregar os documentos.'));
        }
      })
      .finally(() => {
        if (isMounted) setLoadingDocs(false);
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
    setActiveReport(null);
    if (window.location.hash.startsWith('#/documento/')) {
      window.history.replaceState(null, '', window.location.pathname + window.location.search);
    }
  }, []);

  useEffect(() => {
    const syncReportFromHash = () => {
      const match = window.location.hash.match(/^#\/documento\/([^/]+)$/);
      if (!match) {
        setActiveReport(null);
        return;
      }
      const docId = decodeURIComponent(match[1]);
      setActiveTab('upload');
      apiService
        .getComplianceResults(docId)
        .then((savedReport) => {
          setActiveReport(savedReport);
        })
        .catch(() => {
          setActiveReport(null);
        });
    };

    if (window.location.hash.startsWith('#/documento/')) {
      syncReportFromHash();
    }

    window.addEventListener('popstate', syncReportFromHash);
    return () => {
      window.removeEventListener('popstate', syncReportFromHash);
    };
  }, []);

  const handleTabChange = (tab: ActiveTab) => {
    setActiveTab(tab);
    if (activeReport) {
      closeReportView();
    }
    if (tab === 'upload') loadDocuments();
    if (tab === 'checklist') loadRules();
    if (tab === 'audit') loadAuditLogs();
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
      const report = await apiService.verifyCompliance(docId);
      if (seq !== latestVerifySeqRef.current) return;
      openReportView(report);
    } catch (error) {
      if (seq !== latestVerifySeqRef.current) return;
      if (isAxiosError(error) && error.response?.status === 409) {
        try {
          const savedReport = await apiService.getComplianceResults(docId);
          if (seq !== latestVerifySeqRef.current) return;
          openReportView({
            ...savedReport,
            document_filename: savedReport.document_filename || filename,
            document_type: savedReport.document_type ?? null,
          });
          showToast(
            'info',
            'Este documento já possui revisão humana registrada; exibindo o laudo oficial vigente (reavaliação bloqueada).',
            5000,
          );
          return;
        } catch (fallbackError) {
          if (seq !== latestVerifySeqRef.current) return;
          closeReportView();
          showToast(
            'error',
            describeApiError(
              fallbackError,
              `Não foi possível carregar o laudo salvo de ${filename}.`,
            ),
          );
          return;
        }
      }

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

  const queueDocuments = sortDocuments(
    filterDocuments(documents, activeFilter, searchQuery),
    sortOrder,
  );
  const queueNav = activeReport
    ? getReviewQueueNavigation(queueDocuments, activeReport.document_id)
    : null;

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
                            if (queueNav.previousDoc) {
                              handleVerifyCompliance(
                                queueNav.previousDoc.id,
                                queueNav.previousDoc.original_filename,
                              );
                            }
                          }}
                          disabled={!queueNav.previousDoc || verifyingId !== null}
                          title={
                            queueNav.previousDoc
                              ? `Abrir anterior: ${queueNav.previousDoc.original_filename}`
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
                          ) : queueNav.currentIndex >= 0 ? (
                            <span>
                              Fila: <strong>{queueNav.currentIndex + 1}</strong> de{' '}
                              <strong>{queueNav.total}</strong>
                            </span>
                          ) : (
                            <span>Fora do filtro ({queueNav.total} na fila)</span>
                          )}
                        </span>

                        <button
                          type="button"
                          onClick={() => {
                            if (queueNav.nextDoc) {
                              handleVerifyCompliance(
                                queueNav.nextDoc.id,
                                queueNav.nextDoc.original_filename,
                              );
                            }
                          }}
                          disabled={!queueNav.nextDoc || verifyingId !== null}
                          title={
                            queueNav.nextDoc
                              ? `Abrir próximo: ${queueNav.nextDoc.original_filename}`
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
                  onReviewStateChanged={refreshDocumentsSilent}
                  onClose={closeReportView}
                />
              </div>
            ) : (
              <DocumentUploadTab
                documents={documents}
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
