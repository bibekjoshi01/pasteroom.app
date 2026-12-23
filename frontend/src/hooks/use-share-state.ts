import { useEffect, useState, useSyncExternalStore } from "react";

import { api, ApiError, type Session } from "@/lib/api";
import { isValidCode, normalizeCode } from "@/lib/code";
import {
  CODE_MAX_LENGTH,
  CODE_MIN_LENGTH,
  DEFAULT_SETTINGS,
  EXPIRY_OPTIONS,
  MAX_EXPIRY_MS,
  MAX_FILE_BYTES,
  MAX_TEXT_LENGTH,
  PASSWORD_MAX,
  PASSWORD_MIN,
  ROOM_NAME_MAX,
} from "@/lib/config";
import { generateDeviceName } from "@/lib/device";
import { formatBytes } from "@/lib/format";
import type { CreateRoomInput, FieldError, Item, JoinResult, RoomInfo } from "@/lib/types";

/**
 * All app state and every server call. Components only render what this returns
 * and call its actions, so they never deal with the network directly.
 *
 * Sync model (for now): while a room is open we ask the server for its items every
 * few seconds. A later stage replaces this polling with a WebSocket push.
 */

const POLL_MS = 3_000;
const STORAGE_DEVICE = "pasteroom.device";
const STORAGE_ROOM_EXPIRY = "pasteroom.roomExpiry";
// sessionStorage: survives reloads, but each tab and each browser restart starts fresh.
const STORAGE_SESSION = "pasteroom.session";

function readStorage(store: Storage, key: string): string | null {
  try {
    return store.getItem(key);
  } catch {
    return null; // storage blocked (private mode, etc.)
  }
}

function writeStorage(store: Storage, key: string, value: string | null): void {
  try {
    if (value === null) store.removeItem(key);
    else store.setItem(key, value);
  } catch {
    /* the app works without persistence */
  }
}

function loadDevice(): string {
  const saved = readStorage(localStorage, STORAGE_DEVICE);
  if (saved) return saved;
  const name = generateDeviceName();
  writeStorage(localStorage, STORAGE_DEVICE, name);
  return name;
}

function loadRoomExpiry(): number {
  const saved = Number(readStorage(localStorage, STORAGE_ROOM_EXPIRY));
  return EXPIRY_OPTIONS.some((o) => o.ms === saved) ? saved : DEFAULT_SETTINGS.roomExpiryMs;
}

function loadSession(): Session | null {
  try {
    const saved = JSON.parse(readStorage(sessionStorage, STORAGE_SESSION) ?? "null") as Session | null;
    return saved && saved.room.expiresAt > Date.now() ? saved : null;
  } catch {
    return null;
  }
}

function saveSession(session: Session | null): void {
  writeStorage(sessionStorage, STORAGE_SESSION, session ? JSON.stringify(session) : null);
}

/** Everything that needs the browser, computed once on first render. */
function createBootState() {
  // A shared link looks like  /?room=abcd1234
  const fromUrl = normalizeCode(new URLSearchParams(window.location.search).get("room") ?? "");
  const linkedCode = isValidCode(fromUrl) ? fromUrl : null;
  const saved = loadSession();
  // Reopening the link of the room you're already in drops you straight back in.
  const session = saved && (!linkedCode || saved.room.code === linkedCode) ? saved : null;
  return {
    now: Date.now(),
    device: loadDevice(),
    origin: window.location.origin,
    roomExpiryMs: loadRoomExpiry(),
    session,
    linkedCode: session ? null : linkedCode,
  };
}

function messageOf(error: unknown): string {
  return error instanceof ApiError ? error.message : "Something went wrong. Please try again.";
}

type Boot = ReturnType<typeof createBootState>;

const noopSubscribe = () => () => {};

/** What the server renders with: no storage, no URL, nobody in a room yet. */
const SERVER_BOOT: Boot = {
  now: 0,
  device: "",
  origin: "",
  roomExpiryMs: DEFAULT_SETTINGS.roomExpiryMs,
  session: null,
  linkedCode: null,
};

export function useShareState() {
  // The homepage is rendered on the server (search engines read it, and it
  // paints sooner), so the first render must match the server's: browser-only
  // state is read right after hydration instead.
  const [boot, setBoot] = useState<Boot>(SERVER_BOOT);
  const [booted, setBooted] = useState(false);
  const [now, setNow] = useState(boot.now);
  const [roomExpiryMs, setRoomExpiryMs] = useState(boot.roomExpiryMs);
  const [session, setSession] = useState<Session | null>(boot.session);
  const [items, setItems] = useState<Item[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [offline, setOffline] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  // False while hydrating (the server snapshot), true once the browser renders on its own.
  const hydrated = useSyncExternalStore(noopSubscribe, () => true, () => false);
  if (hydrated && !booted) {
    // Adjusting state during render: React re-renders straight away, before paint.
    const browser = createBootState();
    setBoot(browser);
    setNow(browser.now);
    setRoomExpiryMs(browser.roomExpiryMs);
    setSession(browser.session);
    setBooted(true);
  }

  useEffect(() => {
    // Set before first paint by layout.tsx when a saved room is being restored.
    if (booted) document.documentElement.removeAttribute("data-restoring");
  }, [booted]);

  // Tick so countdowns move and an expired room closes on time.
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 10_000);
    return () => clearInterval(id);
  }, []);

  const expired = session !== null && session.room.expiresAt <= now;
  const room: RoomInfo | null = session && !expired ? session.room : null;
  const shownNotice = expired && session ? `“${session.room.name}” expired and was deleted.` : notice;

  // Keep the address bar shareable: /?room=code while inside a room.
  const activeCode = room?.code ?? null;
  useEffect(() => {
    if (!booted) return; // don't drop ?room= before it has been read
    const url = new URL(window.location.href);
    if (activeCode) url.searchParams.set("room", activeCode);
    else url.searchParams.delete("room");
    window.history.replaceState(null, "", url);
  }, [activeCode, booted]);

  function endSession(message: string | null) {
    saveSession(null);
    setSession(null);
    setItems([]);
    setLoaded(false);
    setOffline(false);
    setNotice(message);
  }

  // Poll the room's items while it's open and the tab is visible.
  const activeSession = room ? session : null;
  useEffect(() => {
    if (!activeSession) return;
    let cancelled = false;

    async function load() {
      if (!activeSession || document.visibilityState !== "visible") return;
      try {
        const list = await api.listItems(activeSession);
        if (cancelled) return;
        setItems(list);
        setLoaded(true);
        setOffline(false);
      } catch (error) {
        if (cancelled) return;
        if (error instanceof ApiError && (error.status === 401 || error.status === 404)) {
          saveSession(null);
          setSession(null);
          setItems([]);
          setLoaded(false);
          setNotice(`“${activeSession.room.name}” is no longer available.`);
        } else {
          setOffline(true);
        }
      }
    }

    void load();
    const id = setInterval(load, POLL_MS);
    document.addEventListener("visibilitychange", load);
    return () => {
      cancelled = true;
      clearInterval(id);
      document.removeEventListener("visibilitychange", load);
    };
  }, [activeSession]);

  function enter(next: Session) {
    saveSession(next);
    setItems([]);
    setLoaded(false);
    setNotice(null);
    setNow(Date.now());
    setSession(next);
  }

  function addItem(item: Item) {
    setItems((all) => [item, ...all.filter((i) => i.id !== item.id)]);
  }

  /** Items last as long as their room; the server caps them at the room's expiry. */
  const ITEM_LIFETIME_MS = MAX_EXPIRY_MS;

  /** Returns an error message, or null on success. */
  async function shareText(text: string): Promise<string | null> {
    if (!session) return null;
    const trimmed = text.trim();
    if (!trimmed) return null;
    if (trimmed.length > MAX_TEXT_LENGTH) {
      return `That's too long. The limit is ${MAX_TEXT_LENGTH.toLocaleString()} characters.`;
    }
    try {
      addItem(await api.shareText(session, text, boot.device, ITEM_LIFETIME_MS));
      return null;
    } catch (error) {
      return messageOf(error);
    }
  }

  /** Uploads files one at a time. Returns an error message, or null if all succeeded. */
  async function shareFiles(files: File[], onProgress?: (name: string | null) => void): Promise<string | null> {
    if (!session) return null;
    const problems: string[] = [];
    for (const file of files) {
      if (file.size > MAX_FILE_BYTES) {
        problems.push(`${file.name} is over the ${formatBytes(MAX_FILE_BYTES)} limit.`);
        continue;
      }
      onProgress?.(file.name);
      try {
        addItem(await api.shareFile(session, file, boot.device, ITEM_LIFETIME_MS));
      } catch (error) {
        problems.push(`${file.name}: ${messageOf(error)}`);
      }
    }
    onProgress?.(null);
    return problems.length ? problems.join(" ") : null;
  }

  async function removeItem(id: string): Promise<void> {
    if (!session) return;
    const before = items;
    setItems((all) => all.filter((i) => i.id !== id)); // feels instant
    try {
      await api.deleteItem(session, id);
    } catch (error) {
      if (!(error instanceof ApiError && error.status === 404)) setItems(before); // put it back
    }
  }

  /** Returns an error message, or null on success. */
  async function downloadItem(item: Item): Promise<string | null> {
    if (!session || item.kind !== "file") return null;
    try {
      const blob = await api.downloadFile(session, item.id);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = item.file.name;
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 10_000);
      return null;
    } catch (error) {
      return messageOf(error);
    }
  }

  /** Checks input locally for instant feedback, then creates the room on the server. */
  async function createRoom(input: CreateRoomInput): Promise<FieldError | null> {
    const name = input.name.trim();
    if (!name) return { field: "name", message: "Give your room a name." };
    if (name.length > ROOM_NAME_MAX) {
      return { field: "name", message: `Keep the name under ${ROOM_NAME_MAX} characters.` };
    }
    const code = normalizeCode(input.code);
    if (!isValidCode(code)) {
      return { field: "code", message: `Use ${CODE_MIN_LENGTH} to ${CODE_MAX_LENGTH} letters or numbers, no spaces.` };
    }
    if (input.password !== null) {
      if (input.password.length < PASSWORD_MIN) {
        return { field: "password", message: `Use at least ${PASSWORD_MIN} characters.` };
      }
      if (input.password.length > PASSWORD_MAX) {
        return { field: "password", message: `Keep it under ${PASSWORD_MAX} characters.` };
      }
    }

    const expiresInMs = Math.min(input.expiryMs, MAX_EXPIRY_MS);
    try {
      const created = await api.createRoom({ name, code, password: input.password, expiresInMs });
      setRoomExpiryMs(expiresInMs);
      writeStorage(localStorage, STORAGE_ROOM_EXPIRY, String(expiresInMs));
      enter(created);
      return null;
    } catch (error) {
      if (error instanceof ApiError && error.status === 409) return { field: "code", message: error.message };
      return { field: "form", message: messageOf(error) };
    }
  }

  /**
   * Two steps: without a password we first look the room up, so we only ask for
   * a password when the room actually has one.
   */
  async function joinRoom(codeInput: string, password?: string): Promise<JoinResult> {
    const code = normalizeCode(codeInput);
    if (!isValidCode(code)) {
      return { ok: false, error: `Room codes have ${CODE_MIN_LENGTH} to ${CODE_MAX_LENGTH} letters or numbers.` };
    }
    const notFound = "No room found with that code. Check it and try again.";
    try {
      if (password === undefined) {
        const info = await api.getRoom(code);
        if (info.isProtected) return { ok: false, needsPassword: true, error: "This room is password protected." };
      }
      enter(await api.joinRoom(code, password));
      return { ok: true };
    } catch (error) {
      if (error instanceof ApiError) {
        if (error.status === 404) return { ok: false, error: notFound };
        if (error.status === 401) return { ok: false, needsPassword: true, error: "Wrong password." };
      }
      return { ok: false, needsPassword: password !== undefined, error: messageOf(error) };
    }
  }

  function leaveRoom() {
    endSession(null);
  }

  return {
    booted,
    now,
    device: boot.device,
    origin: boot.origin,
    linkedCode: boot.linkedCode,
    roomExpiryMs,
    room,
    items,
    loaded,
    offline,
    notice: shownNotice,
    dismissNotice: () => (expired ? endSession(null) : setNotice(null)),
    shareText,
    shareFiles,
    removeItem,
    downloadItem,
    createRoom,
    joinRoom,
    leaveRoom,
  };
}

export type ShareState = ReturnType<typeof useShareState>;
