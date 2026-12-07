import { Outlet } from 'react-router'

/** Tabler centred layout for the signed-out pages: brand above one card. */
export function AuthLayout() {
  return (
    <div className="page page-center">
      <div className="container container-tight py-4">
        <div className="text-center mb-4">
          <span className="h1">Worklog</span>
        </div>
        <Outlet />
      </div>
    </div>
  )
}
