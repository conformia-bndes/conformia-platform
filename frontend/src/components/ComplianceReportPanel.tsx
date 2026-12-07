import { lazy, Suspense, useEffect, useState, useCallback, useRef } from 'react';
import {
  CheckCircle2,
  XCircle,
  AlertTriangle,
  MinusCircle,
  ChevronDown,
  ChevronUp,
  Quote,
  FileText,
} from 'lucide-react';
import {
  apiService,
  ComplianceReport,
  ExtractionResult,
  ReviewStateResponse,
} from '../services/api';
import {
  describeApiError,
  extractRuleCitations,
  formatRuleEvidenceEntries,
  presentDocumentType,
  presentReviewSummary,
  presentStatus,
  StatusTone,
  TONE_CLASSES,
} from '../services/presentation';
import { createDocumentPoller } from '../services/polling';
import { buildMakerCheckerView, evaluationKindOfCheck } from '../services/harness';
import { PageEvidencesSection } from './PageEvidencesSection';
import { HumanReviewPanel } from './HumanReviewPanel';
import { EvaluationKindBadge } from './EvaluationKindBadge';
import { MakerCheckerPanel } from './MakerCheckerPanel';

const LazyPdfViewerPanel = lazy(() =>
  import('./PdfViewerPanel').then((mod) => ({ default: mod.PdfViewerPanel })),
);

interface ComplianceReportPanelProps {
  report: ComplianceReport;
  apiKeyLabel: string | null;
  onReviewStateChanged?: () => void;
}

function renderRuleEvidenceSummary(
  evidence: Record<string, unknown> | null | undefined,
  status: string,
  onOpenPdfPage?: (page: number, highlightText?: string) => void,
) {
  const citations = extractRuleCitations(evidence);
  const entries = formatRuleEvidenceEntries(evidence);

  return (
    <div className="mt-2 space-y-2">
      {citations.length > 0 ? (
        <div className="space-y-1.5">
          {citations.map((citation, idx) => (
            <div
              key={`${citation.page ?? 'sem-pagina'}-${idx}`}
              className="flex items-start justify-between gap-2 rounded border border-bndes-border bg-bndes-bg px-2.5 py-1.5"
            >
              <div className="flex items-start gap-1.5 min-w-0">
                <Quote className="w-3.5 h-3.5 text-bndes-blue mt-0.5 shrink-0" aria-hidden="true" />
                <p className="text-[11px] font-mono text-bndes-ink break-words">{citation.text}</p>
              </div>
              {citation.page !== null && onOpenPdfPage ? (
                <button
                  type="button"
                  onClick={() => onOpenPdfPage(citation.page!, citation.text)}
                  title={`Abrir PDF na página ${citation.page} e destacar trecho`}
                  className="shrink-0 text-[10px] font-semibold px-1.5 py-0.5 rounded bg-bndes-blue-tint text-bndes-blue border border-bndes-blue-border hover:bg-[#DCEAF7] transition-colors cursor-pointer"
                >
                  Pág. {citation.page}
                </button>
              ) : (
                <span className="shrink-0 text-[10px] font-semibold px-1.5 py-0.5 rounded bg-bndes-blue-tint text-bndes-blue border border-bndes-blue-border">
                  {citation.page !== null ? `Pág. ${citation.page}` : 'Página não informada'}
                </span>
              )}
            </div>
          ))}
        </div>
      ) : (
        status !== 'NOT_APPLICABLE' && (
          <p className="text-[11px] italic text-bndes-ink-muted">
            Nenhuma citação literal localizada no documento para esta regra.
          </p>
        )
      )}

      {entries.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {entries.map((entry) => (
            <span
              key={entry.key}
              className="inline-flex items-center px-2 py-0.5 rounded bg-bndes-surface-muted border border-bndes-border text-[11px] font-mono text-bndes-ink-secondary"
            >
              {entry.label}: {entry.displayValue}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

export function ComplianceReportPanel({
  report,
  apiKeyLabel,
  onReviewStateChanged,
}: ComplianceReportPanelProps) {
  const [extraction, setExtraction] = useState<ExtractionResult | null | undefined>(undefined);
  const [loadingExtraction, setLoadingExtraction] = useState<boolean>(true);
  const [extractionError, setExtractionError] = useState<string | null>(null);

  const [reviewState, setReviewState] = useState<ReviewStateResponse | null>(null);
  const [loadingReview, setLoadingReview] = useState<boolean>(true);
  const [reviewError, setReviewError] = useState<string | null>(null);
  const [checksExpanded, setChecksExpanded] = useState<boolean>(true);
  const [pdfOpen, setPdfOpen] = useState<boolean>(false);
  const [pdfExpanded, setPdfExpanded] = useState<boolean>(false);
  const [pdfTargetPage, setPdfTargetPage] = useState<number>(1);
  const [pdfHighlightText, setPdfHighlightText] = useState<string | null>(null);
  const [widePdfLayout, setWidePdfLayout] = useState(
    () => typeof window !== 'undefined' && window.matchMedia('(min-width: 1280px)').matches,
  );
  const pdfOverlayRef = useRef<HTMLDivElement>(null);
  const pdfToggleRef = useRef<HTMLButtonElement>(null);
  const pdfIsModal = pdfOpen && (pdfExpanded || !widePdfLayout);
  useEffect(() => {
    const media = window.matchMedia('(min-width: 1280px)');
    const updateLayout = () => setWidePdfLayout(media.matches);
    media.addEventListener('change', updateLayout);
    return () => media.removeEventListener('change', updateLayout);
  }, []);
  useEffect(() => {
    if (!pdfIsModal) return;
    const overlay = pdfOverlayRef.current;
    if (!overlay) return;
    const previousFocus = document.activeElement;
    const fallbackFocus = pdfToggleRef.current;
    overlay.focus();
    return () => {
      if (previousFocus instanceof HTMLElement && previousFocus.isConnected) previousFocus.focus();
      else fallbackFocus?.focus();
    };
  }, [pdfIsModal]);

  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);

  const downloadReport = async () => {
    setExporting(true);
    setExportError(null);
    try {
      const blob = await apiService.getReportPdf(report.document_id);
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = `laudo-${report.document_id}.pdf`;
      document.body.append(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (error) {
      setExportError(describeApiError(error, 'Não foi possível baixar o laudo em PDF.'));
    } finally {
      setExporting(false);
    }
  };

  const handleOpenPdfPage = useCallback((page: number, highlightText?: string) => {
    setPdfTargetPage(Math.max(1, page));
    setPdfHighlightText(highlightText ?? null);
    setPdfOpen(true);
  }, []);

  const loadReviewState = useCallback(async () => {
    try {
      setLoadingReview(true);
      setReviewError(null);
      const data = await apiService.getReviewState(report.document_id);
      setReviewState(data);
      onReviewStateChanged?.();
    } catch (error) {
      setReviewState(null);
      setReviewError(describeApiError(error, 'Não foi possível carregar o estado da revisão humana.'));
    } finally {
      setLoadingReview(false);
    }
  }, [report.document_id, onReviewStateChanged]);

  const isPendingCheck = reviewState?.state === 'PENDING_CHECK';

  useEffect(() => {
    if (!isPendingCheck) return;

    const poller = createDocumentPoller(
      {
        poll: () => apiService.getReviewState(report.document_id),
        onSuccess: (data) => {
          setReviewState(data);
          if (data.state !== 'PENDING_CHECK') {
            onReviewStateChanged?.();
          }
        },
        onStateChange: () => {
          // Estado de polling silencioso para atualizacao da revisao entre analistas.
        },
      },
      { baseDelayMs: 4000, backoffFactor: 2, maxDelayMs: 30000, maxAttempts: 20 },
    );

    const onVisibilityChange = () => poller.handleVisibilityChange();
    document.addEventListener('visibilitychange', onVisibilityChange);
    poller.start();

    return () => {
      document.removeEventListener('visibilitychange', onVisibilityChange);
      poller.stop();
    };
  }, [isPendingCheck, report.document_id, onReviewStateChanged]);

  useEffect(() => {
    let isMounted = true;

    apiService
      .getProcessingStatus(report.document_id)
      .then((res) => {
        if (isMounted) {
          setExtraction(res.extraction ?? null);
          setExtractionError(null);
        }
      })
      .catch((error) => {
        if (isMounted) {
          setExtraction(null);
          setExtractionError(
            describeApiError(error, 'Não foi possível carregar as evidências por página.'),
          );
        }
      })
      .finally(() => {
        if (isMounted) setLoadingExtraction(false);
      });

    apiService
      .getReviewState(report.document_id)
      .then((data) => {
        if (isMounted) {
          setReviewState(data);
          setReviewError(null);
        }
      })
      .catch((error) => {
        if (isMounted) {
          setReviewState(null);
          setReviewError(
            describeApiError(error, 'Não foi possível carregar o estado da revisão humana.'),
          );
        }
      })
      .finally(() => {
        if (isMounted) setLoadingReview(false);
      });

    return () => {
      isMounted = false;
    };
  }, [report.document_id]);

  return (
    <div className={pdfOpen && !pdfExpanded ? 'grid grid-cols-1 xl:grid-cols-12 gap-6 items-start' : ''}>
      <div
        className={`bg-white rounded-md shadow-(--shadow-bndes-elevated) border border-bndes-border border-t-[3px] border-t-bndes-blue p-6 space-y-6 ${
          pdfOpen && !pdfExpanded ? 'xl:col-span-7' : ''
        }`}
      >
        <div className="flex flex-wrap justify-between items-start gap-3 border-b border-bndes-border pb-4">
          <div>
            <span className="text-xs font-bold uppercase tracking-wider text-bndes-ink-muted">
              Resultado da Avaliação
            </span>
            <h3 className="text-lg font-bold text-bndes-blue flex items-center space-x-2 mt-1">
              <span>Laudo de Conformidade: {report.document_filename}</span>
            </h3>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button type="button" onClick={downloadReport} disabled={exporting}
              className="rounded border border-bndes-blue px-3 py-1.5 text-xs font-semibold text-bndes-blue focus-visible:ring-2 disabled:opacity-50">
              {exporting ? 'Preparando laudo...' : 'Exportar laudo (PDF)'}
            </button>
            {exportError && <p role="alert" className="text-sm text-bndes-orange-ink">{exportError}</p>}
            <button
              type="button"
              ref={pdfToggleRef}
              onClick={() => setPdfOpen((prev) => !prev)}
              aria-pressed={pdfOpen}
              className={`inline-flex items-center space-x-1.5 px-3 py-1.5 rounded border text-xs font-semibold transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bndes-blue-2 ${
                pdfOpen
                  ? 'bg-bndes-blue text-white border-bndes-blue'
                  : 'bg-bndes-blue-tint text-bndes-blue border-bndes-blue-border hover:bg-[#DCEAF7]'
              }`}
            >
              <FileText className="w-3.5 h-3.5" aria-hidden="true" />
              <span>{pdfOpen ? 'Ocultar PDF' : 'Visualizar PDF'}</span>
            </button>
            <span
              className={`px-3 py-1 rounded text-xs font-bold uppercase tracking-wider ${
                TONE_CLASSES[presentStatus(report.overall_status).tone]
              }`}
            >
              {presentStatus(report.overall_status).label}
            </span>
            {reviewState && (
              <span
                className={`px-3 py-1 rounded text-xs font-bold uppercase tracking-wider ${
                  TONE_CLASSES[
                    presentReviewSummary(reviewState.state, reviewState.final_decision).tone
                  ]
                }`}
              >
                {presentReviewSummary(reviewState.state, reviewState.final_decision).label}
              </span>
            )}
          </div>
        </div>

      {/* Resumo com Métricas */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="p-4 rounded-md bg-bndes-bg border border-bndes-border">
          <p className="text-xs text-bndes-ink-secondary font-medium">Score de Conformidade</p>
          <p
            className={`text-2xl font-bold mt-1 ${
              (
                {
                  success: 'text-bndes-green-ink',
                  danger: 'text-bndes-orange-ink',
                  warning: 'text-bndes-ochre-ink',
                  neutral: 'text-bndes-ink-secondary',
                } as Record<StatusTone, string>
              )[presentStatus(report.overall_status).tone]
            }`}
          >
            {(report.compliance_score * 100).toFixed(0)}%
          </p>
        </div>
        <div className="p-4 rounded-md bg-bndes-bg border border-bndes-border">
          <p className="text-xs text-bndes-ink-secondary font-medium">Regras Conformes / Aplicáveis</p>
          <p className="text-2xl font-bold text-bndes-blue mt-1">
            {report.compliant_rules} / {report.evaluated_rules}
          </p>
        </div>
        <div className="p-4 rounded-md bg-bndes-bg border border-bndes-border">
          <p className="text-xs text-bndes-ink-secondary font-medium">Tipologia Identificada</p>
          <p className="text-sm font-semibold text-bndes-ink mt-2">
            {presentDocumentType(report.document_type ?? extraction?.document_type)}
          </p>
        </div>
      </div>

      {/* Itens Verificados */}
      <div className="space-y-3">
        <button
          type="button"
          onClick={() => setChecksExpanded((prev) => !prev)}
          aria-expanded={checksExpanded}
          aria-controls="report-checks-list"
          className="w-full flex items-center justify-between gap-2 text-left py-1.5 px-2 -mx-2 rounded hover:bg-bndes-surface-muted/70 transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bndes-blue-2"
        >
          <span className="text-sm font-bold text-bndes-blue">
            Detalhamento dos Critérios BNDES ({report.checks.length})
          </span>
          <span className="inline-flex items-center space-x-1 text-xs font-semibold text-bndes-ink-secondary">
            <span>{checksExpanded ? 'Recolher' : 'Expandir'}</span>
            {checksExpanded ? (
              <ChevronUp className="w-4 h-4" aria-hidden="true" />
            ) : (
              <ChevronDown className="w-4 h-4" aria-hidden="true" />
            )}
          </span>
        </button>

        {checksExpanded && (
          <div
            id="report-checks-list"
            className="divide-y divide-bndes-border border border-bndes-border rounded-md overflow-hidden"
          >
            {report.checks.map((c) => (
            <div
              key={c.rule_id}
              className="p-4 flex items-start justify-between gap-4 bg-white hover:bg-bndes-bg/70 transition-colors"
            >
              <div className="space-y-1 min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-xs font-mono font-bold text-bndes-blue">{c.rule_id}</span>
                  <span className="text-sm font-semibold text-bndes-ink">{c.rule_title}</span>
                  <span className="text-[10px] px-2 py-0.5 rounded bg-bndes-surface-muted border border-bndes-border font-semibold text-bndes-ink-secondary uppercase">
                    {c.category}
                  </span>
                  <EvaluationKindBadge kind={evaluationKindOfCheck(c.checker_type)} />
                </div>
                {/* Hibrido: findings carrega o texto livre do Maker; a linha mostra so a justificativa calculada. */}
                {c.checker_type === 'MAKER_CHECKER' ? (
                  buildMakerCheckerView(c).decision.reasons.length > 0 && (
                    <p className="text-xs text-bndes-ink-secondary">
                      {buildMakerCheckerView(c).decision.reasons.join('. ')}
                    </p>
                  )
                ) : (
                  <p className="text-xs text-bndes-ink-secondary">{c.findings}</p>
                )}
                {renderRuleEvidenceSummary(c.evidence, c.status, handleOpenPdfPage)}
              </div>
              <div className="flex items-center space-x-2 shrink-0">
                <span
                  className={`flex items-center text-xs font-semibold px-2.5 py-1 rounded space-x-1 ${
                    TONE_CLASSES[presentStatus(c.status).tone]
                  }`}
                >
                  {c.status === 'COMPLIANT' ? (
                    <CheckCircle2 className="w-4 h-4" aria-hidden="true" />
                  ) : c.status === 'NON_COMPLIANT' ? (
                    <XCircle className="w-4 h-4" aria-hidden="true" />
                  ) : c.status === 'MANUAL_REVIEW_REQUIRED' ? (
                    <AlertTriangle className="w-4 h-4" aria-hidden="true" />
                  ) : (
                    <MinusCircle className="w-4 h-4" aria-hidden="true" />
                  )}
                  <span>{presentStatus(c.status).label}</span>
                </span>
              </div>
              </div>
            ))}
          </div>
        )}

        <MakerCheckerPanel checks={report.checks} />
      </div>

      {/* Evidências e Campos Extraídos por Página */}
      <PageEvidencesSection
        extraction={extraction}
        loading={loadingExtraction}
        error={extractionError}
        onOpenPdfPage={handleOpenPdfPage}
      />

      {/* Painel de Revisão Humana (Maker-Checker) */}
      <HumanReviewPanel
        key={report.document_id}
        documentId={report.document_id}
        overallStatus={report.overall_status}
        reviewState={reviewState}
        loading={loadingReview}
        loadError={reviewError}
        apiKeyLabel={apiKeyLabel}
        onReviewUpdated={loadReviewState}
        onRefreshReview={loadReviewState}
      />
      </div>

      {pdfOpen && (
        <div
          ref={pdfOverlayRef}
          role={pdfIsModal ? 'dialog' : undefined}
          aria-modal={pdfIsModal || undefined}
          aria-label={pdfIsModal ? 'Visualizador do PDF original' : undefined}
          tabIndex={pdfIsModal ? -1 : undefined}
          onKeyDown={(event) => {
            if (!pdfIsModal) return;
            if (event.key === 'Escape') {
              event.preventDefault();
              if (!widePdfLayout) setPdfOpen(false);
              setPdfExpanded(false);
              return;
            }
            if (event.key !== 'Tab') return;
            const focusable = Array.from(event.currentTarget.querySelectorAll<HTMLElement>(
              'button:not(:disabled), a[href], input:not(:disabled), [tabindex="0"]',
            )).filter((element) => element.getClientRects().length > 0);
            const first = focusable[0];
            const last = focusable[focusable.length - 1];
            const active = document.activeElement;
            if (!first || !last || active === event.currentTarget || (event.shiftKey ? active === first : active === last)) {
              event.preventDefault();
              (event.shiftKey ? last : first)?.focus();
            }
          }}
          className={
            pdfExpanded
              ? 'fixed inset-0 z-50 bg-bndes-ink/60 p-3 sm:p-6 flex flex-col justify-center'
              : 'fixed inset-0 z-50 bg-bndes-ink/60 p-3 sm:p-6 flex flex-col justify-center xl:block xl:static xl:inset-auto xl:z-auto xl:bg-transparent xl:p-0 xl:col-span-5'
          }
          onClick={(e) => {
            if (e.target === e.currentTarget) {
              setPdfOpen(false);
              setPdfExpanded(false);
            }
          }}
        >
          <Suspense
            fallback={
              <div className="bg-white rounded-md border border-bndes-border p-8 text-center text-xs text-bndes-ink-secondary">
                Carregando visualizador de PDF...
              </div>
            }
          >
            <LazyPdfViewerPanel
              key={report.document_id}
              documentId={report.document_id}
              filename={report.document_filename}
              page={pdfTargetPage}
              highlightText={pdfHighlightText}
              isExpanded={pdfExpanded}
              onToggleExpand={() => setPdfExpanded((prev) => !prev)}
              onPageChange={(nextPage) => {
                setPdfTargetPage(nextPage);
                setPdfHighlightText(null);
              }}
              onClose={() => {
                setPdfOpen(false);
                setPdfExpanded(false);
              }}
            />
          </Suspense>
        </div>
      )}
    </div>
  );
}
