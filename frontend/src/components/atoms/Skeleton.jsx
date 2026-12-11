import { cn } from '../../utils/cn';

/**
 * Sharp 90-degree Skeleton Atom (Zero Border, Zero Radius).
 * Uses subtle sky-tinted pulse consistent with Clarity Grid palette.
 */
export function Skeleton({ className }) {
  return (
    <div
      aria-hidden="true"
      className={cn('bg-sky-soft/70 animate-pulse', className)}
    />
  );
}

export function StatCardSkeleton() {
  return (
    <div className="bg-surface shadow-sm p-5 flex flex-col gap-3">
      <div className="flex items-center justify-between">
        <Skeleton className="h-3 w-28" />
        <Skeleton className="h-4 w-4" />
      </div>
      <Skeleton className="h-8 w-36" />
      <Skeleton className="h-5 w-24" />
    </div>
  );
}

export function TableRowsSkeleton({ columns = 5, rows = 5 }) {
  return (
    <>
      {Array.from({ length: rows }).map((_, rIdx) => (
        <tr key={`sk-row-${rIdx}`}>
          {Array.from({ length: columns }).map((__, cIdx) => (
            <td key={`sk-cell-${rIdx}-${cIdx}`} className="bg-canvas px-3.5 py-3.5">
              <Skeleton className={cIdx === 0 ? 'h-4 w-24' : 'h-4 w-full max-w-[140px]'} />
            </td>
          ))}
        </tr>
      ))}
    </>
  );
}

export function ListCardsSkeleton({ count = 4 }) {
  return (
    <div className="flex flex-col gap-3">
      {Array.from({ length: count }).map((_, idx) => (
        <div key={`sk-card-${idx}`} className="bg-canvas p-4 flex items-start gap-3">
          <Skeleton className="w-8 h-8 shrink-0" />
          <div className="flex-1 flex flex-col gap-2">
            <Skeleton className="h-4 w-48" />
            <Skeleton className="h-3 w-full max-w-[360px]" />
          </div>
          <Skeleton className="h-6 w-16 shrink-0" />
        </div>
      ))}
    </div>
  );
}
