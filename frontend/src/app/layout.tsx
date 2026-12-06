import type { Metadata } from "next";
import "./globals.css";
import { AppShell } from "@/components/app-shell";
import { StudyProvider } from "@/components/study-provider";
import { AuthProvider } from "@/lib/auth-context";

export const metadata: Metadata = {
  title: "TrialBridge",
  description:
    "Research-support prototype for clinical trial discovery and synthetic recruitment workflows.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className="h-full">
      <body className="min-h-full bg-slate-50 text-slate-950 antialiased">
        <AuthProvider>
          <StudyProvider>
            <AppShell>{children}</AppShell>
          </StudyProvider>
        </AuthProvider>
      </body>
    </html>
  );
}
