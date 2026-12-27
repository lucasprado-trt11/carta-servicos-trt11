/* Carta de Serviços · TRT11
   Site estático: lê window.CARTA (dados.js, gerado por build_site.py) e monta as telas pelo hash da URL.
   Todo texto entra no DOM por textContent: nada do dado vira HTML. */
(function () {
  "use strict";

  var D = window.CARTA;
  var main = document.getElementById("conteudo");
  var raiz = document.documentElement;
  var primeiraRota = true;
  var TITULO_SITE = "Carta de Serviços · Justiça do Trabalho · TRT da 11ª Região";

  var porId = {};
  D.servicos.forEach(function (s) { porId[s.id] = s; });
  var temaPorId = {};
  D.temas.forEach(function (t) { temaPorId[t.id] = t; });

  /* ---------- utilidades de DOM ---------- */
  function el(tag, attrs, filhos) {
    var n = document.createElement(tag);
    if (attrs) Object.keys(attrs).forEach(function (k) {
      if (k === "class") n.className = attrs[k];
      else if (k === "text") n.textContent = attrs[k];
      else n.setAttribute(k, attrs[k]);
    });
    (filhos || []).forEach(function (f) { if (f) n.appendChild(typeof f === "string" ? document.createTextNode(f) : f); });
    return n;
  }

  function linkExterno(url, texto) {
    var a = el("a", { href: url, target: "_blank", rel: "noopener" }, [texto]);
    a.appendChild(el("span", { class: "so-leitor", text: " (abre em outra aba)" }));
    return a;
  }

  var RE_URL = /(https?:\/\/[^\s<>]+)/g;
  var RE_EMAIL = /([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})/g;

  function limparUrl(u) {
    return u.replace(/[)\].,;:]+$/, "");
  }

  /* Transforma URLs e e-mails de um texto em links, mantendo o resto como texto. */
  function comLinks(texto) {
    var frag = document.createDocumentFragment();
    texto.split(RE_URL).forEach(function (parte, i) {
      if (i % 2 === 1) {
        var url = limparUrl(parte);
        var resto = parte.slice(url.length);
        frag.appendChild(linkExterno(url, url));
        if (resto) frag.appendChild(document.createTextNode(resto));
      } else if (parte) {
        parte.split(RE_EMAIL).forEach(function (p2, j) {
          if (j % 2 === 1) frag.appendChild(el("a", { href: "mailto:" + p2 }, [p2]));
          else if (p2) frag.appendChild(document.createTextNode(p2));
        });
      }
    });
    return frag;
  }

  /* Texto de um campo -> parágrafos e listas, sem mudar nenhuma palavra.
     Linhas "1 - ..." viram lista numerada; linhas seguintes sem número continuam o item anterior. */
  function blocoTexto(texto) {
    var caixa = document.createDocumentFragment();
    var linhas = texto.split("\n").map(function (l) { return l.trim(); }).filter(Boolean);
    var reNum = /^\d+\s*[-–.)]\s+/;
    var numeradas = linhas.filter(function (l) { return reNum.test(l); }).length;

    if (numeradas >= 2) {
      var ol = el("ol");
      var antes = [];
      var atual = null;
      linhas.forEach(function (l) {
        if (reNum.test(l)) {
          atual = el("li");
          atual.appendChild(comLinks(l.replace(reNum, "")));
          ol.appendChild(atual);
        } else if (atual) {
          atual.appendChild(el("br"));
          atual.appendChild(comLinks(l));
        } else {
          antes.push(l);
        }
      });
      antes.forEach(function (l) { var p = el("p"); p.appendChild(comLinks(l)); caixa.appendChild(p); });
      caixa.appendChild(ol);
    } else {
      var reTraco = /^[-•]\s+/;
      var ul = null;
      linhas.forEach(function (l) {
        if (reTraco.test(l)) {
          if (!ul) { ul = el("ul"); caixa.appendChild(ul); }
          var li = el("li");
          li.appendChild(comLinks(l.replace(reTraco, "")));
          ul.appendChild(li);
        } else {
          ul = null;
          var p = el("p");
          p.appendChild(comLinks(l));
          caixa.appendChild(p);
        }
      });
    }
    return caixa;
  }

  /* Se o campo "Onde acesso" tem um único endereço, devolve-o (vira botão). */
  function urlUnica(texto) {
    var achadas = (texto.match(RE_URL) || []).map(limparUrl);
    var unicas = achadas.filter(function (u, i) { return achadas.indexOf(u) === i; });
    return unicas.length === 1 ? unicas[0] : null;
  }

  function primeiraFrase(texto) {
    var t = texto.replace(/\s+/g, " ").trim();
    var m = t.match(/^(.{40,}?[.!?])(\s|$)/);
    var f = m ? m[1] : t;
    if (f.length > 200) f = f.slice(0, 200).replace(/\s+\S*$/, "") + "…";
    return f;
  }

  /* ---------- busca ---------- */
  function norm(s) {
    return s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9\s]/g, " ");
  }
  function fichas(s) { // pedaços normalizados do serviço, por peso
    return {
      forte: norm(s.titulo + " " + s.palavras),
      medio: norm((s.simples.paraQueServe || "") + " " + (s.simples.resumoCurto || "") + " " + (s.campos.o_que_e || "")),
      fraco: norm(Object.keys(s.campos).map(function (k) { return s.campos[k]; }).join(" "))
    };
  }
  var indice = D.servicos.map(function (s) { return { s: s, f: fichas(s) }; });
  var STOP = { de: 1, da: 1, do: 1, das: 1, dos: 1, a: 1, o: 1, e: 1, um: 1, uma: 1, para: 1, no: 1, na: 1, em: 1, que: 1, com: 1, os: 1, as: 1, eu: 1, quero: 1, preciso: 1 };

  function tokens(q) {
    return norm(q).split(/\s+/).filter(function (t) { return t && !STOP[t]; })
      .map(function (t) { return t.length > 3 ? t.replace(/s$/, "") : t; });
  }
  function conta(texto, t) { return (" " + texto).indexOf(" " + t) !== -1; }

  function buscar(q) {
    var ts = tokens(q);
    if (!ts.length) return [];
    var res = [];
    indice.forEach(function (it) {
      var pontos = 0, achou = 0;
      ts.forEach(function (t) {
        var p = conta(it.f.forte, t) ? 10 : conta(it.f.medio, t) ? 4 : conta(it.f.fraco, t) ? 1 : 0;
        if (p) achou++;
        pontos += p;
      });
      if (achou === ts.length) res.push({ s: it.s, pontos: pontos });
    });
    res.sort(function (a, b) { return b.pontos - a.pontos || a.s.titulo.localeCompare(b.s.titulo, "pt-BR"); });
    return res.map(function (r) { return r.s; });
  }

  /* ---------- peças de tela ---------- */
  function icone(caminho) {
    var ns = "http://www.w3.org/2000/svg";
    var svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("focusable", "false");
    var path = document.createElementNS(ns, "path");
    path.setAttribute("d", caminho);
    path.setAttribute("fill", "none");
    path.setAttribute("stroke", "currentColor");
    path.setAttribute("stroke-width", "2.2");
    path.setAttribute("stroke-linecap", "round");
    svg.appendChild(path);
    return svg;
  }

  function formBusca(valor, id) {
    var input = el("input", { type: "search", id: id, name: "q", autocomplete: "off", placeholder: window.matchMedia("(max-width: 480px)").matches ? "Ex.: audiência, PJe" : "Ex.: audiência, ouvidoria, acessar o PJe", enterkeyhint: "search" });
    input.value = valor || "";
    var enviar = el("button", { type: "submit", class: "busca__enviar", "aria-label": "Buscar" });
    enviar.appendChild(icone("M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM20 20l-4-4"));
    var form = el("form", { class: "busca", role: "search", "aria-label": "Buscar serviço" }, [
      el("label", { for: id, class: "so-leitor", text: "Busque pelo nome do serviço ou pelo que você quer fazer" }),
      el("div", { class: "busca__campo" }, [input, enviar])
    ]);
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var q = input.value.trim();
      location.hash = q ? "#/busca/" + encodeURIComponent(q) : "#/";
    });
    return form;
  }

  /* emoji decorativo: leitores de tela ignoram, o nome ao lado já diz tudo */
  function iconeTema(t) {
    var url = "url(img/icones/" + t.id + ".png)";
    return el("span", { class: "icone-tema", "aria-hidden": "true", style: "-webkit-mask-image:" + url + ";mask-image:" + url });
  }
  function emoji(e) { return el("span", { class: "emoji", "aria-hidden": "true", text: e }); }

  function etiquetaTema(t) {
    return el("span", { class: "etiqueta", "data-cor": t.cor }, [iconeTema(t), t.nome]);
  }

  function cartao(s, mostrarTema) {
    var li = el("li", { class: "cartao" });
    if (mostrarTema && temaPorId[s.tema]) li.appendChild(el("p", { class: "cartao__tema" }, [etiquetaTema(temaPorId[s.tema])]));
    li.appendChild(el("h3", { class: "cartao__titulo" }, [el("a", { href: "#/servico/" + s.id, text: s.titulo })]));
    li.appendChild(el("p", { class: "cartao__texto", text: s.simples.resumoCurto }));
    li.appendChild(el("p", { class: "cartao__meta", text: "Quanto tempo leva: " + s.simples.tempoCurto + "  ·  Quem responde: " + s.simples.quemRespondeCurto }));
    return li;
  }

  function encurta(t, n) { return t.length > n ? t.slice(0, n).replace(/[\s;,]+\S*$/, "") + "…" : t; }

  function lista(servicos, mostrarTema) {
    var ul = el("ul", { class: "lista" });
    servicos.forEach(function (s) { ul.appendChild(cartao(s, mostrarTema)); });
    return ul;
  }

  function titulo(texto) { document.title = texto + " · " + TITULO_SITE; }

  /* ---------- telas ---------- */
  function telaInicio() {
    titulo("Início");
    main.replaceChildren();

    var atalhos = el("ul");
    D.atalhos.forEach(function (a) {
      atalhos.appendChild(el("li", null, [el("a", { href: "#/servico/" + a.id }, [emoji(a.icone), a.texto])]));
    });

    main.appendChild(el("section", { class: "inicio", "aria-labelledby": "h-inicio" }, [
      el("div", { class: "container" }, [
        el("p", { class: "inicio__etiqueta", text: "Justiça do Trabalho · Amazonas e Roraima" }),
        el("h1", { id: "h-inicio", tabindex: "-1", text: "O que você procura?" }),
        formBusca("", "q-inicio"),
        el("nav", { class: "atalhos", "aria-label": "Atalhos" }, [atalhos])
      ])
    ]));

    /* mais acessados (seleção editorial enquanto não há dados de acesso) */
    var dest = D.destaques;
    if (dest && dest.ids.length) {
      var ol = el("ol", { class: "destaques" });
      dest.ids.forEach(function (id) {
        var sv = porId[id];
        if (!sv) return;
        var t = temaPorId[sv.tema];
        ol.appendChild(el("li", { class: "destaque", "data-cor": t.cor }, [
          el("a", { href: "#/servico/" + sv.id }, [
            el("span", { class: "destaque__corpo" }, [
              el("span", { class: "destaque__tema", text: t.nome }),
              el("span", { class: "destaque__titulo", text: sv.titulo }),
              el("span", { class: "destaque__texto", text: sv.simples.resumoCurto })
            ])
          ])
        ]));
      });
      var nota = dest.medido
        ? (dest.periodo ? "Período: " + dest.periodo + (dest.fonte ? ". Fonte: " + dest.fonte + "." : "") : "")
        : "";
      main.appendChild(el("section", { class: "secao secao--destaques", "aria-labelledby": "h-dest" }, [
        el("div", { class: "container" }, [
          el("h2", { id: "h-dest", text: dest.titulo }),
          ol,
          nota ? el("p", { class: "nota", text: nota }) : null
        ])
      ]));
    }

    var temas = el("ul", { class: "temas" });
    D.temas.forEach(function (t) {
      temas.appendChild(el("li", { class: "tema", "data-cor": t.cor }, [el("a", { href: "#/tema/" + t.id }, [
        iconeTema(t),
        el("span", { class: "tema__nome", text: t.nome }),
        el("span", { class: "tema__desc", text: t.descricao }),
        el("span", { class: "tema__qtd", text: t.servicos.length + (t.servicos.length === 1 ? " serviço" : " serviços") })
      ])]));
    });
    main.appendChild(el("section", { class: "secao", "aria-labelledby": "h-temas", style: "padding-top:0" }, [
      el("div", { class: "container" }, [el("h2", { id: "h-temas", text: "Navegue por categoria" }), temas])
    ]));

    var todos = el("ul", { class: "todos" });
    D.servicos.forEach(function (sv) { todos.appendChild(el("li", null, [el("a", { href: "#/servico/" + sv.id, text: sv.titulo })])); });
    main.appendChild(el("section", { class: "secao", "aria-labelledby": "h-todos", style: "padding-top:0" }, [
      el("div", { class: "container" }, [el("h2", { id: "h-todos", text: "Todos os serviços (" + D.servicos.length + ")" }), todos])
    ]));

    main.appendChild(secaoDados());
  }

  /* números do fim da página. Só entra número verdadeiro: o de acessos aparece quando o
     contador está ligado em config.js e responde. */
  function secaoDados() {
    function dado(valor, rotulo) { return el("li", { class: "dado" }, [el("span", { class: "dado__valor", text: valor }), el("span", { class: "dado__rotulo", text: rotulo })]); }
    var lista = el("ul", { class: "dados__lista" }, [
      dado(String(D.servicos.length), "serviços disponíveis"),
      dado(String(D.temas.length), "categorias"),
      dado(dataBr(D.meta.coletado_em), "última conferência no portal")
    ]);
    var codigo = (window.CARTA_CONFIG || {}).contador;
    if (codigo) {
      fetch("https://" + codigo + ".goatcounter.com/counter/TOTAL.json")
        .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
        .then(function (r) { lista.prepend(dado(r.count, "acessos ao site")); })
        .catch(function () { /* contador fora do ar: a seção fica sem esse número */ });
    }
    return el("section", { class: "dados", "aria-labelledby": "h-dados" }, [
      el("div", { class: "container" }, [el("h2", { id: "h-dados", text: "Carta de Serviços em números" }), lista])
    ]);
  }

  function telaBusca(q) {
    var achados = buscar(q);
    titulo("Busca: " + q);
    main.replaceChildren();

    var info = el("p", { class: "resultado-info", role: "status", "aria-live": "polite" });
    info.textContent = achados.length
      ? (achados.length === 1 ? "1 serviço encontrado" : achados.length + " serviços encontrados") + " para “" + q + "”."
      : "Não encontramos nenhum serviço para “" + q + "”.";

    var corpo = el("div", { class: "container" }, [
      el("h1", { class: "so-leitor", id: "h-busca", tabindex: "-1", text: "Resultado da busca" }),
      formBusca(q, "q-busca"),
      info
    ]);
    if (achados.length) {
      corpo.appendChild(lista(achados, true));
    } else {
      corpo.appendChild(el("div", { class: "vazio" }, [
        el("p", { text: "Dica: use uma palavra só, como “audiência” ou “senha”. Ou veja todos os serviços." }),
        el("p", null, [el("a", { href: "#/", text: "Ver todos os serviços e assuntos" })])
      ]));
    }
    main.appendChild(el("section", { class: "pagina-busca" }, [corpo]));
  }

  function migalhas(caminho, atual) {
    var ol = el("ol");
    caminho.forEach(function (c) { ol.appendChild(el("li", null, [el("a", { href: c[0], text: c[1] })])); });
    ol.appendChild(el("li", { "aria-current": "page", text: atual }));
    return el("nav", { class: "migalhas", "aria-label": "Você está em" }, [ol]);
  }

  function telaTema(id) {
    var t = temaPorId[id];
    if (!t) return telaNaoEncontrada();
    titulo(t.nome);
    main.replaceChildren();
    var servicos = t.servicos.map(function (i) { return porId[i]; });
    main.appendChild(el("div", { class: "container" }, [
      migalhas([["#/", "Início"]], t.nome),
      el("section", { class: "secao", style: "padding-top:1rem" }, [
        el("h1", { class: "titulo-secao", id: "h-tema", tabindex: "-1" }, [iconeTema(t), t.nome]),
        el("p", { text: t.descricao }),
        lista(servicos, false)
      ])
    ]));
  }

  /* ---------- página do serviço (linguagem simples) ---------- */
  function soDigitos(t) { return String(t).replace(/\D/g, ""); }

  function hrefCanal(c) {
    if (c.tipo === "telefone") { var d = soDigitos(c.valor); return "tel:" + (d.indexOf("0800") === 0 ? d : "+55" + d); }
    if (c.tipo === "whatsapp") return "https://wa.me/55" + soDigitos(c.valor);
    if (c.tipo === "email") return "mailto:" + c.valor;
    if (c.tipo === "link" || c.tipo === "video") return c.valor;
    return null;
  }
  var ROTULO_ACAO = { telefone: "Ligar", whatsapp: "Chamar no WhatsApp", email: "Escrever e-mail", link: "Abrir", video: "Entrar na sala" };

  function cartaoCanal(c) {
    var href = hrefCanal(c);
    var externo = c.tipo === "link" || c.tipo === "video" || c.tipo === "whatsapp";
    var corpo = el("div", { class: "canal__corpo" }, [el("p", { class: "canal__rotulo", text: c.rotulo })]);
    if (c.detalhe) corpo.appendChild(el("p", { class: "canal__detalhe", text: c.detalhe }));
    if (c.tipo === "telefone" || c.tipo === "whatsapp" || c.tipo === "email") {
      corpo.appendChild(el("p", { class: "canal__valor", text: c.valor }));
    } else if (c.tipo === "link" || c.tipo === "video") {
      var host = ""; try { host = new URL(c.valor).hostname; } catch (e) { host = ""; }
      if (host) corpo.appendChild(el("p", { class: "canal__detalhe", text: host }));
    } else {
      var p = el("p", { class: "canal__valor" }); p.appendChild(comLinks(c.valor)); corpo.appendChild(p);
    }
    var li = el("li", { class: "canal" }, [corpo]);
    if (href) {
      var a = el("a", { class: "botao botao--canal", href: href }, [ROTULO_ACAO[c.tipo] || "Abrir"]);
      a.setAttribute("aria-label", (ROTULO_ACAO[c.tipo] || "Abrir") + ": " + c.rotulo + (c.tipo === "telefone" || c.tipo === "whatsapp" || c.tipo === "email" ? " " + c.valor : ""));
      if (externo) { a.setAttribute("target", "_blank"); a.setAttribute("rel", "noopener"); }
      li.appendChild(a);
    }
    return li;
  }

  function listaCanais(itens) {
    var ul = el("ul", { class: "canais" });
    itens.forEach(function (c) { ul.appendChild(cartaoCanal(c)); });
    return ul;
  }

  function blocoCanais(sv) {
    var canais = sv.simples.canais || [];
    if (!canais.length) return null;
    var soltos = canais.filter(function (c) { return !c.grupo; });
    var grupos = [], porGrupo = {};
    canais.forEach(function (c) {
      if (!c.grupo) return;
      if (!porGrupo[c.grupo]) { porGrupo[c.grupo] = []; grupos.push(c.grupo); }
      porGrupo[c.grupo].push(c);
    });
    var titulo = sv.simples.canaisTitulo || "Onde e como pedir";
    var sec = el("section", { class: "passo-sec", "aria-labelledby": "h-canais" }, [el("h2", { id: "h-canais", text: titulo })]);
    if (soltos.length) sec.appendChild(listaCanais(soltos));
    grupos.forEach(function (g) {
      if (grupos.length >= 3) {
        var d = el("details", { class: "grupo" }, [el("summary", { text: g }), listaCanais(porGrupo[g])]);
        sec.appendChild(d);
      } else {
        sec.appendChild(el("h3", { class: "grupo__titulo", text: g }));
        sec.appendChild(listaCanais(porGrupo[g]));
      }
    });
    return sec;
  }

  function maisInfo(titulo, conteudo) {
    return el("details", { class: "mais" }, [el("summary", { text: titulo }), el("div", { class: "mais__corpo" }, [conteudo])]);
  }
  function paragrafo(texto) { var p = el("p"); p.appendChild(comLinks(texto)); return p; }

  function telaServico(id) {
    var s = porId[id];
    if (!s) return telaNaoEncontrada();
    titulo(s.titulo);
    main.replaceChildren();
    var m = s.simples;
    var tema = temaPorId[s.tema];

    var topo = [
      migalhas([["#/", "Início"], ["#/tema/" + tema.id, tema.nome]], s.titulo),
      el("p", { class: "servico__tema" }, [etiquetaTema(tema)]),
      el("h1", { class: "servico__titulo", id: "h-servico", tabindex: "-1", text: s.titulo }),
      el("p", { class: "lead", text: m.paraQueServe })
    ];
    if (m.paraQuem) topo.push(el("p", { class: "paraquem" }, [el("strong", { text: "Para quem: " }), m.paraQuem]));

    var fatos = el("dl", { class: "fatos", "data-cor": tema.cor }, [
      el("div", { class: "fato" }, [el("dt", { text: "Quanto tempo leva" }), el("dd", { text: m.tempoCurto })]),
      el("div", { class: "fato" }, [el("dt", { text: "Quem responde" }), el("dd", { text: m.quemRespondeCurto })])
    ]);
    topo.push(fatos);

    if (m.acaoPrincipal) {
      var btn = el("a", { class: "botao botao--grande", href: m.acaoPrincipal.url, target: "_blank", rel: "noopener" }, [m.acaoPrincipal.rotulo]);
      btn.appendChild(el("span", { class: "so-leitor", text: " (abre em outra aba)" }));
      topo.push(el("p", { class: "acao" }, [btn]));
    }

    var corpo = [];
    if (m.antes && m.antes.length) {
      var ul = el("ul", { class: "checklist" });
      m.antes.forEach(function (t) { var li = el("li"); li.appendChild(comLinks(t)); ul.appendChild(li); });
      corpo.push(el("section", { class: "passo-sec", "aria-labelledby": "h-antes" }, [el("h2", { id: "h-antes", text: "O que você precisa ter" }), ul]));
    }
    if (m.passos && m.passos.length) {
      var ol = el("ol", { class: "passos" });
      m.passos.forEach(function (t) { var li = el("li"); li.appendChild(comLinks(t)); ol.appendChild(li); });
      corpo.push(el("section", { class: "passo-sec", "aria-labelledby": "h-passos" }, [el("h2", { id: "h-passos", text: "Como fazer" }), ol]));
    }
    var canais = blocoCanais(s);
    if (canais) corpo.push(canais);
    if (m.atencao) {
      var at = el("div", { class: "atencao", role: "note" }, [el("strong", { text: "Atenção: " })]);
      at.appendChild(comLinks(m.atencao));
      corpo.push(at);
    }

    /* informações complementares, recolhidas para a página não pesar */
    var extras = [];
    if (m.tempo) extras.push(maisInfo("Detalhes sobre prazo e espera", paragrafo(m.tempo)));
    if (m.quemResponde) extras.push(maisInfo("Quem responde pelo serviço", paragrafo(m.quemResponde)));
    if (m.prioridade) extras.push(maisInfo("Quem tem prioridade no atendimento", paragrafo(m.prioridade)));
    if (m.acompanhar) extras.push(maisInfo("Como acompanhar o seu pedido", paragrafo(m.acompanhar)));
    if (m.opiniao) extras.push(maisInfo("Como dar sua opinião sobre o serviço", paragrafo(m.opiniao)));
    (m.links || []).forEach(function (l) { extras.push(el("p", { class: "extra-link" }, [linkExterno(l.url, l.rotulo)])); });

    var completo = el("div");
    D.campos.forEach(function (campo) {
      var texto = s.campos[campo.id];
      if (!texto) return;
      var sec = el("section", { class: "original" }, [el("h3", { text: campo.pergunta })]);
      sec.appendChild(blocoTexto(texto));
      completo.appendChild(sec);
    });
    extras.push(maisInfo("Texto completo da Carta de Serviços", completo));

    var extrasBox = el("section", { class: "extras", "aria-labelledby": "h-mais" }, [el("h2", { id: "h-mais", text: "Mais informações" })].concat(extras));

    var revisao = m.revisado_por
      ? "Texto em linguagem simples, revisado por " + m.revisado_por + (m.revisado_em ? " em " + dataBr(m.revisado_em) : "") + "."
      : "Texto em linguagem simples, ainda sem revisão da unidade responsável. Em caso de dúvida, vale o texto completo da Carta.";
    var btnImprimir = el("button", { type: "button", class: "botao botao--vazado", text: "Imprimir esta página" });
    btnImprimir.addEventListener("click", function () { window.print(); });
    var rodape = el("div", { class: "ajuda" }, [
      el("p", { text: revisao }),
      el("p", null, ["Carta de Serviços publicada em " + dataBr(s.publicado_em) + ". ", linkExterno(s.url, "Ver a página original no portal")]),
      el("p", null, [el("strong", { text: "Encontrou algo errado ou desatualizado? " }), "Fale com a ", el("a", { href: "#/servico/registrar-manifestacao-na-ouvidoria", text: "Ouvidoria" }), "."]),
      el("div", { class: "acoes" }, [btnImprimir, el("a", { class: "botao botao--vazado", href: "#/", text: "Buscar outro serviço" })])
    ]);

    main.appendChild(el("div", { class: "container container--servico" }, topo.concat(corpo, [extrasBox, rodape])));
  }

  function telaNaoEncontrada() {
    titulo("Página não encontrada");
    main.replaceChildren();
    main.appendChild(el("div", { class: "container secao" }, [
      el("h1", { class: "titulo-secao", id: "h-404", tabindex: "-1", text: "Não achamos esta página" }),
      el("p", null, [el("a", { href: "#/", text: "Voltar ao início e buscar de novo" })])
    ]));
  }

  function dataBr(iso) {
    var m = (iso || "").match(/^(\d{4})-(\d{2})-(\d{2})/);
    return m ? m[3] + "/" + m[2] + "/" + m[1] : (iso || "data não informada");
  }

  /* ---------- contagem de acessos (opcional) ----------
     Desligada por padrão. Para ligar, preencha "contador" em docs/config.js com o código do seu
     GoatCounter (ex.: "cartatrt11" para cartatrt11.goatcounter.com). Não usa cookies e não envia o
     que a pessoa digitou na busca: só o caminho da página (/, /servico/<código>, /tema/<código>). */
  var CFG = window.CARTA_CONFIG || {};
  var contadorPronto = false;
  var filaContagem = [];
  function enviaContagem(c) { window.goatcounter.count({ path: c.path, title: c.title }); }
  if (CFG.contador) {
    var sc = document.createElement("script");
    sc.async = true;
    sc.src = "https://gc.zgo.at/count.js";
    sc.setAttribute("data-goatcounter", "https://" + CFG.contador + ".goatcounter.com/count");
    sc.setAttribute("data-goatcounter-settings", JSON.stringify({ no_onload: true }));
    sc.onload = function () { contadorPronto = true; filaContagem.forEach(enviaContagem); filaContagem = []; };
    document.head.appendChild(sc);
  }
  function contar(rota) {
    if (!CFG.contador) return;
    var m = rota.match(/^\/(servico|tema)\/([^/]+)/);
    var item = { path: m ? "/" + m[1] + "/" + m[2] : rota.indexOf("/busca/") === 0 ? "/busca" : "/", title: document.title };
    if (contadorPronto) enviaContagem(item); else filaContagem.push(item);
  }

  /* ---------- roteador ---------- */
  function rotear() {
    var h;
    try { h = decodeURIComponent((location.hash || "#/").slice(1)); } catch (e) { h = "/"; }
    var m;
    if ((m = h.match(/^\/servico\/(.+)$/))) telaServico(m[1]);
    else if ((m = h.match(/^\/tema\/(.+)$/))) telaTema(m[1]);
    else if ((m = h.match(/^\/busca\/(.+)$/))) telaBusca(m[1]);
    else telaInicio();

    contar(h);
    window.scrollTo(0, 0);
    if (!primeiraRota) {
      var h1 = main.querySelector("h1");
      if (h1) h1.focus({ preventScroll: true });
    }
    primeiraRota = false;
  }
  window.addEventListener("hashchange", rotear);

  /* ---------- opções de leitura (tamanho da letra e contraste) ---------- */
  var guarda = {
    get: function (k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
    set: function (k, v) { try { localStorage.setItem(k, v); } catch (e) { /* dentro de um iframe o navegador pode bloquear */ } }
  };
  var escala = parseFloat(guarda.get("carta-escala")) || 1;
  function aplicaEscala() { raiz.style.setProperty("--escala", escala); guarda.set("carta-escala", escala); }
  document.getElementById("fonte-mais").addEventListener("click", function () { escala = Math.min(1.5, +(escala + 0.125).toFixed(3)); aplicaEscala(); });
  document.getElementById("fonte-menos").addEventListener("click", function () { escala = Math.max(0.875, +(escala - 0.125).toFixed(3)); aplicaEscala(); });
  aplicaEscala();

  var btnContraste = document.getElementById("contraste");
  function aplicaContraste(on) {
    raiz.classList.toggle("alto-contraste", on);
    btnContraste.setAttribute("aria-pressed", on ? "true" : "false");
    guarda.set("carta-contraste", on ? "1" : "0");
  }
  var pref = guarda.get("carta-contraste");
  aplicaContraste(pref === "1" || (pref === null && window.matchMedia && window.matchMedia("(prefers-contrast: more)").matches));
  btnContraste.addEventListener("click", function () { aplicaContraste(!raiz.classList.contains("alto-contraste")); });

  document.getElementById("rodape-data").textContent =
    "Informações conferidas no portal em " + dataBr(D.meta.coletado_em) + ".";

  rotear();
})();
