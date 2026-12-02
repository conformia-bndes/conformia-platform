import { describe, expect, it } from 'vitest';
import { apiClient, apiService } from '../services/api';

describe('exportação do laudo técnico', () => {
  it('solicita o PDF consolidado da API como binário', async () => {
    const original = apiClient.defaults.adapter;
    const pdf = new Blob(['%PDF-test'], { type: 'application/pdf' });
    apiClient.defaults.adapter = async (config) => {
      expect(config.method).toBe('get');
      expect(config.url).toBe('/api/v1/compliance/results/doc-001/pdf');
      expect(config.responseType).toBe('blob');
      return { data: pdf, status: 200, statusText: 'OK', headers: {}, config };
    };
    try {
      expect(await apiService.getReportPdf('doc-001')).toBe(pdf);
    } finally {
      apiClient.defaults.adapter = original;
    }
  });
});
