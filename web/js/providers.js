import { showToast } from "/js/uiFeedback.js";
import { getLang } from "/js/i18n.js";
import { createSetupWizard } from "/js/setupWizard.js";

const LS_ACTIVE_PROVIDER = "vellum_active_provider_v2";
const LS_PROVIDERS_SAFE = "vellum_providers_safe_v3";
const LEGACY_LS_ACTIVE_PROVIDER = "mathstudy_active_provider_v2";
const LEGACY_LS_PROVIDERS_SAFE = "mathstudy_providers_safe_v3";

export const PROVIDER_META = {
  auto_cycle: {
    mode: "auto",
    label: "Sempre Disponível",
    defaultUrl: "",
    defaultModel: "revezamento 8s",
    needsKey: false,
  },
  ollama: {
    mode: "local",
    label: "No PC (Ollama)",
    defaultUrl: "http://127.0.0.1:11434",
    defaultModel: "",
    placeholderModel: "Ex: qwen2.5vl:7b ou gemma3:12b",
    showKey: false,
    needsKey: false,
  },
  lmstudio: {
    mode: "local",
    label: "No PC (LM Studio)",
    defaultUrl: "http://127.0.0.1:1234/v1",
    defaultModel: "",
    placeholderModel: "Ex: qwen2.5-vl-7b-instruct",
    showKey: false,
    needsKey: false,
  },
  local_openai: {
    mode: "local",
    label: "Servidor Local",
    defaultUrl: "http://127.0.0.1:8080/v1",
    defaultModel: "",
    placeholderModel: "Ex: nome do modelo carregado",
    showKey: true,
    needsKey: false,
  },
  gemini_lite: {
    mode: "api",
    label: "Google Gemini Rápido",
    defaultUrl: "",
    defaultModel: "gemini-2.5-flash-lite",
    placeholderModel: "Ex: gemini-2.5-flash-lite ou gemini-3.5-flash-lite",
    keyPlaceholder: "AIza... (ou deixe vazio para usar o código do Gemini)",
    keyHint: 'Pegue seu código gratuito em <a href="https://aistudio.google.com/apikey" target="_blank" rel="noopener">Google AI Studio</a>.',
    showUrl: false,
    needsKey: true,
  },
  gemini_api: {
    mode: "api",
    label: "Google Gemini",
    defaultUrl: "",
    defaultModel: "gemini-2.5-flash",
    placeholderModel: "Ex: gemini-2.5-flash",
    keyPlaceholder: "AIza...",
    keyHint: 'Pegue seu código gratuito em <a href="https://aistudio.google.com/apikey" target="_blank" rel="noopener">Google AI Studio</a>.',
    showUrl: false,
    needsKey: true,
  },
  groq_api: {
    mode: "api",
    label: "Groq Grátis",
    defaultUrl: "https://api.groq.com/openai/v1",
    defaultModel: "meta-llama/llama-4-scout-17b-16e-instruct",
    placeholderModel: "Ex: meta-llama/llama-4-scout-17b-16e-instruct",
    keyPlaceholder: "gsk_...",
    keyHint: 'Pegue seu código gratuito e rápido em <a href="https://console.groq.com/keys" target="_blank" rel="noopener">Groq Console</a>.',
    showUrl: true,
    needsKey: true,
  },
  openrouter_api: {
    mode: "api",
    label: "OpenRouter Grátis",
    defaultUrl: "https://openrouter.ai/api/v1",
    defaultModel: "google/gemma-3-27b-it:free",
    placeholderModel: "Ex: google/gemma-3-27b-it:free",
    keyPlaceholder: "sk-or-...",
    keyHint: 'Pegue seu código para modelos gratuitos (:free) em <a href="https://openrouter.ai/keys" target="_blank" rel="noopener">OpenRouter</a>.',
    showUrl: true,
    needsKey: true,
  },
  openai_api: {
    mode: "api",
    label: "ChatGPT",
    defaultUrl: "https://api.openai.com/v1",
    defaultModel: "gpt-4o-mini",
    placeholderModel: "Ex: gpt-4o-mini ou gpt-4.1",
    keyPlaceholder: "sk-...",
    keyHint: 'Código de acesso em <a href="https://platform.openai.com/api-keys" target="_blank" rel="noopener">OpenAI Platform</a>.',
    showUrl: true,
    needsKey: true,
  },
  anthropic_api: {
    mode: "api",
    label: "Claude",
    defaultUrl: "https://api.anthropic.com",
    defaultModel: "claude-sonnet-4-20250514",
    placeholderModel: "Ex: claude-sonnet-4-20250514",
    keyPlaceholder: "sk-ant-...",
    keyHint: 'Código de acesso em <a href="https://console.anthropic.com/settings/keys" target="_blank" rel="noopener">Anthropic Console</a>.',
    showUrl: false,
    needsKey: true,
  },
  gemini_web: {
    mode: "web",
    label: "Gemini (Navegador)",
    webUrl: "https://gemini.google.com/app",
    defaultModel: "",
    needsKey: false,
  },
  chatgpt_web: {
    mode: "web",
    label: "ChatGPT (Navegador)",
    webUrl: "https://chatgpt.com/",
    defaultModel: "",
    needsKey: false,
  },
  claude_web: {
    mode: "web",
    label: "Claude (Navegador)",
    webUrl: "https://claude.ai/new",
    defaultModel: "",
    needsKey: false,
  },
};

function safePage(value) {
  const parsed = Number.parseInt(value, 10);
  return Number.isFinite(parsed) && parsed > 0 ? parsed : 1;
}

function resolveWebFallbackMeta(extra = {}, meta = {}) {
  const targets = Array.isArray(extra.web_targets)
    ? extra.web_targets.filter(t => t && (t.id || t.url))
    : [];
  const requestedId = extra.service || meta?.id;
  const target = targets.find(t => t.id === requestedId)
    || targets.find(t => t.id === "gemini_web")
    || targets[0]
    || null;

  if (target) {
    const url = /^https:\/\//i.test(String(target.url || ""))
      ? target.url
      : (meta?.webUrl || "https://gemini.google.com/app");
    return {
      ...meta,
      id: target.id || meta?.id,
      label: target.name || meta?.label || "Conta do Navegador",
      webUrl: url,
    };
  }

  if (extra.service_url) {
    return {
      ...meta,
      id: extra.service || meta?.id,
      label: extra.service_name || meta?.label || "Conta do Navegador",
      webUrl: /^https:\/\//i.test(String(extra.service_url))
        ? extra.service_url
        : (meta?.webUrl || "https://gemini.google.com/app"),
    };
  }

  return meta;
}

function isSafeGeminiModel(name) {
  const clean = String(name || "").trim().replace(/^models\//i, "");
  if (!clean || /[:\s/?#&\\]/.test(clean)) return false;
  return /^[a-zA-Z0-9._-]+$/.test(clean) && /^gemini/i.test(clean);
}

function sanitizeModelForProvider(providerId, rawModel) {
  const meta = PROVIDER_META[providerId];
  if (!meta || meta.mode === "web" || meta.mode === "auto") return "";
  const trimmed = String(rawModel || "").trim();
  if (providerId === "gemini_api" || providerId === "gemini_lite") {
    const stripped = trimmed.replace(/^models\//i, "");
    return isSafeGeminiModel(stripped) ? stripped : meta.defaultModel;
  }
  if (providerId === "openrouter_api" || providerId === "groq_api") {
    return trimmed && !/\s/.test(trimmed) ? trimmed : meta.defaultModel;
  }
  if (meta.mode === "api") {
    if (!trimmed || /[:\s/?#&\\]/.test(trimmed)) return meta.defaultModel;
    return trimmed;
  }
  return trimmed;
}

function createDefaultProviders() {
  const out = {};
  for (const [id, meta] of Object.entries(PROVIDER_META)) {
    out[id] = { api_key: "", base_url: meta.defaultUrl || "", model: meta.defaultModel || "" };
  }
  return out;
}

function readSafeProviderPrefs() {
  try {
    let raw = localStorage.getItem(LS_PROVIDERS_SAFE);
    if (!raw) {
      raw = localStorage.getItem(LEGACY_LS_PROVIDERS_SAFE);
      if (raw) localStorage.setItem(LS_PROVIDERS_SAFE, raw);
    }
    return raw ? JSON.parse(raw) : {};
  } catch (_) {
    return {};
  }
}

function readActiveProviderPreference() {
  const current = localStorage.getItem(LS_ACTIVE_PROVIDER);
  if (current) return current;
  const legacy = localStorage.getItem(LEGACY_LS_ACTIVE_PROVIDER);
  if (legacy) {
    localStorage.setItem(LS_ACTIVE_PROVIDER, legacy);
    return legacy;
  }
  return "";
}

function writeSafeProviderPrefs(activeProvider, providersObj) {
  try {
    if (activeProvider && PROVIDER_META[activeProvider]) {
      localStorage.setItem(LS_ACTIVE_PROVIDER, activeProvider);
    }
    const safeOnly = {};
    for (const [id, data] of Object.entries(providersObj || {})) {
      safeOnly[id] = { base_url: data.base_url || "", model: data.model || "" };
    }
    localStorage.setItem(LS_PROVIDERS_SAFE, JSON.stringify(safeOnly));
  } catch (_) {}
}

(function purgeLegacySecretStorage() {
  try {
    const legacy = localStorage.getItem("mathstudy_providers_cache_v2");
    if (legacy && legacy.includes("api_key")) {
      const parsed = JSON.parse(legacy);
      for (const k of Object.keys(parsed || {})) {
        if (parsed[k] && "api_key" in parsed[k]) delete parsed[k].api_key;
      }
      localStorage.setItem("mathstudy_providers_cache_v2", JSON.stringify(parsed));
    }
  } catch (_) {
    try { localStorage.removeItem("mathstudy_providers_cache_v2"); } catch (__) {}
  }
})();

export function redactSecrets(text) {
  return String(text || "")
    .replace(/(key=)[^&\s"']+/gi, "$1[CODIGO_OCULTO]")
    .replace(/AIza[0-9A-Za-z_-]{20,}/g, "[CODIGO_OCULTO]")
    .replace(/AQ\.[0-9A-Za-z._-]{20,}/g, "[CODIGO_OCULTO]")
    .replace(/gsk_[0-9A-Za-z_-]{16,}/g, "[CODIGO_OCULTO]")
    .replace(/sk-(?:ant-|proj-|or-)?[0-9A-Za-z_-]{16,}/g, "[CODIGO_OCULTO]")
    .replace(/(Bearer\s+)[A-Za-z0-9._-]{16,}/gi, "$1[CODIGO_OCULTO]");
}

function formatPoolStateLabel(item) {
  if (item.state === "ready") {
    const ms = item.latency_ms > 0 ? ` · ${item.latency_ms}ms` : "";
    const rpd = item.usage?.rpd_used ? ` · ${item.usage.rpd_used} hoje` : "";
    return { icon: "🟢", text: `Pronto${ms}${rpd}` };
  }
  if (item.state === "budget_guard") {
    return { icon: "🟡", text: "Poupando limite (volta em 1 min)" };
  }
  if (item.state === "cooldown") {
    return { icon: "⏳", text: `Descansando (${item.cooldown_sec}s)` };
  }
  if (item.state === "offline") {
    return { icon: "⚪", text: "Desligado no momento" };
  }
  return { icon: "⚪", text: "Não conectado" };
}

export function createProviderManager({ state, els, escapeHtml, setStatus, onImportedResponse }) {
  state.config = {
    ...state.config,
    providers: { ...createDefaultProviders(), ...(state.config?.providers || {}) },
  };
  state.draftProviders = JSON.parse(JSON.stringify(state.config.providers));
  state.welcomeOllamaModels = [];
  state.poolStatus = null;

  let welcomeShown = false;

  const setupWizard = createSetupWizard({
    onApplied: async () => {
      await loadConfig();
    },
    onOpenAdvanced: () => {
      void openSettings("api");
    },
  });

  function ensureExtraApiSelectOptions() {
    if (!els.cfgApiType) return;
    const extras = [
      { id: "gemini_lite", label: "Google Gemini Rápido (Grátis — dia a dia)", beforeFirst: true },
      { id: "groq_api", label: "Groq (Grátis — ultra-rápido)" },
      { id: "openrouter_api", label: "OpenRouter (Modelos gratuitos :free)" },
    ];
    for (const item of extras) {
      if (els.cfgApiType.querySelector(`option[value="${item.id}"]`)) continue;
      const opt = document.createElement("option");
      opt.value = item.id;
      opt.textContent = item.label;
      if (item.beforeFirst && els.cfgApiType.firstChild) {
        els.cfgApiType.insertBefore(opt, els.cfgApiType.firstChild);
      } else {
        els.cfgApiType.appendChild(opt);
      }
    }
  }
  ensureExtraApiSelectOptions();

  function normalizeConfig(rawCfg = {}, forcedProvider = null) {
    const providers = createDefaultProviders();
    const safePrefs = readSafeProviderPrefs();
    const incoming = rawCfg.providers || {};

    for (const [id, meta] of Object.entries(PROVIDER_META)) {
      const p = incoming[id] || {};
      const c = safePrefs[id] || {};
      providers[id] = {
        api_key: p.api_key || "",
        base_url: p.base_url || c.base_url || meta.defaultUrl || "",
        model: sanitizeModelForProvider(id, p.model ?? p.model_name ?? c.model ?? meta.defaultModel ?? ""),
      };
    }

    if (!providers.gemini_api.api_key && rawCfg.api_key) {
      providers.gemini_api.api_key = rawCfg.api_key;
    }
    if (!incoming.gemini_api && isSafeGeminiModel(rawCfg.model_name)) {
      providers.gemini_api.model = sanitizeModelForProvider("gemini_api", rawCfg.model_name);
    }
    if (!incoming.ollama && rawCfg.model_name && /:/.test(String(rawCfg.model_name))) {
      providers.ollama.model = String(rawCfg.model_name).trim();
    }

    const savedLocal = readActiveProviderPreference();
    let activeProvider = forcedProvider || rawCfg.provider || rawCfg.active_provider || "";
    if (rawCfg.ai_cycle?.enabled && !forcedProvider) {
      activeProvider = "auto_cycle";
    }
    if (activeProvider === "web_account") {
      activeProvider = rawCfg.providers?.web_account?.service || "gemini_web";
    }
    if (!PROVIDER_META[activeProvider]) {
      if (savedLocal && PROVIDER_META[savedLocal]) {
        activeProvider = savedLocal;
      } else {
        activeProvider = providers.gemini_api.api_key ? "auto_cycle" : "ollama";
      }
    }

    const activeData = providers[activeProvider] || {};
    const safeCloudModel = sanitizeModelForProvider("gemini_api", providers.gemini_api.model);
    const activeModelName = (PROVIDER_META[activeProvider].mode === "web" || activeProvider === "auto_cycle")
      ? safeCloudModel
      : (activeData.model || safeCloudModel);

    return {
      ...rawCfg,
      provider: activeProvider,
      providers,
      ai_cycle: rawCfg.ai_cycle || { enabled: activeProvider === "auto_cycle", timeout_sec: 8, strategy: "round_robin" },
      api_key: activeData.api_key || providers.gemini_api.api_key || rawCfg.api_key || "",
      model_name: activeModelName,
      auto_explain_on_select: rawCfg.auto_explain_on_select !== undefined ? !!rawCfg.auto_explain_on_select : true,
      lean_workspace: rawCfg.lean_workspace || "",
      lean_max_retries: parseInt(rawCfg.lean_max_retries, 10) || 4,
    };
  }

  function getActiveProviderInfo() {
    const id = state.config.provider && PROVIDER_META[state.config.provider] ? state.config.provider : "ollama";
    const meta = PROVIDER_META[id];
    const cfg = (state.config.providers && state.config.providers[id]) || {};
    return { id, meta, cfg };
  }

  function hasKeyForProvider(id) {
    const p = state.config.providers || {};
    if (id === "gemini_lite") {
      return !!(String(p.gemini_lite?.api_key || "").trim() || String(p.gemini_api?.api_key || "").trim());
    }
    return !!String(p[id]?.api_key || "").trim();
  }

  function isProviderConfigured() {
    const { id, meta } = getActiveProviderInfo();
    if (id === "auto_cycle") return true;
    return meta.needsKey ? hasKeyForProvider(id) : true;
  }

  async function refreshPoolStatus() {
    try {
      const res = await fetch("/api/ai/pool_status", { cache: "no-store" });
      if (res.ok) {
        state.poolStatus = await res.json();
        updateProviderBadge();
        renderSettingsPoolPanel();
      }
    } catch (err) {
      console.warn("Não foi possível atualizar o estado do pool:", err);
    }
  }

  async function syncProvidersNow(silent = false) {
    try {
      const res = await fetch("/api/ai/sync", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({}),
      });
      const data = await res.json();
      if (data.pool_status) {
        state.poolStatus = data.pool_status;
        updateProviderBadge();
        renderSettingsPoolPanel();
      }
      if (!silent) {
        const readyCount = (state.poolStatus?.providers || []).filter(x => x.state === "ready").length;
        showToast(
          readyCount > 0
            ? `Sincronizado! ${readyCount} assistente(s) pronto(s) para revezar.`
            : "Sincronizado. Conecte 1 assistente grátis ou use sua conta do navegador.",
          readyCount > 0 ? "success" : "warn",
          3400,
        );
      }
    } catch (_) {
      if (!silent) showToast("Não foi possível verificar os assistentes agora.", "error", 3600);
    }
  }

  async function resetPoolNow() {
    try {
      const res = await fetch("/api/ai/pool_reset", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({}),
      });
      const data = await res.json();
      if (!res.ok || data.error) {
        throw new Error(redactSecrets(data.error || `Erro HTTP ${res.status}`));
      }
      if (data.pool_status) state.poolStatus = data.pool_status;
      updateProviderBadge();
      renderSettingsPoolPanel();
      showToast("Todos os assistentes voltaram para a fila ativa.", "success", 2800);
    } catch (err) {
      showToast("Não foi possível acordar os assistentes: " + redactSecrets(err.message), "error", 4000);
    }
  }

  async function clearCacheNow() {
    try {
      const res = await fetch("/api/ai/cache_clear", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({}),
      });
      const data = await res.json();
      if (!res.ok || data.error) {
        throw new Error(redactSecrets(data.error || `Erro HTTP ${res.status}`));
      }
      showToast(`Memória limpa (${data.removed || 0} resposta(s) removida(s)).`, "success", 2800);
    } catch (err) {
      showToast("Não foi possível limpar a memória de respostas: " + redactSecrets(err.message), "error", 4000);
    }
  }

  // Semáforo limpo no topo do app
  function updateProviderBadge() {
    const { id, meta } = getActiveProviderInfo();
    els.btnProviderBadge.classList.remove("is-api", "is-web");
    if (meta.mode === "api" || id === "auto_cycle") els.btnProviderBadge.classList.add("is-api");
    if (meta.mode === "web") els.btnProviderBadge.classList.add("is-web");

    const poolItems = state.poolStatus?.providers || [];
    const readyItems = poolItems.filter(x => x.state === "ready");
    const restingCount = poolItems.filter(x => x.state === "cooldown" || x.state === "budget_guard").length;

    let badgeLabel = "";
    let tooltip = "";

    if (id === "auto_cycle") {
      if (readyItems.length > 0) {
        badgeLabel = `🟢 Pronto · ${readyItems.length} assistente${readyItems.length > 1 ? "s" : ""} ▾`;
        const names = readyItems.map(x => x.label).join(", ");
        tooltip = `Modo Sempre Disponível (revezamento em 8s). Prontos: ${names}${restingCount ? ` · ${restingCount} descansando` : ""}`;
      } else if (restingCount > 0) {
        badgeLabel = `🟡 Revezando · ${restingCount} descansando ▾`;
        tooltip = "Assistentes em pausa curta de proteção; conta do navegador pronta de reserva.";
      } else if (poolItems.length > 0) {
        badgeLabel = "🔴 Conectar assistente ▾";
        tooltip = "Clique para conectar um assistente gratuito em 30 segundos.";
      } else {
        badgeLabel = "🟢 Sempre Disponível · 8s ▾";
        tooltip = "Troca automática em 8 segundos entre assistentes conectados.";
      }
    } else if (meta.mode === "web") {
      badgeLabel = `🟡 ${meta.label} ▾`;
      tooltip = "Usando sua conta gratuita direto no navegador (sem código de acesso).";
    } else if (meta.mode === "local") {
      badgeLabel = `🟢 Offline · ${meta.label.replace("No PC (", "").replace(")", "")} ▾`;
      tooltip = "Rodando direto no seu computador, sem internet.";
    } else if (!hasKeyForProvider(id)) {
      badgeLabel = `🔴 Conectar ${meta.label} ▾`;
      tooltip = "Falta colar o código de acesso gratuito.";
    } else {
      badgeLabel = `🟢 ${meta.label} ▾`;
      tooltip = `Assistente ativo: ${meta.label}`;
    }

    els.providerBadgeText.textContent = badgeLabel;
    els.btnProviderBadge.title = tooltip;

    const isWeb = meta.mode === "web";
    els.webModeBanner.classList.toggle("visible", isWeb);
    if (isWeb) {
      els.webModeBannerText.textContent = `Modo ${meta.label} ativo — selecione qualquer trecho do PDF para abrir pronto no navegador e trazer a resposta de volta.`;
    } else if (id !== "auto_cycle") {
      els.notebook.querySelectorAll(".entry").forEach(ent => {
        if (ent.querySelector(".web-bridge-card")) ent.remove();
      });
    }
    renderQuickSwitcherMenu();
  }

  const quickMenuEl = els.quickProviderMenu;

  function initQuickSwitcherMenu() {
    if (!quickMenuEl) {
      throw new Error("O menu rápido de provedores não está presente no HTML.");
    }
    quickMenuEl.style.maxHeight = "76vh";
    quickMenuEl.style.overflowY = "auto";

    document.addEventListener("click", e => {
      if (!quickMenuEl.classList.contains("open")) return;
      if (quickMenuEl.parentElement.contains(e.target)) return;
      quickMenuEl.classList.remove("open");
    });
  }

  function renderQuickSwitcherMenu() {
    if (!quickMenuEl) return;
    const activeId = state.config.provider;
    const poolItems = state.poolStatus?.providers || [];
    const connectedPool = poolItems.filter(x => x.configured);
    const readyCount = poolItems.filter(x => x.state === "ready").length;
    const restingCount = poolItems.filter(x => x.state === "cooldown" || x.state === "budget_guard").length;

    const cycleSub = poolItems.length
      ? `${readyCount} pronto(s)${restingCount ? ` · ${restingCount} descansando` : ""} · reveza em 8s`
      : "Revezamento automático sem estourar limites";

    const liveRowsHtml = connectedPool.length > 0
      ? `
        <div class="prov-quick-group">Assistentes sincronizados</div>
        ${connectedPool.map(item => {
          const st = formatPoolStateLabel(item);
          return `
            <button type="button" class="prov-quick-item ${activeId === item.id ? "active" : ""}" data-quick-prov="${escapeHtml(item.id)}">
              <span>${st.icon} ${escapeHtml(item.label)}<span class="prov-quick-sub">${escapeHtml(st.text)}</span></span>
              <span>${activeId === item.id ? "Fixo" : "Usar"}</span>
            </button>
          `;
        }).join("")}
      `
      : "";

    quickMenuEl.innerHTML = `
      <div class="prov-quick-group">Modo recomendado</div>
      <button type="button" class="prov-quick-item ${activeId === "auto_cycle" ? "active" : ""}" data-quick-prov="auto_cycle">
        <span>⚡ Sempre Disponível (8s)<span class="prov-quick-sub">${escapeHtml(cycleSub)}</span></span>
        <span>${activeId === "auto_cycle" ? "Ativo" : "Ligar"}</span>
      </button>
      <button type="button" class="prov-quick-item" data-quick-prov="__wizard__">
        <span>✨ Conectar assistentes grátis (Fácil)<span class="prov-quick-sub">Assistente passo a passo — sem termos técnicos</span></span>
      </button>

      ${liveRowsHtml}

      <div class="prov-quick-group">Usar sua conta no navegador (sem código)</div>
      <button type="button" class="prov-quick-item ${activeId === "gemini_web" ? "active" : ""}" data-quick-prov="gemini_web">
        <span>🟡 Google Gemini (Navegador)<span class="prov-quick-sub">Grátis — copiar e colar guiado</span></span>
        <span>${activeId === "gemini_web" ? "Ativo" : "Usar"}</span>
      </button>
      <button type="button" class="prov-quick-item ${activeId === "chatgpt_web" ? "active" : ""}" data-quick-prov="chatgpt_web">
        <span>🟡 ChatGPT (Navegador)<span class="prov-quick-sub">Grátis — copiar e colar guiado</span></span>
        <span>${activeId === "chatgpt_web" ? "Ativo" : "Usar"}</span>
      </button>
      <button type="button" class="prov-quick-item ${activeId === "claude_web" ? "active" : ""}" data-quick-prov="claude_web">
        <span>🟡 Claude (Navegador)<span class="prov-quick-sub">Grátis — copiar e colar guiado</span></span>
        <span>${activeId === "claude_web" ? "Ativo" : "Usar"}</span>
      </button>

      <div class="prov-quick-group">Ações rápidas</div>
      <button type="button" class="prov-quick-item" data-quick-prov="__sync_now__">
        <span>🔄 Sincronizar assistentes agora<span class="prov-quick-sub">Testa todos ao mesmo tempo (~2s)</span></span>
      </button>
      ${restingCount > 0 ? `
      <button type="button" class="prov-quick-item" data-quick-prov="__reset_pool__">
        <span>↻ Acordar assistentes descansando (${restingCount})</span>
      </button>` : ""}
      <button type="button" class="prov-quick-item" data-quick-prov="__clear_cache__">
        <span>🧹 Limpar memória de respostas<span class="prov-quick-sub">Gera novas explicações para trechos repetidos</span></span>
      </button>
      <button type="button" class="prov-quick-item" data-quick-prov="__settings__">
        <span>⚙ Configurações técnicas (Avançado)...</span>
      </button>
    `;

    quickMenuEl.querySelectorAll("[data-quick-prov]").forEach(btn => {
      btn.addEventListener("click", async () => {
        const target = btn.dataset.quickProv;
        quickMenuEl.classList.remove("open");
        if (target === "__wizard__") {
          setupWizard.open();
          return;
        }
        if (target === "__settings__") {
          const mode = getActiveProviderInfo().meta.mode;
          openSettings(mode === "auto" ? "api" : mode);
          return;
        }
        if (target === "__sync_now__") {
          setStatus("Sincronizando assistentes em paralelo...");
          await syncProvidersNow(false);
          setStatus("Sincronização concluída.");
          return;
        }
        if (target === "__reset_pool__") {
          await resetPoolNow();
          return;
        }
        if (target === "__clear_cache__") {
          await clearCacheNow();
          return;
        }
        await quickSwitchProvider(target);
      });
    });
  }

  function toggleQuickSwitcherMenu() {
    if (!quickMenuEl) return;
    renderQuickSwitcherMenu();
    quickMenuEl.classList.toggle("open");
    if (quickMenuEl.classList.contains("open")) {
      void refreshPoolStatus();
    }
  }

  async function persistProviderConfig(activeProvider, providersMap, extraFlags = {}) {
    const cleanProviders = createDefaultProviders();
    for (const [id, meta] of Object.entries(PROVIDER_META)) {
      const src = (providersMap && providersMap[id]) || {};
      cleanProviders[id] = {
        api_key: String(src.api_key || "").trim(),
        base_url: String(src.base_url || meta.defaultUrl || "").trim(),
        model: sanitizeModelForProvider(id, src.model),
      };
    }

    const activeMeta = PROVIDER_META[activeProvider] || PROVIDER_META.ollama;
    const activeData = cleanProviders[activeProvider] || {};
    const cleanGeminiModel = sanitizeModelForProvider("gemini_api", cleanProviders.gemini_api.model);

    let topLevelModel = cleanGeminiModel;
    if (activeMeta.mode === "local") topLevelModel = activeData.model || "";
    else if (activeMeta.mode === "api") topLevelModel = sanitizeModelForProvider(activeProvider, activeData.model);

    const payload = {
      provider: activeProvider,
      active_provider: activeProvider,
      providers: cleanProviders,
      ai_cycle: {
        ...(state.config.ai_cycle || {}),
        enabled: activeProvider === "auto_cycle",
        timeout_sec: extraFlags.timeout_sec ?? state.config.ai_cycle?.timeout_sec ?? 8,
        strategy: extraFlags.strategy ?? state.config.ai_cycle?.strategy ?? "round_robin",
        fallback_web_service: extraFlags.fallback_web_service ?? state.config.ai_cycle?.fallback_web_service ?? "gemini_web",
      },
      api_key: activeData.api_key || cleanProviders.gemini_api.api_key || "",
      model_name: topLevelModel,
      base_url: activeData.base_url || "",
      auto_explain_on_select: extraFlags.auto_explain_on_select ?? state.config.auto_explain_on_select,
      lean_workspace: extraFlags.lean_workspace ?? state.config.lean_workspace,
      lean_max_retries: extraFlags.lean_max_retries ?? state.config.lean_max_retries,
    };

    writeSafeProviderPrefs(activeProvider, cleanProviders);

    const res = await fetch("/api/config", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok || data.error) throw new Error(redactSecrets(data.error || `Erro HTTP ${res.status}`));

    if (data.pool_status) state.poolStatus = data.pool_status;
    state.config = normalizeConfig({ ...(data.config || {}), providers: cleanProviders }, activeProvider);
    updateProviderBadge();
  }

  async function quickSwitchProvider(targetProvider) {
    if (!PROVIDER_META[targetProvider]) return;
    const meta = PROVIDER_META[targetProvider];

    if (meta.needsKey && !hasKeyForProvider(targetProvider)) {
      setupWizard.open("cloud");
      setStatus(`Cole seu código gratuito para conectar ${meta.label}.`);
      return;
    }

    try {
      await persistProviderConfig(targetProvider, state.config.providers);
      const desc = targetProvider === "auto_cycle"
        ? "revezamento automático em 8s"
        : (meta.mode === "web" ? "conta do navegador" : "pronto para uso");
      setStatus(`Assistente alterado para ${meta.label} (${desc}).`);
    } catch (err) {
      showToast("Não foi possível trocar o assistente: " + redactSecrets(err.message), "error", 4800);
    }
  }

  function setActiveCfgTab(tabName) {
    els.cfgTabs.forEach(btn => btn.classList.toggle("active", btn.dataset.cfgTab === tabName));
    els.cfgPanes.forEach(pane => pane.classList.toggle("active", pane.dataset.cfgPane === tabName));
    els.advancedPanes.forEach(pane => { pane.hidden = pane.dataset.advancedPane !== tabName; });
  }

  function setTestBox(boxEl, kind, text) {
    boxEl.className = "cfg-test-box" + (kind ? ` ${kind}` : "");
    boxEl.textContent = redactSecrets(text || "");
  }

  function saveCurrentLocalInputsToDraft() {
    const id = state.editingLocalProvider;
    if (!id || !state.draftProviders[id]) return;
    state.draftProviders[id].base_url = els.cfgLocalUrl.value.trim();
    state.draftProviders[id].api_key = els.cfgLocalKey.value.trim();
    state.draftProviders[id].model = els.cfgLocalModel.value.trim();
  }

  function saveCurrentApiInputsToDraft() {
    const id = state.editingApiProvider;
    if (!id || !state.draftProviders[id]) return;
    state.draftProviders[id].api_key = els.cfgApiKey.value.trim();
    state.draftProviders[id].base_url = els.cfgApiUrl.value.trim();
    state.draftProviders[id].model = sanitizeModelForProvider(id, els.cfgApiModel.value.trim());
  }

  function renderLocalProviderFields(providerId) {
    const id = PROVIDER_META[providerId]?.mode === "local" ? providerId : "ollama";
    const meta = PROVIDER_META[id];
    const data = state.draftProviders[id] || { api_key: "", base_url: meta.defaultUrl, model: "" };

    state.editingLocalProvider = id;
    els.cfgLocalType.value = id;
    els.cfgLocalUrl.value = data.base_url || meta.defaultUrl || "";
    els.cfgLocalUrl.placeholder = meta.defaultUrl || "http://127.0.0.1:11434";
    els.grpLocalKey.style.display = meta.showKey ? "block" : "none";
    els.cfgLocalKey.value = data.api_key || "";
    els.cfgLocalModel.value = data.model || "";
    els.cfgLocalModel.placeholder = meta.placeholderModel || "Nome do modelo";
    els.localModelSuggestions.innerHTML = "";
    setTestBox(els.cfgTestLocal, "", "");
  }

  function renderApiProviderFields(providerId) {
    ensureExtraApiSelectOptions();
    const id = PROVIDER_META[providerId]?.mode === "api" ? providerId : "gemini_lite";
    const meta = PROVIDER_META[id];
    const data = state.draftProviders[id] || { api_key: "", base_url: meta.defaultUrl, model: meta.defaultModel };

    state.editingApiProvider = id;
    els.cfgApiType.value = id;
    els.cfgApiKey.value = data.api_key || "";
    els.cfgApiKey.type = "password";
    els.cfgApiKey.placeholder = meta.keyPlaceholder || "Cole seu código de acesso...";
    els.btnToggleKey.textContent = "Mostrar";
    els.cfgApiKeyHint.innerHTML = meta.keyHint || "";
    els.grpApiUrl.style.display = meta.showUrl ? "block" : "none";
    els.cfgApiUrl.value = data.base_url || meta.defaultUrl || "";
    els.cfgApiModel.value = sanitizeModelForProvider(id, data.model || meta.defaultModel);
    els.cfgApiModel.placeholder = meta.placeholderModel || "Nome do modelo";
    els.apiModelSuggestions.innerHTML = "";
    setTestBox(els.cfgTestApi, "", "");
  }

  let keepCycleCheckbox = null;
  let settingsPoolPanelEl = null;

  function renderSettingsPoolPanel() {
    if (!settingsPoolPanelEl) return;
    const poolItems = state.poolStatus?.providers || [];
    const connected = poolItems.filter(x => x.configured);
    const readyCount = poolItems.filter(x => x.state === "ready").length;
    const restingCount = poolItems.filter(x => x.state === "cooldown" || x.state === "budget_guard").length;

    const listEl = settingsPoolPanelEl.querySelector("[data-pool-list]");
    const summaryEl = settingsPoolPanelEl.querySelector("[data-pool-summary]");
    const btnWake = settingsPoolPanelEl.querySelector("[data-pool-wake]");

    if (summaryEl) {
      summaryEl.textContent = connected.length > 0
        ? `${readyCount} pronto(s) · ${restingCount} em pausa · ${connected.length} conectado(s)`
        : "Nenhum assistente automático conectado ainda.";
    }
    if (btnWake) {
      btnWake.hidden = restingCount === 0;
    }
    if (listEl) {
      if (connected.length === 0) {
        listEl.innerHTML = `<div class="field-hint">Conecte pelo menos uma chave gratuita (Gemini, Groq ou OpenRouter) ou ative o Ollama local.</div>`;
      } else {
        listEl.innerHTML = connected.map(item => {
          const st = formatPoolStateLabel(item);
          return `
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:5px 8px;border-radius:6px;background:rgba(23,68,90,0.06);font-size:12px;">
              <span><strong>${st.icon} ${escapeHtml(item.label)}</strong></span>
              <span style="opacity:0.85;">${escapeHtml(st.text)}</span>
            </div>
          `;
        }).join("");
      }
    }
  }

  function ensureCycleModalControl() {
    if (keepCycleCheckbox || !els.modal) return;
    const actionsEl = els.modal.querySelector(".modal-actions");
    if (!actionsEl || !actionsEl.parentElement) return;

    const wrap = document.createElement("div");
    wrap.style.cssText = "margin-top:12px;padding:10px 12px;border-radius:10px;border:1px solid rgba(23,68,90,0.18);background:rgba(23,68,90,0.03);";
    wrap.innerHTML = `
      <label class="cfg-active-radio" style="margin:0 0 8px;">
        <input type="checkbox" id="cfg-keep-auto-cycle" />
        <span>⚡ Manter <strong>Modo Sempre Disponível (8s)</strong> ativo — reveza entre todos os assistentes conectados sem estourar limites</span>
      </label>
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:8px;">
        <span data-pool-summary style="font-size:12px;font-weight:600;color:#17445A;">A verificar assistentes...</span>
        <div style="display:flex;gap:6px;flex-wrap:wrap;">
          <button type="button" class="btn-soft-paper" data-pool-sync style="font-size:12px;padding:4px 8px;">🔄 Sincronizar</button>
          <button type="button" class="btn-soft-paper" data-pool-wake style="font-size:12px;padding:4px 8px;" hidden>↻ Acordar</button>
          <button type="button" class="btn-ghost-paper" data-pool-cache style="font-size:12px;padding:4px 8px;">🧹 Limpar memória</button>
        </div>
      </div>
      <div data-pool-list style="display:grid;gap:5px;"></div>
    `;

    actionsEl.parentElement.insertBefore(wrap, actionsEl);
    keepCycleCheckbox = wrap.querySelector("#cfg-keep-auto-cycle");
    settingsPoolPanelEl = wrap;

    wrap.querySelector("[data-pool-sync]")?.addEventListener("click", async e => {
      const btn = e.currentTarget;
      btn.disabled = true;
      try {
        await syncProvidersNow(false);
      } finally {
        btn.disabled = false;
      }
    });
    wrap.querySelector("[data-pool-wake]")?.addEventListener("click", () => void resetPoolNow());
    wrap.querySelector("[data-pool-cache]")?.addEventListener("click", () => void clearCacheNow());
  }

  function populateSettingsModal(preferredTab = null) {
    ensureExtraApiSelectOptions();
    ensureCycleModalControl();
    state.draftProviders = JSON.parse(JSON.stringify(state.config.providers || createDefaultProviders()));
    const { id: activeId, meta: activeMeta } = getActiveProviderInfo();
    const localId = activeMeta.mode === "local" ? activeId : "ollama";
    const apiId = activeMeta.mode === "api" ? activeId : "gemini_lite";
    const webId = activeMeta.mode === "web" ? activeId : (state.config.ai_cycle?.fallback_web_service || "gemini_web");

    renderLocalProviderFields(localId);
    renderApiProviderFields(apiId);
    els.cfgWebService.value = webId;

    const targetTab = preferredTab || (activeMeta.mode === "auto" ? "api" : activeMeta.mode) || "local";
    els.radioModeLocal.checked = targetTab === "local";
    els.radioModeApi.checked = targetTab === "api";
    els.radioModeWeb.checked = targetTab === "web";

    if (keepCycleCheckbox) {
      keepCycleCheckbox.checked = activeId === "auto_cycle";
    }

    els.cfgAuto.checked = !!state.config.auto_explain_on_select;
    els.cfgLeanWs.value = state.config.lean_workspace || "";
els.cfgRetries.value = state.config.lean_max_retries || 4;
    els.advancedDetails.open = false;
    setActiveCfgTab(targetTab);
    renderSettingsPoolPanel();
  }

  async function loadConfig() {
    try {
      const res = await fetch("/api/config");
      const data = await res.json();
      if (!res.ok || data.error) throw new Error(redactSecrets(data.error || `Erro HTTP ${res.status}`));
      if (data.pool_status) state.poolStatus = data.pool_status;
      state.config = normalizeConfig(data.config || {});
      els.cfgLeanDiag.textContent = data.lean_diag || "";
      updateProviderBadge();

      if (data.first_run && !welcomeShown) {
        welcomeShown = true;
        setupWizard.open();
      } else {
        // Reconsulta o status após ~2.5s para capturar a sincronização paralela do boot
        window.setTimeout(() => { void refreshPoolStatus(); }, 2500);
      }

      const { meta } = getActiveProviderInfo();
      if (meta.needsKey && !isProviderConfigured()) {
        setStatus("Clique no botão do topo para conectar um assistente gratuito em 30 segundos.");
      }
    } catch (err) {
      updateProviderBadge();
      console.error("Não foi possível carregar as configurações:", err);
      setStatus("Usando configuração local atual.");
    }
  }

  async function openSettings(preferredTab = null) {
    await loadConfig();
    populateSettingsModal(preferredTab);
    els.modal.style.display = "flex";
  }

  function closeSettings() {
    els.cfgApiKey.type = "password";
    els.btnToggleKey.textContent = "Mostrar";
    els.modal.style.display = "none";
  }

  els.btnSettings.addEventListener("click", () => openSettings());
  els.btnProviderBadge.addEventListener("click", () => toggleQuickSwitcherMenu());
  els.btnExitWebMode.addEventListener("click", () => setupWizard.open("cloud"));
  els.btnCfgCancel.addEventListener("click", closeSettings);
  els.modal.addEventListener("click", e => { if (e.target === els.modal) closeSettings(); });

  els.cfgTabs.forEach(btn => {
    btn.addEventListener("click", () => {
      const tab = btn.dataset.cfgTab;
      setActiveCfgTab(tab);
      if (tab === "local") els.radioModeLocal.checked = true;
      if (tab === "api") els.radioModeApi.checked = true;
      if (tab === "web") els.radioModeWeb.checked = true;
    });
  });

  els.cfgLocalType.addEventListener("change", () => {
    saveCurrentLocalInputsToDraft();
    renderLocalProviderFields(els.cfgLocalType.value);
    els.radioModeLocal.checked = true;
  });

  els.cfgApiType.addEventListener("change", () => {
    saveCurrentApiInputsToDraft();
    renderApiProviderFields(els.cfgApiType.value);
    els.radioModeApi.checked = true;
  });

  els.cfgWebService.addEventListener("change", () => { els.radioModeWeb.checked = true; });

  els.btnToggleKey.addEventListener("click", () => {
    const showing = els.cfgApiKey.type === "text";
    els.cfgApiKey.type = showing ? "password" : "text";
    els.btnToggleKey.textContent = showing ? "Mostrar" : "Ocultar";
  });

  async function fetchModelsForProvider(kind) {
    const isLocal = kind === "local";
    const provider = isLocal ? els.cfgLocalType.value : els.cfgApiType.value;
    let apiKey = isLocal ? els.cfgLocalKey.value.trim() : els.cfgApiKey.value.trim();
    if (provider === "gemini_lite" && !apiKey) {
      apiKey = (state.draftProviders.gemini_api?.api_key || state.config.providers?.gemini_api?.api_key || "").trim();
    }
    const baseUrl = (isLocal ? els.cfgLocalUrl.value : els.cfgApiUrl.value).trim() || PROVIDER_META[provider]?.defaultUrl || "";
    const btn = isLocal ? els.btnFetchLocal : els.btnFetchApi;
    const hintEl = isLocal ? els.cfgLocalHint : els.cfgApiHint;
    const listEl = isLocal ? els.localModelSuggestions : els.apiModelSuggestions;
    const modelInput = isLocal ? els.cfgLocalModel : els.cfgApiModel;

    if (!isLocal && !apiKey) {
      showToast(`Cole o código de acesso para ${PROVIDER_META[provider]?.label || provider} primeiro.`, "warn", 4200);
      return;
    }

    try {
      btn.disabled = true;
      hintEl.textContent = isLocal ? "Consultando modelos instalados..." : "Consultando modelos disponíveis...";
      const res = await fetch("/api/models", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ provider, api_key: apiKey, base_url: baseUrl }),
      });
      const data = await res.json();
      if (!res.ok || data.error) throw new Error(redactSecrets(data.error || `Erro HTTP ${res.status}`));

      const models = (data.models || []).map(m => (provider === "gemini_api" || provider === "gemini_lite") ? String(m).replace(/^models\//i, "") : String(m));
      if (models.length > 0) {
        listEl.innerHTML = models.map(m => `<option value="${escapeHtml(m)}"></option>`).join("");
        if (isLocal && !modelInput.value.trim()) {
          const visionPick = models.find(m => /vl|vision|gemma3|llava|minicpm|pixtral/i.test(m));
          if (visionPick) modelInput.value = visionPick;
        }
        hintEl.textContent = `Encontrados ${models.length} modelos (ex.: ${models.slice(0, 3).join(", ")}).`;
      } else {
        hintEl.textContent = "Nenhum modelo retornado. Digite o nome manualmente.";
      }
    } catch (err) {
      hintEl.textContent = "Erro ao buscar modelos: " + redactSecrets(err.message);
    } finally {
      btn.disabled = false;
    }
  }

  async function requestProviderConnectionTest(provider, apiKey, baseUrl, model) {
    let res = await fetch("/api/test_provider", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ provider, api_key: apiKey, base_url: baseUrl, model, model_name: model }),
    });
    if (res.status === 404) {
      res = await fetch("/api/models", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ provider, api_key: apiKey, base_url: baseUrl }),
      });
    }
    const data = await res.json();
    if (!res.ok || data.error || data.ok === false) {
      throw new Error(redactSecrets(data.error || data.message || `Erro HTTP ${res.status}`));
    }
    return data.message || (Array.isArray(data.models)
      ? `Conexão OK! ${data.models.length} modelos disponíveis.`
      : "Conexão confirmada!");
  }

  async function testProviderConnection(kind) {
    const isLocal = kind === "local";
    const provider = isLocal ? els.cfgLocalType.value : els.cfgApiType.value;
    let apiKey = isLocal ? els.cfgLocalKey.value.trim() : els.cfgApiKey.value.trim();
    if (provider === "gemini_lite" && !apiKey) {
      apiKey = (state.draftProviders.gemini_api?.api_key || state.config.providers?.gemini_api?.api_key || "").trim();
    }
    const baseUrl = (isLocal ? els.cfgLocalUrl.value : els.cfgApiUrl.value).trim() || PROVIDER_META[provider]?.defaultUrl || "";
    const model = sanitizeModelForProvider(provider, (isLocal ? els.cfgLocalModel.value : els.cfgApiModel.value).trim());
    const btn = isLocal ? els.btnTestLocal : els.btnTestApi;
    const box = isLocal ? els.cfgTestLocal : els.cfgTestApi;

    if (!isLocal && !apiKey) {
      setTestBox(box, "err", "Cole seu código de acesso antes de testar.");
      return false;
    }
    try {
      btn.disabled = true;
      setTestBox(box, "wait", "Testando conexão...");
      const message = await requestProviderConnectionTest(provider, apiKey, baseUrl, model);
      setTestBox(box, "ok", message);
      return true;
    } catch (err) {
      setTestBox(box, "err", "Falha no teste: " + redactSecrets(err.message));
      return false;
    } finally {
      btn.disabled = false;
    }
  }

  function closeWelcomeWizard() {
    if (els.welcomeModal) els.welcomeModal.hidden = true;
  }
  if (els.btnWelcomeAdvanced) {
    els.btnWelcomeAdvanced.addEventListener("click", async () => {
      closeWelcomeWizard();
      await openSettings();
    });
  }
  if (els.btnWelcomeLater) {
    els.btnWelcomeLater.addEventListener("click", closeWelcomeWizard);
  }

  els.btnFetchLocal.addEventListener("click", () => fetchModelsForProvider("local"));
  els.btnFetchApi.addEventListener("click", () => fetchModelsForProvider("api"));
  els.btnTestLocal.addEventListener("click", () => testProviderConnection("local"));
  els.btnTestApi.addEventListener("click", () => testProviderConnection("api"));

  els.btnCfgSave.addEventListener("click", async () => {
    saveCurrentLocalInputsToDraft();
    saveCurrentApiInputsToDraft();

    let activeProvider = "ollama";
    if (keepCycleCheckbox?.checked) {
      activeProvider = "auto_cycle";
    } else if (els.radioModeLocal.checked) {
      activeProvider = els.cfgLocalType.value;
    } else if (els.radioModeApi.checked) {
      activeProvider = els.cfgApiType.value;
    } else if (els.radioModeWeb.checked) {
      activeProvider = els.cfgWebService.value;
    }

    try {
      await persistProviderConfig(activeProvider, state.draftProviders, {
        auto_explain_on_select: els.cfgAuto.checked,
        lean_workspace: els.cfgLeanWs.value.trim(),
        lean_max_retries: parseInt(els.cfgRetries.value, 10) || 4,
        fallback_web_service: els.cfgWebService.value || "gemini_web",
      });
      closeSettings();
      setStatus("Configurações salvas! Sincronizando assistentes...");
      void syncProvidersNow(true);
    } catch (err) {
      showToast("Erro ao salvar configurações: " + redactSecrets(err.message), "error", 4800);
    }
  });

  /* =========================================================
     MODO CONTA DO NAVEGADOR (SEM CÓDIGO DE ACESSO)
     ========================================================= */

  function buildFallbackWebPrompt(action, extra = {}, language = "pt-BR") {
    const selectedTextContext = extra.selected_text
      ? `\nTrecho selecionado do PDF:\n${extra.selected_text}`
      : "";
    const languageInstruction = String(language).toLowerCase().startsWith("pt")
      ? "Responda em português do Brasil."
      : "Respond in English.";
    if (action === "explain") {
      return [
        "Analise o trecho selecionado ou a imagem recortada do livro de matemática/física e escreva uma explicação clara.",
        "Use Markdown com fórmulas LaTeX ($...$ e $$...$$).",
        "Inclua: (1) Enunciado/fórmula transcrita, (2) Intuição física/geométrica, (3) Significado de cada termo e (4) Passo a passo da dedução.",
        languageInstruction,
        selectedTextContext,
      ].join("\n");
    }
    if (action === "formalize") {
      return [
        "Apresente uma formalização matemática rigorosa (Markdown + LaTeX) explicitando hipóteses, domínio de validade e limites/contraexemplos.",
        languageInstruction,
        selectedTextContext,
        extra.previous_explanation ? `\nContexto anterior:\n${extra.previous_explanation}` : "",
      ].filter(Boolean).join("\n");
    }
    if (action === "lean") {
      return [
        "Escreva uma formalização completa em Lean 4 (evitando sorry) para o resultado abaixo, em bloco ```lean4 ... ```.",
        languageInstruction,
        selectedTextContext,
        extra.formalization_text ? `\nFormalização de referência:\n${extra.formalization_text}` : "",
      ].filter(Boolean).join("\n");
    }
    return [
      "Responda com rigor (Markdown + LaTeX) à dúvida sobre o trecho ou a imagem recortada.",
      languageInstruction,
      `Dúvida: ${extra.question || ""}`,
      selectedTextContext,
      extra.history_text ? `\nContexto já estudado:\n${extra.history_text}` : "",
    ].filter(Boolean).join("\n");
  }

  function dataUrlToBlob(dataUrl) {
    const parts = dataUrl.split(",");
    const mime = (parts[0].match(/:(.*?);/) || [])[1] || "image/png";
    const bin = atob(parts[1]);
    const arr = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
    return new Blob([arr], { type: mime });
  }

  function simpleMarkdownFallback(md) {
    return escapeHtml(md)
      .replace(/```(\w*)\n([\s\S]*?)```/g, (_, _lang, code) => `<pre><code>${code}</code></pre>`)
      .replace(/^### (.*)$/gm, "<h3>$1</h3>")
      .replace(/^## (.*)$/gm, "<h2>$1</h2>")
      .replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>")
      .replace(/\n{2,}/g, "</p><p>")
      .replace(/^/, "<p>")
      .replace(/$/, "</p>");
  }

  function renderWebBridgeCard(action, bridgeData, extra = {}) {
    const { id: activeId, meta } = getActiveProviderInfo();
    const resolvedMeta = resolveWebFallbackMeta({
      web_targets: extra.web_targets,
      service: extra.service || bridgeData.service,
      service_name: extra.service_name || bridgeData.service_name,
      service_url: bridgeData.service_url,
    }, meta);
    const serviceLabel = bridgeData.service_label || bridgeData.service_name || resolvedMeta.label || "Conta do Navegador";
    const rawUrl = bridgeData.service_url || resolvedMeta.webUrl || meta.webUrl || "https://gemini.google.com/app";
    const serviceUrl = /^https:\/\//i.test(rawUrl) ? rawUrl : "https://gemini.google.com/app";
    const english = state.lang === "en";
    const promptText = bridgeData.prompt || buildFallbackWebPrompt(action, extra, state.lang);
    const page = safePage(extra.page ?? state.lastCropPage);
    const hasImage = !!(state.lastCropDataUrl && state.lastCropDataUrl.startsWith("data:image"));

    const actionLabels = english
      ? { explain: "1. Explanation", formalize: "2. Formalization & Limits", lean: "3. Lean 4 Proof", followup: "Question" }
      : { explain: "1. Explicação", formalize: "2. Formalização & Limites", lean: "3. Prova em Lean 4", followup: "Pergunta" };
    const cardText = english
      ? {
          page: "Page",
          hint: "No setup needed: copy the image and question, paste into your browser account, and import the answer below.",
          copyImage: "1. Copy Image",
          copyPrompt: "2. Copy Question",
          open: "3. Open",
          promptDetails: "View / edit generated question",
          pasteLabel: "4. Paste the answer here:",
          pastePlaceholder: "Paste the response and click Import into notebook...",
          waiting: "Waiting for answer...",
          import: "Import into notebook",
          copiedImage: "Image copied! Press Ctrl+V in the chat.",
          downloadedImage: "Image saved — drag it into the chat.",
          copiedPrompt: "Question copied! Press Ctrl+V in the chat.",
          pasteFirst: "Paste the answer before importing.",
          rendering: "Formatting in your notebook...",
          imported: "Lean 4 code imported.",
          localFallback: "Formatted locally.",
          ready: `Ready to use with ${serviceLabel}.`,
        }
      : {
          page: "Página",
          hint: "Sem configurar códigos: copie o recorte e a pergunta, cole na sua conta grátis no navegador e traga a resposta para o caderno.",
          copyImage: "1. Copiar Recorte",
          copyPrompt: "2. Copiar Pergunta",
          open: "3. Abrir",
          promptDetails: "Ver / editar pergunta pronta",
          pasteLabel: "4. Cole aqui a resposta copiada do site:",
          pastePlaceholder: "Cole a resposta aqui e clique em Trazer para o caderno...",
          waiting: "Aguardando resposta...",
          import: "Trazer para o caderno",
          copiedImage: "Recorte copiado! Cole (Ctrl+V) no chat.",
          downloadedImage: "Imagem salva — arraste para o chat.",
          copiedPrompt: "Pergunta copiada! Cole (Ctrl+V) no chat.",
          pasteFirst: "Cole a resposta antes de importar.",
          rendering: "Formatando no caderno...",
          imported: "Código Lean 4 importado.",
          localFallback: "Formatado localmente.",
          ready: `Pronto para usar no navegador (${serviceLabel}).`,
        };

    const cardHtml = `
      <div class="web-bridge-card">
        <div class="wb-head">
          <span class="wb-badge">${escapeHtml(serviceLabel)}</span>
          <span class="wb-action-label">${escapeHtml(actionLabels[action] || (english ? "Step" : "Etapa"))} &bull; ${cardText.page} ${page}</span>
        </div>
        <p class="wb-hint">${cardText.hint}</p>
        <div class="wb-actions">
          ${hasImage ? `<button type="button" class="wb-btn wb-copy-img">${cardText.copyImage}</button>` : ""}
          <button type="button" class="wb-btn wb-copy-prompt">${cardText.copyPrompt}</button>
          <a class="wb-btn wb-btn-open" href="${escapeHtml(serviceUrl)}" target="_blank" rel="noopener">${cardText.open} ${escapeHtml(serviceLabel)} ↗</a>
          <a class="wb-btn" href="https://gemini.google.com/app" target="_blank" rel="noopener">Gemini ↗</a>
          <a class="wb-btn" href="https://chatgpt.com/" target="_blank" rel="noopener">ChatGPT ↗</a>
          <a class="wb-btn" href="https://claude.ai/new" target="_blank" rel="noopener">Claude ↗</a>
        </div>
        <details class="wb-prompt-details">
          <summary>${cardText.promptDetails}</summary>
          <textarea class="wb-prompt-source">${escapeHtml(promptText)}</textarea>
        </details>
        <div class="wb-import-area">
          <label>${cardText.pasteLabel}</label>
          <textarea class="wb-paste-input" rows="5" placeholder="${cardText.pastePlaceholder}"></textarea>
          <div class="wb-import-row">
            <span class="wb-feedback">${cardText.waiting}</span>
            <button type="button" class="wb-btn wb-btn-import">${cardText.import}</button>
          </div>
        </div>
      </div>
    `;

    const cardContainer = document.createElement("div");
    cardContainer.innerHTML = cardHtml;
    const wrapper = cardContainer.firstElementChild;
    const btnCopyImg = wrapper.querySelector(".wb-copy-img");
    const btnCopyPrompt = wrapper.querySelector(".wb-copy-prompt");
    const promptSource = wrapper.querySelector(".wb-prompt-source");
    const pasteInput = wrapper.querySelector(".wb-paste-input");
    const btnImport = wrapper.querySelector(".wb-btn-import");
    const feedback = wrapper.querySelector(".wb-feedback");

    if (btnCopyImg) {
      btnCopyImg.addEventListener("click", async () => {
        try {
          const blob = dataUrlToBlob(state.lastCropDataUrl);
          if (navigator.clipboard && window.ClipboardItem) {
            await navigator.clipboard.write([new ClipboardItem({ "image/png": blob })]);
            feedback.textContent = cardText.copiedImage;
            return;
          }
          throw new Error();
        } catch (_) {
          const a = document.createElement("a");
          a.href = state.lastCropDataUrl;
          a.download = `recorte_pag_${state.lastCropPage}.png`;
          a.click();
          feedback.textContent = cardText.downloadedImage;
        }
      });
    }

    btnCopyPrompt.addEventListener("click", async () => {
      try { await navigator.clipboard.writeText(promptSource.value); }
      catch (_) { promptSource.select(); document.execCommand("copy"); }
      feedback.textContent = cardText.copiedPrompt;
    });

    btnImport.addEventListener("click", async () => {
      const rawMd = pasteInput.value.trim();
      if (!rawMd) { feedback.textContent = cardText.pasteFirst; return; }
      btnImport.disabled = true;
      feedback.textContent = cardText.rendering;

      let data = null;
      try {
        const res = await fetch("/api/import_web_response", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            action,
            language: getLang(),
            provider: activeId,
            response_text: rawMd,
            markdown: rawMd,
            page,
            question: extra.question || "",
          }),
        });
        const parsed = await res.json();
        if (!res.ok || parsed.error) {
          throw new Error(redactSecrets(parsed.error || `Erro HTTP ${res.status}`));
        }
        data = parsed;
      } catch (err) {
        console.warn("Falha ao importar pelo servidor; usando conversão local:", err);
        setStatus(cardText.localFallback);
      }

      if (!data) {
        const leanMatch = rawMd.match(/```(?:lean4?|lean)\s*([\s\S]*?)```/i);
        const leanCode = leanMatch ? leanMatch[1].trim() : "";
        data = {
          markdown: rawMd,
          html: simpleMarkdownFallback(rawMd),
          lean_code: leanCode,
          lean_web_url: leanCode ? `https://live.lean-lang.org/#code=${encodeURIComponent(leanCode)}` : "",
          check: action === "lean"
            ? { lean_installed: false, success: false, has_sorry: /\bsorry\b/.test(leanCode), message: cardText.imported }
            : undefined,
        };
      }

      if (typeof onImportedResponse !== "function") {
        throw new Error("O callback de importação não foi configurado.");
      }
      onImportedResponse(action, data, extra, wrapper);
    });

    setStatus(cardText.ready);
    return wrapper;
  }

  async function triggerWebBridge(action, extra = {}) {
    const { id: activeId, meta } = getActiveProviderInfo();
    const hasServerBridge = !extra.pool_prompt && !(Array.isArray(extra.web_targets) && extra.web_targets.length > 0);
    const fallbackMeta = resolveWebFallbackMeta(extra, meta);
    let bridgeData = {
      service_label: fallbackMeta.label,
      service_url: fallbackMeta.webUrl,
      prompt: extra.pool_prompt || buildFallbackWebPrompt(action, extra, getLang()),
    };
    let fallbackUsed = false;
    if (hasServerBridge) {
      try {
        const res = await fetch("/api/web_prompt", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            action,
            provider: activeId,
            service: activeId,
            language: getLang(),
            image_data_url: state.lastCropDataUrl || "",
            selected_text: state.lastSelectedText || "",
            ...extra,
          }),
        });
        const parsed = await res.json();
        if (!res.ok || parsed.error) {
          throw new Error(redactSecrets(parsed.error || `Erro HTTP ${res.status}`));
        }
        bridgeData = { ...bridgeData, ...parsed };
      } catch (err) {
        fallbackUsed = true;
        console.warn("Falha ao gerar o prompt no servidor; usando o prompt local:", err);
      }
    } else {
      console.info("Usando o prompt e o alvo Web recebidos do fallback do pool.");
    }
    const card = renderWebBridgeCard(action, bridgeData, extra);
    if (fallbackUsed) {
      setStatus("Pronto com pergunta local.");
    }
    return card;
  }

  return {
    getActiveProviderInfo,
    isProviderConfigured,
    updateProviderBadge,
    loadConfig,
    saveConfig: persistProviderConfig,
    testProviderConnection,
    initQuickSwitcherMenu,
    openSettings,
    closeSettings,
    triggerWebBridge,
    renderWebBridgeCard,
    openSetupWizard: (tab = null) => setupWizard.open(tab),
    syncProvidersNow,
  };
}
