"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { dt } from "./status";

export type Notif = { id: number; category: string; category_label: string; title: string; body: string; link: string | null; created_at: string; read_at: string | null };

export function Bell() {
  const [unread, setUnread] = useState(0);
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState<Notif[] | null>(null);
  const ref = useRef<HTMLDivElement>(null);
  const poll = useCallback(async () => {
    try { setUnread((await api<{ unread: number }>("/notifications/unread-count")).unread); } catch { /* sessão expirada */ }
  }, []);
  useEffect(() => {
    poll();
    const t = setInterval(poll, 60_000);
    return () => clearInterval(t);
  }, [poll]);
  useEffect(() => {
    const close = (e: MouseEvent) => { if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);
  const load = async () => {
    const r = await api<{ unread: number; items: Notif[] }>("/notifications?limit=8");
    setItems(r.items);
    setUnread(r.unread);
  };
  const toggle = () => { setOpen((o) => !o); if (!open) load(); };
  const read = async (n: Notif) => { if (!n.read_at) { await api(`/notifications/${n.id}/read`, { method: "POST", json: {} }); load(); } };
  const readAll = async () => { await api("/notifications/read-all", { method: "POST", json: {} }); load(); };
  return (
    <div className="relative" ref={ref}>
      <button onClick={toggle} className="relative rounded-lg border border-white/10 p-2 text-slate-300 hover:bg-white/5"
        aria-label={`Notificações${unread ? `: ${unread} não lidas` : ""}`} aria-expanded={open}>
        <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
          <path d="M6 8a6 6 0 1112 0c0 7 3 8 3 8H3s3-1 3-8M10 20a2 2 0 004 0" />
        </svg>
        {unread > 0 && <span className="tnum absolute -right-1 -top-1 grid h-4 min-w-4 place-items-center rounded-full bg-rose-500 px-1 text-[10px] font-bold text-white">{unread > 99 ? "99+" : unread}</span>}
      </button>
      {open && (
        <div className="absolute right-0 z-40 mt-2 w-80 rounded-xl border border-white/10 bg-navy-900 p-2 shadow-2xl sm:w-96">
          <div className="flex items-center justify-between px-2 py-1">
            <span className="text-sm font-semibold text-white">Notificações</span>
            <button onClick={readAll} className="text-xs text-emerald-400 hover:underline" disabled={!unread}>Marcar todas como lidas</button>
          </div>
          <ul className="max-h-96 overflow-auto">
            {items === null && <li className="p-3 text-xs text-slate-400">Carregando…</li>}
            {items?.length === 0 && <li className="p-3 text-xs text-slate-400">Nenhuma notificação.</li>}
            {items?.map((n) => (
              <li key={n.id} className={`rounded-lg p-2 ${n.read_at ? "" : "bg-emerald-500/5"}`}>
                <div className="flex items-start gap-2">
                  {!n.read_at && <span className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-emerald-400" aria-label="não lida" />}
                  <div className="min-w-0 flex-1">
                    <p className="text-[10px] uppercase tracking-wide text-slate-500">{n.category_label} · {dt(n.created_at)}</p>
                    {n.link ? <Link href={n.link} onClick={() => { read(n); setOpen(false); }} className="text-sm font-medium text-white hover:underline">{n.title}</Link>
                      : <p className="text-sm font-medium text-white">{n.title}</p>}
                    <p className="mt-0.5 text-xs text-slate-400">{n.body}</p>
                    {!n.read_at && <button onClick={() => read(n)} className="mt-1 text-[11px] text-emerald-400 hover:underline">Marcar como lida</button>}
                  </div>
                </div>
              </li>
            ))}
          </ul>
          <Link href="/lab/notificacoes" onClick={() => setOpen(false)} className="block border-t border-white/5 px-2 pt-2 text-center text-xs text-slate-300 hover:text-white">Ver histórico e preferências</Link>
        </div>
      )}
    </div>
  );
}
