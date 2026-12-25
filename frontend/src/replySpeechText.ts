/** Bounded local speech preparation: never interpret model text as markup or a URL. */
export const MAX_SPEECH_CHUNK = 260;
export const MAX_SPEECH_CHARS = 1200;
export const MAX_SPEECH_CHUNKS = 5;
export const MAX_SPEECH_WAV = 2_000_000;

const mayContainSecret = /(?:-----BEGIN [A-Z ]*PRIVATE KEY-----|\b(?:sk-[\w-]{12,}|ghp_[\w]{12,}|github_pat_[\w]{12,}|AKIA[A-Z0-9]{16}|eyJ[\w-]{12,}\.[\w-]+\.[\w-]+)|\b(?:password|passphrase|api[ _-]?key|access[ _-]?token|secret[ _-]?key|private[ _-]?key|recovery[ _-]?code|verification[ _-]?code|otp|pin)(?:\s*(?:is|are|:|=))\s*\S+)/i;

export function prepareLocalSpeech(markdown: string): {chunks: string[]; truncated: boolean; blocked: boolean; omitted: boolean} {
  if (mayContainSecret.test(markdown)) return {chunks: [], truncated: false, blocked: true, omitted: false};
  let omitted = false;
  const omit = (replacement: string) => () => {omitted = true; return replacement;};
  let text = markdown
    .replace(/(?:```|~~~)[\s\S]*?(?:```|~~~|$)/g, omit(' Code block omitted. '))
    .replace(/!\[([^\]]*)\]\([^)]*\)/g, omit(' Image omitted. '))
    .replace(/\[([^\]]+)\]\([^)]*\)/g, (_match, label: string) => {omitted = true; return label;})
    .replace(/`[^`\n]+`/g, omit(' code omitted '))
    .replace(/https?:\/\/[^\s<>()]+/gi, omit(' link omitted '))
    .replace(/<[^>]*>/g, omit(' '))
    .replace(/(^|\n)\s{0,3}#{1,6}\s+/g, '$1')
    .replace(/[>*_`~]/g, ' ')
    .replace(/\s+/g, ' ').trim();
  const chunks: string[] = [];
  let remaining = MAX_SPEECH_CHARS;
  while (text && chunks.length < MAX_SPEECH_CHUNKS && remaining > 0) {
    let end = Math.min(text.length, MAX_SPEECH_CHUNK, remaining);
    if (end < text.length && /[\uD800-\uDBFF]/.test(text.charAt(end - 1))) end--;
    if (end < text.length) {
      const space = text.lastIndexOf(' ', end);
      if (space > end * 0.55) end = space;
    }
    if (end <= 0) break;
    const chunk = text.slice(0, end).trim();
    if (!chunk) break;
    chunks.push(chunk);
    remaining -= chunk.length;
    text = text.slice(end).trimStart();
  }
  return {chunks, truncated: Boolean(text), blocked: false, omitted};
}

export function isWindowsLoopbackPage(): boolean {
  return typeof window !== 'undefined' && ['127.0.0.1', 'localhost', '[::1]', '::1'].includes(window.location.hostname);
}
