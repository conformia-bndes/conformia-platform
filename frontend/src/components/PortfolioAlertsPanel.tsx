import { useEffect, useState } from 'react';
import axios from 'axios';
import { apiClient } from '../services/api';

type View = 'alerts' | 'operations' | 'revalidations' | 'deliveries';
interface Alert { id: string; original_filename: string; data_validade: string; days_remaining: number }
interface Operation { reference: string; active: boolean; document_count: number }
interface Revision { document_id: string; reference_date: string; overall_status: string }
interface Delivery { id: string; document_id: string; stage: string; state: string; attempts: number }
type Page = { kind: 'alerts'; rows: Alert[]; unknown: number }
  | { kind: 'operations'; rows: Operation[] }
  | { kind: 'revalidations'; rows: Revision[] }
  | { kind: 'deliveries'; rows: Delivery[] };
const base = '/api/v1/portfolio';
const step = 20;
const input = 'rounded border border-bndes-border-strong px-3 py-2 text-bndes-ink';
const button = 'rounded border border-bndes-border-strong px-3 py-2 text-sm font-semibold disabled:opacity-50';
const tabs: [View, string][] = [['alerts','Vencimentos'], ['operations','Operações'],
  ['revalidations','Revalidações'], ['deliveries','Envios']];
const states: Record<string, string> = { PENDING: 'Aguardando envio', SENDING: 'Enviando',
  SENT: 'Aceito pelo servidor', UNCERTAIN: 'Confirmar recebimento', FAILED: 'Falha',
  CANCELLED: 'Cancelado', LOGGED: 'Registrado localmente', COMPLIANT: 'Conforme',
  NON_COMPLIANT: 'Não conforme', MANUAL_REVIEW_REQUIRED: 'Revisão manual' };

async function loadPage(view: View, skip: number, signal: AbortSignal): Promise<Page> {
  const config = { signal, params: { skip, limit: step } };
  if (view === 'alerts') {
    const {data} = await apiClient.get<{ items: Alert[]; undetermined_count: number }>(
      '/api/v1/documents/expiring', { ...config, params: { ...config.params, active_only: true } });
    return {kind: view, rows: data.items, unknown: data.undetermined_count};
  }
  if (view === 'operations') {
    const {data} = await apiClient.get<{items: Operation[]}>(base + '/operations', config);
    return {kind: view, rows: data.items};
  }
  if (view === 'revalidations') {
    return {kind: view, rows: (await apiClient.get<Revision[]>(base + '/revalidations', config)).data};
  }
  return {kind: view, rows: (await apiClient.get<Delivery[]>(base + '/deliveries', config)).data};
}

function failure(error: unknown): string {
  if (!axios.isAxiosError(error)) return 'Não foi possível consultar a carteira.';
  if (error.response?.status === 401) return 'Autentique-se para acessar a carteira.';
  if (error.response?.status === 403) return 'Seu perfil não tem permissão para esta operação.';
  if (error.response?.status === 404) return 'Operação ou documento não encontrado.';
  if (error.response?.status === 422) return 'Verifique a referência e os campos informados.';
  return 'Falha na comunicação com o serviço da carteira.';
}

export function PortfolioAlertsPanel() {
  const [view, setView] = useState<View>('alerts');
  const [skip, setSkip] = useState(0);
  const [page, setPage] = useState<Page | null>(null);
  const [caps, setCaps] = useState({administer:false, emit:false});
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [revision, refresh] = useState(0);
  const [busy, setBusy] = useState(false);
  const [ref, setRef] = useState('');
  const [doc, setDoc] = useState('');
  useEffect(() => {
    const controller = new AbortController();
    Promise.all([loadPage(view, skip, controller.signal),
      apiClient.get<typeof caps>(base + '/access', {signal:controller.signal})])
      .then(([result, access]) => {
        if (!controller.signal.aborted) { setPage(result); setCaps(access.data); }
      }).catch((e:unknown) => { if (!controller.signal.aborted) setError(failure(e)); });
    return () => controller.abort();
  }, [view, skip, revision]);
  async function mutate(operation: () => Promise<string>) {
    setBusy(true); setError(''); setMessage('');
    try { setMessage(await operation()); reload(); }
    catch (e: unknown) { setError(failure(e)); }
    finally { setBusy(false); }
  }
  function reload() {
    setPage(null);
    setError('');
    refresh((value) => value + 1);
  }
  function navigate(tab: View) {
    if (tab === view && skip === 0) return;
    setView(tab);
    setSkip(0);
    setPage(null);
    setError('');
    setMessage('');
  }
  function paginate(next: number) {
    setPage(null);
    setError('');
    setSkip(next);
  }
  return <section aria-labelledby="portfolio-title" className="space-y-4 rounded-lg border bg-white p-4 text-bndes-ink sm:p-6">
    <h2 id="portfolio-title" className="text-xl font-semibold">Carteira e alertas de vencimento</h2>
    <nav aria-label="Visões da carteira" className="flex flex-wrap gap-2">
      {tabs.map(([id,label]) => <button key={id} className={button} aria-pressed={view === id}
        disabled={busy} onClick={() => navigate(id)}>{label}</button>)}
    </nav>
    {error && <p role="alert" className="text-red-800">{error} <button className={button} onClick={reload}>Tentar novamente</button></p>}
    {message && <p role="status">{message}</p>}
    {!page && !error && <p role="status">Carregando carteira…</p>}
    {page?.kind === 'alerts' && <>
      <p>Validade indeterminada em certidões da carteira ativa: {page.unknown}.</p>
      {caps.emit && <button disabled={busy} className={button} onClick={()=>void mutate(async()=>{
        const {data}=await apiClient.post<{queued?:number; emitted:number; already_emitted:number}>(
          '/api/v1/documents/expiring/alerts',null,{params:{active_only:true}});
        return data.queued === undefined ? `Avisos locais emitidos: ${data.emitted}. Já registrados: ${data.already_emitted}.`
          : `Envios SMTP enfileirados: ${data.queued}. Já registrados: ${data.already_emitted}.`;
      })}>Gerar avisos da carteira</button>}
      <ul>{page.rows.map(r=><li className="break-words border-b py-2" key={r.id}>{r.original_filename} · {r.data_validade} · {r.days_remaining < 0 ? 'Vencida' : `Vence em ${r.days_remaining} dia(s)`}</li>)}</ul>
    </>}
    {page?.kind === 'operations' && <>
      {caps.administer && <fieldset disabled={busy} className="flex flex-wrap items-end gap-2">
        <legend className="font-semibold">Administrar operação</legend>
        <label className="grid gap-1">Referência da operação<input className={input} maxLength={64} value={ref} onChange={e=>setRef(e.target.value.trim())}/></label>
        {[true,false].map(active=><button key={String(active)} className={button} disabled={!ref}
          onClick={()=>void mutate(async()=>{ await apiClient.put(base+'/operations/'+encodeURIComponent(ref),{active}); return active ? 'Operação ativa.' : 'Operação inativa.'; })}>{active ? 'Cadastrar ou ativar' : 'Desativar'}</button>)}
        <label className="grid gap-1">ID do documento<input className={input} value={doc} onChange={e=>setDoc(e.target.value.trim())}/></label>
        {(['put','delete'] as const).map(method=><button key={method} className={button} disabled={!doc || !ref}
          onClick={()=>void mutate(async()=>{await apiClient[method](base+'/operations/'+encodeURIComponent(ref)+'/documents/'+encodeURIComponent(doc)); return method==='put'?'Documento vinculado.':'Vínculo removido.';})}>{method==='put'?'Vincular':'Desvincular'}</button>)}
      </fieldset>}
      <ul>{page.rows.map(r=><li className="break-words border-b py-2" key={r.reference}>{r.reference} · {r.active?'Ativa':'Inativa'} · {r.document_count} documento(s)</li>)}</ul>
    </>}
    {page?.kind === 'revalidations' && <ul>{page.rows.map(r=><li key={r.document_id+r.reference_date} className="break-words border-b py-2">{r.reference_date} · {r.document_id} · {states[r.overall_status] ?? r.overall_status}</li>)}</ul>}
    {page?.kind === 'deliveries' && <ul>{page.rows.map(r=><li key={r.id} className="flex flex-wrap items-center gap-2 break-all border-b py-2">
      <span>{r.document_id} · {states[r.state] ?? r.state} · Tentativas: {r.attempts}</span>
      {caps.administer && ['FAILED','UNCERTAIN'].includes(r.state) && (['confirm_sent','retry'] as const)
        .filter(action=>action==='retry'||r.state==='UNCERTAIN').map(action=><button className={button} disabled={busy} key={action}
        onClick={()=>void mutate(async()=>{await apiClient.post(base+'/deliveries/'+r.id+'/resolve',{action}); return 'Conciliação registrada.';})}>{action==='retry'?'Autorizar reenvio':'Confirmar entrega verificada'}</button>)}
    </li>)}</ul>}
    {page?.rows.length === 0 && <p>Nenhum registro nesta página.</p>}
    {page && <nav aria-label="Paginação da carteira" className="flex items-center gap-3">
      <button className={button} disabled={busy||skip===0} onClick={() => paginate(skip - step)}>Anterior</button>
      <span>Página {Math.floor(skip/step)+1}</span>
      <button className={button} disabled={busy||page.rows.length<step} onClick={() => paginate(skip + step)}>Próxima</button>
    </nav>}
  </section>;
}
