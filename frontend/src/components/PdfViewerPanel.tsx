import { useEffect, useState } from 'react';
import { FileText, ExternalLink, X, RefreshCw, AlertTriangle } from 'lucide-react';
import { apiService } from '../services/api';
import { describeApiError } from '../services/presentation';

interface PdfViewerPanelProps {
  documentId: string;
  filename: string;
  targetPage: number;
  onClose: () => void;
}

export function PdfViewerPanel({
  documentId,
  filename,
  targetPage,
  onClose,
}: PdfViewerPanelProps) {
  const [blobUrl, setBlobUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let isMounted = true;
    let objectUrl: string | null = null;

    apiService
      .getDocumentFileBlob(documentId)
      .then((blob) => {
        if (!isMounted) return;
        objectUrl = URL.createObjectURL(blob);
        setBlobUrl(objectUrl);
      })
      .catch((err) => {
        if (!isMounted) return;
        setError(describeApiError(err, 'Não foi possível carregar o PDF original.'));
      })
      .finally(() => {
        if (isMounted) setLoading(false);
      });

    return () => {
      isMounted = false;
      if (objectUrl) {
        URL.revokeObjectURL(objectUrl);
      }
    };
  }, [documentId]);

  const safePage = Math.max(1, targetPage);
  const viewerSrc = blobUrl ? `${blobUrl}#page=${safePage}` : null;

  return (
    <div className="bg-white rounded-md shadow-(--shadow-bndes-elevated) border border-bndes-border border-t-[3px] border-t-bndes-blue flex flex-col overflow-hidden h-full max-h-[90vh] xl:sticky xl:top-4 xl:h-[78vh] xl:min-h-[540px]">
      <div className="px-4 py-3 border-b border-bndes-border bg-bndes-surface-muted/75 flex items-center justify-between gap-2">
        <div className="flex items-center space-x-2 min-w-0">
          <FileText className="w-4 h-4 text-bndes-blue shrink-0" aria-hidden="true" />
          <div className="min-w-0">
            <p className="text-xs font-bold text-bndes-blue truncate" title={filename}>
              {filename}
            </p>
            <p className="text-[11px] text-bndes-ink-secondary">
              Página selecionada: <strong>{safePage}</strong>
            </p>
          </div>
        </div>

        <div className="flex items-center space-x-1.5 shrink-0">
          {viewerSrc && (
            <a
              href={viewerSrc}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center space-x-1 px-2.5 py-1 rounded border border-bndes-border-strong bg-white text-[11px] font-semibold text-bndes-blue hover:bg-bndes-blue-tint transition-colors no-underline"
              title="Abrir PDF em nova aba"
            >
              <ExternalLink className="w-3 h-3" aria-hidden="true" />
              <span>Nova aba</span>
            </a>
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

      <div className="flex-1 bg-bndes-surface-muted relative">
        {loading && (
          <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 text-xs text-bndes-ink-secondary">
            <RefreshCw className="w-5 h-5 animate-spin text-bndes-blue" aria-hidden="true" />
            <span>Carregando documento PDF...</span>
          </div>
        )}

        {!loading && error && (
          <div className="p-6 flex flex-col items-center justify-center h-full text-center gap-2">
            <AlertTriangle className="w-6 h-6 text-bndes-orange" aria-hidden="true" />
            <p className="text-xs font-medium text-bndes-orange-ink max-w-xs">{error}</p>
          </div>
        )}

        {!loading && !error && viewerSrc && (
          <iframe
            key={`${documentId}-${safePage}`}
            src={viewerSrc}
            title={`Visualizador PDF: ${filename}`}
            className="w-full h-full border-0 bg-white"
          />
        )}
      </div>
    </div>
  );
}
