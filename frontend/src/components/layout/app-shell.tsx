"use client";

import {
  Activity,
  BarChart3,
  Bookmark,
  CandlestickChart,
  History,
  LayoutDashboard,
  Menu,
  Newspaper,
  Search,
  Settings,
  Sparkles,
  Timer,
  X,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState, type ReactNode } from "react";

import { useAuth } from "@/components/auth/auth-provider";
import { ThemeToggle } from "@/components/theme/theme-toggle";
import { Button } from "@/components/ui/button";
import { useDemoFixtures } from "@/lib/demo";
import { DEMO_BANNER } from "@/lib/fixtures/demo";
import { cn } from "@/lib/utils";

const NAV_ITEMS = [
  { href: "/", label: "Dashboard", icon: LayoutDashboard },
  { href: "/search", label: "Stock Search", icon: Search },
  { href: "/research", label: "Stock Research", icon: CandlestickChart },
  { href: "/predictions", label: "AI Predictions", icon: Sparkles },
  { href: "/news", label: "News & Sentiment", icon: Newspaper },
  { href: "/technical", label: "Technical Analysis", icon: Activity },
  { href: "/watchlist", label: "Watchlist", icon: Bookmark },
  { href: "/history", label: "Prediction History", icon: History },
  { href: "/performance", label: "Model Performance", icon: BarChart3 },
  { href: "/scheduler", label: "Scheduler", icon: Timer },
  { href: "/settings", label: "Settings", icon: Settings },
];

function isActive(pathname: string, href: string) {
  if (href === "/") {
    return pathname === "/";
  }
  return pathname === href || pathname.startsWith(`${href}/`) || (href === "/research" && pathname.startsWith("/stocks/"));
}

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const demo = useDemoFixtures();
  const { username, logout } = useAuth();

  return (
    <div className="min-h-screen bg-background lg:grid lg:grid-cols-[240px_1fr]">
      <aside className="hidden border-r border-sidebar-border bg-sidebar lg:flex lg:flex-col">
        <Brand />
        <Nav pathname={pathname} />
        <div className="mt-auto space-y-2 border-t border-sidebar-border px-4 py-3">
          <p className="truncate text-xs text-muted-foreground">{username ?? "Signed in"}</p>
          <ThemeToggle />
          <Button className="w-full" variant="outline" size="sm" onClick={() => void logout()}>
            Sign out
          </Button>
        </div>
      </aside>

      <div className="flex min-h-screen flex-col">
        <header className="sticky top-0 z-20 flex items-center justify-between border-b bg-background/95 px-4 py-3 backdrop-blur lg:hidden">
          <Brand compact />
          <div className="flex items-center gap-2">
            <ThemeToggle compact />
            <Button variant="outline" size="icon" onClick={() => setOpen((value) => !value)} aria-label="Toggle navigation">
              {open ? <X /> : <Menu />}
            </Button>
          </div>
        </header>
        {open ? (
          <div className="border-b bg-sidebar px-3 py-3 lg:hidden">
            <Nav pathname={pathname} onNavigate={() => setOpen(false)} />
            <Button className="mt-2 w-full" variant="outline" size="sm" onClick={() => void logout()}>
              Sign out
            </Button>
          </div>
        ) : null}
        {demo ? (
          <div className="border-b border-primary/30 bg-primary/10 px-4 py-2 text-sm text-primary">{DEMO_BANNER}</div>
        ) : null}
        <main className="flex-1 px-4 py-5 sm:px-6 lg:px-8">{children}</main>
      </div>
    </div>
  );
}

function Brand({ compact = false }: { compact?: boolean }) {
  return (
    <Link href="/" className={cn("flex items-center gap-2 px-4 py-4", compact && "px-0 py-0")}>
      <span className="inline-flex size-8 items-center justify-center rounded-md bg-primary text-xs font-semibold text-primary-foreground">
        SA
      </span>
      <span>
        <span className="block text-sm font-semibold tracking-tight">Stocknify AI</span>
        {!compact ? <span className="block text-xs text-muted-foreground">NSE / BSE research desk</span> : null}
      </span>
    </Link>
  );
}

function Nav({ pathname, onNavigate }: { pathname: string; onNavigate?: () => void }) {
  return (
    <nav className="flex flex-1 flex-col gap-1 px-3 pb-4">
      {NAV_ITEMS.map((item) => {
        const Icon = item.icon;
        const active = isActive(pathname, item.href);
        return (
          <Link
            key={item.href}
            href={item.href}
            onClick={onNavigate}
            className={cn(
              "flex items-center gap-2 rounded-md px-3 py-2 text-sm text-muted-foreground hover:bg-sidebar-accent hover:text-foreground",
              active && "bg-sidebar-accent text-foreground",
            )}
          >
            <Icon className="size-4" />
            {item.label}
          </Link>
        );
      })}
    </nav>
  );
}
