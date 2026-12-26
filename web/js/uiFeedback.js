let toastContainer = null;

function ensureToastContainer() {
  if (toastContainer && document.body.contains(toastContainer)) return toastContainer;
  toastContainer = document.createElement("div");
  toastContainer.className = "studio-toast-stack";
  toastContainer.setAttribute("aria-live", "polite");
  toastContainer.setAttribute("aria-atomic", "true");
  document.body.appendChild(toastContainer);
  return toastContainer;
}

export function showToast(message, type = "info", durationMs = 3400) {
  const stack = ensureToastContainer();
  const toast = document.createElement("div");
  toast.className = `studio-toast studio-toast-${type}`;

  const iconMap = { info: "✦", success: "✓", warn: "!", error: "✕" };
  const icon = document.createElement("span");
  icon.className = "studio-toast-icon";
  icon.textContent = iconMap[type] || iconMap.info;

  const text = document.createElement("span");
  text.className = "studio-toast-msg";
  text.textContent = String(message || "");

  toast.append(icon, text);
  stack.appendChild(toast);

  requestAnimationFrame(() => toast.classList.add("visible"));

  const remove = () => {
    toast.classList.remove("visible");
    setTimeout(() => toast.remove(), 220);
  };

  const timer = setTimeout(remove, durationMs);
  toast.addEventListener("click", () => {
    clearTimeout(timer);
    remove();
  });
}

export function showConfirm({
  title = "Confirmar ação",
  message = "",
  confirmLabel = "Confirmar",
  cancelLabel = "Cancelar",
  danger = false,
} = {}) {
  return new Promise(resolve => {
    const backdrop = document.createElement("div");
    backdrop.className = "studio-confirm-backdrop";
    backdrop.setAttribute("role", "dialog");
    backdrop.setAttribute("aria-modal", "true");

    const box = document.createElement("div");
    box.className = "studio-confirm-box";

    const h3 = document.createElement("h3");
    h3.textContent = title;

    const p = document.createElement("p");
    p.textContent = message;

    const actions = document.createElement("div");
    actions.className = "studio-confirm-actions";

    const btnCancel = document.createElement("button");
    btnCancel.type = "button";
    btnCancel.className = "btn-soft-paper";
    btnCancel.textContent = cancelLabel;

    const btnOk = document.createElement("button");
    btnOk.type = "button";
    btnOk.className = danger ? "btn-danger" : "btn-primary-lyon";
    btnOk.textContent = confirmLabel;

    actions.append(btnCancel, btnOk);
    box.append(h3, p, actions);
    backdrop.appendChild(box);
    document.body.appendChild(backdrop);

    let done = false;
    const close = result => {
      if (done) return;
      done = true;
      document.removeEventListener("keydown", onKey);
      backdrop.remove();
      resolve(result);
    };

    const onKey = e => {
      if (e.key === "Escape") {
        e.preventDefault();
        close(false);
      } else if (e.key === "Enter") {
        e.preventDefault();
        close(true);
      }
    };

    document.addEventListener("keydown", onKey);
    btnCancel.addEventListener("click", () => close(false));
    btnOk.addEventListener("click", () => close(true));
    backdrop.addEventListener("click", e => {
      if (e.target === backdrop) close(false);
    });

    btnOk.focus();
  });
}
