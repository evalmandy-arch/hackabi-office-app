/**
 * Rooms needs no boot-time setup except the outbox: a message typed without a
 * connection is kept on the device, and this flushes it as soon as the browser
 * reports that the connection is back. The screens ask their own API for what
 * they show; the room list is the app index.
 */
import { startQueueFlush } from '@/utils/offline'

export function bootstrap() {
  startQueueFlush()
}
