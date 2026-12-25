"use strict";
// Campos condicionais das minutas. O servidor repete a mesma regra: isto é só apresentação.
document.querySelectorAll("[data-quando]").forEach((campo) => {
  const [nome, valor] = campo.dataset.quando.split("=");
  const fonte = campo.closest("form").elements[nome];
  const caixa = campo.closest(".campo");
  const ajustar = () => { caixa.hidden = fonte.value !== valor; };
  fonte.addEventListener("change", ajustar);
  ajustar();
});
// Impede assinar uma prévia desatualizada.
document.querySelectorAll("[data-exige-salvo]").forEach((assinar) => {
  document.getElementById(assinar.dataset.exigeSalvo)?.addEventListener("input", () => {
    const botao = assinar.querySelector("button");
    botao.disabled = true;
    botao.textContent = "Salve o rascunho antes de assinar";
  });
});
