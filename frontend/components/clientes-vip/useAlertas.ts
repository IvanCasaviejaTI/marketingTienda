"use client";
// Las alertas de los clientes VIP (30/12/2026): cuántos hay en cada una, cuánta plata y qué cambió contra el mes
// anterior, sin números de cliente. Vive en el proveedor: lo usan el Resumen, ¿Qué podemos hacer? y Clientes, con un solo
// pedido. El servidor las vuelve a calcular con cada carga, en un trabajo aparte: mientras corre, se vuelve a mirar cada
// 15 segundos y, cuando termina, `vuelta` cambia y la lista de clientes se pide de nuevo (lo de la pantalla nunca queda
// de antes de la carga). Si el pedido falla (el servidor se está reiniciando), se vuelve a probar igual. Después de diez
// minutos se mira cada dos: algo que no termina no se pregunta sin parar.
import { useEffect, useState } from "react";
import { clientesVipApi } from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import type { AlertasVip } from "@/lib/clientes-vip/alertas";
import type { Filtro } from "@/lib/clientes-vip/filtro";

const CADA = 15_000;
const MUCHAS = 40;
const CADA_TANTO = 120_000;
const CALCULANDO = ["pendiente", "corriendo", "desactualizado", "falta"];

export type VistaDeAlertas = {
  datos: AlertasVip | null; alDia: boolean; error: string | null; calculando: boolean
  /** Cambia cuando hay un cálculo nuevo. */
  vuelta: string
};

export function useAlertas(x: { activo: boolean; mes: string | null; version: number; filtro: Filtro; claveA: string; hay: boolean }): VistaDeAlertas {
  const { activo, mes, version, filtro, claveA, hay } = x;
  const [r, setR] = useState<{ clave: string; datos: AlertasVip | null; error: string | null } | null>(null);
  const [mirar, setMirar] = useState(0);
  const clave = `${mes ?? ""}|${version}|${claveA}`;
  useEffect(() => {
    if (!activo) return;
    let vigente = true;
    const pedir = setTimeout(() => clientesVipApi.alertas(mes, hay ? filtro : null)
      .then(({ data }) => { if (vigente) setR({ clave, datos: data, error: null }); })
      .catch((e) => { if (vigente) setR((antes) => ({ clave, datos: antes?.datos ?? null, error: extractErrorDetail(e, "No se pudieron traer las alertas.") })); }), 0);
    return () => { vigente = false; clearTimeout(pedir); };
    // El filtro entra por su clave.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activo, clave, mirar]);
  const calculando = !!r?.datos && CALCULANDO.includes(r.datos.calculo.estado);
  const otraVez = calculando || !!r?.error;
  useEffect(() => {
    if (!otraVez || !activo) return;
    const t = setTimeout(() => setMirar((n) => n + 1), mirar < MUCHAS ? CADA : CADA_TANTO);
    return () => clearTimeout(t);
  }, [otraVez, activo, r, mirar]);
  return { datos: r?.datos ?? null, alDia: r?.clave === clave, error: r?.clave === clave ? r.error : null, calculando, vuelta: r?.datos?.calculo.terminado ?? "" };
}
