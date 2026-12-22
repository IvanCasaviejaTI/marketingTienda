"use client";
import { useState, Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import { authApi } from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import { toast } from "sonner";
import { BarChart3, Loader2, Eye, EyeOff, CheckCircle2, ArrowLeft } from "lucide-react";
import { useTranslation } from "react-i18next";
import { usePaginaLista } from "@/hooks/usePaginaLista";

function ResetForm() {
  const router = useRouter();
  const params = useSearchParams();
  const { t } = useTranslation();
  const token = params.get("token") ?? "";

  const [password, setPassword] = useState("");
  const [confirm, setConfirm]   = useState("");
  const [showPwd, setShowPwd]   = useState(false);
  const [loading, setLoading]   = useState(false);
  const [done, setDone]         = useState(false);
  const [error, setError]       = useState("");
  // El link venció o ya se usó (H-174): en vez de «Token inválido» se le
  // explica qué pasó y se le da el botón para pedir otro.
  const [vencido, setVencido]   = useState(false);
  // Hasta que la página no terminó de cargar, el botón espera: si se envía
  // antes, el navegador manda el formulario solo, deja la clave en la barra
  // de direcciones y pierde el ?token= del link (H-141, 04/12/2026). Por las
  // dudas, el form va por POST.
  const listo = usePaginaLista();

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (password !== confirm) {
      setError(t("resetPassword.mismatch"));
      return;
    }
    setError("");
    setLoading(true);
    try {
      await authApi.resetPassword(token, password);
      setDone(true);
      setTimeout(() => router.push("/login"), 3000);
    } catch (err) {
      // El único 400 de /auth/reset-password es «Token inválido o expirado»
      // (la clave corta o larga da 422). Sin servidor o con un 5xx, el error de siempre.
      const estado = (err as { response?: { status?: number } })?.response?.status;
      if (estado === 400) {
        setVencido(true);
        return;
      }
      const detail = extractErrorDetail(err, t("resetPassword.errorToast"));
      setError(detail);
      toast.error(detail);
    } finally {
      setLoading(false);
    }
  }

  // Sin token (el link llegó cortado) o vencido: la misma tarjeta, armada
  // como la de «Olvidaste tu contraseña».
  if (!token || vencido) {
    return (
      <>
        <h2 className="text-2xl font-bold text-slate-900 mb-1">{t("resetPassword.expiredTitle")}</h2>
        <p className="text-slate-600 text-sm mb-8">{t("resetPassword.expiredText")}</p>
        <Link href="/forgot-password" className="btn-primary w-full">
          {t("resetPassword.askAnother")}
        </Link>
        <div className="text-center mt-6">
          <Link
            href="/login"
            className="text-sm text-slate-500 hover:text-slate-700 inline-flex items-center gap-1 transition-colors"
          >
            <ArrowLeft size={14} /> {t("forgotPassword.backToLogin")}
          </Link>
        </div>
      </>
    );
  }

  if (done) {
    return (
      <div className="text-center">
        <div className="w-14 h-14 rounded-2xl bg-emerald-50 flex items-center justify-center mx-auto mb-5">
          <CheckCircle2 size={28} className="text-emerald-500" />
        </div>
        <h2 className="text-xl font-bold text-slate-900 mb-2">{t("resetPassword.successTitle")}</h2>
        <p className="text-sm text-slate-500 leading-relaxed">{t("resetPassword.successSub")}</p>
      </div>
    );
  }

  return (
    <>
      <h2 className="text-2xl font-bold text-slate-900 mb-1">{t("resetPassword.title")}</h2>
      <p className="text-slate-500 text-sm mb-8">{t("resetPassword.subtitle")}</p>

      <form method="post" onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label htmlFor="clave-nueva" className="block text-sm font-medium text-slate-700 mb-1.5">
            {t("resetPassword.newPassword")}
          </label>
          <div className="relative">
            <input
              id="clave-nueva"
              type={showPwd ? "text" : "password"}
              required
              autoFocus
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="input pr-10"
              placeholder="••••••••••••"
            />
            <button
              type="button"
              onClick={() => setShowPwd(!showPwd)}
              aria-label={showPwd ? t("login.hidePassword") : t("login.showPassword")}
              className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
            >
              {showPwd ? <EyeOff size={16} /> : <Eye size={16} />}
            </button>
          </div>
          <p className="text-xs text-slate-400 mt-1.5">{t("resetPassword.hint")}</p>
        </div>

        <div>
          <label htmlFor="clave-repetida" className="block text-sm font-medium text-slate-700 mb-1.5">
            {t("resetPassword.confirmPassword")}
          </label>
          <input
            id="clave-repetida"
            type={showPwd ? "text" : "password"}
            required
            value={confirm}
            onChange={(e) => setConfirm(e.target.value)}
            className="input"
            placeholder="••••••••••••"
          />
        </div>

        {error && <p className="text-xs text-red-500">{error}</p>}

        <button type="submit" disabled={loading || !listo} className="btn-primary w-full mt-2">
          {loading
            ? <><Loader2 size={16} className="animate-spin" /> {t("resetPassword.saving")}</>
            : t("resetPassword.save")}
        </button>
      </form>
    </>
  );
}

export default function ResetPasswordPage() {
  const { t } = useTranslation();
  return (
    <div className="min-h-screen flex items-center justify-center p-8 bg-slate-50">
      <div className="w-full max-w-sm animate-fade-in">
        <div className="flex items-center gap-2.5 mb-8">
          <div className="w-8 h-8 rounded-xl bg-brand-500 flex items-center justify-center">
            <BarChart3 size={16} className="text-white" />
          </div>
          <span className="font-bold text-slate-800">Core Tienda</span>
        </div>
        <Suspense fallback={<p className="text-sm text-slate-400">{t("common.loading")}</p>}>
          <ResetForm />
        </Suspense>
      </div>
    </div>
  );
}
