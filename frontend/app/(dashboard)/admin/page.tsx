"use client";
import { MUNDOS } from "@/lib/mundos";
import { useEffect, useId, useRef, useState } from "react";
import { api } from "@/lib/api";
import { usePermissionGuard } from "@/hooks/usePermissionGuard";
import { useCurrentUserStore } from "@/store/currentUser";
import {
  Users, UserPlus, KeyRound, ShieldCheck,
  Loader2, XCircle, ChevronDown, UserCheck, UserX,
  Plus, Trash2, Pencil, X, Shield, History, Cpu, Store, Building2, Bot, Dices, Copy, Binoculars,
} from "lucide-react";
import { toast } from "sonner";
import { useTranslation } from "react-i18next";
import { ALCANCES, alcanceDe, nombreDeAlcance, type Alcance } from "@/lib/alcance";
import { agenciaElegida } from "@/lib/calendario/tipos";
import {
  FILTROS_DE_ROL, alfabetico, alternarTodas, filtrarPorRol, hayQueMirarElPase, motivoDeAlta, preguntaDelPase,
  puedeCambiarAutomatica, seleccionable, subtituloDeClaveNueva,
  type FiltroDeRol, type MotivoDeClave, type PaseDeAgencia, type PreguntaDelPase,
} from "@/lib/admin/usuarios";
import { claveAleatoria } from "@/lib/admin/clave";
import { alternarPermiso, cambiarElRolPierdeAjustes } from "@/lib/admin/permisos";
import { extractErrorDetail } from "@/lib/errors";
import AuditLogTab from "./AuditLogTab";
import ListaDePermisos from "./ListaDePermisos";
import AiUsageTab from "./AiUsageTab";
import MiniFerAdmin from "./MiniFerAdmin";
import UserActivityModal from "./UserActivityModal";
import { preguntar } from "@/store/preguntas";
import SinAcceso from "@/components/layout/SinAcceso";

type AdminTab = "usuarios" | "auditoria" | "ia";

// Dentro de la pestaña de usuarios: las personas y los logins de sucursal se
// listaban mezclados (29 personas perdidas entre 60 sucursales). Se separan en
// tres listas; la de Tienda todavía no tiene ninguna, llegan más adelante.
// Las cuentas externas (la agencia, 15/11/2026) van en la suya: son de afuera
// y se administran distinto (sin rol, solo ven el calendario de su mes).
// Los comerciales (0114, 15/12/2026) también: son del equipo y entran a «Mi
// competencia».
type ListaDeUsuarios = "personas" | "comerciales" | "externas" | "redex" | "tienda";

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

interface AdminUser {
  id: number;
  email: string;
  full_name: string;
  role_id: number | null;
  role_name: string | null;
  permissions: string[];
  /** Los mundos a los que entra: claves de lib/mundos.ts. Siempre hay al menos uno. */
  mundos?: string[];
  is_active: boolean;
  is_superuser: boolean;
  created_at: string | null;
  login_count: number;
  last_login_at: string | null;
  /** Sucursales asignadas. Vacío = es una persona, no un login de sucursal. */
  sucursales: string[];
  /** "redex" | "tienda" — null si no tiene sucursales. */
  sucursal_tipo: string | null;
  /** Cuenta externa (la agencia): solo ve su tablero y, si se le habilita, el calendario. */
  es_externo?: boolean;
  empresa?: string | null;
  /** Cuenta de un comercial (0114): del equipo, entra a «Mi competencia». */
  es_comercial?: boolean;
  /** Hasta dónde ve el calendario (0070, lib/alcance.ts). */
  calendario_alcance?: Alcance;
  /** Cuenta de agente (0092): no se le pide cambiar la contraseña. */
  clave_fija?: boolean;
}

/** El cartelito de una cuenta externa, en la lista y en el editor. */
function MarcaExterna({ empresa }: { empresa?: string | null }) {
  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-sky-100 px-1.5 py-0.5 text-[9px] font-bold uppercase text-sky-800 dark:bg-sky-500/15 dark:text-sky-200">
      <Building2 size={10} aria-hidden /> Externa{empresa ? ` · ${empresa}` : ""}
    </span>
  );
}

/** El cartelito de la cuenta de un comercial, en la lista. */
function MarcaComercial() {
  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-violet-100 px-1.5 py-0.5 text-[9px] font-bold uppercase text-violet-800 dark:bg-violet-500/15 dark:text-violet-200">
      <Binoculars size={10} aria-hidden /> Comercial
    </span>
  );
}

/** La opción de la lista para agregar una agencia que todavía no existe. */
/** Los botones de la fila de cada persona: el ícono y, desde lg, su palabra. */
const BOTON_DE_FILA = "inline-flex items-center gap-1 rounded-lg p-1.5 text-xs font-medium transition-all lg:px-2";

const AGENCIA_NUEVA = "__nueva__";

/**
 * La agencia de una cuenta externa (Ivan, 19/11/2026: "¿no debería ser una
 * selección?"): se elige de las que ya existen —Publicis, Another Monday,
 * Diseñadores y las de las demás cuentas externas— o se agrega una nueva.
 * Antes se escribía a mano, y con «Disenadores» sin ñ la cuenta quedaba en
 * otra agencia y no veía sus tarjetas. El servidor igual guarda una que ya
 * existe con el nombre que ya tiene.
 */
function ElegirAgencia({ valor, agencias, actual, onCambiar }: {
  valor: string;
  /** null = todavía no llegó la lista. Al editar, sin la cuenta que se edita. */
  agencias: string[] | null;
  /** Al editar: la agencia que la cuenta ya tiene guardada (sigue en la lista). */
  actual?: string | null;
  onCambiar: (empresa: string) => void;
}) {
  const { opciones, elegida: enLista, yaExiste } = agenciaElegida(agencias, valor, actual);
  const [escribiendo, setEscribiendo] = useState(false);
  // Escribiendo una nueva, o una guardada que no está en la lista.
  const nueva = escribiendo || (!!valor.trim() && agencias !== null && !enLista);
  const cargando = agencias === null && !!valor.trim();
  return (
    <div className="space-y-2">
      <div className="relative">
        <select
          required
          aria-label="Agencia"
          className="input w-full appearance-none pr-8 text-sm"
          value={nueva ? AGENCIA_NUEVA : (enLista ?? (cargando ? valor : ""))}
          onChange={(e) => {
            const v = e.target.value;
            setEscribiendo(v === AGENCIA_NUEVA);
            onCambiar(v === AGENCIA_NUEVA ? "" : v);
          }}
        >
          <option value="" disabled>{agencias ? "Elegí la agencia" : "Cargando agencias…"}</option>
          {cargando && <option value={valor}>{valor}</option>}
          {(opciones ?? []).map((a) => <option key={a} value={a}>{a}</option>)}
          <option value={AGENCIA_NUEVA}>Otra agencia (nueva)…</option>
        </select>
        <ChevronDown size={13} className="pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-500 dark:text-slate-400" />
      </div>
      {nueva && (
        <>
          <input
            required
            autoFocus={escribiendo}
            className="input w-full text-sm"
            maxLength={120}
            aria-label="Nombre de la agencia nueva"
            placeholder="Nombre de la agencia nueva"
            value={valor}
            onChange={(e) => onCambiar(e.target.value)}
          />
          {yaExiste && (
            <p className="text-xs text-slate-600 dark:text-slate-400">Ya existe: se guarda como «{yaExiste}».</p>
          )}
        </>
      )}
    </div>
  );
}

interface RoleItem {
  id: number;
  name: string;
  description: string;
  permissions: string[];
  is_system: boolean;
  view_only: boolean;
}

interface PermissionDef {
  key: string;
  description: string;
}

// ---------------------------------------------------------------------------
// «Cuenta automática» (0092), en el alta y al editar (H-147, 04/12/2026)
// ---------------------------------------------------------------------------
// Antes era un label con todo el texto tocable justo abajo del rol: un toque
// de más dejaba a una persona como cuenta de programa. Ahora va dentro de
// «Opciones avanzadas» (cerrado salvo que ya sea automática), solo el
// cuadradito y su nombre corto la tildan, y tildada avisa en ámbar.
function CasillaAutomatica({
  marcada, onCambiar, abierta = false,
}: {
  marcada: boolean;
  onCambiar: (v: boolean) => void;
  abierta?: boolean;
}) {
  const { t } = useTranslation();
  const id = useId();
  return (
    <details open={abierta} className="rounded-xl border border-slate-200 text-sm dark:border-slate-700">
      <summary className="cursor-pointer select-none rounded-xl px-3 py-2.5 font-medium text-slate-700 focus-visible:outline focus-visible:outline-2 focus-visible:outline-brand-500 dark:text-slate-200">
        {t("admin.opcionesAvanzadas")}
      </summary>
      <div className="space-y-1.5 border-t border-slate-100 px-3 py-2.5 dark:border-slate-800">
        <div className="flex items-center gap-2.5">
          <input id={`${id}-casilla`} type="checkbox" className="h-4 w-4 shrink-0 accent-brand-600"
            checked={marcada} aria-describedby={`${id}-bajada`}
            onChange={(e) => onCambiar(e.target.checked)} />
          <label htmlFor={`${id}-casilla`} className="cursor-pointer font-medium text-slate-800 dark:text-slate-200">
            {t("admin.cuentaAutomatica")}
          </label>
        </div>
        <p id={`${id}-bajada`} className="pl-[26px] text-xs leading-snug text-slate-600 dark:text-slate-400">
          {t("admin.cuentaAutomaticaBajada")}
        </p>
        {marcada && (
          <p className="ml-[26px] flex items-start gap-1.5 rounded-lg bg-amber-50 px-2.5 py-1.5 text-xs font-medium text-amber-900 dark:bg-amber-500/10 dark:text-amber-200">
            <Bot size={13} className="mt-px shrink-0" aria-hidden /> {t("admin.cuentaAutomaticaAviso")}
          </p>
        )}
      </div>
    </details>
  );
}

// ---------------------------------------------------------------------------
// User editor modal
// ---------------------------------------------------------------------------
function UserEditorModal({
  user, allRoles, allPerms, onClose, onSaved,
}: {
  user: AdminUser;
  allRoles: RoleItem[];
  allPerms: PermissionDef[];
  onClose: () => void;
  onSaved: () => void;
}) {
  const { t } = useTranslation();
  const [fullName, setFullName] = useState(user.full_name);
  const [email,    setEmail]    = useState(user.email);
  const [selected, setSelected] = useState<Set<string>>(new Set(user.permissions));
  const [mundos,   setMundos]   = useState<Set<string>>(new Set(user.mundos ?? []));
  // Cuenta externa (la agencia): sin rol y con solo ver el calendario de su
  // mes. El servidor le saca todo lo demás al marcarla (y no deja dárselo).
  const [externo,  setExterno]  = useState<boolean>(!!user.es_externo);
  const [empresa,  setEmpresa]  = useState<string>(user.empresa ?? "");
  // Cuenta de un comercial (0114): del equipo, con «Mi competencia».
  const [comercial, setComercial] = useState<boolean>(!!user.es_comercial);
  // «Cuenta automática» (H-147): antes no había cómo sacarla desde acá.
  const [automatica, setAutomatica] = useState<boolean>(!!user.clave_fija);
  // Las agencias que ya existen SIN contar esta cuenta (?menos=<id>), que es
  // como la guarda el servidor: si es la única de su agencia, se le puede
  // corregir cómo se escribe, y el panel no tiene que decir «Ya existe: se
  // guarda como» el nombre viejo (revisión del 19/11/2026). null = cargando.
  const [agencias, setAgencias] = useState<string[] | null>(null);
  useEffect(() => {
    if (!externo) return;
    let vigente = true;
    api.get<string[]>("/admin/agencias", { params: { menos: user.id } })
      .then(({ data }) => { if (vigente) setAgencias(data); })
      // Sin la lista igual se puede escribir la agencia («Otra agencia»).
      .catch(() => { if (vigente) setAgencias([]); });
    return () => { vigente = false; };
  }, [externo, user.id]);
  // Hasta dónde ve el calendario (16/11/2026): para cerrarlo a quien no lo
  // necesita entero, y para dárselo de a poco a la agencia (al dueño, por ejemplo).
  const alcanceInicial = alcanceDe(user);
  const [alcance, setAlcance] = useState<Alcance>(alcanceInicial);
  // Los mundos que quien edita puede dar: los suyos (un Super Admin, todos).
  const yo = useCurrentUserStore((s) => s.user);
  const puedoAutomatica = puedeCambiarAutomatica(yo, user);
  const puedoDar = new Set(yo?.is_superuser ? MUNDOS.map((m) => m.clave) : (yo?.mundos ?? []));
  const [saving,   setSaving]   = useState(false);
  // «¿Pasarlas también a «Publicis»?» (21/11/2026): mientras está, no se
  // guardó nada todavía. null = nada que preguntar.
  const [pregunta, setPregunta] = useState<PreguntaDelPase | null>(null);

  function toggleMundo(clave: string) {
    setMundos((prev) => {
      const next = new Set(prev);
      if (next.has(clave)) {
        // Sin ningún mundo no se puede entrar a la plataforma: el último no se
        // destilda. Para sacarle el acceso a alguien se desactiva la cuenta.
        if (next.size === 1) { toast.error("Tiene que quedar al menos un mundo."); return prev; }
        next.delete(clave);
      } else {
        next.add(clave);
      }
      return next;
    });
  }

  const role     = allRoles.find((r) => r.id === user.role_id) ?? null;
  const viewOnly = role?.view_only ?? false;
  // Un login de sucursal entra con el nombre del local, no con un mail. Mandar
  // ese "mail" al guardar hacía que el servidor rechazara TODO el guardado
  // (nombre y permisos incluidos): para las sucursales el campo no viaja.
  const esSucursal = user.sucursal_tipo != null || user.sucursales.length > 0;
  const visiblePerms = viewOnly ? allPerms.filter((p) => p.key.endsWith(".view")) : allPerms;


  // Con lo que necesita (lib/admin/permisos.ts, NECESITA; hoy nada: «Pedirle
  // cambios al Escuadrón» alcanza solo desde el 21/12/2026).
  function toggle(key: string) {
    setSelected((prev) => alternarPermiso(prev, key));
  }

  // Una externa nunca es automática: si se la pasa a externa, deja de serlo.
  const automaticaFinal = !externo && automatica;
  const cambiaAutomatica = puedoAutomatica && automaticaFinal !== !!user.clave_fija;

  async function save() {
    if (!fullName.trim()) { toast.error(t("admin.userEditor.nameRequired")); return; }
    if (!esSucursal && !email.trim()) { toast.error(t("admin.userEditor.emailRequired")); return; }
    if (externo && !empresa.trim()) { toast.error("Elegí de qué agencia es la cuenta externa."); return; }
    // Sacarle «automática» a una cuenta que ya entró: si es un programa, va
    // a quedar trabado pidiendo una contraseña nueva. Se pregunta antes de
    // guardar nada; si dicen que no, no se toca nada.
    if (user.clave_fija && !automaticaFinal && user.last_login_at) {
      const seguro = await preguntar({
        texto: t("admin.cuentaAutomaticaQuitarConfirm", { name: fullName.trim() || user.full_name }),
        si: t("admin.cuentaAutomaticaQuitarSi"),
      });
      if (!seguro) return;
    }
    // Antes de guardar nada (21/11/2026): si es la única cuenta de una agencia
    // que tiene tarjetas o plantillas y se le cambia la agencia, se pregunta
    // si se las lleva. Antes pasaban solas y el panel avisaba después: con
    // «Estudio Sur» -> Publicis elegida por error, Publicis se quedaba con
    // todo lo de Estudio Sur. Si es la única y lo demás lo dice el servidor.
    if (hayQueMirarElPase(user, externo, empresa)) {
      setSaving(true);
      let pase: PaseDeAgencia;
      try {
        ({ data: pase } = await api.get<PaseDeAgencia>(
          `/admin/users/${user.id}/pase-de-agencia`, { params: { empresa: empresa.trim() } }));
      } catch (err: any) {
        // Sin saberlo no se guarda: no se puede preguntar.
        toast.error(err?.response?.data?.detail ?? `No se pudo ver qué tiene «${user.empresa}». Probá de nuevo.`);
        setSaving(false);
        return;
      }
      setSaving(false);
      const p = preguntaDelPase(fullName.trim(), pase);
      if (p) { setPregunta(p); return; }
    }
    await guardar(false);
  }

  /** Guarda todo. `pasarTarjetas`: la respuesta a la pregunta de arriba. */
  async function guardar(pasarTarjetas: boolean) {
    setPregunta(null);
    setSaving(true);
    try {
      await api.patch(`/admin/users/${user.id}`, esSucursal ? { full_name: fullName } : { full_name: fullName, email });
      // Sacarla va antes de pasarla a externa (a una externa el servidor ya
      // no la deja tocar); ponerla, después de que deja de serlo.
      if (cambiaAutomatica && !automaticaFinal) {
        await api.patch(`/admin/users/${user.id}/clave-fija`, { clave_fija: false });
      }
      // Externa o del equipo, antes que los permisos: al pasarla a externa el
      // servidor le saca lo que no le corresponde.
      if (externo !== !!user.es_externo || (externo && empresa.trim() !== (user.empresa ?? ""))) {
        const { data } = await api.patch<{ empresa: string | null; tarjetas_pasadas?: number; plantillas_pasadas?: number }>(
          `/admin/users/${user.id}/externo`,
          { es_externo: externo, empresa: externo ? empresa.trim() : null, pasar_tarjetas: pasarTarjetas });
        // Si se dijo «Sí, pasarlas», cuántas pasaron a la agencia nueva: que
        // quien administra lo vea hecho (19/11/2026). Las de un tablero no
        // se mueven nunca.
        const contar = (n: number | undefined, una: string, varias: string) => (n ? `${n} ${n === 1 ? una : varias}` : "");
        const pasadas = [
          contar(data.tarjetas_pasadas, "tarjeta", "tarjetas"), contar(data.plantillas_pasadas, "plantilla", "plantillas"),
        ].filter(Boolean);
        const una = (data.tarjetas_pasadas ?? 0) + (data.plantillas_pasadas ?? 0) === 1;
        if (pasadas.length) toast.info(`${pasadas.join(" y ")} de «${user.empresa}» ${una ? "pasó" : "pasaron"} a «${data.empresa}».`);
      }
      if (cambiaAutomatica && automaticaFinal) {
        await api.patch(`/admin/users/${user.id}/clave-fija`, { clave_fija: true });
      }
      // Después de lo de externa: al pasarla a externa el servidor la deja en
      // "No lo ve", y si acá se eligió otra cosa, manda esto.
      // Al pasar a externa el servidor ya la dejó en "No lo ve": el alcance
      // viaja solo si acá se eligió otra cosa a propósito. Antes viajaba el
      // "Todo" que traía la cuenta y la agencia quedaba viendo el calendario entero.
      const alcanceEnServidor: Alcance = externo && !user.es_externo ? "nada" : alcanceInicial;
      if (alcance !== alcanceEnServidor) {
        await api.patch(`/admin/users/${user.id}/alcance`, { calendario_alcance: alcance });
      }
      // Los mundos van antes que los permisos: uno se los puede cambiar a sí
      // mismo, y los permisos propios no (el servidor lo rechaza y corta acá).
      const distintos = (a: Set<string>, b: Set<string>) => a.size !== b.size || [...a].some((x) => !b.has(x));
      // A una agencia no: no elige mundos (el servidor contesta 422).
      const cambiaronMundos = !externo && distintos(mundos, new Set(user.mundos ?? []));
      if (cambiaronMundos) {
        await api.patch(`/admin/users/${user.id}/mundos`, { mundos: [...mundos] });
        // Si se editó a sí misma, el menú y el mundo en el que está tienen que
        // enterarse ya, no en la próxima recarga.
        if (useCurrentUserStore.getState().user?.id === user.id) void useCurrentUserStore.getState().refetch();
      }
      // Comercial o no (una externa nunca: el servidor la desmarca al pasarla).
      // Antes que los permisos: al marcarla el servidor le suma «Mi competencia».
      const comercialFinal = !externo && comercial;
      if (comercialFinal !== !!user.es_comercial && !(externo && !user.es_externo)) {
        await api.patch(`/admin/users/${user.id}/comercial`, { es_comercial: comercialFinal });
      }
      // Los permisos viajan solo si cambiaron: los propios el servidor no deja
      // tocarlos, y mandarlos igual daba error aunque nadie los hubiera tocado.
      // A una externa no: tiene los suyos fijos.
      if (!externo && distintos(selected, new Set(user.permissions))) {
        try {
          await api.patch(`/admin/users/${user.id}/permissions`, { permissions: [...selected] });
        } catch (err: any) {
          toast.error(err?.response?.data?.detail ?? t("admin.userEditor.permissionsSaveError"));
          return;
        }
      }
      toast.success(t("admin.userEditor.updated"));
      onSaved();
      onClose();
    } catch (err) {
      toast.error(extractErrorDetail(err, t("admin.userEditor.saveError")));
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-sm p-4">
      <div className="bg-white dark:bg-slate-900 rounded-2xl shadow-xl w-full max-w-2xl max-h-[90vh] flex flex-col">
        {/* Header */}
        <div className="flex items-center gap-3 px-6 py-4 border-b border-slate-100 dark:border-slate-800">
          <Pencil size={16} className="text-brand-500" />
          <h2 className="text-base font-semibold text-slate-800 dark:text-slate-100">{t("admin.userEditor.title")}</h2>
          <button onClick={onClose} className="ml-auto text-slate-400 hover:text-slate-600 dark:hover:text-slate-300"><X size={18} /></button>
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto px-6 py-5 space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-500 dark:text-slate-400 mb-1">{t("admin.userEditor.fullName")}</label>
              <input
                className="input text-sm w-full"
                value={fullName}
                maxLength={255}
                onChange={(e) => setFullName(e.target.value)}
                placeholder={t("admin.userEditor.fullName")}
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-500 dark:text-slate-400 mb-1">
                {esSucursal ? t("admin.userEditor.usuarioLocal") : t("admin.userEditor.email")}
              </label>
              <input
                type={esSucursal ? "text" : "email"}
                className="input text-sm w-full disabled:opacity-60"
                value={email}
                disabled={esSucursal}
                onChange={(e) => setEmail(e.target.value)}
                placeholder={t("admin.userEditor.emailPlaceholder")}
              />
              {esSucursal && (
                <p className="mt-1 text-[11px] text-slate-400 dark:text-slate-500">{t("admin.userEditor.sucursalSinMail")}</p>
              )}
            </div>
          </div>

          {/* Mundos: a qué negocios entra. Cada mundo es la plataforma entera
              para ese negocio. Con uno solo entra derecho; con varios, elige.
              Una cuenta de agencia no elige (25/11/2026): ve su trabajo de
              cualquier mundo. */}
          {externo ? (
            <p className="rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-600 dark:bg-slate-800/60 dark:text-slate-300">
              Una cuenta de agencia no elige mundos: ve en su tablero lo que le piden de cualquier mundo.
            </p>
          ) : (
          <div>
            <p className="text-xs font-semibold text-slate-500 dark:text-slate-400 uppercase tracking-wide mb-1">Mundos</p>
            <p className="text-[11px] text-slate-400 dark:text-slate-500 mb-2">
              {user.is_superuser
                ? "Un Super Admin entra a todos los mundos, estén tildados o no."
                : "A qué negocios entra. En cada mundo ve solo lo de ese negocio: su calendario, sus tareas, sus cenefas y sus herramientas. Con uno solo entra directo; con varios, elige al entrar. Qué puede hacer adentro lo siguen diciendo los permisos de abajo."}
            </p>
            <div className="flex flex-wrap gap-2">
              {MUNDOS.map((m) => {
                const activo = mundos.has(m.clave);
                // Nadie da un mundo al que no entra (el servidor lo rechaza):
                // se ve, pero no se puede tildar. Sacarlo sí, si ya lo tenía.
                const ajeno = !activo && !(user.mundos ?? []).includes(m.clave) && !puedoDar.has(m.clave);
                return (
                  <button
                    key={m.clave}
                    type="button"
                    onClick={() => toggleMundo(m.clave)}
                    disabled={ajeno}
                    aria-pressed={activo}
                    title={ajeno ? "No entrás a este mundo: no lo podés dar" : undefined}
                    className={`flex items-center gap-2 rounded-lg border px-3 py-1.5 text-sm font-medium transition disabled:cursor-not-allowed disabled:opacity-40 ${
                      activo
                        ? "border-brand-500 bg-brand-50 text-brand-800 dark:bg-brand-950/40 dark:text-brand-200"
                        : "border-slate-200 text-slate-500 hover:border-slate-300 dark:border-slate-700 dark:text-slate-400"
                    }`}
                  >
                    <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: m.color, opacity: activo ? 1 : 0.35 }} />
                    {m.nombre}
                  </button>
                );
              })}
            </div>
            {MUNDOS.some((m) => !puedoDar.has(m.clave)) && (
              <p className="mt-1.5 text-[11px] text-slate-400 dark:text-slate-500">
                Los apagados son mundos a los que vos no entrás: solo los puede dar quien entra a ellos.
              </p>
            )}
          </div>
          )}

          {/* Cuenta de un comercial (0114): del equipo, entra a «Mi competencia». */}
          {!user.is_superuser && !esSucursal && !externo && (
            <div className="rounded-xl border border-violet-200 bg-violet-50/60 p-3 dark:border-violet-500/25 dark:bg-violet-500/5">
              <label className="flex cursor-pointer items-start gap-2.5">
                <input
                  type="checkbox"
                  checked={comercial}
                  onChange={(e) => {
                    const v = e.target.checked;
                    setComercial(v);
                    // Al marcarla se le suma «Mi competencia»; desmarcarla no le saca nada.
                    if (v) setSelected((prev) => new Set([...prev, "mi_competencia.view"]));
                  }}
                  className="mt-0.5 h-4 w-4 rounded border-slate-300 accent-violet-600"
                />
                <span>
                  <span className="block text-sm font-semibold text-slate-800 dark:text-slate-100">Cuenta de un comercial</span>
                  <span className="block text-xs leading-snug text-slate-600 dark:text-slate-300">
                    Entra directo a «Mi competencia»: las campañas de la competencia de lo que sigue, y su perfil para el
                    Escuadrón. Lo demás se le da con los permisos de abajo, como a cualquiera del equipo.
                  </span>
                </span>
              </label>
            </div>
          )}

          {/* Cuenta externa: la agencia o un diseñador de afuera. */}
          {!user.is_superuser && !esSucursal && (
            <div className="rounded-xl border border-sky-200 bg-sky-50/60 p-3 dark:border-sky-500/25 dark:bg-sky-500/5">
              <label className="flex cursor-pointer items-start gap-2.5">
                <input
                  type="checkbox"
                  checked={externo}
                  onChange={(e) => {
                    const v = e.target.checked;
                    setExterno(v);
                    setPregunta(null);
                    // El selector de abajo muestra lo que va a quedar: una
                    // cuenta que pasa a externa arranca sin calendario.
                    setAlcance(v && !user.es_externo ? "nada" : alcanceInicial);
                  }}
                  className="mt-0.5 h-4 w-4 rounded border-slate-300 accent-sky-600"
                />
                <span>
                  <span className="block text-sm font-semibold text-slate-800 dark:text-slate-100">Cuenta externa (agencia o diseñador de afuera)</span>
                  {/* Lo que explica qué ve una cuenta externa: en 12 px y oscuro
                      (en 11 px gris claro no se leía). */}
                  <span className="block text-xs leading-snug text-slate-600 dark:text-slate-300">
                    Entra a su tablero de tarjetas. El calendario lo ve solo si se lo habilitás abajo, y de él solo
                    sus tareas. No ve avisos, notas internas ni ninguna herramienta, y no se le pueden dar permisos de gestión.
                  </span>
                </span>
              </label>
              {externo && (
                <div className="mt-2.5">
                  <span className="mb-1 block text-xs font-medium text-slate-600 dark:text-slate-400">Agencia</span>
                  <ElegirAgencia
                    valor={empresa} agencias={agencias} actual={user.empresa}
                    onCambiar={(v) => { setEmpresa(v); setPregunta(null); }}
                  />
                </div>
              )}
            </div>
          )}

          {/* «Cuenta automática» (H-147): abierta si ya lo es, para que se vea y se pueda sacar. */}
          {puedoAutomatica && !externo && (
            <CasillaAutomatica marcada={automatica} onCambiar={setAutomatica} abierta={!!user.clave_fija} />
          )}

          {/* Hasta dónde ve el calendario: para todos, del equipo o de afuera. */}
          {!user.is_superuser && !esSucursal && (
            <div>
              <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">Calendario</p>
              <p className="mb-2 text-xs leading-snug text-slate-600 dark:text-slate-300">
                Hasta dónde ve el calendario. «1 mes» es el mes actual (y la última semana del anterior); «2 meses»
                suma el que viene. Su tablero de tarjetas lo ve siempre, aunque elijas «No lo ve».
              </p>
              <div className="flex flex-wrap gap-1.5" role="radiogroup" aria-label="Hasta dónde ve el calendario">
                {ALCANCES.map((a) => (
                  <button
                    key={a.valor}
                    type="button"
                    role="radio"
                    aria-checked={alcance === a.valor}
                    onClick={() => setAlcance(a.valor)}
                    title={a.bajada}
                    className={`min-h-[40px] rounded-xl border px-3 text-sm font-semibold transition ${
                      alcance === a.valor
                        ? "border-brand-600 bg-brand-600 text-white"
                        : "border-slate-300 bg-white text-slate-700 hover:border-brand-400 dark:border-slate-600 dark:bg-slate-900 dark:text-slate-200"
                    }`}
                  >
                    {a.nombre}
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Permisos individuales — se prenden/apagan por usuario, no por rol */}
          {externo ? (
            <p className="rounded-xl bg-slate-50 px-3 py-2.5 text-xs text-slate-600 dark:bg-slate-800/50 dark:text-slate-300">
              Una cuenta externa tiene tres permisos fijos: su tablero (tablero.view), sus tareas (tareas.view) y el calendario (calendario.view), que ve solo si se lo habilitás.
            </p>
          ) : (
          <div>
            <p className="text-xs font-semibold text-slate-500 dark:text-slate-400 uppercase tracking-wide mb-1">{t("admin.roleEditor.permissionsLabel")}</p>
            {viewOnly && (
              <p className="text-[11px] text-amber-600 dark:text-amber-400 mb-2">{t("admin.userEditor.viewOnlyNotice")}</p>
            )}
            <ListaDePermisos permisos={visiblePerms} elegidos={selected} alternar={toggle} />
          </div>
          )}
        </div>

        {/* Footer. Con la pregunta de las tarjetas de su agencia (21/11/2026),
            la pregunta va acá, donde se iba a tocar «Guardar»: todavía no se
            guardó nada, y «Volver» deja seguir editando. */}
        {pregunta ? (
          <div role="alertdialog" aria-labelledby="pregunta-del-pase"
            className="space-y-3 border-t border-amber-200 bg-amber-50 px-6 py-4 dark:border-amber-500/25 dark:bg-amber-500/10">
            <p id="pregunta-del-pase" className="text-sm font-medium text-slate-800 dark:text-slate-100">{pregunta.texto}</p>
            <div className="flex flex-wrap justify-end gap-2">
              <button onClick={() => setPregunta(null)} disabled={saving} className="btn-secondary text-sm px-4 py-2">
                Volver
              </button>
              <button onClick={() => guardar(false)} disabled={saving} className="btn-secondary text-sm px-4 py-2">
                {pregunta.no}
              </button>
              <button onClick={() => guardar(true)} disabled={saving}
                className="btn-primary text-sm px-4 py-2 flex items-center gap-2">
                {saving && <Loader2 size={13} className="animate-spin" />}
                {pregunta.si}
              </button>
            </div>
          </div>
        ) : (
          <div className="flex justify-end gap-2 px-6 py-4 border-t border-slate-100 dark:border-slate-800">
            <button onClick={onClose} className="btn-secondary text-sm px-4 py-2">{t("common.cancel")}</button>
            <button onClick={save} disabled={saving} aria-busy={saving} className="btn-primary text-sm px-4 py-2 flex items-center gap-2">
              {saving && <Loader2 size={13} className="animate-spin" />}
              {saving ? t("admin.userEditor.saving", "Guardando…") : t("common.save")}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Role editor modal
// ---------------------------------------------------------------------------
function RoleEditorModal({
  role, allPerms, onClose, onSaved,
}: {
  role: RoleItem | null;    // null = create new
  allPerms: PermissionDef[];
  onClose: () => void;
  onSaved: () => void;
}) {
  const { t } = useTranslation();
  const [name,        setName]        = useState(role?.name ?? "");
  const [description, setDescription] = useState(role?.description ?? "");
  const [selected,    setSelected]    = useState<Set<string>>(new Set(role?.permissions ?? []));
  const [saving,      setSaving]      = useState(false);


  // Con lo que necesita (lib/admin/permisos.ts, NECESITA; hoy nada: «Pedirle
  // cambios al Escuadrón» alcanza solo desde el 21/12/2026).
  function toggle(key: string) {
    setSelected((prev) => alternarPermiso(prev, key));
  }

  async function save() {
    if (!name.trim()) { toast.error(t("admin.roleEditor.nameRequired")); return; }
    setSaving(true);
    try {
      if (role) {
        await api.patch(`/admin/roles/${role.id}`, {
          description,
          permissions: [...selected],
          ...(!role.is_system ? { name } : {}),
        });
        toast.success(t("admin.roleEditor.updated"));
      } else {
        await api.post("/admin/roles", { name, description, permissions: [...selected] });
        toast.success(t("admin.roleEditor.created", { name }));
      }
      onSaved();
      onClose();
    } catch (err: any) {
      toast.error(err?.response?.data?.detail ?? t("admin.roleEditor.saveError"));
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-sm p-4">
      <div className="bg-white dark:bg-slate-900 rounded-2xl shadow-xl w-full max-w-2xl max-h-[90vh] flex flex-col">
        {/* Header */}
        <div className="flex items-center gap-3 px-6 py-4 border-b border-slate-100 dark:border-slate-800">
          <Shield size={18} className="text-brand-500" />
          <h2 className="text-base font-semibold text-slate-800 dark:text-slate-100">
            {role ? t("admin.roleEditor.editTitle", { name: role.name }) : t("admin.roleEditor.createTitle")}
          </h2>
          <button onClick={onClose} className="ml-auto text-slate-400 hover:text-slate-600 dark:hover:text-slate-300"><X size={18} /></button>
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto px-6 py-4 space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-500 dark:text-slate-400 mb-1">{t("admin.roleEditor.nameLabel")}</label>
              <input
                className="input text-sm w-full"
                placeholder={t("admin.roleEditor.namePlaceholder")}
                value={name}
                onChange={(e) => setName(e.target.value)}
                disabled={role?.is_system}
              />
              {role?.is_system && <p className="text-[10px] text-slate-400 mt-1">{t("admin.roleEditor.systemNoRename")}</p>}
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-500 dark:text-slate-400 mb-1">{t("admin.roleEditor.descriptionLabel")}</label>
              <input
                className="input text-sm w-full"
                placeholder={t("admin.roleEditor.descriptionPlaceholder")}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
              />
            </div>
          </div>

          {/* Permissions */}
          <div>
            <p className="text-xs font-semibold text-slate-500 dark:text-slate-400 uppercase tracking-wide mb-3">{t("admin.roleEditor.permissionsLabel")}</p>
            <ListaDePermisos permisos={allPerms} elegidos={selected} alternar={toggle} />
          </div>
        </div>

        {/* Footer */}
        <div className="flex items-center justify-between px-6 py-4 border-t border-slate-100 dark:border-slate-800">
          <p className="text-xs text-slate-400 dark:text-slate-500">{t("admin.roleEditor.permsSelected", { count: selected.size })}</p>
          <div className="flex gap-2">
            <button onClick={onClose} className="btn-secondary text-sm px-4 py-2">{t("common.cancel")}</button>
            <button onClick={save} disabled={saving} className="btn-primary text-sm px-4 py-2 flex items-center gap-2">
              {saving && <Loader2 size={13} className="animate-spin" />}
              {role ? t("admin.roleEditor.saveChanges") : t("admin.roleEditor.createRole")}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

export default function AdminPage() {
  const { t, i18n } = useTranslation();
  // "platform.admin" (no requireSuperuser) — el backend (_require_admin_panel
  // en admin.py) ya permite entrar a un Admin no-superuser con ese permiso;
  // el guard client-side tiene que reflejar el mismo criterio, sino un Admin
  // real queda con acceso solo por API directa y nunca desde la UI.
  const { allowed, checked } = usePermissionGuard({ permission: "platform.admin" });
  const [users,       setUsers]       = useState<AdminUser[]>([]);
  const [roles,       setRoles]       = useState<RoleItem[]>([]);
  const [allPerms,    setAllPerms]    = useState<PermissionDef[]>([]);
  const [loading,     setLoading]     = useState(true);
  const [showForm,    setShowForm]    = useState(false);
  const [editingRole, setEditingRole] = useState<RoleItem | null | "new">(undefined as any);
  const [editingUser, setEditingUser] = useState<AdminUser | null>(null);
  // El cartel con la contraseña (al resetearla y, desde H-147, al crear la
  // cuenta: antes no se volvía a ver y no había cómo pasársela). Queda hasta
  // que lo cierran.
  const [tempPwd,     setTempPwd]     = useState<{ userId: number; pwd: string; nombre?: string; motivo: MotivoDeClave } | null>(null);
  const cartelClave = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (tempPwd) cartelClave.current?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [tempPwd]);
  const [activeTab,   setActiveTab]   = useState<AdminTab>("usuarios");
  const [lista,       setLista]       = useState<ListaDeUsuarios>("personas");
  const [activityUser, setActivityUser] = useState<AdminUser | null>(null);
  // Filtrar por rol y elegir varias para eliminarlas juntas (20/11/2026).
  const [filtroRol, setFiltroRol] = useState<FiltroDeRol>("todos");
  const [elegidas, setElegidas] = useState<Set<number>>(new Set());
  const [eliminando, setEliminando] = useState(false);
  // Las agencias que ya existen, para elegir la de una cuenta externa nueva
  // (19/11/2026). Al editar una, el editor pide la lista sin ella (?menos).
  // null = todavía no llegaron.
  const [agencias, setAgencias] = useState<string[] | null>(null);

  const [form, setForm] = useState({
    email: "", full_name: "", password: "",
    role_id: "" as string | number,
    // Cuenta externa (la agencia): sin rol y con su empresa. Sin mundos
    // (25/11/2026, Ivan: "sería al pedo"): ve su trabajo de cualquiera.
    es_externo: false, empresa: "",
    // Cuenta de un comercial (0114, Ivan 15/12/2026): sin rol, arranca con
    // «Mi competencia» y sin ver el calendario.
    es_comercial: false,
    // Cuenta de agente (0092, Ivan 25/11/2026): sin cambio de contraseña, ni
    // la primera vez ni cada 60 días. Solo la ve el superadmin.
    clave_fija: false,
  });
  // Mientras se crea: el botón dice «Creando…» y no se manda dos veces
  // (Ivan, 25/11/2026: "no me muestra que esté cargando ni nada").
  const [creando, setCreando] = useState(false);
  const yo = useCurrentUserStore((s) => s.user);

  // Superadmin no se ofrece como rol asignable desde el panel — es un flag
  // reservado para la cuenta principal, no algo que se elija en un select.
  const assignableRoles = roles.filter((r) => r.name !== "Superadmin");

  // Un login de sucursal es un User igual que los demás: lo único que lo
  // distingue es tener una asignación (LocalAsignacion), que el backend
  // devuelve en `sucursales` junto con su tipo.
  const esSucursal = (u: AdminUser) => u.sucursales.length > 0;
  const usuariosPorLista: Record<ListaDeUsuarios, AdminUser[]> = {
    personas: users.filter((u) => !esSucursal(u) && !u.es_externo && !u.es_comercial),
    comerciales: users.filter((u) => !esSucursal(u) && !u.es_externo && !!u.es_comercial),
    externas: users.filter((u) => !!u.es_externo),
    redex:    users.filter((u) => esSucursal(u) && u.sucursal_tipo !== "tienda"),
    tienda:   users.filter((u) => esSucursal(u) && u.sucursal_tipo === "tienda"),
  };
  // En orden alfabético; el filtro de rol vale para las personas (las
  // externas y las sucursales no llevan rol).
  const conRoles = lista === "personas";
  const usuariosVisibles = alfabetico(filtrarPorRol(usuariosPorLista[lista], conRoles ? filtroRol : "todos"));
  const cuantasPorRol = (f: FiltroDeRol) => filtrarPorRol(usuariosPorLista.personas, f).length;
  const seleccionables = usuariosVisibles.filter((u) => seleccionable(u, yo?.id)).map((u) => u.id);
  // Solo cuentan las que se ven; y cambiar de lista o de filtro vacía la
  // selección (en el mismo clic), así no queda nada elegido escondido.
  const elegidasVisibles = seleccionables.filter((id) => elegidas.has(id));
  const todasElegidas = seleccionables.length > 0 && elegidasVisibles.length === seleccionables.length;
  function alternarUna(id: number) {
    setElegidas((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id); else next.add(id);
      return next;
    });
  }

  // No disparamos /admin/* hasta confirmar que el usuario tiene acceso al
  // panel (superuser o permiso platform.admin) — evita requests innecesarios
  // (y un toast de error confuso) para cualquier logueado que entre sin serlo.
  useEffect(() => {
    if (!checked) return;
    if (allowed) {
      load();
    } else {
      setLoading(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [checked, allowed]);

  async function load() {
    setLoading(true);
    // Aparte: si no llega, igual se puede escribir una agencia (la opción
    // «Otra agencia»), y el servidor la guarda como ya existe si es la misma.
    api.get<string[]>("/admin/agencias").then(({ data }) => setAgencias(data)).catch(() => setAgencias([]));
    try {
      const [u, r, p] = await Promise.all([
        api.get("/admin/users"),
        api.get("/admin/roles"),
        api.get("/admin/permissions"),
      ]);
      setUsers(u.data);
      setRoles(r.data);
      setAllPerms(p.data);
    } catch {
      toast.error(t("admin.loadError"));
    } finally {
      setLoading(false);
    }
  }

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    if (creando) return;
    setCreando(true);
    try {
      const { data } = await api.post<{ id: number }>("/admin/users", form.es_externo
        ? {
          email: form.email, full_name: form.full_name, password: form.password,
          es_externo: true, empresa: form.empresa.trim(),
        }
        : form.es_comercial
        ? { email: form.email, full_name: form.full_name, password: form.password, es_comercial: true }
        : {
          email: form.email, full_name: form.full_name, password: form.password,
          role_id: form.role_id === "" ? null : Number(form.role_id),
          clave_fija: form.clave_fija,
        });
      // Antes de limpiar el formulario: la contraseña sale de ahí.
      setTempPwd({ userId: data.id, pwd: form.password, nombre: form.full_name.trim(), motivo: motivoDeAlta(form) });
      toast.success(t("admin.createForm.created"));
      setShowForm(false);
      if (form.es_externo) setLista("externas");
      else if (form.es_comercial) setLista("comerciales");
      setForm({ email: "", full_name: "", password: "", role_id: "", es_externo: false, empresa: "", es_comercial: false, clave_fija: false });
      await load();
    } catch (err) {
      // En palabras también el de la validación (H-148: el nombre largo).
      toast.error(extractErrorDetail(err, t("admin.createForm.createError")));
    } finally {
      setCreando(false);
    }
  }

  async function handleResetPassword(userId: number) {
    if (!(await preguntar({ texto: t("admin.resetPasswordConfirm"), si: t("admin.resetPasswordSi") }))) return;
    try {
      const { data } = await api.post(`/admin/users/${userId}/reset-password`);
      setTempPwd({ userId, pwd: data.temp_password, motivo: "reset" });
    } catch (err: any) {
      toast.error(err?.response?.data?.detail ?? t("admin.resetPasswordError"));
    }
  }

  async function copiarClave(pwd: string) {
    try {
      if (!navigator.clipboard) throw new Error("sin portapapeles");
      await navigator.clipboard.writeText(pwd);
      toast.success(t("admin.tempPassword.copiada"));
    } catch {
      toast.error(t("admin.tempPassword.noSeCopio"));
    }
  }

  async function handleAssignRole(userId: number, roleId: string) {
    // Cambiar el rol reemplaza todos sus permisos por los del rol nuevo (H-011):
    // si se le habían ajustado a mano, se pregunta antes de perderlos. Mientras
    // tanto el selector sigue en el rol de antes (es controlado).
    const cuenta = users.find((u) => u.id === userId);
    if (cuenta && cambiarElRolPierdeAjustes(cuenta.permissions, roles.find((r) => r.id === cuenta.role_id))) {
      const nuevo = roleId === "" ? t("admin.noRole") : roles.find((r) => String(r.id) === roleId)?.name ?? roleId;
      if (!(await preguntar({
        texto: `¿Pasar a ${cuenta.full_name || cuenta.email} a «${nuevo}»?`,
        detalle: "Sus permisos pasan a ser los del rol nuevo: se pierden los que se le ajustaron a mano. " +
          "Si querés conservarlos, cambiá los permisos uno por uno con «Editar».",
        si: "Cambiar el rol",
      }))) return;
    }
    try {
      await api.patch(`/admin/users/${userId}/role`, {
        role_id: roleId === "" ? null : Number(roleId),
      });
      toast.success(t("admin.roleUpdated"));
      await load();
    } catch (err) {
      toast.error(extractErrorDetail(err, t("admin.roleAssignError")));
    }
  }

  async function cambiarActiva(user: AdminUser, activa: boolean): Promise<boolean> {
    try {
      await api.patch(`/admin/users/${user.id}/activate`, { is_active: activa });
      setUsers((prev) => prev.map((u) => u.id === user.id ? { ...u, is_active: activa } : u));
      return true;
    } catch (err: any) {
      toast.error(err?.response?.data?.detail ?? t("admin.toggleActiveError"));
      return false;
    }
  }

  // Desactivar pregunta antes y avisa con «Deshacer» (H-049, 18/12/2026:
  // Martina desactivó a Carla con un toque, sin pregunta ni aviso, y el
  // ícono verde no decía qué hacía). Activar no pregunta: no deja a nadie afuera.
  async function handleToggleActive(user: AdminUser) {
    const quien = user.full_name || user.email;
    const reactivar = async () => {
      if (await cambiarActiva(user, true)) toast.success(t("admin.reactivated", { quien }));
    };
    if (!user.is_active) { await reactivar(); return; }
    if (!(await preguntar({
      texto: t("admin.deactivateAsk", { quien }),
      detalle: t("admin.deactivateDetail"),
      si: t("admin.rowDeactivate"),
      peligro: true,
    }))) return;
    if (await cambiarActiva(user, false)) {
      toast.success(t("admin.deactivated", { quien }), {
        duration: 10_000,
        action: { label: t("admin.undo"), onClick: () => void reactivar() },
      });
    }
  }

  // Eliminar una cuenta (Ivan, 20/11/2026). No se deshace: se pregunta con
  // el nombre y se recuerda que desactivar alcanza si solo no tiene que entrar.
  async function handleDeleteUser(user: AdminUser) {
    const quien = user.full_name || user.email;
    if (!(await preguntar({
      texto: `¿Eliminar a ${quien}?`,
      detalle: "Se borra la cuenta y no se puede deshacer. Lo que hizo (tareas, entregas, comentarios) queda, sin su nombre.\n\n" +
        "Si solo querés que no entre más, desactivala.",
      si: "Eliminar la cuenta",
      peligro: true,
    }))) return;
    try {
      await api.delete(`/admin/users/${user.id}`);
      setUsers((prev) => prev.filter((u) => u.id !== user.id));
      toast.success(`Listo: ${quien} se eliminó.`);
    } catch (err: any) {
      toast.error(err?.response?.data?.detail ?? "No se pudo eliminar la cuenta");
    }
  }

  // Varias de una vez: cada una con sus reglas en el servidor; las que no se
  // pueden quedan y se dice por qué.
  async function handleDeleteSelected() {
    const ids = elegidasVisibles;
    if (ids.length === 0) return;
    const nombres = usuariosVisibles.filter((u) => ids.includes(u.id)).map((u) => u.full_name || u.email);
    const lista5 = nombres.slice(0, 5).join(", ") + (nombres.length > 5 ? ` y ${nombres.length - 5} más` : "");
    if (!(await preguntar({
      texto: `¿Eliminar ${ids.length === 1 ? "1 cuenta" : `${ids.length} cuentas`}? ${lista5}.`,
      detalle: "Se borran y no se puede deshacer. Lo que hicieron (tareas, entregas, comentarios) queda, sin su nombre.\n\n" +
        "Si solo querés que no entren más, desactivalas.",
      si: ids.length === 1 ? "Eliminar la cuenta" : `Eliminar ${ids.length} cuentas`,
      peligro: true,
    }))) return;
    setEliminando(true);
    try {
      const { data } = await api.post("/admin/users/eliminar", { ids });
      const fuera = new Set<number>(data.eliminados ?? []);
      setUsers((prev) => prev.filter((u) => !fuera.has(u.id)));
      setElegidas(new Set());
      if (fuera.size) toast.success(fuera.size === 1 ? "Listo: se eliminó 1 cuenta." : `Listo: se eliminaron ${fuera.size} cuentas.`);
      const no: { nombre: string; motivo: string }[] = data.noSePudieron ?? [];
      if (no.length) {
        toast.error(
          no.length === 1 ? `No se pudo eliminar a ${no[0].nombre}` : `No se pudieron eliminar ${no.length} cuentas`,
          { description: no.map((n) => `${n.nombre}: ${n.motivo}`).join("\n"), duration: 12000 },
        );
      }
    } catch (err: any) {
      toast.error(err?.response?.data?.detail ?? "No se pudieron eliminar las cuentas");
    } finally {
      setEliminando(false);
    }
  }

  async function handleDeleteRole(role: RoleItem) {
    if (!(await preguntar({ texto: t("admin.deleteRoleConfirm", { name: role.name }), si: t("common.delete"), peligro: true }))) return;
    try {
      await api.delete(`/admin/roles/${role.id}`);
      toast.success(t("admin.roleDeleted"));
      await load();
    } catch (err: any) {
      toast.error(err?.response?.data?.detail ?? t("admin.roleDeleteError"));
    }
  }

  // El mismo cartel que el resto de las pantallas sin permiso (H-003): candado,
  // qué es y «Volver al inicio». Casi nunca llega acá: el layout lo dice antes.
  if (checked && !allowed) return <SinAcceso pathname="/admin" />;

  const ROLE_COLORS: Record<string, string> = {
    Superadmin: "bg-rose-100 text-rose-700",
    Admin:      "bg-brand-100 text-brand-700",
    Usuario:    "bg-amber-100 text-amber-700",
    Viewer:     "bg-slate-100 text-slate-500",
  };

  // Las ventanas van fuera del div con space-y-6 y la animación: el margen
  // de space-y las bajaba y dejaba una franja blanca arriba (H-066).
  return (
    <>
    <div className="space-y-6 animate-fade-in">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 dark:text-slate-100">{t("admin.title")}</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400 mt-0.5">{t("admin.subtitle")}</p>
        </div>
        {activeTab === "usuarios" && (lista === "personas" || lista === "comerciales" || lista === "externas") && (
          <button
            onClick={() => {
              // Desde la lista de externas (o de comerciales), el alta arranca como esa cuenta.
              if (!showForm) setForm((f) => ({ ...f, es_externo: lista === "externas", es_comercial: lista === "comerciales" }));
              setShowForm((v) => !v);
            }}
            className="flex items-center gap-2 px-4 py-2 rounded-xl bg-brand-600 hover:bg-brand-700 text-white text-sm font-medium transition-all"
          >
            <UserPlus size={15} /> {t("admin.newUser")}
          </button>
        )}
      </div>

      {/* Tabs */}
      <div className="flex gap-1 bg-slate-100 dark:bg-slate-800 rounded-xl p-1 w-fit">
        <button onClick={() => setActiveTab("usuarios")}
          className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition-all duration-150 ${
            activeTab === "usuarios"
              ? "bg-white dark:bg-slate-700 shadow-sm text-slate-800 dark:text-slate-100"
              : "text-slate-500 dark:text-slate-400 hover:text-slate-700 dark:hover:text-slate-200"
          }`}>
          <Users size={13} /> {t("admin.tabs.users")}
        </button>
        <button onClick={() => setActiveTab("auditoria")}
          className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition-all duration-150 ${
            activeTab === "auditoria"
              ? "bg-white dark:bg-slate-700 shadow-sm text-slate-800 dark:text-slate-100"
              : "text-slate-500 dark:text-slate-400 hover:text-slate-700 dark:hover:text-slate-200"
          }`}>
          <History size={13} /> {t("admin.tabs.auditLog")}
        </button>
        <button onClick={() => setActiveTab("ia")}
          className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition-all duration-150 ${
            activeTab === "ia"
              ? "bg-white dark:bg-slate-700 shadow-sm text-slate-800 dark:text-slate-100"
              : "text-slate-500 dark:text-slate-400 hover:text-slate-700 dark:hover:text-slate-200"
          }`}>
          <Cpu size={13} /> {t("admin.tabs.aiUsage")}
        </button>
      </div>

      {activeTab === "auditoria" && <AuditLogTab />}
      {activeTab === "ia" && (
        <AiUsageTab
          onSelectUser={(u) => {
            if (u.user_id == null) return;
            const known = users.find((x) => x.id === u.user_id);
            setActivityUser(known ?? {
              id: u.user_id, full_name: u.user_email ?? "?", email: u.user_email ?? "",
              role_id: null, role_name: null, permissions: [], is_active: true, is_superuser: false,
              created_at: null, login_count: 0, last_login_at: null, sucursales: [], sucursal_tipo: null,
            });
          }}
        />
      )}
      {/* Mini Fer (30/12/2026): solo el superadmin la da o la saca; a personas del equipo (ni agencias, ni locales,
          ni cuentas de agente). */}
      {activeTab === "ia" && (
        <MiniFerAdmin personas={users.filter((u) => !u.es_externo && !u.clave_fija && u.sucursales.length === 0)} />
      )}

      {activeTab === "usuarios" && (
      <>
      {/* Create user form */}
      {showForm && (
        <form method="post" onSubmit={handleCreate} className="card p-5 space-y-4 border-brand-200 border">
          <p className="text-sm font-semibold text-slate-700 dark:text-slate-300 flex items-center gap-2">
            <UserPlus size={15} className="text-brand-500" /> {t("admin.createForm.title")}
          </p>
          {/* Del equipo o de afuera: la agencia entra con la vista limitada. */}
          <div className="segmentado w-full sm:w-fit" role="group" aria-label="Tipo de cuenta">
            <button type="button" aria-pressed={!form.es_externo && !form.es_comercial}
              onClick={() => setForm((f) => ({ ...f, es_externo: false, es_comercial: false }))}
              className="segmento !min-h-[40px] !px-3 text-sm">
              <Users size={14} aria-hidden /> Del equipo
            </button>
            <button type="button" aria-pressed={form.es_comercial}
              onClick={() => setForm((f) => ({ ...f, es_comercial: true, es_externo: false, role_id: "", clave_fija: false }))}
              className="segmento !min-h-[40px] !px-3 text-sm">
              <Binoculars size={14} aria-hidden /> Comercial
            </button>
            <button type="button" aria-pressed={form.es_externo}
              onClick={() => setForm((f) => ({ ...f, es_externo: true, es_comercial: false, role_id: "", clave_fija: false }))}
              className="segmento !min-h-[40px] !px-3 text-sm">
              <Building2 size={14} aria-hidden /> Externa (agencia)
            </button>
          </div>
          {form.es_comercial && (
            <p className="rounded-xl bg-violet-50 px-3 py-2.5 text-xs leading-relaxed text-violet-900 dark:bg-violet-500/10 dark:text-violet-100">
              Entra directo a «Mi competencia»: las campañas de la competencia de las secciones, cadenas y marcas que
              sigue, con su perfil para contarle al Escuadrón quién es. Arranca sin rol y sin ver el calendario; lo demás
              se le da después en su ficha, como a cualquiera del equipo.
            </p>
          )}
          {form.es_externo && (
            <p className="rounded-xl bg-sky-50 px-3 py-2.5 text-xs leading-relaxed text-sky-900 dark:bg-sky-500/10 dark:text-sky-100">
              Entra directo a su tablero de tarjetas. Arranca sin ver el calendario: si alguien de la agencia lo necesita
              (el dueño, por ejemplo), se lo habilitás después en su ficha (1 mes, 2 meses…). No ve avisos, notas
              internas ni ninguna herramienta, y no se le pueden dar permisos de gestión.
            </p>
          )}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <input required maxLength={255} className="input text-sm" placeholder={t("admin.createForm.namePlaceholder")}
              value={form.full_name} onChange={(e) => setForm((f) => ({ ...f, full_name: e.target.value }))} />
            <input required type="email" className="input text-sm" placeholder={t("admin.createForm.emailPlaceholder")}
              value={form.email} onChange={(e) => setForm((f) => ({ ...f, email: e.target.value }))} />
            <div className="flex gap-2">
              <input required className="input text-sm min-w-0 flex-1" placeholder={t("admin.createForm.passwordPlaceholder")}
                value={form.password} onChange={(e) => setForm((f) => ({ ...f, password: e.target.value }))}
                autoComplete="new-password" spellCheck={false} />
              {/* Una aleatoria para no poner siempre la misma (Ivan, 25/11/2026). */}
              <button type="button" title="Generar una contraseña aleatoria"
                onClick={() => setForm((f) => ({ ...f, password: claveAleatoria() }))}
                className="btn-secondary text-sm px-3 flex items-center gap-1.5 shrink-0">
                <Dices size={14} aria-hidden /> Generar
              </button>
              {form.password && (
                <button type="button" title="Copiar la contraseña" aria-label="Copiar la contraseña"
                  onClick={() => copiarClave(form.password)}
                  className="btn-secondary text-sm px-2.5 flex items-center shrink-0">
                  <Copy size={14} aria-hidden />
                </button>
              )}
            </div>
            {form.es_externo ? (
              <ElegirAgencia valor={form.empresa} agencias={agencias}
                onCambiar={(empresa) => setForm((f) => ({ ...f, empresa }))} />
            ) : form.es_comercial ? null : (
            <div className="relative">
              <select className="input text-sm w-full appearance-none pr-8" value={form.role_id}
                onChange={(e) => setForm((f) => ({ ...f, role_id: e.target.value }))}>
                <option value="">{t("admin.noRole")}</option>
                {assignableRoles.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
              </select>
              <ChevronDown size={13} className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 pointer-events-none" />
            </div>
            )}
          </div>
          {yo?.is_superuser && !form.es_externo && !form.es_comercial && (
            <CasillaAutomatica marcada={form.clave_fija}
              onCambiar={(v) => setForm((f) => ({ ...f, clave_fija: v }))} />
          )}
          <div className="flex gap-2">
            <button type="submit" disabled={creando} aria-busy={creando}
              className="btn-primary text-sm px-4 py-2 flex items-center gap-2 disabled:cursor-wait disabled:opacity-70">
              {creando && <Loader2 size={13} className="animate-spin" />}
              {creando ? t("admin.createForm.creating", "Creando…") : t("admin.createForm.create")}
            </button>
            <button type="button" onClick={() => setShowForm(false)} className="btn-secondary text-sm px-4 py-2">{t("admin.createForm.cancel")}</button>
          </div>
        </form>
      )}

      {/* Temp password banner */}
      {tempPwd && (
        <div ref={cartelClave} role="status"
          className="card p-4 border-amber-300 border bg-amber-50 flex items-start gap-3 dark:border-amber-500/40 dark:bg-amber-500/10">
          <KeyRound size={18} className="text-amber-600 shrink-0 mt-0.5 dark:text-amber-300" aria-hidden />
          <div className="flex-1 min-w-0">
            <p className="text-sm font-semibold text-amber-900 dark:text-amber-100">
              {tempPwd.motivo === "reset" || !tempPwd.nombre
                ? t("admin.tempPassword.title")
                : t("admin.tempPassword.altaTitle", { name: tempPwd.nombre })}
            </p>
            <p className="text-xs leading-snug text-amber-800 mt-0.5 dark:text-amber-200">{t(subtituloDeClaveNueva(tempPwd.motivo))}</p>
            <div className="mt-2 flex flex-wrap items-stretch gap-2">
              <code className="min-w-0 flex-1 basis-48 break-all bg-white border border-amber-200 rounded-lg px-3 py-2 text-sm font-mono text-amber-950 select-all dark:bg-slate-900 dark:border-amber-500/40 dark:text-amber-100">
                {tempPwd.pwd}
              </code>
              <button type="button" onClick={() => copiarClave(tempPwd.pwd)}
                className="btn-secondary text-sm px-3 py-2 flex items-center gap-1.5 shrink-0">
                <Copy size={14} aria-hidden /> {t("admin.tempPassword.copiar")}
              </button>
            </div>
          </div>
          <button type="button" onClick={() => setTempPwd(null)} aria-label={t("admin.tempPassword.cerrar")}
            title={t("admin.tempPassword.cerrar")}
            className="-m-2 rounded-lg p-2.5 text-amber-700 hover:text-amber-900 focus-visible:outline focus-visible:outline-2 focus-visible:outline-amber-600 dark:text-amber-300">
            <XCircle size={18} aria-hidden />
          </button>
        </div>
      )}

      {/* Roles */}
      <div className="card overflow-hidden">
        <div className="px-5 py-3 border-b border-slate-50 dark:border-slate-800 flex items-center gap-2">
          <Shield size={15} className="text-slate-400" />
          <p className="text-sm font-semibold text-slate-700 dark:text-slate-300">{t("admin.roles.title")}</p>
          <button onClick={() => setEditingRole("new")}
            className="ml-auto flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-600 text-xs font-medium transition-all">
            <Plus size={12} /> {t("admin.roles.newRole")}
          </button>
        </div>
        {loading ? (
          <div className="flex items-center justify-center p-8"><Loader2 size={18} className="animate-spin text-slate-400" /></div>
        ) : (
          <div className="divide-y divide-slate-50 dark:divide-slate-800">
            {roles.map((r) => (
              <div key={r.id} className="flex items-start gap-3 px-5 py-3">
                <ShieldCheck size={15} className="text-slate-400 mt-0.5 shrink-0" />
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="text-sm font-semibold text-slate-800 dark:text-slate-200">{r.name}</span>
                    {r.is_system && (
                      <span className="text-[9px] font-bold px-1.5 py-0.5 rounded-full bg-slate-100 text-slate-500">{t("admin.roles.system")}</span>
                    )}
                    <span className={`text-[10px] font-semibold px-2 py-0.5 rounded-full ${ROLE_COLORS[r.name] ?? "bg-violet-100 text-violet-700"}`}>
                      {t("admin.roles.permCount", { count: r.permissions.length })}
                    </span>
                  </div>
                  {r.description && <p className="text-xs text-slate-400 dark:text-slate-500 mt-0.5 leading-snug">{r.description}</p>}
                  <div className="flex flex-wrap gap-1 mt-1.5">
                    {r.permissions.slice(0, 6).map((p) => (
                      <span key={p} className="text-[10px] bg-slate-50 dark:bg-slate-800 border border-slate-100 dark:border-slate-700 text-slate-500 dark:text-slate-400 rounded px-1.5 py-0.5 font-mono">{p}</span>
                    ))}
                    {r.permissions.length > 6 && (
                      <span className="text-[10px] text-slate-400 dark:text-slate-500 px-1.5 py-0.5">{t("admin.roles.more", { count: r.permissions.length - 6 })}</span>
                    )}
                  </div>
                </div>
                <div className="flex gap-1 shrink-0">
                  <button onClick={() => setEditingRole(r)}
                    className="p-1.5 rounded-lg text-slate-400 hover:text-brand-600 hover:bg-brand-50 transition-all" title={t("admin.roles.edit")}>
                    <Pencil size={13} />
                  </button>
                  {!r.is_system && (
                    <button onClick={() => handleDeleteRole(r)}
                      className="p-1.5 rounded-lg text-slate-400 hover:text-rose-500 hover:bg-rose-50 transition-all" title={t("admin.roles.delete")}>
                      <Trash2 size={13} />
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Users */}
      <div className="card overflow-hidden">
        <div className="px-5 py-3 border-b border-slate-50 dark:border-slate-800 flex items-center gap-3 flex-wrap">
          <Users size={15} className="text-slate-400 shrink-0" />
          <p className="text-sm font-semibold text-slate-700 dark:text-slate-300">
            {t("admin.usersTitle", { count: usuariosVisibles.length })}
          </p>
          <div className="ml-auto flex gap-1 bg-slate-100 dark:bg-slate-800 rounded-lg p-0.5">
            {([
              ["personas", t("admin.listas.personas"), Users],
              ["comerciales", t("admin.listas.comerciales", "Comerciales"), Binoculars],
              ["externas", t("admin.listas.externas", "Externas"), Building2],
              ["redex",    t("admin.listas.redex"),    Store],
              ["tienda",   t("admin.listas.tienda"),   Store],
            ] as const).map(([clave, etiqueta, Icono]) => (
              <button key={clave} onClick={() => { setLista(clave); setElegidas(new Set()); }}
                className={`flex items-center gap-1.5 px-2.5 py-1 rounded-md text-[11px] font-semibold transition-all duration-150 ${
                  lista === clave
                    ? "bg-white dark:bg-slate-700 shadow-sm text-slate-800 dark:text-slate-100"
                    : "text-slate-500 dark:text-slate-400 hover:text-slate-700 dark:hover:text-slate-200"
                }`}>
                <Icono size={12} /> {etiqueta}
                <span className="text-[10px] font-normal text-slate-400">{usuariosPorLista[clave].length}</span>
              </button>
            ))}
          </div>
        </div>
        {/* Seleccionar todo, eliminar las elegidas y filtrar por rol (20/11/2026). */}
        {!loading && (seleccionables.length > 0 || conRoles) && (
          <div className="px-5 py-2 border-b border-slate-50 dark:border-slate-800 flex items-center gap-3 flex-wrap">
            {seleccionables.length > 0 && (
              <label className="flex items-center gap-2 text-xs font-medium text-slate-600 dark:text-slate-300 cursor-pointer select-none">
                <input
                  type="checkbox"
                  checked={todasElegidas}
                  ref={(el) => { if (el) el.indeterminate = elegidasVisibles.length > 0 && !todasElegidas; }}
                  onChange={() => setElegidas((prev) => alternarTodas(prev, seleccionables))}
                  className="h-4 w-4 rounded border-slate-300 accent-brand-600"
                />
                Seleccionar todo
              </label>
            )}
            {elegidasVisibles.length > 0 && (
              <>
                <span className="text-xs text-slate-500 dark:text-slate-400">
                  {elegidasVisibles.length === 1 ? "1 elegida" : `${elegidasVisibles.length} elegidas`}
                </span>
                <button
                  type="button"
                  disabled={eliminando}
                  onClick={handleDeleteSelected}
                  className="flex items-center gap-1.5 rounded-lg bg-rose-600 px-2.5 py-1 text-xs font-semibold text-white transition hover:bg-rose-700 disabled:opacity-60"
                >
                  {eliminando ? <Loader2 size={12} className="animate-spin" /> : <Trash2 size={12} />}
                  Eliminar ({elegidasVisibles.length})
                </button>
                <button type="button" onClick={() => setElegidas(new Set())}
                  className="text-xs font-medium text-slate-500 hover:text-slate-700 dark:text-slate-400 dark:hover:text-slate-200">
                  Cancelar
                </button>
              </>
            )}
            {conRoles && (
              <div className="ml-auto flex flex-wrap gap-1" role="group" aria-label="Filtrar por rol">
                {FILTROS_DE_ROL.map(({ clave, nombre }) => (
                  <button key={clave} type="button" onClick={() => { setFiltroRol(clave); setElegidas(new Set()); }}
                    aria-pressed={filtroRol === clave}
                    className={`rounded-full px-2.5 py-1 text-[11px] font-semibold transition ${
                      filtroRol === clave
                        ? "bg-brand-600 text-white"
                        : "bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700"
                    }`}>
                    {nombre} <span className={`font-normal ${filtroRol === clave ? "text-white/80" : "text-slate-400"}`}>{cuantasPorRol(clave)}</span>
                  </button>
                ))}
              </div>
            )}
          </div>
        )}
        {loading ? (
          <div className="flex items-center justify-center p-10"><Loader2 size={20} className="animate-spin text-slate-400" /></div>
        ) : (
          <div className="divide-y divide-slate-50 dark:divide-slate-800">
            {usuariosVisibles.length === 0 && (
              <p className="text-xs text-slate-400 dark:text-slate-500 text-center py-10">
                {t("admin.listas.vacia")}
              </p>
            )}
            {usuariosVisibles.map((u) => (
              // En el celular, las acciones bajan a otro renglón (18/12/2026:
              // con cinco botones el nombre quedaba en una letra).
              <div key={u.id} className={`flex flex-wrap items-center gap-x-4 gap-y-2 px-5 py-3 sm:flex-nowrap ${elegidas.has(u.id) ? "bg-rose-50/60 dark:bg-rose-500/[.06]" : ""}`}>
                {seleccionables.length > 0 && (
                  seleccionable(u, yo?.id) ? (
                    <input
                      type="checkbox"
                      checked={elegidas.has(u.id)}
                      onChange={() => alternarUna(u.id)}
                      aria-label={`Elegir a ${u.full_name || u.email}`}
                      className="h-4 w-4 shrink-0 rounded border-slate-300 accent-brand-600 cursor-pointer"
                    />
                  ) : (
                    // La propia y la del Super Admin no se eliminan: el lugar queda.
                    <span className="h-4 w-4 shrink-0" aria-hidden />
                  )
                )}
                <div className={`w-8 h-8 rounded-full flex items-center justify-center text-sm font-bold shrink-0 ${
                  u.is_active ? "bg-brand-100 text-brand-600" : "bg-slate-100 text-slate-400"
                }`}>
                  {u.full_name.charAt(0).toUpperCase()}
                </div>

                <div className="min-w-0 flex-1 basis-48 sm:basis-auto">
                  <div className="flex items-center gap-2 flex-wrap">
                    <p className="text-sm font-medium text-slate-800 dark:text-slate-200 truncate">{u.full_name}</p>
                    {u.role_name && (
                      <span className={`text-[9px] font-bold px-1.5 py-0.5 rounded-full ${ROLE_COLORS[u.role_name] ?? "bg-violet-100 text-violet-700"}`}>
                        {u.role_name.toUpperCase()}
                      </span>
                    )}
                    {u.es_externo && <MarcaExterna empresa={u.empresa} />}
                    {u.es_comercial && !u.es_externo && <MarcaComercial />}
                    {u.clave_fija && (
                      <span title={t("admin.cuentaAutomaticaMarcaAyuda")}
                        className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-1.5 py-0.5 text-[11px] font-bold uppercase text-slate-700 dark:bg-slate-800 dark:text-slate-200">
                        <Bot size={11} aria-hidden /> {t("admin.cuentaAutomaticaMarca")}
                      </span>
                    )}
                    {/* Se marca lo que se sale de lo normal: alguien del equipo
                        con el calendario recortado, o una externa que sí lo ve. */}
                    {!u.is_superuser && (u.es_externo ? alcanceDe(u) !== "nada" : alcanceDe(u) !== "todo") && (
                      <span className="inline-flex items-center rounded-full bg-slate-100 px-1.5 py-0.5 text-[11px] font-bold uppercase text-slate-700 dark:bg-slate-800 dark:text-slate-200">
                        Calendario: {nombreDeAlcance(alcanceDe(u))}
                      </span>
                    )}
                    {!u.is_active && (
                      <span className="inline-flex items-center rounded-full bg-rose-50 px-1.5 py-0.5 text-[11px] font-bold text-rose-700 dark:bg-rose-500/15 dark:text-rose-300">
                        {t("admin.inactive")}
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-slate-400 dark:text-slate-500 truncate">{u.email}</p>
                  <p className="text-[11px] text-slate-400 dark:text-slate-500">
                    {u.last_login_at
                      ? t("admin.lastLoginWithCount", {
                          date: new Date(u.last_login_at).toLocaleString(i18n.language, {
                            day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit",
                          }),
                          count: u.login_count,
                        })
                      : t("admin.neverLoggedIn")}
                  </p>
                </div>

                {/* Cada acción con su palabra desde la notebook grande (H-061,
                    18/12/2026: eran cinco íconos sin nombre, y el de activar
                    era un tilde verde que desactivaba). En el celular, el
                    ícono con su aria-label. */}
                <button onClick={() => setActivityUser(u)} title={t("admin.viewActivity")}
                  aria-label={`${t("admin.viewActivity")}: ${u.full_name || u.email}`}
                  className={`${BOTON_DE_FILA} shrink-0 text-slate-500 hover:text-brand-600 hover:bg-brand-50 dark:text-slate-400`}>
                  <History size={15} aria-hidden />
                  <span className="hidden lg:inline">{t("admin.rowActivity")}</span>
                </button>

                {/* Role selector — el Super Admin no se reasigna desde acá, y
                    una cuenta externa no lleva rol (el servidor lo rechaza).
                    El propio tampoco (H-011): el servidor no deja cambiárselo. */}
                {u.is_superuser ? (
                  <span className="text-[11px] text-slate-400 dark:text-slate-500 italic shrink-0 px-1">—</span>
                ) : u.es_externo ? (
                  <span className="hidden shrink-0 px-1 text-[11px] text-slate-500 dark:text-slate-400 sm:inline">Sin rol</span>
                ) : u.id === yo?.id ? (
                  <span title="Tu propio rol lo cambia otra persona que administre"
                    className="hidden shrink-0 px-1 text-[11px] text-slate-500 dark:text-slate-400 sm:inline">
                    {u.role_name ?? t("admin.noRole")}
                  </span>
                ) : (
                  <div className="relative shrink-0">
                    <select
                      value={u.role_id ?? ""}
                      onChange={(e) => handleAssignRole(u.id, e.target.value)}
                      className="appearance-none text-xs px-2 pr-6 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 bg-white dark:bg-slate-800 outline-none cursor-pointer hover:border-slate-300 dark:hover:border-slate-600"
                    >
                      <option value="">{t("admin.noRole")}</option>
                      {assignableRoles.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
                    </select>
                    <ChevronDown size={11} className="absolute right-1.5 top-1/2 -translate-y-1/2 text-slate-400 pointer-events-none" />
                  </div>
                )}

                <button onClick={() => setEditingUser(u)} title={t("admin.editUser")}
                  aria-label={`${t("admin.editUser")}: ${u.full_name || u.email}`}
                  className={`${BOTON_DE_FILA} text-slate-500 hover:text-brand-600 hover:bg-brand-50 dark:text-slate-400`}>
                  <Pencil size={15} aria-hidden />
                  <span className="hidden lg:inline">{t("admin.rowEdit")}</span>
                </button>

                <button onClick={() => handleResetPassword(u.id)} title={t("admin.resetPasswordTitle")}
                  aria-label={`${t("admin.resetPasswordTitle")}: ${u.full_name || u.email}`}
                  className={`${BOTON_DE_FILA} text-slate-500 hover:text-amber-700 hover:bg-amber-50 dark:text-slate-400`}>
                  <KeyRound size={15} aria-hidden />
                  <span className="hidden lg:inline">{t("admin.rowPassword")}</span>
                </button>

                {/* La propia no se desactiva (lo mismo exige el servidor). */}
                {u.id !== yo?.id && (
                  <button onClick={() => handleToggleActive(u)}
                    title={u.is_active ? t("admin.deactivateUser") : t("admin.activateUser")}
                    aria-label={`${u.is_active ? t("admin.deactivateUser") : t("admin.activateUser")}: ${u.full_name || u.email}`}
                    className={`${BOTON_DE_FILA} ${
                      u.is_active ? "text-slate-500 hover:text-rose-600 hover:bg-rose-50 dark:text-slate-400" : "text-emerald-700 hover:bg-emerald-50 dark:text-emerald-400"
                    }`}>
                    {u.is_active ? <UserX size={15} aria-hidden /> : <UserCheck size={15} aria-hidden />}
                    <span className="hidden lg:inline">{u.is_active ? t("admin.rowDeactivate") : t("admin.rowActivate")}</span>
                  </button>
                )}

                {/* Ni la propia ni la del Super Admin (lo mismo exige el servidor). */}
                {!u.is_superuser && u.id !== yo?.id && (
                  <button onClick={() => handleDeleteUser(u)}
                    title="Eliminar la cuenta" aria-label={`Eliminar la cuenta de ${u.full_name || u.email}`}
                    className={`${BOTON_DE_FILA} text-slate-500 hover:text-rose-600 hover:bg-rose-50 dark:text-slate-400`}>
                    <Trash2 size={15} aria-hidden />
                    <span className="hidden lg:inline">{t("admin.rowDelete")}</span>
                  </button>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
      </>
      )}
    </div>

      {/* Role editor modal */}
      {editingRole !== undefined && editingRole !== (undefined as any) && (
        <RoleEditorModal
          role={editingRole === "new" ? null : editingRole}
          allPerms={allPerms}
          onClose={() => setEditingRole(undefined as any)}
          onSaved={load}
        />
      )}

      {/* User editor modal */}
      {editingUser && (
        <UserEditorModal
          user={editingUser}
          allRoles={roles}
          allPerms={allPerms}
          onClose={() => setEditingUser(null)}
          onSaved={load}
        />
      )}

      {/* User activity modal */}
      {activityUser && (
        <UserActivityModal
          user={activityUser}
          onClose={() => setActivityUser(null)}
        />
      )}
    </>
  );
}
