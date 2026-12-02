import { useEffect, useRef, useState } from 'react';
import * as pdfjsLib from 'pdfjs-dist';
import pdfWorkerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url';
import type { PDFDocumentProxy, RenderTask } from 'pdfjs-dist';
import {
  FileText,
  X,
  RefreshCw,
  AlertTriangle,
  ChevronLeft,
  ChevronRight,
  ZoomIn,
  ZoomOut,
  Highlighter,
  Maximize2,
  Minimize2,
} from 'lucide-react';
import { apiService } from '../services/api';
import { describeApiError } from '../services/presentation';
import { findMatchingPdfTextItems, PdfTextBox } from '../services/pdfHighlight';

pdfjsLib.GlobalWorkerOptions.workerSrc = pdfWorkerUrl;

interface HighlightRect {
  left: number;
  top: number;
  width: number;
  height: number;
}

interface PdfViewerPanelProps {
  documentId: string;
  filename: string;
  page: number;
  highlightText?: string | null;
  isExpanded?: boolean;
  onToggleExpand?: () => void;
  onPageChange: (page: number) => void;
  onClose: () => void;
}

export function PdfViewerPanel({
  documentId,
  filename,
  page,
  highlightText,
  isExpanded = false,
  onToggleExpand,
  onPageChange,
  onClose,
}: PdfViewerPanelProps) {
  const [pdfDoc, setPdfDoc] = useState<PDFDocumentProxy | null>(null);
  const [numPages, setNumPages] = useState<number>(0);
  const [zoom, setZoom] = useState<number>(1.05);
  const [loadingDoc, setLoadingDoc] = useState<boolean>(true);
  const [renderingPage, setRenderingPage] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [highlights, setHighlights] = useState<HighlightRect[]>([]);
  const [readablePage, setReadablePage] = useState<{ page: number; text: string } | null>(null);

  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const firstHighlightRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    let isMounted = true;
    let loadingTask: pdfjsLib.PDFDocumentLoadingTask | null = null;

    apiService
      .getDocumentFileBlob(documentId)
      .then(async (blob) => {
        const buffer = await blob.arrayBuffer();
        if (!isMounted) return;
        loadingTask = pdfjsLib.getDocument({ data: new Uint8Array(buffer) });
        const doc = await loadingTask.promise;
        if (!isMounted) {
          void loadingTask.destroy();
          return;
        }
        setPdfDoc(doc);
        setNumPages(doc.numPages);
        setError(null);
      })
      .catch((err) => {
        if (!isMounted) return;
        setError(describeApiError(err, 'Não foi possível carregar o PDF original.'));
      })
      .finally(() => {
        if (isMounted) setLoadingDoc(false);
      });

    return () => {
      isMounted = false;
      if (loadingTask) {
        void loadingTask.destroy();
      }
    };
  }, [documentId]);

  const safePage = numPages > 0 ? Math.min(Math.max(1, page), numPages) : Math.max(1, page);
  const pageText = readablePage?.page === safePage ? readablePage.text : null;

  useEffect(() => {
    if (!pdfDoc || !canvasRef.current) return;

    let cancelled = false;
    let renderTask: RenderTask | null = null;

    const renderCurrentPage = async () => {
      try {
        setRenderingPage(true);
        const pdfPage = await pdfDoc.getPage(safePage);
        if (cancelled) return;

        const viewport = pdfPage.getViewport({ scale: zoom });
        const canvas = canvasRef.current;
        if (!canvas) return;
        const context = canvas.getContext('2d');
        if (!context) return;

        const dpr = window.devicePixelRatio || 1;
        canvas.width = Math.floor(viewport.width * dpr);
        canvas.height = Math.floor(viewport.height * dpr);
        canvas.style.width = `${viewport.width}px`;
        canvas.style.height = `${viewport.height}px`;

        context.setTransform(dpr, 0, 0, dpr, 0, 0);

        renderTask = pdfPage.render({
          canvasContext: context,
          canvas,
          viewport,
        });
        await renderTask.promise;
        if (cancelled) return;

        const textContent = await pdfPage.getTextContent();
        if (cancelled) return;

        const textBoxes: PdfTextBox[] = [];
        const textParts: string[] = [];
        for (const rawItem of textContent.items) {
          if ('str' in rawItem && Array.isArray(rawItem.transform)) {
            textParts.push(rawItem.str, rawItem.hasEOL ? '\n' : ' ');
            textBoxes.push({
              str: rawItem.str,
              transform: rawItem.transform as number[],
              width: rawItem.width ?? 0,
              height: rawItem.height || Math.abs((rawItem.transform[3] as number) || 10),
            });
          }
        }

        setReadablePage({ page: safePage, text: textParts.join('').trim() });

        if (highlightText) {
          const matched = findMatchingPdfTextItems(textBoxes, highlightText);
          const rects: HighlightRect[] = matched.map((item) => {
            const tx = item.transform[4] ?? 0;
            const ty = item.transform[5] ?? 0;
            const itemHeight = item.height || Math.abs(item.transform[3] ?? 10);
            const [x1, y1] = viewport.convertToViewportPoint(tx, ty);
            const [x2, y2] = viewport.convertToViewportPoint(tx + item.width, ty + itemHeight);
            return {
              left: Math.min(x1, x2) - 2,
              top: Math.min(y1, y2) - 2,
              width: Math.max(4, Math.abs(x2 - x1) + 4),
              height: Math.max(8, Math.abs(y2 - y1) + 4),
            };
          });
          setHighlights(rects);
        } else {
          setHighlights([]);
        }
      } catch (err) {
        if (cancelled) return;
        const name = err instanceof Error ? err.name : '';
        if (name !== 'RenderingCancelledException') {
          setError('Não foi possível renderizar esta página do PDF.');
        }
      } finally {
        if (!cancelled) setRenderingPage(false);
      }
    };

    void renderCurrentPage();

    return () => {
      cancelled = true;
      if (renderTask) {
        renderTask.cancel();
      }
    };
  }, [pdfDoc, safePage, zoom, highlightText]);

  useEffect(() => {
    if (highlights.length > 0 && firstHighlightRef.current) {
      const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      firstHighlightRef.current.scrollIntoView({ behavior: reduceMotion ? 'instant' : 'smooth', block: 'center' });
    }
  }, [highlights]);

  return (
    <div
      className={`bg-white rounded-md shadow-(--shadow-bndes-elevated) border border-bndes-border border-t-[3px] border-t-bndes-blue flex flex-col overflow-hidden h-full max-h-[90vh] ${
        isExpanded
          ? 'w-full max-w-5xl mx-auto'
          : 'xl:sticky xl:top-4 xl:h-[78vh] xl:min-h-[540px]'
      }`}
    >
      {/* Barra superior controlada (sem botões de Drive, desenho ou impressão do navegador) */}
      <div className="px-3.5 py-2.5 border-b border-bndes-border bg-bndes-surface-muted/80 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center space-x-2 min-w-0">
          <FileText className="w-4 h-4 text-bndes-blue shrink-0" aria-hidden="true" />
          <div className="min-w-0">
            <p className="text-xs font-bold text-bndes-blue truncate max-w-[180px] sm:max-w-[240px]" title={filename}>
              {filename}
            </p>
            <p className="text-[11px] text-bndes-ink-secondary">
              Modo leitura protegida
            </p>
          </div>
        </div>

        <div className="flex items-center space-x-1.5 shrink-0">
          {numPages > 0 && (
            <div className="inline-flex items-center rounded border border-bndes-border-strong bg-white text-xs">
              <button
                type="button"
                onClick={() => onPageChange(Math.max(1, safePage - 1))}
                disabled={safePage <= 1}
                aria-label="Página anterior do PDF"
                className="p-1.5 text-bndes-blue hover:bg-bndes-blue-tint disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer"
              >
                <ChevronLeft className="w-3.5 h-3.5" aria-hidden="true" />
              </button>
              <span className="px-2 text-[11px] font-semibold text-bndes-ink">
                {safePage} / {numPages}
              </span>
              <button
                type="button"
                onClick={() => onPageChange(Math.min(numPages, safePage + 1))}
                disabled={safePage >= numPages}
                aria-label="Próxima página do PDF"
                className="p-1.5 text-bndes-blue hover:bg-bndes-blue-tint disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer"
              >
                <ChevronRight className="w-3.5 h-3.5" aria-hidden="true" />
              </button>
            </div>
          )}

          <div className="inline-flex items-center rounded border border-bndes-border-strong bg-white text-xs">
            <button
              type="button"
              onClick={() => setZoom((z) => Math.max(0.65, Number((z - 0.15).toFixed(2))))}
              aria-label="Diminuir zoom"
              className="p-1.5 text-bndes-blue hover:bg-bndes-blue-tint cursor-pointer"
            >
              <ZoomOut className="w-3.5 h-3.5" aria-hidden="true" />
            </button>
            <span className="px-1.5 text-[11px] font-medium text-bndes-ink-secondary">
              {Math.round(zoom * 100)}%
            </span>
            <button
              type="button"
              onClick={() => setZoom((z) => Math.min(2.0, Number((z + 0.15).toFixed(2))))}
              aria-label="Aumentar zoom"
              className="p-1.5 text-bndes-blue hover:bg-bndes-blue-tint cursor-pointer"
            >
              <ZoomIn className="w-3.5 h-3.5" aria-hidden="true" />
            </button>
          </div>

          {onToggleExpand && (
            <button
              type="button"
              onClick={onToggleExpand}
              className="hidden xl:inline-flex items-center space-x-1 px-2 py-1.5 rounded border border-bndes-border-strong bg-white text-[11px] font-semibold text-bndes-blue hover:bg-bndes-blue-tint transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bndes-blue-2"
              title={isExpanded ? 'Voltar para visualização lado a lado' : 'Expandir PDF em modal'}
              aria-label={isExpanded ? 'Voltar para visualização lado a lado' : 'Expandir PDF em modal'}
            >
              {isExpanded ? (
                <Minimize2 className="w-3.5 h-3.5" aria-hidden="true" />
              ) : (
                <Maximize2 className="w-3.5 h-3.5" aria-hidden="true" />
              )}
              <span>{isExpanded ? 'Lado a lado' : 'Expandir'}</span>
            </button>
          )}

          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded text-bndes-ink-muted hover:text-bndes-ink hover:bg-white transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bndes-blue-2"
            title="Fechar visualizador de PDF"
            aria-label="Fechar visualizador de PDF"
          >
            <X className="w-4 h-4" aria-hidden="true" />
          </button>
        </div>
      </div>

      {/* Faixa de status da citação destacada */}
      {highlightText && pageText !== null && !renderingPage && !error && (
        <div
          className={`px-3.5 py-2 border-b text-[11px] flex items-center space-x-2 ${
            highlights.length > 0
              ? 'bg-amber-50 border-amber-200 text-amber-900'
              : 'bg-bndes-bg border-bndes-border text-bndes-ink-secondary'
          }`}
        >
          <Highlighter className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
          <span className="truncate">
            {highlights.length > 0
              ? `Trecho grifado na página ${safePage}: "${highlightText}"`
              : pageText
                ? `Página ${safePage} aberta (correspondência exata não localizada no texto)`
                : `Página ${safePage} aberta (PDF escaneado sem camada de texto para grifar)`}
          </span>
        </div>
      )}

      {/* Área de renderização da página */}
      <div
        role="region"
        aria-label={`Página ${safePage} do PDF original`}
        tabIndex={0}
        className="flex-1 bg-bndes-surface-muted overflow-auto p-4 relative flex justify-center items-start focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-bndes-blue"
      >
        {(loadingDoc || renderingPage) && (
          <div role="status" className="sticky top-2 z-20 inline-flex items-center space-x-2 px-3 py-1.5 rounded-full bg-white/95 border border-bndes-border shadow-xs text-xs text-bndes-blue font-medium">
            <RefreshCw className="w-3.5 h-3.5 animate-spin motion-reduce:animate-none" aria-hidden="true" />
            <span>{loadingDoc ? 'Carregando PDF...' : 'Renderizando página...'}</span>
          </div>
        )}

        {!loadingDoc && error && (
          <div className="p-6 flex flex-col items-center justify-center h-full text-center gap-2">
            <AlertTriangle className="w-6 h-6 text-bndes-orange" aria-hidden="true" />
            <p className="text-xs font-medium text-bndes-orange-ink max-w-xs">{error}</p>
          </div>
        )}

        {!loadingDoc && !error && (
          <div aria-hidden="true" className="relative inline-block shadow-md bg-white border border-bndes-border">
            <canvas ref={canvasRef} className="block" />
            <div className="pointer-events-none absolute inset-0">
              {highlights.map((rect, idx) => (
                <div
                  key={`${safePage}-${idx}`}
                  ref={idx === 0 ? firstHighlightRef : undefined}
                  style={{
                    left: `${rect.left}px`,
                    top: `${rect.top}px`,
                    width: `${rect.width}px`,
                    height: `${rect.height}px`,
                  }}
                  className="absolute bg-yellow-300/55 border border-amber-500/80 rounded-[2px] transition-opacity"
                />
              ))}
            </div>
          </div>
        )}
        {!error && pageText !== null && (
          <p className="sr-only">
            {pageText || 'Esta página não contém texto selecionável. O laudo pode apresentar evidências textuais extraídas por OCR.'}
          </p>
        )}
      </div>
    </div>
  );
}
