/**
 * web/js/setupWizard.js
 * Assistente guiado de configuração automática do Vellum.
 * Linguagem simples, detecção automática de códigos gratuitos e conexão múltipla para revezamento.
 */

import { showToast } from "/js/uiFeedback.js";

function detectKeyHint(raw) {
  const k = String(raw || "").trim();
  if (!k) return "";
  if (k.startsWith("AIza")) return "✓ Código do Google Gemini reconhecido (ativa versão rápida + principal)";
  if (k.startsWith("gsk_")) return "✓ Código do Groq reconhecido (grátis e muito rápido)";
  if (k.startsWith("sk-or-")) return "✓ Código do OpenRouter reconhecido (modelos gratuitos)";
  if (k.startsWith("sk-ant-")) return "✓ Código do Claude reconhecido";
  if (k.startsWith("sk-")) return "✓ Código do ChatGPT reconhecido";
  return "Cole o código completo copiado do site (ex.: começa com AIza..., gsk_... ou sk-or-...)";
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function injectWizardStyles() {
  if (document.getElementById("vellum-wizard-styles")) return;
  const style = document.createElement("style");
  style.id = "vellum-wizard-styles";
  style.textContent = `
    .vwiz-backdrop {
      position: fixed; inset: 0; z-index: 9500;
      background: rgba(12, 24, 34, 0.72);
      backdrop-filter: blur(4px);
      display: none; align-items: center; justify-content: center;
      padding: 18px;
    }
    .vwiz-backdrop.open { display: flex; }
    .vwiz-box {
      width: min(790px, 96vw); max-height: 92vh; overflow-y: auto;
      background: linear-gradient(180deg, #F5F0E6 0%, #E8DFD0 100%);
      color: #17445A;
      border: 1.5px solid #A48A60;
      border-top: 4px solid #794650;
      border-radius: 8px;
      padding: 24px 26px 20px;
      box-shadow: 0 28px 70px rgba(8, 18, 26, 0.58), inset 0 0 0 5px #F4EFE5, inset 0 0 0 6px rgba(164, 138, 96, 0.35);
      font-family: system-ui, -apple-system, "Segoe UI", sans-serif;
    }
    .vwiz-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; margin-bottom: 12px; }
    .vwiz-title { font-family: "Cormorant Garamond", Georgia, serif; font-size: 30px; font-weight: 700; margin: 0; color: #17445A; line-height: 1.1; }
    .vwiz-sub { margin: 4px 0 0; font-size: 13.5px; color: #4A545C; }
    .vwiz-probe-bar {
      display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 8px;
      background: rgba(23, 68, 90, 0.08);
      border: 1px solid rgba(164, 138, 96, 0.55);
      border-radius: 6px; padding: 9px 12px; margin-bottom: 14px; font-size: 12.5px;
    }
    .vwiz-connected-strip {
      display: flex; flex-wrap: wrap; gap: 7px; margin-bottom: 14px;
    }
    .vwiz-pill {
      display: inline-flex; align-items: center; gap: 5px;
      font-size: 11.5px; padding: 4px 9px; border-radius: 999px;
      border: 1px solid #C5B293; background: #FAF6EE; color: #524B42;
    }
    .vwiz-pill.is-on {
      background: rgba(37, 100, 61, 0.12);
      border-color: rgba(37, 100, 61, 0.45);
      color: #1D5733; font-weight: 600;
    }
    .vwiz-cards { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; margin-bottom: 14px; }
    @media (max-width: 720px) { .vwiz-cards { grid-template-columns: 1fr; } }
    .vwiz-card {
      position: relative; text-align: left; cursor: pointer;
      background: #FAF6EE; border: 1.5px solid #BFA987; border-radius: 7px;
      padding: 14px 13px; display: flex; flex-direction: column; gap: 5px;
      transition: border-color 0.16s ease, box-shadow 0.16s ease, transform 0.1s ease;
    }
    .vwiz-card:hover { border-color: #17445A; transform: translateY(-1px); }
    .vwiz-card.selected {
      background: #FFFDF8; border-color: #17445A;
      box-shadow: 0 0 0 2px rgba(23, 68, 90, 0.18), 0 8px 20px rgba(23, 68, 90, 0.12);
    }
    .vwiz-badge {
      align-self: flex-start; font-size: 10px; font-weight: 700; letter-spacing: 0.06em; text-transform: uppercase;
      padding: 2px 7px; border-radius: 4px; background: #E8DFD0; color: #17445A; border: 1px solid #BFA987;
    }
    .vwiz-card.recommended .vwiz-badge { background: #794650; color: #E8DFD0; border-color: #A48A60; }
    .vwiz-card h4 { margin: 3px 0 0; font-size: 14.5px; color: #17445A; }
    .vwiz-card p { margin: 0; font-size: 12px; color: #524B42; line-height: 1.42; }
    .vwiz-panel {
      background: #FAF6EE; border: 1px solid #BFA987; border-radius: 7px;
      padding: 16px 18px; margin-bottom: 14px;
    }
    .vwiz-steps { margin: 0 0 11px; padding-left: 18px; font-size: 12.8px; color: #2E3B42; line-height: 1.52; }
    .vwiz-steps li { margin-bottom: 4px; }
    .vwiz-row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
    .vwiz-input {
      flex: 1; min-width: 220px; padding: 9px 11px; border-radius: 6px;
      border: 1px solid #A48A60; background: #FFFDF8; color: #17445A; font-size: 13px;
    }
    .vwiz-btn {
      padding: 8px 14px; border-radius: 7px; font-size: 12.5px; font-weight: 600;
      cursor: pointer; text-decoration: none; display: inline-flex; align-items: center; gap: 6px;
      border: 1px solid #A48A60;
    }
    .vwiz-btn-primary { background: linear-gradient(180deg, #1E546E 0%, #17445A 100%); color: #E8DFD0; }
    .vwiz-btn-primary:hover:not(:disabled) { background: linear-gradient(180deg, #8B535E 0%, #794650 100%); border-color: #BFA987; }
    .vwiz-btn-accent { background: linear-gradient(180deg, #8B535E 0%, #794650 100%); color: #E8DFD0; border-color: #BFA987; }
    .vwiz-btn-soft { background: linear-gradient(180deg, #F0E8DB 0%, #E8DFD0 100%); color: #17445A; border-color: #BFA987; }
    .vwiz-btn:disabled { opacity: 0.55; cursor: wait; }
    .vwiz-hint { margin-top: 8px; font-size: 12px; color: #4A545C; min-height: 18px; }
    .vwiz-hint.ok { color: #1D5733; font-weight: 600; }
    .vwiz-hint.err { color: #794650; font-weight: 600; }
    .vwiz-tip-box {
      margin-top: 10px; padding: 8px 11px; border-radius: 6px;
      background: rgba(23, 68, 90, 0.06); border: 1px dashed rgba(164, 138, 96, 0.7);
      font-size: 11.8px; color: #3D4A52; line-height: 1.45;
    }
    .vwiz-progress { width: 100%; height: 10px; margin-top: 10px; accent-color: #794650; }
    .vwiz-footer { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; }
    .vwiz-link { background: none; border: none; color: #524B42; text-decoration: underline; cursor: pointer; font-size: 12px; }
  `;
  document.head.appendChild(style);
}

export function createSetupWizard({ onApplied, onOpenAdvanced }) {
  injectWizardStyles();

  const backdrop = document.createElement("div");
  backdrop.className = "vwiz-backdrop";
  backdrop.setAttribute("role", "dialog");
  backdrop.setAttribute("aria-modal", "true");
  backdrop.innerHTML = `
    <div class="vwiz-box">
      <div class="vwiz-head">
        <div>
          <h2 class="vwiz-title">Configurar Assistentes de Estudo</h2>
          <p class="vwiz-sub">Conecte 1 ou mais assistentes gratuitos — o Vellum reveza entre eles automaticamente para nunca travar nem estourar limites.</p>
        </div>
        <button type="button" class="vwiz-btn vwiz-btn-soft" id="vwiz-close">Pronto</button>
      </div>

      <div class="vwiz-probe-bar" id="vwiz-probe-bar">
        <span>Verificando seu computador...</span>
      </div>

      <div class="vwiz-connected-strip" id="vwiz-connected-strip"></div>

      <div class="vwiz-cards">
        <button type="button" class="vwiz-card" data-vwiz-tab="cloud">
          <span class="vwiz-badge" id="vwiz-badge-cloud">Recomendado</span>
          <h4>1. Internet Grátis (30s)</h4>
          <p>Mais rápido e leve no PC. Cole 1 ou mais códigos gratuitos (Google, Groq, OpenRouter) e ative o revezamento.</p>
        </button>

        <button type="button" class="vwiz-card" data-vwiz-tab="local">
          <span class="vwiz-badge" id="vwiz-badge-local">Sem conta</span>
          <h4>2. Offline no meu PC</h4>
          <p>Instala tudo automaticamente no seu computador. Sem conta, sem limites e funciona sem internet.</p>
        </button>

        <button type="button" class="vwiz-card" data-vwiz-tab="web">
          <span class="vwiz-badge" id="vwiz-badge-web">Sem código</span>
          <h4>3. Conta do Navegador</h4>
          <p>Use o ChatGPT, Gemini ou Claude grátis que você já acessa no navegador, sem configurar nenhum código.</p>
        </button>
      </div>

      <div class="vwiz-panel" id="vwiz-panel"></div>

      <div class="vwiz-footer">
        <button type="button" class="vwiz-link" id="vwiz-advanced">Configurações técnicas (modelos, URLs e Lean 4)</button>
        <span style="font-size:11.5px;color:#524B42;">Economia automática de tokens + troca rápida em 8s.</span>
      </div>
    </div>
  `;
  document.body.appendChild(backdrop);

  const probeBar = backdrop.querySelector("#vwiz-probe-bar");
  const connectedStrip = backdrop.querySelector("#vwiz-connected-strip");
  const panelEl = backdrop.querySelector("#vwiz-panel");
  const cards = Array.from(backdrop.querySelectorAll("[data-vwiz-tab]"));

  let probeData = null;
  let currentTab = "cloud";

  function close() {
    backdrop.classList.remove("open");
  }

  backdrop.querySelector("#vwiz-close").addEventListener("click", close);
  backdrop.querySelector("#vwiz-advanced").addEventListener("click", () => {
    close();
    if (typeof onOpenAdvanced === "function") onOpenAdvanced();
  });
  backdrop.addEventListener("click", e => {
    if (e.target === backdrop) close();
  });

  function selectTab(tab) {
    currentTab = tab;
    cards.forEach(c => c.classList.toggle("selected", c.dataset.vwizTab === tab));
    renderPanel();
  }

  cards.forEach(c => c.addEventListener("click", () => selectTab(c.dataset.vwizTab)));

  function renderConnectedStrip(services) {
    const list = Array.isArray(services) ? services : [];
    const freeAndLocal = list.filter(s => s.kind !== "paid_cloud" || s.connected);
    if (!freeAndLocal.length) {
      connectedStrip.innerHTML = "";
      return;
    }
    const totalOn = list.filter(s => s.connected).length;
    const pills = freeAndLocal.map(s => `
      <span class="vwiz-pill ${s.connected ? "is-on" : ""}">
        ${s.connected ? "🟢" : "⚪"} ${escapeHtml(s.name)}
      </span>
    `).join("");

    const strength = totalOn >= 2
      ? "Revezamento forte ativo"
      : (totalOn === 1 ? "Conecte mais 1 grátis para revezar sem limites" : "Nenhum assistente conectado ainda");

    connectedStrip.innerHTML = pills + `<span class="vwiz-pill" style="border-style:dashed;">⚡ ${escapeHtml(strength)}</span>`;
  }

  async function runProbe(keepCurrentTab = false) {
    probeBar.innerHTML = "<span>🔍 Analisando seu computador e sincronizando assistentes...</span>";
    try {
      const res = await fetch("/api/setup/probe", { cache: "no-store" });
      probeData = await res.json();
    } catch (_) {
      probeData = { ram_gb: 0, local_supported: true, ollama: { running: false, models: [] }, connected_services: [], recommended_path: "cloud_free" };
    }

    const parts = [];
    if (probeData.ram_gb > 0) parts.push(`Memória do PC: <strong>${probeData.ram_gb} GB</strong>`);
    if (probeData.ollama?.running) {
      parts.push(`Assistente no PC: <strong>Ativo (${probeData.ollama.models.length} modelo)</strong>`);
    } else {
      parts.push("Assistente no PC: não instalado");
    }

    const buttons = [];
    if (probeData.env_keys_found?.length) {
      buttons.push(`<button type="button" class="vwiz-btn vwiz-btn-accent" id="vwiz-import-env">⚡ Importar ${probeData.env_keys_found.length} código(s) do PC</button>`);
    }
    buttons.push(`<button type="button" class="vwiz-btn vwiz-btn-soft" id="vwiz-sync-now" style="padding:5px 10px;font-size:11.5px;">🔄 Sincronizar agora</button>`);

    probeBar.innerHTML = `<span>${parts.join(" &nbsp;·&nbsp; ")}</span><div class="vwiz-row">${buttons.join("")}</div>`;
    renderConnectedStrip(probeData.connected_services);

    const envBtn = probeBar.querySelector("#vwiz-import-env");
    if (envBtn) {
      envBtn.addEventListener("click", async () => {
        envBtn.disabled = true;
        await applySetup({ mode: "import_env" }, null, false);
        await runProbe(true);
      });
    }

    const syncBtn = probeBar.querySelector("#vwiz-sync-now");
    if (syncBtn) {
      syncBtn.addEventListener("click", async () => {
        syncBtn.disabled = true;
        syncBtn.textContent = "Sincronizando...";
        try {
          await fetch("/api/ai/sync", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({}) });
          showToast("Todos os assistentes foram verificados em paralelo!", "success", 2800);
          if (typeof onApplied === "function") await onApplied({});
        } catch (_) {}
        await runProbe(true);
      });
    }

    if (!keepCurrentTab) {
      cards.forEach(c => c.classList.remove("recommended"));
      const rec = probeData.recommended_path;
      if (rec === "local_ready" || rec === "local_install") {
        backdrop.querySelector('[data-vwiz-tab="local"]').classList.add("recommended");
        backdrop.querySelector("#vwiz-badge-local").textContent = "Ideal p/ seu PC";
        selectTab("local");
      } else {
        backdrop.querySelector('[data-vwiz-tab="cloud"]').classList.add("recommended");
        backdrop.querySelector("#vwiz-badge-cloud").textContent = "Mais fácil (Grátis)";
        selectTab("cloud");
      }
    } else {
      renderPanel();
    }
  }

  async function applySetup(body, hintEl = null, closeAfter = true) {
    if (hintEl) {
      hintEl.className = "vwiz-hint";
      hintEl.textContent = "Testando conexão e configurando no automático...";
    }
    try {
      const res = await fetch("/api/setup/apply", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const data = await res.json();
      if (!res.ok || !data.ok) {
        throw new Error(data.error || `Erro HTTP ${res.status}`);
      }
      if (data.connected_services) {
        renderConnectedStrip(data.connected_services);
      }
      if (hintEl) {
        hintEl.className = "vwiz-hint ok";
        hintEl.textContent = data.summary || "Conectado com sucesso!";
      }
      showToast(data.summary || "Assistente conectado!", "success", 3600);
      if (typeof onApplied === "function") await onApplied(data);
      if (closeAfter) setTimeout(close, 500);
      return true;
    } catch (err) {
      if (hintEl) {
        hintEl.className = "vwiz-hint err";
        hintEl.textContent = err.message;
      } else {
        showToast(err.message, "error", 4800);
      }
      return false;
    }
  }

  function renderPanel() {
    if (currentTab === "cloud") {
      const totalOn = (probeData?.connected_services || []).filter(s => s.connected).length;
      panelEl.innerHTML = `
        <ol class="vwiz-steps">
          <li>Clique em um dos botões abaixo (recomendamos começar pelo <strong>Google</strong> e depois adicionar o <strong>Groq</strong>), faça login e copie seu <em>código de acesso gratuito</em>.</li>
          <li>Cole o código no campo abaixo e clique em <strong>Conectar</strong>. Você pode colar vários códigos em sequência — o Vellum identifica cada um e ativa o revezamento automático.</li>
        </ol>
        <div class="vwiz-row" style="margin-bottom:10px;">
          <a class="vwiz-btn vwiz-btn-soft" href="https://aistudio.google.com/apikey" target="_blank" rel="noopener">1. Pegar código Google (Grátis) ↗</a>
          <a class="vwiz-btn vwiz-btn-soft" href="https://console.groq.com/keys" target="_blank" rel="noopener">2. Pegar código Groq (Grátis) ↗</a>
          <a class="vwiz-btn vwiz-btn-soft" href="https://openrouter.ai/keys" target="_blank" rel="noopener">3. Pegar código OpenRouter (:free) ↗</a>
        </div>
        <div class="vwiz-row">
          <input type="password" class="vwiz-input" id="vwiz-key-input" placeholder="Cole aqui qualquer código copiado (AIza..., gsk_..., sk-or-...)" autocomplete="off" />
          <button type="button" class="vwiz-btn vwiz-btn-primary" id="vwiz-key-apply">Conectar assistente</button>
          ${totalOn > 0 ? `<button type="button" class="vwiz-btn vwiz-btn-accent" id="vwiz-start-study">Começar a estudar →</button>` : ""}
        </div>
        <div class="vwiz-hint" id="vwiz-cloud-hint">${totalOn > 0 ? "Você já pode começar a estudar ou colar mais um código de reserva acima." : "Não precisa escolher modelo: o Vellum seleciona os mais rápidos e gratuitos para você."}</div>
        <div class="vwiz-tip-box">
          <strong>Como o Vellum evita limites:</strong> imagens são compactadas automaticamente, trechos repetidos respondem pela memória local (0 tokens) e o motor reveza entre seus assistentes conectados antes de atingir 80% do limite.
        </div>
      `;

      const input = panelEl.querySelector("#vwiz-key-input");
      const btn = panelEl.querySelector("#vwiz-key-apply");
      const hint = panelEl.querySelector("#vwiz-cloud-hint");
      const startBtn = panelEl.querySelector("#vwiz-start-study");

      if (startBtn) startBtn.addEventListener("click", close);

      input.addEventListener("input", () => {
        const msg = detectKeyHint(input.value);
        hint.className = msg.startsWith("✓") ? "vwiz-hint ok" : "vwiz-hint";
        hint.textContent = msg || "Cole o código copiado para conectar.";
      });

      btn.addEventListener("click", async () => {
        if (!input.value.trim()) {
          hint.className = "vwiz-hint err";
          hint.textContent = "Cole o código copiado antes de clicar em Conectar.";
          return;
        }
        btn.disabled = true;
        // Mantém aberto para o usuário poder colar um 2º código grátis se quiser
        const ok = await applySetup({ mode: "smart_key", api_key: input.value.trim() }, hint, false);
        btn.disabled = false;
        if (ok) {
          input.value = "";
          await runProbe(true);
          const refreshedHint = panelEl.querySelector("#vwiz-cloud-hint");
          if (refreshedHint) {
            refreshedHint.className = "vwiz-hint ok";
            refreshedHint.textContent = "✓ Conectado! Cole outro código grátis para reforçar o revezamento ou clique em 'Começar a estudar'.";
          }
        }
      });
      return;
    }

    if (currentTab === "local") {
      const ol = probeData?.ollama || { running: false, models: [], recommended_model: "" };
      const ready = ol.running && ol.models.length > 0;
      const ramWarn = probeData?.ram_gb > 0 && probeData.ram_gb < 7.5
        ? `<p style="margin:0 0 10px;color:#794650;font-size:12.5px;"><strong>Dica para o seu PC (${probeData.ram_gb} GB de RAM):</strong> a opção <strong>1. Internet Grátis</strong> vai responder muito mais rápido neste computador.</p>`
        : "";

      panelEl.innerHTML = `
        ${ramWarn}
        <p style="margin:0 0 12px;font-size:13px;color:#2E3B42;">
          ${ready
            ? `Assistente offline pronto no seu computador (<strong>${escapeHtml(ol.recommended_model)}</strong>). Basta 1 clique para ativar!`
            : ol.running
              ? "O motor offline já está instalado! Falta apenas baixar o cérebro de estudos (1 clique, feito apenas uma vez)."
              : "Clique abaixo e o Vellum instala o motor offline e o cérebro de estudos automaticamente no seu computador."}
        </p>
        <div class="vwiz-row">
          ${ready
            ? `<button type="button" class="vwiz-btn vwiz-btn-primary" id="vwiz-local-use">Ativar modo offline (1 clique)</button>`
            : `<button type="button" class="vwiz-btn vwiz-btn-primary" id="vwiz-local-auto">⚡ Instalar e configurar tudo no automático</button>`}
          <button type="button" class="vwiz-btn vwiz-btn-soft" id="vwiz-local-recheck">Verificar novamente</button>
        </div>
        <progress class="vwiz-progress" id="vwiz-local-prog" max="100" value="0" hidden></progress>
        <div class="vwiz-hint" id="vwiz-local-hint"></div>
      `;

      const hint = panelEl.querySelector("#vwiz-local-hint");
      const prog = panelEl.querySelector("#vwiz-local-prog");

      panelEl.querySelector("#vwiz-local-recheck").addEventListener("click", () => void runProbe(true));

      const useBtn = panelEl.querySelector("#vwiz-local-use");
      if (useBtn) {
        useBtn.addEventListener("click", async () => {
          useBtn.disabled = true;
          await applySetup({ mode: "local_auto", model: ol.recommended_model, enable_cycle: !!probeData?.has_saved_cloud }, hint, true);
          useBtn.disabled = false;
        });
      }

      const autoBtn = panelEl.querySelector("#vwiz-local-auto");
      if (autoBtn) {
        autoBtn.addEventListener("click", async () => {
          autoBtn.disabled = true;
          prog.hidden = false;
          prog.value = 5;
          try {
            if (!ol.running) {
              hint.className = "vwiz-hint";
              hint.textContent = "Instalando o motor offline automaticamente...";
              const startRes = await fetch("/api/setup/install_ollama", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({}),
              });
              const startData = await startRes.json();
              if (!startRes.ok || !startData.job_id) throw new Error(startData.error || "Falha ao iniciar instalação.");

              while (true) {
                await new Promise(r => setTimeout(r, 1200));
                const stRes = await fetch(`/api/setup/install_ollama_status?job_id=${encodeURIComponent(startData.job_id)}`, { cache: "no-store" });
                const job = await stRes.json();
                prog.value = Math.min(45, Math.round((Number(job.progress) || 0) * 0.45));
                hint.textContent = job.message || "Instalando motor offline...";
                if (job.status === "error") throw new Error(job.message);
                if (job.status === "complete") break;
              }
            }

            hint.textContent = "Baixando o cérebro de estudos (acontece só na primeira vez)...";
            const pullRes = await fetch("/api/ollama/pull", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({}),
            });
            const pullData = await pullRes.json();
            if (!pullRes.ok || !pullData.job_id) throw new Error(pullData.error || "Falha ao baixar o modelo.");

            while (true) {
              await new Promise(r => setTimeout(r, 1200));
              const pSt = await fetch(`/api/ollama/pull_status?job_id=${encodeURIComponent(pullData.job_id)}`, { cache: "no-store" });
              const pJob = await pSt.json();
              prog.value = 45 + Math.round((Number(pJob.progress) || 0) * 0.55);
              hint.textContent = pJob.progress ? `${pJob.message} (${pJob.progress}%)` : (pJob.message || "Baixando...");
              if (pJob.status === "error") throw new Error(pJob.message);
              if (pJob.status === "complete") break;
            }

            await applySetup({ mode: "local_auto", model: "qwen2.5vl:7b", enable_cycle: !!probeData?.has_saved_cloud }, hint, true);
          } catch (err) {
            hint.className = "vwiz-hint err";
            hint.textContent = err.message;
            autoBtn.disabled = false;
          }
        });
      }
      return;
    }

    panelEl.innerHTML = `
      <p style="margin:0 0 12px;font-size:13px;color:#2E3B42;">
        Escolha o site gratuito que você já usa no navegador. Ao selecionar qualquer trecho do PDF, o Vellum prepara a imagem e a pergunta prontas para você colar lá e trazer a explicação formatada de volta:
      </p>
      <div class="vwiz-row">
        <select class="vwiz-input" id="vwiz-web-select" style="max-width:290px;">
          <option value="gemini_web">Google Gemini (grátis no navegador)</option>
          <option value="chatgpt_web">ChatGPT (grátis no navegador)</option>
          <option value="claude_web">Claude (grátis no navegador)</option>
        </select>
        <button type="button" class="vwiz-btn vwiz-btn-primary" id="vwiz-web-apply">Ativar e começar a estudar</button>
      </div>
      <div class="vwiz-hint" id="vwiz-web-hint">Você pode conectar assistentes automáticos depois pelo botão do topo.</div>
    `;

    const webBtn = panelEl.querySelector("#vwiz-web-apply");
    const webSel = panelEl.querySelector("#vwiz-web-select");
    const webHint = panelEl.querySelector("#vwiz-web-hint");
    webBtn.addEventListener("click", async () => {
      webBtn.disabled = true;
      await applySetup({ mode: "web_free", web_service: webSel.value }, webHint, true);
      webBtn.disabled = false;
    });
  }

  return {
    open(preferredTab = null) {
      backdrop.classList.add("open");
      if (preferredTab) {
        currentTab = preferredTab;
        void runProbe(true);
      } else {
        void runProbe(false);
      }
    },
    close,
  };
}
