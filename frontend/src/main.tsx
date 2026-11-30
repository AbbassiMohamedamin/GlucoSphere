import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, HashRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

import { AuthProvider } from "@/app/auth";
import { AppRoutes } from "@/app/router";
import { ApiError } from "@/api/client";
import "./index.css";
import "./opening-scene.css";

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
    const sequence = splash?.querySelector(".gs-opening-scene");
    let active = true;
    function reveal() {
      if (!active) return;
      document.getElementById("root")?.removeAttribute("inert");
      splash?.remove();
    }
    async function play() {
      if (!sequence || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return reveal();
      try {
        await Promise.all(Array.from(sequence.querySelectorAll("img"), image => image.decode()));
        if (!active) return;
        sequence.classList.add("gs-playing");
        await sequence.getAnimations?.()[0]?.finished;
      } finally {
        reveal();
      }
    }
    void play().catch(reveal);
    return () => { active = false; };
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
