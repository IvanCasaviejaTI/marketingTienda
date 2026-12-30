"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { authApi } from "@/lib/api";
import { toast } from "sonner";
import Link from "next/link";
import { Eye, EyeOff, Loader2, CalendarDays, ListChecks, Tag, Presentation } from "lucide-react";
import { useTranslation } from "react-i18next";
import { usePaginaLista } from "@/hooks/usePaginaLista";
import { RobotMascot } from "@/components/RobotMascot";
import Margarita from "@/components/layout/Margarita";
import { inicioDe } from "@/lib/mundos";
import { volverDeLaBusqueda } from "@/lib/volver";
import { vaSinElegirMundo } from "@/lib/miniFer";

export default function LoginPage() {
  const router = useRouter();
  const { t } = useTranslation();
  const [email, setEmail]       = useState("");
  const [password, setPassword] = useState("");
  const [showPwd, setShowPwd]   = useState(false);
  const [loading, setLoading]   = useState(false);
  // Si el servidor tarda más de unos segundos en contestar (por ejemplo,
  // mientras se reinicia), se dice por qué (21/11/2026). Producción ya no se
  // duerme: desde el 14/12/2026 está en un plan pago de Render.
  const [despertando, setDespertando] = useState(false);
  // Hasta que la página no terminó de cargar, el botón espera: si se envía
  // antes, el navegador manda el formulario solo y deja los datos en la barra
  // de direcciones (H-141, 04/12/2026). Por las dudas, el form va por POST.
  const listo = usePaginaLista();

  // Lo que la gente hace de verdad acá, con los mismos íconos del menú
  // (H-014: antes prometía analytics de Meta y Google que nadie usa al entrar).
  const features = [
    { icon: CalendarDays, label: t("login.features.calendario"), desc: t("login.features.calendarioDesc") },
    { icon: ListChecks,   label: t("login.features.entregas"),   desc: t("login.features.entregasDesc") },
    { icon: Tag,          label: t("login.features.precios"),    desc: t("login.features.preciosDesc") },
    { icon: Presentation, label: t("login.features.cenefas"),    desc: t("login.features.cenefasDesc") },
  ];

  async function handleLogin(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    // Read directly from DOM to handle browser autofill (autofill doesn't fire onChange)
    const form = e.currentTarget;
    const emailVal    = (form.elements.namedItem("email")    as HTMLInputElement).value;
    const passwordVal = (form.elements.namedItem("password") as HTMLInputElement).value;
    setLoading(true);
    const reloj = setTimeout(() => setDespertando(true), 4000);
    try {
      await authApi.login(emailVal, passwordVal);
      // Quien entra a más de un mundo primero elige en cuál va a trabajar.
      // Quien entra a uno solo va derecho: al calendario, que es el centro de
      // la plataforma, o a lo suyo si no lo puede ver (un local, a su pedido).
      // Una cuenta externa (la agencia) va directo a su trabajo: su tablero.
      // Si vino de un link (el del mail: «/entregas?tarea=…»), vuelve ahí
      // (H-040 de la auditoría del 25/11/2026); quien elige mundo, después de elegirlo.
      const volver = volverDeLaBusqueda(window.location.search);
      let destino = volver ?? "/home";
      try {
        const { data } = await authApi.me();
        // Y quien no ve el calendario (su alcance es "No lo ve", 0070), a su tablero: ver inicioDe.
        // Mini Fer no depende del mundo (es solo el chat): su link va derecho, sin elegir dónde trabajar.
        if ((data?.mundos ?? []).length > 1 && !vaSinElegirMundo(volver)) destino = volver ? `/mundos?volver=${encodeURIComponent(volver)}` : "/mundos";
        else destino = volver ?? inicioDe(data);
      } catch {
        // Si /me falla, el layout del dashboard decide qué hacer.
      }
      router.push(destino);
    } catch (err) {
      // Cada cosa con su nombre: antes cualquier falla (sin conexión, demasiados
      // intentos) decía "contraseña incorrecta" y la persona seguía probando
      // hasta bloquearse. Recuperar la contraseña anda siempre, aun bloqueada.
      const estado = (err as { response?: { status?: number } })?.response?.status;
      if (estado === 401) {
        toast.error(t("login.wrongCredentials"), {
          duration: 10_000,
          action: { label: t("login.forgotPassword"), onClick: () => router.push("/forgot-password") },
        });
      } else if (estado === 403) {
        // Solo con la clave correcta (H-049): la cuenta existe y está
        // desactivada. Pedir otra clave no sirve: sin «¿Olvidaste…?».
        toast.error(t("login.accountDisabled"), { duration: 10_000 });
      } else if (estado === 429) {
        toast.error(t("login.tooManyAttempts"));
      } else {
        toast.error(t("login.serverDown"));
      }
    } finally {
      clearTimeout(reloj);
      setDespertando(false);
      setLoading(false);
    }
  }


  return (
    <div className="min-h-screen flex">
      {/* ── Left panel ─────────────────────────────── */}
      <div className="hidden lg:flex lg:w-[55%] bg-navy-900 flex-col justify-between p-12 relative overflow-hidden">
        {/* Background glow */}
        <div className="absolute inset-0 overflow-hidden pointer-events-none">
          <div className="absolute -top-40 -left-40 w-[500px] h-[500px] rounded-full bg-brand-600/20 blur-3xl" />
          <div className="absolute bottom-0 right-0 w-[400px] h-[400px] rounded-full bg-brand-800/20 blur-3xl" />
        </div>

        <div className="relative z-10">
          <div className="flex items-center gap-3 mb-12">
            <Margarita />
            <span className="text-white font-bold text-lg tracking-tight">Core Tienda</span>
          </div>

          {/* Don Tino + saludo */}
          <div className="flex items-start gap-5 mb-6">
            <div className="relative shrink-0">
              <RobotMascot size={110} />
              <span className="absolute -bottom-1 -right-1 w-5 h-5 bg-emerald-400 rounded-full border-2 border-navy-900" />
            </div>
            <div className="pt-3">
              <div className="inline-flex items-center gap-1.5 bg-white/10 backdrop-blur rounded-full px-3 py-1">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
                <span className="text-xs text-white/90 font-medium">{t("login.mascotGreeting")} 👋</span>
              </div>
            </div>
          </div>

          <h1 className="text-4xl font-bold text-white leading-tight mb-4">
            {t("login.tagline")}
          </h1>
          <p className="text-slate-300 text-base leading-relaxed max-w-sm">
            {t("login.taglineSub")}
          </p>
        </div>

        <div className="relative z-10 grid grid-cols-2 gap-4">
          {features.map(({ icon: Icon, label, desc }) => (
            <div key={label} className="bg-white/5 backdrop-blur rounded-2xl p-4 border border-white/10">
              <div className="w-8 h-8 rounded-lg bg-brand-500/20 flex items-center justify-center mb-3">
                <Icon size={16} className="text-brand-400" />
              </div>
              <p className="text-white text-sm font-semibold mb-0.5">{label}</p>
              <p className="text-slate-300 text-sm leading-snug">{desc}</p>
            </div>
          ))}
        </div>
      </div>

      {/* ── Right panel ────────────────────────────── */}
      <div className="flex-1 flex items-center justify-center p-8 bg-slate-50 dark:bg-slate-950">
        <div className="w-full max-w-sm animate-fade-in">
          {/* Mobile logo: la margarita, como en la notebook (H-059; antes era Don Tino). */}
          <div className="flex items-center gap-2.5 mb-8 lg:hidden">
            <Margarita className="h-8 w-8" />
            <span className="font-bold text-slate-800 dark:text-slate-100">Core Tienda</span>
          </div>

          <h2 className="text-2xl font-bold text-slate-900 dark:text-slate-100 mb-1">{t("login.welcome")}</h2>
          <p className="text-slate-500 dark:text-slate-400 text-sm mb-8">{t("login.subtitle")}</p>

          <form method="post" onSubmit={handleLogin} className="space-y-4">
            <div>
              <label htmlFor="login-email" className="block text-sm font-medium text-slate-700 dark:text-slate-300 mb-1.5">
                {t("login.email")}
              </label>
              <input
                type="text"
                id="login-email"
                name="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="input"
                placeholder="tu@empresa.com"
              />
            </div>

            <div>
              <label htmlFor="login-password" className="block text-sm font-medium text-slate-700 dark:text-slate-300 mb-1.5">
                {t("login.password")}
              </label>
              <div className="relative">
                <input
                  type={showPwd ? "text" : "password"}
                  id="login-password"
                  name="password"
                  autoComplete="current-password"
                  required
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
            </div>

            <button type="submit" disabled={loading || !listo} className="btn-primary w-full mt-2">
              {loading
                ? <><Loader2 size={16} className="animate-spin" /> {t("login.signingIn")}</>
                : t("login.signIn")}
            </button>
            {despertando && (
              <p role="status" className="text-center text-sm text-slate-600 dark:text-slate-300">
                {t("login.wakingUp")}
              </p>
            )}

            {/* Quien no puede entrar busca esto primero (H-173): se lee y se
                toca fácil, subrayado para que no dependa solo del color. */}
            <div className="text-center pt-1">
              <Link
                href="/forgot-password"
                className="inline-block py-2 text-sm font-medium text-brand-600 underline underline-offset-2 hover:text-brand-700 dark:text-brand-300 dark:hover:text-brand-200 transition-colors"
              >
                {t("login.forgotPassword")}
              </Link>
            </div>
          </form>

          <p className="text-center text-xs text-slate-600 dark:text-slate-400 mt-8">
            Core Tienda · {new Date().getFullYear()}
          </p>
        </div>
      </div>

    </div>
  );
}
