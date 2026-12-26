#!/usr/bin/env python3
"""Confere data/simplificado.json contra o texto original da Carta (data/servicos.jsonl).

Regra de fidelidade (nota LS-IA03 da base de linguagem simples): a versão simples não pode
conter fato que não esteja no original. Para cada serviço, o script verifica se TODO endereço,
e-mail, telefone, prazo, horário, artigo/número de norma e outro número do texto simples existe
no texto original. Depois lista o que o original tem e a versão simples não menciona (aviso, não erro:
o texto completo continua disponível na página).

Uso:  python3 validar_simplificado.py          (sai com código 1 se houver ERRO)
"""
import json
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).parent


def textos(o):
    if isinstance(o, str):
        yield o
    elif isinstance(o, dict):
        for k, v in o.items():
            if k in ("tipo", "revisado_por", "revisado_em"):
                continue
            yield from textos(v)
    elif isinstance(o, list):
        for v in o:
            yield from textos(v)


def limpa_url(u):
    return re.sub(r"[)\].,;:]+$", "", u).rstrip("/").lower()


RE_URL = re.compile(r"https?\s*://[^\s<>]+", re.I)
RE_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
RE_TEL = re.compile(r"(?:\(\s*(?:0XX)?\d{2}\s*\)\s*)?(?:9\s?)?\d{4,5}\s?-\s?\d{4}|0800\s?\d{3}\s?\d{4}")
RE_PRAZO = re.compile(r"\b(\d+)\s*(dias|minutos|horas)\b", re.I)
RE_HORA = re.compile(r"\b(\d{1,2})h(\d{2})?(?:min)?\b")
RE_NORMA = re.compile(r"(?:nº|n\.º|art\.)\s*([\d./-]+)", re.I)
RE_NUM = re.compile(r"\d+")


def extrai(texto):
    t = re.sub(r"(https?)\s+://", r"\1://", texto)
    urls = {limpa_url(u.replace(" ", "")) for u in RE_URL.findall(t)}
    t2 = RE_URL.sub(" ", t)
    emails = {e.lower() for e in RE_EMAIL.findall(t2)}
    t2 = RE_EMAIL.sub(" ", t2)
    tels = [re.sub(r"\D", "", x) for x in RE_TEL.findall(t2)]
    t2 = RE_TEL.sub(" ", t2)
    prazos = {(n, u.lower()) for n, u in RE_PRAZO.findall(t2)}
    horas = {(h, m or "00") for h, m in RE_HORA.findall(t2)}
    normas = {n.strip(".-/") for n in RE_NORMA.findall(t2)}
    resto = RE_PRAZO.sub(" ", RE_HORA.sub(" ", t2))
    nums = {int(n) for n in RE_NUM.findall(resto)}
    return {"urls": urls, "emails": emails, "tels": tels, "prazos": prazos, "horas": horas, "normas": normas, "nums": nums}


def tel_existe(tel, original_txt, original_digitos):
    local = tel[-9:] if len(tel) >= 11 and tel[-9] == "9" else tel[-8:]
    if local in original_digitos:
        return True
    pref, fim = local[:-4], local[-4:]
    # "3621-7415/7335" ou "3621 7225 / 7253": mesmo prefixo, final listado depois
    for m in re.finditer(re.escape(pref[:4]) if len(pref) >= 4 else pref, original_txt):
        janela = original_txt[m.start(): m.start() + 60]
        if fim in janela:
            return True
    return False


def main():
    simples = json.loads((RAIZ / "data" / "simplificado.json").read_text(encoding="utf-8"))
    servicos = {}
    for l in (RAIZ / "data" / "servicos.jsonl").read_text(encoding="utf-8").splitlines():
        if l.strip():
            s = json.loads(l)
            servicos[s["id"]] = s

    erros = avisos = 0
    for sid, srv in servicos.items():
        if sid not in simples:
            print(f"ERRO  {sid}: sem versão simples")
            erros += 1
            continue
        orig_txt = "\n".join(srv["campos"].values())
        orig_txt = re.sub(r"(https?)\s+://", r"\1://", orig_txt)
        orig_dig = re.sub(r"\D", "", orig_txt)
        o = extrai(orig_txt)
        v_txt = "\n".join(textos(simples[sid]))
        v = extrai(v_txt)
        titulo = srv["titulo"]
        msgs = []

        for u in sorted(v["urls"] - o["urls"]):
            msgs.append(("ERRO", f"endereço não está no original: {u}"))
        for e in sorted(v["emails"] - o["emails"]):
            msgs.append(("ERRO", f"e-mail não está no original: {e}"))
        for t in v["tels"]:
            if not tel_existe(t, orig_txt, orig_dig):
                msgs.append(("ERRO", f"telefone não está no original: {t}"))
        for p in sorted(v["prazos"] - o["prazos"]):
            msgs.append(("ERRO", f"prazo/duração não está no original: {p[0]} {p[1]}"))
        for h in sorted(v["horas"] - o["horas"]):
            msgs.append(("ERRO", f"horário não está no original: {h[0]}h{h[1]}"))
        for n in sorted(v["normas"] - o["normas"]):
            msgs.append(("ERRO", f"norma/artigo não está no original: {n}"))
        for n in sorted(v["nums"] - o["nums"]):
            msgs.append(("ERRO", f"número não está no original: {n}"))

        # o que o original tem e a versão simples não menciona
        for u in sorted(o["urls"] - v["urls"]):
            msgs.append(("AVISO", f"endereço do original não aparece na versão simples: {u}"))
        for e in sorted(o["emails"] - v["emails"]):
            msgs.append(("AVISO", f"e-mail do original não aparece: {e}"))
        for p in sorted(o["prazos"] - v["prazos"]):
            msgs.append(("AVISO", f"prazo do original não aparece: {p[0]} {p[1]}"))
        for h in sorted(o["horas"] - v["horas"]):
            msgs.append(("AVISO", f"horário do original não aparece: {h[0]}h{h[1]}"))

        e = [m for m in msgs if m[0] == "ERRO"]
        a = [m for m in msgs if m[0] == "AVISO"]
        erros += len(e)
        avisos += len(a)
        marca = "ERRO " if e else ("aviso" if a else "ok   ")
        print(f"{marca} {titulo}")
        for tipo, m in msgs:
            print(f"        {tipo}: {m}")

    print(f"\n{erros} erro(s), {avisos} aviso(s).")
    sys.exit(1 if erros else 0)


if __name__ == "__main__":
    main()
