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
    label: "Ciclo Automático",
    defaultUrl: "",
    defaultModel: "8s failover",
    needsKey: false,
  },
  ollama: {
    mode: "local",
    label: "Ollama",
    defaultUrl: "http://127.0.0.1:11434",
    defaultModel: "",
    placeholderModel: "Ex: qwen2.5vl:7b ou gemma3:12b",
    showKey: false,
    needsKey: false,
  },
  lmstudio: {
    mode: "local",
    label: "LM Studio",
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
    label: "Gemini Lite (Grátis)",
    defaultUrl: "",
    defaultModel: "gemini-2.5-flash-lite",
    placeholderModel: "Ex: gemini-2.5-flash-lite ou gemini-3.5-flash-lite",
    keyPlaceholder: "AIza... (ou deixe vazio para usar a chave do Gemini API)",
    keyHint: 'Usa sua chave grátis do <a href="https://aistudio.google.com/apikey" target="_blank" rel="noopener">Google AI Studio</a>. Se já salvou em Gemini API, pode deixar em branco.',
    showUrl: false,
    needsKey: true,
  },
  gemini_api: {
    mode: "api",
    label: "Gemini API",
    defaultUrl: "",
    defaultModel: "gemini-2.5-flash",
    placeholderModel: "Ex: gemini-2.5-flash",
    keyPlaceholder: "AIza...",
    keyHint: 'Obtenha sua chave em <a href="https://aistudio.google.com/apikey" target="_blank" rel="noopener">Google AI Studio</a>.',
    showUrl: false,
    needsKey: true,
  },
  groq_api: {
    mode: "api",
    label: "Groq API (Grátis)",
    defaultUrl: "https://api.groq.com/openai/v1",
    defaultModel: "meta-llama/llama-4-scout-17b-16e-instruct",
    placeholderModel: "Ex: meta-llama/llama-4-scout-17b-16e-instruct",
    keyPlaceholder: "gsk_...",
    keyHint: 'Chave gratuita e muito rápida em <a href="https://console.groq.com/keys" target="_blank" rel="noopener">Groq Console</a>.',
    showUrl: true,
    needsKey: true,
  },
  openrouter_api: {
    mode: "api",
    label: "OpenRouter (:free)",
    defaultUrl: "https://openrouter.ai/api/v1",
    defaultModel: "google/gemma-3-27b-it:free",
    placeholderModel: "Ex: google/gemma-3-27b-it:free",
    keyPlaceholder: "sk-or-...",
    keyHint: 'Modelos gratuitos (:free) em <a href="https://openrouter.ai/keys" target="_blank" rel="noopener">OpenRouter</a>.',
    showUrl: true,
    needsKey: true,
  },
  openai_api: {
    mode: "api",
    label: "OpenAI API",
    defaultUrl: "https://api.openai.com/v1",
    defaultModel: "gpt-4o-mini",
    placeholderModel: "Ex: gpt-4o-mini ou gpt-4.1",
    keyPlaceholder: "sk-...",
    keyHint: 'Obtenha sua chave em <a href="https://platform.openai.com/api-keys" target="_blank" rel="noopener">OpenAI Platform</a>.',
    showUrl: true,
    needsKey: true,
  },
  anthropic_api: {
    mode: "api",
    label: "Claude API",
    defaultUrl: "https://api.anthropic.com",
    defaultModel: "claude-sonnet-4-20250514",
    placeholderModel: "Ex: claude-sonnet-4-20250514",
    keyPlaceholder: "sk-ant-...",
    keyHint: 'Obtenha sua chave em <a href="https://console.anthropic.com/settings/keys" target="_blank" rel="noopener">Anthropic Console</a>.',
    showUrl: false,
    needsKey: true,
  },
  gemini_web: {
    mode: "web",
    label: "Gemini Web",
    webUrl: "https://gemini.google.com/app",
    defaultModel: "",
    needsKey: false,
  },
  chatgpt_web: {
    mode: "web",
    label: "ChatGPT Web",
    webUrl: "https://chatgpt.com/",
    defaultModel: "",
    needsKey: false,
  },
  claude_web: {
    mode: "web",
    label: "Claude Web",
    webUrl: "https://claude.ai/new",
    defaultModel: "",
    needsKey: false,
  },
};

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
    .replace(/(key=)[^&\s"']+/gi, "$1[CHAVE_OCULTA]")
    .replace(/AIza[0-9A-Za-z_-]{20,}/g, "[CHAVE_OCULTA]")
    .replace(/AQ\.[0-9A-Za-z._-]{20,}/g, "[CHAVE_OCULTA]")
    .replace(/gsk_[0-9A-Za-z_-]{16,}/g, "[CHAVE_OCULTA]")
    .replace(/sk-(?:ant-|proj-|or-)?[0-9A-Za-z_-]{16,}/g, "[CHAVE_OCULTA]")
    .replace(/(Bearer\s+)[A-Za-z0-9._-]{16,}/gi, "$1[CHAVE_OCULTA]");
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
  let ollamaProbeTimer = 0;

  const setupWizard = createSetupWizard({
    onApplied: async () => {
      await loadConfig();
    },
    onOpenAdvanced: () => {
      void openSettings("api");
    },
  });

  // Injeta os novos provedores gratuitos no <select id="cfg-api-type"> sem precisar mexer no index.html
  function ensureExtraApiSelectOptions() {
    if (!els.cfgApiType) return;
    const extras = [
      { id: "gemini_lite", label: "Gemini Lite (Grátis — rápido / 3.5 Lite)", beforeFirst: true },
      { id: "groq_api", label: "Groq API (Grátis — Llama 4 Scout)" },
      { id: "openrouter_api", label: "OpenRouter (:free — modelos grátis)" },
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
        activeProvider = providers.gemini_api.api_key ? "gemini_api" : "ollama";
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
      ai_cycle: rawCfg.ai_cycle || { enabled: activeProvider === "auto_cycle", timeout_sec: 8, strategy: "priority" },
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
        renderQuickSwitcherMenu();
      }
    } catch (_) {}
  }

  function updateProviderBadge() {
    const { id, meta, cfg } = getActiveProviderInfo();
    els.btnProviderBadge.classList.remove("is-api", "is-web");
    if (meta.mode === "api" || id === "auto_cycle") els.btnProviderBadge.classList.add("is-api");
    if (meta.mode === "web") els.btnProviderBadge.classList.add("is-web");

    let suffix = "";
    if (id === "auto_cycle") {
      const sec = state.config.ai_cycle?.timeout_sec || 8;
      suffix = `${sec}s auto`;
    } else if (meta.mode === "web") {
      suffix = "sem API";
    } else {
      suffix = (cfg.model || "").trim() || "auto";
    }
    els.providerBadgeText.textContent = `${meta.label} · ${suffix} ▾`;

    const isWeb = meta.mode === "web";
    els.webModeBanner.classList.toggle("visible", isWeb);
    if (isWeb) {
      els.webModeBannerText.textContent = `Modo ${meta.label} (Sem API) ativo — recorte o PDF para copiar imagem/prompt e colar a resposta.`;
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
    quickMenuEl.style.maxHeight = "72vh";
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
    const p = state.config.providers || {};
    const ollamaModel = (p.ollama?.model || "").trim() || "auto";
    const geminiLiteModel = sanitizeModelForProvider("gemini_lite", p.gemini_lite?.model);
    const geminiModel = sanitizeModelForProvider("gemini_api", p.gemini_api?.model);
    const hasGeminiKey = hasKeyForProvider("gemini_api");
    const hasGroqKey = hasKeyForProvider("groq_api");
    const hasOpenRouterKey = hasKeyForProvider("openrouter_api");

    const poolItems = state.poolStatus?.providers || [];
    const readyCount = poolItems.filter(x => x.state === "ready").length;
    const cooldownCount = poolItems.filter(x => x.state === "cooldown").length;
    const cycleSub = poolItems.length
      ? `${readyCount} pronta(s)${cooldownCount ? ` · ${cooldownCount} em pausa` : ""} · troca em 8s`
      : "Troca automática em 8s entre IAs conectadas";

    quickMenuEl.innerHTML = `
      <div class="prov-quick-group">Rodízio inteligente</div>
      <button type="button" class="prov-quick-item ${activeId === "auto_cycle" ? "active" : ""}" data-quick-prov="auto_cycle">
        <span>⚡ Ciclo Automático (8s)<span class="prov-quick-sub">${escapeHtml(cycleSub)}</span></span>
        <span>${activeId === "auto_cycle" ? "Ativo" : "Ligar"}</span>
      </button>
      ${cooldownCount > 0 ? `
      <button type="button" class="prov-quick-item" data-quick-prov="__reset_pool__">
        <span>↻ Reativar IAs em pausa (${cooldownCount})</span>
      </button>` : ""}

      <div class="prov-quick-group">APIs e Modelos Rápidos</div>
      <button type="button" class="prov-quick-item ${activeId === "gemini_lite" ? "active" : ""}" data-quick-prov="gemini_lite">
        <span>✦ Gemini Lite (Grátis)<span class="prov-quick-sub">${escapeHtml(geminiLiteModel)} · ${hasKeyForProvider("gemini_lite") ? "pronto" : "sem chave"}</span></span>
        <span>${activeId === "gemini_lite" ? "Ativo" : "Usar"}</span>
      </button>
      <button type="button" class="prov-quick-item ${activeId === "gemini_api" ? "active" : ""}" data-quick-prov="gemini_api">
        <span>🔵 Gemini API<span class="prov-quick-sub">${escapeHtml(geminiModel)} · ${hasGeminiKey ? "chave salva" : "sem chave"}</span></span>
        <span>${activeId === "gemini_api" ? "Ativo" : "Usar"}</span>
      </button>
      <button type="button" class="prov-quick-item ${activeId === "groq_api" ? "active" : ""}" data-quick-prov="groq_api">
        <span>⚡ Groq API (Grátis)<span class="prov-quick-sub">${hasGroqKey ? "chave salva" : "configurar chave grátis"}</span></span>
        <span>${activeId === "groq_api" ? "Ativo" : "Usar"}</span>
      </button>
      <button type="button" class="prov-quick-item ${activeId === "openrouter_api" ? "active" : ""}" data-quick-prov="openrouter_api">
        <span>🌐 OpenRouter (:free)<span class="prov-quick-sub">${hasOpenRouterKey ? "chave salva" : "configurar chave grátis"}</span></span>
        <span>${activeId === "openrouter_api" ? "Ativo" : "Usar"}</span>
      </button>

      <div class="prov-quick-group">Local (Sem internet)</div>
      <button type="button" class="prov-quick-item ${activeId === "ollama" ? "active" : ""}" data-quick-prov="ollama">
        <span>🟢 Ollama Local<span class="prov-quick-sub">Modelo: ${escapeHtml(ollamaModel)}</span></span>
        <span>${activeId === "ollama" ? "Ativo" : "Ligar"}</span>
      </button>

      <div class="prov-quick-group">Contas Web Grátis (Sem chave)</div>
      <button type="button" class="prov-quick-item ${activeId === "gemini_web" ? "active" : ""}" data-quick-prov="gemini_web">
        <span>🟣 Gemini Web<span class="prov-quick-sub">Ponte copiar/colar grátis</span></span>
        <span>${activeId === "gemini_web" ? "Ativo" : "Usar"}</span>
      </button>
      <button type="button" class="prov-quick-item ${activeId === "chatgpt_web" ? "active" : ""}" data-quick-prov="chatgpt_web">
        <span>🟣 ChatGPT Web<span class="prov-quick-sub">Ponte copiar/colar grátis</span></span>
        <span>${activeId === "chatgpt_web" ? "Ativo" : "Usar"}</span>
      </button>
      <button type="button" class="prov-quick-item ${activeId === "claude_web" ? "active" : ""}" data-quick-prov="claude_web">
        <span>🟣 Claude Web<span class="prov-quick-sub">Ponte copiar/colar grátis</span></span>
        <span>${activeId === "claude_web" ? "Ativo" : "Usar"}</span>
      </button>

      <div class="prov-quick-group">Ajustes</div>
      <button type="button" class="prov-quick-item" data-quick-prov="__wizard__">
        <span>✨ Assistente de Configuração Automática...</span>
      </button>
      <button type="button" class="prov-quick-item" data-quick-prov="__settings__">
        <span>⚙ Conectar chaves e configurar...</span>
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
        if (target === "__reset_pool__") {
          try {
            const res = await fetch("/api/ai/pool_reset", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({}),
            });
            const data = await res.json();
            if (data.pool_status) state.poolStatus = data.pool_status;
            showToast("Todas as IAs do ciclo foram reativadas.", "success", 2800);
            renderQuickSwitcherMenu();
          } catch (_) {}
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
      await openSettings("api");
      els.cfgApiType.value = targetProvider;
      renderApiProviderFields(targetProvider);
      els.radioModeApi.checked = true;
      setStatus(`Cole sua chave de API para ${meta.label} e clique em Salvar.`);
      return;
    }

    try {
      await persistProviderConfig(targetProvider, state.config.providers);
      const { cfg } = getActiveProviderInfo();
      const desc = targetProvider === "auto_cycle"
        ? "troca automática em 8s"
        : (meta.mode === "web" ? "Ponte Conta Web" : (cfg.model || "auto"));
      setStatus(`Motor alterado para ${meta.label} (${desc}).`);
    } catch (err) {
      showToast("Erro ao trocar de motor: " + redactSecrets(err.message), "error", 4800);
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
    const id = PROVIDER_META[providerId]?.mode === "api" ? providerId : "gemini_api";
    const meta = PROVIDER_META[id];
    const data = state.draftProviders[id] || { api_key: "", base_url: meta.defaultUrl, model: meta.defaultModel };

    state.editingApiProvider = id;
    els.cfgApiType.value = id;
    els.cfgApiKey.value = data.api_key || "";
    els.cfgApiKey.type = "password";
    els.cfgApiKey.placeholder = meta.keyPlaceholder || "Cole sua chave...";
    els.btnToggleKey.textContent = "Mostrar";
    els.cfgApiKeyHint.innerHTML = meta.keyHint || "";
    els.grpApiUrl.style.display = meta.showUrl ? "block" : "none";
    els.cfgApiUrl.value = data.base_url || meta.defaultUrl || "";
    els.cfgApiModel.value = sanitizeModelForProvider(id, data.model || meta.defaultModel);
    els.cfgApiModel.placeholder = meta.placeholderModel || "Nome do modelo";
    els.apiModelSuggestions.innerHTML = "";
    setTestBox(els.cfgTestApi, "", "");
  }

  // Checkbox discreto no modal de Configurações para manter o Ciclo Automático ativo ao salvar chaves
  let keepCycleCheckbox = null;
  function ensureCycleModalControl() {
    if (keepCycleCheckbox || !els.modal) return;
    const actionsEl = els.modal.querySelector(".modal-actions");
    if (!actionsEl || !actionsEl.parentElement) return;
    const box = document.createElement("label");
    box.className = "cfg-active-radio";
    box.style.marginTop = "12px";
    box.innerHTML = `
      <input type="checkbox" id="cfg-keep-auto-cycle" />
      <span>⚡ Manter <strong>Ciclo Automático (8s)</strong> ativo — alterna entre todas as IAs configuradas acima e cai para Conta Web se todas estiverem ocupadas</span>
    `;
    actionsEl.parentElement.insertBefore(box, actionsEl);
    keepCycleCheckbox = box.querySelector("#cfg-keep-auto-cycle");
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
      }
      const { meta } = getActiveProviderInfo();
      if (meta.needsKey && !isProviderConfigured()) {
        setStatus(`Configure sua chave em '${meta.label}' ou clique no selo do topo para alternar de motor.`);
      }
    } catch (err) {
      updateProviderBadge();
      console.error("Não foi possível carregar as configurações dos provedores:", err);
      setStatus("Não foi possível carregar as configurações dos provedores; usando a configuração local atual.");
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
  els.btnExitWebMode.addEventListener("click", () => openSettings("api"));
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
      showToast(`Cole sua chave de API para ${PROVIDER_META[provider]?.label || provider} antes de buscar os modelos.`, "warn", 4200);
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
        hintEl.textContent = "Nenhum modelo retornado. Digite o nome do modelo manualmente.";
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
      ? `Conexão OK! ${data.models.length} modelos acessíveis.`
      : "Conexão estabelecida!");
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
      setTestBox(box, "err", "Cole sua API Key antes de testar a conexão.");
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

  function setWelcomeStatus(element, message, kind = "") {
    element.textContent = redactSecrets(message);
    element.classList.toggle("is-error", kind === "error");
    element.classList.toggle("is-success", kind === "success");
  }

  function closeWelcomeWizard() {
    els.welcomeModal.hidden = true;
    if (ollamaProbeTimer) {
      clearInterval(ollamaProbeTimer);
      ollamaProbeTimer = 0;
    }
  }

  function openWelcomeWizard() {
    welcomeShown = true;
    els.welcomeModal.hidden = false;
    setWelcomeStatus(els.welcomeLocalStatus, "Verificando Ollama...");
    void checkWelcomeOllama();
    if (ollamaProbeTimer) clearInterval(ollamaProbeTimer);
    ollamaProbeTimer = window.setInterval(() => {
      if (!els.welcomeModal.hidden && !state.welcomeOllamaReachable && !state.welcomeOllamaChecking) {
        void checkWelcomeOllama();
      }
    }, 5000);
  }

  async function checkWelcomeOllama() {
    if (state.welcomeOllamaChecking) return;
    state.welcomeOllamaChecking = true;
    els.btnWelcomeLocalRetry.disabled = true;
    setWelcomeStatus(els.welcomeLocalStatus, "Verificando se o Ollama está disponível...");
    try {
      const provider = "ollama";
      const baseUrl = PROVIDER_META.ollama.defaultUrl;
      const res = await fetch("/api/models", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ provider, base_url: baseUrl }),
      });
      const data = await res.json();
      if (!res.ok || data.error) {
        throw new Error(data.error || `Erro HTTP ${res.status}`);
      }
      const models = Array.isArray(data.models) ? data.models : [];
      const visionModel = (data.details || []).find(item => item.vision)?.id || "";
      const hasRecommendedModel = models.includes("qwen2.5vl:7b");
      state.welcomeOllamaReachable = true;
      state.welcomeOllamaModels = models;
      els.welcomeOllamaDownload.hidden = true;
      els.btnWelcomeInstallModel.hidden = hasRecommendedModel;
      els.btnWelcomeUseLocal.hidden = models.length === 0;

      if (hasRecommendedModel) {
        setWelcomeStatus(els.welcomeLocalStatus, "Ollama encontrado e o cérebro recomendado já está instalado.", "success");
      } else if (models.length > 0) {
        const note = visionModel
          ? `Modelo com visão encontrado: ${visionModel}.`
          : "Ollama encontrado, mas ainda não há modelo com visão instalado.";
        setWelcomeStatus(els.welcomeLocalStatus, `${note} Você pode usar um modelo instalado ou instalar o recomendado.`, "success");
      } else {
        setWelcomeStatus(els.welcomeLocalStatus, "Ollama encontrado. Instale o cérebro de estudos recomendado para começar.", "success");
      }
    } catch (err) {
      state.welcomeOllamaReachable = false;
      state.welcomeOllamaModels = [];
      els.welcomeOllamaDownload.hidden = false;
      els.btnWelcomeInstallModel.hidden = true;
      els.btnWelcomeUseLocal.hidden = true;
      setWelcomeStatus(
        els.welcomeLocalStatus,
        "Ollama ainda não foi encontrado. Baixe-o e instale; o aplicativo verificará novamente automaticamente.",
        "error",
      );
      console.info("Ollama ainda indisponível durante a configuração inicial:", redactSecrets(err.message));
    } finally {
      state.welcomeOllamaChecking = false;
      els.btnWelcomeLocalRetry.disabled = false;
    }
  }

  async function saveWelcomeProvider(provider, providers) {
    await persistProviderConfig(provider, providers);
    closeWelcomeWizard();
    const { meta, cfg } = getActiveProviderInfo();
    setStatus(`Configuração inicial concluída: ${meta.label} (${meta.mode === "web" ? "sem chave" : (cfg.model || "auto")}).`);
    showToast("Tudo pronto. Bons estudos!", "success", 3200);
  }

  async function useWelcomeLocalProvider() {
    const models = state.welcomeOllamaModels || [];
    const selectedModel = models.includes("qwen2.5vl:7b")
      ? "qwen2.5vl:7b"
      : ((models.find(model => /vl|vision|gemma3|llava|minicpm|pixtral/i.test(model))) || models[0] || "");
    const providers = {
      ...state.config.providers,
      ollama: {
        ...(state.config.providers.ollama || {}),
        model: selectedModel,
      },
    };
    await saveWelcomeProvider("ollama", providers);
  }

  async function installWelcomeModel() {
    const button = els.btnWelcomeInstallModel;
    button.disabled = true;
    els.welcomePullProgress.hidden = false;
    els.welcomePullProgress.value = 0;
    setWelcomeStatus(els.welcomeLocalStatus, "Iniciando a instalação automática do modelo...");
    try {
      const startRes = await fetch("/api/ollama/pull", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({}),
      });
      const startData = await startRes.json();
      if (!startRes.ok || !startData.job_id) {
        throw new Error(startData.error || `Erro HTTP ${startRes.status}`);
      }

      while (true) {
        await new Promise(resolve => window.setTimeout(resolve, 1000));
        const statusRes = await fetch(`/api/ollama/pull_status?job_id=${encodeURIComponent(startData.job_id)}`, {
          cache: "no-store",
        });
        const job = await statusRes.json();
        if (!statusRes.ok || job.error) throw new Error(job.error || `Erro HTTP ${statusRes.status}`);
        els.welcomePullProgress.value = Number(job.progress) || 0;
        setWelcomeStatus(
          els.welcomeLocalStatus,
          job.progress ? `${job.message} (${job.progress}%)` : job.message || "Instalando...",
          job.status === "complete" ? "success" : "",
        );
        if (job.status === "error") throw new Error(job.message || "A instalação do modelo falhou.");
        if (job.status === "complete") {
          if (!state.welcomeOllamaModels.includes("qwen2.5vl:7b")) {
            state.welcomeOllamaModels.push("qwen2.5vl:7b");
          }
          state.welcomeOllamaReachable = true;
          button.hidden = true;
          els.btnWelcomeUseLocal.hidden = false;
          return;
        }
      }
    } catch (err) {
      setWelcomeStatus(els.welcomeLocalStatus, redactSecrets(err.message), "error");
      showToast("Não foi possível instalar o modelo: " + redactSecrets(err.message), "error", 5000);
    } finally {
      button.disabled = false;
    }
  }

  els.btnWelcomeWeb.addEventListener("click", async () => {
    els.btnWelcomeWeb.disabled = true;
    try {
      await saveWelcomeProvider(els.welcomeWebService.value, state.config.providers);
    } catch (err) {
      setWelcomeStatus(els.welcomeWebStatus, redactSecrets(err.message), "error");
      showToast("Não foi possível salvar a configuração: " + redactSecrets(err.message), "error", 4800);
    } finally {
      els.btnWelcomeWeb.disabled = false;
    }
  });

  els.btnWelcomeApi.addEventListener("click", async () => {
    const apiKey = els.welcomeApiKey.value.trim();
    if (!apiKey) {
      setWelcomeStatus(els.welcomeApiStatus, "Cole sua chave do Google AI Studio antes de continuar.", "error");
      return;
    }
    els.btnWelcomeApi.disabled = true;
    setWelcomeStatus(els.welcomeApiStatus, "Testando sua chave...");
    try {
      const model = PROVIDER_META.gemini_api.defaultModel || "gemini-2.5-flash";
      const message = await requestProviderConnectionTest("gemini_api", apiKey, "", model);
      const providers = {
        ...state.config.providers,
        gemini_api: {
          ...(state.config.providers.gemini_api || {}),
          api_key: apiKey,
          model,
        },
        gemini_lite: {
          ...(state.config.providers.gemini_lite || {}),
          api_key: apiKey,
          model: PROVIDER_META.gemini_lite.defaultModel,
        },
      };
      await saveWelcomeProvider("auto_cycle", providers);
      setWelcomeStatus(els.welcomeApiStatus, message, "success");
    } catch (err) {
      setWelcomeStatus(els.welcomeApiStatus, redactSecrets(err.message), "error");
    } finally {
      els.btnWelcomeApi.disabled = false;
    }
  });

  els.btnWelcomeLocalRetry.addEventListener("click", () => { void checkWelcomeOllama(); });
  els.btnWelcomeInstallModel.addEventListener("click", () => { void installWelcomeModel(); });
  els.btnWelcomeUseLocal.addEventListener("click", async () => {
    els.btnWelcomeUseLocal.disabled = true;
    try {
      await useWelcomeLocalProvider();
    } catch (err) {
      setWelcomeStatus(els.welcomeLocalStatus, redactSecrets(err.message), "error");
      showToast("Não foi possível salvar a configuração local: " + redactSecrets(err.message), "error", 4800);
    } finally {
      els.btnWelcomeUseLocal.disabled = false;
    }
  });
  els.btnWelcomeAdvanced.addEventListener("click", async () => {
    closeWelcomeWizard();
    await openSettings();
  });
  els.btnWelcomeLater.addEventListener("click", closeWelcomeWizard);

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
      const { meta, cfg } = getActiveProviderInfo();
      const desc = activeProvider === "auto_cycle"
        ? "Troca automática em 8s"
        : (meta.mode === "web" ? "Sem API" : (cfg.model || "auto"));
      setStatus(`Configurações salvas! Motor ativo: ${meta.label} (${desc}).`);
    } catch (err) {
      showToast("Erro ao salvar configurações: " + redactSecrets(err.message), "error", 4800);
    }
  });

  /* =========================================================
     PONTE CONTA WEB (SEM CHAVE DE API)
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
    const serviceLabel = bridgeData.service_label || bridgeData.service_name || meta.label || "Conta Web";
    const rawUrl = bridgeData.service_url || meta.webUrl || "https://gemini.google.com/app";
    const serviceUrl = /^https:\/\//i.test(rawUrl) ? rawUrl : "https://gemini.google.com/app";
    const english = state.lang === "en";
    const promptText = bridgeData.prompt || buildFallbackWebPrompt(action, extra, state.lang);
    const actionLabels = english
      ? { explain: "1. Explanation", formalize: "2. Formalization & Limits", lean: "3. Lean 4 Proof", followup: "Question" }
      : { explain: "1. Explicação", formalize: "2. Formalização & Limites", lean: "3. Prova em Lean 4", followup: "Pergunta" };
    const cardText = english
      ? {
          page: "Page",
          hint: "No API key: copy the crop image and prompt, paste them into your browser account, then import the response below.",
          copyImage: "1. Copy Image (PNG)",
          copyPrompt: "2. Copy Prompt",
          open: "3. Open",
          promptDetails: "View / edit generated prompt",
          pasteLabel: "4. Paste the response from your account here:",
          pastePlaceholder: "Paste the Markdown/LaTeX response and click Import...",
          waiting: "Waiting for response...",
          import: "Import into notebook",
          copiedImage: "PNG image copied! Paste it (Ctrl+V) into the chat.",
          downloadedImage: "Image downloaded (PNG) — drag it into the chat.",
          copiedPrompt: "Prompt copied!",
          pasteFirst: "Paste a response before importing.",
          rendering: "Rendering in notebook...",
          imported: "Lean 4 code imported.",
          localFallback: "The server could not process the response; using local conversion.",
          ready: `Bridge ${serviceLabel} ready: copy the image and prompt.`,
        }
      : {
          page: "Página",
          hint: "Sem chave de API: copie a imagem do recorte e o prompt, cole na sua conta no navegador e importe a resposta abaixo.",
          copyImage: "1. Copiar Imagem (PNG)",
          copyPrompt: "2. Copiar Prompt",
          open: "3. Abrir",
          promptDetails: "Ver / editar prompt gerado",
          pasteLabel: "4. Cole aqui a resposta copiada da sua conta:",
          pastePlaceholder: "Cole a resposta em Markdown/LaTeX e clique em Importar...",
          waiting: "Aguardando resposta...",
          import: "Importar para o caderno",
          copiedImage: "Imagem PNG copiada! Cole (Ctrl+V) no chat.",
          downloadedImage: "Imagem baixada (PNG) — arraste para o chat.",
          copiedPrompt: "Prompt copiado!",
          pasteFirst: "Cole a resposta antes de importar.",
          rendering: "Renderizando no caderno...",
          imported: "Código Lean 4 importado.",
          localFallback: "O servidor não conseguiu processar a resposta; usando conversão local.",
          ready: `Ponte ${serviceLabel} pronta: copie a imagem e o prompt.`,
        };

    const cardHtml = `
      <div class="web-bridge-card">
        <div class="wb-head">
          <span class="wb-badge">${escapeHtml(serviceLabel)}</span>
          <span class="wb-action-label">${escapeHtml(actionLabels[action] || (english ? "Step" : "Etapa"))} &bull; ${cardText.page} ${state.lastCropPage}</span>
        </div>
        <p class="wb-hint">${cardText.hint}</p>
        <div class="wb-actions">
          <button type="button" class="wb-btn wb-copy-img">${cardText.copyImage}</button>
          <button type="button" class="wb-btn wb-copy-prompt">${cardText.copyPrompt}</button>
          <a class="wb-btn wb-btn-open" href="${escapeHtml(serviceUrl)}" target="_blank" rel="noopener">${cardText.open} ${escapeHtml(serviceLabel)} ↗</a>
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
            page: state.lastCropPage,
            question: extra.question || "",
          }),
        });
        const parsed = await res.json();
        if (!res.ok || parsed.error) {
          throw new Error(redactSecrets(parsed.error || `Erro HTTP ${res.status}`));
        }
        data = parsed;
      } catch (err) {
        console.warn("Falha ao importar a resposta pelo servidor; usando conversão local:", err);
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
        throw new Error("O callback de importação da Ponte Conta Web não foi configurado.");
      }
      onImportedResponse(action, data, extra, wrapper);
    });

    setStatus(cardText.ready);
    return wrapper;
  }

  async function triggerWebBridge(action, extra = {}) {
    const { id: activeId, meta } = getActiveProviderInfo();
    let bridgeData = {
      service_label: meta.label,
      service_url: meta.webUrl,
      prompt: buildFallbackWebPrompt(action, extra, getLang()),
    };
    let fallbackUsed = false;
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
      console.warn("Falha ao gerar o prompt da Ponte Conta Web no servidor; usando o prompt local:", err);
    }
    const card = renderWebBridgeCard(action, bridgeData, extra);
    if (fallbackUsed) {
      setStatus("Ponte pronta com prompt local; o servidor não conseguiu gerar o prompt.");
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
  };
}
