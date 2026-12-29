"use client";
import { Suspense, useEffect, useMemo, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import { ArrowLeftRight, BarChart3, Brain, Download, Presentation } from "lucide-react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { cenefasV2Api } from "@/lib/api";
import type { CenefaDestino } from "@/types/cenefas";
import { useCurrentUser } from "@/hooks/useCurrentUser";
import { hasPermission } from "@/lib/permissions";
import DestinoModal from "@/components/cenefas/DestinoModal";
import CenefaPanel from "@/components/cenefas/CenefaPanel";
import { tomarExcelConvertido } from "@/lib/cenefaHandoff";
import { direccionDelLote } from "@/lib/cenefas/corrida";
import LuciaEnCenefas from "@/components/cenefas/LuciaEnCenefas";
import { mundoEfectivo, useMundoElegido } from "@/lib/mundos";

// Host: primero pregunta qué tipo de cenefa se va a hacer, después renderiza
// el panel.
//
// Desde el 12/11/2026 los tipos de cenefa son de un mundo de la plataforma:
// entrando a Redexpres se ven solo las de Redexpres, y en Tienda Inglesa solo
// las de Tienda Inglesa (Rompe Precios, Parrilla y Vinos...). Antes Redexpres
// era una opción más de este selector. Si el mundo tiene un solo tipo —es el
// caso de Redexpres— no se pregunta nada: se entra derecho.
//
// Antes había un panel por destino (RedExpresPanel / RompePreciosPanel), con
// dos sistemas de plantillas y dos motores de render. Desde 08/2026 hay uno
// solo (CenefaPanel) y los mundos son datos: se crean desde el selector.

function CenefasHost() {
  const { t } = useTranslation();
  const router = useRouter();
  const searchParams = useSearchParams();
  const { user } = useCurrentUser();

  const [destinos, setDestinos] = useState<CenefaDestino[]>([]);
  const [loading, setLoading] = useState(true);
  // Que la lista no haya cargado no es lo mismo que un mundo sin tipos
  // (Tienda Inglesa, desde el 26/11/2026): con un error, el selector lo dice
  // y ofrece reintentar en vez de «Todavía no hay ningún tipo».
  const [errorCarga, setErrorCarga] = useState(false);
  const [intento, setIntento] = useState(0);
  const [destino, setDestino] = useState<string | null>(null);
  const [excelConvertido, setExcelConvertido] = useState<File | null>(null);

  const puedeEditar = !!user && hasPermission(user, "cenefas.edit");
  const elegido = useMundoElegido((s) => s.elegido);
  const mundo = mundoEfectivo(user, elegido)?.clave;
  // true = la persona pidió ver el selector: no se la vuelve a meter sola.
  const [eligiendo, setEligiendo] = useState(false);

  useEffect(() => {
    if (!mundo) return;
    setLoading(true);
    setErrorCarga(false);
    cenefasV2Api.listDestinos(mundo)
      .then(({ data }) => setDestinos(data))
      .catch(() => { setErrorCarga(true); toast.error(t("cenefas.destino.errorCargar")); })
      .finally(() => setLoading(false));
  }, [t, mundo, intento]);

  // Un mundo con un solo tipo de cenefa no tiene nada que elegir.
  useEffect(() => {
    if (!loading && !eligiendo && destino === null && destinos.length === 1) setDestino(destinos[0].slug);
  }, [loading, eligiendo, destino, destinos]);

  useEffect(() => {
    setExcelConvertido(tomarExcelConvertido());
  }, []);

  useEffect(() => {
    const param = searchParams.get("destino");
    if (param) setDestino(param);
  }, [searchParams]);

  const destinoActual = useMemo(
    () => destinos.find((d) => d.slug === destino) ?? null,
    [destinos, destino],
  );

  function selectDestino(slug: string) {
    setDestino(slug);
    router.replace(`/materiales/cenefas?destino=${slug}`);
  }

  function changeDestino() {
    setEligiendo(true);
    setDestino(null);
    router.replace("/materiales/cenefas");
  }

  // El lote en revisión queda en la dirección (?lote=): recargar vuelve a la
  // misma revisión en vez de a la carga, y el Historial puede mandar acá a
  // retomar una «Esperando confirmación» (H-202).
  function cambiarLote(slug: string, loteId: string | null) {
    router.replace(loteId ? direccionDelLote(slug, loteId) : `/materiales/cenefas?destino=${slug}`);
  }

  // Un ?destino= que ya no existe (mundo borrado, link viejo) vuelve al
  // selector en vez de renderizar un panel sin plantillas y sin nombre.
  const destinoValido = destino !== null && (loading || destinoActual !== null);

  return (
    <div className="animate-fade-in w-full space-y-6">
      <div className="flex items-center justify-between gap-4 flex-wrap">
        <div className="flex items-center gap-4">
          <div className="w-11 h-11 rounded-2xl bg-emerald-500/10 flex items-center justify-center shrink-0">
            <Presentation size={22} className="text-emerald-500" />
          </div>
          <div>
            <h1 className="text-2xl font-bold text-slate-900 dark:text-slate-100">
              {destinoActual ? destinoActual.nombre : t("cenefas.title")}
            </h1>
            <p className="text-sm text-slate-500 dark:text-slate-400 mt-0.5">
              {destinoActual ? destinoActual.descripcion : t("cenefas.subtitle")}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-4 shrink-0">
          {/* Cuantas cenefas se hicieron y cuanto vale ese trabajo. */}
          <Link
            href="/materiales/cenefas/v2/informe"
            className="flex items-center gap-1.5 text-xs font-semibold text-slate-500 dark:text-slate-400 hover:text-brand-600 dark:hover:text-brand-400 transition-colors"
          >
            <BarChart3 size={13} /> {t("cenefas.informe.link")}
          </Link>
          {/* Lo que el modulo fue aprendiendo, esperando aprobacion. */}
          <Link
            href="/materiales/cenefas/v2/conocimiento"
            className="flex items-center gap-1.5 text-xs font-semibold text-slate-500 dark:text-slate-400 hover:text-brand-600 dark:hover:text-brand-400 transition-colors"
          >
            <Brain size={13} /> {t("cenefas.conocimiento.link")}
          </Link>
          {/* Con un solo tipo no hay a dónde cambiar; quien puede editar igual
              llega al selector, que es donde se crea uno nuevo. */}
          {destinoValido && (destinos.length > 1 || puedeEditar) && (
            <button
              onClick={changeDestino}
              className="flex items-center gap-1.5 text-xs font-semibold text-slate-500 dark:text-slate-400 hover:text-brand-600 dark:hover:text-brand-400 transition-colors"
            >
              <ArrowLeftRight size={13} /> {t("cenefas.destino.change")}
            </button>
          )}
        </div>
      </div>

      {destinoValido && destinoActual ? (
        <CenefaPanel
          key={destinoActual.slug}
          category={destinoActual.slug}
          categoryLabel={destinoActual.nombre}
          loteInicial={searchParams.get("lote")}
          onCambiarLote={(loteId) => cambiarLote(destinoActual.slug, loteId)}
          excelInicial={excelConvertido}
        />
      ) : (
        <>
        {/* La primera pantalla al entrar: quien vuelve a bajar no tiene por qué
            elegir un tipo antes (H-201). Arriba de la tarjeta, para que en el
            celular no quede debajo de la lista de tipos. */}
        <div className="flex justify-center -mb-8">
          <Link
            href="/materiales/cenefas/mias"
            className="flex items-center gap-1.5 min-h-[44px] px-4 rounded-xl text-sm font-semibold text-brand-600 dark:text-brand-400 hover:bg-brand-50 dark:hover:bg-brand-950/30"
          >
            <Download size={14} className="shrink-0" aria-hidden="true" /> {t("cenefasMias.link")}
          </Link>
        </div>
        <DestinoModal
          destinos={destinos}
          loading={loading}
          error={errorCarga}
          onReintentar={() => setIntento((n) => n + 1)}
          mundo={mundo}
          puedeEditar={puedeEditar}
          onSelect={selectDestino}
          onCreated={(d) => { setDestinos((prev) => [...prev, d]); }}
          onDeleted={(slug) => setDestinos((prev) => prev.filter((d) => d.slug !== slug))}
        />
        </>
      )}

      {/* Con ai.cenefas, el permiso que pide su chat en el servidor (sin él, el botón contestaba 403). */}
      {hasPermission(user, "ai.cenefas") && <LuciaEnCenefas contexto={destino ?? undefined} />}
    </div>
  );
}

export default function CenefasPage() {
  return (
    <Suspense fallback={null}>
      <CenefasHost />
    </Suspense>
  );
}
