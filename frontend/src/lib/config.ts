/**
 * Product limits and options, mirrored from backend/app/core/limits.py.
 * The backend enforces them; here they only give people instant feedback.
 */

const MINUTE = 60_000;
const HOUR = 60 * MINUTE;

/** Nothing is ever kept longer than this, whatever the user picks. */
export const MAX_EXPIRY_MS = 24 * HOUR;

export type ExpiryOption = { label: string; short: string; ms: number };

/** Choices for how long a room lives (its items go with it). Capped at 24 hours. */
export const EXPIRY_OPTIONS: readonly ExpiryOption[] = [
  { label: "5 minutes", short: "5 min", ms: 5 * MINUTE },
  { label: "30 minutes", short: "30 min", ms: 30 * MINUTE },
  { label: "1 hour", short: "1 h", ms: HOUR },
  { label: "6 hours", short: "6 h", ms: 6 * HOUR },
  { label: "12 hours", short: "12 h", ms: 12 * HOUR },
];

export const DEFAULT_SETTINGS = {
  roomExpiryMs: HOUR,
};

export const MAX_FILE_BYTES = 100 * 1024 * 1024; // 100 MB
export const MAX_TEXT_LENGTH = 100_000; // characters

/**
 * Room codes. People can type their own (letters and numbers, 4-16 characters),
 * or use a generated one. The backend column is String(16) and must enforce the
 * same rules. Generated codes use an alphabet without look-alikes (0/o, 1/l/i)
 * so they can be read aloud.
 */
export const CODE_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789";
export const GENERATED_CODE_LENGTH = 8;
export const CODE_MIN_LENGTH = 4;
export const CODE_MAX_LENGTH = 16;

export const ROOM_NAME_MAX = 40;
export const PASSWORD_MIN = 4;
export const PASSWORD_MAX = 64;

/** Polls. Only the room's admin can create them; everyone can vote. */
export const POLL_QUESTION_MAX = 200;
export const POLL_OPTION_MAX = 80;
export const POLL_OPTIONS_MIN = 2;
export const POLL_OPTIONS_MAX = 10;
