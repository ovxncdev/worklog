interface StatCardProps {
  label: string
  value: string
}

/** Tabler statistics card: a small uppercase label above a large value. */
export function StatCard({ label, value }: StatCardProps) {
  return (
    <div className="card">
      <div className="card-body">
        <div className="subheader">{label}</div>
        <div className="h1 mb-0 mt-2">{value}</div>
      </div>
    </div>
  )
}
