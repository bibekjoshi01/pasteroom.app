const ADJECTIVES = ["Blue", "Red", "Calm", "Brave", "Swift", "Quiet", "Bright", "Lucky", "Amber", "Silver", "Mint", "Wild"];
const ANIMALS = ["Falcon", "Otter", "Heron", "Panda", "Fox", "Lynx", "Gecko", "Raven", "Koala", "Badger", "Orca", "Moth"];

function pick(list: string[]): string {
  return list[crypto.getRandomValues(new Uint32Array(1))[0] % list.length];
}

/** A friendly anonymous name so people can tell who shared what, no accounts needed. */
export function generateDeviceName(): string {
  return `${pick(ADJECTIVES)} ${pick(ANIMALS)}`;
}
