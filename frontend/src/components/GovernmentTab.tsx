import { useEffect, useState } from 'react';
import { apiClient } from '../services/api';
import { describeApiError } from '../services/presentation';
import { ErrorState } from './ui/ErrorState';
import { FormField } from './ui/FormField';
import { LoadingState } from './ui/LoadingState';

const SOURCES = {
  rfb: 'Receita Federal e PGFN',
  fgts: 'Caixa e FGTS',
  tst: 'Tribunal Superior do Trabalho',
  juntas: 'Juntas Comerciais',
  cgu: 'Portal da Transparência (CEIS/CNEP)',
} as const;

type Source = keyof typeof SOURCES;
type Mode = 'disabled' | 'sandbox' | 'live';
const OBSERVATIONS = {
  not_available: 'Fonte indisponível',
  records_reported: 'A fonte retornou registros',
  no_records_reported: 'A fonte não retornou registros',
  certificate_reported: 'A fonte informou uma certidão',
  certificate_not_issued: 'A fonte informou que a certidão não foi emitida',
  demonstration: 'Resposta de demonstração',
  pending: 'A fonte informou que a consulta está em processamento',
} as const;
type Result = { source: Source; mode: Mode; observation: keyof typeof OBSERVATIONS };

export function GovernmentTab({ credentialRevision }: { credentialRevision: number }) {
  const [modes, setModes] = useState<Partial<Record<Source, Mode>>>();
  const [source, setSource] = useState<Source>('cgu');
  const [documentId, setDocumentId] = useState('');
  const [authorizeIssuance, setAuthorizeIssuance] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState<Result>();
  const [busy, setBusy] = useState(false);
  const [loadRevision, reload] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    void apiClient.get<Record<Source, Mode>>('/api/v1/government', { signal: controller.signal })
      .then(({ data }) => setModes(data))
      .catch((err: unknown) => {
        if (!controller.signal.aborted) {
          setError(describeApiError(err, 'Não foi possível consultar as fontes.'));
        }
      });
    return () => controller.abort();
  }, [credentialRevision, loadRevision]);

  async function consult() {
    if (busy) return;
    setBusy(true);
    setError('');
    setResult(undefined);
    try {
      const { data } = await apiClient.post<Result>(
        `/api/v1/government/${source}/documents/${encodeURIComponent(documentId.trim())}`,
        null,
        { timeout: 45000, params: { authorize_issuance: source === 'rfb' && authorizeIssuance } },
      );
      setResult(data);
    } catch (err) {
      setError(describeApiError(err, 'Não foi possível realizar a consulta.'));
    } finally {
      setAuthorizeIssuance(false);
      setBusy(false);
    }
  }

  const requiresConsent = source === 'rfb' && modes?.rfb === 'live';
  const field = 'w-full min-h-11 sm:min-h-0 rounded-md border border-bndes-border bg-white px-3 py-2';
  return (
    <section aria-labelledby="government-title" className="max-w-3xl space-y-5">
      <h1 id="government-title" className="text-2xl font-semibold text-bndes-blue">Fontes governamentais</h1>
      {!modes && !error && <LoadingState label="Carregando fontes…" rows={2} />}
      {error && <ErrorState message={error} onRetry={!modes ? () => {
        setError('');
        reload((value) => value + 1);
      } : undefined} />}
      {modes && (
        <form className="space-y-4 rounded-lg bg-white p-4 shadow-(--shadow-bndes-card) sm:p-6"
          onSubmit={(event) => { event.preventDefault(); void consult(); }}>
          <fieldset disabled={busy} className="space-y-4">
            <FormField label="Fonte">
              {(control) => (
                <select {...control} className={field} value={source} onChange={(event) => {
                  const selected = Object.keys(SOURCES).find((key) => key === event.target.value);
                  if (selected) setSource(selected as Source);
                  setAuthorizeIssuance(false);
                  setResult(undefined);
                }}>
                  {(Object.entries(SOURCES) as [Source, string][]).map(([id, label]) => (
                    <option key={id} value={id}>
                      {label} · {modes[id] === 'sandbox' ? 'demonstração' : modes[id] === 'live' ? 'habilitada' : 'indisponível'}
                    </option>
                  ))}
                </select>
              )}
            </FormField>
            <FormField label="ID do documento processado">
              {(control) => (
                <input {...control} className={field} value={documentId} required maxLength={36}
                  onChange={(event) => { setDocumentId(event.target.value); setAuthorizeIssuance(false); setResult(undefined); }} />
              )}
            </FormField>
            {requiresConsent && <label className="flex items-start gap-2 text-sm">
              <input type="checkbox" checked={authorizeIssuance}
                onChange={(event) => setAuthorizeIssuance(event.target.checked)} />
              Autorizo a possível emissão de uma nova certidão pela Receita Federal.
            </label>}
            <button type="submit" disabled={busy || !modes[source] || modes[source] === 'disabled' || (requiresConsent && !authorizeIssuance)}
              className="min-h-11 sm:min-h-0 rounded-md bg-bndes-blue px-3 py-2 text-white disabled:opacity-50">
              {busy ? 'Consultando…' : 'Consultar fonte'}
            </button>
          </fieldset>
          {result && (
            <p role="status" className="rounded-md border border-bndes-border p-3">
              {SOURCES[result.source]} · {OBSERVATIONS[result.observation]}. Revisão humana necessária.
            </p>
          )}
        </form>
      )}
    </section>
  );
}
