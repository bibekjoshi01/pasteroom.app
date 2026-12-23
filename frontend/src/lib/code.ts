import {
  CODE_ALPHABET,
  CODE_MAX_LENGTH,
  CODE_MIN_LENGTH,
  GENERATED_CODE_LENGTH,
} from "./config";

/** Random room code using the browser's cryptographically secure generator. */
export function generateCode(): string {
  const n = CODE_ALPHABET.length;
  // Rejection sampling: `byte % n` alone would favour the first few letters,
  // because 256 is not a multiple of the alphabet size.
  const limit = 256 - (256 % n);
  let code = "";
  while (code.length < GENERATED_CODE_LENGTH) {
    const bytes = crypto.getRandomValues(new Uint8Array(GENERATED_CODE_LENGTH));
    for (const byte of bytes) {
      if (byte < limit && code.length < GENERATED_CODE_LENGTH) {
        code += CODE_ALPHABET[byte % n];
      }
    }
  }
  return code;
}

/** Accepts what a person types or pastes: any case, stray spaces. */
export function normalizeCode(input: string): string {
  return input.toLowerCase().replace(/\s/g, "");
}

const CODE_PATTERN = new RegExp(`^[a-z0-9]{${CODE_MIN_LENGTH},${CODE_MAX_LENGTH}}$`);

export function isValidCode(code: string): boolean {
  return CODE_PATTERN.test(code);
}
