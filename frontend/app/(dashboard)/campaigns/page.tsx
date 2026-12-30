"use client";
import { useEffect, useState, useMemo, useRef } from "react";
import { metricsApi } from "@/lib/api";
import { CampaignMetric, PLATFORM_LABELS } from "@/types";
import { format, subDays, subYears } from "date-fns";
import { BarChart3, ChevronRight, RefreshCw, Search, TrendingUp, TrendingDown, Minus, Download } from "lucide-react";
import { toast } from "sonner";
import PantallaVacia from "@/components/ui/PantallaVacia";
import PlatformBadge from "@/components/ui/PlatformBadge";
import { SkeletonRow } from "@/components/ui/SkeletonCard";
import DeltaBadge from "@/components/ui/DeltaBadge";
import SearchableChecklist from "@/components/ui/SearchableChecklist";
import { fNum, fMoney, fMoneyExact } from "@/lib/format";
import { useTranslation } from "react-i18next";
import { PERIODOS_RAPIDOS, TOQUE_DE_FILTRO, pctChange, getCompareDates } from "@/lib/period";
import { useBordesDelScroll } from "@/hooks/useBordesDelScroll";

const PLATFORMS = ["meta", "google_ads", "tiktok", "dv360"] as const;
// Meta Ads: sync manual pausado — conexión eliminada (2026-07-06), la data
// que se ve en pantalla es un fixture fijo. Reactivar agregando "meta" acá
// de nuevo una vez restablecida la conexión real (ver metrics_service.py).
const SYNC_PLATFORMS = PLATFORMS.filter((p) => p !== "meta");

type SortKey = "spend" | "clicks" | "ctr" | "roas" | "conversions" | "cpa";
type SortDir = "asc" | "desc";

function RoasBadge({ roas }: { roas: number }) {
  if (roas >= 3)   return <span className="badge badge-green flex items-center gap-1"><TrendingUp size={10} />{roas.toFixed(2)}x</span>;
  if (roas >= 1.5) return <span className="badge badge-yellow flex items-center gap-1"><Minus size={10} />{roas.toFixed(2)}x</span>;
  return             <span className="badge badge-red flex items-center gap-1"><TrendingDown size={10} />{roas.toFixed(2)}x</span>;
}

export default function CampaignsPage() {
  const { t } = useTranslation();
  const [metrics, setMetrics]           = useState<CampaignMetric[]>([]);
  const [loading, setLoading]           = useState(true);
  const [syncing, setSyncing]           = useState<string | null>(null);
  const [filterPlatform, setFilter]     = useState("all");
  const [selectedCampaigns, setSelectedCampaigns] = useState<Set<string>>(new Set());
  const [showCampaignPicker, setShowCampaignPicker] = useState(false);
  const [sortKey, setSortKey]           = useState<SortKey>("spend");
  const tablaRef = useRef<HTMLDivElement>(null);
  const bordesTabla = useBordesDelScroll(tablaRef);
  const [sortDir, setSortDir]           = useState<SortDir>("desc");
  const [dateFrom, setDateFrom]         = useState("");
  const [dateTo, setDateTo]             = useState("");
  const [comparing, setComparing]       = useState(false);
  const [cmpFrom, setCmpFrom]           = useState("");
  const [cmpTo, setCmpTo]               = useState("");
  const [cmpMetrics, setCmpMetrics]     = useState<CampaignMetric[]>([]);
  const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const [tooltipPos, setTooltipPos] = useState<{ x: number; y: number; key: string } | null>(null);

  async function loadMetrics() {
    setLoading(true);
    const pf = filterPlatform !== "all" ? filterPlatform : undefined;
    try {
      const reqs = [metricsApi.getMetrics(dateFrom, dateTo, pf)];
      if (comparing) reqs.push(metricsApi.getMetrics(cmpFrom, cmpTo, pf));
      const [main, cmp] = await Promise.all(reqs);
      setMetrics(main.data);
      setCmpMetrics(cmp ? cmp.data : []);
    } catch {
      toast.error(t("campaigns.loadError"));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    const today = format(new Date(), "yyyy-MM-dd");
    const d30   = format(subDays(new Date(), 30), "yyyy-MM-dd");
    const d60   = format(subDays(new Date(), 60), "yyyy-MM-dd");
    const d31   = format(subDays(new Date(), 31), "yyyy-MM-dd");
    setDateFrom(d30);
    setDateTo(today);
    setCmpFrom(d60);
    setCmpTo(d31);
  }, []);

  useEffect(() => {
    if (!dateFrom || !dateTo) return;
    if (debounceRef.current) clearTimeout(debounceRef.current);
    debounceRef.current = setTimeout(() => loadMetrics(), 400);
    return () => { if (debounceRef.current) clearTimeout(debounceRef.current); };
  }, [dateFrom, dateTo, filterPlatform, comparing, cmpFrom, cmpTo]);

  async function syncPlatform(platform: string) {
    setSyncing(platform);
    try {
      const { data } = await metricsApi.sync(platform, dateFrom, dateTo);
      toast.success(t("campaigns.syncSuccess", { platform: PLATFORM_LABELS[platform], n: data.records_saved }));
      await loadMetrics();
    } catch {
      toast.error(t("campaigns.syncError", { platform: PLATFORM_LABELS[platform] }));
    } finally {
      setSyncing(null);
    }
  }

  function exportCSV() {
    const headers = [
      t("campaigns.tableHeaders.platform"),
      t("campaigns.tableHeaders.campaign"),
      t("campaigns.tableHeaders.date"),
      t("campaigns.tableHeaders.investment"),
      t("campaigns.tableHeaders.clicks"),
      "CTR%",
      t("campaigns.tableHeaders.conv"),
      t("campaigns.tableHeaders.roas"),
    ];
    const rows = displayed.map((m) => [
      m.platform, m.campaign_name, m.date,
      m.spend.toFixed(2), m.clicks, m.ctr.toFixed(2), m.conversions, m.roas.toFixed(2),
    ]);
    // Un texto que empieza con = + - @ Excel lo toma como fórmula: va con un
    // apóstrofo adelante (revisión de seguridad, 03/12/2026). Los números no.
    const celda = (v: string | number) => {
      const t = typeof v === "string" && /^[=+\-@\t\r]/.test(v) ? `'${v}` : String(v);
      return `"${t.replace(/"/g, '""')}"`;
    };
    const csv = [headers, ...rows].map((r) => r.map(celda).join(",")).join("\n");
    const blob = new Blob(["﻿" + csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url; a.download = `campanas_${dateFrom}_${dateTo}.csv`; a.click();
    URL.revokeObjectURL(url);
  }

  function toggleSort(key: SortKey) {
    if (sortKey === key) setSortDir((d) => d === "asc" ? "desc" : "asc");
    else { setSortKey(key); setSortDir("desc"); }
  }

  const displayed = useMemo(() => {
    let rows = [...metrics];
    if (selectedCampaigns.size > 0) {
      rows = rows.filter((m) => selectedCampaigns.has(`${m.platform}::${m.campaign_name}`));
    }
    rows.sort((a, b) => {
      const getVal = (m: CampaignMetric) =>
        sortKey === "cpa"
          ? (m.conversions > 0 ? m.spend / m.conversions : Infinity)
          : m[sortKey as keyof CampaignMetric] as number;
      return sortDir === "desc" ? getVal(b) - getVal(a) : getVal(a) - getVal(b);
    });
    return rows;
  }, [metrics, selectedCampaigns, sortKey, sortDir]);

  const uniqueCampaigns = useMemo(() => {
    const map = new Map<string, { key: string; platform: string; campaign_name: string; spend: number }>();
    metrics.forEach((m) => {
      const key = `${m.platform}::${m.campaign_name}`;
      const existing = map.get(key);
      if (existing) existing.spend += m.spend;
      else map.set(key, { key, platform: m.platform, campaign_name: m.campaign_name, spend: m.spend });
    });
    return Array.from(map.values()).sort((a, b) => b.spend - a.spend);
  }, [metrics]);

  const totals = useMemo(() => displayed.reduce(
    (acc, m) => ({
      spend: acc.spend + m.spend,
      clicks: acc.clicks + m.clicks,
      conversions: acc.conversions + m.conversions,
      impressions: acc.impressions + m.impressions,
    }),
    { spend: 0, clicks: 0, conversions: 0, impressions: 0 }
  ), [displayed]);

  const currentByCampaign = useMemo(() => {
    const map: Record<string, { spend: number; clicks: number; conversions: number }> = {};
    metrics.forEach((m) => {
      const key = `${m.platform}::${m.campaign_name}`;
      if (!map[key]) map[key] = { spend: 0, clicks: 0, conversions: 0 };
      map[key].spend += m.spend;
      map[key].clicks += m.clicks;
      map[key].conversions += m.conversions;
    });
    return map;
  }, [metrics]);

  const cmpByCampaign = useMemo(() => {
    const map: Record<string, { spend: number; clicks: number; conversions: number }> = {};
    cmpMetrics.forEach((m) => {
      const key = `${m.platform}::${m.campaign_name}`;
      if (!map[key]) map[key] = { spend: 0, clicks: 0, conversions: 0 };
      map[key].spend += m.spend;
      map[key].clicks += m.clicks;
      map[key].conversions += m.conversions;
    });
    return map;
  }, [cmpMetrics]);

  const cmpTotals = useMemo(() => cmpMetrics.reduce(
    (acc, m) => ({
      spend: acc.spend + m.spend,
      clicks: acc.clicks + m.clicks,
      conversions: acc.conversions + m.conversions,
      impressions: acc.impressions + m.impressions,
    }),
    { spend: 0, clicks: 0, conversions: 0, impressions: 0 }
  ), [cmpMetrics]);

  return (
    <div className="space-y-5 animate-fade-in">
      {/* Header */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold text-slate-900 dark:text-slate-100">{t("campaigns.title")}</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400 mt-0.5">{t("campaigns.subtitle")}</p>
        </div>
        <div className="flex gap-2 flex-wrap">
          {SYNC_PLATFORMS.map((p) => (
            <button key={p} onClick={() => syncPlatform(p)} disabled={!!syncing}
              className="btn-secondary text-xs py-2 px-3">
              <RefreshCw size={12} className={syncing === p ? "animate-spin" : ""} />
              {PLATFORM_LABELS[p]}
            </button>
          ))}
          {displayed.length > 0 && (
            <button onClick={exportCSV} className="btn-secondary text-xs py-2 px-3">
              <Download size={12} /> {t("campaigns.exportCsv")}
            </button>
          )}
        </div>
      </div>

      {/* Summary row */}
      {!loading && displayed.length > 0 && (
        <>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 sm:gap-4">
            {[
              { label: t("campaigns.totalInvestment"), curr: totals.spend,       prev: cmpTotals.spend,       fmt: fMoney },
              { label: t("campaigns.clicks"),          curr: totals.clicks,      prev: cmpTotals.clicks,      fmt: fNum },
              { label: t("campaigns.conversions"),     curr: totals.conversions, prev: cmpTotals.conversions, fmt: fNum },
              {
                label: t("campaigns.avgCpa"),
                curr: totals.conversions > 0 ? totals.spend / totals.conversions : 0,
                prev: cmpTotals.conversions > 0 ? cmpTotals.spend / cmpTotals.conversions : 0,
                fmt: (v: number) => v > 0 ? `$${v.toFixed(2)}` : "—",
              },
            ].map(({ label, curr, prev, fmt }) => (
              <div key={label} className="card p-4">
                <p className="text-xs text-slate-500 dark:text-slate-400 mb-1">{label}</p>
                <div className="flex items-end gap-2">
                  <p className="text-xl font-bold text-slate-900 dark:text-slate-100">{fmt(curr)}</p>
                  {comparing && cmpTotals.spend > 0 && <DeltaBadge curr={curr} prev={prev} />}
                </div>
                {comparing && cmpTotals.spend > 0 && (
                  <p className="text-xs text-slate-400 mt-0.5">{fmt(prev)} {t("campaigns.prevPeriod")}</p>
                )}
                {comparing && cmpTotals.spend === 0 && (
                  <p className="text-xs text-slate-300 dark:text-slate-600 mt-0.5">{t("campaigns.noPrevPeriodData")}</p>
                )}
              </div>
            ))}
          </div>
        </>
      )}

      {/* Filters */}
      <div className="card p-4 flex flex-wrap gap-3 items-center">
        {/* Platform filter */}
        <div className="flex gap-1.5 flex-wrap">
          {["all", ...PLATFORMS].map((p) => (
            <button key={p} onClick={() => setFilter(p)}
              aria-pressed={filterPlatform === p}
              className={`${TOQUE_DE_FILTRO} px-3 py-1.5 rounded-lg text-xs font-medium transition-all duration-150 ${
                filterPlatform === p
                  ? "bg-brand-600 text-white shadow-sm"
                  : "bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-700"
              }`}>
              {p === "all" ? t("common.allPlatforms") : PLATFORM_LABELS[p]}
            </button>
          ))}
        </div>

        {/* Selector de campañas: buscar + tildar un subconjunto específico */}
        <button onClick={() => setShowCampaignPicker((v) => !v)}
          className={`${TOQUE_DE_FILTRO} px-3 py-1.5 rounded-lg text-xs font-medium transition-all duration-150 flex items-center gap-1.5 ${
            showCampaignPicker ? "bg-brand-600 text-white" : "bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-700"
          }`}>
          <Search size={12} />
          {t("common.campaigns")}
          {selectedCampaigns.size > 0 && (
            <span className="bg-white/25 rounded-full px-1.5 text-[10px] font-bold">{selectedCampaigns.size}</span>
          )}
        </button>

        {/* Sort. Con ancho propio: en el celular quedaba en «Inv…» (H-051). */}
        <div className="flex items-center gap-1">
          <select value={sortKey} onChange={(e) => setSortKey(e.target.value as SortKey)}
            aria-label={t("campaigns.sortBy", "Ordenar por")}
            className={`input py-2 text-xs pr-8 w-auto min-w-[9.5rem] ${TOQUE_DE_FILTRO}`}>
            <option value="spend">{t("campaigns.sortOptions.investment")}</option>
            <option value="clicks">{t("campaigns.sortOptions.clicks")}</option>
            <option value="ctr">{t("campaigns.sortOptions.ctr")}</option>
            <option value="conversions">{t("campaigns.sortOptions.conversions")}</option>
            <option value="roas">{t("campaigns.sortOptions.roas")}</option>
            <option value="cpa">CPA</option>
          </select>
          <button onClick={() => setSortDir(d => d === "desc" ? "asc" : "desc")}
            aria-label={sortDir === "desc" ? t("campaigns.sortDesc", "De mayor a menor") : t("campaigns.sortAsc", "De menor a mayor")}
            className={`input w-auto py-2 px-3 text-xs font-medium hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors ${TOQUE_DE_FILTRO} min-w-[44px]`}>
            {sortDir === "desc" ? "↓" : "↑"}
          </button>
        </div>

        {/* Date range */}
        <div className="flex min-w-0 flex-col gap-2 max-sm:w-full">
          <div className="flex items-center gap-2 flex-wrap">
            <div className="flex gap-1">
              {PERIODOS_RAPIDOS.map((d) => (
                <button key={d}
                  onClick={() => { setDateFrom(format(subDays(new Date(), d), "yyyy-MM-dd")); setDateTo(format(new Date(), "yyyy-MM-dd")); }}
                  className={`${TOQUE_DE_FILTRO} px-2.5 py-1.5 rounded-lg text-xs font-medium bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-700 transition-colors`}>
                  {t("dashboard.periodoDias", { n: d })}
                </button>
              ))}
            </div>
            {/* Desde → hasta van juntas: en el celular la flecha quedaba
                suelta entre las dos fechas (H-051). */}
            <div className="flex w-full items-center gap-2 sm:w-auto">
              <input type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)}
                aria-label={t("campaigns.from", "Desde")}
                className="input py-2 text-xs min-w-0 flex-1 sm:w-36 sm:flex-none" />
              <span className="text-slate-400 text-xs" aria-hidden>→</span>
              <input type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)}
                aria-label={t("campaigns.to", "Hasta")}
                className="input py-2 text-xs min-w-0 flex-1 sm:w-36 sm:flex-none" />
            </div>
            <button onClick={() => setComparing(c => !c)}
              aria-pressed={comparing}
              className={`${TOQUE_DE_FILTRO} px-3 py-1.5 rounded-lg text-xs font-medium transition-all duration-150 ${
                comparing ? "bg-brand-600 text-white" : "bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-700"
              }`}>
              {t("campaigns.compare")}
            </button>
          </div>
          {comparing && (
            <div className="flex items-center gap-2 flex-wrap">
              <span className="text-xs text-slate-400 w-[calc(3*2.5rem+0.5rem)]">vs.</span>
              <input type="date" value={cmpFrom} onChange={(e) => setCmpFrom(e.target.value)}
                className="input py-2 text-xs w-36 border-dashed" />
              <span className="text-slate-400 text-xs">→</span>
              <input type="date" value={cmpTo} onChange={(e) => setCmpTo(e.target.value)}
                className="input py-2 text-xs w-36 border-dashed" />
              <button onClick={() => { setCmpFrom(format(subYears(new Date(dateFrom), 1), "yyyy-MM-dd")); setCmpTo(format(subYears(new Date(dateTo), 1), "yyyy-MM-dd")); }}
                className="px-2.5 py-1.5 rounded-lg text-xs font-medium bg-slate-100 text-slate-600 hover:bg-slate-200 transition-colors">
                {t("campaigns.prevYear")}
              </button>
              <button onClick={() => {
                const cmp = getCompareDates(0, "prev_period", dateFrom, dateTo);
                setCmpFrom(cmp.from); setCmpTo(cmp.to);
              }}
                className="px-2.5 py-1.5 rounded-lg text-xs font-medium bg-slate-100 text-slate-600 hover:bg-slate-200 transition-colors">
                {t("dashboard.prevPeriod")}
              </button>
            </div>
          )}
        </div>
      </div>

      {/* Panel de selección de campañas */}
      {showCampaignPicker && (
        <div className="card overflow-hidden h-72">
          <SearchableChecklist
            items={uniqueCampaigns}
            selected={selectedCampaigns}
            onToggle={(id) => setSelectedCampaigns((prev) => {
              const next = new Set(prev);
              next.has(id) ? next.delete(id) : next.add(id);
              return next;
            })}
            getId={(c) => c.key}
            getSearchText={(c) => c.campaign_name}
            getGroup={(c) => PLATFORM_LABELS[c.platform] || c.platform}
            renderLabel={(c) => c.campaign_name}
            renderSubtitle={(c) => fMoney(c.spend)}
            searchPlaceholder={t("campaigns.searchPlaceholder")}
            emptyMessage={(q) => t("campaigns.noCampaignsFor", { q })}
          />
        </div>
      )}

      {/* Table. Se desliza de costado con el encabezado fijo; en el celular,
          una flechita a la derecha dice que hay más columnas (H-051). */}
      <div className="card overflow-hidden flex flex-col">
        <div className="relative">
        <div ref={tablaRef} className="overflow-x-auto overflow-y-auto max-h-[calc(100svh-22rem)]">
        <table className="w-full min-w-[640px]">
          <thead className="sticky top-0 z-10">
            <tr className="border-b border-slate-100 dark:border-slate-800 bg-slate-50 dark:bg-slate-950">
              <th className="table-th">{t("campaigns.tableHeaders.platform")}</th>
              <th className="table-th">{t("campaigns.tableHeaders.campaign")}</th>
              <th className="table-th">{t("campaigns.tableHeaders.date")}</th>
              <th className="table-th">{t("campaigns.tableHeaders.investment")}</th>
              <th className="table-th">{t("campaigns.tableHeaders.clicks")}</th>
              <th className="table-th">{t("campaigns.tableHeaders.ctr")}</th>
              <th className="table-th">CPM</th>
              <th className="table-th">{t("campaigns.tableHeaders.conv")}</th>
              <th className="table-th">CPA</th>
              <th className="table-th">{t("campaigns.tableHeaders.roas")}</th>
            </tr>
          </thead>
          <tbody>
            {loading
              ? Array.from({ length: 8 }).map((_, i) => <SkeletonRow key={i} colSpan={10} />)
              : displayed.length === 0
              ? null
              : displayed.map((m, i) => {
                const cpa = m.conversions > 0 ? m.spend / m.conversions : null;
                return (
                  <tr key={i} className="table-tr"
                    onMouseMove={comparing && cmpMetrics.length > 0 ? (e) => {
                      const cmpKey = `${m.platform}::${m.campaign_name}`;
                      if (cmpByCampaign[cmpKey]) setTooltipPos({ x: e.clientX, y: e.clientY, key: cmpKey });
                    } : undefined}
                    onMouseLeave={comparing && cmpMetrics.length > 0 ? () => setTooltipPos(null) : undefined}
                  >
                    <td className="table-td"><PlatformBadge platform={m.platform} /></td>
                    <td className="table-td max-w-[200px]">
                      <span className="truncate block font-medium text-slate-800 dark:text-slate-200" title={m.campaign_name}>
                        {m.campaign_name}
                      </span>
                    </td>
                    <td className="table-td text-slate-400 text-xs">{m.date}</td>
                    <td className="table-td font-semibold">{fMoneyExact(m.spend)}</td>
                    <td className="table-td">{fNum(m.clicks)}</td>
                    <td className="table-td">
                      <span className={`text-xs font-medium ${m.ctr > 3 ? "text-emerald-600" : m.ctr > 1 ? "text-slate-600 dark:text-slate-400" : "text-red-500"}`}>
                        {m.ctr.toFixed(2)}%
                      </span>
                    </td>
                    <td className="table-td text-slate-500 dark:text-slate-400 text-xs">
                      {m.cpm > 0 ? `$${m.cpm.toFixed(2)}` : "—"}
                    </td>
                    <td className="table-td">{m.conversions}</td>
                    <td className="table-td text-slate-600 dark:text-slate-400 text-xs font-medium">
                      {cpa !== null ? `$${cpa.toFixed(2)}` : "—"}
                    </td>
                    <td className="table-td"><RoasBadge roas={m.roas} /></td>
                  </tr>
                );
              })}
          </tbody>
        </table>
        </div>
        {bordesTabla.derecha && (
          <div aria-hidden className="pointer-events-none absolute inset-y-0 right-0 z-20 flex w-8 items-start justify-end bg-gradient-to-l from-white/90 to-transparent pr-1 pt-2.5 dark:from-slate-900/90 md:hidden">
            <span className="flex h-6 w-6 items-center justify-center rounded-full bg-slate-900/75 text-white shadow-sm dark:bg-white/85 dark:text-slate-900">
              <ChevronRight size={16} />
            </span>
          </div>
        )}
        </div>

        {/* Sin datos, el aviso va afuera de la tabla, al ancho de la tarjeta:
            adentro se centraba en las 10 columnas y en el celular se cortaba
            en «Sin datos para» (H-051). El mismo vacío que Analytics y
            Conexiones (H-031: la explicación estaba a 1,5:1). */}
        {!loading && displayed.length === 0 && (
          <div className="px-6">
            <PantallaVacia icono={BarChart3} titulo={t("campaigns.noData")}>
              {t("campaigns.noDataSub")}
            </PantallaVacia>
          </div>
        )}

        {!loading && displayed.length > 0 && (
          <div className="px-4 py-3 border-t border-slate-50 dark:border-slate-800 bg-slate-50/30 dark:bg-slate-900/50">
            <p className="text-xs text-slate-400">
              {t("campaigns.footer", { n: displayed.length, spend: fMoneyExact(totals.spend) })}
            </p>
          </div>
        )}
      </div>

      {/* Comparar campañas seleccionadas — vista persistente, sin necesidad de hover */}
      {comparing && selectedCampaigns.size > 0 && (
        <div className="card overflow-hidden">
          <div className="px-4 sm:px-6 py-4 border-b border-slate-50 dark:border-slate-800">
            <p className="section-title">{t("campaigns.compareSelected")}</p>
            <p className="section-sub mt-0.5">{t("campaigns.compareSelectedSub")}</p>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[560px]">
              <thead>
                <tr className="border-b border-slate-50 dark:border-slate-800">
                  <th className="table-th">{t("campaigns.tableHeaders.campaign")}</th>
                  <th className="table-th">{t("campaigns.tableHeaders.investment")}</th>
                  <th className="table-th">{t("campaigns.tableHeaders.clicks")}</th>
                  <th className="table-th">{t("campaigns.tableHeaders.conv")}</th>
                </tr>
              </thead>
              <tbody>
                {Array.from(selectedCampaigns).map((key) => {
                  const curr = currentByCampaign[key];
                  const cmp = cmpByCampaign[key];
                  if (!curr) return null;
                  const label = key.split("::")[1];
                  return (
                    <tr key={key} className="table-tr">
                      <td className="table-td max-w-[200px]">
                        <span className="truncate block font-medium text-slate-800 dark:text-slate-200" title={label}>{label}</span>
                      </td>
                      <td className="table-td font-semibold">
                        {fMoneyExact(curr.spend)}
                        {cmp && <DeltaBadge curr={curr.spend} prev={cmp.spend} />}
                      </td>
                      <td className="table-td">
                        {fNum(curr.clicks)}
                        {cmp && <DeltaBadge curr={curr.clicks} prev={cmp.clicks} />}
                      </td>
                      <td className="table-td">
                        {fNum(curr.conversions)}
                        {cmp && <DeltaBadge curr={curr.conversions} prev={cmp.conversions} />}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Comparison hover tooltip */}
      {tooltipPos && currentByCampaign[tooltipPos.key] && cmpByCampaign[tooltipPos.key] && (
        <div
          className="fixed z-50 pointer-events-none bg-white dark:bg-slate-800 border border-slate-100 dark:border-slate-700 rounded-xl shadow-xl p-3.5 w-60 text-xs"
          style={{
            left: Math.min(tooltipPos.x + 16, window.innerWidth - 256),
            top: Math.max(tooltipPos.y - 130, 8),
          }}
        >
          <p className="font-semibold text-slate-700 dark:text-slate-300 mb-2 truncate text-[11px]"
            title={tooltipPos.key.split("::")[1]}>
            {tooltipPos.key.split("::")[1]}
          </p>
          {(
            [
              { label: t("campaigns.tableHeaders.investment"), curr: currentByCampaign[tooltipPos.key].spend,       prev: cmpByCampaign[tooltipPos.key].spend,       fmt: (v: number) => `$${v.toFixed(2)}` },
              { label: t("campaigns.tableHeaders.clicks"),     curr: currentByCampaign[tooltipPos.key].clicks,       prev: cmpByCampaign[tooltipPos.key].clicks,       fmt: fNum },
              { label: t("campaigns.tableHeaders.conv"),       curr: currentByCampaign[tooltipPos.key].conversions,  prev: cmpByCampaign[tooltipPos.key].conversions,  fmt: fNum },
            ] as Array<{ label: string; curr: number; prev: number; fmt: (v: number) => string }>
          ).map(({ label, curr, prev, fmt }) => (
            <div key={label} className="flex items-center justify-between mb-1.5">
              <span className="text-slate-400 w-14 shrink-0">{label}</span>
              <div className="flex items-center gap-1.5 min-w-0">
                <span className="text-slate-400 text-[10px]">{fmt(prev)}</span>
                <span className="text-slate-300">→</span>
                <span className="font-semibold text-slate-800 dark:text-slate-200">{fmt(curr)}</span>
                {pctChange(curr, prev) !== undefined && <DeltaBadge curr={curr} prev={prev} />}
              </div>
            </div>
          ))}
          <p className="text-[10px] text-slate-400 mt-2 pt-2 border-t border-slate-100 dark:border-slate-700">
            {t("campaigns.tooltipFooter")}
          </p>
        </div>
      )}
    </div>
  );
}
