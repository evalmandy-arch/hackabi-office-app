/**
 * GET form of a Frappe whitelisted method. Reads made through `call()` are
 * POSTs, which the service worker deliberately does not intercept; GET reads
 * are cached network-first so an editor can open without a connection.
 */
export async function getMethod<T>(
  method: string,
  params: Record<string, string | number>,
): Promise<T> {
  const query = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) query.set(key, String(value))
  const response = await fetch(`/api/method/${method}?${query}`, {
    credentials: 'same-origin',
    headers: { Accept: 'application/json' },
  })
  if (!response.ok) throw new Error(`Could not read ${method} (${response.status})`)
  const payload = (await response.json().catch(() => ({}))) as {
    message?: T
    exc?: string
    exception?: string
  }
  if (payload.exc || payload.exception) {
    throw new Error(String(payload.exception || payload.exc))
  }
  return payload.message as T
}
