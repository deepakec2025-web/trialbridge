"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { usePathname, useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api-client";
import type { AuthUser } from "@/lib/types";

type AuthContextValue = {
  user: AuthUser | null;
  loading: boolean;
  restricted: boolean;
  refresh: () => Promise<void>;
  logout: () => Promise<void>;
};

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({
  children,
  initialUser,
}: {
  children: ReactNode;
  initialUser?: AuthUser;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const [user, setUser] = useState<AuthUser | null>(initialUser ?? null);
  const [loading, setLoading] = useState(!initialUser);
  const [restricted, setRestricted] = useState(false);

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      setUser(await api.auth.me());
      setRestricted(false);
    } catch (caught) {
      setUser(null);
      const isRestricted = caught instanceof ApiError && caught.status === 403;
      setRestricted(isRestricted);
      if (!isRestricted && pathname !== "/login") {
        const destination = encodeURIComponent(pathname);
        router.replace(`/login?returnTo=${destination}`);
      }
    } finally {
      setLoading(false);
    }
  }, [pathname, router]);

  useEffect(() => {
    if (!initialUser) queueMicrotask(() => void refresh());
  }, [initialUser, refresh]);

  const logout = useCallback(async () => {
    await api.auth.logout();
    setUser(null);
    router.replace("/login");
  }, [router]);

  const value = useMemo(
    () => ({ user, loading, restricted, refresh, logout }),
    [loading, logout, refresh, restricted, user],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used within AuthProvider");
  return value;
}
