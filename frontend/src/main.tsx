import React from "react";
import ReactDOM from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AppThemeProvider } from "@/contexts/ThemeContext";
import AppRoutes from "@/routes";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
      staleTime: 60_000,
      gcTime: 300_000,
    },
  },
});

function showBootError(err: unknown) {
  const message = err instanceof Error ? `${err.name}: ${err.message}\n${err.stack || ""}` : String(err);
  const root = document.getElementById("root");
  if (root) {
    root.innerHTML = `<pre style="white-space:pre-wrap;padding:24px;font:14px/1.4 ui-monospace,monospace;color:#b91c1c;background:#fef2f2">${message.replace(/</g, "&lt;")}</pre>`;
  }
  console.error(err);
}

window.addEventListener("error", (e) => showBootError(e.error || e.message));
window.addEventListener("unhandledrejection", (e) => showBootError(e.reason));

try {
  ReactDOM.createRoot(document.getElementById("root")!).render(
    <React.StrictMode>
      <QueryClientProvider client={queryClient}>
        <AppThemeProvider>
          <AppRoutes />
        </AppThemeProvider>
      </QueryClientProvider>
    </React.StrictMode>,
  );
} catch (err) {
  showBootError(err);
}
