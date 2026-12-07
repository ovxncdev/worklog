import { Link } from 'react-router'

import { PageBody } from '../components/layout/PageBody'
import { PageHeader } from '../components/layout/PageHeader'

export function NotFoundPage() {
  return (
    <>
      <PageHeader title="Page not found" />
      <PageBody>
        <p className="text-secondary">
          This page does not exist. <Link to="/">Return to Overview</Link>.
        </p>
      </PageBody>
    </>
  )
}
