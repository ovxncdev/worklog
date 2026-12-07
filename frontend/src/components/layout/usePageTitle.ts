import { useEffect } from 'react'

/** Keeps the browser tab title in sync with the current page. */
export function usePageTitle(title: string) {
  useEffect(() => {
    document.title = `${title} · Worklog`
  }, [title])
}
