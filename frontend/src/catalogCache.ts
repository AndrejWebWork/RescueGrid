const DB_NAME = "rescue-grid";
const STORE = "catalog";
const KEY = "latest";

export type CatalogRecord = {
  savedAt: string;
  scenarios: unknown[];
  scenario: unknown;
  geojson: unknown;
  limitations: string[];
  hospitals: unknown[];
  water: unknown[];
  run: unknown | null;
};

function openDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(DB_NAME, 1);
    request.onupgradeneeded = () => {
      const db = request.result;
      if (!db.objectStoreNames.contains(STORE)) db.createObjectStore(STORE);
    };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

export async function readCatalog(): Promise<CatalogRecord | null> {
  try {
    const db = await openDb();
    const record = await new Promise<CatalogRecord | null>((resolve, reject) => {
      const tx = db.transaction(STORE, "readonly");
      const request = tx.objectStore(STORE).get(KEY);
      request.onsuccess = () => resolve((request.result as CatalogRecord | undefined) ?? null);
      request.onerror = () => reject(request.error);
    });
    db.close();
    return record;
  } catch {
    return null;
  }
}

export function catalogIsUsable(record: CatalogRecord | null): record is CatalogRecord {
  return Boolean(record && Array.isArray(record.scenarios) && record.scenarios.length && record.scenario && record.geojson);
}

export async function patchCatalog(partial: Partial<CatalogRecord>): Promise<void> {
  try {
    const current = (await readCatalog()) ?? {
      savedAt: "",
      scenarios: [],
      scenario: null,
      geojson: null,
      limitations: [],
      hospitals: [],
      water: [],
      run: null,
    };
    const next: CatalogRecord = { ...current, ...partial, savedAt: new Date().toISOString() };
    const db = await openDb();
    await new Promise<void>((resolve, reject) => {
      const tx = db.transaction(STORE, "readwrite");
      tx.objectStore(STORE).put(next, KEY);
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error);
    });
    db.close();
  } catch {
    /* a full disk or private mode still leaves the live session usable */
  }
}
