
import { useEffect, useState, useSyncExternalStore } from "react";

import { api, ApiError, UploadCancelled, type NewPoll, type RoomEvent, type Session } from "@/lib/api";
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
import type { CreateRoomInput, FieldError, Item, JoinResult, Poll, RoomInfo, RoomSettings } from "@/lib/types";

/**
 * All app state and every server call. Components only render what this returns
 * and call its actions, so they never deal with the network directly.
 *
 * Sync model: while a room is open we hold one live stream (Server-Sent Events).
 * It starts with a snapshot of the room, then pushes each change as it happens.
 * If it drops we reconnect, and the next snapshot brings us up to date.
 */

/** Waits between reconnect attempts after failures: 1 s, 2 s, 4 s … up to 15 s. */
const RETRY_MIN_MS = 1_000;
const RETRY_MAX_MS = 15_000;
/** A stream that connects but sends nothing (a buffering proxy) counts as failed. */
const SNAPSHOT_TIMEOUT_MS = 10_000;
/** The server pings every 15 s; this long with nothing at all means the line is dead. */
const STALE_STREAM_MS = 35_000;
/** Tabs hidden this long let go of their connection; it comes back when shown. */
const HIDDEN_DISCONNECT_MS = 5 * 60_000;
/** After this many failures in a row, refresh by plain requests while retrying. */
const FALLBACK_AFTER_FAILURES = 3;
const STORAGE_DEVICE = "pasteroom.device";
const STORAGE_ROOM_EXPIRY = "pasteroom.roomExpiry";
// sessionStorage: the room this tab is in. Survives reloads; a new tab starts on the home page.
const STORAGE_SESSION = "pasteroom.session";
// localStorage: who you are in each room you've been in (code → token), until the room expires.
// Closing the tab doesn't lose your items or owner rights; Leave Room forgets them.
const STORAGE_ROOMS = "pasteroom.rooms";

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

/** A room this browser has been in, and when it was last opened (for sorting). */
export type RememberedRoom = { session: Session; usedAt: number };

function isSession(value: unknown): value is Session {
  const s = value as Session | null;
  return (
    !!s &&
    typeof s.token === "string" &&
    typeof s.room?.code === "string" &&
    typeof s.room.name === "string" &&
    typeof s.room.expiresAt === "number"
  );
}

/** Remembered rooms that haven't expired, newest first. Expired ones are dropped from storage. */
function loadRemembered(): RememberedRoom[] {
  let parsed: Record<string, RememberedRoom> = {};
  try {
    parsed = JSON.parse(readStorage(localStorage, STORAGE_ROOMS) ?? "{}") ?? {};
  } catch {
    /* corrupted: start over */
  }
  const now = Date.now();
  const live = Object.values(parsed).filter((r) => isSession(r?.session) && r.session.room.expiresAt > now);
  if (live.length !== Object.keys(parsed).length) writeRemembered(live);
  return live.sort((a, b) => b.usedAt - a.usedAt);
}

function writeRemembered(rooms: RememberedRoom[]): void {
  const byCode = Object.fromEntries(rooms.map((r) => [r.session.room.code, r]));
  writeStorage(localStorage, STORAGE_ROOMS, rooms.length ? JSON.stringify(byCode) : null);
}

function remember(session: Session): void {
  const others = loadRemembered().filter((r) => r.session.room.code !== session.room.code);
  writeRemembered([{ session, usedAt: Date.now() }, ...others]);
}

function forget(code: string): void {
  writeRemembered(loadRemembered().filter((r) => r.session.room.code !== code));
}

function rememberedSession(code: string): Session | null {
  return loadRemembered().find((r) => r.session.room.code === code)?.session ?? null;
}

/** Everything that needs the browser, computed once on first render. */
function createBootState() {
  // A shared link looks like  /?room=abcd1234
  const fromUrl = normalizeCode(new URLSearchParams(window.location.search).get("room") ?? "");
  const linkedCode = isValidCode(fromUrl) ? fromUrl : null;
  const saved = loadSession();
  // This tab's room comes back on reload. Opening the link of a room this browser
  // has been in before drops you straight back in, as the same person.
  const session = linkedCode
    ? saved?.room.code === linkedCode
      ? saved
      : rememberedSession(linkedCode)
    : saved;
  return {
    now: Date.now(),
    device: loadDevice(),
    origin: window.location.origin,
    roomExpiryMs: loadRoomExpiry(),
    session,
    linkedCode: session ? null : linkedCode,
    remembered: loadRemembered(),
  };
}

function messageOf(error: unknown): string {
  return error instanceof ApiError ? error.message : "Something went wrong. Please try again.";
}

type Boot = ReturnType<typeof createBootState>;

/** Where a batch upload is: `sent` and `total` are bytes across all its files. */
export type UploadState = {
  fileName: string;
  fileIndex: number; // 0-based
  fileCount: number;
  fileSent: number; // bytes of the current file
  fileSize: number;
  sent: number;
  total: number;
};

const noopSubscribe = () => () => {};

const newestFirst = (a: { createdAt: number }, b: { createdAt: number }) => b.createdAt - a.createdAt;

/** Add a poll, or replace our copy of it. */
function upsertPoll(all: Poll[], poll: Poll): Poll[] {
  return all.some((p) => p.id === poll.id) ? all.map((p) => (p.id === poll.id ? poll : p)) : [poll, ...all].sort(newestFirst);
}

/** How a poll looks right after this device votes, before the server confirms it. */
function withVote(poll: Poll, optionIds: string[]): Poll {
  const before = new Set(poll.myVotes);
  const after = new Set(optionIds);
  const voters = poll.voters + (after.size > 0 ? 1 : 0) - (before.size > 0 ? 1 : 0);
  const options = poll.options.map((o) =>
    o.votes === null ? o : { ...o, votes: o.votes + (after.has(o.id) ? 1 : 0) - (before.has(o.id) ? 1 : 0) },
  );
  return { ...poll, myVotes: optionIds, voters, options };
}

/** What the server renders with: no storage, no URL, nobody in a room yet. */
const SERVER_BOOT: Boot = {
  now: 0,
  device: "",
  origin: "",
  roomExpiryMs: DEFAULT_SETTINGS.roomExpiryMs,
  session: null,
  linkedCode: null,
  remembered: [],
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
  const [polls, setPolls] = useState<Poll[]>([]);
  // null until the server says (the first thing every stream sends).
  const [settings, setSettings] = useState<RoomSettings | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [offline, setOffline] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [remembered, setRemembered] = useState<RememberedRoom[]>([]);

  // False while hydrating (the server snapshot), true once the browser renders on its own.
  const hydrated = useSyncExternalStore(noopSubscribe, () => true, () => false);
  if (hydrated && !booted) {
    // Adjusting state during render: React re-renders straight away, before paint.
    const browser = createBootState();
    setBoot(browser);
    setNow(browser.now);
    setRoomExpiryMs(browser.roomExpiryMs);
    setSession(browser.session);
    setRemembered(browser.remembered);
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
    setRemembered(loadRemembered());
    saveSession(null);
    setSession(null);
    setItems([]);
    setPolls([]);
    setSettings(null);
    setLoaded(false);
    setOffline(false);
    setNotice(message);
  }

  // Live updates: one stream while a room is open. Reconnects on its own.
  const activeSession = room ? session : null;
  useEffect(() => {
    if (!activeSession) return;
    const current = activeSession;
    let stopped = false; // the room closed: never reconnect
    let controller: AbortController | null = null;
    let retryTimer: ReturnType<typeof setTimeout> | undefined;
    let hiddenTimer: ReturnType<typeof setTimeout> | undefined;
    let failures = 0;
    let paused = false; // a long-hidden tab let go of its connection

    function closeRoom(message: string | null) {
      stopped = true;
      controller?.abort();
      forget(current.room.code);
      setRemembered(loadRemembered());
      saveSession(null);
      setSession(null);
      setItems([]);
      setPolls([]);
      setSettings(null);
      setLoaded(false);
      setOffline(false);
      setNotice(message);
    }

    function apply(event: RoomEvent) {
      switch (event.type) {
        case "snapshot":
          failures = 0;
          setItems(event.items);
          setLoaded(true);
          setOffline(false);
          break;
        case "item.created":
          setItems((all) => [event.item, ...all.filter((i) => i.id !== event.item.id)]);
          break;
        case "item.updated":
          setItems((all) => all.map((item) => (item.id === event.item.id ? event.item : item)));
          break;
        case "item.deleted":
          setItems((all) => all.filter((i) => i.id !== event.id));
          break;
        case "polls":
          setPolls(event.polls);
          break;
        case "poll.updated":
          setPolls((all) => upsertPoll(all, event.poll));
          break;
        case "poll.deleted":
          setPolls((all) => all.filter((p) => p.id !== event.id));
          break;
        case "room.updated":
          setSettings(event.settings);
          break;
        case "member.revoked":
          closeRoom(`You left “${current.room.name}”.`);
          break;
        case "room.gone":
          if (current.room.expiresAt <= Date.now() + 1_000) {
            // Expired on schedule: show the usual "expired" notice.
            stopped = true;
            setNow(Date.now());
          } else {
            closeRoom(`“${current.room.name}” is no longer available.`);
          }
          break;
      }
    }

    function scheduleRetry(delay: number) {
      clearTimeout(retryTimer);
      retryTimer = setTimeout(() => void connect(), delay);
    }

    async function connect() {
      if (stopped || paused || controller) return;
      const mine = new AbortController();
      controller = mine;
      let gotSnapshot = false;
      const snapshotTimer = setTimeout(() => {
        if (!gotSnapshot) mine.abort("no-snapshot");
      }, SNAPSHOT_TIMEOUT_MS);
      // A silently dropped network (wifi gone, lid closed) never errors the stream:
      // it just goes quiet. Notice that, and reconnect.
      let staleTimer = setTimeout(() => mine.abort("stale"), STALE_STREAM_MS);
      const alive = () => {
        clearTimeout(staleTimer);
        staleTimer = setTimeout(() => mine.abort("stale"), STALE_STREAM_MS);
      };

      let failed = false;
      let retryAfterMs = 0;
      try {
        await api.streamRoom(
          current,
          (event) => {
            if (event.type === "snapshot") gotSnapshot = true;
            apply(event);
          },
          mine.signal,
          alive,
        );
      } catch (error) {
        if (error instanceof ApiError && (error.status === 401 || error.status === 404)) {
          closeRoom(`“${current.room.name}” is no longer available.`);
          return;
        }
        if (error instanceof ApiError && (error.status === 429 || error.status === 503)) retryAfterMs = 5_000;
        failed = true;
      } finally {
        clearTimeout(snapshotTimer);
        clearTimeout(staleTimer);
        if (controller === mine) controller = null;
      }

      if (stopped) return;
      const reason = mine.signal.reason;
      if (mine.signal.aborted && !["no-snapshot", "stale", "offline"].includes(reason)) return; // paused or unmounted
      if (mine.signal.aborted) failed = true;
      if (!gotSnapshot) failed = true;

      if (!failed) {
        scheduleRetry(0); // the server rotated the stream: reconnect straight away
        return;
      }
      failures += 1;
      // A drop right after working fine gets one quick retry before showing "offline".
      if (failures > 1 || !gotSnapshot) setOffline(true);
      if (failures >= FALLBACK_AFTER_FAILURES) {
        // Streams keep failing (offline, or a proxy that buffers them): stay
        // up to date with plain requests until one gets through again.
        Promise.all([api.listItems(current), api.listPolls(current), api.getSettings(current)])
          .then(([list, pollList, roomSettings]) => {
            if (stopped) return;
            setItems(list);
            setPolls(pollList);
            setSettings(roomSettings);
            setLoaded(true);
          })
          .catch(() => {});
      }
      const backoff = Math.min(RETRY_MIN_MS * 2 ** (failures - 1), RETRY_MAX_MS);
      scheduleRetry(Math.max(retryAfterMs, gotSnapshot && failures === 1 ? 0 : backoff + Math.random() * 500));
    }

    function reconnectNow() {
      if (stopped || controller) return;
      clearTimeout(retryTimer);
      void connect();
    }

    function onVisibility() {
      if (document.visibilityState === "hidden") {
        hiddenTimer = setTimeout(() => {
          paused = true;
          clearTimeout(retryTimer);
          controller?.abort("hidden");
        }, HIDDEN_DISCONNECT_MS);
      } else {
        clearTimeout(hiddenTimer);
        paused = false;
        reconnectNow(); // a fresh snapshot brings it up to date
      }
    }

    function onOffline() {
      controller?.abort("offline"); // don't wait for the line to go quiet
    }

    void connect();
    document.addEventListener("visibilitychange", onVisibility);
    window.addEventListener("online", reconnectNow);
    window.addEventListener("offline", onOffline);
    return () => {
      stopped = true;
      controller?.abort("unmount");
      clearTimeout(retryTimer);
      clearTimeout(hiddenTimer);
      document.removeEventListener("visibilitychange", onVisibility);
      window.removeEventListener("online", reconnectNow);
      window.removeEventListener("offline", onOffline);
    };
  }, [activeSession]);

  function enter(next: Session) {
    saveSession(next);
    remember(next);
    setItems([]);
    setPolls([]);
    setSettings(null);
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
  async function shareText(text: string, batchId: string | null = null): Promise<string | null> {
    if (!session) return null;
    const trimmed = text.trim();
    if (!trimmed) return null;
    if (trimmed.length > MAX_TEXT_LENGTH) {
      return `That's too long. The limit is ${MAX_TEXT_LENGTH.toLocaleString()} characters.`;
    }
    try {
      addItem(await api.shareText(session, text, boot.device, ITEM_LIFETIME_MS, batchId));
      return null;
    } catch (error) {
      return messageOf(error);
    }
  }

  /**
   * Uploads files one at a time, reporting progress across the whole batch.
   * Returns the files that were shared, and an error message if any weren't
   * (null when all went through or the person cancelled).
   */
  async function shareFiles(
    files: File[],
    onProgress?: (upload: UploadState | null) => void,
    signal?: AbortSignal,
    batchId: string | null = null,
  ): Promise<{ shared: File[]; error: string | null }> {
    const shared: File[] = [];
    if (!session) return { shared, error: null };
    const problems: string[] = [];
    const accepted = files.filter((file) => {
      if (file.size <= MAX_FILE_BYTES) return true;
      problems.push(`${file.name} is over the ${formatBytes(MAX_FILE_BYTES)} limit.`);
      return false;
    });
    const total = accepted.reduce((sum, f) => sum + f.size, 0);
    let done = 0; // bytes of files already finished

    for (const [index, file] of accepted.entries()) {
      const report = (sent: number) =>
        onProgress?.({
          fileName: file.name,
          fileIndex: index,
          fileCount: accepted.length,
          fileSent: sent,
          fileSize: file.size,
          sent: done + sent,
          total,
        });
      report(0);
      try {
        addItem(await api.shareFile(session, file, boot.device, ITEM_LIFETIME_MS, report, signal, batchId));
        shared.push(file);
      } catch (error) {
        if (error instanceof UploadCancelled) break; // stop the rest too
        problems.push(`${file.name}: ${messageOf(error)}`);
      }
      done += file.size;
    }
    onProgress?.(null);
    return { shared, error: problems.length ? problems.join(" ") : null };
  }

  /** Deletes items for everyone: one item, or every item of a message shared together. */
  async function removeItems(ids: string[]): Promise<void> {
    if (!session) return;
    const removing = items.filter((i) => ids.includes(i.id));
    setItems((all) => all.filter((i) => !ids.includes(i.id))); // feels instant
    const results = await Promise.allSettled(ids.map((id) => api.deleteItem(session, id)));
    // Put back only what the server still has (404 means it's already gone).
    const failed = new Set(
      ids.filter((_, n) => {
        const r = results[n];
        return r.status === "rejected" && !(r.reason instanceof ApiError && r.reason.status === 404);
      }),
    );
    const kept = removing.filter((i) => failed.has(i.id));
    if (kept.length) {
      setItems((all) =>
        [...all, ...kept.filter((k) => !all.some((i) => i.id === k.id))].sort((a, b) => b.createdAt - a.createdAt),
      );
    }
  }

  /** Edits one text item. Returns an error message, or null on success. */
  async function editText(id: string, text: string): Promise<string | null> {
    if (!session) return null;

    const trimmed = text.trim();
    if (!trimmed) return "Text cannot be empty.";
    if (trimmed.length > MAX_TEXT_LENGTH) {
      return `That's too long. The limit is ${MAX_TEXT_LENGTH.toLocaleString()} characters.`;
    }

    try {
      const updated = await api.editText(session, id, text);
      setItems((all) => all.map((item) => (item.id === updated.id ? updated : item)));
      return null;
    } catch (error) {
      return messageOf(error);
    }
  }

  /** The admin turns "Only Admin Can Share" on or off. Returns an error message, or null. */
  async function setOwnerOnly(ownerOnly: boolean): Promise<string | null> {
    if (!session || !settings) return null;
    const before = settings;
    setSettings({ ...settings, ownerOnly }); // the switch moves at once
    try {
      setSettings(await api.updateSettings(session, ownerOnly));
      return null;
    } catch (error) {
      setSettings(before);
      return messageOf(error);
    }
  }

  /** Re-reads the polls after a failed change, so what's shown is what the server has. */
  async function resyncPolls(current: Session) {
    try {
      setPolls(await api.listPolls(current));
    } catch {
      /* the live stream catches up when it reconnects */
    }
  }

  /**
   * Creates a poll (admin only). `poll.id` is made once per draft by the caller:
   * if a retry follows a create whose answer got lost, the server returns that
   * same poll instead of making a second one. Returns an error message, or null.
   */
  async function createPoll(poll: NewPoll): Promise<string | null> {
    if (!session) return null;
    try {
      const created = await api.createPoll(session, poll, boot.device);
      setPolls((all) => upsertPoll(all, created));
      return null;
    } catch (error) {
      return messageOf(error);
    }
  }

  /** Sends this device's whole answer (it replaces the last one). [] takes the vote back. */
  async function votePoll(poll: Poll, optionIds: string[]): Promise<string | null> {
    if (!session) return null;
    const current = session;
    setPolls((all) => all.map((p) => (p.id === poll.id ? withVote(p, optionIds) : p)));
    try {
      const updated = await api.votePoll(current, poll.id, optionIds);
      setPolls((all) => upsertPoll(all, updated));
      return null;
    } catch (error) {
      await resyncPolls(current); // closed or deleted meanwhile, or not sent at all
      return messageOf(error);
    }
  }

  async function closePoll(poll: Poll): Promise<string | null> {
    if (!session) return null;
    const current = session;
    try {
      const updated = await api.closePoll(current, poll.id);
      setPolls((all) => upsertPoll(all, updated));
      return null;
    } catch (error) {
      await resyncPolls(current);
      return messageOf(error);
    }
  }

  async function deletePoll(poll: Poll): Promise<string | null> {
    if (!session) return null;
    const current = session;
    setPolls((all) => all.filter((p) => p.id !== poll.id)); // feels instant
    try {
      await api.deletePoll(current, poll.id);
      return null;
    } catch (error) {
      if (error instanceof ApiError && error.status === 404) return null; // already gone
      await resyncPolls(current);
      return messageOf(error);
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

    // Been here before in this browser? Come back as the same person (same items,
    // same owner rights, no password again), if the server still accepts the token.
    const known = rememberedSession(code);
    if (known) {
      try {
        await api.listItems(known);
        enter(known);
        return { ok: true };
      } catch (error) {
        if (!(error instanceof ApiError) || error.status === 0) {
          return { ok: false, error: messageOf(error) };
        }
        forget(code); // expired or replaced: join fresh below
      }
    }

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

  /** Back to the home page; this browser stays in the room (it shows under Continue). */
  function goHome() {
    endSession(null);
  }

  /**
   * Leave for good: the server revokes the token and this browser forgets it.
   * Your items stay in the room; rejoining makes you a new member.
   */
  function leaveRoom() {
    if (session) {
      // Don't wait: leaving should feel instant. If it fails (offline), the token
      // is still forgotten here and dies with the room.
      api.leaveRoom(session).catch(() => {});
      forget(session.room.code);
    }
    endSession(null);
  }

  /** Reopen a room from the home page's Continue list. */
  function continueRoom(code: string) {
    const known = rememberedSession(code);
    if (known) enter(known);
    else setRemembered(loadRemembered()); // it expired meanwhile
  }

  function forgetRoom(code: string) {
    forget(code);
    setRemembered(loadRemembered());
  }

  return {
    booted,
    now,
    device: boot.device,
    origin: boot.origin,
    linkedCode: boot.linkedCode,
    roomExpiryMs,
    room,
    items: items.filter((i) => i.expiresAt > now),
    polls,
    settings,
    loaded,
    offline,
    notice: shownNotice,
    dismissNotice: () => {
      if (!expired) return setNotice(null);
      if (session) forget(session.room.code);
      endSession(null);
    },
    remembered: remembered.filter((r) => r.session.room.expiresAt > now).map((r) => r.session.room),
    continueRoom,
    forgetRoom,
    goHome,
    shareText,
    shareFiles,
    removeItems,
    editText,
    downloadItem,
    setOwnerOnly,
    createPoll,
    votePoll,
    closePoll,
    deletePoll,
    createRoom,
    joinRoom,
    leaveRoom,
  };
}

export type ShareState = ReturnType<typeof useShareState>;
