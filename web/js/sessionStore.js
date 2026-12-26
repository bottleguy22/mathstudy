const DB_NAME = "VellumDB";
const LEGACY_DB_NAME = "MathStudyStudioDB";
const DB_VERSION = 3;
const STORE_NAME = "sessions";
const PDF_STORE_NAME = "pdfFiles";
const META_STORE_NAME = "meta";
const MIGRATION_KEY = "legacy-mathstudy-db-v1";
const LAST_KEY_LS = "vellum_last_session_key_v1";
const LEGACY_LAST_KEY_LS = "mathstudy_last_session_key_v1";

function openDatabase(name, version) {
  return new Promise((resolve, reject) => {
    const req = version === undefined ? indexedDB.open(name) : indexedDB.open(name, version);
    req.onupgradeneeded = () => {
      if (name !== DB_NAME) return;
      const db = req.result;
      if (!db.objectStoreNames.contains(STORE_NAME)) {
        db.createObjectStore(STORE_NAME, { keyPath: "key" });
      }
      if (!db.objectStoreNames.contains(PDF_STORE_NAME)) {
        db.createObjectStore(PDF_STORE_NAME, { keyPath: "key" });
      }
      if (!db.objectStoreNames.contains(META_STORE_NAME)) {
        db.createObjectStore(META_STORE_NAME, { keyPath: "key" });
      }
    };
    req.onsuccess = () => {
      resolve(req.result);
    };
    req.onerror = () => reject(req.error);
    req.onblocked = () => reject(new Error(`A abertura do banco ${name} foi bloqueada por outra janela.`));
  });
}

function readStores(db, storeNames) {
  if (!storeNames.length) return Promise.resolve({});
  return new Promise((resolve, reject) => {
    const tx = db.transaction(storeNames, "readonly");
    const records = {};
    for (const name of storeNames) {
      const req = tx.objectStore(name).getAll();
      req.onsuccess = () => {
        records[name] = req.result || [];
      };
    }
    tx.oncomplete = () => resolve(records);
    tx.onerror = () => reject(tx.error);
    tx.onabort = () => reject(tx.error || new Error("A leitura do banco legado foi cancelada."));
  });
}

async function readLegacyRecords() {
  if (typeof indexedDB.databases !== "function") return null;
  const databases = await indexedDB.databases();
  if (!databases.some(database => database.name === LEGACY_DB_NAME)) return null;

  const legacyDb = await openDatabase(LEGACY_DB_NAME);
  const storeNames = [STORE_NAME, PDF_STORE_NAME]
    .filter(name => legacyDb.objectStoreNames.contains(name));
  try {
    return await readStores(legacyDb, storeNames);
  } finally {
    legacyDb.close();
  }
}

async function migrateLegacyRecords(db) {
  const marker = await new Promise((resolve, reject) => {
    const tx = db.transaction(META_STORE_NAME, "readonly");
    const req = tx.objectStore(META_STORE_NAME).get(MIGRATION_KEY);
    req.onsuccess = () => resolve(req.result || null);
    tx.onerror = () => reject(tx.error);
    tx.onabort = () => reject(tx.error || new Error("A leitura do marcador de migração foi cancelada."));
  });
  if (marker) return;

  const legacyRecords = await readLegacyRecords();
  const sessionRecords = legacyRecords?.[STORE_NAME] || [];
  const pdfRecords = legacyRecords?.[PDF_STORE_NAME] || [];
  await new Promise((resolve, reject) => {
    const tx = db.transaction([STORE_NAME, PDF_STORE_NAME, META_STORE_NAME], "readwrite");
    const metaStore = tx.objectStore(META_STORE_NAME);
    const markerRequest = metaStore.get(MIGRATION_KEY);
    markerRequest.onsuccess = () => {
      if (markerRequest.result) return;
      const copyMissing = (storeName, records) => {
        const store = tx.objectStore(storeName);
        for (const record of records) {
          const existing = store.get(record.key);
          existing.onsuccess = () => {
            if (existing.result === undefined) store.put(record);
          };
        }
      };
      copyMissing(STORE_NAME, sessionRecords);
      copyMissing(PDF_STORE_NAME, pdfRecords);
      metaStore.put({ key: MIGRATION_KEY, completedAt: Date.now() });
    };
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
    tx.onabort = () => reject(tx.error || new Error("A migração do banco legado foi cancelada."));
  });
}

function openDb() {
  if (!window.indexedDB) {
    return Promise.reject(new Error("IndexedDB indisponivel neste navegador."));
  }
  return openDatabase(DB_NAME, DB_VERSION).then(async db => {
    db.onversionchange = () => db.close();
    try {
      await migrateLegacyRecords(db);
      return db;
    } catch (error) {
      db.close();
      throw error;
    }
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
    const current = localStorage.getItem(LAST_KEY_LS);
    if (current) return current;
    const legacy = localStorage.getItem(LEGACY_LAST_KEY_LS);
    if (legacy) {
      try { localStorage.setItem(LAST_KEY_LS, legacy); } catch (_) {}
      return legacy;
    }
    return makeSessionKey("Estudo");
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
