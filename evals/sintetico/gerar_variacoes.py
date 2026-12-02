"""Gera o conjunto de variacoes do dataset sintetico (issue #58).

Complementa o conjunto basico (gerar_dataset.py) com 12 documentos fictícios que se aproximam
mais do formato oficial de uma CND federal e de uma CRF do FGTS: cabecalho do orgao emissor,
data de emissao, codigo de controle e, na CRF, a validade como faixa ("01/01/2005 a 31/12/2099").
Tambem inclui digitalizacoes mais degradadas que as do conjunto basico.

Tudo e sintetico: nenhum CNPJ, nome ou numero aqui pertence a uma empresa real. Os CNPJs tem
digitos verificadores invalidos de proposito, para nunca coincidirem com um CNPJ existente.
A geracao e deterministica: o ruido das digitalizacoes usa semente fixa.

Saidas: evals/sintetico/pdfs_variacoes/*.pdf e evals/sintetico/gabarito_variacoes.json.
"""

import json
import random
from pathlib import Path

import pypdfium2 as pdfium
from gerar_dataset import gerar_pdf_nativo
from PIL import ImageFilter

PASTA = Path(__file__).parent
PASTA_SAIDA = PASTA / "pdfs_variacoes"
ARQUIVO_GABARITO = PASTA / "gabarito_variacoes.json"

EMPRESAS = [
    ("BETA SERVICOS FICTICIOS LTDA", "23.456.789/0001-00"),
    ("GAMA CONSTRUTORA FICTICIA EIRELI", "34.567.890/0001-00"),
    ("DELTA TRANSPORTES FICTICIOS S/A", "45.678.901/0001-00"),
    ("EPSILON COMERCIO FICTICIO LTDA", "56.789.012/0001-01"),
    ("ZETA TECNOLOGIA FICTICIA LTDA", "67.890.123/0001-00"),
    ("ETA ALIMENTOS FICTICIOS LTDA", "78.901.234/0001-00"),
    ("TETA ENGENHARIA FICTICIA S/A", "89.012.345/0001-00"),
    ("IOTA CONSULTORIA FICTICIA LTDA", "90.123.456/0001-00"),
]

CND_TITULO_NEGATIVA = (
    "CERTIDÃO NEGATIVA DE DÉBITOS RELATIVOS AOS TRIBUTOS FEDERAIS E À DÍVIDA ATIVA DA UNIÃO"
)
CND_TITULO_POSITIVA = (
    "CERTIDÃO POSITIVA DE DÉBITOS RELATIVOS AOS TRIBUTOS FEDERAIS E À DÍVIDA ATIVA DA UNIÃO"
)
CND_FRASE_REGULAR = "não constam pendências"
CND_FRASE_PENDENTE = "CONSTAM PENDÊNCIAS"
CND_CORPO = (
    "Ressalvado o direito de a Fazenda Nacional cobrar e inscrever quaisquer dívidas de "
    "responsabilidade do sujeito passivo acima identificado que vierem a ser apuradas, é "
    "certificado que {frase} em seu nome, relativas a créditos tributários administrados pela "
    "Secretaria Especial da Receita Federal do Brasil e a inscrições em Dívida Ativa da União "
    "junto à Procuradoria-Geral da Fazenda Nacional."
)
CND_FILIAIS = (
    "Esta certidão é válida para o estabelecimento matriz e suas filiais e, no caso de ente "
    "federativo, para todos os órgãos e fundos públicos da administração direta a ele vinculados."
)

CRF_TITULO = "CERTIFICADO DE REGULARIDADE DO FGTS - CRF"
CRF_SITUACAO_REGULAR = "situação regular"
CRF_SITUACAO_IRREGULAR = "situação irregular"
CRF_CORPO = (
    "A Caixa Econômica Federal, no uso da atribuição que lhe confere o Art. 7, da Lei 8.036, de "
    "11 de maio de 1990, certifica que, nesta data, a empresa acima identificada encontra-se em "
    "{situacao} perante o Fundo de Garantia do Tempo de Serviço - FGTS."
)
CRF_RESSALVA = (
    "O presente Certificado não servirá de prova contra cobrança de quaisquer débitos "
    "referentes a contribuições e/ou encargos devidos, decorrentes das obrigações com o FGTS."
)
CRF_AUTENTICIDADE = (
    "A utilização deste Certificado para os fins previstos em Lei está condicionada à "
    "verificação de autenticidade no site da Caixa: www.caixa.gov.br"
)

VALIDADE_FUTURA = "31/12/2099"
VALIDADE_PASSADA = "01/01/2001"
CRF_FAIXA_FUTURA = ("01/01/2005", "31/12/2099")
CRF_FAIXA_PASSADA = ("02/12/2000", "30/12/2000")

DEGRADACAO_RUIDO = {
    "dpi": 150,
    "graus": 1.5,
    "desfoque": 0.8,
    "ruido": 0.004,
    "preto_minimo": 60,
    "semente": 58,
}
DEGRADACAO_BAIXA_RESOLUCAO = {
    "dpi": 120,
    "graus": 1.5,
    "desfoque": 0.7,
    "ruido": 0.003,
    "preto_minimo": 70,
    "semente": 59,
}


def texto_cnd(nome, cnpj, titulo, frase, validade):
    linhas = [
        "MINISTÉRIO DA FAZENDA",
        "Secretaria Especial da Receita Federal do Brasil",
        "Procuradoria-Geral da Fazenda Nacional",
        titulo,
        f"Nome: {nome}",
        f"CNPJ: {cnpj}",
        CND_CORPO.format(frase=frase),
        CND_FILIAIS,
        "Emitida às 10:20:30 do dia 02/07/2026 <hora e data de Brasília>.",
    ]
    if validade:
        linhas.append(f"Válida até {validade}.")
    linhas.append("Código de controle da certidão: 3A1F.7B2C.9D04.E856")
    return "\n".join(linhas)


def texto_crf(nome, cnpj, situacao, faixa):
    linhas = [
        "CAIXA ECONÔMICA FEDERAL",
        CRF_TITULO,
        f"Inscrição: {cnpj}",
        f"Razão Social: {nome}",
        "Endereço: RUA FICTICIA, 100 - CENTRO - CIDADE FICTICIA - UF",
        CRF_CORPO.format(situacao=situacao),
        CRF_RESSALVA,
    ]
    if faixa:
        linhas.append(f"Validade: {faixa[0]} a {faixa[1]}")
    linhas += [
        "Certificação Número: 2099123100000000000001",
        "Informação obtida em 02/07/2026, às 10:20:30.",
        CRF_AUTENTICIDADE,
    ]
    return "\n".join(linhas)


def campo(valor, evidencia, motivo=None):
    resultado = {"valor": valor, "pagina": 1, "evidencia": evidencia}
    if motivo:
        resultado["motivo"] = motivo
    return resultado


def caso_cnd(id_caso, empresa, situacao, status, observacao, titulo, frase, validade):
    nome, cnpj = EMPRESAS[empresa]
    pendente = titulo == CND_TITULO_POSITIVA
    inicio_titulo = titulo.split(" E À ")[0]
    campos = {
        "tipo_documento": campo("CND_FEDERAL", inicio_titulo),
        "cnpj": campo(cnpj, f"CNPJ: {cnpj}"),
        "validade": (
            campo(validade, f"Válida até {validade}") if validade else campo(None, None, "ausente")
        ),
        "pendencia": campo(pendente, frase),
    }
    return {
        "id": id_caso,
        "arquivo": f"{id_caso}.pdf",
        "tipo": "CND",
        "regra": "RULE-BNDES-001",
        "formato": "nativo",
        "situacao": situacao,
        "status_esperado": status,
        "campos": campos,
        "observacao": observacao,
        "_texto": texto_cnd(nome, cnpj, titulo, frase, validade),
    }


def caso_crf(id_caso, empresa, situacao, status, observacao, situacao_texto, faixa):
    nome, cnpj = EMPRESAS[empresa]
    pendente = situacao_texto == CRF_SITUACAO_IRREGULAR
    campos = {
        "tipo_documento": campo("CRF_FGTS", "CERTIFICADO DE REGULARIDADE DO FGTS"),
        "cnpj": campo(cnpj, f"Inscrição: {cnpj}"),
        "validade": (
            campo(faixa[1], f"Validade: {faixa[0]} a {faixa[1]}")
            if faixa
            else campo(None, None, "ausente")
        ),
        "pendencia": campo(pendente, situacao_texto),
    }
    return {
        "id": id_caso,
        "arquivo": f"{id_caso}.pdf",
        "tipo": "CRF",
        "regra": "RULE-BNDES-002",
        "formato": "nativo",
        "situacao": situacao,
        "status_esperado": status,
        "campos": campos,
        "observacao": observacao,
        "_texto": texto_crf(nome, cnpj, situacao_texto, faixa),
    }


def caso_digitalizado(origem, id_caso, situacao, observacao, degradacao):
    caso = {chave: valor for chave, valor in origem.items() if chave != "_texto"}
    caso.update(
        {
            "id": id_caso,
            "arquivo": f"{id_caso}.pdf",
            "formato": "digitalizado",
            "situacao": situacao,
            "origem": origem["id"],
            "observacao": observacao,
            "_degradacao": degradacao,
        }
    )
    return caso


def montar_casos():
    nativos = [
        caso_cnd(
            "CND-VAR-VALIDA-NAT",
            0,
            "valido",
            "COMPLIANT",
            "Layout oficial reconstruido.",
            CND_TITULO_NEGATIVA,
            CND_FRASE_REGULAR,
            VALIDADE_FUTURA,
        ),
        caso_cnd(
            "CND-VAR-VENCIDA-NAT",
            1,
            "vencido",
            "NON_COMPLIANT",
            "",
            CND_TITULO_NEGATIVA,
            CND_FRASE_REGULAR,
            VALIDADE_PASSADA,
        ),
        caso_cnd(
            "CND-VAR-PENDENTE-NAT",
            2,
            "pendente",
            "NON_COMPLIANT",
            "",
            CND_TITULO_POSITIVA,
            CND_FRASE_PENDENTE,
            VALIDADE_FUTURA,
        ),
        caso_cnd(
            "CND-VAR-SEM-VALIDADE-NAT",
            3,
            "sem_validade",
            "MANUAL_REVIEW_REQUIRED",
            "Tem data de emissao, mas nao tem validade: a emissao nao pode virar validade.",
            CND_TITULO_NEGATIVA,
            CND_FRASE_REGULAR,
            None,
        ),
        caso_crf(
            "CRF-VAR-VALIDA-NAT",
            4,
            "valido",
            "COMPLIANT",
            "Validade como faixa, como nas CRF oficiais.",
            CRF_SITUACAO_REGULAR,
            CRF_FAIXA_FUTURA,
        ),
        caso_crf(
            "CRF-VAR-VENCIDA-NAT",
            5,
            "vencido",
            "NON_COMPLIANT",
            "",
            CRF_SITUACAO_REGULAR,
            CRF_FAIXA_PASSADA,
        ),
        caso_crf(
            "CRF-VAR-PENDENTE-NAT",
            6,
            "pendente",
            "NON_COMPLIANT",
            "",
            CRF_SITUACAO_IRREGULAR,
            CRF_FAIXA_FUTURA,
        ),
        caso_crf(
            "CRF-VAR-SEM-VALIDADE-NAT",
            7,
            "sem_validade",
            "MANUAL_REVIEW_REQUIRED",
            "Tem data de obtencao da informacao, mas nao tem validade.",
            CRF_SITUACAO_REGULAR,
            None,
        ),
    ]
    por_id = {caso["id"]: caso for caso in nativos}
    digitalizados = [
        caso_digitalizado(
            por_id["CND-VAR-VALIDA-NAT"],
            "CND-VAR-VALIDA-DIG-RUIDO",
            "valido",
            "150 DPI, 1,5 grau, ruido e tinta desbotada.",
            DEGRADACAO_RUIDO,
        ),
        caso_digitalizado(
            por_id["CND-VAR-VENCIDA-NAT"],
            "CND-VAR-VENCIDA-DIG-BAIXA-RES",
            "vencido",
            "120 DPI, 1,5 grau, ruido e tinta desbotada.",
            DEGRADACAO_BAIXA_RESOLUCAO,
        ),
        caso_digitalizado(
            por_id["CRF-VAR-VALIDA-NAT"],
            "CRF-VAR-VALIDA-DIG-RUIDO",
            "valido",
            "150 DPI, 1,5 grau, ruido e tinta desbotada.",
            DEGRADACAO_RUIDO,
        ),
        caso_digitalizado(
            por_id["CRF-VAR-VALIDA-NAT"],
            "CRF-VAR-VALIDA-DIG-BAIXA-RES",
            "valido",
            "120 DPI, 1,5 grau, ruido e tinta desbotada.",
            DEGRADACAO_BAIXA_RESOLUCAO,
        ),
    ]
    return nativos + digitalizados


def digitalizar_degradado(caminho_nativo, caminho_saida, degradacao):
    """Simula um escaneamento ruim: tinta desbotada, inclinacao, desfoque e pontos aleatorios."""
    escala = degradacao["dpi"] / 72
    documento = pdfium.PdfDocument(str(caminho_nativo))
    imagem = documento[0].render(scale=escala).to_pil().convert("L")
    documento.close()

    preto = degradacao["preto_minimo"]
    imagem = imagem.point(lambda p: preto + p * (255 - preto) // 255)
    imagem = imagem.rotate(degradacao["graus"], expand=True, fillcolor=255)
    imagem = imagem.filter(ImageFilter.GaussianBlur(degradacao["desfoque"]))

    sorteio = random.Random(degradacao["semente"])
    pixels = imagem.load()
    for _ in range(int(imagem.width * imagem.height * degradacao["ruido"])):
        x = sorteio.randrange(imagem.width)
        y = sorteio.randrange(imagem.height)
        pixels[x, y] = sorteio.choice((0, 255))
    imagem.save(caminho_saida, "PDF", resolution=degradacao["dpi"])


def main():
    PASTA_SAIDA.mkdir(exist_ok=True)
    casos = montar_casos()
    for caso in casos:
        caminho = PASTA_SAIDA / caso["arquivo"]
        if caso["formato"] == "nativo":
            gerar_pdf_nativo(caso["_texto"], caminho)
        else:
            caminho_origem = PASTA_SAIDA / f"{caso['origem']}.pdf"
            digitalizar_degradado(caminho_origem, caminho, caso["_degradacao"])
        print(f"[ok] {caminho.name}")

    gabarito = [{c: v for c, v in caso.items() if not c.startswith("_")} for caso in casos]
    ARQUIVO_GABARITO.write_text(
        json.dumps(gabarito, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"{len(casos)} PDFs em {PASTA_SAIDA.name}/ e gabarito em {ARQUIVO_GABARITO.name}")


if __name__ == "__main__":
    main()
