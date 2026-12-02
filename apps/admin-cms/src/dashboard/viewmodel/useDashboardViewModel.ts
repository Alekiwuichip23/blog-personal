import { useCallback, useEffect, useMemo, useState } from 'react';
import type { AddSiteFormInput, HistogramMode, ManagedSite, PeriodKey, PieStyle } from '@dashboard/model/dashboard.model';
import { DASHBOARD_PERIODS, dashboardDataService, type DashboardSummary, type SiteRecord } from '@dashboard/service/dashboard-data.service';
import { sharedUtilsService } from '@shared/service/shared-utils.service';

export function useDashboardViewModel(onNotify:(text:string)=>void){
 const [sites,setSites]=useState<SiteRecord[]>([]),[summary,setSummary]=useState<DashboardSummary|null>(null),[detailSummary,setDetailSummary]=useState<DashboardSummary|null>(null),[selectedSiteId,setSelectedSiteId]=useState('all'),[selectedPeriod,setSelectedPeriod]=useState<PeriodKey>('7d'),[histMode,setHistMode]=useState<HistogramMode>('blogs'),[pieStyle,setPieStyle]=useState<PieStyle>('pie'),[searchQuery,setSearchQuery]=useState(''),[rankingLimit,setRankingLimit]=useState(10),[isAddSiteOpen,setIsAddSiteOpen]=useState(false);
 const load=useCallback(async()=>{try{const [siteResponse,all]=await Promise.all([dashboardDataService.listSites(),dashboardDataService.summary(selectedPeriod)]);setSites(siteResponse.items);setSummary(all);}catch(e){onNotify(e instanceof Error?e.message:'No se pudo cargar el dashboard');}},[selectedPeriod,onNotify]);
 useEffect(()=>{void load();},[load]);
 useEffect(()=>{void dashboardDataService.summary(selectedPeriod,selectedSiteId==='all'?undefined:selectedSiteId).then(setDetailSummary).catch(e=>onNotify(e instanceof Error?e.message:'No se pudo cargar el filtro'));},[selectedSiteId,selectedPeriod,onNotify]);
 const allSiteStats=useMemo(()=>summary?dashboardDataService.mapStats(sites,summary):[],[sites,summary]);
 const globalSummary=useMemo(()=>summary?dashboardDataService.global(summary):{sitesCount:sites.length,articlesCount:0,totalVisits:0,totalUnique:0,weightedRetention:0},[summary,sites.length]);
 const activeSites=selectedSiteId==='all'?allSiteStats:allSiteStats.filter(x=>x.id===selectedSiteId);
 const focusSite=selectedSiteId==='all'?allSiteStats[0]||null:activeSites[0]||null;
 const periodInfo=DASHBOARD_PERIODS[selectedPeriod];
 const activeScopeLabel=`${selectedSiteId==='all'?'Todos los sitios':activeSites[0]?.name||'Sitio'} · ${periodInfo.label}`;
 const histogramBars=dashboardDataService.histogram(allSiteStats,histMode,selectedSiteId);
 const pieSlices=dashboardDataService.pie(allSiteStats,selectedSiteId,pieStyle);
 const currentSummary=detailSummary||summary;
 const rankingRows=useMemo(()=>currentSummary?dashboardDataService.ranking(currentSummary,sites,searchQuery,rankingLimit).filter(r=>selectedSiteId==='all'||r.siteId===selectedSiteId):[],[currentSummary,sites,searchQuery,rankingLimit,selectedSiteId]);
 const togglePickSite=useCallback((id:string)=>setSelectedSiteId(prev=>id==='all'||prev===id?'all':id),[]);
 const addManagedSite=useCallback(async(input:AddSiteFormInput)=>{try{const site=await dashboardDataService.createSite(input);setIsAddSiteOpen(false);setSelectedSiteId(site.id);await load();onNotify(`Sitio "${site.name}" creado`);}catch(e){onNotify(e instanceof Error?e.message:'No se pudo crear el sitio');}},[load,onNotify]);
 const exportCsv=useCallback(()=>{const csv=dashboardDataService.csv(rankingRows,periodInfo.label);sharedUtilsService.downloadFile(csv,`dashboard-${selectedSiteId}-${selectedPeriod}.csv`,'text/csv;charset=utf-8');onNotify('Reporte CSV exportado');},[rankingRows,periodInfo.label,selectedSiteId,selectedPeriod,onNotify]);
 return {sites:allSiteStats as ManagedSite[],selectedSiteId,setSelectedSiteId,togglePickSite,selectedPeriod,setSelectedPeriod,periodInfo,histMode,setHistMode,pieStyle,setPieStyle,searchQuery,setSearchQuery,rankingLimit,setRankingLimit,isAddSiteOpen,setIsAddSiteOpen,allSiteStats,globalSummary,activeSites,focusSite,activeScopeLabel,histogramBars,pieSlices,rankingRows,addManagedSite,exportCsv};
}
