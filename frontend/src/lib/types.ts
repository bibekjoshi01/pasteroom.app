export type FileInfo = { name: string; size: number };

export type Item = {
  id: string;
  sender: string; // device name, e.g. "Blue Falcon"
  createdAt: number; // epoch ms
  expiresAt: number; // epoch ms
  mine: boolean; // shared from this device
  canDelete: boolean; // own item, or this device created the room (checked by the server too)
  canEdit: boolean; // only the original author can edit their text
  batchId: string | null; // items shared together (one Share) have the same id and show as one message
} & ({ kind: "text"; text: string } | { kind: "file"; file: FileInfo });

export type PollOption = {
  id: string;
  text: string;
  votes: number | null; // null while results are hidden from you (until you vote)
};

/** A question the room's admin asked. Everyone in the room can vote. */
export type Poll = {
  id: string;
  question: string;
  multiple: boolean; // may pick several options
  sender: string;
  options: PollOption[];
  voters: number; // people who voted; percentages are of this
  myVotes: string[]; // option ids
  resultsVisible: boolean; // after you vote, always for the admin, for everyone once closed
  closed: boolean;
  createdAt: number; // epoch ms
  mine: boolean;
  canManage: boolean; // close or delete it (the room's admin)
};

/** Who may do what in the room, as the server last said. */
export type RoomSettings = {
  ownerOnly: boolean; // only the admin can share
  isOwner: boolean; // this device created the room (its admin)
};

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
