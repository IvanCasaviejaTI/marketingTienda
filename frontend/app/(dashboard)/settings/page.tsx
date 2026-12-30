"use client";
import { useEffect, useState } from "react";
import { connectionsApi } from "@/lib/api";
import { Connection } from "@/types";
import { Plus, Trash2, CheckCircle2, XCircle, ChevronDown, Lock } from "lucide-react";
import { toast } from "sonner";
import { useTranslation } from "react-i18next";
import { useCurrentUser } from "@/hooks/useCurrentUser";
import { hasPermission } from "@/lib/permissions";


const PLATFORM_OPTIONS = [
  { value: "meta",             label: "Meta Ads",         color: "#1877F2", initial: "M",  desc: "Facebook & Instagram Ads" },
  { value: "google_ads",       label: "Google Ads",       color: "#4285F4", initial: "G",  desc: "Search, Display & YouTube" },
  { value: "google_analytics", label: "Google Analytics", color: "#FF9900", initial: "GA", desc: "GA4 — sesiones, conversiones y revenue" },
  { value: "tiktok",           label: "TikTok Ads",       color: "#FF0050", initial: "T",  desc: "TikTok for Business" },
  { value: "dv360",            label: "DV360",            color: "#34A853", initial: "D",  desc: "Display & Video 360" },
];

const TOKEN_GUIDES: Record<string, { steps: string[]; link: string }> = {
  meta: {
    steps: ["Andá a developers.facebook.com", "Creá una app tipo 'Business'", "En Herramientas → Explorador de API → Generá token con permisos ads_read, read_insights"],
    link: "https://developers.facebook.com/tools/explorer",
  },
  google_ads: {
    steps: ["Andá a Google Cloud Console", "Creá credenciales OAuth 2.0", "Habilitá la Google Ads API", "Obtenés el access token con scope: https://www.googleapis.com/auth/adwords"],
    link: "https://console.cloud.google.com/",
  },
  tiktok: {
    steps: ["Andá a ads.tiktok.com/marketing_api", "Creá una app en el developer portal", "Obtenés el access token desde la sección de autorización"],
    link: "https://ads.tiktok.com/marketing_api/homepage",
  },
  dv360: {
    steps: [
      "Andá a Google Cloud Console y habilitá 'DoubleClick Bid Manager API'",
      "Usá las mismas credenciales OAuth 2.0 que Google Ads (client_id y client_secret)",
      "Pegá el refresh_token en el campo Access Token — DV360 lo cambia por un token vigente en cada sincronización",
      "El Account ID es el Partner ID numérico de DV360",
    ],
    link: "https://console.cloud.google.com/apis/library/doubleclickbidmanager.googleapis.com",
  },
  google_analytics: {
    steps: [
      "Andá a Google Cloud Console y habilitá 'Google Analytics Data API'",
      "Usá las mismas credenciales OAuth 2.0 que Google Ads (client_id y client_secret)",
      "El refresh_token es el mismo si autorizaste el scope analytics.readonly",
      "El Account ID es el Property ID numérico de GA4 (ej: 123456789) — lo encontrás en GA4 → Admin → Property Settings",
    ],
    link: "https://console.cloud.google.com/apis/library/analyticsdata.googleapis.com",
  },
};

/**
 * Lo que se le dice a la persona cuando no se pudo guardar o borrar (H-013). Antes todo 403 era «Contraseña
 * incorrecta»: quien no tenía permiso escribía su clave correcta y creía que se había equivocado. Ahora la
 * contraseña equivocada es un 400 (como en «Cambiar contraseña») y el 403 es falta de permiso.
 */
function motivoDelError(e: any, t: (k: string) => string, porDefecto: string): string {
  const status = e?.response?.status;
  if (status === 403) return t("settings.sinPermisoGestionar");
  if (status === 400) return t("settings.wrongPassword");
  const detalle = e?.response?.data?.detail;
  return typeof detalle === "string" && status && status < 500 ? detalle : t(porDefecto);
}

export default function SettingsPage() {
  const { t } = useTranslation();
  // Solo quien puede gestionar ve «Nueva conexión» y el tacho (H-013): a quien solo mira, el botón lo llevaba
  // a un formulario que nunca iba a poder guardar.
  const { user } = useCurrentUser();
  const puedeGestionar = hasPermission(user, "connections.manage");
  const [connections, setConnections] = useState<Connection[]>([]);
  const [showForm, setShowForm]       = useState(false);
  const [showGuide, setShowGuide]     = useState<string | null>(null);
  const [forbidden, setForbidden]     = useState(false);
  const [form, setForm] = useState({
    platform: "google_ads", account_id: "", account_name: "",
    access_token: "", refresh_token: "", current_password: "",
  });
  const [deletingId, setDeletingId]     = useState<number | null>(null);
  const [deletePassword, setDeletePassword] = useState("");

  async function load() {
    connectionsApi.list()
      .then(({ data }) => setConnections(data))
      .catch((err) => {
        if (err?.response?.status === 403) setForbidden(true);
        // Sin red, la lista quedaba vacía en silencio y parecía que no había ninguna conexión.
        else toast.error(t("settings.loadError"));
      });
  }
  // Una vez al entrar (después, al guardar o borrar): `load` cambia en cada render y no tiene que volver a pedir.
  useEffect(() => { load(); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  if (forbidden) {
    return (
      <div className="animate-fade-in max-w-3xl mx-auto">
        <div className="card p-10 flex flex-col items-center text-center">
          <div className="w-14 h-14 rounded-2xl bg-slate-100 dark:bg-slate-800 flex items-center justify-center mb-4">
            <Lock size={22} className="text-slate-300" />
          </div>
          <p className="text-sm font-medium text-slate-600 dark:text-slate-300">
            {t("settings.forbidden", "No tenés permiso para ver esta sección")}
          </p>
          <p className="text-xs text-slate-400 dark:text-slate-500 mt-1 max-w-xs">
            {t("settings.forbiddenSub", "Pedile a un administrador que te asigne el permiso de conexiones si necesitás acceder.")}
          </p>
        </div>
      </div>
    );
  }

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    try {
      await connectionsApi.create(form);
      toast.success(t("settings.saveSuccess"));
      setShowForm(false);
      setForm({ platform: "google_ads", account_id: "", account_name: "", access_token: "", refresh_token: "", current_password: "" });
      await load();
    } catch (e: any) {
      toast.error(motivoDelError(e, t, "settings.saveError"));
    }
  }

  async function handleDelete(id: number) {
    try {
      await connectionsApi.delete(id, deletePassword);
      toast.success(t("settings.deleteSuccess"));
      setDeletingId(null);
      setDeletePassword("");
      await load();
    } catch (e: any) {
      toast.error(motivoDelError(e, t, "settings.deleteError"));
    }
  }

  const selectedPlatform = PLATFORM_OPTIONS.find((p) => p.value === form.platform);

  return (
    // H-179: centrada como las demás pantallas de una columna (Mi perfil, Ayuda), no pegada a la izquierda.
    <div className="animate-fade-in space-y-6 max-w-3xl mx-auto">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold text-slate-900 dark:text-slate-100">{t("settings.title")}</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400 mt-0.5">{t("settings.subtitle")}</p>
        </div>
        {puedeGestionar && (
          <button onClick={() => setShowForm(!showForm)} className="btn-primary self-start">
            <Plus size={16} />
            {t("settings.newConnection")}
          </button>
        )}
      </div>

      {/* Form */}
      {showForm && puedeGestionar && (
        <div className="card p-6 animate-slide-up">
          <h2 className="section-title mb-4">{t("settings.addConnection")}</h2>
          <form method="post" onSubmit={handleCreate} className="space-y-4">
            {/* Platform selector */}
            <div>
              <label className="text-sm font-medium text-slate-700 dark:text-slate-300 mb-2 block">{t("settings.platform")}</label>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                {PLATFORM_OPTIONS.map((p) => (
                  <button key={p.value} type="button" onClick={() => setForm({ ...form, platform: p.value })}
                    className={`flex items-center gap-3 p-3 rounded-xl border-2 transition-all ${
                      form.platform === p.value ? "border-brand-500 bg-brand-50/40 dark:bg-brand-900/20" : "border-slate-200 dark:border-slate-700 hover:border-slate-300 dark:hover:border-slate-600"
                    }`}>
                    <div className="w-8 h-8 rounded-lg flex items-center justify-center text-white text-sm font-bold shrink-0"
                      style={{ backgroundColor: p.color }}>
                      {p.initial}
                    </div>
                    <div className="text-left">
                      <p className="text-sm font-semibold text-slate-800 dark:text-slate-200">{p.label}</p>
                      <p className="text-xs text-slate-400 dark:text-slate-500">{p.desc}</p>
                    </div>
                  </button>
                ))}
              </div>
            </div>

            {/* Guide */}
            {selectedPlatform && (
              <div className="bg-slate-50 dark:bg-slate-800/50 rounded-xl p-3.5 border border-slate-100 dark:border-slate-700">
                <button type="button" onClick={() => setShowGuide(showGuide === form.platform ? null : form.platform)}
                  className="flex items-center justify-between w-full text-left">
                  <span className="text-xs font-semibold text-slate-600 dark:text-slate-400">{t("settings.howToGet", { platform: selectedPlatform.label })}</span>
                  <ChevronDown size={14} className={`text-slate-400 transition-transform ${showGuide === form.platform ? "rotate-180" : ""}`} />
                </button>
                {showGuide === form.platform && (
                  <div className="mt-3 space-y-1.5">
                    {TOKEN_GUIDES[form.platform]?.steps.map((step, i) => (
                      <p key={i} className="text-xs text-slate-600 dark:text-slate-400 flex gap-2">
                        <span className="w-4 h-4 rounded-full bg-brand-100 text-brand-600 font-bold text-[10px] flex items-center justify-center shrink-0 mt-px">
                          {i + 1}
                        </span>
                        {step}
                      </p>
                    ))}
                    <a href={TOKEN_GUIDES[form.platform]?.link} target="_blank" rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 text-xs text-brand-600 hover:underline mt-2 font-medium">
                      {t("settings.openPortal")}
                    </a>
                  </div>
                )}
              </div>
            )}

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="text-xs font-medium text-slate-600 dark:text-slate-400 mb-1.5 block">{t("settings.accountId")}</label>
                <input required value={form.account_id} onChange={(e) => setForm({ ...form, account_id: e.target.value })}
                  className="input text-sm" placeholder="123456789" />
              </div>
              <div>
                <label className="text-xs font-medium text-slate-600 dark:text-slate-400 mb-1.5 block">{t("settings.accountName")}</label>
                <input value={form.account_name} onChange={(e) => setForm({ ...form, account_name: e.target.value })}
                  className="input text-sm" placeholder="Mi cuenta principal" />
              </div>
              <div className="col-span-2">
                <label className="text-xs font-medium text-slate-600 dark:text-slate-400 mb-1.5 block">{t("settings.accessToken")}</label>
                <input required type="password" value={form.access_token}
                  onChange={(e) => setForm({ ...form, access_token: e.target.value })}
                  className="input text-sm font-mono" placeholder="EAABxxxxxx..." autoComplete="off" />
              </div>
              <div className="col-span-2">
                <label className="text-xs font-medium text-slate-600 dark:text-slate-400 mb-1.5 block">
                  {t("settings.refreshToken")} <span className="text-slate-400 dark:text-slate-500 font-normal">({t("settings.optional")})</span>
                </label>
                <input type="password" value={form.refresh_token}
                  onChange={(e) => setForm({ ...form, refresh_token: e.target.value })}
                  className="input text-sm font-mono" autoComplete="off" />
              </div>
            </div>

            <div className="border-t border-slate-100 dark:border-slate-700 pt-4">
              <label className="text-xs font-medium text-slate-600 dark:text-slate-400 mb-1.5 block">
                {t("settings.confirmPassword")}
              </label>
              <input required type="password" value={form.current_password}
                onChange={(e) => setForm({ ...form, current_password: e.target.value })}
                className="input text-sm" autoComplete="current-password" />
              <p className="text-xs text-slate-400 dark:text-slate-500 mt-1">{t("settings.confirmPasswordSub")}</p>
            </div>

            <div className="flex gap-3 pt-1">
              <button type="submit" className="btn-primary">{t("settings.saveConnection")}</button>
              <button type="button" onClick={() => setShowForm(false)} className="btn-secondary">{t("common.cancel")}</button>
            </div>
          </form>
        </div>
      )}

      {/* Connections list */}
      <div className="space-y-3">
        {connections.length === 0 && !showForm ? (
          <div className="card p-14 flex flex-col items-center text-center">
            <div className="w-14 h-14 rounded-2xl bg-slate-100 dark:bg-slate-800 flex items-center justify-center mb-4">
              <Plus size={24} className="text-slate-400 dark:text-slate-500" aria-hidden />
            </div>
            <p className="text-sm font-semibold text-slate-700 dark:text-slate-200">{t("settings.noConnections")}</p>
            {/* Letra de 14 px y gris que se lee (era 11 px a 2,6:1, H-179). */}
            <p className="text-sm text-slate-600 dark:text-slate-300 mt-1 max-w-sm">{t("settings.noConnectionsSub")}</p>
            {!puedeGestionar && (
              <p className="text-sm text-slate-600 dark:text-slate-300 mt-2 max-w-sm">{t("settings.noConnectionsSinPermiso")}</p>
            )}
          </div>
        ) : (
          connections.map((c) => {
            const plat = PLATFORM_OPTIONS.find((p) => p.value === c.platform);
            const isDeleting = deletingId === c.id;
            return (
              <div key={c.id} className="card card-hover p-4">
                <div className="flex items-center gap-4">
                  <div className="w-10 h-10 rounded-xl flex items-center justify-center text-white font-bold text-sm shrink-0"
                    style={{ backgroundColor: plat?.color || "#6366f1" }}>
                    {plat?.initial || "?"}
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2">
                      <p className="font-semibold text-slate-800 dark:text-slate-200 text-sm">{plat?.label || c.platform}</p>
                      {c.is_active
                        ? <span className="badge badge-green flex items-center gap-1"><CheckCircle2 size={10} />{t("settings.active")}</span>
                        : <span className="badge badge-red flex items-center gap-1"><XCircle size={10} />{t("settings.inactive")}</span>}
                    </div>
                    <p className="text-xs text-slate-400 dark:text-slate-500 mt-0.5">
                      {c.account_name ? `${c.account_name} · ` : ""}{c.account_id}
                    </p>
                  </div>
                  {puedeGestionar && (
                    <button onClick={() => { setDeletingId(isDeleting ? null : c.id); setDeletePassword(""); }}
                      aria-label={t("settings.deleteConfirmBtn")}
                      className="w-8 h-8 rounded-lg flex items-center justify-center text-slate-400 hover:text-red-500 hover:bg-red-50 transition-all">
                      <Trash2 size={15} />
                    </button>
                  )}
                </div>
                {isDeleting && puedeGestionar && (
                  <div className="mt-3 pt-3 border-t border-slate-100 dark:border-slate-700 space-y-2 animate-slide-up">
                    <p className="text-xs text-slate-500 dark:text-slate-400">{t("settings.deleteConfirm")}</p>
                    <div className="flex items-center gap-2">
                      <input
                        type="password"
                        autoFocus
                        placeholder={t("settings.confirmPassword") as string}
                        value={deletePassword}
                        onChange={(e) => setDeletePassword(e.target.value)}
                        onKeyDown={(e) => { if (e.key === "Enter") handleDelete(c.id); }}
                        className="input text-sm flex-1"
                        autoComplete="current-password"
                      />
                      <button onClick={() => handleDelete(c.id)} className="btn-primary text-xs py-2 px-3 shrink-0">
                        {t("settings.deleteConfirmBtn")}
                      </button>
                      <button onClick={() => { setDeletingId(null); setDeletePassword(""); }} className="btn-secondary text-xs py-2 px-3 shrink-0">
                        {t("common.cancel")}
                      </button>
                    </div>
                  </div>
                )}
              </div>
            );
          })
        )}
      </div>

      {/* Security note */}
      <div className="bg-slate-50 dark:bg-slate-800/50 rounded-2xl border border-slate-100 dark:border-slate-700 p-4 flex gap-3">
        <div className="w-5 h-5 rounded-full bg-emerald-100 flex items-center justify-center shrink-0 mt-0.5">
          <CheckCircle2 size={12} className="text-emerald-600" />
        </div>
        <div>
          <p className="text-sm font-semibold text-slate-700 dark:text-slate-300">{t("settings.securityTitle")}</p>
          <p className="text-sm text-slate-600 dark:text-slate-400 mt-0.5 leading-relaxed">{t("settings.securitySub")}</p>
        </div>
      </div>
    </div>
  );
}
