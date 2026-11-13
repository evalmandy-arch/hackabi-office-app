/**
 * Node 25+ ships a `globalThis.localStorage` of its own, and it is empty unless
 * the process was started with `--localstorage-file`. Vitest only copies a
 * jsdom global when the name is not already on `globalThis`, so the tests saw
 * Node's stub instead of jsdom's real Store and every storage test blew up.
 *
 * Install a plain in-memory Storage when jsdom's did not make it through. The
 * tests only need get/set/remove/clear, and an absent key must read as null, so
 * this matches what the browser utilities expect without pulling another
 * dependency in. Nothing happens on a Node old enough for jsdom to win.
 */
if (typeof globalThis.localStorage === 'undefined') {
	class MemoryStorage {
		private items = new Map<string, string>()

		get length() {
			return this.items.size
		}

		clear() {
			this.items.clear()
		}

		getItem(key: string) {
			return this.items.get(String(key)) ?? null
		}

		key(index: number) {
			return [...this.items.keys()][index] ?? null
		}

		removeItem(key: string) {
			this.items.delete(String(key))
		}

		setItem(key: string, value: string) {
			this.items.set(String(key), String(value))
		}
	}

	for (const name of ['localStorage', 'sessionStorage'] as const) {
		Object.defineProperty(globalThis, name, {
			configurable: true,
			value: new MemoryStorage() as unknown as Storage,
		})
	}
}
