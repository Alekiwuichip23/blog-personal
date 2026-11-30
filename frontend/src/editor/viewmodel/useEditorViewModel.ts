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

const editorBlockTypes = new Set<BlockType>(['paragraph', 'h2', 'h3', 'code', 'callout', 'list', 'quote', 'image', 'divider']);

function markdownToEditorBlocks(markdown: string): EditorBlock[] {
  const blocks: EditorBlock[] = [];
  let paragraph: string[] = [];
  let code: string[] = [];
  let codeLanguage = 'text';
  let inCode = false;
  const flushParagraph = () => {
    const text = paragraph.join('\n').trim();
    if (text) blocks.push({ ...editorDocumentService.createBlock('paragraph'), text });
    paragraph = [];
  };
  for (const line of markdown.replace(/\r\n?/g, '\n').split('\n')) {
    const fence = line.match(/^```([^\s`]*)/);
    if (fence) {
      if (inCode) {
        blocks.push({ ...editorDocumentService.createBlock('code'), code: code.join('\n'), language: codeLanguage });
        code = []; inCode = false;
      } else { flushParagraph(); codeLanguage = fence[1] || 'text'; inCode = true; }
      continue;
    }
    if (inCode) { code.push(line); continue; }
    if (!line.trim()) { flushParagraph(); continue; }
    const heading = line.match(/^(#{2,3})\s+(.+)$/);
    if (heading) {
      flushParagraph();
      blocks.push({ ...editorDocumentService.createBlock(heading[1].length === 2 ? 'h2' : 'h3'), text: heading[2].trim() });
    } else if (/^\s*(?:---+|\*\*\*+)\s*$/.test(line)) {
      flushParagraph(); blocks.push(editorDocumentService.createBlock('divider'));
    } else if (/^\s*>/.test(line)) {
      flushParagraph(); blocks.push({ ...editorDocumentService.createBlock('quote'), text: line.replace(/^\s*>\s?/, '') });
    } else if (/^\s*(?:[-*+]\s+|\d+[.)]\s+)/.test(line)) {
      flushParagraph(); blocks.push({ ...editorDocumentService.createBlock('list'), text: line.replace(/^\s*(?:[-*+]\s+|\d+[.)]\s+)/, '- ') });
    } else paragraph.push(line);
  }
  if (inCode) blocks.push({ ...editorDocumentService.createBlock('code'), code: code.join('\n'), language: codeLanguage });
  flushParagraph();
  return blocks;
}

function hydrateCanvasBlocks(remote: CmsDocument): EditorBlock[] {
  let source: unknown;
  for (let candidate of [remote.canvas_blocks, remote.blocks_json, remote.blocks]) {
    if (typeof candidate === 'string') { try { candidate = JSON.parse(candidate); } catch { continue; } }
    if (candidate && typeof candidate === 'object' && !Array.isArray(candidate)) {
      const serialized = candidate as { canvas_blocks?: unknown; blocks?: unknown; items?: unknown };
      candidate = serialized.canvas_blocks || serialized.blocks || serialized.items || [];
    }
    if (Array.isArray(candidate) && candidate.length) { source = candidate; break; }
  }
  if (!Array.isArray(source)) return markdownToEditorBlocks(remote.content_markdown || '');
  return source.map((raw: Record<string, any>, index: number) => {
    if (editorBlockTypes.has(raw.type as BlockType)) return { ...raw, id: String(raw.id || raw.block_id || `block-${index}`) } as EditorBlock;
    const meta = raw.style_config || {};
    const props = (meta.props || {}) as EditorBlock;
    const rawType = String(meta.editor_type || '').toLowerCase();
    const typeMap: Record<string, BlockType> = { paragraph: 'paragraph', h2: 'h2', h3: 'h3', code: 'code', callout: 'callout', list: 'list', quote: 'quote', image: 'image', divider: 'divider', heading: 'h2', rich_text: 'paragraph' };
    const type = typeMap[rawType] || (raw.block_type === 'CODE' ? 'code' : raw.block_type === 'HEADING' ? 'h2' : 'paragraph');
    const payload = raw.content_payload || {};
    const htmlText = typeof payload.html === 'string' ? payload.html.replace(/<br\s*\/?\s*>/gi, '\n').replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim() : '';
    return { ...props, id: String(meta.id || raw.block_id || `block-${index}`), type,
      ...(type !== 'divider' && type !== 'image' ? { text: props.text ?? String(payload.text ?? htmlText) } : {}),
      ...(type === 'code' ? { code: props.code ?? String(payload.code ?? ''), language: props.language ?? String(payload.language ?? 'text') } : {}),
    } as EditorBlock;
  });
}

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

  const [saveError, setSaveError] = useState('');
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
  const isHydratingRef = useRef(true);

  const blankDocument = useCallback((): PostDocument => ({
    ...editorDocumentService.loadDocument(), title: '', slug: '', excerpt: '', blocks: [],
  }), []);
  const setSiteLoading = (value: boolean) => { loadingSiteRef.current = value; setIsLoadingSiteContent(value); };
  const setDocumentLoading = (value: boolean) => { loadingDocumentRef.current = value; setIsLoadingDocument(value); };

  const creatingDocumentRef = useRef(false);
  const persistNow = useCallback(async (nextDoc: PostDocument, allowCreate = false) => {
    if (isHydratingRef.current || loadingSiteRef.current || loadingDocumentRef.current || activeSiteRef.current !== siteId || activeDocumentRef.current !== documentId) return;
    if (!documentId && !allowCreate) return;
    if (!nextDoc.title.trim() && nextDoc.blocks.length === 0) return;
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
      setSaveError('');
      onNotify('Documento guardado');
    } catch(e) {
      const message = e instanceof Error ? e.message : 'Error al guardar';
      setSaveLabel('Error al guardar');
      setSaveError(message);
      console.error('[CMS] Error al guardar documento', { siteId, documentId: documentId || null, status: e instanceof ApiError ? e.status : undefined, message });
      onNotify(message);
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
    isHydratingRef.current = true;
    setDocumentLoading(true);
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
      const first = siteDocuments.find(item => Boolean(item.title?.trim()) && Boolean(item.canvas_blocks?.length || item.blocks_json || item.blocks || item.content_markdown?.trim())) || siteDocuments[0];
      activeDocumentRef.current = first?.document_id || '';
      isHydratingRef.current = Boolean(first);
      setDocumentLoading(Boolean(first));
      setDocumentId(first?.document_id || '');
      setSiteLoading(false);
      if (!first) { setDoc(blankDocument()); isHydratingRef.current = false; setDocumentLoading(false); }
    }).catch(e=>{
      if (request !== siteRequestRef.current) return;
      setSiteLoading(false);
      setDocumentLoading(false);
      isHydratingRef.current = true;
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
      if (!loadingSiteRef.current) {
        setDocumentLoading(false);
        isHydratingRef.current = false;
      }
      return;
    }
    isHydratingRef.current = true;
    setDocumentLoading(true);
    void Promise.all([editorApi.get(requestedId),editorApi.getPresentation(requestedId)]).then(([remote,presentation])=>{
      if (request !== documentRequestRef.current || activeSiteRef.current !== requestedSite || activeDocumentRef.current !== requestedId) return;
      if (remote.site_id !== requestedSite) throw new Error('El documento recibido no pertenece al sitio activo.');
      const blocks = hydrateCanvasBlocks(remote);
      if (!remote.title?.trim() || blocks.length === 0) throw new Error('El documento lleg\u00f3 sin t\u00edtulo o bloques; se conserva para evitar sobrescribirlo.');
      isFirstMount.current = true;
      setDoc({...blankDocument(),title:remote.title,slug:remote.slug,status:remote.status==='PUBLICADO'?'published':remote.status==='EN_REVISION'?'review':'draft',author:presentation.author,date:presentation.date,excerpt:remote.summary || remote.metadata_values?.excerpt || presentation.description,category:presentation.categories[0]||'',coverImage:presentation.image,blocks});
      setSaveError('');
      isHydratingRef.current = false;
    }).catch(e=>{
      if (request === documentRequestRef.current && activeSiteRef.current === requestedSite) {
        const message = e instanceof Error ? e.message : 'No se pudo cargar el documento';
        console.error('[CMS] Error al hidratar documento', { documentId: requestedId, siteId: requestedSite, message });
        notifyRef.current(message);
      }
    }).finally(()=>{
      if (request === documentRequestRef.current && activeDocumentRef.current === requestedId) setDocumentLoading(false);
    });
    return () => { if (request === documentRequestRef.current) documentRequestRef.current++; };
  },[documentId,siteId,blankDocument]);

  useEffect(() => {
    editorDocumentService.applyTypographyToDom(doc.typography);
  }, [doc.typography]);

  useEffect(() => {
    if (isHydratingRef.current || loadingSiteRef.current || loadingDocumentRef.current || !documentId) return;
    if (!doc.title.trim() && doc.blocks.length === 0) return;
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
  }, [doc, persistNow, documentId]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
        e.preventDefault();
        persistNow(doc, true);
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
    setDocumentLoading(true);
    isHydratingRef.current = true;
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
    isHydratingRef.current = Boolean(nextDocumentId);
    documentRequestRef.current++;
    setSaveError('');
    isFirstMount.current = true;
    if (saveTimerRef.current !== null) window.clearTimeout(saveTimerRef.current);
    setDocumentLoading(Boolean(nextDocumentId));
    setDocumentId(nextDocumentId);
    setDoc(blankDocument());
    if (!nextDocumentId) isHydratingRef.current = false;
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
    isHydratingRef.current = false;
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
    isHydratingRef.current = false;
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
    saveDocument: () => persistNow(doc, true),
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
    saveError,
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
