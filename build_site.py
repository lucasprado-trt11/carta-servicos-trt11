#!/usr/bin/env python3
"""Gera docs/dados.js a partir de data/servicos.jsonl.

Uso:  python3 build_site.py
Fluxo de atualização: python3 scrape_carta.py --refresh && python3 build_site.py

O texto dos serviços NÃO é reescrito aqui: só se limpam defeitos de digitação
(espaço em "https ://", URL repetida entre parênteses). Palavras-chave e temas
abaixo são editoriais e podem ser editados à mão.
"""
import json
import re
from pathlib import Path

RAIZ = Path(__file__).parent
SAIDA = RAIZ / "docs" / "dados.js"

# Pergunta em linguagem simples de cada campo, na ordem em que aparece na página do serviço.
CAMPOS = [
    ("o_que_e", "O que é este serviço?"),
    ("requisitos", "O que preciso fazer para usar o serviço?"),
    ("link_servico", "Onde acesso o serviço?"),
    ("formas_de_atendimento", "Como posso ser atendido?"),
    ("etapas", "Quais são as etapas do serviço?"),
    ("tempo_de_espera", "Quanto tempo vou esperar pelo atendimento?"),
    ("prazo_maximo", "Qual é o prazo para o serviço ser concluído?"),
    ("prioridades_de_atendimento", "Quem tem prioridade no atendimento?"),
    ("formas_de_comunicacao", "Como o tribunal vai falar comigo?"),
    ("consulta_andamento", "Como acompanho o andamento do meu pedido?"),
    ("tratamento_de_manifestacoes", "Como o tribunal trata minhas manifestações?"),
    ("como_opinar", "Como posso dar minha opinião sobre o serviço?"),
    ("unidade_responsavel", "Quem é responsável pelo serviço?"),
]

TEMAS = [
    # (id, nome, descrição, emoji, cor [azul|verde|amarelo], serviços)
    ("atendimento", "Falar com o tribunal", "Atendimento por vídeo, em Libras, plantão e suporte.", "💬", "azul",
     ["balcao-virtual-csc", "balcao-visual", "plantao-judiciario-csc", "atendimento-ao-usuario-do-pje"]),
    ("pje", "PJe e sistemas", "Entrar no PJe, cadastro de advogados e avisos de instabilidade.", "💻", "verde",
     ["acessar-o-pje-csc", "cadastrar-advogados-as",
      "consultar-quando-o-sistema-pje-ficou-indisponivel-fora-do-ar"]),
    ("consultas", "Consultar datas e pautas", "Audiências marcadas, sessões de julgamento e sustentação oral.", "📅", "amarelo",
     ["consultar-as-audiencias-agendadas-1-grau", "consultar-os-julgamentos-agendados",
      "solicitar-inscricao-para-sustentacao-oral"]),
    ("acordo", "Resolver o conflito por acordo", "Conciliação e mediação, antes ou durante o processo.", "🤝", "verde",
     ["conciliacao-csc", "mediacao-pre-processual-csc", "mediacao-pre-processual-coletiva-csc"]),
    ("participacao", "Pedir informação e opinar", "Ouvidoria, Lei de Acesso à Informação e Corregedoria.", "📣", "azul",
     ["registrar-manifestacao-na-ouvidoria", "pedir-acesso-a-informacao",
      "peticionar-na-corregedoria-regional"]),
    ("cadastros", "Cadastros e credenciamentos", "Para peritos, tradutores, intérpretes e leiloeiros.", "📝", "amarelo",
     ["cadastrar-peritos-as-tradutores-as-e-interpretes",
      "solicitar-credenciamento-como-leiloeiro-ou-leiloeira"]),
]

# Palavras que as pessoas usam e que não aparecem no título. Alimentam só a busca.
PALAVRAS = {
    "registrar-manifestacao-na-ouvidoria": "reclamar reclamacao denuncia sugestao elogio queixa ouvidor",
    "pedir-acesso-a-informacao": "lai transparencia documento informacao publica pedido de informacao",
    "plantao-judiciario-csc": "urgente urgencia fim de semana feriado noite madrugada liminar",
    "consultar-os-julgamentos-agendados": "pauta sessao turma pleno julgamento data hora",
    "consultar-as-audiencias-agendadas-1-grau": "audiencia marcada data hora vara pauta",
    "solicitar-inscricao-para-sustentacao-oral": "advogado falar na sessao sustentar sessao de julgamento",
    "balcao-virtual-csc": "video videochamada atendimento online meet falar com a vara secretaria",
    "balcao-visual": "libras surdo surda deficiencia auditiva acessibilidade interprete",
    "cadastrar-advogados-as": "advogado advogada oab cadastro pje certificado",
    "atendimento-ao-usuario-do-pje": "ajuda suporte problema erro senha login telefone",
    "acessar-o-pje-csc": "entrar login senha processo eletronico certificado digital",
    "consultar-quando-o-sistema-pje-ficou-indisponivel-fora-do-ar": "fora do ar caiu instabilidade pje parou prazo certidao",
    "cadastrar-peritos-as-tradutores-as-e-interpretes": "perito pericia tradutor interprete auxiliar da justica honorarios",
    "peticionar-na-corregedoria-regional": "corregedoria reclamacao contra juiz servidor correicao",
    "solicitar-credenciamento-como-leiloeiro-ou-leiloeira": "leilao hasta publica leiloeiro bens penhorados",
    "conciliacao-csc": "acordo cejusc negociar conciliar audiencia de conciliacao",
    "mediacao-pre-processual-csc": "acordo antes do processo mediar cejusc conflito trabalhista",
    "mediacao-pre-processual-coletiva-csc": "sindicato empresa greve conflito coletivo acordo coletivo",
}

# Atalhos da página inicial: ficam numa linha só, então use rótulos curtos.
# (id do serviço, emoji, rótulo)
ATALHOS = [
    ("registrar-manifestacao-na-ouvidoria", "📣", "Ouvidoria"),
    ("consultar-as-audiencias-agendadas-1-grau", "📅", "Audiências"),
    ("consultar-os-julgamentos-agendados", "⚖️", "Julgamentos"),
    ("acessar-o-pje-csc", "💻", "Entrar no PJe"),
    ("balcao-virtual-csc", "🎥", "Atendimento por vídeo"),
    ("conciliacao-csc", "🤝", "Acordo"),
]

DESTAQUES_ARQUIVO = RAIZ / "data" / "mais_acessados.json"
DESTAQUES_MAX = 6


def carregar_destaques(ids):
    """Lê data/mais_acessados.json. Com número de acessos, o bloco mostra o período e a fonte
    e é ordenado por acessos. Sem números, é uma seleção provisória (o site avisa isso na tela)."""
    dados = json.loads(DESTAQUES_ARQUIVO.read_text(encoding="utf-8"))
    itens = dados.get("itens", [])
    for it in itens:
        assert it["id"] in ids, f"mais_acessados.json: serviço inexistente {it['id']}"
    com_numero = bool(itens) and all(isinstance(it.get("acessos"), (int, float)) for it in itens)
    if com_numero:
        itens = sorted(itens, key=lambda x: -x["acessos"])
    itens = itens[:DESTAQUES_MAX]
    return {
        "titulo": "Serviços mais acessados",
        "medido": com_numero,
        "periodo": dados.get("periodo") or "",
        "fonte": dados.get("fonte") or "",
        "ids": [it["id"] for it in itens],
    }


def limpar(texto: str) -> str:
    t = texto.replace("\r", "")
    t = re.sub(r"https?\s+://", lambda m: m.group(0).replace(" ", ""), t)
    # "https://x (https://x)" -> "https://x"
    t = re.sub(r"(https?://\S+?)\s*\(\s*\1\s*\)", r"\1", t)
    t = re.sub(r"[ \t]+\n", "\n", t)
    return t.strip()


def main():
    linhas = (RAIZ / "data" / "servicos.jsonl").read_text(encoding="utf-8").splitlines()
    servicos = [json.loads(l) for l in linhas if l.strip()]
    meta = json.loads((RAIZ / "data" / "carta_servicos.json").read_text(encoding="utf-8"))["metadados"]

    ids = {s["id"] for s in servicos}
    simples = json.loads((RAIZ / "data" / "simplificado.json").read_text(encoding="utf-8"))
    assert set(simples) == ids, f"simplificado.json não bate com os serviços: {set(simples) ^ ids}"
    tema_de = {}
    for tid, _, _, _, _, membros in TEMAS:
        for m in membros:
            assert m in ids, f"serviço inexistente no tema {tid}: {m}"
            tema_de[m] = tid
    faltam = ids - set(tema_de)
    assert not faltam, f"serviços sem tema: {faltam}"
    for k in PALAVRAS:
        assert k in ids, k
    for k, _, _ in ATALHOS:
        assert k in ids, k

    saida = {
        "meta": {
            "fonte": meta["fonte"],
            "orgao": meta["orgao"],
            "coletado_em": meta["coletado_em"][:10],
            "publicado_em_pagina": meta["publicado_em_pagina"],
        },
        "campos": [{"id": c, "pergunta": p} for c, p in CAMPOS],
        "temas": [{"id": i, "nome": n, "descricao": d, "icone": e, "cor": c, "servicos": m}
                  for i, n, d, e, c, m in TEMAS],
        "atalhos": [{"id": i, "icone": e, "texto": t} for i, e, t in ATALHOS],
        "destaques": carregar_destaques(ids),
        "servicos": [],
    }
    for s in servicos:
        campos = {k: limpar(v) for k, v in s["campos"].items() if v and v.strip()}
        saida["servicos"].append({
            "id": s["id"],
            "titulo": s["titulo"],
            "url": s["url"],
            "publicado_em": s["publicado_em"],
            "tema": tema_de[s["id"]],
            "palavras": PALAVRAS.get(s["id"], ""),
            "simples": simples[s["id"]],
            "campos": campos,
        })
    saida["servicos"].sort(key=lambda x: x["titulo"].lower())

    SAIDA.parent.mkdir(exist_ok=True)
    SAIDA.write_text(
        "/* Gerado por build_site.py. Não edite à mão. */\nwindow.CARTA = "
        + json.dumps(saida, ensure_ascii=False, indent=1) + ";\n",
        encoding="utf-8",
    )
    print(f"{SAIDA.relative_to(RAIZ)}: {len(saida['servicos'])} serviços, {SAIDA.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
