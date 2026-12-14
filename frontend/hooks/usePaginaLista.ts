"use client";
import { useSyncExternalStore } from "react";

function sinSuscripcion() {
  return () => {};
}

/** Dice si la página ya terminó de cargar en el navegador (false en el HTML
 * del servidor y mientras hidrata, true después). Un formulario que deshabilita
 * su botón hasta entonces nunca lo envía el navegador solo: si lo hiciera, por
 * GET, dejaría el mail y la contraseña en la barra de direcciones (H-141,
 * 04/12/2026). Es el patrón de useSyncExternalStore sin suscripción: sin efecto. */
export function usePaginaLista(): boolean {
  return useSyncExternalStore(sinSuscripcion, () => true, () => false);
}
