/**
 * AdminTemplate — Responsive page-level layout shell for Template 1 Fixed Sidebar Admin.
 * - Desktop (lg+): fixed/sticky 240px left sidebar + flexible main column.
 * - Mobile/Tablet (<lg): sidebar behaves as a slide-over drawer controlled via topbar toggle.
 * - Uses overflow-x-clip + min-w-0 so tables and cards never push viewport width.
 */
export function AdminTemplate({ sidebar, topbar, pageHeader, children }) {
  return (
    <div className="min-h-screen bg-canvas flex overflow-x-clip">
      {sidebar}
      <div className="flex-1 min-w-0 flex flex-col">
        {topbar}
        <main className="flex-1 min-w-0 p-4 sm:p-6 lg:p-8 flex flex-col gap-5 sm:gap-6 max-w-[1440px] w-full">
          {pageHeader}
          {children}
        </main>
      </div>
    </div>
  );
}
