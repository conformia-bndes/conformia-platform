import { useEffect, useState } from 'react';
import { apiClient } from '../services/api';
import { describeApiError } from '../services/presentation';

const TYPES = [
  ['CND_FEDERAL', 'CND Federal'],
  ['CRF_FGTS', 'CRF FGTS'],
  ['CNDT_TRABALHISTA', 'CNDT Trabalhista'],
  ['FALENCIA_RECUPERACAO', 'Falência e recuperação'],
  ['LICENCA_AMBIENTAL', 'Licença ambiental'],
  ['INTEGRIDADE_CEIS_CNEP', 'Integridade CEIS/CNEP'],
] as const;

type Origin = 'synthetic' | 'real_anonymized';
type Evaluation = {
  run_id: string;
  executed_at: string;
  reference_date: string;
  origin: Origin;
  app_commit: string;
  counts: {
    document_type: string;
    documents: number;
    false_positives: number;
    fields_expected: number;
    reference_characters: number;
  };
  accuracy: number;
  recall: number | null;
  character_error_rate: number | null;
};
type Dashboard = {
  start: string;
  end: string;
  history_truncated: boolean;
  operational: {
    documents: number;
    manual_review_documents: number;
    manual_review_rate: number | null;
    duration_samples: number;
    mean_processing_ms: number | null;
  };
  evaluations: Evaluation[];
};

const percent = new Intl.NumberFormat('pt-BR', { style: 'percent', maximumFractionDigits: 1 });
const seconds = new Intl.NumberFormat('pt-BR', {
  style: 'unit', unit: 'second', maximumFractionDigits: 2,
});
const dateTime = new Intl.DateTimeFormat('pt-BR', {
  dateStyle: 'short', timeStyle: 'short', timeZone: 'UTC',
});
const formatPercent = (value: number | null) => value === null ? 'Sem dados' : percent.format(value);

export function AnalyticsTab({ credentialRevision }: { credentialRevision: number }) {
  const [filters, setFilters] = useState({ start: '', end: '', origin: '', document_type: '' });
  const [refresh, setRefresh] = useState(0);
  const [result, setResult] = useState<{
    key: string;
    data: Dashboard | null;
    error: string | null;
  } | null>(null);
  const requestKey = JSON.stringify([filters, refresh, credentialRevision]);

  useEffect(() => {
    const controller = new AbortController();
    const params = Object.fromEntries(Object.entries(filters).filter(([, value]) => value));
    void apiClient.get<Dashboard>('/api/v1/analytics', { params, signal: controller.signal })
      .then(({ data }) => setResult({ key: requestKey, data, error: null }))
      .catch((error: unknown) => {
        if (!controller.signal.aborted) {
          setResult({
            key: requestKey,
            data: null,
            error: describeApiError(error, 'Não foi possível carregar os indicadores.'),
          });
        }
      });
    return () => controller.abort();
  }, [filters, requestKey]);

  const data = result?.key === requestKey ? result.data : null;
  const error = result?.key === requestKey ? result.error : null;
  const today = new Date().toISOString().slice(0, 10);
  const selectClass = 'block w-full rounded border border-bndes-border bg-white px-2 py-2 text-sm';

  return (
    <section aria-labelledby="analytics-heading" className="space-y-6">
      <header>
        <h1 id="analytics-heading" className="text-2xl font-semibold text-bndes-blue">
          Indicadores de qualidade
        </h1>
      </header>
      <div className="grid grid-cols-2 gap-3 rounded-lg bg-white p-4 shadow-(--shadow-bndes-card) md:grid-cols-4">
        <label className="min-w-0 text-sm font-medium">
          Início (UTC)
          <input type="date" className={selectClass} value={filters.start}
            max={filters.end || today} onChange={(event) => {
              setFilters({ ...filters, start: event.target.value });
            }} />
        </label>
        <label className="min-w-0 text-sm font-medium">
          Fim (UTC)
          <input type="date" className={selectClass} value={filters.end}
            min={filters.start || undefined} max={today} onChange={(event) => {
              setFilters({ ...filters, end: event.target.value });
            }} />
        </label>
        <label className="min-w-0 text-sm font-medium">
          Tipologia
          <select className={selectClass} value={filters.document_type} onChange={(event) => {
            setFilters({ ...filters, document_type: event.target.value });
          }}>
            <option value="">Todas</option>
            {TYPES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </label>
        <label className="min-w-0 text-sm font-medium">
          Origem da avaliação
          <select className={selectClass} value={filters.origin} onChange={(event) => {
            setFilters({ ...filters, origin: event.target.value });
          }}>
            <option value="">Todas</option>
            <option value="real_anonymized">Real anonimizada</option>
            <option value="synthetic">Sintética</option>
          </select>
        </label>
      </div>

      {!data && !error && <p role="status">Carregando indicadores…</p>}
      {error && (
        <div role="alert" className="flex flex-wrap items-center gap-3 rounded border border-bndes-orange-border bg-bndes-orange-tint p-4">
          <span>{error}</span>
          <button type="button" className="underline" onClick={() => setRefresh((value) => value + 1)}>
            Tentar novamente
          </button>
        </div>
      )}
      {data && (
        <>
          <p className="text-sm text-bndes-ink/75">
            Período de {data.start.split('-').reverse().join('/')} a {data.end.split('-').reverse().join('/')} (UTC)
          </p>
          <section aria-labelledby="operation-heading">
            <h2 id="operation-heading" className="mb-3 text-lg font-semibold">Operação</h2>
            <dl className="grid gap-3 sm:grid-cols-2">
              <div className="rounded-lg bg-white p-4 shadow-(--shadow-bndes-card)">
                <dt>Taxa de revisão manual</dt>
                <dd className="text-2xl font-semibold">{formatPercent(data.operational.manual_review_rate)}</dd>
                <dd className="text-sm text-bndes-ink/75">
                  {data.operational.manual_review_documents} de {data.operational.documents} documentos avaliados
                </dd>
              </div>
              <div className="rounded-lg bg-white p-4 shadow-(--shadow-bndes-card)">
                <dt>Tempo médio de processamento</dt>
                <dd className="text-2xl font-semibold">
                  {data.operational.mean_processing_ms === null
                    ? 'Sem dados'
                    : seconds.format(data.operational.mean_processing_ms / 1000)}
                </dd>
                <dd className="text-sm text-bndes-ink/75">{data.operational.duration_samples} medições do worker</dd>
              </div>
            </dl>
          </section>
          <section aria-labelledby="evaluations-heading" className="space-y-3">
            <h2 id="evaluations-heading" className="text-lg font-semibold">Avaliações com gabarito</h2>
            {data.evaluations.length === 0 ? (
              <p className="rounded-lg bg-white p-4">Nenhuma avaliação registrada para estes filtros.</p>
            ) : (
              <div tabIndex={0} role="region" aria-labelledby="evaluations-heading" className="overflow-x-auto rounded-lg bg-white shadow-(--shadow-bndes-card)">
                <table className="w-full min-w-[48rem] text-left text-sm">
                  <thead className="bg-bndes-blue text-white">
                    <tr>
                      {['Execução (UTC)', 'Acervo e tipologia', 'Acurácia', 'Recall de campos', 'CER', 'Falsos positivos'].map((label) =>
                        <th key={label} scope="col" className="px-3 py-2 font-semibold">{label}</th>,
                      )}
                    </tr>
                  </thead>
                  <tbody>
                    {data.evaluations.map((item) => (
                      <tr key={item.run_id + item.counts.document_type} className="border-b border-bndes-border">
                        <td className="px-3 py-2">
                          <time dateTime={item.executed_at}>{dateTime.format(new Date(item.executed_at))}</time>
                          <div className="text-xs text-bndes-ink/75">SHA {item.app_commit.slice(0, 8)}</div>
                        </td>
                        <th scope="row" className="px-3 py-2">
                          {TYPES.find(([value]) => value === item.counts.document_type)?.[1] ?? item.counts.document_type}
                          <div className="text-xs font-normal text-bndes-ink/75">
                            {item.origin === 'synthetic' ? 'Sintético' : 'Real anonimizado'}
                          </div>
                        </th>
                        <td className="px-3 py-2">
                          {formatPercent(item.accuracy)}
                          <div className="text-xs text-bndes-ink/75">{item.counts.documents} documentos</div>
                        </td>
                        <td className="px-3 py-2">
                          {formatPercent(item.recall)}
                          <div className="text-xs text-bndes-ink/75">{item.counts.fields_expected} campos</div>
                        </td>
                        <td className="px-3 py-2">
                          {formatPercent(item.character_error_rate)}
                          <div className="text-xs text-bndes-ink/75">{item.counts.reference_characters} caracteres</div>
                        </td>
                        <td className="px-3 py-2 tabular-nums">{item.counts.false_positives}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {data.history_truncated && <p role="status">Refine o período ou a tipologia para ver os resultados anteriores.</p>}
          </section>
        </>
      )}
    </section>
  );
}
