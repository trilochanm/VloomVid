"use client";

import Link from "next/link";
import { TrelonLogo } from "../../components/brand/TrelonLogo";
import { ThemeToggle } from "../../components/ThemeToggle";
import { usePathname, useRouter } from "next/navigation";
import { Suspense } from "react";
import { clearAuthToken } from "../useAuthSession";

function AdminNavHeader() {
  const pathname = usePathname();
  const router = useRouter();

  if (pathname === "/admin/login") {
    return null;
  }

  const handleLogout = () => {
    clearAuthToken();
    router.push("/admin/login");
  };

  const navItems = [
    { label: "Overview", href: "/admin", exact: true },
    { label: "Users", href: "/admin/users", exact: false },
    { label: "Jobs", href: "/admin/jobs", exact: false },
    { label: "Models", href: "/admin/models", exact: false },
    { label: "Billing", href: "/admin/billing", exact: false },
    { label: "Audit Logs", href: "/admin/audit-logs", exact: false },
  ];

  return (
    <header className="border-b border-slate-800 bg-slate-950/90 backdrop-blur sticky top-0 z-50">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="flex items-center justify-between h-16">
          {/* Left: Branding & Portal Badge */}
          <div className="flex items-center gap-4">
            <Link
              href="/admin"
              className="flex items-center hover:opacity-90 transition"
            >
              <TrelonLogo className="h-6 w-auto" />
            </Link>
            <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold bg-violet-950 text-violet-300 border border-violet-800/60">
              ADMIN PORTAL
            </span>
          </div>

          {/* Middle: Navigation Links */}
          <nav className="hidden md:flex items-center gap-1">
            {navItems.map((item) => {
              const isActive = item.exact
                ? pathname === item.href
                : pathname.startsWith(item.href);

              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`px-3.5 py-2 rounded-lg text-sm font-medium transition ${
                    isActive
                      ? "admin-nav-active bg-slate-800 text-white shadow-sm font-semibold border border-white/10"
                      : "text-slate-300 hover:text-white hover:bg-slate-800/60"
                  }`}
                >
                  {item.label}
                </Link>
              );
            })}
          </nav>

          {/* Right: Quick actions & Logout */}
          <div className="flex items-center gap-2.5 sm:gap-3">
            <ThemeToggle />
            <Link
              href="/dashboard"
              className="hidden sm:inline-flex text-xs font-medium text-slate-300 hover:text-white px-3 py-1.5 rounded-md border border-slate-700 hover:border-slate-500 transition"
              title="Switch to customer dashboard"
            >
              Customer App →
            </Link>
            <button
              type="button"
              onClick={handleLogout}
              className="inline-flex items-center justify-center text-xs font-semibold text-rose-300 bg-rose-950/40 hover:bg-rose-900/50 border border-rose-800/50 px-3 py-1.5 rounded-md transition shadow-sm"
            >
              Sign Out
            </button>
          </div>
        </div>
      </div>

      {/* Mobile Navigation Sub-bar */}
      <div className="md:hidden border-t border-slate-800/80 bg-slate-950 px-4 py-2 flex items-center gap-2 overflow-x-auto">
        {navItems.map((item) => {
          const isActive = item.exact
            ? pathname === item.href
            : pathname.startsWith(item.href);

          return (
            <Link
              key={item.href}
              href={item.href}
              className={`px-3 py-1.5 rounded-md text-xs font-medium whitespace-nowrap transition ${
                isActive
                  ? "admin-nav-active bg-slate-800 text-white font-semibold border border-white/10"
                  : "text-slate-300 hover:text-white"
              }`}
            >
              {item.label}
            </Link>
          );
        })}
      </div>
    </header>
  );
}

export default function AdminLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <div className="min-h-screen bg-slate-900 text-slate-100 flex flex-col">
      <Suspense fallback={<div className="h-16 bg-slate-950 border-b border-slate-800" />}>
        <AdminNavHeader />
      </Suspense>

      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <Suspense fallback={<div className="p-8 text-slate-500 animate-pulse">Loading admin workspace...</div>}>
          {children}
        </Suspense>
      </main>

      <footer className="border-t border-slate-800/60 bg-slate-950 py-4 text-center text-xs text-slate-500">
        TRELON Administration Engine • Authorized Administrators Only • All Actions Audited
      </footer>
    </div>
  );
}
