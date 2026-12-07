"""Deterministic and Hybrid Rules Engine for BNDES Document Compliance."""

from datetime import date
import json
import logging
import os
import re
import unicodedata
from typing import Callable, Dict, Any, List, Optional, Protocol, Tuple

from app.ai.llm_client import (
    EvaluationBudget,
    MakerCheckerValidator,
    is_grounded_in_document,
    term_regex,
)
from app.core.config import settings
from app.idp.parser import scan_validity_dates

logger = logging.getLogger(__name__)

# Categorias cujas certidoes so comprovam regularidade dentro do prazo de validade.
VALIDITY_REQUIRED_CATEGORIES = ("FISCAL", "TRABALHISTA")
DEFAULT_RULES_FILENAME = "bndes_sample_checklist.json"
RULES_REPOSITORY_PATH = os.path.abspath(
    os.path.join(
        os.path.dirname(__file__), "..", "..", "..", "rules", "schemas", DEFAULT_RULES_FILENAME
    )
)


def _as_rules_file(path: str) -> str:
    """Um diretorio de regras aponta para o checklist padrao dentro dele."""
    return os.path.join(path, DEFAULT_RULES_FILENAME) if os.path.isdir(path) else path


def rule_requires_validity(rule: Dict[str, Any]) -> bool:
    """Criterio unico de 'regra exige data de validade' (motor de regras e alertas RF14)."""
    return bool(rule.get("requires_validity", rule.get("category") in VALIDITY_REQUIRED_CATEGORIES))


# Prefixos imediatos que negam um termo impeditivo positivo (ex.: "NAO CONSTAM DEBITOS").
_NEGATION_PREFIX_RE = re.compile(
    r"(?:^|\b)(?:NAO(?:\s+(?:CONSTAM?|EXISTEM?|HA|POSSUI))?|NENHUM[A]?|SEM|INEXISTENCIA\s+DE)\s+$"
)


def _deterministic_grounding(result: Dict[str, Any], full_text: str) -> Tuple[bool, bool]:
    """
    Validacao algorítmica de uma regra decidida sem LLM: as citacoes devem existir
    literalmente no texto (fundamentacao) e existir ao menos uma (pertinencia a regra).
    """
    evidence = result.get("evidence") or {}
    citations = evidence.get("citations") or []
    texts = [item.get("text") for item in citations if isinstance(item, dict) and item.get("text")]
    grounded = bool(texts) and all(is_grounded_in_document(text, full_text) for text in texts)
    return grounded, bool(texts)


def summarize_statuses(statuses: List[str]) -> Tuple[str, float]:
    """
    Consolida os status das regras em (status geral, score). Regras NOT_APPLICABLE nao
    entram no calculo; sem nenhuma regra aplicavel o resultado e revisao manual.
    """
    applicable = [s for s in statuses if s != "NOT_APPLICABLE"]
    compliant = sum(1 for s in applicable if s == "COMPLIANT")
    score = (compliant / len(applicable)) if applicable else 0.0

    if "NON_COMPLIANT" in applicable:
        overall_status = "NON_COMPLIANT"
    elif "MANUAL_REVIEW_REQUIRED" in applicable or score < 1.0:
        overall_status = "MANUAL_REVIEW_REQUIRED"
    else:
        overall_status = "COMPLIANT"
    return overall_status, round(score, 2)


class RuleChecker(Protocol):
    def evaluate_rule(
        self,
        rule_definition: Dict[str, Any],
        document_text: str,
        budget: Optional[EvaluationBudget] = None,
    ) -> Dict[str, Any]:
        """Avalia a etapa semantica ou determina a necessidade de revisao manual."""
        ...


class RulesEngine:
    """
    Motor de regras deterministicas e hibridas:
    - Executa validacoes estritas baseadas em regex, palavras-chave e validade temporal.
    - Delega casos ambiguos para o orquestrador Maker-Checker de IA.
    - Suporta filtragem por tipologia documental para evitar avaliacoes indevidas.
    """

    def __init__(
        self,
        rules_file: Optional[str] = None,
        maker_checker: Optional[RuleChecker] = None,
        today: Callable[[], date] = date.today,
    ):
        self.load_error: Optional[str] = None
        self.rules_file = self._resolve_rules_file(rules_file)
        self.rules = self._load_rules()
        self.maker_checker = maker_checker or MakerCheckerValidator()
        self._today = today

    def _resolve_rules_file(self, rules_file: Optional[str]) -> str:
        """
        Resolve o arquivo de regras. Um caminho explicito (argumento ou RULES_FILE_PATH) e
        autoritativo: se faltar, o catalogo fica indisponivel. Sem caminho explicito, usa
        RULES_PATH (arquivo ou diretorio) e depois a localizacao do repositorio.
        """
        explicit = rules_file or os.getenv("RULES_FILE_PATH")
        if explicit:
            return _as_rules_file(explicit)
        candidates = [
            settings.RULES_PATH,
            RULES_REPOSITORY_PATH,
            "rules/schemas/" + DEFAULT_RULES_FILENAME,
        ]
        for candidate in candidates:
            if candidate:
                resolved = _as_rules_file(candidate)
                if os.path.isfile(resolved):
                    return resolved
        return _as_rules_file(settings.RULES_PATH or RULES_REPOSITORY_PATH)

    def _load_rules(self) -> List[Dict[str, Any]]:
        """
        Carrega o catalogo de regras do JSON. Sem fallback embutido: arquivo ausente, invalido
        ou sem regras deixa `load_error` preenchido e o motor nunca produz COMPLIANT.
        """
        self.load_error = None
        try:
            with open(self.rules_file, "r", encoding="utf-8") as f:
                data = json.load(f)
        except FileNotFoundError:
            self.load_error = "RULES_FILE_MISSING"
        except (OSError, ValueError) as exc:
            logger.error("Catalogo de regras ilegivel (%s).", type(exc).__name__)
            self.load_error = "RULES_FILE_INVALID"
        else:
            rules = data.get("rules") if isinstance(data, dict) else None
            if isinstance(rules, list) and rules and all(isinstance(r, dict) for r in rules):
                return rules
            self.load_error = "RULES_FILE_INVALID"
        logger.error("Catalogo de regras indisponivel: %s.", self.load_error)
        return []

    def _extract_validity_date(
        self, text: str, document_type: Optional[str] = None
    ) -> Optional[date]:
        """
        Retorna a data de validade quando inequivoca (ou a data vencida mais antiga),
        delegando a leitura a `scan_validity_dates` (fonte unica com o parser IDP).
        """
        scan = scan_validity_dates(text, document_type=document_type)
        today = self._today()
        expired = [d for d in scan.valid_dates if d < today]
        if expired:
            return min(expired)
        if scan.unambiguous:
            return scan.valid_dates[0]
        return None

    def evaluate(
        self,
        extracted_data: Dict[str, Any],
        target_category: Optional[str] = None,
        target_rule_ids: Optional[List[str]] = None,
        document_type: Optional[str] = None,
        budget: Optional[EvaluationBudget] = None,
        on_rule_evaluated: Optional[Callable[[], None]] = None,
    ) -> Dict[str, Any]:
        """
        Avalia o texto e metadados extraidos contra as regras pertinentes.

        Quando `document_type` e informado, somente as regras cujo `code` corresponde a
        tipologia identificada sao avaliadas; as demais ficam NOT_APPLICABLE. Sem esse
        filtro, uma CND valida seria reprovada por nao ser, por exemplo, um CRF do FGTS.

        `budget` e o orcamento LLM compartilhado por todas as regras HYBRID do documento; sem
        ele, a avaliacao recebe um orcamento proprio de LLM_EVALUATION_BUDGET_SECONDS.
        `on_rule_evaluated` e chamado apos cada regra (marco de atividade para o watchdog).
        """
        if self.load_error is not None:
            return self.not_evaluable(
                f"Catalogo de regras indisponivel ({self.load_error}); "
                "avaliacao nao executada e laudo encaminhado para revisao manual."
            )
        full_text = extracted_data.get("full_text", "")
        if budget is None:
            budget = EvaluationBudget(settings.LLM_EVALUATION_BUDGET_SECONDS)
        results: List[Dict[str, Any]] = []
        evaluated_rules = 0
        compliant_count = 0

        for rule in self.rules:
            # Filtragem por categoria ou lista de IDs de regras
            if target_category and rule.get("category") != target_category:
                results.append(
                    self._not_applicable(
                        rule, "Regra nao aplicavel a tipologia documental informada."
                    )
                )
                continue

            if document_type and rule.get("code") != document_type:
                results.append(
                    self._not_applicable(
                        rule,
                        f"Regra aplicavel a tipologia {rule.get('code')}; "
                        f"documento identificado como {document_type}.",
                    )
                )
                continue

            if target_rule_ids and rule.get("id") not in target_rule_ids:
                continue

            evaluated_rules += 1
            result = self._evaluate_single_rule(rule, full_text, extracted_data, budget)
            results.append(result)
            if result.get("status") == "COMPLIANT":
                compliant_count += 1
            if budget.observer is not None:
                try:
                    self._observe_rule(budget.observer, rule, result, full_text)
                except Exception as exc:
                    # Telemetria nao pode interromper a avaliacao do documento.
                    logger.warning(
                        "Emissor de eventos do harness falhou na regra %s (%s); avaliacao segue.",
                        rule.get("id"),
                        type(exc).__name__,
                        exc_info=True,
                    )
            if on_rule_evaluated is not None:
                on_rule_evaluated()

        overall_status, score = summarize_statuses([r["status"] for r in results])

        return {
            "status": overall_status,
            "overall_status": overall_status,
            "document_type": document_type,
            "compliance_score": score,
            "total_rules": len(results),
            "evaluated_rules": evaluated_rules,
            "compliant_rules": compliant_count,
            "results": results,
            "checks": results,
        }

    @staticmethod
    def _observe_rule(
        observer: Any, rule: Dict[str, Any], result: Dict[str, Any], full_text: str
    ) -> None:
        """Eventos de uma regra avaliada: etapa determinística (sem LLM) e validacao."""
        rule_id = rule["id"]
        if result.get("checker_type") == "DETERMINISTIC":
            observer.emit(
                "RULES_DETERMINISTIC",
                "SUCCEEDED",
                rule_id=rule_id,
                message_code="DETERMINISTIC_NO_LLM",
                metrics={"result": result["status"]},
            )
            grounded, related = _deterministic_grounding(result, full_text)
            valid = grounded and related
            observer.emit(
                "VALIDATE",
                "SUCCEEDED" if valid else "FAILED",
                rule_id=rule_id,
                message_code=None if valid else "GROUNDING_FAILED",
                metrics={"grounded": grounded, "related": related},
            )
            return

        evidence = result.get("evidence") or {}
        grounded = evidence.get("evidence_grounded") is True
        related = evidence.get("evidence_related") is True
        if evidence.get("maker_output") is None:
            observer.emit(
                "VALIDATE",
                "SKIPPED",
                rule_id=rule_id,
                message_code=evidence.get("error") or "LLM_NOT_EXECUTED",
                metrics={"grounded": False, "related": False},
            )
            return
        # SUCCEEDED somente com a proposta confirmada pelo Checker e fundamentada.
        verified = evidence.get("is_verified") is True and grounded and related
        if verified:
            observer.emit(
                "VALIDATE",
                "SUCCEEDED",
                rule_id=rule_id,
                metrics={"grounded": True, "related": True},
            )
            return
        observer.emit(
            "VALIDATE",
            "FAILED",
            rule_id=rule_id,
            message_code="CHECKER_REJECTED" if grounded and related else "GROUNDING_FAILED",
            metrics={"grounded": grounded, "related": related},
        )

    def not_evaluable(self, reason: str) -> Dict[str, Any]:
        """
        Resultado para documentos que nao podem ser avaliados (ex.: tipologia nao
        identificada). Nenhuma regra e aplicada e o laudo fica em revisao manual:
        a ausencia de avaliacao nunca equivale a conformidade.
        """
        results = [self._not_applicable(rule, reason) for rule in self.rules]
        return {
            "status": "MANUAL_REVIEW_REQUIRED",
            "overall_status": "MANUAL_REVIEW_REQUIRED",
            "document_type": None,
            "findings": reason,
            "compliance_score": 0.0,
            "total_rules": len(results),
            "evaluated_rules": 0,
            "compliant_rules": 0,
            "results": results,
            "checks": results,
        }

    @staticmethod
    def _not_applicable(rule: Dict[str, Any], findings: str) -> Dict[str, Any]:
        return {
            "rule_id": rule["id"],
            "rule_title": rule["title"],
            "category": rule["category"],
            "status": "NOT_APPLICABLE",
            "findings": findings,
            "confidence_score": 1.0,
            "checker_type": "DETERMINISTIC",
        }

    def _strip_accents(self, text: str) -> str:
        """Remove acentos preservando caixa (seguro para metacaracteres regex como \\b)."""
        nfkd = unicodedata.normalize("NFKD", text)
        return nfkd.encode("ASCII", "ignore").decode("ASCII")

    def _normalize(self, text: str) -> str:
        """Normaliza texto removendo acentos, colapsando espacos e convertendo para maiusculas."""
        ascii_text = self._strip_accents(text).upper()
        return re.sub(r"\s+", " ", ascii_text).strip()

    def _matches_anti_keyword(self, keyword: str, text_norm: str) -> bool:
        """
        Verifica se um termo impeditivo ocorre de forma nao negada no texto normalizado.
        Evita falso negativo/positivo em frases como "NAO CONSTAM DEBITOS" quando o termo
        configurado e "CONSTAM DEBITOS", mantendo correspondencia direta para termos que
        ja contem negacao (ex.: "NAO HABILITADO").
        """
        kw_norm = self._normalize(keyword)
        if not kw_norm:
            return False
        pattern = term_regex(kw_norm)
        starts_with_negation = kw_norm.startswith(("NAO ", "SEM "))
        for match in pattern.finditer(text_norm):
            if starts_with_negation:
                return True
            prefix = text_norm[max(0, match.start() - 32) : match.start()]
            if _NEGATION_PREFIX_RE.search(prefix):
                continue
            return True
        return False

    def _extract_page_sources(
        self, full_text: str, extracted_data: Dict[str, Any]
    ) -> List[Tuple[int, str]]:
        """Extrai pares (pagina, texto) priorizando metadados por pagina da extracao."""
        metadata = extracted_data.get("metadata") if isinstance(extracted_data, dict) else None
        pages = metadata.get("pages") if isinstance(metadata, dict) else None
        if isinstance(pages, list) and pages:
            sources: List[Tuple[int, str]] = []
            for idx, page_data in enumerate(pages, start=1):
                if not isinstance(page_data, dict):
                    continue
                page_num = page_data.get("page_number") or idx
                page_text = page_data.get("text") or ""
                if page_text:
                    sources.append((int(page_num), str(page_text)))
            if sources:
                return sources
        return [(1, full_text)] if full_text else []

    def _find_term_citation(
        self,
        term: str,
        sources: List[Tuple[int, str]],
        check_negation: bool = False,
    ) -> Optional[Dict[str, Any]]:
        """Localiza a linha literal e o numero da pagina para um termo ou trecho."""
        term_norm = self._normalize(term)
        if not term_norm:
            return None

        pattern = term_regex(term_norm) if check_negation else None
        starts_with_neg = term_norm.startswith(("NAO ", "SEM "))

        for page_num, page_text in sources:
            for line in page_text.splitlines():
                line_clean = unicodedata.normalize("NFC", line).strip()
                if not line_clean:
                    continue
                line_norm = self._normalize(line_clean)
                if pattern is not None:
                    for match in pattern.finditer(line_norm):
                        if starts_with_neg:
                            return {"text": line_clean, "page": page_num, "matched_term": term}
                        prefix = line_norm[max(0, match.start() - 32) : match.start()]
                        if not _NEGATION_PREFIX_RE.search(prefix):
                            return {"text": line_clean, "page": page_num, "matched_term": term}
                elif term_norm in line_norm:
                    return {"text": line_clean, "page": page_num, "matched_term": term}

            # Fallback se o trecho estiver quebrado entre linhas na mesma pagina.
            compact_page = re.sub(r"\s+", " ", unicodedata.normalize("NFC", page_text)).strip()
            compact_norm = self._normalize(compact_page)
            idx = compact_norm.find(term_norm)
            if idx != -1 and not check_negation:
                start = max(0, idx - 40)
                end = min(len(compact_page), idx + len(term) + 80)
                return {
                    "text": compact_page[start:end].strip(),
                    "page": page_num,
                    "matched_term": term,
                }
        return None

    def _find_pattern_citation(
        self, pattern: str, sources: List[Tuple[int, str]]
    ) -> Optional[Dict[str, Any]]:
        """Localiza a linha literal e a pagina de um padrao regex estrutural."""
        pattern_ascii = self._strip_accents(pattern)
        try:
            rx_raw = re.compile(pattern, re.IGNORECASE)
            rx_ascii = re.compile(pattern_ascii, re.IGNORECASE)
        except re.error:
            return None

        for page_num, page_text in sources:
            for line in page_text.splitlines():
                line_clean = unicodedata.normalize("NFC", line).strip()
                if not line_clean:
                    continue
                line_ascii = re.sub(r"\s+", " ", self._strip_accents(line_clean)).strip()
                if rx_raw.search(line_clean) or rx_ascii.search(line_ascii):
                    return {"text": line_clean, "page": page_num, "matched_term": pattern}
        return None

    def _build_rule_citations(
        self,
        sources: List[Tuple[int, str]],
        terms: Optional[List[str]] = None,
        patterns: Optional[List[str]] = None,
        anti_terms: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """Agrupa citacoes literais unicas por (pagina, texto) preservando ordem."""
        citations: List[Dict[str, Any]] = []
        seen: set[Tuple[int, str]] = set()

        def _append(item: Optional[Dict[str, Any]]) -> None:
            if not item or not item.get("text"):
                return
            key = (int(item["page"]), str(item["text"]))
            if key not in seen:
                seen.add(key)
                citations.append(item)

        for term in anti_terms or []:
            _append(self._find_term_citation(term, sources, check_negation=True))
        for term in terms or []:
            _append(self._find_term_citation(term, sources, check_negation=False))
        for pattern in patterns or []:
            _append(self._find_pattern_citation(pattern, sources))

        return citations

    def _evaluate_single_rule(
        self,
        rule: Dict[str, Any],
        full_text: str,
        extracted_data: Dict[str, Any],
        budget: EvaluationBudget,
    ) -> Dict[str, Any]:
        """Avalia uma regra individual aplicando checagem deterministica, temporal e regex."""
        text_norm = self._normalize(full_text)
        text_ascii_compact = re.sub(r"\s+", " ", self._strip_accents(full_text)).strip()
        rule_type = rule.get("type", "DETERMINISTIC")
        sources = self._extract_page_sources(full_text, extracted_data)

        # 1. Avaliacao de palavras-chave excludentes (anti-keywords)
        anti_keywords = rule.get("anti_keywords", [])
        matched_anti = [kw for kw in anti_keywords if self._matches_anti_keyword(kw, text_norm)]
        if matched_anti:
            return {
                "rule_id": rule["id"],
                "rule_title": rule["title"],
                "category": rule["category"],
                "status": "NON_COMPLIANT",
                "findings": f"Termos restritivos no texto: {', '.join(matched_anti)}",
                "confidence_score": 1.0,
                "checker_type": "DETERMINISTIC",
                "evidence": {
                    "matched_anti_keywords": matched_anti,
                    "citations": self._build_rule_citations(sources, anti_terms=matched_anti),
                },
            }

        # 1b. Termos que exigem analise humana (ex.: sancao descrita sem a frase exata de um
        # anti_keyword). Nao provam irregularidade, mas impedem a aprovacao automatica.
        manual_review_keywords = rule.get("manual_review_keywords", [])
        matched_manual = [kw for kw in manual_review_keywords if self._normalize(kw) in text_norm]
        if matched_manual:
            return {
                "rule_id": rule["id"],
                "rule_title": rule["title"],
                "category": rule["category"],
                "status": "MANUAL_REVIEW_REQUIRED",
                "findings": (
                    "Termos que exigem analise humana no texto: " f"{', '.join(matched_manual)}"
                ),
                "confidence_score": 1.0,
                "checker_type": "DETERMINISTIC",
                "evidence": {
                    "matched_manual_review_keywords": matched_manual,
                    "citations": self._build_rule_citations(sources, terms=matched_manual),
                },
            }

        # 2. Avaliacao de palavras-chave requeridas
        required_keywords = rule.get("required_keywords", [])
        matched_required = [kw for kw in required_keywords if self._normalize(kw) in text_norm]
        all_required_met = (
            len(matched_required) == len(required_keywords) if required_keywords else False
        )

        if not all_required_met:
            missing = list(set(required_keywords) - set(matched_required))
            return {
                "rule_id": rule["id"],
                "rule_title": rule["title"],
                "category": rule["category"],
                # Decisao D2: a falta de um termo obrigatorio (ex.: OCR ilegivel) nao prova
                # irregularidade; o analista decide. Termos impeditivos seguem NON_COMPLIANT.
                "status": "MANUAL_REVIEW_REQUIRED",
                "findings": rule.get("failure_message", "Criterios minimos nao encontrados."),
                "confidence_score": 0.9,
                "checker_type": "DETERMINISTIC",
                "evidence": {
                    "missing_keywords": missing,
                    "citations": self._build_rule_citations(sources, terms=matched_required),
                },
            }

        # 3. Verificacao de validade temporal (fonte unica com parser IDP; AGENTS.md diretriz 1).
        # Qualquer data vencida reprova; multiplas datas vigentes distintas, datas impossiveis
        # ou ausencia de validade (quando exigida) encaminham para revisao manual.
        requires_validity = rule_requires_validity(rule)
        validity_scan = scan_validity_dates(full_text, document_type=rule.get("code"))
        today = self._today()
        expired_dates = [d for d in validity_scan.valid_dates if d < today]
        valid_date: Optional[date] = None

        if expired_dates:
            earliest_expired = min(expired_dates)
            expired_terms = [
                m.raw_match for m in validity_scan.matches if m.parsed_date in expired_dates
            ]
            return {
                "rule_id": rule["id"],
                "rule_title": rule["title"],
                "category": rule["category"],
                "status": "NON_COMPLIANT",
                "findings": (f"Certidao expirada em {earliest_expired.strftime('%d/%m/%Y')}."),
                "confidence_score": 1.0,
                "checker_type": "DETERMINISTIC",
                "evidence": {
                    "validity_date": earliest_expired.strftime("%d/%m/%Y"),
                    "validity_dates": [d.strftime("%d/%m/%Y") for d in validity_scan.valid_dates],
                    "expired_dates": [d.strftime("%d/%m/%Y") for d in expired_dates],
                    "matched_keywords": matched_required,
                    "citations": self._build_rule_citations(
                        sources, terms=expired_terms + matched_required
                    ),
                },
            }

        if requires_validity:
            if not validity_scan.valid_dates:
                invalid_terms = [
                    m.raw_match for m in validity_scan.matches if m.parsed_date is None
                ]
                evidence_missing: Dict[str, Any] = {
                    "matched_keywords": matched_required,
                    "citations": self._build_rule_citations(
                        sources, terms=invalid_terms + matched_required
                    ),
                }
                if validity_scan.invalid_raw_dates:
                    evidence_missing["invalid_validity_dates"] = list(
                        validity_scan.invalid_raw_dates
                    )
                return {
                    "rule_id": rule["id"],
                    "rule_title": rule["title"],
                    "category": rule["category"],
                    "status": "MANUAL_REVIEW_REQUIRED",
                    "findings": (
                        "Data de validade da certidao nao identificada de forma legivel. "
                        "Necessita revisao manual por analista BNDES."
                    ),
                    "confidence_score": 0.6,
                    "checker_type": "DETERMINISTIC",
                    "evidence": evidence_missing,
                }
            if not validity_scan.unambiguous:
                validity_terms = [m.raw_match for m in validity_scan.matches]
                evidence_ambiguous: Dict[str, Any] = {
                    "matched_keywords": matched_required,
                    "validity_dates": [d.strftime("%d/%m/%Y") for d in validity_scan.valid_dates],
                    "citations": self._build_rule_citations(
                        sources, terms=validity_terms + matched_required
                    ),
                }
                if validity_scan.invalid_raw_dates:
                    evidence_ambiguous["invalid_validity_dates"] = list(
                        validity_scan.invalid_raw_dates
                    )
                return {
                    "rule_id": rule["id"],
                    "rule_title": rule["title"],
                    "category": rule["category"],
                    "status": "MANUAL_REVIEW_REQUIRED",
                    "findings": (
                        "Multiplas datas de validade distintas ou data invalida identificadas "
                        "no documento. Necessita revisao manual por analista BNDES."
                    ),
                    "confidence_score": 0.6,
                    "checker_type": "DETERMINISTIC",
                    "evidence": evidence_ambiguous,
                }
            valid_date = validity_scan.valid_dates[0]
            future_window = next(
                (m for m in validity_scan.matches if m.valid_from and m.valid_from > today), None
            )
            if future_window and future_window.valid_from:
                start = future_window.valid_from.strftime("%d/%m/%Y")
                return {
                    "rule_id": rule["id"],
                    "rule_title": rule["title"],
                    "category": rule["category"],
                    "status": "NON_COMPLIANT",
                    "findings": f"Vigencia do certificado comeca em {start}.",
                    "confidence_score": 1.0,
                    "checker_type": "DETERMINISTIC",
                    "evidence": {
                        "matched_keywords": matched_required,
                        "valid_from": start,
                        "validity_date": valid_date.strftime("%d/%m/%Y"),
                        "citations": self._build_rule_citations(
                            sources, terms=[future_window.raw_match] + matched_required
                        ),
                    },
                }
        elif validity_scan.unambiguous:
            valid_date = validity_scan.valid_dates[0]

        # 4. Validacao obrigatoria de regex_patterns (ex.: CNPJ, numero CRF).
        # Ausencia de padrao estrutural nao prova irregularidade, mas impede aprovacao
        # automatica e encaminha para revisao manual (politica D2).
        regex_patterns = rule.get("regex_patterns", [])
        matched_patterns: List[str] = []
        missing_patterns: List[str] = []
        for pattern in regex_patterns:
            try:
                pattern_ascii = self._strip_accents(pattern)
                if re.search(pattern, full_text, re.IGNORECASE) or re.search(
                    pattern_ascii, text_ascii_compact, re.IGNORECASE
                ):
                    matched_patterns.append(pattern)
                else:
                    missing_patterns.append(pattern)
            except re.error as re_err:
                logger.warning(f"Padrao regex invalido na regra {rule['id']}: {pattern} - {re_err}")
                missing_patterns.append(pattern)

        validity_terms = [m.raw_match for m in validity_scan.matches]

        if missing_patterns:
            evidence_regex: Dict[str, Any] = {
                "matched_keywords": matched_required,
                "matched_regex_patterns": matched_patterns,
                "missing_regex_patterns": missing_patterns,
                "citations": self._build_rule_citations(
                    sources,
                    terms=matched_required + validity_terms,
                    patterns=matched_patterns,
                ),
            }
            if valid_date:
                evidence_regex["validity_date"] = valid_date.strftime("%d/%m/%Y")
            return {
                "rule_id": rule["id"],
                "rule_title": rule["title"],
                "category": rule["category"],
                "status": "MANUAL_REVIEW_REQUIRED",
                "findings": (
                    "Padroes estruturais obrigatorios nao identificados no documento "
                    "(ex.: CNPJ ou identificador da certidao). Necessita revisao manual."
                ),
                "confidence_score": 0.8,
                "checker_type": "DETERMINISTIC",
                "evidence": evidence_regex,
            }

        # Determinístico aprovado
        if rule_type == "DETERMINISTIC":
            evidence_data: Dict[str, Any] = {
                "matched_keywords": matched_required,
                "citations": self._build_rule_citations(
                    sources,
                    terms=matched_required + validity_terms,
                    patterns=matched_patterns,
                ),
            }
            if matched_patterns:
                evidence_data["matched_regex_patterns"] = matched_patterns
            if valid_date:
                evidence_data["validity_date"] = valid_date.strftime("%d/%m/%Y")

            return {
                "rule_id": rule["id"],
                "rule_title": rule["title"],
                "category": rule["category"],
                "status": "COMPLIANT",
                "findings": "Todos os criterios deterministicos de conformidade foram atendidos.",
                "confidence_score": 1.0,
                "checker_type": "DETERMINISTIC",
                "evidence": evidence_data,
            }

        # Regra HIBRIDA / SEMANTICA: Se o deterministico deu positivo, valida com Maker-Checker
        if budget.observer is not None:
            budget.observer.emit(
                "RULES_DETERMINISTIC",
                "SKIPPED",
                rule_id=rule["id"],
                message_code="LLM_REQUIRED",
            )
        harness_result = self.maker_checker.evaluate_rule(rule, full_text, budget=budget)
        maker_output = harness_result.get("maker_output") or {}
        # Justificativa gerada pelo sistema (criterios, codigos e flags); nunca o texto do modelo.
        justification = harness_result.get("reasoning", "")
        extracted_quote = maker_output.get("extracted_value")
        hybrid_terms: List[str] = []
        if isinstance(extracted_quote, str) and extracted_quote.strip():
            hybrid_terms.append(extracted_quote)
        hybrid_terms.extend(matched_required + validity_terms)

        evidence_hybrid = dict(harness_result)
        evidence_hybrid["citations"] = self._build_rule_citations(
            sources, terms=hybrid_terms, patterns=matched_patterns
        )
        return {
            "rule_id": rule["id"],
            "rule_title": rule["title"],
            "category": rule["category"],
            "status": harness_result.get("status", "MANUAL_REVIEW_REQUIRED"),
            "findings": f"Avaliacao Maker-Checker: {justification}",
            "confidence_score": harness_result.get("final_confidence", 0.0),
            "checker_type": "MAKER_CHECKER",
            "evidence": evidence_hybrid,
        }
