import type { ReactNode } from 'react'

interface PageBodyProps {
  children?: ReactNode
}

/** Tabler page body with the standard fixed-width container. */
export function PageBody({ children }: PageBodyProps) {
  return (
    <div className="page-body">
      <div className="container-xl">{children}</div>
    </div>
  )
}
