import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AppShell } from "@/components/app-shell";
import { AuthProvider } from "@/lib/auth-context";
import LoginPage from "@/app/login/page";
import UserManagementPage from "@/app/admin/users/page";
import AuditPage from "@/app/admin/audit/page";
import { renderWithStudy, jsonResponse } from "@/test/helpers";
import type { AuthUser } from "@/lib/types";

const replace = vi.fn();
vi.mock("next/navigation", () => ({
  usePathname: () => "/",
  useRouter: () => ({ replace }),
}));

const admin: AuthUser = {
  id: 1,
  email: "admin@example.test",
  display_name: "Admin User",
  provider: "google",
  role: "ADMIN",
  account_status: "ACTIVE",
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
};

function shell(user: AuthUser) {
  return (
    <AuthProvider initialUser={user}>
      <AppShell><div>Protected content</div></AppShell>
    </AuthProvider>
  );
}

describe("authentication interface", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    replace.mockClear();
  });

  it("renders Google Sign-In without a password form", () => {
    renderWithStudy(<LoginPage />);
    expect(screen.getByRole("heading", { name: "Sign in to TrialBridge" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /continue with google/i })).toHaveAttribute(
      "href",
      expect.stringContaining("/api/auth/google/login"),
    );
    expect(screen.queryByLabelText(/password/i)).not.toBeInTheDocument();
    expect(screen.getByText(/synthetic-data notice/i)).toBeInTheDocument();
  });

  it("shows role-specific navigation and authenticated profile", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(jsonResponse({ status: "ok" }));
    renderWithStudy(shell({ ...admin, role: "RESEARCHER", display_name: "Research User" }));
    expect(screen.getByText("Research User")).toBeInTheDocument();
    expect(screen.getByText("RESEARCHER")).toBeInTheDocument();
    expect(screen.getByText("Synthetic Patient Lab")).toBeInTheDocument();
    expect(screen.queryByText("User Management")).not.toBeInTheDocument();
    await waitFor(() => expect(screen.getByText("Backend connected")).toBeInTheDocument());
  });

  it("redirects an unauthenticated application to the login page", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      jsonResponse({ detail: { message: "Sign in is required." } }, 401),
    );
    renderWithStudy(<AuthProvider><AppShell>Private</AppShell></AuthProvider>);
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/login?returnTo=%2F"));
  });

  it("shows an access-restricted screen for a suspended account", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      jsonResponse({ detail: { code: "account_restricted" } }, 403),
    );
    renderWithStudy(<AuthProvider><AppShell>Private</AppShell></AuthProvider>);
    expect(await screen.findByText("Access restricted")).toBeInTheDocument();
    expect(replace).not.toHaveBeenCalled();
  });

  it("updates a team member after administrator confirmation", async () => {
    const member = {
      ...admin,
      id: 2,
      email: "pending@example.test",
      display_name: "Pending User",
      role: "VIEWER" as const,
      account_status: "PENDING" as const,
    };
    vi.spyOn(window, "confirm").mockReturnValue(true);
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      if (init?.method === "PATCH") {
        return jsonResponse({ ...member, account_status: "ACTIVE" });
      }
      return jsonResponse([admin, member]);
    });
    const user = userEvent.setup();
    renderWithStudy(
      <AuthProvider initialUser={admin}><UserManagementPage /></AuthProvider>,
    );
    const status = await screen.findByLabelText(`Status for ${member.email}`);
    await user.selectOptions(status, "ACTIVE");
    await waitFor(() => expect(status).toHaveValue("ACTIVE"));
    expect(window.confirm).toHaveBeenCalled();
  });

  it("displays actor, outcome, and correlation details in audit history", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      jsonResponse({
        items: [{
          id: 8,
          actor: { id: 1, email: "admin@example.test", display_name: "Admin User" },
          action: "user.status_change",
          resource_type: "USER",
          resource_id: "2",
          outcome: "SUCCESS",
          timestamp: "2026-01-01T00:00:00Z",
          correlation_id: "corr-123",
          safe_metadata: {},
        }],
        page: 1,
        page_size: 50,
        total: 1,
      }),
    );
    renderWithStudy(<AuthProvider initialUser={admin}><AuditPage /></AuthProvider>);
    expect(await screen.findByText("user.status_change")).toBeInTheDocument();
    expect(screen.getByText("corr-123")).toBeInTheDocument();
    expect(screen.getByText("SUCCESS")).toBeInTheDocument();
  });

  it("signs out through the server-managed session endpoint", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(null, { status: 204 }));
    const user = userEvent.setup();
    renderWithStudy(shell(admin));
    await user.click(screen.getByRole("button", { expanded: false }));
    await user.click(screen.getByRole("button", { name: "Sign out" }));
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/login"));
    expect(globalThis.fetch).toHaveBeenCalledWith(
      expect.stringContaining("/api/auth/logout"),
      expect.objectContaining({ method: "POST", credentials: "same-origin" }),
    );
  });
});
