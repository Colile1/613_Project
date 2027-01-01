// vault.js : locks text with a password, using the browser's own encryption.
// File: 8 bytes that name the format, 16 bytes salt, 12 bytes nonce, then the compressed text under AES-256-GCM.
// The password is never stored. PBKDF2 makes every guess at it slow. GCM refuses a file that was changed.
const FORMAT = new TextEncoder().encode('FPWORK01'), SALT = 16, NONCE = 12, HEAD = FORMAT.length + SALT + NONCE;
const ROUNDS = 600000, MAX_TEXT = 400e6;

async function keyOf(password, salt, use) {
  const secret = await crypto.subtle.importKey('raw', new TextEncoder().encode(password.normalize('NFKC')), 'PBKDF2', false, ['deriveKey']);
  return crypto.subtle.deriveKey({ name: 'PBKDF2', hash: 'SHA-256', salt, iterations: ROUNDS }, secret, { name: 'AES-GCM', length: 256 }, false, [use]);
}

const through = (bytes, step) => new Blob([bytes]).stream().pipeThrough(step);

// Unpacks in pieces, so a small file cannot fill the memory.
async function unpack(bytes) {
  const pieces = [], decoder = new TextDecoder(), reader = through(bytes, new DecompressionStream('gzip')).getReader();
  for (let size = 0, r = await reader.read(); !r.done; r = await reader.read()) {
    size += r.value.length;
    if (size > MAX_TEXT) throw new Error('The file is too large to open.');
    pieces.push(decoder.decode(r.value, { stream: true }));
  }
  return pieces.join('') + decoder.decode();
}

// Text and password in, the bytes of a locked file out.
export async function lock(text, password) {
  const head = new Uint8Array(HEAD);
  head.set(FORMAT);
  crypto.getRandomValues(head.subarray(FORMAT.length));
  const key = await keyOf(password, head.slice(FORMAT.length, FORMAT.length + SALT), 'encrypt');
  const packed = await new Response(through(text, new CompressionStream('gzip'))).arrayBuffer();
  const locked = await crypto.subtle.encrypt({ name: 'AES-GCM', iv: head.slice(-NONCE), additionalData: head }, key, packed);
  return new Blob([head, locked], { type: 'application/octet-stream' });
}

export const isLocked = (bytes) => bytes.length > HEAD && FORMAT.every((b, i) => bytes[i] === b);

// Bytes and password in, the text out. Returns null when the password is wrong or the file was changed.
export async function unlock(bytes, password) {
  const head = bytes.slice(0, HEAD), key = await keyOf(password, head.slice(FORMAT.length, FORMAT.length + SALT), 'decrypt');
  let packed;
  try { packed = await crypto.subtle.decrypt({ name: 'AES-GCM', iv: head.slice(-NONCE), additionalData: head }, key, bytes.slice(HEAD)); } catch { return null; }
  return unpack(packed);
}
