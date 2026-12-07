import { describe, it, expect } from 'vitest';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { MakerCheckerPanel } from '../components/MakerCheckerPanel';
import {
  applyLatestResponse,
  buildMakerCheckerView,
  deriveHarnessProgress,
  EMPTY_HARNESS_SNAPSHOT,
  evaluationKindOfCheck,
  evaluationKindOfStage,
  describeMessageCode,
  formatDuration,
  HarnessContractError,
  isRunActive,
  type HarnessEvent,
  type HarnessRun,
  type LatestHarnessRunResponse,
  parseLatestHarnessRun,
  parseServerTimestamp,
  runElapsedMs,
  toTimelineItems,
} from '../services/harness';

const RUN: HarnessRun = {
  id: 'run-1',
  document_id: 'doc-1',
  trigger: 'UPLOAD',
  task_id: 'task-abcdef123456',
  attempt: 1,
  status: 'RUNNING',
  started_at: '2026-12-07T10:00:00.000000',
  finished_at: null,
  provider: 'llm.example.test',
  model: 'modelo-x',
};

function event(sequence: number, overrides: Partial<HarnessEvent> = {}): HarnessEvent {
  return {
    sequence,
    stage: 'INGEST',
    status: 'SUCCEEDED',
    rule_id: null,
    chunk_index: null,
    chunk_total: null,
    attempt: 1,
    started_at: null,
    ended_at: null,
    duration_ms: null,
    message_code: null,
    metrics: null,
    ...overrides,
  };
}

function response(overrides: Partial<LatestHarnessRunResponse> = {}): LatestHarnessRunResponse {
  return { run: RUN, events: [], next_after_seq: 0, ...overrides };
}

describe('parseLatestHarnessRun', () => {
  it('aceita a resposta documentada e preserva campos nulos', () => {
    const parsed = parseLatestHarnessRun({
      run: { ...RUN, finished_at: null, provider: null, model: null, task_id: null },
      events: [{ sequence: 1, stage: 'INGEST', status: 'SUCCEEDED', rule_id: null, chunk_index: null, chunk_total: null, attempt: 1, started_at: null, ended_at: null, duration_ms: 12, message_code: null, metrics: { pages: 2, grounded: true, result: 'COMPLIANT' } }],
      next_after_seq: 1,
    });
    expect(parsed.run?.task_id).toBeNull();
    expect(parsed.events[0].metrics).toEqual({ pages: 2, grounded: true, result: 'COMPLIANT' });
    expect(parsed.next_after_seq).toBe(1);
  });

  it('aceita execucao ausente (documento sem harness)', () => {
    expect(parseLatestHarnessRun({ run: null, events: [], next_after_seq: 0 })).toEqual({
      run: null,
      events: [],
      next_after_seq: 0,
    });
  });

  it('rejeita etapa, estado ou metrica fora do contrato', () => {
    expect(() =>
      parseLatestHarnessRun({
        run: RUN,
        events: [{ sequence: 1, stage: 'NOVA_ETAPA', status: 'SUCCEEDED', attempt: 1 }],
        next_after_seq: 1,
      }),
    ).toThrow(HarnessContractError);
    expect(() =>
      parseLatestHarnessRun({
        run: RUN,
        events: [{ sequence: 1, stage: 'INGEST', status: 'OK', attempt: 1 }],
        next_after_seq: 1,
      }),
    ).toThrow(HarnessContractError);
    expect(() =>
      parseLatestHarnessRun({
        run: RUN,
        events: [{ sequence: 1, stage: 'INGEST', status: 'STARTED', attempt: 1, metrics: { texto: ['livre'] } }],
        next_after_seq: 1,
      }),
    ).toThrow(HarnessContractError);
    expect(() => parseLatestHarnessRun('nao e objeto')).toThrow(HarnessContractError);
  });
});

describe('applyLatestResponse', () => {
  it('ordena por sequence e descarta duplicatas ao acompanhar a mesma execucao', () => {
    const first = applyLatestResponse(EMPTY_HARNESS_SNAPSHOT, 0, response({
      events: [event(2, { stage: 'STORE' }), event(1, { stage: 'INGEST' })],
      next_after_seq: 2,
    }));
    const second = applyLatestResponse(first.snapshot, 2, response({
      events: [event(2, { stage: 'STORE', status: 'SUCCEEDED' }), event(3, { stage: 'QUEUE' })],
      next_after_seq: 3,
    }));
    expect(second.restart).toBe(false);
    expect(second.snapshot.events.map((e) => e.sequence)).toEqual([1, 2, 3]);
    expect(second.snapshot.nextAfterSeq).toBe(3);
  });

  it('nunca regride next_after_seq quando a resposta vem vazia', () => {
    const base = applyLatestResponse(EMPTY_HARNESS_SNAPSHOT, 0, response({ events: [event(1)], next_after_seq: 1 }));
    const next = applyLatestResponse(base.snapshot, 1, response({ events: [], next_after_seq: 1 }));
    expect(next.snapshot.nextAfterSeq).toBe(1);
    expect(next.snapshot.events).toHaveLength(1);
  });

  it('pede reinicio quando a execucao muda durante o acompanhamento incremental', () => {
    const previous = applyLatestResponse(EMPTY_HARNESS_SNAPSHOT, 0, response({ events: [event(1), event(2)], next_after_seq: 2 })).snapshot;
    const result = applyLatestResponse(previous, 2, response({
      run: { ...RUN, id: 'run-2', trigger: 'VERIFY' },
      events: [event(3, { stage: 'PERSIST' })],
      next_after_seq: 3,
    }));
    expect(result.restart).toBe(true);
    expect(result.snapshot).toBe(previous);
  });

  it('substitui os eventos quando a nova execucao chega desde o inicio', () => {
    const previous = applyLatestResponse(EMPTY_HARNESS_SNAPSHOT, 0, response({ events: [event(1), event(2)], next_after_seq: 2 })).snapshot;
    const result = applyLatestResponse(previous, 0, response({
      run: { ...RUN, id: 'run-2' },
      events: [event(1, { stage: 'INGEST' })],
      next_after_seq: 1,
    }));
    expect(result.restart).toBe(false);
    expect(result.snapshot.run?.id).toBe('run-2');
    expect(result.snapshot.events.map((e) => e.sequence)).toEqual([1]);
  });

  it('documento sem execucao produz estado vazio, sem eventos', () => {
    const result = applyLatestResponse(EMPTY_HARNESS_SNAPSHOT, 0, { run: null, events: [], next_after_seq: 0 });
    expect(result.snapshot).toEqual(EMPTY_HARNESS_SNAPSHOT);
  });
});

describe('timeline', () => {
  it('mapeia etapas, tipo de avaliacao, status em texto, latencia e codigo traduzido', () => {
    const items = toTimelineItems([
      event(2, { stage: 'RULES_DETERMINISTIC', rule_id: 'RULE-1', duration_ms: 1234, message_code: 'DETERMINISTIC_NO_LLM', metrics: { result: 'COMPLIANT' } }),
      event(1, { stage: 'EXTRACT', duration_ms: 87, metrics: { pages: 3 } }),
      event(3, { stage: 'MAKER', status: 'RETRYING', chunk_index: 2, chunk_total: 3, message_code: 'LLM_HTTP_429', attempt: 2 }),
    ]);
    expect(items.map((i) => i.sequence)).toEqual([1, 2, 3]);
    expect(items[0]).toMatchObject({ stageLabel: 'Extração de texto', kind: 'PIPELINE', durationLabel: '87 ms', statusLabel: 'Concluída' });
    expect(items[0].metrics).toEqual([{ key: 'pages', label: 'Páginas', value: '3' }]);
    expect(items[1]).toMatchObject({ kind: 'DETERMINISTIC', durationLabel: '1,2 s', ruleId: 'RULE-1' });
    expect(items[1].message).toBe('Avaliada por regra determinística, sem IA');
    expect(items[1].metrics).toEqual([{ key: 'result', label: 'Resultado', value: 'Conforme' }]);
    expect(items[2]).toMatchObject({ kind: 'HYBRID', isRetry: true, isFailure: false, blockLabel: 'Bloco 2 de 3' });
    expect(items[2].message).toContain('HTTP 429');
  });

  it('ordena por sequence e nao duplica itens com a mesma sequence', () => {
    const items = toTimelineItems([event(5, { stage: 'PERSIST' }), event(5, { stage: 'PERSIST', status: 'FAILED' }), event(4, { stage: 'CLASSIFY' })]);
    expect(items.map((i) => [i.sequence, i.stage, i.status])).toEqual([[4, 'CLASSIFY', 'SUCCEEDED'], [5, 'PERSIST', 'FAILED']]);
    expect(items[1].isFailure).toBe(true);
  });

  it('execucao sem eventos gera timeline vazia', () => {
    expect(toTimelineItems([])).toEqual([]);
  });

  it('codigo de mensagem desconhecido aparece como codigo, sem texto livre', () => {
    expect(describeMessageCode('NOVO_CODIGO')).toBe('Código NOVO_CODIGO');
    expect(describeMessageCode(null)).toBeNull();
  });

  it('classifica estagios nos quatro tipos de avaliacao', () => {
    expect(evaluationKindOfStage('RULES_DETERMINISTIC')).toBe('DETERMINISTIC');
    expect(evaluationKindOfStage('MAKER')).toBe('HYBRID');
    expect(evaluationKindOfStage('CHECKER')).toBe('HYBRID');
    expect(evaluationKindOfStage('VALIDATE')).toBe('ALGORITHMIC_VALIDATION');
    expect(evaluationKindOfCheck('MAKER_CHECKER')).toBe('HYBRID');
    expect(evaluationKindOfCheck('DETERMINISTIC')).toBe('DETERMINISTIC');
  });
});

describe('estados de execucao', () => {
  it('execucao com falha: evento FAILED traduzido e execucao fora de RUNNING para o acompanhamento', () => {
    const failedRun: HarnessRun = { ...RUN, status: 'EXTRACTION_FAILED', finished_at: '2026-12-07T10:00:30Z' };
    const snapshot = applyLatestResponse(EMPTY_HARNESS_SNAPSHOT, 0, response({
      run: failedRun,
      events: [event(1, { stage: 'EXTRACT', status: 'FAILED', message_code: 'PERSIST_ERROR' })],
      next_after_seq: 1,
    })).snapshot;
    expect(isRunActive(snapshot.run)).toBe(false);
    const [item] = toTimelineItems(snapshot.events);
    expect(item).toMatchObject({ isFailure: true, statusLabel: 'Falhou' });
    expect(item.message).toBe('Falha ao gravar o resultado');
    expect(runElapsedMs(failedRun, 0)).toBe(30_000);
  });

  it('execucao com RETRYING permanece ativa e expõe a nova tentativa sem falha', () => {
    const items = toTimelineItems([event(1, { stage: 'MAKER', status: 'RETRYING', message_code: 'LLM_HTTP_429', metrics: { http_attempt: 2, http_status: 429 } })]);
    expect(isRunActive(RUN)).toBe(true);
    expect(items[0]).toMatchObject({ isRetry: true, isFailure: false, statusLabel: 'Nova tentativa' });
    expect(items[0].metrics.map((m) => m.key)).toEqual(['http_attempt', 'http_status']);
    expect(items[0].metrics.map((m) => m.label)).toEqual(['Tentativa HTTP', 'HTTP']);
  });

  it('execucao concluida encerra o acompanhamento', () => {
    expect(isRunActive({ ...RUN, status: 'COMPLETED' })).toBe(false);
  });
});

describe('progresso com denominadores reais', () => {
  it('sem eventos e sem catalogo nao ha denominador (indeterminado)', () => {
    expect(deriveHarnessProgress([], null)).toEqual({ blocks: null, rules: null, stagesCompleted: 0 });
  });

  it('conta blocos concluidos pelo CHECKER sobre os blocos das regras iniciadas', () => {
    const progress = deriveHarnessProgress([
      event(1, { stage: 'MAKER', rule_id: 'R1', chunk_index: 1, chunk_total: 2 }),
      event(2, { stage: 'CHECKER', rule_id: 'R1', chunk_index: 1, chunk_total: 2, status: 'SUCCEEDED' }),
      event(3, { stage: 'MAKER', rule_id: 'R1', chunk_index: 2, chunk_total: 2 }),
    ], null);
    expect(progress.blocks).toEqual({ done: 1, total: 2 });
  });

  it('conta regras concluidas contra o total do catalogo e limita ao total', () => {
    const events = [
      event(1, { stage: 'RULES_DETERMINISTIC', rule_id: 'R1', status: 'SUCCEEDED' }),
      event(2, { stage: 'VALIDATE', rule_id: 'R2', status: 'SKIPPED', message_code: 'LLM_UNAVAILABLE' }),
      event(3, { stage: 'RULES_DETERMINISTIC', rule_id: 'R3', status: 'SKIPPED', message_code: 'LLM_REQUIRED' }),
    ];
    expect(deriveHarnessProgress(events, 6).rules).toEqual({ done: 2, total: 6 });
    expect(deriveHarnessProgress(events, 1).rules).toEqual({ done: 1, total: 1 });
  });

  it('etapas concluidas sao contagem sem denominador', () => {
    const progress = deriveHarnessProgress([event(1, { stage: 'INGEST' }), event(2, { stage: 'STORE' }), event(3, { stage: 'STORE' })], null);
    expect(progress.stagesCompleted).toBe(2);
  });
});

describe('tempo', () => {
  it('interpreta datas do servidor sem fuso como UTC', () => {
    expect(parseServerTimestamp('2026-12-07T10:00:00.000000')).toBe(Date.parse('2026-12-07T10:00:00Z'));
    expect(parseServerTimestamp('2026-12-07T10:00:00-03:00')).toBe(Date.parse('2026-12-07T13:00:00Z'));
    expect(parseServerTimestamp(null)).toBeNull();
    expect(parseServerTimestamp('nao-e-data')).toBeNull();
  });

  it('tempo total usa finished_at quando concluida e o relogio quando em andamento', () => {
    const done: HarnessRun = { ...RUN, status: 'COMPLETED', finished_at: '2026-12-07T10:01:05.500000' };
    expect(runElapsedMs(done, Date.parse('2030-01-01T00:00:00Z'))).toBe(65_500);
    const now = Date.parse('2026-12-07T10:00:10Z');
    expect(runElapsedMs(RUN, now)).toBe(10_000);
  });

  it('formata duracoes em pt-BR e trata ausencia', () => {
    expect(formatDuration(null)).toBe('—');
    expect(formatDuration(450)).toBe('450 ms');
    expect(formatDuration(4250)).toBe('4,3 s');
    expect(formatDuration(125_000)).toBe('2 min 05 s');
  });
});

describe('Maker-Checker por regra', () => {
  const base = { rule_id: 'RULE-9', rule_title: 'Regra de teste', checker_type: 'MAKER_CHECKER' };

  it('regra aprovada: mostra citacao, fundamentacao, pertinencia, veredito e justificativa verificavel', () => {
    const view = buildMakerCheckerView({
      ...base,
      status: 'COMPLIANT',
      evidence: {
        maker_output: { assessment: 'COMPLIANT', extracted_value: '  Nada consta  ', confidence: 0.92, reasoning: 'texto do modelo' },
        checker_output: { validation: 'APPROVED', independent_assessment: 'COMPLIANT', hallucination_detected: false, confidence: 0.88, critique: 'texto' },
        evidence_grounded: true,
        evidence_related: true,
        is_verified: true,
      },
    });
    expect(view.unavailableReason).toBeNull();
    expect(view.maker).toEqual({ assessmentLabel: 'Conforme', citation: 'Nada consta', confidence: 0.92 });
    expect(view.grounded).toBe(true);
    expect(view.related).toBe(true);
    expect(view.checker.verdictLabel).toBe('Aprovada');
    expect(view.checker.confidence).toBe(0.88);
    expect(view.decision.manual).toBe(false);
    expect(view.decision.reasons).toContain('Citação literal localizada no documento');
    expect(JSON.stringify(view)).not.toContain('texto do modelo');
  });

  it('decisao de revisao manual por citacao ausente no documento, com motivo verificavel', () => {
    const view = buildMakerCheckerView({
      ...base,
      status: 'MANUAL_REVIEW_REQUIRED',
      evidence: {
        maker_output: { assessment: 'COMPLIANT', extracted_value: 'texto inventado', confidence: 0.9 },
        checker_output: { validation: 'REJECTED', independent_assessment: 'COMPLIANT', hallucination_detected: true },
        evidence_grounded: false,
        evidence_related: true,
        is_verified: false,
      },
    });
    expect(view.decision.manual).toBe(true);
    expect(view.decision.reasons).toEqual(expect.arrayContaining([
      'Citação não encontrada literalmente no documento (fundamentação falhou)',
      'Checker não aprovou a avaliação do Maker',
      'Checker sinalizou possível alucinação',
    ]));
    expect(view.grounded).toBe(false);
  });

  it('IA indisponivel: informa encaminhamento e o codigo traduzido, sem citacao', () => {
    const view = buildMakerCheckerView({
      ...base,
      status: 'MANUAL_REVIEW_REQUIRED',
      evidence: { maker_output: null, checker_output: null, error: 'LLM_BUDGET_EXHAUSTED', is_verified: false },
    });
    expect(view.unavailableReason).toBe(
      'Avaliação semântica indisponível — encaminhada para revisão manual: Orçamento de avaliação por IA esgotado',
    );
    expect(view.maker.citation).toBeNull();
    expect(view.maker.assessmentLabel).toBeNull();
    expect(view.checker.verdictLabel).toBe('Não executado');
    expect(view.decision.reasons).toEqual(['Avaliação semântica não executada']);
  });

  it('confianca fora de [0,1] nao e exibida e evidencia ausente nao vira aprovacao', () => {
    const view = buildMakerCheckerView({
      ...base,
      status: 'MANUAL_REVIEW_REQUIRED',
      evidence: { maker_output: { assessment: 'COMPLIANT', confidence: 7 }, checker_output: { validation: 'APPROVED' } },
    });
    expect(view.maker.confidence).toBeNull();
    expect(view.decision.manual).toBe(true);
    expect(view.decision.reasons).toEqual(['Proposta não atendeu aos critérios de aprovação automática']);
  });

  it('decisao final informa se o criterio foi atendido ou nao, sem texto livre do modelo', () => {
    const verified = {
      maker_output: { assessment: 'NON_COMPLIANT', extracted_value: 'Restrição vigente', confidence: 0.7, reasoning: 'texto do modelo' },
      checker_output: { validation: 'APPROVED', independent_assessment: 'NON_COMPLIANT', hallucination_detected: false, confidence: 0.8 },
      evidence_grounded: true,
      evidence_related: true,
      is_verified: true,
    };
    const rejected = buildMakerCheckerView({ ...base, status: 'NON_COMPLIANT', evidence: verified });
    expect(rejected.decision.reasons[0]).toBe('Critério não atendido');
    expect(JSON.stringify(rejected)).not.toContain('texto do modelo');

    const compliant = buildMakerCheckerView({ ...base, status: 'COMPLIANT', evidence: { ...verified, maker_output: { ...verified.maker_output, assessment: 'COMPLIANT' } } });
    expect(compliant.decision.reasons[0]).toBe('Critério atendido');
  });
});

describe('painel Maker-Checker no laudo', () => {
  it('IA indisponivel mostra o encaminhamento e o codigo traduzido, sem JSON nem raciocinio do modelo', () => {
    const html = renderToStaticMarkup(createElement(MakerCheckerPanel, {
      checks: [{
        rule_id: 'RULE-7',
        rule_title: 'Regra com IA',
        category: 'FISCAL',
        status: 'MANUAL_REVIEW_REQUIRED',
        confidence_score: 0,
        checker_type: 'MAKER_CHECKER',
        findings: 'Avaliacao Maker-Checker: texto de raciocinio',
        evidence: { maker_output: null, checker_output: null, error: 'LLM_TIMEOUT', is_verified: false },
      }],
    }));
    expect(html).toContain('Avaliação semântica indisponível — encaminhada para revisão manual: Tempo limite da chamada à IA');
    expect(html).toContain('Avaliação híbrida com IA');
    expect(html).toContain('Decisão final do Harness');
    expect(html).not.toContain('maker_output');
    expect(html).not.toContain('checker_output');
    expect(html).not.toContain('raciocinio');
  });

  it('nao renderiza nada quando nenhuma regra e hibrida', () => {
    const html = renderToStaticMarkup(createElement(MakerCheckerPanel, {
      checks: [{
        rule_id: 'RULE-1',
        rule_title: 'Regra determinística',
        category: 'FISCAL',
        status: 'COMPLIANT',
        confidence_score: 1,
        checker_type: 'DETERMINISTIC',
        findings: '',
        evidence: null,
      }],
    }));
    expect(html).toBe('');
  });
});
