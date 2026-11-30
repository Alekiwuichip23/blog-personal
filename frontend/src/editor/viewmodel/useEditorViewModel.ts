import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type {
  BlockType,
  CustomFontItem,
  EditorBlock,
  EditorViewMode,
  ExportMode,
  FontTarget,
  ImageSlot,
  PostDocument,
  PostStatus,
  SidebarTab,
  TypographySettings,
} from '@editor/model/editor.model';
import {
  BUILTIN_CODE_FONTS,
  BUILTIN_PROSE_FONTS,
  editorDocumentService,
} from '@editor/service/editor-document.service';
import { sharedUtilsService } from '@shared/service/shared-utils.service';
import { editorApi, type CmsDocument, type CmsSite, type CmsTemplate } from '@editor/service/editor-document.service';
import { ApiError } from '@shared/service/api-client.service';

export function useEditorViewModel(onNotify: (text: string) => void) {
  const notifyRef = useRef(onNotify);
  notifyRef.current = onNotify;
  const [doc, setDoc] = useState<PostDocument>(() => ({ ...editorDocumentService.loadDocument(), title: '', slug: '', excerpt: '', blocks: [] }));
  const [sites,setSites]=useState<CmsSite[]>([]); const [siteId,setSiteId]=useState('site-blog'); const [templates,setTemplates]=useState<CmsTemplate[]>([]); const [documents,setDocuments]=useState<CmsDocument[]>([]); const [documentId,setDocumentId]=useState('');
  const [isLoadingSiteContent, setIsLoadingSiteContent] = useState(true);
  const [isLoadingDocument, setIsLoadingDocument] = useState(false);
  const [viewMode, setViewMode] = useState<EditorViewMode>('split');
  const [sidebarCollapsed, setSidebarCollapsed] = useState<boolean>(false);
  const [sidebarTab, setSidebarTab] = useState<SidebarTab>('publish');
  const [saveLabel, setSaveLabel] = useState<string>('● Guardado localmente');

  const [vpPreset, setVpPreset] = useState<string>('760xauto');
  const [vpWidth, setVpWidth] = useState<string>('760px');
  const [vpHeight, setVpHeight] = useState<string>('auto');

  const [exportModalOpen, setExportModalOpen] = useState<boolean>(false);
  const [exportMode, setExportMode] = useState<ExportMode>('md');

  const [draggedBlockId, setDraggedBlockId] = useState<string | null>(null);
  const [dropHint, setDropHint] = useState<{
    blockId: string;
    position: 'above' | 'below';
  } | null>(null);

  const [focusedBlockId, setFocusedBlockId] = useState<string | null>(null);
  const [activePreviewEditKey, setActivePreviewEditKey] = useState<string | null>(null);

  const saveTimerRef = useRef<number | null>(null);
  const isFirstMount = useRef<boolean>(true);
  const activeSiteRef = useRef('site-blog');
  const activeDocumentRef = useRef('');
  const siteRequestRef = useRef(0);
  const documentRequestRef = useRef(0);
  const loadingSiteRef = useRef(true);
  const loadingDocumentRef = useRef(false);

  const blankDocument = useCallback((): PostDocument => ({
    ...editorDocumentService.loadDocument(), title: '', slug: '', excerpt: '', blocks: [],
  }), []);
  const setSiteLoading = (value: boolean) => { loadingSiteRef.current = value; setIsLoadingSiteContent(value); };
  const setDocumentLoading = (value: boolean) => { loadingDocumentRef.current = value; setIsLoadingDocument(value); };

  const creatingDocumentRef = useRef(false);
  const persistNow = useCallback(async (nextDoc: PostDocument) => {
    if (loadingSiteRef.current || loadingDocumentRef.current || activeSiteRef.current !== siteId || activeDocumentRef.current !== documentId) return;
    const isCreating = !documentId;
    if (isCreating && !nextDoc.title.trim()) { setSaveLabel('Nuevo documento'); return; }
    if (isCreating && creatingDocumentRef.current) return;
    if (isCreating) creatingDocumentRef.current = true;
    try {
      const currentSite = sites.find(site => site.id === siteId);
      const tpl = templates.find(item => item.site_id === siteId && item.target_type === currentSite?.site_type);
      if (!tpl) throw new Error('Este sitio no tiene una plantilla compatible.');
      let id = documentId;
      if (id) {
        await editorApi.update(id, siteId, tpl.template_id, nextDoc);
      } else {
        const baseSlug = sharedUtilsService.slugify(nextDoc.slug || nextDoc.title) || 'documento';
        const existing = new Set(documents.filter(item => item.site_id === siteId).map(item => item.slug));
        let slug = existing.has(baseSlug) ? `${baseSlug}-${Date.now().toString(36)}` : baseSlug;
        let result;
        try {
          result = await editorApi.create(siteId, currentSite?.site_type || 'DEV_BLOG', tpl.template_id, nextDoc, slug);
        } catch (error) {
          if (!(error instanceof ApiError) || error.status !== 409) throw error;
          slug = `${baseSlug}-${crypto.randomUUID().slice(0, 8)}`;
          result = await editorApi.create(siteId, currentSite?.site_type || 'DEV_BLOG', tpl.template_id, nextDoc, slug);
        }
        if (activeSiteRef.current !== siteId || activeDocumentRef.current !== documentId) return;
        id = result.document_id;
        activeDocumentRef.current = id;
        setDocumentId(id);
        setDoc(prev => ({ ...prev, slug: result.slug || slug }));
      }
      if (activeSiteRef.current !== siteId || activeDocumentRef.current !== id) return;
      await editorApi.putPresentation(id, {author:nextDoc.author||'Alessandra Beltr\u00e1n',description:nextDoc.excerpt||'',date:nextDoc.date||new Date().toISOString().slice(0,10),categories:nextDoc.category?[nextDoc.category]:[],image:nextDoc.coverImage||'',image_alt:''});
      setSaveLabel('Guardado en SQLite');
      onNotify('Documento guardado');
    } catch(e) {
      setSaveLabel('Error al guardar');
      onNotify(e instanceof Error ? e.message : 'Error al guardar');
    } finally {
      if (isCreating) creatingDocumentRef.current = false;
    }
  }, [templates,documentId,siteId,sites,documents,onNotify]);
  useEffect(()=>{
    let current = true;
    void editorApi.sites().then(r=>{
      if (!current) return;
      setSites(r.items);
      if (r.items.length && !r.items.some(site => site.id === activeSiteRef.current)) {
        activeSiteRef.current = r.items[0].id;
        setSiteId(r.items[0].id);
      }
    }).catch(e=>{ if (current) notifyRef.current(e instanceof Error?e.message:'No se pudieron cargar sitios'); });
    return () => { current = false; };
  },[]);

  useEffect(()=>{
    const request = ++siteRequestRef.current;
    activeSiteRef.current = siteId;
    activeDocumentRef.current = '';
    documentRequestRef.current++;
    setDocumentLoading(false);
    setSiteLoading(true);
    setTemplates([]); setDocuments([]);
    setDoc(blankDocument());
    setDocumentId('');
    isFirstMount.current = true;
    if (saveTimerRef.current !== null) window.clearTimeout(saveTimerRef.current);
    void Promise.all([editorApi.templates(siteId),editorApi.documents(siteId)]).then(([t,d])=>{
      if (request !== siteRequestRef.current || activeSiteRef.current !== siteId) return;
      const siteDocuments = d.items.filter(item => item.site_id === siteId);
      setTemplates(t.items.filter(item => item.site_id === siteId));
      setDocuments(siteDocuments);
      const first = siteDocuments[0];
      activeDocumentRef.current = first?.document_id || '';
      setDocumentId(first?.document_id || '');
      setSiteLoading(false);
      if (!first) setDoc(blankDocument());
    }).catch(e=>{
      if (request !== siteRequestRef.current) return;
      setSiteLoading(false);
      notifyRef.current(e instanceof Error?e.message:'No se pudo cargar contenido');
    });
    return () => { if (request === siteRequestRef.current) siteRequestRef.current++; };
  },[siteId,blankDocument]);

  useEffect(()=>{
    const request = ++documentRequestRef.current;
    const requestedId = documentId;
    const requestedSite = siteId;
    activeDocumentRef.current = requestedId;
    if (!requestedId) {
      setDocumentLoading(false);
      return;
    }
    setDocumentLoading(true);
    void Promise.all([editorApi.get(requestedId),editorApi.getPresentation(requestedId)]).then(([remote,presentation])=>{
      if (request !== documentRequestRef.current || activeSiteRef.current !== requestedSite || activeDocumentRef.current !== requestedId) return;
      if (remote.site_id !== requestedSite) throw new Error('El documento recibido no pertenece al sitio activo.');
      const blocks = remote.canvas_blocks.map((b,i)=>{
        const meta = b.style_config || {};
        const props = (meta.props || {}) as EditorBlock;
        const rawType = String(meta.editor_type || '').toLowerCase();
        const typeMap: Record<string, BlockType> = { paragraph:'paragraph', h2:'h2', h3:'h3', code:'code', callout:'callout', list:'list', quote:'quote', image:'image', divider:'divider', heading:'h2', rich_text:'paragraph' };
        const type = typeMap[rawType] || (b.block_type === 'CODE' ? 'code' : b.block_type === 'HEADING' ? 'h2' : 'paragraph');
        const payload = b.content_payload || {};
        const htmlText = typeof payload.html === 'string' ? payload.html.replace(/<br\s*\/?>/gi, '\n').replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim() : '';
        return { ...props, id:String(meta.id || b.block_id || `b${i}`), type,
          text: props.text ?? String(payload.text ?? htmlText),
          ...(type === 'code' ? { code: props.code ?? String(payload.code ?? ''), language: props.language ?? String(payload.language ?? 'text') } : {}),
        } as EditorBlock;
      });
      isFirstMount.current = true;
      setDoc({...blankDocument(),title:remote.title,slug:remote.slug,status:remote.status==='PUBLICADO'?'published':remote.status==='EN_REVISION'?'review':'draft',author:presentation.author,date:presentation.date,excerpt:presentation.description,category:presentation.categories[0]||'',coverImage:presentation.image,blocks});
    }).catch(e=>{
      if (request === documentRequestRef.current && activeSiteRef.current === requestedSite) notifyRef.current(e instanceof Error?e.message:'No se pudo cargar el documento');
    }).finally(()=>{
      if (request === documentRequestRef.current && activeDocumentRef.current === requestedId) setDocumentLoading(false);
    });
    return () => { if (request === documentRequestRef.current) documentRequestRef.current++; };
  },[documentId,siteId,blankDocument]);

  useEffect(() => {
    editorDocumentService.applyTypographyToDom(doc.typography);
  }, [doc.typography]);

  useEffect(() => {
    if (loadingSiteRef.current || loadingDocumentRef.current) return;
    if (isFirstMount.current) {
      isFirstMount.current = false;
      return;
    }
    setSaveLabel('○ Guardando...');
    if (saveTimerRef.current !== null) {
      window.clearTimeout(saveTimerRef.current);
    }
    saveTimerRef.current = window.setTimeout(() => {
      persistNow(doc);
    }, 280);

    return () => {
      if (saveTimerRef.current !== null) {
        window.clearTimeout(saveTimerRef.current);
      }
    };
  }, [doc, persistNow]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
        e.preventDefault();
        persistNow(doc);
        onNotify('Borrador guardado');
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [doc, persistNow, onNotify]);

  const stats = useMemo(() => editorDocumentService.computeStats(doc), [doc]);

  const headings = useMemo(
    () => doc.blocks.filter((b) => (b.type === 'h2' || b.type === 'h3') && (b.text || '').trim()),
    [doc.blocks],
  );

  const allProseFonts = useMemo(() => {
    const custom = (doc.typography.customFonts || [])
      .filter((f) => f.target === 'prose')
      .map((f) => ({ label: `${f.name} (Importada)`, value: `'${f.name}', sans-serif` }));
    return [...BUILTIN_PROSE_FONTS, ...custom];
  }, [doc.typography.customFonts]);

  const allCodeFonts = useMemo(() => {
    const custom = (doc.typography.customFonts || [])
      .filter((f) => f.target === 'code')
      .map((f) => ({ label: `${f.name} (Importada)`, value: `'${f.name}', monospace` }));
    return [...BUILTIN_CODE_FONTS, ...custom];
  }, [doc.typography.customFonts]);

  const exportContent = useMemo(
    () =>
      exportMode === 'md'
        ? editorDocumentService.toMarkdown(doc)
        : JSON.stringify(doc, null, 2),
    [doc, exportMode],
  );

  const updateDoc = useCallback((updater: (prev: PostDocument) => PostDocument) => {
    setDoc(updater);
  }, []);

  const selectSite = useCallback((nextSiteId: string) => {
    if (nextSiteId === activeSiteRef.current) return;
    activeSiteRef.current = nextSiteId;
    activeDocumentRef.current = '';
    siteRequestRef.current++;
    documentRequestRef.current++;
    setSiteLoading(true);
    setDocumentLoading(false);
    isFirstMount.current = true;
    if (saveTimerRef.current !== null) window.clearTimeout(saveTimerRef.current);
    creatingDocumentRef.current = false;
    setSiteId(nextSiteId);
    setDocumentId('');
    setTemplates([]); setDocuments([]);
    setDoc(blankDocument());
  }, [blankDocument]);
  const selectDocument = useCallback((nextDocumentId: string) => {
    if (nextDocumentId === activeDocumentRef.current) return;
    activeDocumentRef.current = nextDocumentId;
    documentRequestRef.current++;
    isFirstMount.current = true;
    if (saveTimerRef.current !== null) window.clearTimeout(saveTimerRef.current);
    setDocumentLoading(Boolean(nextDocumentId));
    setDocumentId(nextDocumentId);
    if (!nextDocumentId) setDoc(blankDocument());
  }, [blankDocument]);

  const cycleStatus = useCallback(() => {
    const order: PostStatus[] = ['draft', 'review', 'published'];
    setDoc((prev) => {
      const next = order[(order.indexOf(prev.status) + 1) % order.length];
      return {
    ...prev, status: next };
    });
  }, []);

  const publishPost = useCallback(async () => {
    setDoc((prev) => ({
      ...prev,
      status: 'published',
      slug: prev.slug || sharedUtilsService.slugify(prev.title),
    }));
    if(documentId){try{await editorApi.publish(documentId);onNotify('Documento publicado');}catch(e){onNotify(e instanceof Error?e.message:'No se pudo publicar');}} else onNotify('Guarda el documento antes de publicarlo');
  }, [onNotify,documentId]);

  const createNewBlankPost = useCallback(() => {
    activeDocumentRef.current = '';
    documentRequestRef.current++;
    setDocumentLoading(false);
    isFirstMount.current = true;
    if (saveTimerRef.current !== null) window.clearTimeout(saveTimerRef.current);
    setDocumentId('');
    setDoc((prev) => ({
      title: '',
      excerpt: '',
      coverEnabled: true,
      coverImage: '',
      status: 'draft',
      slug: '',
      category: 'Backend & APIs',
      tags: [],
      author: prev.author || 'Editor',
      date: new Date().toISOString().slice(0, 10),
      seoTitle: '',
      seoDesc: '',
      showToc: true,
      typography: sharedUtilsService.clone(prev.typography),
      blocks: [
        editorDocumentService.createBlock('paragraph'),
        editorDocumentService.createBlock('code'),
      ],
    }));
    onNotify('Nuevo borrador creado');
  }, [onNotify]);

  const resetSamplePost = useCallback(() => {
    activeDocumentRef.current = '';
    documentRequestRef.current++;
    setDocumentLoading(false);
    isFirstMount.current = true;
    if (saveTimerRef.current !== null) window.clearTimeout(saveTimerRef.current);
    setDocumentId('');
    setDoc(editorDocumentService.loadDocument());
    onNotify('Editor limpio');
  }, [onNotify]);

  // Cover actions
  const setCoverImageUrl = useCallback(
    (url: string, notifyMsg?: string) => {
      setDoc((prev) => ({ ...prev, coverImage: url }));
      if (notifyMsg) onNotify(notifyMsg);
    },
    [onNotify],
  );

  const uploadCoverFile = useCallback(
    async (file: File) => {
      const uploaded = await editorApi.upload(file);
      setDoc((prev) => ({ ...prev, coverImage: uploaded.path }));
      onNotify('Imagen de portada cargada');
    },
    [onNotify],
  );

  const clearCoverImage = useCallback(() => {
    setDoc((prev) => ({ ...prev, coverImage: '' }));
    onNotify('Imagen de portada quitada');
  }, [onNotify]);

  const deleteCoverSection = useCallback(() => {
    setDoc((prev) => ({ ...prev, coverEnabled: false, coverImage: '' }));
    onNotify('Sección de portada eliminada');
  }, [onNotify]);

  const restoreCoverSection = useCallback(() => {
    setDoc((prev) => ({ ...prev, coverEnabled: true }));
  }, []);

  // Block actions
  const addBlock = useCallback((type: BlockType, index?: number) => {
    const nextBlock = editorDocumentService.createBlock(type);
    setDoc((prev) => {
      const blocks = [...prev.blocks];
      const targetIndex = typeof index === 'number' ? index : blocks.length;
      blocks.splice(targetIndex, 0, nextBlock);
      return {
    ...prev, blocks };
    });
    setFocusedBlockId(nextBlock.id);
    return nextBlock.id;
  }, []);

  const updateBlock = useCallback(
    (blockId: string, updater: (block: EditorBlock) => EditorBlock) => {
      setDoc((prev) => ({
        ...prev,
        blocks: prev.blocks.map((b) => (b.id === blockId ? updater(b) : b)),
      }));
    },
    [],
  );

  const moveBlock = useCallback((index: number, direction: -1 | 1) => {
    setDoc((prev) => {
      const target = index + direction;
      if (target < 0 || target >= prev.blocks.length) return prev;
      const blocks = [...prev.blocks];
      [blocks[index], blocks[target]] = [blocks[target], blocks[index]];
      return {
    ...prev, blocks };
    });
  }, []);

  const duplicateBlock = useCallback((index: number) => {
    setDoc((prev) => {
      const copy = sharedUtilsService.clone(prev.blocks[index]);
      copy.id = sharedUtilsService.uid('b');
      const blocks = [...prev.blocks];
      blocks.splice(index + 1, 0, copy);
      return {
    ...prev, blocks };
    });
  }, []);

  const deleteBlock = useCallback(
    (index: number) => {
      setDoc((prev) => {
        if (prev.blocks.length <= 1) {
          onNotify('El artículo debe tener al menos un bloque');
          return prev;
        }
        const blocks = prev.blocks.filter((_, idx) => idx !== index);
        return {
    ...prev, blocks };
      });
    },
    [onNotify],
  );

  const reorderBlockByDrop = useCallback(
    (sourceId: string, targetId: string, position: 'above' | 'below') => {
      if (!sourceId || sourceId === targetId) return;
      setDoc((prev) => {
        const blocks = [...prev.blocks];
        const fromIdx = blocks.findIndex((b) => b.id === sourceId);
        if (fromIdx === -1) return prev;
        const [moved] = blocks.splice(fromIdx, 1);
        let toIdx = blocks.findIndex((b) => b.id === targetId);
        if (toIdx === -1) return prev;
        if (position === 'below') toIdx += 1;
        blocks.splice(toIdx, 0, moved);
        return {
    ...prev, blocks };
      });
      onNotify('Sección reordenada');
    },
    [onNotify],
  );

  // Image slot actions inside image blocks
  const addImageSlot = useCallback((blockId: string) => {
    const slot = editorDocumentService.createImageSlot();
    setDoc((prev) => ({
      ...prev,
      blocks: prev.blocks.map((b) =>
        b.id === blockId ? { ...b, images: [...(b.images || []), slot] } : b,
      ),
    }));
  }, []);

  const updateImageSlot = useCallback(
    (blockId: string, imageId: string, updater: (slot: ImageSlot) => ImageSlot) => {
      setDoc((prev) => ({
        ...prev,
        blocks: prev.blocks.map((b) =>
          b.id === blockId
            ? {
                ...b,
                images: (b.images || []).map((img) =>
                  img.id === imageId ? updater(img) : img,
                ),
              }
            : b,
        ),
      }));
    },
    [],
  );

  const removeImageSlot = useCallback((blockId: string, imageId: string) => {
    setDoc((prev) => ({
      ...prev,
      blocks: prev.blocks.map((b) => {
        if (b.id !== blockId) return b;
        const remaining = (b.images || []).filter((img) => img.id !== imageId);
        return {
    
          ...b,
          images: remaining.length ? remaining : [editorDocumentService.createImageSlot()],
        };
      }),
    }));
  }, []);

  // Tags actions
  const addTag = useCallback((rawTag: string) => {
    const tag = rawTag.trim().toLowerCase().replace(/,/g, '');
    if (!tag) return;
    setDoc((prev) => {
      if (prev.tags.includes(tag)) return prev;
      return {
    ...prev, tags: [...prev.tags, tag] };
    });
  }, []);

  const removeTag = useCallback((tagIndex: number) => {
    setDoc((prev) => ({
      ...prev,
      tags: prev.tags.filter((_, idx) => idx !== tagIndex),
    }));
  }, []);

  // Typography & Fonts
  const updateTypography = useCallback(
    (patch: Partial<TypographySettings>) => {
      setDoc((prev) => ({
        ...prev,
        typography: { ...prev.typography, ...patch },
      }));
    },
    [],
  );

  const importGoogleFont = useCallback(
    (rawInput: string, target: FontTarget) => {
      const raw = rawInput.trim();
      if (!raw) return;
      let url = raw;
      let name = raw;
      if (raw.startsWith('http')) {
        const match = raw.match(/family=([^:&]+)/);
        name = match ? decodeURIComponent(match[1]).replace(/\+/g, ' ') : 'CustomFont';
      } else {
        const encoded = encodeURIComponent(raw).replace(/%20/g, '+');
        url = `https://fonts.googleapis.com/css2?family=${encoded}:wght@400;500;600;700&display=swap`;
      }

      const fontItem: CustomFontItem = {
        id: sharedUtilsService.uid('f'),
        name,
        target,
        sourceType: 'google',
        value: url,
      };

      setDoc((prev) => ({
        ...prev,
        typography: {
          ...prev.typography,
          customFonts: [...prev.typography.customFonts, fontItem],
          ...(target === 'code'
            ? { codeFont: `'${name}', monospace` }
            : {
                bodyFont: `'${name}', sans-serif`,
                headingFont: `'${name}', sans-serif`,
              }),
        },
      }));
      onNotify(`Fuente "${name}" importada`);
    },
    [onNotify],
  );

  const importLocalFontFile = useCallback(
    async (file: File, customName: string, target: FontTarget) => {
      const name = (customName.trim() || file.name.replace(/\.[^.]+$/, '')).replace(/['"]/g, '');
      const dataUrl = await sharedUtilsService.readFileAsDataUrl(file);
      const fontItem: CustomFontItem = {
        id: sharedUtilsService.uid('f'),
        name,
        target,
        sourceType: 'file',
        value: dataUrl,
      };

      setDoc((prev) => ({
        ...prev,
        typography: {
          ...prev.typography,
          customFonts: [...prev.typography.customFonts, fontItem],
          ...(target === 'code'
            ? { codeFont: `'${name}', monospace` }
            : {
                bodyFont: `'${name}', sans-serif`,
                headingFont: `'${name}', sans-serif`,
              }),
        },
      }));
      onNotify(`Fuente local "${name}" instalada`);
    },
    [onNotify],
  );

  const removeCustomFont = useCallback(
    (fontId: string) => {
      setDoc((prev) => ({
        ...prev,
        typography: {
          ...prev.typography,
          customFonts: prev.typography.customFonts.filter((f) => f.id !== fontId),
        },
      }));
      onNotify('Fuente eliminada');
    },
    [onNotify],
  );

  // Viewport controls
  const applyVpPreset = useCallback((preset: string) => {
    setVpPreset(preset);
    if (preset === 'custom') return;
    const [w, h] = preset.split('x');
    setVpWidth(w.includes('%') || w.includes('px') ? w : `${w}px`);
    setVpHeight(h === 'auto' ? 'auto' : `${h}px`);
  }, []);

  const resetVpPreset = useCallback(() => {
    setVpPreset('760xauto');
    setVpWidth('760px');
    setVpHeight('auto');
  }, []);

  // Export actions
  const copyExport = useCallback(async () => {
    const ok = await sharedUtilsService.copyText(exportContent);
    if (ok) onNotify('Contenido exportado copiado');
  }, [exportContent, onNotify]);

  const downloadExport = useCallback(() => {
    const ext = exportMode === 'md' ? 'md' : 'json';
    const slug = doc.slug || sharedUtilsService.slugify(doc.title);
    sharedUtilsService.downloadFile(exportContent, `${slug}.${ext}`);
  }, [doc.slug, doc.title, exportContent, exportMode]);

  return {
    sites, siteId, setSiteId, templates, documents, documentId, setDocumentId, selectSite, selectDocument, isLoadingSiteContent, isLoadingDocument,
    saveDocument: () => persistNow(doc),
    submitReview: async () => { if (documentId) { await editorApi.review(documentId); onNotify('Enviado a revisión'); } },
    archiveDocument: async () => { if (documentId) { await editorApi.archive(documentId); onNotify('Documento archivado'); } },
    
    doc,
    updateDoc,
    viewMode,
    setViewMode,
    sidebarCollapsed,
    setSidebarCollapsed,
    sidebarTab,
    setSidebarTab,
    saveLabel,
    stats,
    headings,
    allProseFonts,
    allCodeFonts,
    vpPreset,
    vpWidth,
    vpHeight,
    setVpPreset,
    setVpWidth,
    setVpHeight,
    applyVpPreset,
    resetVpPreset,
    exportModalOpen,
    setExportModalOpen,
    exportMode,
    setExportMode,
    exportContent,
    copyExport,
    downloadExport,
    draggedBlockId,
    setDraggedBlockId,
    dropHint,
    setDropHint,
    focusedBlockId,
    setFocusedBlockId,
    activePreviewEditKey,
    setActivePreviewEditKey,
    cycleStatus,
    publishPost,
    createNewBlankPost,
    resetSamplePost,
    setCoverImageUrl,
    uploadCoverFile,
    clearCoverImage,
    deleteCoverSection,
    restoreCoverSection,
    addBlock,
    updateBlock,
    moveBlock,
    duplicateBlock,
    deleteBlock,
    reorderBlockByDrop,
    addImageSlot,
    updateImageSlot,
    removeImageSlot,
    addTag,
    removeTag,
    updateTypography,
    importGoogleFont,
    importLocalFontFile,
    removeCustomFont,
  };
}
