import { closeSync, fsyncSync, openSync, renameSync, writeFileSync } from "node:fs"
import { randomUUID } from "node:crypto"
import { resolve } from "node:path"

/**
 * Durably replace a file. Write to a sibling temp file, fsync it, rename it
 * over the target, then fsync the directory. On POSIX the rename is atomic, so
 * a reader sees either the old file or the new one, never a partial write.
 */
export function atomicWrite(path, data) {
  const tmp = `${path}.${process.pid}.${randomUUID()}.tmp`
  const fd = openSync(tmp, "w")
  try {
    writeFileSync(fd, data)
    fsyncSync(fd)
  } finally {
    closeSync(fd)
  }
  renameSync(tmp, path)
  try {
    const dirFd = openSync(resolve(path, ".."), "r")
    try {
      fsyncSync(dirFd)
    } finally {
      closeSync(dirFd)
    }
  } catch {
    // Some filesystems reject directory fsync; the rename is still atomic.
  }
}
