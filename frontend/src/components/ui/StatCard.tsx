interface StatCardProps {
  label: string
  value: string
  /** Shows a Tabler placeholder bar in place of the value. */
  isLoading?: boolean
}

/** Tabler statistics card: a small uppercase label above a large value. */
export function StatCard({ label, value, isLoading = false }: StatCardProps) {
  return (
    <div className="card">
      <div className="card-body">
        <div className="subheader">{label}</div>
        {isLoading ? (
          <div className="h1 mb-0 mt-2 placeholder-glow" aria-busy="true">
            <span className="placeholder col-5" />
            <span className="visually-hidden">Loading…</span>
          </div>
        ) : (
          <div className="h1 mb-0 mt-2">{value}</div>
        )}
      </div>
    </div>
  )
}
