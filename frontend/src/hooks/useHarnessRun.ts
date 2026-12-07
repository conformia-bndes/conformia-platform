import { useCallback, useEffect, useState } from 'react';
import { isAxiosError } from 'axios';
import { apiService } from '../services/api';
import {
  applyLatestResponse,
  EMPTY_HARNESS_SNAPSHOT,
  fetchLatestHarnessRun,
  HarnessContractError,
  type HarnessRunSnapshot,
  isRunActive,
} from '../services/harness';
import { describeApiError } from '../services/presentation';

export const HARNESS_POLL_INTERVAL_MS = 1_000;
export const HARNESS_RETRY_BASE_MS = 2_000;
export const HARNESS_RETRY_MAX_MS = 15_000;
export const HARNESS_MAX_CONSECUTIVE_FAILURES = 5;
/** Tempo maximo de acompanhamento continuo: depois disso a interface para e informa o motivo. */
export const HARNESS_POLL_TIMEOUT_MS = 15 * 60 * 1000;

export type HarnessConnection = 'loading' | 'live' | 'retrying' | 'stopped' | 'timeout' | 'error';

export interface HarnessRunView {
  snapshot: HarnessRunSnapshot | null;
  connection: HarnessConnection;
  errorMessage: string | null;
  totalRules: number | null;
  retry: () => void;
}

function isPermanentFailure(error: unknown): boolean {
  if (!isAxiosError(error) || error.response === undefined) return false;
  const status = error.response.status;
  return status >= 400 && status < 500 && status !== 408 && status !== 429;
}

function describeHarnessFailure(error: unknown): string {
  if (error instanceof HarnessContractError) {
    return 'A API devolveu dados de execução fora do formato esperado. Atualize a página ou informe o suporte.';
  }
  return describeApiError(error, 'Não foi possível acompanhar a execução do documento.');
}

/**
 * Acompanha a execucao mais recente de um documento.
 * Recupera o estado pelo `latest` (inclusive apos recarga), consulta com `after_seq` a cada
 * segundo enquanto a execucao esta RUNNING e para em estado terminal, em falha permanente
 * ou no limite de tempo. Falhas transitorias geram nova tentativa com espera crescente.
 * O chamador deve remontar o componente ao trocar de documento ou de identidade.
 */
export function useHarnessRun(documentId: string): HarnessRunView {
  const [snapshot, setSnapshot] = useState<HarnessRunSnapshot | null>(null);
  const [connection, setConnection] = useState<HarnessConnection>('loading');
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [totalRules, setTotalRules] = useState<number | null>(null);
  const [attempt, setAttempt] = useState<number>(0);

  useEffect(() => {
    let cancelled = false;
    let timer: number | undefined;
    let failures = 0;
    let current: HarnessRunSnapshot = EMPTY_HARNESS_SNAPSHOT;
    const startedAt = Date.now();

    const schedule = (delayMs: number) => {
      timer = window.setTimeout(() => {
        void poll();
      }, delayMs);
    };

    const poll = async (): Promise<void> => {
      const afterSeq = current.nextAfterSeq;
      try {
        const response = await fetchLatestHarnessRun(documentId, afterSeq);
        if (cancelled) return;
        failures = 0;
        const applied = applyLatestResponse(current, afterSeq, response);
        if (applied.restart) {
          current = EMPTY_HARNESS_SNAPSHOT;
          schedule(0);
          return;
        }
        current = applied.snapshot;
        setSnapshot(applied.snapshot);
        setErrorMessage(null);
        if (!isRunActive(applied.snapshot.run)) {
          setConnection('stopped');
          return;
        }
        if (Date.now() - startedAt >= HARNESS_POLL_TIMEOUT_MS) {
          setConnection('timeout');
          return;
        }
        setConnection('live');
        schedule(HARNESS_POLL_INTERVAL_MS);
      } catch (error) {
        if (cancelled) return;
        failures += 1;
        if (isPermanentFailure(error) || error instanceof HarnessContractError || failures >= HARNESS_MAX_CONSECUTIVE_FAILURES) {
          setConnection('error');
          setErrorMessage(describeHarnessFailure(error));
          return;
        }
        setConnection('retrying');
        schedule(Math.min(HARNESS_RETRY_BASE_MS * 2 ** (failures - 1), HARNESS_RETRY_MAX_MS));
      }
    };

    void poll();
    return () => {
      cancelled = true;
      if (timer !== undefined) window.clearTimeout(timer);
    };
  }, [documentId, attempt]);

  useEffect(() => {
    let cancelled = false;
    apiService
      .getRules()
      .then((res) => {
        if (!cancelled) setTotalRules(res.total_rules);
      })
      .catch(() => {
        if (!cancelled) setTotalRules(null);
      });
    return () => {
      cancelled = true;
    };
  }, [documentId]);

  const retry = useCallback(() => {
    setConnection('loading');
    setErrorMessage(null);
    setAttempt((value) => value + 1);
  }, []);

  return { snapshot, connection, errorMessage, totalRules, retry };
}
