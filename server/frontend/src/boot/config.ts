import { ref } from 'vue'
import { frappeRequest, setConfig, toast } from 'frappe-ui'

import { translate } from '@/boot/translation'
import { onTransportFailure } from '@/platform/transport'

/** Error shape thrown by frappe-ui's `frappeRequest`. */
type RequestError = Error & { exc_type?: string; messages?: string[] }

const MAIL_SERVER_UNAVAILABLE_EXC = 'MailServerUnavailableError'
const MAIL_SERVER_UNAVAILABLE_TOAST_ID = 'mail-server-unavailable'

export const mailServerUnavailable = ref(false)

function handleMailServerUnavailable(error: RequestError) {
  const message = translate(
    'The mail server is temporarily unavailable. Please sign in again or try again in a few minutes.',
  )
  error.message = message
  error.messages = [message]
  if (mailServerUnavailable.value) return
  mailServerUnavailable.value = true
  toast.error(message, { id: MAIL_SERVER_UNAVAILABLE_TOAST_ID })
}

// Upstream transport hook (frappe/suite v0.1.0)
onTransportFailure((error) => {
  if (error.type !== MAIL_SERVER_UNAVAILABLE_EXC) return
  handleMailServerUnavailable(error as unknown as RequestError)
})

// Home Office resourceFetcher (retained customization)
setConfig('resourceFetcher', (options: Parameters<typeof frappeRequest>[0]) =>
  frappeRequest(options).catch((error: RequestError) => {
    if (error?.exc_type === MAIL_SERVER_UNAVAILABLE_EXC) {
      handleMailServerUnavailable(error)
    }
    throw error
  }),
)
