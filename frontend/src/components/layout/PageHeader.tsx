import type { ReactNode } from 'react'

import { usePageTitle } from './usePageTitle'

interface PageHeaderProps {
  title: string
  /** Optional buttons shown on the right-hand side of the header. */
  actions?: ReactNode
}

/** Tabler page header. Also keeps the browser tab title in sync. */
export function PageHeader({ title, actions }: PageHeaderProps) {
  usePageTitle(title)

  return (
    <div className="page-header d-print-none">
      <div className="container-xl">
        <div className="row g-2 align-items-center">
          <div className="col">
            <h2 className="page-title">{title}</h2>
          </div>
          {actions && <div className="col-auto ms-auto">{actions}</div>}
        </div>
      </div>
    </div>
  )
}
