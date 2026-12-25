"use strict";
const $ = (s, r = document) => r.querySelector(s);
const chave = location.hash.slice(1);
history.replaceState(null, "", "/");
let estado = null, catalogo = null, relatorio = null;

const el = (tag, attrs = {}, ...filhos) => {
  const e = Object.assign(document.createElement(tag), attrs);
  e.append(...filhos);
  return e;
};
const recado = (t) => { $("#recado").textContent = t || ""; $("#recado").hidden = !t; };

async function chamar(comando, dados = {}, arquivo = null) {
  recado("");
  const headers = { "X-Chave": chave };
  if (arquivo) headers["X-Dados"] = encodeURIComponent(JSON.stringify(dados));
  const r = await fetch("/api/" + comando, { method: "POST", headers, body: arquivo || JSON.stringify(dados) })
    .catch(() => { throw new Error("O programa foi encerrado. Abra-o de novo."); });
  const j = await r.json();
  if (!r.ok) throw new Error(j.erro);
  return j;
}
// Toda ação passa por aqui: mostra o erro e trava o botão enquanto trabalha.
const acao = (f) => async (ev) => {
  const b = ev?.currentTarget;
  if (b?.tagName === "BUTTON") b.disabled = true;
  document.body.style.cursor = "progress";
  try { await f(ev); } catch (e) { recado(e.message); scrollTo({ top: 0 }); }
  document.body.style.cursor = "";
  if (b?.tagName === "BUTTON" && b.id !== "gerar") b.disabled = false;
  else ajustarGerar();
};
const salvar = (nome, b64) => {
  const url = URL.createObjectURL(new Blob([Uint8Array.from(atob(b64), (c) => c.charCodeAt(0))]));
  el("a", { href: url, download: nome }).click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
};
const escolhidos = () => [...document.querySelectorAll("#perfis input:checked")].map((i) => i.value);
const ACOES = { travar: "sempre protege", preservar: "mantém, a análise depende", proteger: "protege", alertar: "pede decisão", manter: "mantém" };

function ajustarGerar() {
  $("#gerar").disabled = !estado || !$("#revisei").checked || estado.entidades.some((e) => e.acao === "decidir");
}
function mostrar(novo) {
  const topo = $("#texto").scrollTop, mesmo = estado && estado.texto === novo.texto, topoLista = $("#lista").scrollTop;
  estado = novo;
  $("#revisei").checked = false;
  $("#resultado").hidden = true;
  $(".final").hidden = $(".legenda").hidden = $("#regras").hidden = false;
  desenharTexto();
  desenharLista();
  $("#texto").scrollTop = mesmo ? topo : 0;
  $("#lista").scrollTop = mesmo ? topoLista : 0;
  $("#avisos").replaceChildren(...estado.avisos.map((a) => el("p", { className: "aviso", textContent: a })));
  const faltam = estado.sugeridos.filter((p) => !estado.perfis.includes(p)), s = $("#sugestao");
  s.hidden = !faltam.length;
  if (faltam.length) {
    s.replaceChildren("Parece caber: " + faltam.map((p) => catalogo.perfis[p].nome).join(", ") + ". ",
      el("button", { className: "claro", textContent: "Aplicar", onclick: acao(async () => {
        faltam.forEach((p) => { $(`#perfis input[value=${p}]`).checked = true; });
        mostrar(await chamar("perfis", { perfis: escolhidos() }));
      }) }));
  }
  $("#regras tbody").replaceChildren(...Object.entries(estado.regras).map(([c, r]) => el("tr", {},
    el("td", { textContent: catalogo.categorias[c] }), el("td", { textContent: ACOES[r.acao] + (r.por.length ? ` (${r.por.join(", ")})` : "") }))));
  const r = estado.risco;
  $("#risco").textContent = `Risco de reconhecer alguém pelo contexto: ${r.nivel}.` + (r.pistas.length ? ` Ficaram no texto: ${r.pistas.join(", ").toLowerCase()}.` : "");
  ajustarGerar();
}
function desenharTexto() {
  const partes = [], trechos = estado.entidades.flatMap((e) => e.trechos.map(([i, f]) => [i, f, e])).sort((a, b) => a[0] - b[0]);
  // As posições vêm do Python, que conta caracteres e não unidades UTF-16.
  const letras = Array.from(estado.texto), corte = (a, b) => letras.slice(a, b).join("");
  let pos = 0;
  for (const [i, f, e] of trechos) {
    partes.push(corte(pos, i), el("mark", { className: e.acao, textContent: corte(i, f), title: `${e.rotulo}: ${e.acao === "manter" ? "mantido" : e.marcador}`, onclick: () => focar(e.id, true) }));
    partes.at(-1).dataset.id = e.id;
    pos = f;
  }
  $("#texto").replaceChildren(...partes, corte(pos));
}
function focar(id, naLista) {
  document.querySelectorAll(".foco").forEach((m) => m.classList.remove("foco"));
  const marcas = document.querySelectorAll(`mark[data-id="${id}"]`);
  marcas.forEach((m) => m.classList.add("foco"));
  (naLista ? $(`.item[data-id="${id}"]`) : marcas[0])?.scrollIntoView({ block: "center" });
}
async function decidir(ids, dados) {
  try { mostrar(await chamar("decidir", { ids, ...dados })); } catch (e) {
    if (e.message !== "TRAVA") throw e;
    if (confirm("Este tipo de dado é sempre protegido. Deixe à mostra só se não for realmente esse tipo de dado. Confirma?")) {
      mostrar(await chamar("decidir", { ids, ...dados, confirmo: true }));
    }
  }
}
function desenharLista() {
  const ordem = { decidir: 0, proteger: 1, manter: 2 }, n = (a) => estado.entidades.filter((e) => e.acao === a).length;
  $("#resumo").textContent = `${n("decidir")} para decidir, ${n("proteger")} protegidos, ${n("manter")} mantidos.`;
  $("#proteger-alertas").hidden = !n("decidir");
  $("#lista").replaceChildren(...[...estado.entidades].sort((a, b) => ordem[a.acao] - ordem[b.acao] || a.id - b.id).map((e) => {
    const marcador = el("input", { value: e.marcador, title: "Repita o marcador de outra pessoa para unir as duas", onchange: acao(() => decidir([e.id], { marcador: marcador.value })) });
    marcador.setAttribute("aria-label", "Marcador");
    const botao = (texto, d) => el("button", { className: "claro", textContent: texto, onclick: acao(() => decidir([e.id], { decisao: d })) });
    const linha = el("div", { className: "linha" });
    if (e.acao !== "manter") linha.append(marcador);
    if (e.acao !== "proteger") linha.append(botao("Proteger", "proteger"));
    if (e.acao !== "manter") linha.append(botao("Manter", "manter"));
    const caixa = el("div", { className: "item " + e.acao },
      el("b", { textContent: e.formas.join(" / ") }), el("small", { textContent: `${e.rotulo}, ${e.trechos.length}×` }));
    if (e.aviso) caixa.append(el("small", { textContent: "⚠ " + e.aviso }));
    linha.append(el("button", { className: "claro", textContent: "Ver", onclick: () => focar(e.id, false) }));
    caixa.append(linha);
    caixa.dataset.id = e.id;
    return caixa;
  }));
}

$("#arquivo").onchange = acao(async (ev) => {
  const a = ev.target.files[0];
  if (a) mostrar(await chamar("analisar", { nome: a.name, perfis: escolhidos(), continuar: $("#continuar").checked }, a));
});
$("#proteger-alertas").onclick = acao(() => decidir(estado.entidades.filter((e) => e.acao === "decidir").map((e) => e.id), { decisao: "proteger" }));
$("#revisei").onchange = ajustarGerar;
$("#gerar").onclick = acao(async () => {
  const r = await chamar("gerar");
  $("#limpo").value = r.limpo;
  relatorio = r.relatorio;
  $("#resultado").hidden = false;
  $("#resultado").scrollIntoView();
});
$("#copiar").onclick = acao(async (ev) => {
  const b = ev.currentTarget;
  await navigator.clipboard.writeText("Os termos entre colchetes, como [PESSOA_1], substituem dados protegidos. Mantenha-os exatamente como estão e não tente deduzir a quem se referem.\n\n" + $("#limpo").value);
  b.textContent = "Copiado";
});
document.querySelectorAll("[data-formato]").forEach((b) => { b.onclick = acao(async () => salvar(`texto-limpo.${b.dataset.formato}`, (await chamar("baixar", { formato: b.dataset.formato })).arquivo)); });
$("#relatorio").onclick = () => salvar("relatorio.json", btoa(String.fromCharCode(...new TextEncoder().encode(JSON.stringify(relatorio, null, 2)))));
$("#guardar").onclick = acao(async () => { salvar("correspondencia.cofre", (await chamar("cofre_fechar", { senha: $("#senha-cofre").value })).arquivo); $("#senha-cofre").value = ""; });
const abrirCofre = (onde) => acao(async (ev) => {
  const b = ev.currentTarget, a = $("#cofre-" + onde).files[0], s = $("#senha-" + onde);
  if (!a) throw new Error("Escolha o arquivo do cofre.");
  const r = await chamar("cofre_abrir", { senha: s.value, continuar: onde === "continuar" }, a);
  if (onde === "continuar") $("#continuar").checked = true;
  s.value = "";
  b.textContent = `Aberto: ${r.marcadores} marcadores`;
});
$("#abrir-continuar").onclick = abrirCofre("continuar");
$("#abrir-voltar").onclick = abrirCofre("voltar");
$("#restaurar").onclick = acao(async () => {
  const r = await chamar("restaurar", { texto: $("#resposta").value });
  $("#restaurado").value = r.texto;
  $("#restaurado").hidden = false;
  $("#estranhos").hidden = !r.estranhos.length;
  $("#estranhos").textContent = "Marcadores que não existem na correspondência e ficaram como vieram: " + r.estranhos.join(", ");
});
$("#limpar").onclick = acao(async () => { if (confirm("Apagar da memória o documento e a correspondência?")) { await chamar("limpar"); location.href = "/#" + chave; location.reload(); } });
document.querySelectorAll("[data-aba]").forEach((b) => { b.onclick = () => {
  document.querySelectorAll("[data-aba]").forEach((o) => o.setAttribute("aria-current", o === b));
  $("#tratar").hidden = b.dataset.aba !== "tratar";
  $("#voltar").hidden = b.dataset.aba !== "voltar";
}; });
document.addEventListener("selectionchange", () => {
  const s = getSelection(), t = s.toString().trim();
  if (document.activeElement?.closest("#selecao")) return;
  const vale = estado && t.length > 1 && t.length < 200 && $("#texto").contains(s.anchorNode);
  $("#selecao").hidden = !vale;
  if (vale) $("#selecao span").textContent = t;
});
$("#selecao button").onclick = acao(async () => {
  const novo = await chamar("incluir", { termo: $("#selecao span").textContent, cat: $("#selecao select").value });
  $("#selecao").hidden = true;
  mostrar(novo);
});

acao(async () => {
  catalogo = await chamar("catalogo");
  $("#ocr").textContent = catalogo.ocr ? "Páginas escaneadas também são lidas." : "Para ler páginas escaneadas, instale o Tesseract em português.";
  $("#selecao select").replaceChildren(...Object.entries(catalogo.categorias).map(([v, r]) => el("option", { value: v, textContent: r })));
  const grupos = {};
  for (const [id, p] of Object.entries(catalogo.perfis)) {
    const i = el("input", { type: "checkbox", value: id, onchange: acao(async () => { if (estado) mostrar(await chamar("perfis", { perfis: escolhidos() })); }) });
    (grupos[p.grupo] ??= []).push(el("label", { className: "perfil" }, i, el("span", {}, p.nome, el("small", { textContent: p.descricao }))));
  }
  $("#perfis").replaceChildren(...Object.entries(grupos).map(([g, ps]) => el("fieldset", {}, el("legend", { textContent: g }), ...ps)));
})();
