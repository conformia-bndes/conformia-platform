import { describe, it, expect } from 'vitest';
import {
  findMatchingPdfTextItems,
  normalizePdfMatchText,
  PdfTextBox,
} from '../services/pdfHighlight';

const sampleItems: PdfTextBox[] = [
  { str: 'MINISTÉRIO DA FAZENDA', transform: [1, 0, 0, 12, 50, 750], width: 140, height: 12 },
  { str: 'CNPJ:', transform: [1, 0, 0, 10, 50, 700], width: 30, height: 10 },
  { str: '12.345.678/0001-90', transform: [1, 0, 0, 10, 85, 700], width: 100, height: 10 },
  { str: 'Válida até 31/12/2026', transform: [1, 0, 0, 10, 50, 680], width: 120, height: 10 },
];

describe('pdfHighlight', () => {
  it('normalizes accents, case, and whitespace', () => {
    expect(normalizePdfMatchText('  Válida   ATÉ  31/12/2026 ')).toBe('valida ate 31/12/2026');
  });

  it('matches across multiple PDF text items ignoring case and accents', () => {
    const matched = findMatchingPdfTextItems(sampleItems, 'CNPJ: 12.345.678/0001-90');
    expect(matched).toHaveLength(2);
    expect(matched.map((m) => m.str)).toEqual(['CNPJ:', '12.345.678/0001-90']);
  });

  it('matches accented text using unaccented or accented query', () => {
    const matched = findMatchingPdfTextItems(sampleItems, 'valida ate 31/12/2026');
    expect(matched).toHaveLength(1);
    expect(matched[0].str).toBe('Válida até 31/12/2026');
  });

  it('returns empty array for empty or non-matching queries', () => {
    expect(findMatchingPdfTextItems(sampleItems, '')).toEqual([]);
    expect(findMatchingPdfTextItems(sampleItems, 'texto inexistente')).toEqual([]);
  });
});
