/**
 * Forms needs no boot-time setup except the outbox: a form filled in without a
 * connection is kept on the device, and this sends it as soon as the browser
 * reports that the connection is back. The list and form screens ask their own
 * API for what they show.
 */
import { startQueueFlush } from '@/utils/offline'

export function bootstrap() {
  startQueueFlush()
}
