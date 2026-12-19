import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import { Suspense } from "react";

import { AuthGuard } from "@/components/auth/auth-guard";
import { AuthProvider } from "@/components/auth/auth-provider";
import { LoadingState } from "@/components/states/loading-state";
import { cn } from "@/lib/utils";

import "./globals.css";

const geist = Geist({ subsets: ["latin"], variable: "--font-sans" });
const geistMono = Geist_Mono({ subsets: ["latin"], variable: "--font-mono" });

export const metadata: Metadata = {
  title: "Stocknify AI",
  description: "Personal AI stock research and prediction for Indian NSE/BSE equities.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={cn("dark font-sans", geist.variable, geistMono.variable)}>
      <body>
        <Suspense
          fallback={
            <div className="flex min-h-screen items-center justify-center bg-background px-4">
              <LoadingState label="Loading Stocknify AI…" />
            </div>
          }
        >
          <AuthProvider>
            <AuthGuard>{children}</AuthGuard>
          </AuthProvider>
        </Suspense>
      </body>
    </html>
  );
}
