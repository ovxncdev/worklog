import { IconChevronLeft, IconChevronRight } from '@tabler/icons-react'

interface PaginationProps {
  currentPage: number
  totalPages: number
  onPageChange: (page: number) => void
}

/** Tabler pagination: previous, one button per page, next. */
export function Pagination({
  currentPage,
  totalPages,
  onPageChange,
}: PaginationProps) {
  const pages = Array.from({ length: totalPages }, (_, index) => index + 1)
  const isFirst = currentPage === 1
  const isLast = currentPage === totalPages

  return (
    <nav aria-label="Pagination">
      <ul className="pagination m-0">
        <li className={`page-item${isFirst ? ' disabled' : ''}`}>
          <button
            type="button"
            className="page-link"
            disabled={isFirst}
            aria-label="Previous page"
            onClick={() => onPageChange(currentPage - 1)}
          >
            <IconChevronLeft className="icon icon-1" aria-hidden="true" />
          </button>
        </li>
        {pages.map((page) => (
          <li
            key={page}
            className={`page-item${page === currentPage ? ' active' : ''}`}
          >
            <button
              type="button"
              className="page-link"
              aria-current={page === currentPage ? 'page' : undefined}
              onClick={() => onPageChange(page)}
            >
              {page}
            </button>
          </li>
        ))}
        <li className={`page-item${isLast ? ' disabled' : ''}`}>
          <button
            type="button"
            className="page-link"
            disabled={isLast}
            aria-label="Next page"
            onClick={() => onPageChange(currentPage + 1)}
          >
            <IconChevronRight className="icon icon-1" aria-hidden="true" />
          </button>
        </li>
      </ul>
    </nav>
  )
}
