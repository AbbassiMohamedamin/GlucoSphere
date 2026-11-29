import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { useQueryClient } from "@tanstack/react-query";

import { api, tokens } from "@/api/client";
import type { Role, TokenResponse, User } from "@/api/types";

interface AuthValue {
  user: User | null;
  loading: boolean;
  signIn: (email: string, password: string) => Promise<void>;
  signUp: (input: SignUpInput) => Promise<void>;
  signOut: () => void;
  hasRole: (...roles: Role[]) => boolean;
}

export interface SignUpInput {
  email: string;
  password: string;
  first_name: string;
  last_name: string;
  accepted_terms: boolean;
}

const AuthContext = createContext<AuthValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const queryClient = useQueryClient();

  // Restore the session on first load: a stored token is only meaningful if
  // the API still accepts it, so we ask rather than trust it.
  useEffect(() => {
    let cancelled = false;
    (async () => {
      if (!tokens.access) {
        setLoading(false);
        return;
      }
      try {
        const me = await api.get<User>("/auth/me");
        if (!cancelled) setUser(me);
      } catch {
        tokens.clear();
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const finish = useCallback(async (response: TokenResponse) => {
    tokens.set(response.access_token, response.refresh_token);
    setUser(await api.get<User>("/auth/me"));
  }, []);

  const signIn = useCallback(
    async (email: string, password: string) => {
      const response = await api.post<TokenResponse>(
        "/auth/login",
        { email, password },
        { anonymous: true },
      );
      await finish(response);
    },
    [finish],
  );

  const signUp = useCallback(
    async (input: SignUpInput) => {
      const response = await api.post<TokenResponse>("/auth/register", input, {
        anonymous: true,
      });
      await finish(response);
    },
    [finish],
  );

  const signOut = useCallback(() => {
    // Fire and forget: the local session ends either way, and a failed revoke
    // must not leave the user stuck on a page they think they left.
    void api.post("/auth/logout").catch(() => undefined);
    tokens.clear();
    setUser(null);
    queryClient.clear();
  }, [queryClient]);

  const value = useMemo<AuthValue>(
    () => ({
      user,
      loading,
      signIn,
      signUp,
      signOut,
      hasRole: (...roles: Role[]) => Boolean(user && roles.includes(user.role)),
    }),
    [user, loading, signIn, signUp, signOut],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside <AuthProvider>");
  return context;
}
