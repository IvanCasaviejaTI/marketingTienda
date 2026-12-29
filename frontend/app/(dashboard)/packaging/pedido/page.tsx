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
import {
  columnaPackaging, datosVacios, faltaEnElPedido, pedidoParaMandar, type CampoConArchivos, type DatosDelPedido,
} from "@/lib/packaging";
import { CamposDelPedido } from "@/components/packaging/CamposDelPedido";
import { ElegirArchivosPackaging } from "@/components/packaging/ArchivosYEntregas";
import { Aviso, Boton, claseDeBoton } from "@/components/calendario/entregas/ui";

/**
 * El pedido de Packaging (06/12/2026). Ivan, del primero: «tiene todo lo
 * necesario, pero el diseño está espantoso, no es simétrico, los botones no
 * tienen estilos». Los mismos dos recuadros que la ficha del pedido, cada uno
 * en una rejilla de dos columnas parejas; arriba, a la derecha, ir al
 * tablero; abajo, a la derecha, crear.
 *
 * 29/12/2026: el troquel y los legales llevan archivos (no obligatorios), que
 * se suben apenas se crea el pedido; el pedido arranca en la etapa que dice el
 * servidor («Ajustar legales», en Legales).
 */
export default function FormularioPackagingPage() {
  const router = useRouter();
  const { user } = useCurrentUser();
  const puedeCrear = hasPermission(user, "packaging.pedido.create");
  const puedeVerTablero = hasPermission(user, "packaging.tablero.view");
  const [datos, setDatos] = useState<DatosDelPedido>(datosVacios);
  const [archivos, setArchivos] = useState<Record<CampoConArchivos, File[]>>({ troquel: [], legales: [] });
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [creado, setCreado] = useState<string | null>(null);

  function elegir(campo: CampoConArchivos, lista: File[]) {
    setArchivos((actuales) => ({ ...actuales, [campo]: lista }));
    setCreado(null);
  }

  async function enviar(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const falta = faltaEnElPedido(datos);
    setError(falta);
    if (falta) return;
    setEnviando(true);
    try {
      const { data } = await packagingApi.crear(pedidoParaMandar(datos));
      // Los archivos, apenas existe el pedido. Si no suben, el pedido igual quedó creado: se dice.
      let sinSubir: string | null = null;
      let subidos = 0;
      for (const campo of ["troquel", "legales"] as const) {
        if (archivos[campo].length === 0 || sinSubir) continue;
        try {
          await packagingApi.adjuntar(data.id, campo, archivos[campo]);
          subidos += archivos[campo].length;
        } catch (e) {
          sinSubir = extractErrorDetail(e, "No se pudieron subir los archivos.");
        }
      }
      const etapa = columnaPackaging(data.estado).titulo;
      if (sinSubir) {
        toast.error(`El pedido de ${data.producto} se creó en ${etapa}, pero ${subidos > 0 ? "algunos archivos no se subieron" : "los archivos no se subieron"}: ${sinSubir} Pedile a quien coordina Packaging que los adjunte desde la ficha.`, { duration: 12_000 });
      } else {
        toast.success(`Pedido de ${data.producto} creado en ${etapa}${subidos > 0 ? `, con ${subidos === 1 ? "1 archivo" : `${subidos} archivos`}` : ""}.`);
      }
      if (puedeVerTablero) router.push("/packaging/tablero");
      else {
        setDatos(datosVacios());
        setArchivos({ troquel: [], legales: [] });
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
          <CamposDelPedido
            datos={datos}
            onCambiar={d => { setDatos(d); setError(null); setCreado(null); }}
            conEtapaInicial
            archivosTroquel={<ElegirArchivosPackaging valor={archivos.troquel} onCambiar={l => elegir("troquel", l)} />}
            archivosLegales={<ElegirArchivosPackaging valor={archivos.legales} onCambiar={l => elegir("legales", l)} />}
          />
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
