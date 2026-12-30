"use client";
// «Compras con promoción» en el Resumen de Clientes VIP (Ecosistema, etapa 4, 30/12/2026): una sola línea debajo de las
// tres respuestas. Mientras la promoción de cada línea del ticket no llega (la pasa Fidelidad y después Marketing Cloud),
// dice «Acá va» con qué falta; cuando llega, de todos los VIP del mes: cuántos compraron con promoción, qué parte de la
// venta fue con promoción y cuánto descuento usaron. Emilia pidió el 21/12/2026 dejar de lado por ahora el análisis de
// promociones: por eso es una línea y no una pantalla. Lo pide al servidor (GET /clientes-vip/promo) con el mes que se
// está viendo; lo que dice, en lib/clientes-vip/promo.ts (probado).
import { useEffect, useId, useState } from "react";
import { clientesVipApi } from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import { promoDelMesEnLinea } from "@/lib/clientes-vip/promo";
import type { PromoDelMesVip } from "@/lib/clientes-vip/tipos";
import { Animado, NOTA, TEXTO_2, TINTA, VerMas } from "./Tablero";
import { useVip } from "./ProveedorVip";

export default function PromoDelMes({ mes, filtrado }: { mes: string; filtrado: boolean }) {
  const { t, idioma } = useVip();
  const [r, setR] = useState<{ mes: string; datos: PromoDelMesVip | null; error: string | null } | null>(null);
  const [regla, setRegla] = useState(false);
  const id = useId();

  useEffect(() => {
    let vivo = true;
    clientesVipApi.promo(mes)
      .then(({ data }) => { if (vivo) setR({ mes, datos: data, error: null }); })
      .catch((e) => { if (vivo) setR({ mes, datos: null, error: extractErrorDetail(e, t("clientesVip.promo.noSeTrajo")) }); });
    return () => { vivo = false; };
  }, [mes, t]);

  // Hasta que llega lo del mes que se está viendo, nada (es una línea: no hace falta un cargando).
  if (!r || r.mes !== mes) return null;
  const titulo = <span className={`font-medium ${TINTA}`}>{t("clientesVip.promo.titulo")}</span>;
  if (!r.datos) return <p className={`text-xs ${NOTA}`}>{r.error}</p>;
  const x = promoDelMesEnLinea(t, idioma, r.datos, filtrado);
  if (x.tipo === "acaVa") {
    // El texto del servidor ya empieza con «Acá va» (en cada idioma): la línea va punteada, como los demás «Acá va».
    return (
      <p className="rounded-xl border-[1.5px] border-dashed border-slate-300 px-4 py-2.5 text-sm leading-relaxed dark:border-slate-700">
        {titulo}<span className={NOTA}> · {x.texto}</span>
      </p>
    );
  }
  return (
    <div className="rounded-xl border border-slate-200 px-4 py-2.5 text-sm leading-relaxed dark:border-slate-700">
      <p>{titulo}<span className={NOTA}> · {x.mes}: </span><span className={`tabular-nums ${TEXTO_2}`}>{x.texto}</span></p>
      {x.notas.map((n) => <p key={n} className={`text-xs ${NOTA}`}>{n}</p>)}
      <VerMas className="mt-0.5" abierto={regla} onCambio={setRegla} controla={`${id}-regla`} abrir={t("clientesVip.promo.comoSeCalcula")} cerrar={t("clientesVip.tablero.verMenos")} />
      <Animado abierto={regla} id={`${id}-regla`}><p className={`pt-1 text-xs ${NOTA}`}>{x.regla}</p></Animado>
    </div>
  );
}
