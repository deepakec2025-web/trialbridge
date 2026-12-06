import type { ReactNode } from "react";
import { render } from "@testing-library/react";
import { StudyProvider } from "@/components/study-provider";

export function renderWithStudy(children: ReactNode) {
  return render(<StudyProvider>{children}</StudyProvider>);
}

export function jsonResponse(value: unknown, status = 200) {
  return new Response(JSON.stringify(value), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}
