#!/usr/bin/env python3
"""Coleta a Carta de Serviços do TRT11 (1º e 2º graus) e gera dataset para busca/LLM.

Uso:  python3 scrape_carta.py            # baixa (com cache em raw/) e gera data/
      python3 scrape_carta.py --refresh  # ignora o cache e baixa novamente

Etiqueta: respeita robots.txt (as páginas não são bloqueadas), UA identificado,
pausa entre requisições e cache local do HTML bruto.
"""
import argparse, csv, html as htmllib, json, re, sys, time, unicodedata
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlparse

import requests
from bs4 import BeautifulSoup

BASE = "https://portal.trt11.jus.br"
INDEX_URL = BASE + "/index.php/sociedades/carta-de-servicos-da-justica-do-trabalho-de-1-e-2-graus"
UA = "Mozilla/5.0 (compatible; dataset-carta-servicos/1.0)"
ROOT = Path(__file__).parent
RAW, DATA = ROOT / "raw", ROOT / "data"
PAUSA = 1.5

# rótulo original (prefixo normalizado) -> (campo, pergunta em linguagem simples)
CAMPOS = [
    ("o que e", "o_que_e", "O que é este serviço?"),
    ("unidade responsavel", "unidade_responsavel", "Quem é responsável pelo serviço?"),
    ("quais sao as formas de atendimento", "formas_de_atendimento", "Como posso ser atendido?"),
    ("o que eu preciso fazer", "requisitos", "O que preciso fazer para usar o serviço?"),
    ("quais sao as principais etapas", "etapas", "Quais são as etapas do serviço?"),
    ("quais sao os locais e as formas para dar minha opiniao", "como_opinar", "Como posso dar minha opinião sobre o serviço?"),
    ("link para o servico", "link_servico", "Onde acesso o serviço?"),
    ("previsao de tempo de espera", "tempo_de_espera", "Quanto tempo vou esperar pelo atendimento?"),
    ("prazo maximo para a conclusao", "prazo_maximo", "Qual é o prazo para o serviço ser concluído?"),
    ("formas de comunicacao com a pessoa", "formas_de_comunicacao", "Como o tribunal vai falar comigo?"),
    ("prioridades de atendimento", "prioridades_de_atendimento", "Quem tem prioridade no atendimento?"),
    ("procedimentos para receber e responder", "tratamento_de_manifestacoes", "Como o tribunal trata minhas manifestações?"),
    ("formas de consulta sobre o andamento", "consulta_andamento", "Como acompanho o andamento do meu pedido?"),
]
ORDEM = [c[1] for c in CAMPOS]
PERGUNTA = {c[1]: c[2] for c in CAMPOS}


def norm(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]+", " ", re.sub(r"\s+", " ", s)).strip()


def slugify(s):
    return re.sub(r"\s+", "-", norm(s))


def fetch(url, name, refresh):
    f = RAW / f"{name}.html"
    if f.exists() and not refresh:
        return f.read_text(encoding="utf-8")
    r = requests.get(url, headers={"User-Agent": UA}, timeout=40)
    r.raise_for_status()
    r.encoding = "utf-8"
    f.write_text(r.text, encoding="utf-8")
    time.sleep(PAUSA)
    return r.text


def clean_text(s):
    s = s.replace("\xa0", " ")
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r" *\n *", "\n", s)
    return re.sub(r"\n{3,}", "\n\n", s).strip()


def unwrap_google(url):
    """Remove o redirecionador do Google Docs (google.com/url?q=DESTINO&usg=...)."""
    u = urlparse(url)
    if u.netloc.endswith("google.com") and u.path == "/url":
        q = parse_qs(u.query).get("q")
        if q:
            return q[0]
    return url


def cell_to_text(td, page_url):
    """Converte uma célula em texto (parágrafos separados por \\n) e lista de links."""
    links = []
    for a in td.find_all("a", href=True):
        href = a["href"].strip()
        if href.startswith(("javascript:", "#")) or href == "mailto:":
            continue
        txt = clean_text(a.get_text(" ", strip=True))
        url = href if href.startswith("mailto:") else unwrap_google(urljoin(page_url, href))
        links.append({"texto": txt, "url": url})
        # embute a URL no texto, para o texto isolado nunca perder o destino
        if url.startswith("mailto:"):
            a.replace_with(url[7:])  # o próprio e-mail; texto original pode ter espaço indevido
        else:
            eh_url = not txt or txt == url or re.match(r"^(https?://|www\.)\S+$", txt)
            a.replace_with(url if eh_url else f"{txt} ({url})")
    # colapsa espaços de TODOS os nós de texto; só as quebras de bloco geram \n
    for node in list(td.find_all(string=True)):
        node.replace_with(re.sub(r"\s+", " ", str(node)))
    for tag in td.find_all(["p", "li", "div", "br", "ul", "ol", "tr"]):
        tag.insert_before("\n")
        tag.insert_after("\n")
    texto = td.get_text("")
    paras = [clean_text(l) for l in texto.split("\n")]
    paras = [l for l in paras if l]
    # dedup de links preservando ordem
    seen, uniq = set(), []
    for l in links:
        if l["url"] not in seen:
            seen.add(l["url"]); uniq.append(l)
    return "\n".join(paras), uniq


CLOAK = re.compile(r"<span id=\"cloak(\w+)\">.*?</span><script[^>]*>(.*?)</script>", re.S)


def decode_cloak(html):
    """Joomla 'cloaking': o e-mail é montado por JS. Decodifica concatenando as
    strings literais de addy_text<ID> (sem executar nada) e substitui pelo texto."""
    def sub(m):
        mm = re.search(r"addy_text" + m.group(1) + r"\s*=\s*(.+?);\s*document", m.group(2), re.S)
        if not mm:
            return m.group(0)
        partes = re.findall(r"'((?:[^'\\]|\\.)*)'", mm.group(1))
        return htmllib.unescape("".join(partes))
    return CLOAK.sub(sub, html)


def parse_service(html, url, card_title, ordem):
    soup = BeautifulSoup(decode_cloak(html), "lxml")
    art = soup.select_one("[itemprop=articleBody]")
    pub = soup.select_one("time[itemprop=datePublished]")
    mod = soup.select_one("time[itemprop=dateModified]")
    hits = soup.select_one("[itemprop=interactionCount]")
    titulo_orig = ""
    campos, links_por_campo, extras = {}, {}, {}
    for tr in art.find_all("tr"):
        tds = tr.find_all("td", recursive=False)
        if len(tds) == 1:  # linha de título/seção (colspan)
            t = clean_text(tds[0].get_text(" ", strip=True))
            if t.lower().startswith("compromissos"):
                continue
            if not titulo_orig:
                titulo_orig = t
            continue
        if len(tds) != 2:
            continue
        rotulo = clean_text(tds[0].get_text(" ", strip=True))
        if norm(rotulo).startswith("compromissos"):
            continue
        n = norm(rotulo)
        key = next((c[1] for c in CAMPOS if (n == c[0] if c[0] == "o que e" else n.startswith(c[0]))), None)
        texto, links = cell_to_text(tds[1], url)
        if key is None:
            extras[rotulo] = texto
            continue
        if key in campos:  # rótulo repetido: concatena
            campos[key] += "\n" + texto
            links_por_campo[key] += links
        else:
            campos[key], links_por_campo[key] = texto, links
        # texto solto no rótulo (ex.: "Prioridades de atendimento: Resolução ...)")
        resto = re.sub(r"^.*?:", "", rotulo, count=1).strip(" .") if ":" in rotulo else ""
        if resto and norm(resto) not in ("", norm(rotulo)) and len(resto) > 3 and key == "prioridades_de_atendimento":
            campos[key] = f"{campos[key]}\n(Trecho solto no rótulo da página original: {resto})"
    # título: remove numeração herdada ("11 - Acessar o PJe")
    titulo = re.sub(r"^\s*\d+\s*-\s*", "", titulo_orig or card_title)
    slug = url.rstrip("/").rsplit("/", 1)[-1]
    todos_links = []
    for k in ORDEM:
        for l in links_por_campo.get(k, []):
            if l["url"] not in {x["url"] for x in todos_links}:
                todos_links.append({**l, "campo": k})
    return {
        "id": slug,
        "ordem_no_indice": ordem,
        "titulo": titulo,
        "titulo_no_indice": card_title,
        "titulo_original_pagina": titulo_orig,
        "url": url,
        "publicado_em": pub["datetime"][:10] if pub and pub.has_attr("datetime") else None,
        "modificado_em": mod["datetime"][:10] if mod and mod.has_attr("datetime") else None,
        "campos": {k: campos.get(k, "") for k in ORDEM},
        "campos_extras": extras,
        "links": todos_links,
    }


# --- Diagnóstico de linguagem simples (heurístico, pt-BR) -------------------------------
JARGOES = ["outrossim", "mister", "mormente", "destarte", "consoante", "supracitado", "retromencionado",
           "ex officio", "in loco", "inter alia", "a posteriori", "o presente", "tal qual", "quando da",
           "por intermédio de", "mediante", "em face de", "colenda", "egrégio", "ora", "doravante",
           "sobrestar", "deferimento", "indeferimento", "dar ciência", "providenciar", "demandante",
           "jurisdicionado", "fazer jus", "estar a par", "preclusão", "supra", "infra", "vide", "dessarte"]
LINK_GENERICO = re.compile(r"^(clique aqui|aqui|saiba mais|leia mais|acesse|link|clique)$", re.I)


def silabas(palavra):
    p = norm(palavra).replace(" ", "")
    return max(1, len(re.findall(r"[aeiouy]+", p)))


def diagnostico(texto, links):
    sents = [s for s in re.split(r"(?<=[.!?;:])\s+|\n", texto) if re.search(r"\w", s)]
    palavras = re.findall(r"[A-Za-zÀ-ÿ0-9]+", re.sub(r"https?://\S+", "", texto))
    if not palavras:
        return None
    asl = len(palavras) / max(1, len(sents))
    asw = sum(silabas(w) for w in palavras) / len(palavras)
    flesch = 248.835 - 1.015 * asl - 84.6 * asw  # adaptação Martins et al. (1996) p/ português
    low = texto.lower()
    siglas = sorted(set(re.findall(r"\b[A-ZÁÉÍÓÚÂÊÔÃÕÇ]{2,}\b", texto)))
    return {
        "palavras": len(palavras),
        "sentencas": len(sents),
        "palavras_por_sentenca": round(asl, 1),
        "flesch_pt_aprox": round(flesch, 1),
        "sentencas_longas_gt25": sum(1 for s in sents if len(re.findall(r"\w+", s)) > 25),
        "jargoes": sorted({j for j in JARGOES if re.search(rf"\b{re.escape(j)}\b", low)}),
        "siglas": siglas,
        "links_com_texto_generico": [l["url"] for l in links if LINK_GENERICO.match(l["texto"] or "")],
        "links_sem_texto": [l["url"] for l in links if not l["texto"]],
        "links_com_url_como_texto": [l["url"] for l in links if re.match(r"^(https?://|www\.)\S+$", l["texto"] or "")],
    }


def build_chunks(s):
    """Um chunk por campo: autocontido, com contexto, pronto para embeddings/RAG."""
    out = []
    for k in ORDEM:
        txt = s["campos"][k]
        if not txt:
            continue
        pergunta = PERGUNTA[k]
        out.append({
            "chunk_id": f"{s['id']}::{k}",
            "servico_id": s["id"],
            "servico": s["titulo"],
            "campo": k,
            "pergunta_cidadao": pergunta,
            "url": s["url"],
            "texto": txt,
            # texto sugerido para embedding: contexto + conteúdo
            "texto_para_embedding": f"Serviço: {s['titulo']}\n{pergunta}\n{txt}",
        })
    return out


def to_markdown(servicos, coleta):
    L = ["# Carta de Serviços da Justiça do Trabalho de 1º e 2º Graus — TRT11", "",
         f"- Fonte: {INDEX_URL}",
         f"- Coletado em: {coleta}",
         f"- Total de serviços: {len(servicos)}", "", "## Índice", ""]
    for s in servicos:
        L.append(f"{s['ordem_no_indice']}. {s['titulo']}")
    for s in servicos:
        L += ["", "---", "", f"## {s['titulo']}", "", f"- ID: `{s['id']}`", f"- URL: {s['url']}",
              f"- Publicado em: {s['publicado_em']}", ""]
        for k in ORDEM:
            if s["campos"][k]:
                L += [f"### {PERGUNTA[k]}", f"*(campo: {k})*", "", s["campos"][k], ""]
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true")
    args = ap.parse_args()
    RAW.mkdir(exist_ok=True); DATA.mkdir(exist_ok=True)
    coleta = datetime.now(timezone.utc).isoformat(timespec="seconds")

    idx_html = fetch(INDEX_URL, "_indice", args.refresh)
    idx = BeautifulSoup(idx_html, "lxml")
    cards = idx.select("[itemprop=articleBody] a.service-card")
    if not cards:
        sys.exit("ERRO: nenhum cartão de serviço encontrado no índice (layout mudou?)")
    pag = idx.select_one("time[itemprop=datePublished]")
    servicos = []
    for i, a in enumerate(cards, 1):
        url = urljoin(BASE, a["href"])
        titulo = clean_text(a.get_text(" ", strip=True))
        html = fetch(url, url.rsplit("/", 1)[-1], args.refresh)
        s = parse_service(html, url, titulo, i)
        s["diagnostico_linguagem"] = {
            k: diagnostico(v, [l for l in s["links"] if l["campo"] == k]) for k, v in s["campos"].items() if v
        }
        s["texto_completo"] = "\n\n".join(
            f"{PERGUNTA[k]}\n{s['campos'][k]}" for k in ORDEM if s["campos"][k])
        servicos.append(s)
        print(f"[{i:02}/{len(cards)}] {s['titulo']}  ({sum(bool(v) for v in s['campos'].values())}/13 campos)")

    meta = {
        "fonte": INDEX_URL, "orgao": "Tribunal Regional do Trabalho da 11ª Região (TRT11)",
        "titulo": "Carta de Serviços da Justiça do Trabalho de 1º e 2º Graus",
        "publicado_em_pagina": pag["datetime"][:10] if pag else None,
        "coletado_em": coleta, "total_servicos": len(servicos),
        "campos": [{"campo": c[1], "rotulo_original": c[0], "pergunta_cidadao": c[2]} for c in CAMPOS],
    }
    (DATA / "carta_servicos.json").write_text(
        json.dumps({"metadados": meta, "servicos": servicos}, ensure_ascii=False, indent=2), encoding="utf-8")
    with open(DATA / "servicos.jsonl", "w", encoding="utf-8") as f:
        for s in servicos:
            f.write(json.dumps(s, ensure_ascii=False) + "\n")
    chunks = [c for s in servicos for c in build_chunks(s)]
    with open(DATA / "chunks.jsonl", "w", encoding="utf-8") as f:
        for c in chunks:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    (DATA / "carta_servicos.md").write_text(to_markdown(servicos, coleta), encoding="utf-8")
    with open(DATA / "servicos.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "titulo", "url", "publicado_em"] + ORDEM)
        for s in servicos:
            w.writerow([s["id"], s["titulo"], s["url"], s["publicado_em"]] + [s["campos"][k] for k in ORDEM])
    with open(DATA / "links.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["servico_id", "campo", "texto_do_link", "url"])
        for s in servicos:
            for l in s["links"]:
                w.writerow([s["id"], l["campo"], l["texto"], l["url"]])
    print(f"\n{len(servicos)} serviços, {len(chunks)} chunks → {DATA}")


if __name__ == "__main__":
    main()
