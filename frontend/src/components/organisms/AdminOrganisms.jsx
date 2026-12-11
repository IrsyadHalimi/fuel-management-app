import { useEffect } from 'react';
import { Bell, Menu, Plus, X } from 'lucide-react';
import { cn } from '../../utils/cn';
import { Button, Heading, Icon, Surface, TableRowsSkeleton, Text } from '../atoms';
import {
  ActivityItem,
  BrandLogo,
  NavItem,
  SearchInput,
  UserProfileCard,
} from '../molecules';

export function AdminSidebar({
  brandName = 'ClarityBase',
  groups = [],
  activeKey,
  onSelect,
  user,
  onBrandClick,
  mobileOpen = false,
  onCloseMobile,
}) {
  useEffect(() => {
    if (!mobileOpen) return;
    const handleKey = (e) => {
      if (e.key === 'Escape') onCloseMobile?.();
    };
    document.addEventListener('keydown', handleKey);
    return () => document.removeEventListener('keydown', handleKey);
  }, [mobileOpen, onCloseMobile]);

  const handleNavClick = (key) => {
    onSelect?.(key);
    onCloseMobile?.();
  };

  return (
    <>
      {/* Mobile/Tablet Backdrop */}
      {mobileOpen && (
        <div
          onClick={onCloseMobile}
          className="fixed inset-0 bg-ink/35 z-40 lg:hidden"
          aria-hidden="true"
        />
      )}

      <aside
        className={cn(
          'w-[240px] max-w-[85vw] shrink-0 bg-surface shadow-sidebar px-4 py-6 flex flex-col justify-between overflow-y-auto scrollbar-compact transition-transform duration-200',
          'fixed inset-y-0 left-0 z-50 lg:sticky lg:top-0 lg:h-screen lg:z-20 lg:translate-x-0',
          mobileOpen ? 'translate-x-0' : '-translate-x-full'
        )}
      >
        <div>
          <div className="px-3 py-1 flex items-center justify-between gap-2">
            <BrandLogo
              name={brandName}
              onClick={() => {
                onCloseMobile?.();
                onBrandClick?.();
              }}
            />
            <Button
              variant="ghost"
              size="icon"
              onClick={onCloseMobile}
              className="lg:hidden shrink-0"
              aria-label="Close sidebar"
            >
              <Icon as={X} size="sm" />
            </Button>
          </div>

          {groups.map((group) => (
            <div key={group.title} className="mt-6">
              <Text
                as="div"
                size="sm"
                weight="semibold"
                tone="muted"
                className="uppercase tracking-[0.05em] px-3 mb-2"
              >
                {group.title}
              </Text>
              <nav className="flex flex-col gap-1">
                {group.items.map((item) => (
                  <NavItem
                    key={item.key}
                    label={item.label}
                    icon={item.icon}
                    badge={item.badge}
                    showDot={item.showDot}
                    active={activeKey === item.key}
                    onClick={() => handleNavClick(item.key)}
                  />
                ))}
              </nav>
            </div>
          ))}
        </div>

        {user && (
          <div className="mt-6">
            <UserProfileCard
              initials={user.initials}
              name={user.name}
              role={user.role}
            />
          </div>
        )}
      </aside>
    </>
  );
}

export function AdminTopbar({
  searchSlot,
  searchValue,
  onSearchChange,
  searchPlaceholder = 'Search records, users, or IDs...',
  primaryActionLabel = 'New Record',
  onPrimaryAction,
  onNotificationClick,
  hasUnreadNotifications = false,
  onOpenMobileMenu,
}) {
  return (
    <header className="h-[68px] bg-surface shadow-xs px-4 sm:px-6 lg:px-8 flex items-center justify-between gap-3 shrink-0 sticky top-0 z-30">
      <div className="flex items-center gap-3 flex-1 min-w-0">
        {onOpenMobileMenu && (
          <Button
            variant="white"
            size="icon"
            onClick={onOpenMobileMenu}
            className="lg:hidden shrink-0"
            aria-label="Open sidebar navigation"
          >
            <Icon as={Menu} size="md" />
          </Button>
        )}

        {searchSlot || (
          <SearchInput
            value={searchValue}
            onChange={onSearchChange}
            placeholder={searchPlaceholder}
            className="w-full max-w-[340px] min-w-0 h-[38px]"
          />
        )}
      </div>

      <div className="flex items-center gap-2 sm:gap-3 shrink-0">
        <Button
          variant="white"
          size="icon"
          onClick={onNotificationClick}
          aria-label={hasUnreadNotifications ? 'Notifications (unread)' : 'Notifications'}
          className="relative"
        >
          <Icon as={Bell} size="sm" className="text-ink-secondary" />
          {hasUnreadNotifications && (
            <span
              aria-hidden="true"
              className="w-2 h-2 bg-danger absolute top-1.5 right-1.5 block"
            />
          )}
        </Button>
        <Button
          variant="primary"
          size="sm"
          onClick={onPrimaryAction}
          leftIcon={<Icon as={Plus} size="sm" />}
          className="px-3 sm:px-4"
          aria-label={primaryActionLabel}
        >
          <span className="hidden sm:inline">{primaryActionLabel}</span>
        </Button>
      </div>
    </header>
  );
}

/**
 * DataTable Organism (Responsive Borderless Shadow-Row Table)
 * Scrolls horizontally inside its own container on narrow screens so nothing clips or overlaps.
 */
export function DataTable({
  title,
  actionLabel,
  onAction,
  columns = [],
  data = [],
  rowKey = 'id',
  highlightFirst = true,
  loading = false,
  skeletonRows = 5,
  emptyText = 'No records found.',
  footer,
  className,
}) {
  return (
    <Surface elevation="sm" className={cn('p-4 sm:p-6 flex flex-col min-w-0', className)}>
      {(title || actionLabel) && (
        <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
          {title && <Heading as="h2" size="lg">{title}</Heading>}
          {actionLabel && (
            <button
              type="button"
              onClick={onAction}
              className="text-[12px] font-bold text-brand hover:underline cursor-pointer shrink-0"
            >
              {actionLabel}
            </button>
          )}
        </div>
      )}

      <div className="overflow-x-auto scrollbar-compact -mx-1 px-1">
        <table className="w-full min-w-[560px] border-separate border-spacing-y-2 border-spacing-x-0">
          <thead>
            <tr>
              {columns.map((col) => (
                <th
                  key={col.key}
                  className="text-left text-[12px] font-semibold uppercase tracking-[0.05em] text-ink-muted px-3.5 py-1.5 whitespace-nowrap"
                >
                  {col.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <TableRowsSkeleton columns={columns.length || 5} rows={skeletonRows} />
            ) : data.length === 0 ? (
              <tr>
                <td
                  colSpan={columns.length}
                  className="bg-canvas px-4 py-8 text-center text-[14px] text-ink-muted"
                >
                  {emptyText}
                </td>
              </tr>
            ) : (
              data.map((row, idx) => (
                <tr key={row[rowKey] ?? idx}>
                  {columns.map((col) => (
                    <td
                      key={col.key}
                      className={cn(
                        'px-3.5 py-3 text-[14px] text-ink whitespace-nowrap',
                        highlightFirst && idx === 0 ? 'bg-sky-tint' : 'bg-canvas'
                      )}
                    >
                      {col.render ? col.render(row[col.key], row) : row[col.key]}
                    </td>
                  ))}
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {footer && <div className="mt-3">{footer}</div>}
    </Surface>
  );
}

export function ActivityFeed({
  title = 'Activity Feed',
  subtitle = 'Today',
  items = [],
  className,
}) {
  return (
    <Surface elevation="sm" className={cn('p-4 sm:p-6 flex flex-col min-w-0', className)}>
      <div className="flex items-center justify-between gap-2 mb-4">
        <Heading as="h2" size="lg">
          {title}
        </Heading>
        {subtitle && (
          <Text as="span" size="sm" tone="muted">
            {subtitle}
          </Text>
        )}
      </div>

      <div className="flex flex-col gap-3">
        {items.map((item, idx) => (
          <ActivityItem
            key={item.id ?? idx}
            icon={item.icon}
            title={item.title}
            description={item.description}
            time={item.time}
          />
        ))}
      </div>
    </Surface>
  );
}
