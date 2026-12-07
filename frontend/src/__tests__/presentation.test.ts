import { describe, it, expect } from 'vitest';
import { AxiosError, AxiosHeaders } from 'axios';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import {
  countDocumentsByFilter,
  describeApiError,
  extractRuleCitations,
  filterDocuments,
  formatRuleEvidenceEntries,
  getReviewQueueNavigation,
  presentAuditAction,
  formatConfidence,
  formatExtractedValue,
  paginateDocuments,
  presentDocumentStatus,
  presentDocumentType,
  presentExtractedFieldName,
  presentReviewDecision,
  presentReviewEventType,
  presentReviewState,
  presentReviewSummary,
  presentRuleType,
  presentStatus,
  sortDocuments,
} from '../services/presentation';
import { ComplianceReportPanel } from '../components/ComplianceReportPanel';

function axiosError(status?: number, data?: unknown): AxiosError {
  const config = { headers: new AxiosHeaders() };
  const response =
    status === undefined
      ? undefined
      : { status, statusText: '', headers: {}, config, data };
  return new AxiosError('falha', 'ERR', config, undefined, response);
}

describe('presentStatus', () => {
  it('labels each compliance status distinctly', () => {
    expect(presentStatus('COMPLIANT')).toEqual({ label: 'Conforme', tone: 'success' });
    expect(presentStatus('NON_COMPLIANT').tone).toBe('danger');
    expect(presentStatus('MANUAL_REVIEW_REQUIRED')).toEqual({ label: 'Revisão Manual', tone: 'warning' });
    expect(presentStatus('NOT_APPLICABLE')).toEqual({ label: 'Não Aplicável', tone: 'neutral' });
  });

  it('never presents an unknown status as compliant', () => {
    expect(presentStatus('ALGO_NOVO').tone).toBe('warning');
    expect(presentStatus('').label).toBe('Revisão Manual');
  });
});

describe('describeApiError', () => {
  it('uses the backend detail when available', () => {
    const error = axiosError(400, { detail: 'Arquivo fornecido nao possui assinatura binaria valida de PDF (%PDF-).' });
    expect(describeApiError(error, 'Falha no envio.')).toContain('assinatura binaria');
  });

  it('reports the HTTP status when there is no detail', () => {
    expect(describeApiError(axiosError(409, {}), 'Falha no envio.')).toBe('Falha no envio. (HTTP 409)');
  });

  it('distinguishes a connection failure from a timeout', () => {
    const network = describeApiError(axiosError(), 'Falha no envio.');
    expect(network).toContain('Não foi possível conectar à API');
    expect(network).toContain('CORS');
    expect(network).not.toContain('tempo limite');
  });

  it('reports a timeout separately from a connection failure', () => {
    const config = { headers: new AxiosHeaders() };
    const timeout = new AxiosError('timeout of 30000ms exceeded', 'ECONNABORTED', config);
    const message = describeApiError(timeout, 'Falha no envio.');
    expect(message).toContain('tempo limite');
    expect(message).not.toContain('conectar');
  });

  it('never exposes the body of a 5xx response and gives guidance', () => {
    const message = describeApiError(
      axiosError(500, { detail: 'Traceback (most recent call last): sqlalchemy.exc.OperationalError' }),
      'Falha no envio.',
    );
    expect(message).toContain('HTTP 500');
    expect(message).toContain('suporte');
    expect(message).not.toMatch(/Traceback|sqlalchemy/);
  });

  it('gives actionable guidance for unauthorized and rate-limited responses', () => {
    expect(describeApiError(axiosError(401, {}), 'Falha.')).toContain('Informe sua chave');
    expect(describeApiError(axiosError(403, {}), 'Falha.')).toContain('não permite esta operação');
    expect(describeApiError(axiosError(429, {}), 'Falha.')).toContain('Aguarde');
  });

  it('falls back to the generic message for non-HTTP errors', () => {
    expect(describeApiError(new Error('x'), 'Falha no envio.')).toBe('Falha no envio.');
  });
});

describe('review presentation helpers', () => {
  it('labels each review state distinctly', () => {
    expect(presentReviewState('NO_REVIEW').tone).toBe('neutral');
    expect(presentReviewState('PENDING_CHECK')).toEqual({
      label: 'Aguardando 2º Analista',
      tone: 'warning',
    });
    expect(presentReviewState('FINAL').tone).toBe('success');
    expect(presentReviewState('RETURNED').tone).toBe('danger');
  });

  it('formats review decisions in Portuguese', () => {
    expect(presentReviewDecision('APPROVE')).toBe('Aprovar Laudo');
    expect(presentReviewDecision('REJECT')).toBe('Reprovar Laudo');
    expect(presentReviewDecision('EXCEPTION')).toBe('Aprovar com Exceção Motivada');
    expect(presentReviewDecision(null)).toBe('-');
  });

  it('labels document processing statuses with distinct tones', () => {
    expect(presentDocumentStatus('PENDING').tone).toBe('neutral');
    expect(presentDocumentStatus('PROCESSING').tone).toBe('warning');
    expect(presentDocumentStatus('COMPLETED')).toEqual({ label: 'Concluído', tone: 'success' });
    expect(presentDocumentStatus('FAILED').tone).toBe('danger');
    expect(presentDocumentStatus('EXTRACTION_FAILED').tone).toBe('danger');
  });

  it('nao exibe saidas JSON do Maker-Checker como chips (ficam no painel proprio)', () => {
    const entries = formatRuleEvidenceEntries({
      matched_keywords: ['RFB'],
      maker_output: { assessment: 'COMPLIANT', extracted_value: 'RFB', confidence: 0.9 },
      checker_output: { validation: 'APPROVED', critique: 'ok' },
      evidence_grounded: true,
      evidence_related: true,
      is_verified: true,
      final_confidence: 0.9,
      status: 'COMPLIANT',
      reasoning: 'texto livre do modelo',
    });
    expect(entries.map((entry) => entry.key)).toEqual(['matched_keywords']);
    expect(JSON.stringify(entries)).not.toContain('APPROVED');
    expect(JSON.stringify(entries)).not.toContain('texto livre do modelo');
  });

  it('formats rule evidence in Portuguese without [object Object]', () => {
    const entries = formatRuleEvidenceEntries({
      matched_keywords: ['CERTIDÃO NEGATIVA', 'RFB'],
      missing_keywords: [],
      validity_date: '15/05/2027',
      hallucination_detected: false,
      nested_detail: { page: 1 },
    });

    expect(entries).toEqual([
      {
        key: 'matched_keywords',
        label: 'Palavras-chave encontradas',
        displayValue: 'CERTIDÃO NEGATIVA, RFB',
      },
      {
        key: 'validity_date',
        label: 'Validade extraída',
        displayValue: '15/05/2027',
      },
      {
        key: 'hallucination_detected',
        label: 'Inconsistência detectada',
        displayValue: 'Não',
      },
      {
        key: 'nested_detail',
        label: 'nested_detail',
        displayValue: '{"page":1}',
      },
    ]);
  });

  it('uses semantic tones for final review summary based on final decision', () => {
    expect(presentReviewSummary('FINAL', 'APPROVE').tone).toBe('success');
    expect(presentReviewSummary('FINAL', 'REJECT')).toEqual({
      label: 'Revisão Concluída • Reprovar Laudo',
      tone: 'danger',
    });
    expect(presentReviewSummary('FINAL', 'EXCEPTION').tone).toBe('warning');
    expect(presentReviewSummary('FINAL', 'NOVA_DECISAO').tone).toBe('warning');
    expect(presentReviewSummary('PENDING_CHECK', null).tone).toBe('warning');
  });

  it('translates review events, rule types, document types, fields and audit actions', () => {
    expect(presentReviewEventType('PROPOSED')).toEqual({ label: 'Proposta', tone: 'neutral' });
    expect(presentReviewEventType('CONFIRMED')).toEqual({ label: 'Confirmada', tone: 'success' });
    expect(presentReviewEventType('RETURNED')).toEqual({ label: 'Devolvida', tone: 'danger' });

    expect(presentRuleType('DETERMINISTIC')).toBe('Determinística');
    expect(presentRuleType('HYBRID')).toBe('Híbrida (IA + Regras)');

    expect(presentDocumentType('CND_FEDERAL')).toBe('CND Federal (RFB / PGFN)');
    expect(presentDocumentType(null)).toBe('Não identificada (revisão manual)');

    expect(presentExtractedFieldName('data_validade')).toBe('Data de Validade');
    expect(presentAuditAction('DOCUMENT_UPLOADED')).toBe('Documento Enviado');
  });
});

describe('formatExtractedValue', () => {
  it('usa o texto bruto quando o valor está ausente ou vazio', () => {
    expect(formatExtractedValue(null, '12/2026')).toBe('12/2026');
    expect(formatExtractedValue('  ', 'bruto')).toBe('bruto');
    expect(formatExtractedValue(undefined, null)).toBe('-');
  });

  it('formata números, booleanos e objetos sem "[object Object]"', () => {
    expect(formatExtractedValue(42)).toBe('42');
    expect(formatExtractedValue(false)).toBe('false');
    expect(formatExtractedValue({ uf: 'DF' })).toBe('{"uf":"DF"}');
    expect(formatExtractedValue(['a', 'b'])).toBe('["a","b"]');
  });
});

describe('formatConfidence', () => {
  it('mostra a confiança só quando é menor que 100%', () => {
    expect(formatConfidence(0.734)).toBe('Confiança 73%');
    expect(formatConfidence(0)).toBe('Confiança 0%');
    expect(formatConfidence(1)).toBeNull();
  });

  it('ignora valores ausentes ou fora de [0, 1]', () => {
    expect(formatConfidence(undefined)).toBeNull();
    expect(formatConfidence(null)).toBeNull();
    expect(formatConfidence(Number.NaN)).toBeNull();
    expect(formatConfidence(-0.1)).toBeNull();
    expect(formatConfidence(1.5)).toBeNull();
  });
});

describe('rule evidence citations (#55)', () => {
  it('extracts citations with page numbers and omits duplicate raw citations chip', () => {
    const evidence = {
      matched_keywords: ['CERTIDÃO NEGATIVA'],
      citations: [
        { text: 'CNPJ: 12.345.678/0001-90', page: 2, matched_term: 'cnpj' },
        { text: '   ', page: 1 },
      ],
    };

    expect(extractRuleCitations(evidence)).toEqual([
      { text: 'CNPJ: 12.345.678/0001-90', page: 2, matchedTerm: 'cnpj' },
    ]);
    expect(formatRuleEvidenceEntries(evidence).map((e) => e.key)).toEqual(['matched_keywords']);
  });

  it('renders literal quote with page badge and explicit empty state in report panel', () => {
    const html = renderToStaticMarkup(
      createElement(ComplianceReportPanel, {
        report: {
          document_id: 'doc-55',
          document_filename: 'cnd.pdf',
          document_type: 'CND_FEDERAL',
          overall_status: 'MANUAL_REVIEW_REQUIRED',
          compliance_score: 0.5,
          total_rules: 2,
          evaluated_rules: 2,
          compliant_rules: 1,
          checks: [
            {
              rule_id: 'RULE-BNDES-001',
              rule_title: 'CND Federal',
              category: 'FISCAL',
              status: 'COMPLIANT',
              confidence_score: 1,
              checker_type: 'DETERMINISTIC',
              findings: 'Atendida',
              evidence: {
                citations: [{ text: 'Valida ate: 31/12/2030', page: 2 }],
              },
            },
            {
              rule_id: 'RULE-BNDES-002',
              rule_title: 'CRF FGTS',
              category: 'TRABALHISTA',
              status: 'MANUAL_REVIEW_REQUIRED',
              confidence_score: 0.5,
              checker_type: 'DETERMINISTIC',
              findings: 'Sem evidencia',
              evidence: { citations: [] },
            },
          ],
        },
        apiKeyLabel: null,
      }),
    );

    expect(html).toContain('Valida ate: 31/12/2030');
    expect(html).toContain('Pág. 2');
    expect(html).toContain('Nenhuma citação literal localizada no documento para esta regra.');
  });
});

describe('document list filtering', () => {
  const sampleDocs = [
    {
      id: '1',
      original_filename: 'cnd_federal.pdf',
      status: 'COMPLETED',
      file_size: 1024,
      created_at: '2026-12-01T10:00:00Z',
      total_pages: 1,
      overall_status: 'COMPLIANT',
      review_state: 'PENDING_CHECK' as const,
    },
    {
      id: '2',
      original_filename: 'licenca_ambiental.pdf',
      status: 'COMPLETED',
      file_size: 2048,
      created_at: '2026-12-01T10:05:00Z',
      total_pages: 2,
      overall_status: 'MANUAL_REVIEW_REQUIRED',
      review_state: 'RETURNED' as const,
    },
    {
      id: '3',
      original_filename: 'crf_fgts.pdf',
      status: 'PROCESSING',
      file_size: 512,
      created_at: '2026-12-01T10:10:00Z',
      total_pages: 0,
      overall_status: null,
      review_state: null,
    },
  ];

  it('counts documents per filter category', () => {
    expect(countDocumentsByFilter(sampleDocs)).toEqual({
      ALL: 3,
      PENDING_CHECK: 1,
      RETURNED: 1,
      NO_REVIEW: 0,
      FINAL: 0,
      PROCESSING: 1,
      FAILED: 0,
    });
  });

  it('filters by review state and search query', () => {
    expect(filterDocuments(sampleDocs, 'PENDING_CHECK', '').map((d) => d.id)).toEqual(['1']);
    expect(filterDocuments(sampleDocs, 'RETURNED', '').map((d) => d.id)).toEqual(['2']);
    expect(filterDocuments(sampleDocs, 'ALL', 'licenca').map((d) => d.id)).toEqual(['2']);
  });

  it('sorts documents by created_at newest or oldest', () => {
    expect(sortDocuments(sampleDocs, 'newest').map((d) => d.id)).toEqual(['3', '2', '1']);
    expect(sortDocuments(sampleDocs, 'oldest').map((d) => d.id)).toEqual(['1', '2', '3']);
  });

  it('paginates items, clamps out-of-range pages, and handles empty lists', () => {
    const items = Array.from({ length: 25 }, (_, i) => i + 1);

    const page2 = paginateDocuments(items, 2, 10);
    expect(page2.items).toEqual([11, 12, 13, 14, 15, 16, 17, 18, 19, 20]);
    expect(page2.currentPage).toBe(2);
    expect(page2.totalPages).toBe(3);
    expect(page2.totalItems).toBe(25);
    expect(page2.startIndex).toBe(11);
    expect(page2.endIndex).toBe(20);

    const clamped = paginateDocuments(items, 99, 10);
    expect(clamped.currentPage).toBe(3);
    expect(clamped.items).toEqual([21, 22, 23, 24, 25]);
    expect(clamped.startIndex).toBe(21);
    expect(clamped.endIndex).toBe(25);

    const empty = paginateDocuments([], 2, 10);
    expect(empty.items).toEqual([]);
    expect(empty.currentPage).toBe(1);
    expect(empty.totalPages).toBe(1);
    expect(empty.totalItems).toBe(0);
    expect(empty.startIndex).toBe(0);
    expect(empty.endIndex).toBe(0);
  });

  it('builds review queue navigation ignoring non-completed docs and handling out-of-filter active doc', () => {
    const first = getReviewQueueNavigation(sampleDocs, '1');
    expect(first.total).toBe(2);
    expect(first.currentIndex).toBe(0);
    expect(first.previousDoc).toBeNull();
    expect(first.nextDoc?.id).toBe('2');

    const second = getReviewQueueNavigation(sampleDocs, '2');
    expect(second.currentIndex).toBe(1);
    expect(second.previousDoc?.id).toBe('1');
    expect(second.nextDoc).toBeNull();

    const outsideFilter = getReviewQueueNavigation(sampleDocs, '999');
    expect(outsideFilter.currentIndex).toBe(-1);
    expect(outsideFilter.previousDoc).toBeNull();
    expect(outsideFilter.nextDoc?.id).toBe('1');
  });
});
