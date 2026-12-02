export interface PdfTextBox {
  str: string;
  /** [a, b, c, d, tx, ty] in PDF user space */
  transform: number[];
  width: number;
  height: number;
}

export function normalizePdfMatchText(value: string): string {
  return value
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/\s+/g, ' ')
    .trim();
}

interface IndexedItem {
  item: PdfTextBox;
  start: number;
  end: number;
}

/**
 * Localiza os blocos de texto de uma pagina PDF que correspondem a uma citacao literal.
 * Faz correspondencia tolerante a acentos, maiusculas e quebras entre multiplos TextItems.
 */
export function findMatchingPdfTextItems(
  items: PdfTextBox[],
  query: string | null | undefined,
): PdfTextBox[] {
  if (!query) return [];
  const normalizedQuery = normalizePdfMatchText(query);
  if (normalizedQuery.length < 3) return [];

  const indexed: IndexedItem[] = [];
  let combined = '';

  for (const item of items) {
    const norm = normalizePdfMatchText(item.str);
    if (!norm) continue;
    if (combined.length > 0) {
      combined += ' ';
    }
    const start = combined.length;
    combined += norm;
    const end = combined.length;
    indexed.push({ item, start, end });
  }

  if (!combined) return [];

  let matchStart = combined.indexOf(normalizedQuery);
  let matchLength = normalizedQuery.length;

  // Fallback seguro: se a citacao vier com reticencias ou trecho muito longo,
  // tenta localizar um prefixo significativo de palavras.
  if (matchStart === -1) {
    const words = normalizedQuery.split(' ').filter((w) => w.length > 0);
    if (words.length >= 4) {
      const prefix = words.slice(0, Math.min(6, words.length)).join(' ');
      if (prefix.length >= 12) {
        matchStart = combined.indexOf(prefix);
        matchLength = prefix.length;
      }
    }
  }

  if (matchStart === -1) return [];

  const matchEnd = matchStart + matchLength;
  return indexed
    .filter((entry) => entry.end > matchStart && entry.start < matchEnd)
    .map((entry) => entry.item);
}
