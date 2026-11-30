import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, HashRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

import { AuthProvider } from "@/app/auth";
import { AppRoutes } from "@/app/router";
import { ApiError } from "@/api/client";
import "./index.css";
import "./opening-scene.css";
import { playRescue } from "./rescue-film";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      refetchOnWindowFocus: false,
      // A 401 or 403 will not become a 200 on retry; only retry transient
      // failures, and only once.
      retry: (failureCount, error) => {
        if (error instanceof ApiError && error.status < 500) return false;
        return failureCount < 1;
      },
    },
  },
});

const Router = import.meta.env.MODE === "github-pages" ? HashRouter : BrowserRouter;

function OpeningSequence() {
  React.useEffect(() => {
    const splash = document.getElementById("gs-opening");
    const canvas = splash?.querySelector("canvas");
    function reveal() {
      document.getElementById("root")?.removeAttribute("inert");
      splash?.remove();
    }
    const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
    if (!canvas || motion.matches) return reveal();
    const stop = playRescue(canvas, reveal);
    motion.addEventListener("change", reveal);
    return () => {
      stop();
      motion.removeEventListener("change", reveal);
    };
  }, []);
  return null;
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <OpeningSequence />
    <QueryClientProvider client={queryClient}>
      <Router>
        <AuthProvider>
          <AppRoutes />
        </AuthProvider>
      </Router>
    </QueryClientProvider>
  </React.StrictMode>,
);
