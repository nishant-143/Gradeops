/**
 * Readable text for a failed API call. FastAPI sends `detail` as a string,
 * or as a list of problems when the input is not valid.
 */
export const errorMessage = (error, fallback) => {
  const detail = error?.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    return detail
      .map((problem) => {
        const field = problem.loc?.at(-1)
        const text = (problem.msg || '').replace(/^Value error, /, '')
        return typeof field === 'string' && field !== 'body' ? `${field}: ${text}` : text
      })
      .join('. ') || fallback
  }
  if (error?.code === 'ECONNABORTED') return 'The server took too long to answer.'
  if (error && !error.response && error.request) return 'The server is not reachable.'
  return fallback
}
