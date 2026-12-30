"use client";
import Link from "next/link";
import RetratoMiniFer from "@/components/miniFer/RetratoMiniFer";
import { LUGAR_DE_DON_TINO } from "@/lib/chat/conversacion";
import { RUTA_DE_MINI_FER } from "@/lib/miniFer";

/**
 * Para quien tiene Mini Fer (30/12/2026), en el lugar de la burbuja de Don Tino (abajo a la derecha): Mini Fer en
 * pixel art, que abre su página (/mini-fer, solo el chat). La conversación vive allá: acá no se abre otro chat.
 */
export default function BotonMiniFer() {
  return (
    <Link
      href={RUTA_DE_MINI_FER}
      aria-label="Abrir Mini Fer, tu asistente personal"
      title="Mini Fer, tu asistente"
      className={`fixed z-[35] flex h-14 w-14 items-center justify-center rounded-full border border-slate-200 bg-amber-50 shadow-lg transition hover:scale-105 active:scale-95 dark:border-slate-600 dark:bg-slate-800 ${LUGAR_DE_DON_TINO}`}
    >
      <RetratoMiniFer tamano={36} />
      <span className="absolute bottom-1 right-1 h-3 w-3 rounded-full border-2 border-white bg-emerald-500 dark:border-slate-800" aria-hidden />
    </Link>
  );
}
