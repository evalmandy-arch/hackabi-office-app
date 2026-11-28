import assert from "node:assert/strict"
import { mkdtempSync, readFileSync, readdirSync, rmSync } from "node:fs"
import { tmpdir } from "node:os"
import { resolve } from "node:path"
import { test } from "node:test"

import { atomicWrite } from "./atomic.mjs"

test("atomicWrite replaces a file without leaving temp files", () => {
  const dir = mkdtempSync(resolve(tmpdir(), "suite-atomic-"))
  try {
    const path = resolve(dir, "snapshot.json")
    atomicWrite(path, JSON.stringify({ version: 1 }))
    atomicWrite(path, JSON.stringify({ version: 2 }))
    assert.deepEqual(JSON.parse(readFileSync(path, "utf8")), { version: 2 })
    assert.deepEqual(readdirSync(dir), ["snapshot.json"])
  } finally {
    rmSync(dir, { recursive: true, force: true })
  }
})
