"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api } from "@/lib/api";

export type User = { id: number; email: string; name: string; role: string; email_verified?: boolean; mfa_enabled?: boolean } | null;
type Ctx = {
  lottery: string;
  setLottery: (s: string) => void;
  last: number | null;
  setLast: (n: number | null) => void;
  user: User | undefined;
  refreshUser: () => Promise<void>;
};

const LabCtx = createContext<Ctx | null>(null);

export function LabProvider({ children }: { children: React.ReactNode }) {
  const [lottery, setLottery] = useState("lotofacil");
  const [last, setLast] = useState<number | null>(null);
  const [user, setUser] = useState<User | undefined>(undefined);
  const refreshUser = useCallback(async () => {
    try {
      setUser(await api<NonNullable<User>>("/auth/me"));
    } catch {
      setUser(null);
    }
  }, []);
  useEffect(() => {
    refreshUser();
  }, [refreshUser]);
  return <LabCtx.Provider value={{ lottery, setLottery, last, setLast, user, refreshUser }}>{children}</LabCtx.Provider>;
}

export function useLab() {
  const c = useContext(LabCtx);
  if (!c) throw new Error("useLab fora do LabProvider");
  return c;
}

export function useApi<T>(path: string | null) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<{ status: number; message: string; code?: string } | null>(null);
  const [loading, setLoading] = useState(false);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (!path) return;
    let alive = true;
    setLoading(true);
    setError(null);
    api<T>(path)
      .then((d) => alive && setData(d))
      .catch((e) => alive && (setData(null), setError({ status: e.status ?? 0, message: e.message, code: e.code })))
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
  }, [path, tick]);
  return { data, error, loading, reload: () => setTick((t) => t + 1) };
}

export function qs(params: Record<string, string | number | null | undefined>) {
  const p = Object.entries(params).filter(([, v]) => v !== null && v !== undefined && v !== "");
  return p.length ? `?${p.map(([k, v]) => `${k}=${encodeURIComponent(String(v))}`).join("&")}` : "";
}
