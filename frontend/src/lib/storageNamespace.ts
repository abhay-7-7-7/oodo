/**
 * Namespaces browser storage keys by the `?frame=` query parameter so an embedded
 * farmer/operator preview iframe inside `/demo` never overwrites the parent staff session.
 */
export function getFrameNamespace(search?: string): string | null {
  if (typeof window === 'undefined' && search === undefined) return null;
  const raw = search ?? window.location.search;
  if (!raw) return null;
  const params = new URLSearchParams(raw);
  const frame = params.get('frame')?.trim();
  if (!frame || !/^[a-zA-Z0-9_-]{1,32}$/.test(frame)) return null;
  return frame;
}

export function getScopedStorageKey(baseKey: string, search?: string): string {
  const frame = getFrameNamespace(search);
  return frame ? `${baseKey}__${frame}` : baseKey;
}

export function withFrameParam(path: string, frame: string): string {
  const url = new URL(path, 'http://local.dharti');
  url.searchParams.set('frame', frame);
  return `${url.pathname}${url.search}${url.hash}`;
}
