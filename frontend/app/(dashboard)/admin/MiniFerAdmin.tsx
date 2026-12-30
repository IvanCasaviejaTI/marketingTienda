"use client";
import { useEffect, useState } from "react";
import { Loader2, UserMinus, UserPlus } from "lucide-react";
import { toast } from "sonner";
import RetratoMiniFer from "@/components/miniFer/RetratoMiniFer";
import { miniFerApi } from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import { preguntar } from "@/store/preguntas";
import { useCurrentUserStore } from "@/store/currentUser";

type Persona = { id: number; full_name: string; email: string; is_active: boolean };

/**
 * Quién tiene Mini Fer, el asistente personal, en lugar de Don Tino (30/12/2026). Solo el superadmin la da o la saca
 * (sin ver nada de su conversación, su correo ni su memoria). No le cambia ningún permiso a la persona. Va en la
 * pestaña de Uso de IA.
 */
export default function MiniFerAdmin({ personas }: { personas: Persona[] }) {
  const esSuper = useCurrentUserStore((s) => !!s.user?.is_superuser);
  const [duenas, setDuenas] = useState<{ id: number; nombre: string; email: string }[] | null>(null);
  const [elegida, setElegida] = useState("");
  const [ocupado, setOcupado] = useState(false);

  useEffect(() => {
    if (!esSuper) return;
    miniFerApi.duenas().then(({ data }) => setDuenas(data)).catch(() => setDuenas([]));
  }, [esSuper]);

  if (!esSuper) return null;

  async function dar() {
    const id = Number(elegida);
    if (!id) return;
    setOcupado(true);
    try {
      await miniFerApi.asignar(id);
      const { data } = await miniFerApi.duenas();
      setDuenas(data);
      setElegida("");
      toast.success("Listo: ahora tiene Mini Fer. Su link es /mini-fer.");
    } catch (err) {
      toast.error(extractErrorDetail(err, "No se pudo darle Mini Fer."));
    } finally {
      setOcupado(false);
    }
  }

  async function sacar(id: number, nombre: string) {
    if (!(await preguntar({ texto: `¿Le saco Mini Fer a ${nombre}?`, detalle: "Vuelve a tener a Don Tino. Lo que estaba por mandarse de su correo se descarta.", si: "Sacar", peligro: true }))) return;
    setOcupado(true);
    try {
      await miniFerApi.sacar(id);
      setDuenas((d) => (d ?? []).filter((x) => x.id !== id));
    } catch (err) {
      toast.error(extractErrorDetail(err, "No se pudo sacarle Mini Fer."));
    } finally {
      setOcupado(false);
    }
  }

  const ya = new Set((duenas ?? []).map((d) => d.id));
  const candidatas = personas.filter((p) => p.is_active && !ya.has(p.id)).sort((a, b) => a.full_name.localeCompare(b.full_name));

  return (
    <section className="card p-5" aria-label="Mini Fer, el asistente personal">
      <div className="flex items-center gap-3">
        <span className="rounded-xl bg-amber-50 px-1.5 pt-1 dark:bg-slate-800"><RetratoMiniFer cuerpo tamano={32} /></span>
        <div className="min-w-0">
          <h2 className="text-sm font-semibold text-slate-800 dark:text-slate-100">Mini Fer, el asistente personal</h2>
          <p className="text-[13px] text-slate-600 dark:text-slate-400">Quien lo tiene lo ve en lugar de Don Tino, en su página /mini-fer. No le cambia ningún permiso.</p>
        </div>
      </div>
      {duenas === null ? (
        <p className="mt-3 flex items-center gap-2 text-sm text-slate-500"><Loader2 className="h-4 w-4 animate-spin" /> Cargando…</p>
      ) : (
        <ul className="mt-3 space-y-1.5">
          {duenas.length === 0 && <li className="text-sm text-slate-600 dark:text-slate-400">Nadie tiene Mini Fer todavía.</li>}
          {duenas.map((d) => (
            <li key={d.id} className="flex items-center gap-2 rounded-lg bg-slate-50 px-3 py-2 dark:bg-slate-800/60">
              <span className="min-w-0 flex-1 truncate text-sm text-slate-800 dark:text-slate-200">{d.nombre} <span className="text-slate-500">· {d.email}</span></span>
              <button type="button" className="btn-ghost" disabled={ocupado} onClick={() => sacar(d.id, d.nombre)}>
                <UserMinus className="h-4 w-4" /> Sacar
              </button>
            </li>
          ))}
        </ul>
      )}
      <div className="mt-3 flex flex-wrap gap-2">
        <select aria-label="Persona a la que darle Mini Fer" className="input min-w-0 flex-1" value={elegida} onChange={(e) => setElegida(e.target.value)}>
          <option value="">Elegí a quién darle Mini Fer…</option>
          {candidatas.map((p) => <option key={p.id} value={p.id}>{p.full_name} · {p.email}</option>)}
        </select>
        <button type="button" className="btn-primary" disabled={ocupado || !elegida} onClick={dar}>
          <UserPlus className="h-4 w-4" /> Darle Mini Fer
        </button>
      </div>
    </section>
  );
}
