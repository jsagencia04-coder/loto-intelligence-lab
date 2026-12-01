import { redirect } from "next/navigation";

// Página substituída pela central de RESULTADOS (Fase 10); o endereço antigo continua funcionando.
export default function Draws() {
  redirect("/lab/resultados");
}
