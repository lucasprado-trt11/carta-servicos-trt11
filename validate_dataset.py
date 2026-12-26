#!/usr/bin/env python3
"""Valida o dataset gerado: campos obrigatórios, duplicatas, links, chunks e resíduos de scraping."""
import json, re, sys
from pathlib import Path
D = Path(__file__).parent / "data"
d = json.load(open(D / "carta_servicos.json", encoding="utf-8"))
sv, erros = d["servicos"], []
ok = lambda c, m: c or erros.append(m)
ok(len(sv) == d["metadados"]["total_servicos"] > 0, "total_servicos inconsistente")
ok(len({s["id"] for s in sv}) == len(sv), "ids duplicados")
ok(len({s["url"] for s in sv}) == len(sv), "urls duplicadas")
for s in sv:
    for k, v in s["campos"].items():
        ok(v.strip(), f"{s['id']}: campo vazio {k}")
        ok("protegido de spambots" not in v, f"{s['id']}: resíduo de cloaking em {k}")
        ok("google.com/url?" not in v, f"{s['id']}: redirecionador Google em {k}")
        ok(not re.search(r"<[a-z/][^>]*>", v), f"{s['id']}: HTML em {k}")
    ok(s["titulo"] and not re.match(r"^\d+\s*-", s["titulo"]), f"{s['id']}: título inválido")
    for l in s["links"]:
        ok(re.match(r"^(https?://|mailto:)\S+$", l["url"]), f"{s['id']}: link inválido {l['url']}")
ch = [json.loads(l) for l in open(D / "chunks.jsonl", encoding="utf-8")]
ok(len({c["chunk_id"] for c in ch}) == len(ch), "chunk_id duplicado")
ok(len(ch) == sum(len(s["campos"]) for s in sv), "nº de chunks != serviços x campos")
print(f"serviços={len(sv)} chunks={len(ch)} links={sum(len(s['links']) for s in sv)}")
if erros:
    print("\n".join("ERRO: " + e for e in erros)); sys.exit(1)
print("OK: dataset válido")
