(function () {
  "use strict";

  const HISTORY_KEY = "vellum_doubt_history_v1";
  const MAX_HISTORY = 25;

  function isTypingElement(el) {
    if (!el) return false;
    const tag = (el.tagName || "").toUpperCase();
    return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || Boolean(el.isContentEditable);
  }

  function loadHistory() {
    try {
      const raw = localStorage.getItem(HISTORY_KEY);
      const parsed = JSON.parse(raw || "[]");
      return Array.isArray(parsed) ? parsed.filter(item => typeof item === "string" && item.trim()) : [];
    } catch {
      return [];
    }
  }

  function saveHistory(items) {
    try {
      localStorage.setItem(HISTORY_KEY, JSON.stringify(items.slice(-MAX_HISTORY)));
    } catch {
      // ignore storage errors
    }
  }

  function injectStyles() {
    if (document.getElementById("vellum-kbd-doubts-style")) return;
    const style = document.createElement("style");
    style.id = "vellum-kbd-doubts-style";
    style.textContent = `
      /* Foco nítido para operação 100% por teclado preservando a paleta atual */
      :focus-visible {
        outline: 2px solid var(--lyon-blue, #3d5a80);
        outline-offset: 2px;
      }

      /* Chips rápidos de dúvida acima da barra */
      .doubt-quick-row {
        display: flex;
        flex-wrap: wrap;
        gap: 6px;
        margin-bottom: 6px;
        justify-content: flex-end;
      }
      .doubt-chip {
        font-family: var(--ui-font, system-ui, sans-serif);
        font-size: 11.5px;
        font-weight: 600;
        padding: 4px 10px;
        border-radius: 999px;
        border: 1px solid var(--ivory-border, rgba(138, 114, 80, 0.35));
        background: var(--ivory-warm, #f8f4ec);
        color: var(--lyon-blue, #2c3e6b);
        cursor: pointer;
        transition: background 0.15s ease, transform 0.1s ease;
      }
      .doubt-chip:hover,
      .doubt-chip:focus-visible {
        background: var(--khaki-soft, #efe6d5);
        transform: translateY(-1px);
      }

      /* Overlay discreto de ajuda de atalhos (?) */
      .kbd-help-backdrop {
        position: fixed;
        inset: 0;
        background: rgba(18, 22, 32, 0.45);
        display: none;
        align-items: center;
        justify-content: center;
        z-index: 9999;
        padding: 16px;
      }
      .kbd-help-backdrop.open {
        display: flex;
      }
      .kbd-help-dialog {
        width: 100%;
        max-width: 520px;
        background: var(--ivory-bright, #fffdf8);
        color: var(--ink, #1f2430);
        border: 1px solid var(--ivory-border, rgba(138, 114, 80, 0.4));
        border-radius: 14px;
        padding: 18px 20px;
        box-shadow: 0 18px 40px rgba(0, 0, 0, 0.22);
        font-family: var(--ui-font, system-ui, sans-serif);
      }
      .kbd-help-dialog h3 {
        margin: 0 0 12px 0;
        font-size: 16px;
        color: var(--lyon-blue, #2c3e6b);
        display: flex;
        align-items: center;
        justify-content: space-between;
      }
      .kbd-help-list {
        display: grid;
        grid-template-columns: auto 1fr;
        gap: 8px 14px;
        font-size: 13px;
        align-items: center;
      }
      .kbd-key {
        display: inline-block;
        padding: 2px 7px;
        border-radius: 6px;
        background: var(--ivory-warm, #f2ede2);
        border: 1px solid var(--ivory-border, rgba(138, 114, 80, 0.45));
        font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
        font-size: 12px;
        font-weight: 600;
        color: var(--lyon-blue, #2c3e6b);
        white-space: nowrap;
      }
      .kbd-help-close {
        border: 1px solid var(--ivory-border, rgba(138, 114, 80, 0.4));
        background: var(--ivory-warm, #f2ede2);
        color: var(--ink, #1f2430);
        border-radius: 7px;
        padding: 4px 10px;
        font-size: 12px;
        cursor: pointer;
      }
    `;
    document.head.appendChild(style);
  }

  function createHelpModal() {
    if (document.getElementById("kbd-help-backdrop")) {
      return document.getElementById("kbd-help-backdrop");
    }
    const backdrop = document.createElement("div");
    backdrop.id = "kbd-help-backdrop";
    backdrop.className = "kbd-help-backdrop";
    backdrop.setAttribute("role", "dialog");
    backdrop.setAttribute("aria-modal", "true");
    backdrop.setAttribute("aria-label", "Atalhos de teclado");

    const shortcuts = [
      ["/", "Focar na barra de tirar dúvidas"],
      ["Ctrl+K", "Focar na barra de tirar dúvidas"],
      ["Ctrl+Enter", "Enviar a dúvida atual"],
      ["↑ / ↓", "Navegar histórico (na barra de dúvida) ou rolar o caderno"],
      ["← / →", "Página anterior / próxima do PDF"],
      ["Alt+1 / 2 / 3", "Explicar / Formalizar / Lean"],
      ["Alt+C", "Abrir ou fechar Configurações"],
      ["Alt+← / →", "Trocar aba dentro das Configurações"],
      ["F", "Alternar modo foco"],
      ["?", "Abrir ou fechar este guia de atalhos"],
      ["Esc", "Fechar modal, sair do modo foco ou sair do campo"],
    ];

    const rowsHtml = shortcuts
      .map(([key, desc]) => `<span class="kbd-key">${key}</span><span>${desc}</span>`)
      .join("");

    backdrop.innerHTML = `
      <div class="kbd-help-dialog">
        <h3>
          <span>Atalhos de Teclado</span>
          <button type="button" class="kbd-help-close" id="kbd-help-close">Esc</button>
        </h3>
        <div class="kbd-help-list">${rowsHtml}</div>
      </div>
    `;

    backdrop.addEventListener("click", e => {
      if (e.target === backdrop) backdrop.classList.remove("open");
    });
    backdrop.querySelector("#kbd-help-close").addEventListener("click", () => {
      backdrop.classList.remove("open");
    });

    document.body.appendChild(backdrop);
    return backdrop;
  }

  function enhanceAskBar() {
    const askRow = document.querySelector(".book-ask-row");
    const input = document.getElementById("txt-question");
    const btnAsk = document.getElementById("btn-ask");
    if (!askRow || !input || !btnAsk) return;

    // Adiciona chips rápidos com cantos arredondados antes da .ask-bar
    if (!askRow.previousElementSibling || !askRow.previousElementSibling.classList.contains("doubt-quick-row")) {
      const quickRow = document.createElement("div");
      quickRow.className = "doubt-quick-row";
      quickRow.setAttribute("aria-label", "Atalhos rápidos para dúvidas");

      const presets = [
        { label: "Passo a passo", text: "Explique este trecho passo a passo, sem pular etapas algébricas." },
        { label: "Exemplo", text: "Dê um exemplo numérico simples que ilustre esta ideia." },
        { label: "Simplificar", text: "Explique este conceito de forma mais simples e intuitiva." },
        { label: "Checar rigor", text: "Quais hipóteses implícitas ou detalhes de rigor preciso observar aqui?" },
      ];

      for (const preset of presets) {
        const chip = document.createElement("button");
        chip.type = "button";
        chip.className = "doubt-chip";
        chip.textContent = preset.label;
        chip.addEventListener("click", () => {
          input.value = preset.text;
          input.focus();
          input.setSelectionRange(input.value.length, input.value.length);
        });
        quickRow.appendChild(chip);
      }

      askRow.parentNode.insertBefore(quickRow, askRow);
    }

    // Histórico de perguntas com ArrowUp / ArrowDown
    let history = loadHistory();
    let historyIndex = history.length;

    function recordQuestion() {
      const value = (input.value || "").trim();
      if (!value) return;
      if (history[history.length - 1] !== value) {
        history.push(value);
        saveHistory(history);
      }
      historyIndex = history.length;
    }

    btnAsk.addEventListener("click", recordQuestion, true);
    input.addEventListener("keydown", e => {
      if (e.key === "Enter") {
        recordQuestion();
        return;
      }
      if (e.key === "Escape") {
        if (input.value) {
          input.value = "";
        } else {
          input.blur();
        }
        e.stopPropagation();
        return;
      }
      if (e.key === "ArrowUp" && history.length > 0) {
        e.preventDefault();
        historyIndex = Math.max(0, historyIndex - 1);
        input.value = history[historyIndex] || "";
        return;
      }
      if (e.key === "ArrowDown" && history.length > 0) {
        e.preventDefault();
        historyIndex = Math.min(history.length, historyIndex + 1);
        input.value = historyIndex === history.length ? "" : history[historyIndex] || "";
      }
    });
  }

  function cycleSettingsTab(direction) {
    const tabs = Array.from(document.querySelectorAll(".cfg-tab"));
    if (!tabs.length) return;
    const currentIdx = Math.max(0, tabs.findIndex(t => t.classList.contains("active")));
    const nextIdx = (currentIdx + direction + tabs.length) % tabs.length;
    tabs[nextIdx].click();
    tabs[nextIdx].focus();
  }

  function initGlobalShortcuts(helpModal) {
    document.addEventListener("keydown", e => {
      const input = document.getElementById("txt-question");
      const btnAsk = document.getElementById("btn-ask");
      const modal = document.getElementById("settings-modal");
      const btnSettings = document.getElementById("btn-settings") || document.getElementById("btn-open-settings");
      const notebookScroll = document.querySelector(".overleaf-scroll");
      const settingsOpen = modal && modal.style.display === "flex";

      if (helpModal.classList.contains("open")) {
        if (e.key === "Escape" || e.key === "?") {
          e.preventDefault();
          helpModal.classList.remove("open");
        }
        return;
      }

      // Ctrl+K ou / foca na barra de dúvida
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        if (input) {
          e.preventDefault();
          input.focus();
          input.select();
        }
        return;
      }

      // Ctrl+Enter envia a dúvida se houver texto
      if ((e.ctrlKey || e.metaKey) && e.key === "Enter" && input && input.value.trim()) {
        e.preventDefault();
        btnAsk?.click();
        return;
      }

      // Alt+C abre/fecha configurações
      if (e.altKey && !e.ctrlKey && !e.metaKey && e.key.toLowerCase() === "c") {
        if (btnSettings) {
          e.preventDefault();
          if (settingsOpen) {
            modal.style.display = "none";
          } else {
            btnSettings.click();
          }
        }
        return;
      }

      // Troca de abas dentro do modal de configurações via Alt+ArrowLeft/Right
      if (settingsOpen && e.altKey && !e.ctrlKey && !e.metaKey) {
        if (e.key === "ArrowRight") {
          e.preventDefault();
          cycleSettingsTab(1);
        } else if (e.key === "ArrowLeft") {
          e.preventDefault();
          cycleSettingsTab(-1);
        }
        return;
      }

      if (isTypingElement(document.activeElement) || settingsOpen) return;

      if (!e.ctrlKey && !e.metaKey && !e.altKey) {
        if (e.key === "/") {
          if (input) {
            e.preventDefault();
            input.focus();
          }
        } else if (e.key === "?") {
          e.preventDefault();
          helpModal.classList.toggle("open");
        } else if (e.key === "ArrowDown" && notebookScroll) {
          e.preventDefault();
          notebookScroll.scrollBy({ top: 120, behavior: "smooth" });
        } else if (e.key === "ArrowUp" && notebookScroll) {
          e.preventDefault();
          notebookScroll.scrollBy({ top: -120, behavior: "smooth" });
        } else if (e.key === "Home" && notebookScroll) {
          e.preventDefault();
          notebookScroll.scrollTo({ top: 0, behavior: "smooth" });
        } else if (e.key === "End" && notebookScroll) {
          e.preventDefault();
          notebookScroll.scrollTo({ top: notebookScroll.scrollHeight, behavior: "smooth" });
        }
      }
    });
  }

  function init() {
    injectStyles();
    const helpModal = createHelpModal();
    enhanceAskBar();
    initGlobalShortcuts(helpModal);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
