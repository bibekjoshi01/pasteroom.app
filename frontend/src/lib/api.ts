
/**
 * Typed client for the PasteRoom API. Every network call goes through here,
 * so components never deal with URLs, headers or raw JSON.
 */

import type { FileInfo, Item, Poll, RoomInfo, RoomSettings } from "./types";

// Empty means the API is on this same domain (production: nginx routes /api to it).
const API_ROOT = `${(process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000").replace(/\/$/, "")}/api/v1`;

export class ApiError extends Error {
  constructor(
    readonly status: number, // 0 = the request never reached the server
    message: string,
  ) {
    super(message);
  }
}

type RoomDto = { code: string; name: string; is_protected: boolean; created_at: string; expires_at: string };
type SessionDto = { room: RoomDto; token: string };
type ItemDto = {
  id: string;
  kind: "text" | "file";
  sender: string;
  batch_id: string | null;
  text: string | null;
  file: { name: string; size: number; content_type: string | null } | null;
  created_at: string;
  expires_at: string;
  mine: boolean;
  can_delete: boolean;
  can_edit: boolean;
};

type PollDto = {
  id: string;
  question: string;
  multiple: boolean;
  sender: string;
  options: { id: string; text: string; votes: number | null }[];
  voters: number;
  my_votes: string[];
  results_visible: boolean;
  closed: boolean;
  created_at: string;
  mine: boolean;
  can_manage: boolean;
};
type SettingsDto = { owner_only: boolean; is_owner: boolean };

export type Session = { room: RoomInfo; token: string };

export type NewPoll = { id: string; question: string; options: string[]; multiple: boolean };

function toRoom(dto: RoomDto): RoomInfo {
  return {
    code: dto.code,
    name: dto.name,
    isProtected: dto.is_protected,
    createdAt: Date.parse(dto.created_at),
    expiresAt: Date.parse(dto.expires_at),
  };
}

function toItem(dto: ItemDto): Item {
  const base = {
    id: dto.id,
    sender: dto.sender,
    createdAt: Date.parse(dto.created_at),
    expiresAt: Date.parse(dto.expires_at),
    mine: dto.mine,
    canDelete: dto.can_delete,
    canEdit: dto.can_edit,
    batchId: dto.batch_id ?? null,
  };
  if (dto.kind === "file" && dto.file) {
    const file: FileInfo = { name: dto.file.name, size: dto.file.size };
    return { ...base, kind: "file", file };
  }
  return { ...base, kind: "text", text: dto.text ?? "" };
}

function toPoll(dto: PollDto): Poll {
  return {
    id: dto.id,
    question: dto.question,
    multiple: dto.multiple,
    sender: dto.sender,
    options: dto.options.map((o) => ({ id: o.id, text: o.text, votes: o.votes })),
    voters: dto.voters,
    myVotes: dto.my_votes,
    resultsVisible: dto.results_visible,
    closed: dto.closed,
    createdAt: Date.parse(dto.created_at),
    mine: dto.mine,
    canManage: dto.can_manage,
  };
}

const toSettings = (dto: SettingsDto): RoomSettings => ({ ownerOnly: dto.owner_only, isOwner: dto.is_owner });

const toSession = (dto: SessionDto): Session => ({ room: toRoom(dto.room), token: dto.token });

/** What the room's live stream says. Items arrive already rendered for this member. */
export type RoomEvent =
  | { type: "snapshot"; items: Item[] }
  | { type: "item.created"; item: Item }
  | { type: "item.updated"; item: Item }
  | { type: "item.deleted"; id: string }
  | { type: "polls"; polls: Poll[] }
  | { type: "poll.updated"; poll: Poll }
  | { type: "poll.deleted"; id: string }
  | { type: "room.updated"; settings: RoomSettings }
  | { type: "member.revoked" }
  | { type: "room.gone" };

/** One Server-Sent Event block ("event: x\ndata: {...}"), or null for comments/unknown events. */
function parseEvent(block: string): RoomEvent | null {
  let name = "";
  let data = "";
  for (const line of block.split("\n")) {
    if (line.startsWith("event:")) name = line.slice(6).trim();
    else if (line.startsWith("data:")) data += line.slice(5).trim();
  }
  if (!name) return null; // ": ping" keep-alives
  const body = data ? JSON.parse(data) : {};
  switch (name) {
    case "snapshot":
      return { type: "snapshot", items: (body as ItemDto[]).map(toItem) };
    case "item.created":
      return { type: "item.created", item: toItem(body as ItemDto) };
    case "item.updated":
  return { type: "item.updated", item: toItem(body as ItemDto) };
      case "item.deleted":
      return { type: "item.deleted", id: String(body.id) };
    case "polls":
      return { type: "polls", polls: (body as PollDto[]).map(toPoll) };
    case "poll.updated":
      return { type: "poll.updated", poll: toPoll(body as PollDto) };
    case "poll.deleted":
      return { type: "poll.deleted", id: String(body.id) };
    case "room.updated":
      return { type: "room.updated", settings: toSettings(body as SettingsDto) };
    case "member.revoked":
    case "room.gone":
      return { type: name };
    default:
      return null; // newer server, older page: ignore what we don't know
  }
}

/** Turn FastAPI's error body ({"detail": "..."} or a validation list) into one readable sentence. */
function messageFrom(status: number, body: string): string {
  try {
    const parsed = JSON.parse(body);
    if (typeof parsed.detail === "string") return parsed.detail;
    if (Array.isArray(parsed.detail) && parsed.detail[0]?.msg) return String(parsed.detail[0].msg);
  } catch {
    /* not JSON */
  }
  if (status === 429) return "Too many attempts. Please wait a few minutes and try again.";
  if (status === 413) return "That file is too large.";
  return "Something went wrong. Please try again.";
}

async function errorMessage(response: Response): Promise<string> {
  return messageFrom(response.status, await response.text().catch(() => ""));
}

const OFFLINE = "Can't reach PasteRoom. Check your connection and try again.";

/** Thrown when the person cancels an upload; not an error worth showing. */
export class UploadCancelled extends Error {}

/** Bytes of this file sent so far. */
export type UploadProgress = (sentBytes: number) => void;

async function call(path: string, init: RequestInit & { token?: string } = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  if (init.token) headers.set("Authorization", `Bearer ${init.token}`);
  let response: Response;
  try {
    response = await fetch(`${API_ROOT}${path}`, { ...init, headers });
  } catch {
    throw new ApiError(0, OFFLINE);
  }
  if (!response.ok) throw new ApiError(response.status, await errorMessage(response));
  return response;
}

function json(body: unknown): RequestInit {
  return { headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
}

const enc = encodeURIComponent;

export const api = {
  async createRoom(input: { name: string; code: string; password: string | null; expiresInMs: number }): Promise<Session> {
    const body = {
      name: input.name,
      code: input.code,
      expires_in: Math.round(input.expiresInMs / 1000),
      ...(input.password !== null && { password: input.password }),
    };
    const res = await call("/rooms", { method: "POST", ...json(body) });
    return toSession(await res.json());
  },

  async getRoom(code: string): Promise<RoomInfo> {
    const res = await call(`/rooms/${enc(code)}`);
    return toRoom(await res.json());
  },

  async joinRoom(code: string, password?: string): Promise<Session> {
    const res = await call(`/rooms/${enc(code)}/join`, { method: "POST", ...json(password ? { password } : {}) });
    return toSession(await res.json());
  },

  /**
   * Opens the room's live stream and calls `onEvent` for each event. Resolves when
   * the server ends the stream (or `signal` aborts it); rejects with ApiError if it
   * can't connect or the connection drops.
   *
   * Uses fetch rather than EventSource: EventSource can't send the Authorization
   * header, and putting the token in the URL would leak it into logs.
   */
  async streamRoom(
    session: Session,
    onEvent: (event: RoomEvent) => void,
    signal: AbortSignal,
    onData?: () => void, // anything arrived, keep-alive pings included
  ): Promise<void> {
    let response: Response;
    try {
      response = await fetch(`${API_ROOT}/rooms/${enc(session.room.code)}/events`, {
        headers: { Authorization: `Bearer ${session.token}`, Accept: "text/event-stream" },
        cache: "no-store",
        signal,
      });
    } catch {
      if (signal.aborted) return;
      throw new ApiError(0, OFFLINE);
    }
    if (!response.ok || !response.body) throw new ApiError(response.status, await errorMessage(response));

    const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
    let buffer = "";
    try {
      for (;;) {
        const { value, done } = await reader.read();
        if (done) return;
        onData?.();
        buffer += value.replace(/\r\n?/g, "\n");
        for (let end = buffer.indexOf("\n\n"); end !== -1; end = buffer.indexOf("\n\n")) {
          const event = parseEvent(buffer.slice(0, end));
          buffer = buffer.slice(end + 2);
          if (event) onEvent(event);
        }
      }
    } catch {
      if (signal.aborted) return;
      throw new ApiError(0, OFFLINE);
    } finally {
      reader.releaseLock();
    }
  },

  async listItems(session: Session): Promise<Item[]> {
    const res = await call(`/rooms/${enc(session.room.code)}/items`, { token: session.token, cache: "no-store" });
    return ((await res.json()) as ItemDto[]).map(toItem);
  },

  async shareText(
    session: Session,
    text: string,
    sender: string,
    expiresInMs: number,
    batchId: string | null = null,
  ): Promise<Item> {
    const res = await call(`/rooms/${enc(session.room.code)}/items/text`, {
      method: "POST",
      token: session.token,
      ...json({ text, sender, expires_in: Math.round(expiresInMs / 1000), ...(batchId && { batch_id: batchId }) }),
    });
    return toItem(await res.json());
  },

  /**
   * Uploads with XMLHttpRequest rather than fetch: fetch can't report upload
   * progress in browsers today. `onProgress` gets the bytes of the file sent so far.
   */
  shareFile(
    session: Session,
    file: File,
    sender: string,
    expiresInMs: number,
    onProgress?: UploadProgress,
    signal?: AbortSignal,
    batchId: string | null = null,
  ): Promise<Item> {
    const form = new FormData();
    form.append("file", file);
    form.append("sender", sender);
    form.append("expires_in", String(Math.round(expiresInMs / 1000)));
    if (batchId) form.append("batch_id", batchId);

    return new Promise<Item>((resolve, reject) => {
      if (signal?.aborted) return reject(new UploadCancelled());
      const xhr = new XMLHttpRequest();
      xhr.open("POST", `${API_ROOT}/rooms/${enc(session.room.code)}/items/file`);
      xhr.setRequestHeader("Authorization", `Bearer ${session.token}`);
      // No Content-Type header: the browser sets the multipart boundary itself.

      xhr.upload.onprogress = (e) => {
        // e.total is the whole multipart body; scale it to the file's own size.
        if (e.lengthComputable && e.total > 0) onProgress?.(Math.min(file.size, (e.loaded / e.total) * file.size));
      };
      xhr.onload = () => {
        if (xhr.status >= 200 && xhr.status < 300) {
          try {
            resolve(toItem(JSON.parse(xhr.responseText) as ItemDto));
          } catch {
            reject(new ApiError(xhr.status, "Something went wrong. Please try again."));
          }
        } else {
          reject(new ApiError(xhr.status, messageFrom(xhr.status, xhr.responseText)));
        }
      };
      xhr.onerror = () => reject(new ApiError(0, OFFLINE));
      xhr.ontimeout = () => reject(new ApiError(0, OFFLINE));
      xhr.onabort = () => reject(new UploadCancelled());
      signal?.addEventListener("abort", () => xhr.abort(), { once: true });

      xhr.send(form);
    });
  },

  /** Revoke this device's token on the server: copies of it stop working too. */
  async leaveRoom(session: Session): Promise<void> {
    await call(`/rooms/${enc(session.room.code)}/leave`, { method: "POST", token: session.token, keepalive: true });
  },

  async deleteItem(session: Session, id: string): Promise<void> {
    await call(`/rooms/${enc(session.room.code)}/items/${enc(id)}`, { method: "DELETE", token: session.token });
  },

  async editText(session: Session, id: string, text: string): Promise<Item> {
    const res = await call(`/rooms/${enc(session.room.code)}/items/${enc(id)}`, {
      method: "PATCH",
      token: session.token,
      ...json({ text }),
    });
    return toItem(await res.json());
  },

  async getSettings(session: Session): Promise<RoomSettings> {
    const res = await call(`/rooms/${enc(session.room.code)}/settings`, { token: session.token, cache: "no-store" });
    return toSettings(await res.json());
  },

  async updateSettings(session: Session, ownerOnly: boolean): Promise<RoomSettings> {
    const res = await call(`/rooms/${enc(session.room.code)}/settings`, {
      method: "PATCH",
      token: session.token,
      ...json({ owner_only: ownerOnly }),
    });
    return toSettings(await res.json());
  },

  async listPolls(session: Session): Promise<Poll[]> {
    const res = await call(`/rooms/${enc(session.room.code)}/polls`, { token: session.token, cache: "no-store" });
    return ((await res.json()) as PollDto[]).map(toPoll);
  },

  /** `poll.id` is chosen here: sending the same poll again returns the first one, never a copy. */
  async createPoll(session: Session, poll: NewPoll, sender: string): Promise<Poll> {
    const res = await call(`/rooms/${enc(session.room.code)}/polls`, {
      method: "POST",
      token: session.token,
      ...json({ ...poll, sender }),
    });
    return toPoll(await res.json());
  },

  /** Your whole answer: it replaces any earlier one. An empty list takes your vote back. */
  async votePoll(session: Session, pollId: string, optionIds: string[]): Promise<Poll> {
    const res = await call(`/rooms/${enc(session.room.code)}/polls/${enc(pollId)}/vote`, {
      method: "PUT",
      token: session.token,
      ...json({ option_ids: optionIds }),
    });
    return toPoll(await res.json());
  },

  async closePoll(session: Session, pollId: string): Promise<Poll> {
    const res = await call(`/rooms/${enc(session.room.code)}/polls/${enc(pollId)}/close`, {
      method: "POST",
      token: session.token,
    });
    return toPoll(await res.json());
  },

  async deletePoll(session: Session, pollId: string): Promise<void> {
    await call(`/rooms/${enc(session.room.code)}/polls/${enc(pollId)}`, { method: "DELETE", token: session.token });
  },

  async downloadFile(session: Session, id: string): Promise<Blob> {
    const res = await call(`/rooms/${enc(session.room.code)}/items/${enc(id)}/file`, { token: session.token });
    return res.blob();
  },
};
