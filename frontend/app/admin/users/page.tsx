"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { clearAuthToken, useAuthSession } from "../../useAuthSession";
import { AdminUserSummary, fetchAdminUsers } from "../adminApi";

const PAGE_SIZE = 20;

export default function AdminUsersPage() {
  const router = useRouter();
  const { token, loading: authLoading } = useAuthSession();

  const [users, setUsers] = useState<AdminUserSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState("");

  // Filters
  const [search, setSearch] = useState("");
  const [appliedSearch, setAppliedSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");

  const loadUsers = useCallback(
    async (jwt: string, currentOffset: number, s: string, r: string, st: string) => {
      setLoading(true);
      setErrorMessage("");

      try {
        const data = await fetchAdminUsers(jwt, {
          limit: PAGE_SIZE,
          offset: currentOffset,
          search: s.trim() || undefined,
          role: r || undefined,
          account_status: st || undefined,
        });

        setUsers(data.items);
        setTotal(data.total);
      } catch (err: unknown) {
        const apiErr = err as { status?: number; message?: string };
        if (apiErr.status === 401) {
          clearAuthToken();
          router.push("/admin/login");
          return;
        }
        setErrorMessage(apiErr.message || "Failed to load user directory.");
      } finally {
        setLoading(false);
      }
    },
    [router]
  );

  useEffect(() => {
    if (authLoading) return;
    if (!token) {
      router.push("/admin/login");
      return;
    }
    queueMicrotask(() => {
      void loadUsers(token, offset, appliedSearch, roleFilter, statusFilter);
    });
  }, [token, authLoading, router, offset, appliedSearch, roleFilter, statusFilter, loadUsers]);

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setOffset(0);
    setAppliedSearch(search);
  };

  const handleClearFilters = () => {
    setSearch("");
    setAppliedSearch("");
    setRoleFilter("");
    setStatusFilter("");
    setOffset(0);
  };

  const totalPages = Math.ceil(total / PAGE_SIZE) || 1;
  const currentPage = Math.floor(offset / PAGE_SIZE) + 1;

  const getRoleBadge = (role: string) => {
    switch (role) {
      case "superadmin":
        return "bg-amber-950/80 text-amber-300 border-amber-700/80";
      case "admin":
        return "bg-violet-950/80 text-violet-300 border-violet-700/80";
      default:
        return "bg-slate-800 text-slate-300 border-slate-700";
    }
  };

  const getStatusBadge = (status: string, isActive: boolean) => {
    if (status === "suspended") {
      return "bg-rose-950/80 text-rose-300 border-rose-800";
    }
    if (status === "deleted") {
      return "bg-red-950/90 text-red-400 border-red-900 line-through";
    }
    if (status === "deactivated" || !isActive) {
      return "bg-slate-800 text-slate-400 border-slate-700";
    }
    return "bg-emerald-950/80 text-emerald-300 border-emerald-800";
  };

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <Link href="/admin" className="text-xs text-slate-400 hover:text-slate-200 transition">
              Overview
            </Link>
            <span className="text-slate-600">/</span>
            <span className="text-xs text-slate-200">Users</span>
          </div>
          <h1 className="text-2xl font-bold tracking-tight text-white mt-1">User Directory</h1>
          <p className="text-sm text-slate-400 mt-0.5">
            Search, filter, and inspect registered user accounts and their security standing.
          </p>
        </div>

        <div className="text-xs text-slate-400 bg-slate-950 px-3 py-2 rounded-xl border border-slate-800 self-start sm:self-auto">
          Total matched: <strong className="text-white">{total}</strong>
        </div>
      </div>

      {/* Filter and Search Bar */}
      <div className="p-4 bg-slate-950 rounded-2xl border border-slate-800 shadow-sm flex flex-col md:flex-row gap-4 items-stretch md:items-center justify-between">
        {/* Search Form */}
        <form onSubmit={handleSearchSubmit} className="flex-1 flex gap-2">
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by email..."
            className="flex-1 rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2 text-sm text-white placeholder-slate-500 focus:outline-none focus:border-violet-500 focus:ring-1 focus:ring-violet-500"
          />
          <button
            type="submit"
            className="px-4 py-2 bg-violet-600 hover:bg-violet-500 text-white rounded-xl text-xs font-semibold shadow-sm transition"
          >
            Search
          </button>
        </form>

        {/* Dropdown Filters */}
        <div className="flex flex-wrap items-center gap-2.5">
          <select
            value={roleFilter}
            onChange={(e) => {
              setRoleFilter(e.target.value);
              setOffset(0);
            }}
            className="rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-xs font-medium text-slate-200 focus:outline-none focus:border-violet-500"
          >
            <option value="">All Roles</option>
            <option value="customer">Customers</option>
            <option value="admin">Admins</option>
            <option value="superadmin">Superadmins</option>
          </select>

          <select
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setOffset(0);
            }}
            className="rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-xs font-medium text-slate-200 focus:outline-none focus:border-violet-500"
          >
            <option value="">All Statuses</option>
            <option value="active">Active</option>
            <option value="suspended">Suspended</option>
            <option value="deactivated">Deactivated</option>
            <option value="deleted">Deleted</option>
          </select>

          {(appliedSearch || roleFilter || statusFilter) && (
            <button
              type="button"
              onClick={handleClearFilters}
              className="text-xs text-rose-400 hover:text-rose-300 underline underline-offset-2 px-1"
            >
              Reset
            </button>
          )}
        </div>
      </div>

      {/* Error Alert */}
      {errorMessage && (
        <div className="p-4 bg-rose-950/40 border border-rose-800 text-rose-200 rounded-2xl text-sm flex items-center justify-between">
          <span>{errorMessage}</span>
          {token && (
            <button
              onClick={() => void loadUsers(token, offset, appliedSearch, roleFilter, statusFilter)}
              className="text-xs font-semibold text-white underline ml-4"
            >
              Retry
            </button>
          )}
        </div>
      )}

      {/* Table Container */}
      <div className="bg-slate-950 rounded-2xl border border-slate-800 shadow-md overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-900/80 border-b border-slate-800 text-xs font-semibold text-slate-400 uppercase tracking-wider">
              <tr>
                <th className="px-5 py-3.5">User / Email</th>
                <th className="px-5 py-3.5">Role</th>
                <th className="px-5 py-3.5">Status</th>
                <th className="px-5 py-3.5">Auth Type</th>
                <th className="px-5 py-3.5">Registered</th>
                <th className="px-5 py-3.5 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {loading && users.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-5 py-12 text-center text-slate-500">
                    <div className="flex flex-col items-center justify-center gap-2">
                      <span className="h-6 w-6 border-2 border-violet-500/20 border-t-violet-500 rounded-full animate-spin" />
                      <span>Loading user records...</span>
                    </div>
                  </td>
                </tr>
              ) : users.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-5 py-12 text-center text-slate-500">
                    <p className="font-semibold text-slate-400">No user accounts found</p>
                    <p className="text-xs text-slate-500 mt-1">
                      {appliedSearch || roleFilter || statusFilter
                        ? "Try adjusting or clearing your filters."
                        : "There are currently no user accounts in the database."}
                    </p>
                  </td>
                </tr>
              ) : (
                users.map((u) => (
                  <tr key={u.id} className="hover:bg-slate-900/40 transition">
                    <td className="px-5 py-4">
                      <div className="font-medium text-white">{u.email}</div>
                      <div className="text-xs font-mono text-slate-400 mt-0.5 truncate max-w-xs">{u.id}</div>
                    </td>
                    <td className="px-5 py-4">
                      <span
                        className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold border ${getRoleBadge(
                          u.role
                        )}`}
                      >
                        {u.role.toUpperCase()}
                      </span>
                    </td>
                    <td className="px-5 py-4">
                      <div>
                        <span
                          className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold border ${getStatusBadge(
                            u.account_status,
                            u.is_active
                          )}`}
                        >
                          {u.account_status.toUpperCase()}
                        </span>
                        {u.suspension_reason && (
                          <div className="text-xs text-rose-400/80 mt-1 max-w-xs truncate" title={u.suspension_reason}>
                            Reason: {u.suspension_reason}
                          </div>
                        )}
                      </div>
                    </td>
                    <td className="px-5 py-4 text-xs text-slate-400">
                      <div className="flex flex-wrap gap-1.5 items-center">
                        {u.has_password && (
                          <span className="px-2 py-0.5 rounded bg-slate-800 text-slate-300 font-medium">
                            Password
                          </span>
                        )}
                        {u.oauth_providers.map((prov) => (
                          <span
                            key={prov}
                            className="px-2 py-0.5 rounded bg-violet-950/60 text-violet-300 border border-violet-800/40 font-medium capitalize"
                          >
                            {prov}
                          </span>
                        ))}
                        {!u.has_password && u.oauth_providers.length === 0 && (
                          <span className="text-slate-500">None</span>
                        )}
                      </div>
                    </td>
                    <td className="px-5 py-4 text-xs text-slate-400 whitespace-nowrap">
                      {new Date(u.created_at).toLocaleDateString(undefined, {
                        year: "numeric",
                        month: "short",
                        day: "numeric",
                      })}
                    </td>
                    <td className="px-5 py-4 text-right whitespace-nowrap">
                      <Link
                        href={`/admin/users/${encodeURIComponent(u.id)}`}
                        className="text-xs font-semibold text-violet-400 hover:text-violet-300 hover:underline transition"
                      >
                        View Details →
                      </Link>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination Footer */}
        {total > 0 && (
          <div className="px-5 py-3.5 bg-slate-900/60 border-t border-slate-800 flex items-center justify-between text-xs text-slate-400">
            <div>
              Page <strong className="text-white">{currentPage}</strong> of{" "}
              <strong className="text-white">{totalPages}</strong>
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={offset === 0 || loading}
                onClick={() => setOffset((prev) => Math.max(0, prev - PAGE_SIZE))}
                className="px-3 py-1.5 rounded-lg border border-slate-700 bg-slate-800 text-slate-200 hover:bg-slate-700 disabled:opacity-40 disabled:cursor-not-allowed transition"
              >
                ← Previous
              </button>
              <button
                type="button"
                disabled={offset + PAGE_SIZE >= total || loading}
                onClick={() => setOffset((prev) => prev + PAGE_SIZE)}
                className="px-3 py-1.5 rounded-lg border border-slate-700 bg-slate-800 text-slate-200 hover:bg-slate-700 disabled:opacity-40 disabled:cursor-not-allowed transition"
              >
                Next →
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
