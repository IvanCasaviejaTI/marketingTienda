"use client";
import { useState } from "react";
import { toast } from "sonner";
import { useCurrentUser } from "@/hooks/useCurrentUser";
import { Loader2, KeyRound, Mail, Pencil, ShieldCheck } from "lucide-react";
import ChangePasswordForm from "@/components/ChangePasswordForm";
import { authApi } from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import { useTranslation } from "react-i18next";
import Link from "next/link";
import RetratoMiniFer from "@/components/miniFer/RetratoMiniFer";
import { RUTA_DE_MINI_FER, tieneMiniFer } from "@/lib/miniFer";

// El largo de users.full_name (backend/app/schemas/auth.py, NOMBRE_MAXIMO).
const NOMBRE_MAXIMO = 255;

const ROLE_COLORS: Record<string, string> = {
  Superadmin: "bg-rose-100 text-rose-700",
  Admin:      "bg-brand-100 text-brand-700",
  Usuario:    "bg-amber-100 text-amber-700",
  Viewer:     "bg-slate-100 text-slate-500",
};

export default function PerfilPage() {
  const { user: me, loading } = useCurrentUser();
  const { t } = useTranslation();

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <Loader2 size={22} className="animate-spin text-slate-400" />
      </div>
    );
  }

  const initial = me?.full_name?.charAt(0).toUpperCase() ?? "?";
  // El usuario de un local lo comparte el personal: su nombre es el del local
  // y no se cambia desde acá (lo mismo exige el servidor, como con la contraseña).
  const esSucursal = (me?.assigned_locales?.length ?? 0) > 0;

  return (
    <div className="max-w-lg mx-auto space-y-6 animate-fade-in">
      <div>
        <h1 className="text-2xl font-bold text-slate-900 dark:text-slate-100">Mi perfil</h1>
        <p className="text-sm text-slate-500 dark:text-slate-400 mt-0.5">Tu cuenta, tus avisos y tu contraseña</p>
      </div>

      {/* Info de la cuenta */}
      <div className="card p-5 flex items-center gap-4">
        <div className="w-14 h-14 rounded-full bg-brand-100 text-brand-600 flex items-center justify-center text-xl font-bold shrink-0">
          {initial}
        </div>
        <div className="flex-1 min-w-0">
          <NombreDeLaCuenta nombre={me?.full_name ?? ""} editable={!esSucursal}>
            {me?.is_superuser ? (
              <span className="text-[11px] font-bold px-2 py-0.5 rounded-full bg-rose-100 text-rose-700">SUPER ADMIN</span>
            ) : me?.role_name ? (
              <span className={`text-[11px] font-bold px-2 py-0.5 rounded-full ${ROLE_COLORS[me.role_name] ?? "bg-violet-100 text-violet-700"}`}>
                {me.role_name.toUpperCase()}
              </span>
            ) : null}
          </NombreDeLaCuenta>
          {/* El mail entero, en dos renglones si hace falta y con el gris de
              la letra de ayuda (H-165: cortado y casi blanco en el celular). */}
          <p className="text-sm text-slate-600 dark:text-slate-400 [overflow-wrap:anywhere]">{me?.email}</p>
        </div>
        <ShieldCheck size={18} className="text-slate-300 dark:text-slate-600 shrink-0" />
      </div>

      {/* Mini Fer, su asistente personal (30/12/2026): también desde acá. */}
      {tieneMiniFer(me) && (
        <div className="card p-5 flex items-center gap-4">
          <span className="rounded-2xl bg-amber-50 px-2 pt-1 dark:bg-slate-800"><RetratoMiniFer cuerpo tamano={40} /></span>
          <div className="min-w-0 flex-1">
            <p className="text-sm font-semibold text-slate-800 dark:text-slate-200">Mini Fer</p>
            <p className="mt-0.5 text-[13px] leading-snug text-slate-600 dark:text-slate-400">Tu asistente personal: la plataforma, tu día y tu correo.</p>
          </div>
          <Link href={RUTA_DE_MINI_FER} className="btn-primary shrink-0">Abrir</Link>
        </div>
      )}

      {/* Los avisos por mail (18/11/2026): prendidos por defecto, se apagan acá. */}
      <AvisosPorMail prendidos={me?.avisos_por_mail !== false} email={me?.email ?? ""} />

      {/* El usuario de un local lo comparte el personal: el servidor no le deja
          cambiar la contraseña (auth.py, misma regla con LocalAsignacion), así
          que en vez de un formulario que siempre falla se dice quién la cambia (H-084). */}
      {(me?.assigned_locales?.length ?? 0) > 0 ? (
        <div className="card p-5">
          <div className="flex items-start gap-3">
            <span className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-brand-50 text-brand-600 dark:bg-brand-500/15 dark:text-brand-300">
              <KeyRound size={17} />
            </span>
            <div className="min-w-0 flex-1">
              <p className="text-sm font-semibold text-slate-800 dark:text-slate-200">{t("perfil.claveDelLocalTitulo")}</p>
              <p className="mt-0.5 text-[13px] leading-snug text-slate-500 dark:text-slate-400">{t("perfil.claveDelLocal")}</p>
            </div>
          </div>
        </div>
      ) : (
        <div className="card p-5">
          <div className="flex items-center gap-2 mb-4">
            <KeyRound size={15} className="text-brand-500" />
            <p className="text-sm font-semibold text-slate-700 dark:text-slate-300">Cambiar contraseña</p>
          </div>
          <ChangePasswordForm />
        </div>
      )}
    </div>
  );
}

/** El nombre de la cuenta, con un lápiz para corregirlo (H-104, 26/11/2026:
 *  quien quedaba mal escrito al darlo de alta dependía de un admin). */
function NombreDeLaCuenta({ nombre, editable, children }: {
  nombre: string;
  editable: boolean;
  /** La marca del rol, al lado del nombre. */
  children?: React.ReactNode;
}) {
  const { refetch } = useCurrentUser();
  const [editando, setEditando] = useState(false);
  const [valor, setValor] = useState(nombre);
  const [guardando, setGuardando] = useState(false);
  const limpio = valor.trim();

  function abrir() {
    setValor(nombre);
    setEditando(true);
  }

  async function guardar(e: React.FormEvent) {
    e.preventDefault();
    if (!limpio) {
      toast.error("Escribí tu nombre.");
      return;
    }
    if (limpio === nombre) {
      setEditando(false);
      return;
    }
    setGuardando(true);
    try {
      await authApi.cambiarNombre(limpio);
      await refetch?.();
      toast.success("Listo: tu nombre quedó cambiado.");
      setEditando(false);
    } catch (err) {
      toast.error(extractErrorDetail(err, "No se pudo guardar. Probá de nuevo en un momento."));
    } finally {
      setGuardando(false);
    }
  }

  if (editando) {
    return (
      <form onSubmit={guardar} className="flex flex-col gap-2 sm:flex-row sm:items-center">
        <label htmlFor="mi-nombre" className="sr-only">Tu nombre</label>
        <input
          id="mi-nombre"
          autoFocus
          value={valor}
          maxLength={NOMBRE_MAXIMO}
          onChange={(e) => setValor(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Escape") setEditando(false); }}
          className="input min-w-0 flex-1"
          autoComplete="name"
        />
        <div className="flex gap-2">
          <button type="submit" disabled={guardando || !limpio} className="btn-primary">
            {guardando ? <Loader2 size={15} className="animate-spin" aria-hidden /> : null}
            Guardar
          </button>
          <button type="button" onClick={() => setEditando(false)} disabled={guardando}
            className="rounded-xl px-3 text-sm font-semibold text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800">
            Cancelar
          </button>
        </div>
      </form>
    );
  }

  return (
    <div className="flex items-center gap-2 flex-wrap">
      <p className="text-base font-semibold text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">{nombre}</p>
      {children}
      {editable && (
        <button type="button" onClick={abrir} aria-label="Cambiar mi nombre" title="Cambiar mi nombre"
          className="inline-flex min-h-[32px] items-center gap-1 rounded-lg px-2 text-xs font-semibold text-brand-700 hover:bg-brand-50 dark:text-brand-300 dark:hover:bg-brand-500/15">
          <Pencil size={13} aria-hidden /> Cambiar
        </button>
      )}
    </div>
  );
}

/** "Recibir los avisos por mail": lo que llega a la campanita llega también
 *  al mail de la cuenta (Ivan, 18/11/2026), menos lo del tablero, que queda
 *  solo en la campanita (19/11/2026: tope de 3.000 mails por mes). Desde el
 *  01/12/2026, del tablero sale por mail solo cuando a la persona la
 *  mencionan con @ o le responden un comentario (son pocos y son para ella). */
function AvisosPorMail({ prendidos, email }: { prendidos: boolean; email: string }) {
  const { refetch } = useCurrentUser();
  const [valor, setValor] = useState<boolean | null>(null);
  const [guardando, setGuardando] = useState(false);
  const actual = valor ?? prendidos;

  async function cambiar() {
    const nuevo = !actual;
    setValor(nuevo);
    setGuardando(true);
    try {
      await authApi.preferencias({ avisosPorMail: nuevo });
      toast.success(nuevo ? "Listo: los avisos te van a llegar también por mail." : "Listo: los avisos quedan solo en la campanita.");
      await refetch?.();
    } catch {
      setValor(!nuevo);
      toast.error("No se pudo guardar. Probá de nuevo en un momento.");
    } finally {
      setGuardando(false);
    }
  }

  return (
    <div className="card p-5">
      <div className="flex items-start gap-3">
        <span className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-brand-50 text-brand-600 dark:bg-brand-500/15 dark:text-brand-300">
          <Mail size={17} />
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-sm font-semibold text-slate-800 dark:text-slate-200">Recibir los avisos por mail</p>
          <p className="mt-0.5 text-[13px] leading-snug text-slate-500 dark:text-slate-400">
            Lo que llega a la campanita te llega también a <span className="font-medium text-slate-700 dark:text-slate-300">{email}</span>, al momento. Lo del tablero (entregas, cambios, aprobaciones y comentarios) queda solo en la campanita, menos cuando te mencionan con @ o te responden un comentario.
          </p>
        </div>
        <button
          type="button"
          role="switch"
          aria-checked={actual}
          aria-label="Recibir los avisos por mail"
          onClick={cambiar}
          disabled={guardando}
          className={`relative mt-1 inline-flex h-7 w-12 shrink-0 items-center rounded-full transition-colors duration-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500 focus-visible:ring-offset-2 disabled:opacity-60 ${actual ? "bg-brand-600" : "bg-slate-300 dark:bg-slate-600"}`}
        >
          <span className={`inline-block h-5 w-5 rounded-full bg-white shadow transition-transform duration-200 ${actual ? "translate-x-6" : "translate-x-1"}`} />
        </button>
      </div>
    </div>
  );
}
