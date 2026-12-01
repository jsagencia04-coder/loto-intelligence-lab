"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api } from "@/lib/api";

export type LotteryInfo = {
  slug: string;
  name: string;
  validated: boolean;
  universe: number;
  drawn: number;
  min_pick: number;
  max_pick: number;
  ticket_size: number;
  bet_model: "combinatorial" | "fixed";
  enumerable: boolean;
  zero_as: number | null;
  extra_kind: string | null;
  price: string | null;
  total_combinations: number;
  prize_tiers: { hits: number; label: string }[];
};

// Fallback até /api/lotteries responder (mesmos valores do registro do backend).
export const DEFAULT_RULES: LotteryInfo = {
  slug: "lotofacil", name: "Lotofácil", validated: true, universe: 25, drawn: 15, min_pick: 15, max_pick: 20, ticket_size: 15,
  bet_model: "combinatorial", enumerable: true, zero_as: null, extra_kind: null, price: "3.50", total_combinations: 3268760,
  prize_tiers: [15, 14, 13, 12, 11].map((h) => ({ hits: h, label: `${h} acertos` })),
};

export const REFRESH_MS = 30 * 60 * 1000; // a base é sincronizada a cada 30 min; a tela acompanha

export type User = { id: number; email: string; name: string; role: string; email_verified?: boolean; mfa_enabled?: boolean } | null;
type Ctx = {
  lottery: string;
  setLottery: (s: string) => void;
  rules: LotteryInfo;
  lotteries: LotteryInfo[];
  dataTick: number;
  last: number | null;
  setLast: (n: number | null) => void;
  user: User | undefined;
  refreshUser: () => Promise<void>;
};

const LabCtx = createContext<Ctx | null>(null);

export function LabProvider({ children }: { children: React.ReactNode }) {
  const [lottery, setLotteryState] = useState("lotofacil");
  const [lotteries, setLotteries] = useState<LotteryInfo[]>([DEFAULT_RULES]);
  const [dataTick, setDataTick] = useState(0);
  const setLottery = useCallback((s: string) => {
    setLotteryState(s);
    try {
      localStorage.setItem("loto.lottery", s);
    } catch {}
  }, []);
  useEffect(() => {
    try {
      const saved = localStorage.getItem("loto.lottery");
      if (saved) setLotteryState(saved);
    } catch {}
    api<LotteryInfo[]>("/lotteries")
      .then((ls) => setLotteries(ls.filter((l) => l.validated && l.universe)))
      .catch(() => {});
  }, []);
  useEffect(() => {
    const id = window.setInterval(() => setDataTick((t) => t + 1), REFRESH_MS);
    let hiddenAt = 0;
    const onVis = () => {
      if (document.hidden) hiddenAt = Date.now();
      else if (hiddenAt && Date.now() - hiddenAt > 5 * 60 * 1000) setDataTick((t) => t + 1);
    };
    document.addEventListener("visibilitychange", onVis);
    return () => {
      window.clearInterval(id);
      document.removeEventListener("visibilitychange", onVis);
    };
  }, []);
  const rules = lotteries.find((l) => l.slug === lottery) || (lottery === "lotofacil" ? DEFAULT_RULES : { ...DEFAULT_RULES, slug: lottery, name: lottery });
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
  return (
    <LabCtx.Provider value={{ lottery, setLottery, rules, lotteries, dataTick, last, setLast, user, refreshUser }}>{children}</LabCtx.Provider>
  );
}

export function useLab() {
  const c = useContext(LabCtx);
  if (!c) throw new Error("useLab fora do LabProvider");
  return c;
}

export function useApi<T>(path: string | null) {
  const tick0 = useContext(LabCtx)?.dataTick ?? 0;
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
  }, [path, tick, tick0]);
  return { data, error, loading, reload: () => setTick((t) => t + 1) };
}

export function qs(params: Record<string, string | number | null | undefined>) {
  const p = Object.entries(params).filter(([, v]) => v !== null && v !== undefined && v !== "");
  return p.length ? `?${p.map(([k, v]) => `${k}=${encodeURIComponent(String(v))}`).join("&")}` : "";
}
