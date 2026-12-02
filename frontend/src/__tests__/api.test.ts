import { describe, it, expect, afterEach } from 'vitest';
import { AxiosHeaders } from 'axios';
import { apiClient, apiService, setApiKey, getApiKey, getApiKeyLabel } from '../services/api';

describe('API Service Client Configuration', () => {
  afterEach(() => {
    setApiKey(null);
  });

  it('should initialize apiClient with proper defaults', () => {
    expect(apiClient).toBeDefined();
    expect(apiClient.defaults.timeout).toBe(30000);
    expect(apiClient.defaults.headers['Content-Type']).toBe('application/json');
  });

  it('rejects malformed resource identifiers before sending a request', async () => {
    const original = apiClient.defaults.adapter;
    let sent = false;
    apiClient.defaults.adapter = async () => { sent = true; throw new Error('Unexpected request'); };
    try {
      await expect(apiService.getComplianceResults('documento inválido')).rejects.toThrow('Identificador');
      await expect(apiService.getDocumentFileBlob('')).rejects.toThrow('Identificador');
      await expect(apiService.confirmReview('doc-01', 'a'.repeat(37), 'Conferido'))
        .rejects.toThrow('Identificador');
      expect(sent).toBe(false);
    } finally {
      apiClient.defaults.adapter = original;
    }
  });

  it('should have valid base URL configured', () => {
    expect(apiClient.defaults.baseURL).toBeDefined();
    expect(typeof apiClient.defaults.baseURL).toBe('string');
  });

  it('stores API key only in memory and extracts analyst label without exposing secret', () => {
    expect(getApiKey()).toBeNull();
    expect(getApiKeyLabel()).toBeNull();

    setApiKey('  analista-1:segredo-super-forte  ');
    expect(getApiKey()).toBe('analista-1:segredo-super-forte');
    expect(getApiKeyLabel()).toBe('analista-1');

    setApiKey('chave-sem-dois-pontos');
    expect(getApiKeyLabel()).toBe('Chave ativa');

    setApiKey('   ');
    expect(getApiKey()).toBeNull();
    expect(getApiKeyLabel()).toBeNull();
  });

  it('injects X-API-Key header on requests when set and removes when cleared', async () => {
    const adapterCalls: Array<Record<string, unknown>> = [];
    const originalAdapter = apiClient.defaults.adapter;

    apiClient.defaults.adapter = async (config) => {
      adapterCalls.push({
        apiKey: config.headers instanceof AxiosHeaders ? config.headers.get('X-API-Key') : undefined,
      });
      return {
        data: {},
        status: 200,
        statusText: 'OK',
        headers: {},
        config,
      };
    };

    try {
      setApiKey('maria:segredo-123');
      await apiClient.get('/api/v1/health');
      expect(adapterCalls[0].apiKey).toBe('maria:segredo-123');

      setApiKey(null);
      await apiClient.get('/api/v1/health');
      expect(adapterCalls[1].apiKey).toBeUndefined();
    } finally {
      apiClient.defaults.adapter = originalAdapter;
    }
  });

  it('passes pagination and filters to the document list', async () => {
    const original = apiClient.defaults.adapter;
    const calls: string[] = [];
    apiClient.defaults.adapter = async (config) => {
      calls.push(apiClient.getUri(config));
      return { data: config.responseType === 'blob' ? new Blob(['report']) : {},
        status: 200, statusText: 'OK', headers: {}, config };
    };
    try {
      await apiService.listDocuments({ skip: 50, limit: 10, search: '001', filter_by: 'RETURNED',
        order: 'newest', active_document_id: 'doc-001' });
      const url = new URL(calls[0], 'http://localhost');
      expect(url.searchParams.get('skip')).toBe('50');
      expect(url.searchParams.get('filter_by')).toBe('RETURNED');
    } finally {
      apiClient.defaults.adapter = original;
    }
  });

  it('fetches saved compliance results from /api/v1/compliance/results/{id}', async () => {
    let requestedUrl = '';
    const originalAdapter = apiClient.defaults.adapter;

    apiClient.defaults.adapter = async (config) => {
      requestedUrl = config.url ?? '';
      return {
        data: {
          document_id: 'doc-123',
          overall_status: 'NON_COMPLIANT',
          compliance_score: 0,
          total_rules: 6,
          evaluated_rules: 1,
          compliant_rules: 0,
          checks: [],
        },
        status: 200,
        statusText: 'OK',
        headers: {},
        config,
      };
    };

    try {
      const report = await apiService.getComplianceResults('doc-123');
      expect(requestedUrl).toBe('/api/v1/compliance/results/doc-123');
      expect(report.overall_status).toBe('NON_COMPLIANT');
    } finally {
      apiClient.defaults.adapter = originalAdapter;
    }
  });
});
