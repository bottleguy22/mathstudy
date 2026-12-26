const DB_NAME = "MathStudyStudioDB";
const DB_VERSION = 2;
const STORE_NAME = "sessions";
const PDF_STORE_NAME = "pdfFiles";
const LAST_KEY_LS = "mathstudy_last_session_key_v1";

function openDb() {
  return new Promise((resolve, reject) => {
    if (!window.indexedDB) {
      reject(new Error("IndexedDB indisponivel neste navegador."));
      return;
    }
    const req = indexedDB.open(DB_NAME, DB_VERSION);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains(STORE_NAME)) {
        db.createObjectStore(STORE_NAME, { keyPath: "key" });
      }
      if (!db.objectStoreNames.contains(PDF_STORE_NAME)) {
        db.createObjectStore(PDF_STORE_NAME, { keyPath: "key" });
      }
    };
    req.onsuccess = () => {
      req.result.onversionchange = () => req.result.close();
      resolve(req.result);
    };
    req.onerror = () => reject(req.error);
  });
}

export function makeSessionKey(pdfName) {
  const clean = String(pdfName || "Estudo")
    .trim()
    .toLowerCase()
    .replace(/\s+/g, "_");
  return `book:${clean || "estudo"}`;
}

export function getLastSessionKey() {
  try {
    return localStorage.getItem(LAST_KEY_LS) || makeSessionKey("Estudo");
  } catch (_) {
    return makeSessionKey("Estudo");
  }
}

export async function saveSession(record) {
  const db = await openDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, "readwrite");
    tx.objectStore(STORE_NAME).put({
      ...record,
      updatedAt: Date.now(),
    });
    tx.oncomplete = () => {
      db.close();
      try {
        localStorage.setItem(LAST_KEY_LS, record.key);
      } catch (_) {}
      resolve();
    };
    tx.onerror = () => {
      const error = tx.error;
      db.close();
      reject(error);
    };
    tx.onabort = () => {
      const error = tx.error;
      db.close();
      reject(error || new Error("A gravação da sessão foi cancelada."));
    };
  });
}

export async function loadSession(key) {
  const db = await openDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, "readonly");
    const req = tx.objectStore(STORE_NAME).get(key);
    let result = null;
    req.onsuccess = () => {
      result = req.result || null;
    };
    tx.oncomplete = () => {
      db.close();
      resolve(result);
    };
    tx.onerror = () => {
      const error = tx.error;
      db.close();
      reject(error);
    };
    tx.onabort = () => {
      const error = tx.error;
      db.close();
      reject(error || new Error("A leitura da sessão foi cancelada."));
    };
  });
}

export async function deleteSession(key) {
  const db = await openDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, "readwrite");
    tx.objectStore(STORE_NAME).delete(key);
    tx.oncomplete = () => {
      db.close();
      resolve();
    };
    tx.onerror = () => {
      const error = tx.error;
      db.close();
      reject(error);
    };
    tx.onabort = () => {
      const error = tx.error;
      db.close();
      reject(error || new Error("A exclusão da sessão foi cancelada."));
    };
  });
}

export async function savePdfAsset(key, blob) {
  const db = await openDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(PDF_STORE_NAME, "readwrite");
    tx.objectStore(PDF_STORE_NAME).put({ key, blob });
    tx.oncomplete = () => {
      db.close();
      resolve();
    };
    tx.onerror = () => {
      const error = tx.error;
      db.close();
      reject(error);
    };
    tx.onabort = () => {
      const error = tx.error;
      db.close();
      reject(error || new Error("A gravação do PDF foi cancelada."));
    };
  });
}

export async function loadPdfAsset(key) {
  const db = await openDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(PDF_STORE_NAME, "readonly");
    const req = tx.objectStore(PDF_STORE_NAME).get(key);
    let blob = null;
    req.onsuccess = () => {
      blob = req.result?.blob || null;
    };
    tx.oncomplete = () => {
      db.close();
      resolve(blob);
    };
    tx.onerror = () => {
      const error = tx.error;
      db.close();
      reject(error);
    };
    tx.onabort = () => {
      const error = tx.error;
      db.close();
      reject(error || new Error("A leitura do PDF foi cancelada."));
    };
  });
}
