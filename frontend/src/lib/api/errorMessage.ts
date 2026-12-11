import { ApiError, NetworkError } from './client'

/** A sentence a user can act on, for any error from an API call. */
export function describeError(error: unknown): string {
  if (error instanceof NetworkError) {
    return 'Could not reach the server. Check your connection and try again.'
  }
  if (error instanceof ApiError) {
    if (error.status === 429) {
      return 'Too many requests. Wait a moment and try again.'
    }
    if (error.status >= 500) {
      return 'The server had a problem. Try again shortly.'
    }
    if (error.status === 404) {
      return 'This item no longer exists. It may have been deleted.'
    }
    if (error.issues.length > 0) {
      return error.issues[0].msg
    }
    if (typeof error.detail === 'string') {
      return error.detail
    }
  }
  return 'Something went wrong. Try again.'
}
