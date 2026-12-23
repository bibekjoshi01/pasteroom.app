export type FileInfo = { name: string; size: number };

export type Item = {
  id: string;
  sender: string; // device name, e.g. "Blue Falcon"
  createdAt: number; // epoch ms
  expiresAt: number; // epoch ms
  mine: boolean; // shared from this device
  canDelete: boolean; // own item, or this device created the room (checked by the server too)
  batchId: string | null; // items shared together (one Share) have the same id and show as one message
} & ({ kind: "text"; text: string } | { kind: "file"; file: FileInfo });

/** What the UI is allowed to know about a room. Never includes the password. */
export type RoomInfo = {
  code: string;
  name: string;
  isProtected: boolean;
  createdAt: number;
  expiresAt: number;
};

export type CreateRoomInput = {
  name: string;
  code: string;
  password: string | null; // null = public room
  expiryMs: number;
};

/** "form" is for problems not tied to one field (network down, too many attempts). */
export type FieldError = { field: "name" | "code" | "password" | "form"; message: string };

export type JoinResult =
  | { ok: true }
  | { ok: false; error: string; needsPassword?: boolean };
