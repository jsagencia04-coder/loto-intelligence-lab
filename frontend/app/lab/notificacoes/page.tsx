"use client";

import Link from "next/link";
import { useState } from "react";
import type { Notif } from "@/components/lab/Bell";
import { qs, useApi } from "@/components/lab/context";
import { dt } from "@/components/lab/status";
import { btnGhost, Card, ErrorBox, Loading, PageTitle, RequireUser } from "@/components/lab/ui";
import { api } from "@/lib/api";

type Prefs = { categories: { key: string; label: string; enabled: boolean }[] };

function Notifications() {
  const [unreadOnly, setUnreadOnly] = useState(false);
  const list = useApi<{ unread: number; items: Notif[] }>(`/notifications${qs({ unread_only: unreadOnly ? "true" : "", limit: 100 })}`);
  const prefs = useApi<Prefs>("/notifications/preferences");
  const read = async (id: number) => { await api(`/notifications/${id}/read`, { method: "POST", json: {} }); list.reload(); };
  const readAll = async () => { await api("/notifications/read-all", { method: "POST", json: {} }); list.reload(); };
  const toggle = async (key: string, enabled: boolean) => {
    await api("/notifications/preferences", { method: "POST", json: { categories: { [key]: enabled } } });
    prefs.reload();
  };
  return (
    <>
      <PageTitle title="Notificações" subtitle="Avisos de novos resultados, conferências e validações. Os avisos são apenas informativos e nunca incentivam apostas." />
      <div className="grid gap-5 lg:grid-cols-3">
        <Card title="Histórico" className="lg:col-span-2" actions={
          <div className="flex gap-2">
            <button className={btnGhost} onClick={() => setUnreadOnly((u) => !u)}>{unreadOnly ? "Mostrar todas" : "Só não lidas"}</button>
            <button className={btnGhost} onClick={readAll} disabled={!list.data?.unread}>Marcar todas como lidas</button>
          </div>}>
          {list.loading && <Loading label="Carregando…" />}
          {list.error && <ErrorBox error={list.error} />}
          {list.data?.items.length === 0 && <p className="text-sm text-slate-400">Nenhuma notificação.</p>}
          <ul className="space-y-2">
            {list.data?.items.map((n) => (
              <li key={n.id} className={`rounded-xl border p-3 ${n.read_at ? "border-white/5" : "border-emerald-500/30 bg-emerald-500/5"}`}>
                <p className="text-[11px] uppercase tracking-wide text-slate-500">{n.category_label} · {dt(n.created_at)}</p>
                <p className="mt-0.5 font-medium text-white">{n.title}</p>
                <p className="mt-0.5 text-sm text-slate-300">{n.body}</p>
                <div className="mt-2 flex gap-3 text-xs">
                  {n.link && <Link className="text-emerald-400 hover:underline" href={n.link} onClick={() => !n.read_at && read(n.id)}>Abrir</Link>}
                  {!n.read_at && <button className="text-emerald-400 hover:underline" onClick={() => read(n.id)}>Marcar como lida</button>}
                </div>
              </li>
            ))}
          </ul>
        </Card>
        <Card title="Preferências">
          {prefs.data?.categories.map((c) => (
            <label key={c.key} className="flex items-center justify-between gap-3 border-b border-white/5 py-2 text-sm text-slate-200">
              {c.label}
              <input type="checkbox" checked={c.enabled} onChange={(e) => toggle(c.key, e.target.checked)} className="h-4 w-4 accent-emerald-500" />
            </label>
          ))}
          <p className="mt-3 text-xs text-slate-500">As notificações aparecem apenas aqui no painel.</p>
        </Card>
      </div>
    </>
  );
}

export default function Page() {
  return <RequireUser><Notifications /></RequireUser>;
}
