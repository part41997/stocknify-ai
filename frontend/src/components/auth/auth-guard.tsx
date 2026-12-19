"use client";

import { usePathname, useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";

import { useAuth } from "@/components/auth/auth-provider";
import { AppShell } from "@/components/layout/app-shell";
import { LoadingState } from "@/components/states/loading-state";

export function AuthGuard({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { ready, authenticated } = useAuth();
  const isLogin = pathname === "/login";

  useEffect(() => {
    if (!ready) {
      return;
    }
    if (!authenticated && !isLogin) {
      router.replace("/login");
    }
    if (authenticated && isLogin) {
      router.replace("/");
    }
  }, [authenticated, isLogin, ready, router]);

  if (isLogin) {
    return <>{children}</>;
  }

  if (!ready) {
    return (
      <div className="flex min-h-screen items-center justify-center px-4">
        <LoadingState label="Checking session…" />
      </div>
    );
  }

  if (!authenticated) {
    return (
      <div className="flex min-h-screen items-center justify-center px-4">
        <LoadingState label="Redirecting to sign in…" />
      </div>
    );
  }

  return <AppShell>{children}</AppShell>;
}
