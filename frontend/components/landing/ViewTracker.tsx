"use client";

import { useEffect } from "react";
import { type FunnelEvent, track } from "@/lib/track";

export function ViewTracker({ name }: { name: FunnelEvent }) {
  useEffect(() => track(name), [name]);
  return null;
}
