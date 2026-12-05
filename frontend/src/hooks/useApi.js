import { useCallback, useEffect, useState } from 'react'

/**
 * Load data from the API when a component mounts, and again whenever
 * `deps` change (deps must be plain values: strings, numbers, booleans).
 *
 *   const { data, error, loading, reload } = useApi((config) => api.getDashboard(config), [])
 *
 * - Each response is stored together with the request "key" it answers.
 *   `loading` is derived: true until a response for the *current* key arrives.
 * - The previous data stays visible while reloading, so the screen never
 *   flashes empty.
 * - When deps change or the component unmounts, the in-flight request is
 *   cancelled, so a slow old response can never overwrite a newer one.
 */
export function useApi(request, deps) {
  const [reloadCount, setReloadCount] = useState(0)
  const key = JSON.stringify([...deps, reloadCount])
  const [result, setResult] = useState({ key: null, data: null, error: null })

  useEffect(() => {
    const controller = new AbortController()

    request({ signal: controller.signal })
      .then((data) => setResult({ key, data, error: null }))
      .catch((error) => {
        if (!controller.signal.aborted) {
          setResult((previous) => ({ key, data: previous.data, error }))
        }
      })

    return () => controller.abort()
    // `request` is usually an inline function; `key` captures everything it depends on.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key])

  const reload = useCallback(() => setReloadCount((count) => count + 1), [])
  const settled = result.key === key

  return {
    data: result.data,
    error: settled ? result.error : null,
    loading: !settled,
    reload,
  }
}
