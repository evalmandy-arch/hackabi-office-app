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

/**
 * GET read with a local fallback for offline app boot. Only successful reads
 * are stored; the cache is deliberately small (lists, not document bytes).
 */
export async function getMethodCached<T>(
  method: string,
  params: Record<string, string | number>,
): Promise<T> {
  const key = `suite:GET:${method}:${JSON.stringify(params)}`
  try {
    const value = await getMethod<T>(method, params)
    try {
      localStorage.setItem(key, JSON.stringify({ at: Date.now(), value }))
    } catch {
      // storage full or disabled; the live read still succeeded
    }
    return value
  } catch (cause) {
    if (navigator.onLine) throw cause
    try {
      const raw = localStorage.getItem(key)
      if (raw) return (JSON.parse(raw) as { value: T }).value
    } catch {
      // fall through to the original failure
    }
    throw cause
  }
}
