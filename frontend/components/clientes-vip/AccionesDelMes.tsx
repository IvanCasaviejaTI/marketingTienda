"use client";
// Clientes VIP · ¿Qué lo explica? · «Las acciones del mes» (30/12/2026): la etapa 3 del «Ecosistema conectado»
// (pizarra #59). Ivan (28/12/2026): «que sepa que este mes hubo X acciones de X cosas y que, al analizar Clientes VIP, nos
// dé la respuesta: acá a los VIP les sirvió esa promo… o acá estuvo flojo contra el período anterior porque hubo tal
// acción». El cruce de la etapa 2 (GET /ecosistema/cruce), dicho en frases que arma el servidor sin IA
// (backend/app/services/ecosistema_frases.py): cuántas acciones hubo, las secciones que más se separaron con la acción
// que coincidió, las acciones que movieron la venta, la del año anterior que no se repitió y lo que no se nota. Cada una
// con su número y de dónde sale. Las mismas frases las usa Valentina (su rutina y el chat).
//
// Se pide aparte (no frena lo demás de la herramienta) y comparte lo ya traído con «El mes» (usePedidoDelCruce). Con el
// filtro general no se muestra: el cruce es de todos los VIP (la regla de la etapa 3 de Clientes VIP: lo de todos no se
// muestra como si fuera del grupo).
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { AlertTriangle, Info, Loader2 } from "lucide-react";
import { esVacio, type Filtro } from "@/lib/clientes-vip/filtro";
import { FRASES_A_LA_VISTA, etiquetaDeLaFrase, frasesDelCruce } from "@/lib/clientes-vip/cruce";
import { numero } from "@/lib/clientes-vip/tipos";
import { usePedidoDelCruce } from "./CruceVip";
import EnlaceVip from "./EnlaceVip";
import { NoSeFiltra } from "./Gestion";
import { Chip, EncabezadoDeSeccion, NOTA, TARJETA, TEXTO_2, TINTA, VerMas } from "./Tablero";

const FOCO = "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2a78d6] dark:focus-visible:ring-[#5ea2ee]";
const ENLACE = "font-medium text-[#2a78d6] underline-offset-2 hover:underline dark:text-[#5ea2ee]";

export default function AccionesDelMes({ mes, filtro }: { mes: string; filtro: Filtro }) {
  const filtrado = !esVacio(filtro);
  return (
    <div className="space-y-3">
      <EncabezadoDeSeccion titulo="Las acciones del mes"
                           sub="Las del Calendario, las de Clientes VIP y las campañas de la competencia, cruzadas con la venta VIP: cada frase con su número y de dónde sale." />
      {filtrado
        ? <NoSeFiltra motivo="Las acciones del mes se cruzan con la venta de todos los VIP, no de un grupo." />
        : <Frases mes={mes} />}
    </div>
  );
}

function Frases({ mes }: { mes: string }) {
  const { t } = useTranslation();
  const { r, reintentar } = usePedidoDelCruce(mes, t);
  const [todas, setTodas] = useState(false);
  const d = r?.datos ?? null;
  const viejo = !!r && r.mes !== mes;

  if (!r) {
    return (
      <p role="status" className={`${TARJETA} flex items-center gap-2 p-4 text-sm ${NOTA}`}>
        <Loader2 className="animate-spin text-slate-400" size={18} aria-hidden /> Cruzando las acciones del mes con la venta VIP…
      </p>
    );
  }
  if (!d) {
    return (
      <div role="alert" className={`${TARJETA} flex flex-wrap items-center gap-3 p-4 text-sm text-red-700 dark:text-red-400`}>
        <AlertTriangle size={16} aria-hidden /> <span className="min-w-0 flex-1">{r.error}</span>
        <button type="button" onClick={reintentar} className={`btn-secondary min-h-[44px] px-4 text-sm md:min-h-[36px] ${FOCO}`}>
          Reintentar
        </button>
      </div>
    );
  }
  const frases = frasesDelCruce(d);
  const aLaVista = todas ? frases : frases.slice(0, FRASES_A_LA_VISTA);
  return (
    <section aria-label="Las acciones del mes" aria-busy={viejo}
             className={`${TARJETA} overflow-hidden transition-opacity ${viejo ? "opacity-60" : ""}`}>
      {frases.length === 0 ? (
        <p className={`p-4 text-sm ${TEXTO_2}`}>Este mes no hay nada para cruzar.</p>
      ) : (
        <ul className="divide-y divide-slate-200 dark:divide-slate-700/80">
          {aLaVista.map((f, i) => {
            const e = etiquetaDeLaFrase(f);
            return (
              <li key={`${f.tipo}-${i}`} className="px-4 py-3">
                <div className="flex flex-col gap-1.5 sm:flex-row sm:items-start sm:gap-3">
                  <span className="shrink-0 sm:w-36"><Chip m={e.matiz}>{e.texto}</Chip></span>
                  <div className="min-w-0">
                    <p className={`break-words text-sm leading-relaxed ${f.tipo === "el_mes" ? "font-medium " : ""}${TINTA}`}>{f.texto}</p>
                    {f.de_donde && (
                      <p className={`mt-1 break-words text-xs leading-snug ${NOTA}`}>
                        <span className="font-medium">De dónde sale:</span> {f.de_donde}
                      </p>
                    )}
                  </div>
                </div>
              </li>
            );
          })}
        </ul>
      )}
      <div className={`space-y-2 border-t border-slate-200 px-4 py-3 text-xs leading-snug dark:border-slate-700 ${NOTA}`}>
        {frases.length > FRASES_A_LA_VISTA && (
          <VerMas abierto={todas} onCambio={setTodas} abrir={`Ver las ${numero(frases.length)} frases`} cerrar="Ver menos" />
        )}
        {d.disponible && (
          <p className="flex items-start gap-1.5">
            <Info size={13} aria-hidden className="mt-px shrink-0" />
            <span>{d.aproximacion}</span>
          </p>
        )}
        <p><EnlaceVip a="el-mes" className={ENLACE}>Ver todas las acciones del mes, una por una, en «El mes»</EnlaceVip></p>
      </div>
    </section>
  );
}
