"""Document Extractor for PDFs using pdfplumber and Tesseract OCR fallback."""

import io
import logging
import os
from time import perf_counter
from typing import Any, Dict, List, Optional, Tuple

import pdfplumber
from pypdf import PdfReader

logger = logging.getLogger(__name__)

GENERIC_EXTRACTION_ERROR = "Falha ao extrair conteudo do documento."
# Separador inserido entre paginas no texto completo. E artefato da extracao, nao conteudo do
# documento: a ancoragem de citacoes o remove antes de comparar (ver llm_client).
PAGE_BREAK_SEPARATOR = "\n\n--- [QUEBRA DE PÁGINA] ---\n\n"


class ExtractionError(RuntimeError):
    """
    Falha de extracao com mensagem publica: o texto da excecao e escrito pelo proprio
    codigo e pode ir para respostas e metadados. O detalhe tecnico fica so no log.
    """

    def __init__(self, message: str, code: str = "EXTRACTION_FAILED"):
        super().__init__(message)
        self.code = code


def count_pdf_pages(content: bytes) -> Optional[int]:
    """Conta as paginas sem renderizar nada; devolve None se o PDF nao puder ser lido."""
    try:
        return len(PdfReader(io.BytesIO(content)).pages)
    except Exception as exc:
        logger.warning("Contagem de paginas indisponivel: failure_type=%s", type(exc).__name__)
        return None


class DocumentExtractor:
    """
    Motor de extração híbrido:
    - Extração textual e tabular nativa via pdfplumber.
    - OCR via Tesseract para páginas digitalizadas (scanned) ou com baixa densidade textual.
    """

    def __init__(
        self,
        min_char_threshold: int = 50,
        ocr_lang: str = "por",
        max_pages: Optional[int] = None,
    ):
        self.min_char_threshold = min_char_threshold
        self.ocr_lang = ocr_lang
        if max_pages is None:
            # Import tardio: o modulo continua importavel sem Settings; o worker, que
            # instancia DocumentExtractor() sem argumentos, herda o limite configurado.
            from app.core.config import settings

            max_pages = settings.MAX_PDF_PAGES
        self.max_pages = max_pages

    def extract(self, file_path: str, document_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Executa extração completa de texto, tabelas e metadados de um arquivo PDF.

        Erros por página ficam em `pages[i]["error"]` (formato ErrorDetail: code, message,
        details) e em `metadata["page_errors"]`. Se NENHUMA página tiver texto legível, ou
        se o documento inteiro falhar, lança ExtractionError (subclasse de RuntimeError) com
        mensagem publica; acima de max_pages, lança ExtractionError antes de qualquer OCR.
        """
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"Arquivo não encontrado: {file_path}")

        extracted_pages: List[Dict[str, Any]] = []
        full_text_list: List[str] = []
        doc_metadata: Dict[str, Any] = {}
        ocr_seconds = 0.0

        try:
            with pdfplumber.open(file_path) as pdf:
                doc_metadata = pdf.metadata or {}
                total_pages = len(pdf.pages)
                if total_pages > self.max_pages:
                    raise ExtractionError(
                        f"Documento com {total_pages} paginas excede o limite de "
                        f"{self.max_pages} paginas.",
                        code="PAGE_LIMIT_EXCEEDED",
                    )

                for page_idx, page in enumerate(pdf.pages, start=1):
                    page_text = page.extract_text() or ""
                    tables = page.extract_tables() or []
                    is_scanned = False
                    extraction_method = "native"
                    ocr_attempted = False
                    page_error: Optional[Dict[str, Any]] = None

                    # Detecção de páginas digitalizadas (OCR fallback)
                    if len(page_text.strip()) < self.min_char_threshold:
                        ocr_attempted = True
                        logger.info(
                            f"Pagina {page_idx}/{total_pages} com pouco texto nativo "
                            f"({len(page_text.strip())} chars). "
                            "Acionando fallback OCR via Tesseract."
                        )
                        ocr_started = perf_counter()
                        ocr_text, ocr_error = self._perform_ocr(page, page_idx)
                        ocr_seconds += perf_counter() - ocr_started
                        if ocr_text.strip():
                            page_text = ocr_text
                            is_scanned = True
                            extraction_method = "ocr"
                        elif ocr_error:
                            page_error = {
                                "code": "OCR_FAILED",
                                "message": ocr_error,
                                "details": {"page": page_idx, "stage": "ocr"},
                            }
                        elif not page_text.strip():
                            page_error = {
                                "code": "EMPTY_PAGE",
                                "message": (
                                    f"Pagina {page_idx} sem texto legivel " "(nativo e OCR vazios)."
                                ),
                                "details": {"page": page_idx, "stage": "ocr"},
                            }

                    extracted_pages.append(
                        {
                            "page_number": page_idx,
                            "text": page_text.strip(),
                            "tables": tables,
                            "is_scanned": is_scanned,
                            "char_count": len(page_text.strip()),
                            "extraction_method": extraction_method,
                            "ocr_attempted": ocr_attempted,
                            "error": page_error,
                        }
                    )
                    full_text_list.append(page_text.strip())

            full_text = PAGE_BREAK_SEPARATOR.join(full_text_list)
            page_errors = [p["error"] for p in extracted_pages if p["error"]]

            if extracted_pages and len(page_errors) == len(extracted_pages):
                # As mensagens por pagina sao escritas por este modulo (sem str(exc)).
                raise ExtractionError(
                    "Nenhuma pagina com texto legivel. " + page_errors[0]["message"],
                    code="NO_LEGIBLE_TEXT",
                )

            return {
                "document_id": document_id,
                "file_path": file_path,
                "metadata": {
                    "total_pages": len(extracted_pages),
                    "pdf_metadata": doc_metadata,
                    "has_scanned_pages": any(p["is_scanned"] for p in extracted_pages),
                    "page_errors": page_errors,
                },
                "pages": extracted_pages,
                "full_text": full_text,
                # Tempo total do OCR (ms) para o harness; fora dos metadados persistidos.
                "ocr_duration_ms": round(ocr_seconds * 1000),
            }

        except ExtractionError as e:
            logger.warning("Extracao documental recusada: code=%s", e.code)
            raise
        except Exception as e:
            logger.error(
                f"Falha na extração documental do arquivo {file_path}: {str(e)}",
                exc_info=True,
            )
            # O texto da excecao vai para metadados e respostas (API e worker): so a
            # mensagem publica; o detalhe tecnico fica no log acima.
            raise ExtractionError(GENERIC_EXTRACTION_ERROR) from e

    def _perform_ocr(self, page, page_idx: int) -> Tuple[str, Optional[str]]:
        """
        Executa OCR em uma página renderizada como imagem.
        Retorna (texto, erro): erro é None quando o OCR rodou sem exceção.
        """
        try:
            import pytesseract

            img = page.to_image(resolution=300).original
            return pytesseract.image_to_string(img, lang=self.ocr_lang), None
        except Exception as err:
            logger.warning(
                "OCR falhou na pagina %s: failure_type=%s",
                page_idx,
                type(err).__name__,
                exc_info=True,
            )
            return "", f"OCR falhou na pagina {page_idx}."
