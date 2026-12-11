import { cn } from '../../utils/cn';
import { Avatar, Icon, Text } from '../atoms';

/**
 * NavItem Molecule (Admin Sidebar Item with Sky Inset Bar)
 */
export function NavItem({
  label,
  icon,
  active = false,
  badge,
  showDot = false,
  onClick,
  className,
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={cn(
        'w-full h-10 px-3 flex items-center justify-between gap-3 text-[14px] cursor-pointer transition-colors duration-150 focus-shadow',
        active
          ? 'bg-sky-soft text-brand font-semibold shadow-active-bar'
          : 'font-medium text-ink-secondary hover:bg-sky-tint hover:text-brand',
        className
      )}
    >
      <span className="flex items-center gap-3 truncate">
        {icon && <Icon as={icon} size="sm" />}
        <span className="truncate">{label}</span>
      </span>
      <span className="flex items-center gap-1.5 shrink-0">
        {showDot && <span aria-hidden="true" className="w-2 h-2 bg-danger block" />}
        {badge !== undefined && (
          <span className="bg-sky-soft text-brand px-1.5 py-0.5 text-[12px] font-semibold tabular-nums">
            {badge}
          </span>
        )}
      </span>
    </button>
  );
}

/**
 * UserProfileCard Molecule (Sidebar Bottom Profile)
 */
export function UserProfileCard({ initials, name, role, className }) {
  return (
    <div className={cn('bg-canvas p-3 flex items-center gap-3 shadow-xs', className)}>
      <Avatar initials={initials} size="md" tone="brand" />
      <div className="min-w-0">
        <Text as="div" size="md" weight="semibold" tone="primary" className="truncate">
          {name}
        </Text>
        <Text as="div" size="sm" tone="muted" className="truncate">
          {role}
        </Text>
      </div>
    </div>
  );
}

/**
 * ActivityItem Molecule (Admin Activity Feed Row)
 */
export function ActivityItem({ icon, title, description, time, className }) {
  return (
    <div className={cn('bg-canvas p-3.5 flex items-start gap-3', className)}>
      <div className="w-8 h-8 bg-surface shadow-xs text-sky flex items-center justify-center shrink-0">
        <Icon as={icon} size="sm" />
      </div>
      <div className="min-w-0">
        <Text as="div" size="md" weight="semibold" tone="primary">
          {title}
        </Text>
        <Text as="div" size="sm" tone="secondary">
          {description}
        </Text>
        {time && (
          <Text as="div" size="sm" tone="muted" className="mt-1">
            {time}
          </Text>
        )}
      </div>
    </div>
  );
}

/**
 * Pagination Molecule (Sharp Shadow Page Buttons)
 */
export function Pagination({
  currentPage = 1,
  totalPages = 4,
  summaryText,
  onPageChange,
  className,
}) {
  const pages = Array.from({ length: totalPages }, (_, i) => i + 1);
  return (
    <div className={cn('flex flex-wrap items-center justify-between gap-3 pt-2', className)}>
      {summaryText && (
        <Text as="span" size="sm" tone="muted">
          {summaryText}
        </Text>
      )}
      <div className="flex items-center gap-1.5">
        {pages.map((p) => (
          <button
            key={p}
            type="button"
            onClick={() => onPageChange?.(p)}
            className={cn(
              'w-8 h-8 flex items-center justify-center text-[12px] font-semibold tabular-nums cursor-pointer transition-colors focus-shadow',
              p === currentPage
                ? 'bg-brand text-surface shadow-xs'
                : 'bg-canvas text-ink shadow-xs hover:bg-sky-soft hover:text-brand'
            )}
          >
            {p}
          </button>
        ))}
      </div>
    </div>
  );
}
