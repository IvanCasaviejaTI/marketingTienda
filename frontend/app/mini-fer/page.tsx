"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Loader2, RefreshCw } from "lucide-react";
import ChangePasswordForm from "@/components/ChangePasswordForm";
import ChatMiniFer from "@/components/miniFer/ChatMiniFer";
import RetratoMiniFer from "@/components/miniFer/RetratoMiniFer";
import { puedeEntrarAMiniFer, RUTA_DE_MINI_FER } from "@/lib/miniFer";
import { loginVolviendoA } from "@/lib/volver";
import { useCurrentUserStore } from "@/store/currentUser";

/**
 * Mini Fer, el asistente personal (Ivan, 30/12/2026): una dirección fija para mandarle a quien la tiene
 * (/mini-fer). Es SOLO el chat: sin barra lateral, sin menú y sin links al resto de la plataforma (por eso vive afuera
 * de (dashboard)). Sin sesión, va al login de siempre y vuelve acá (?volver=/mini-fer; el login acepta solo
 * direcciones de adentro, lib/volver.ts). Entra su dueña y, para probar, un admin; a cualquier otra persona le dice
 * que no tiene acceso. No toca los permisos que la persona ya tiene en la plataforma.
 */

function Marco({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-[100dvh] items-center justify-center bg-slate-50 px-4 py-[max(env(safe-area-inset-top),1.5rem)] dark:bg-slate-950">
      <div className="w-full max-w-md text-center">{children}</div>
    </div>
  );
}

export default function PaginaMiniFer() {
  const router = useRouter();
  const user = useCurrentUserStore((s) => s.user);
  const fetchUser = useCurrentUserStore((s) => s.fetch);
  const refetch = useCurrentUserStore((s) => s.refetch);
  const [estado, setEstado] = useState<"cargando" | "listo" | "error">("cargando");

  useEffect(() => {
    fetchUser()
      .then(() => setEstado("listo"))
      .catch((err) => {
        const codigo = err?.response?.status;
        if (codigo === 401 || codigo === 403) {
          router.replace(loginVolviendoA(RUTA_DE_MINI_FER));
        } else {
          setEstado("error");
        }
      });
  }, [fetchUser, router]);

  if (estado === "cargando" || (estado === "listo" && !user)) {
    return (
      <Marco>
        <div className="flex flex-col items-center gap-3" role="status">
          <RetratoMiniFer cuerpo tamano={64} />
          <p className="flex items-center gap-2 text-sm font-medium text-slate-600 dark:text-slate-300">
            <Loader2 className="h-4 w-4 animate-spin" /> Abriendo Mini Fer…
          </p>
        </div>
      </Marco>
    );
  }

  if (estado === "error") {
    return (
      <Marco>
        <RetratoMiniFer cuerpo tamano={64} className="mx-auto" />
        <p className="mt-3 text-base text-slate-800 dark:text-slate-100">No pude abrir Mini Fer: parece que no hay conexión.</p>
        <button type="button" className="btn-primary mx-auto mt-4" onClick={() => { setEstado("cargando"); refetch().then(() => setEstado("listo")).catch(() => setEstado("error")); }}>
          <RefreshCw className="h-4 w-4" /> Probar de nuevo
        </button>
      </Marco>
    );
  }

  if (user?.must_change_password) {
    return (
      <Marco>
        <div className="text-left">
          <p className="mb-3 text-center text-base text-slate-800 dark:text-slate-100">Antes de seguir, cambiá tu contraseña.</p>
          <ChangePasswordForm onSuccess={() => { void refetch(); }} />
        </div>
      </Marco>
    );
  }

  if (!puedeEntrarAMiniFer(user)) {
    return (
      <Marco>
        <RetratoMiniFer cuerpo tamano={64} className="mx-auto" />
        <h1 className="mt-3 text-lg font-bold text-slate-900 dark:text-slate-50">No tenés acceso a Mini Fer</h1>
        <p className="mt-1 text-base text-slate-600 dark:text-slate-300">
          Mini Fer es el asistente personal de otra persona. Si creés que tendrías que tenerlo, hablá con quien administra Core Tienda.
        </p>
      </Marco>
    );
  }

  return <ChatMiniFer nombreCompleto={user?.full_name ?? ""} />;
}
