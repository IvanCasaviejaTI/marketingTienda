"use client";

import { useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { Layers, PackagePlus } from "lucide-react";
import { toast } from "sonner";
import { useCurrentUser } from "@/hooks/useCurrentUser";
import { hasPermission } from "@/lib/permissions";
import { packagingApi } from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import { datosVacios, faltaEnElPedido, pedidoParaMandar, type DatosDelPedido } from "@/lib/packaging";
import { CamposDelPedido } from "@/components/packaging/CamposDelPedido";
import { Aviso, Boton, claseDeBoton } from "@/components/calendario/entregas/ui";

/**
 * El pedido de Packaging (06/12/2026). Ivan, del primero: «tiene todo lo
 * necesario, pero el diseño está espantoso, no es simétrico, los botones no
 * tienen estilos». Los mismos dos recuadros que la ficha del pedido, cada uno
 * en una rejilla de dos columnas parejas; arriba, a la derecha, ir al
 * tablero; abajo, a la derecha, crear.
 */
export default function FormularioPackagingPage() {
  const router = useRouter();
  const { user } = useCurrentUser();
  const puedeCrear = hasPermission(user, "packaging.pedido.create");
  const puedeVerTablero = hasPermission(user, "packaging.tablero.view");
  const [datos, setDatos] = useState<DatosDelPedido>(datosVacios);
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [creado, setCreado] = useState<string | null>(null);

  async function enviar(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const falta = faltaEnElPedido(datos);
    setError(falta);
    if (falta) return;
    setEnviando(true);
    try {
      const { data } = await packagingApi.crear(pedidoParaMandar(datos));
      toast.success(`Pedido de ${data.producto} creado en Diseño.`);
      if (puedeVerTablero) router.push("/packaging/tablero");
      else {
        setDatos(datosVacios());
        setCreado(data.producto);
      }
    } catch (e) {
      setError(extractErrorDetail(e, "No se pudo crear el pedido. Revisá los datos y probá de nuevo."));
    } finally {
      setEnviando(false);
    }
  }

  return (
    <div className="mx-auto w-full max-w-4xl animate-fade-in">
      <header className="mb-5 flex flex-wrap items-center gap-x-4 gap-y-3">
        <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-gradient-to-br from-brand-500 to-brand-700 text-white shadow-sm shadow-brand-600/30">
          <PackagePlus className="h-6 w-6" />
        </span>
        <div className="min-w-0 flex-1">
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-100">Nuevo pedido</h1>
          <p className="text-sm text-slate-600 dark:text-slate-400">Lo obligatorio va con *. El resto se puede completar después, desde la ficha del pedido.</p>
        </div>
        {puedeVerTablero && (
          <Link href="/packaging/tablero" className={claseDeBoton("secundario", "rounded-lg text-sm")}>
            <Layers className="h-4 w-4" aria-hidden /> Ver el tablero
          </Link>
        )}
      </header>

      {!puedeCrear && (
        <Aviso tono="atencion" className="mb-4">
          Podés ver el formulario, pero no crear pedidos. Pedile a quien administra Core Tienda que te habilite.
        </Aviso>
      )}

      <form onSubmit={enviar} noValidate>
        <fieldset disabled={!puedeCrear || enviando} className="min-w-0">
          <CamposDelPedido datos={datos} onCambiar={d => { setDatos(d); setError(null); setCreado(null); }} />
        </fieldset>

        {error && <Aviso tono="peligro" role="alert" className="mt-4">{error}</Aviso>}
        {creado && <Aviso tono="neutro" role="status" className="mt-4">Listo: se creó el pedido de {creado}. No tenés permiso para ver el tablero.</Aviso>}

        <div className="mt-5 flex items-center justify-end">
          <Boton type="submit" variante="primario" cargando={enviando} disabled={!puedeCrear}
            icono={<PackagePlus className="h-4 w-4" aria-hidden />} className="rounded-lg">
            {enviando ? "Creando el pedido…" : "Crear pedido"}
          </Boton>
        </div>
      </form>
    </div>
  );
}
