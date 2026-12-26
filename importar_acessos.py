#!/usr/bin/env python3
"""Atualiza data/mais_acessados.json a partir de uma exportação CSV de acessos.

Uso:
  python3 importar_acessos.py exportacao.csv --periodo "jan a dez/2026" --fonte "GoatCounter"
  python3 build_site.py        # regenera docs/dados.js
  git add -A && git commit -m "Atualiza mais acessados" && git push

O CSV pode vir de qualquer ferramenta de estatística (GoatCounter, Google Analytics, estatística do
portal ou do Google Sites). Basta ter uma coluna com a página (endereço ou título) e uma com o número
de acessos. O script descobre as colunas pelo nome do cabeçalho, entende separador "," ou ";" e
números como "1.234". Cada linha é ligada a um serviço pelo código do serviço no endereço
(ex.: /servico/acessar-o-pje-csc) ou pelo título da página. Linhas que não casam são listadas, e
nenhum número é inventado: serviço sem acesso registrado não entra no ranking.
"""
import argparse
import csv
import json
import re
import sys
import unicodedata
from pathlib import Path

RAIZ = Path(__file__).parent
SAIDA = RAIZ / "data" / "mais_acessados.json"

COL_TEXTO = re.compile(r"(p[aá]gina|caminho|path|url|endere|t[ií]tulo|title|page)", re.I)
COL_NUMERO = re.compile(r"(acesso|visualiz|views|pageview|hits|sess[oõ]es|cliques|visitas)", re.I)


def norm(t: str) -> str:
    t = unicodedata.normalize("NFD", t.lower())
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in t if unicodedata.category(c) != "Mn")).strip()


def numero(valor: str):
    v = valor.strip().replace("\u00a0", "").replace(" ", "")
    if not v:
        return None
    if re.fullmatch(r"\d{1,3}(\.\d{3})+", v):  # 1.234 (milhar em pt-BR)
        v = v.replace(".", "")
    elif re.fullmatch(r"\d{1,3}(,\d{3})+", v):  # 1,234 (milhar em inglês)
        v = v.replace(",", "")
    v = v.replace(",", ".")
    try:
        return float(v)
    except ValueError:
        return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csv", type=Path)
    ap.add_argument("--periodo", default="", help='texto exibido no site, ex.: "jan a dez/2026"')
    ap.add_argument("--fonte", default="", help='de onde vieram os números, ex.: "GoatCounter"')
    ap.add_argument("--coluna-pagina", help="nome exato da coluna da página (se a detecção errar)")
    ap.add_argument("--coluna-acessos", help="nome exato da coluna de acessos (se a detecção errar)")
    a = ap.parse_args()

    texto = a.csv.read_text(encoding="utf-8-sig")
    try:
        dialeto = csv.Sniffer().sniff(texto[:4096], delimiters=",;\t")
    except csv.Error:
        dialeto = csv.excel
    linhas = list(csv.DictReader(texto.splitlines(), dialect=dialeto))
    if not linhas:
        sys.exit("CSV vazio.")
    cab = list(linhas[0].keys())

    c_txt = a.coluna_pagina or next((c for c in cab if COL_TEXTO.search(c)), None)
    c_num = a.coluna_acessos or next((c for c in cab if COL_NUMERO.search(c)), None)
    if not c_txt or not c_num:
        sys.exit(f"Não achei as colunas. Cabeçalho: {cab}. Use --coluna-pagina e --coluna-acessos.")
    print(f"Colunas usadas: página = {c_txt!r}, acessos = {c_num!r}")

    servicos = [json.loads(l) for l in (RAIZ / "data" / "servicos.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    por_id = {s["id"]: s for s in servicos}
    por_titulo = {norm(s["titulo"]): s["id"] for s in servicos}

    soma, sem_par = {}, []
    for l in linhas:
        pagina, n = (l.get(c_txt) or "").strip(), numero(l.get(c_num) or "")
        if not pagina or n is None:
            continue
        achado = next((i for i in por_id if i in pagina.lower()), None)
        if not achado:
            t = norm(pagina)
            achado = por_titulo.get(t) or next((i for tt, i in por_titulo.items() if t.startswith(tt)), None)
        if achado:
            soma[achado] = soma.get(achado, 0) + n
        else:
            sem_par.append((pagina, n))

    if not soma:
        sys.exit("Nenhuma linha casou com um serviço. Confira se o CSV tem o endereço (/servico/<codigo>) ou o título.")

    itens = [{"id": i, "acessos": int(round(n))} for i, n in sorted(soma.items(), key=lambda x: -x[1])]
    SAIDA.write_text(json.dumps({"periodo": a.periodo, "fonte": a.fonte, "itens": itens}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"\n{len(itens)} serviços com acessos (gravado em {SAIDA.relative_to(RAIZ)}):")
    for it in itens:
        print(f"  {it['acessos']:>8}  {por_id[it['id']]['titulo']}")
    sem_acesso = [s["titulo"] for s in servicos if s["id"] not in soma]
    if sem_acesso:
        print(f"\nSem acesso registrado ({len(sem_acesso)}): " + "; ".join(sem_acesso))
    if sem_par:
        print(f"\nLinhas que não casaram com nenhum serviço ({len(sem_par)}), ignoradas:")
        for p, n in sem_par[:10]:
            print(f"  {int(n):>8}  {p[:80]}")
    print("\nPróximo passo: python3 build_site.py")


if __name__ == "__main__":
    main()
