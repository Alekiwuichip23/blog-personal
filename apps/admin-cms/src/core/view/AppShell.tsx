import { useState, type ReactNode } from 'react';
import { Briefcase, ExternalLink, FileText, Globe, Menu, Package, X } from 'lucide-react';
import '@core/view/app-shell.css';
import { HoverTooltipOverlay } from '@shared/view/HoverTooltipOverlay';
import { ToastStack } from '@shared/view/ToastStack';
import {
  IconChartBar,
  IconFileEdit,
  IconLayers,
  IconSidebarPanel,
  IconThemeContrast,
} from '@shared/view/SvgIcons';
import type { AppModuleId, ThemeMode, ToastMessage } from '@core/model/app.model';

interface AppShellProps {
  activeModule: AppModuleId;
  theme: ThemeMode;
  navCollapsed: boolean;
  toasts: ToastMessage[];
  onNavigate: (moduleId: AppModuleId) => void;
  onToggleTheme: () => void;
  onToggleNavCollapsed: () => void;
  children: ReactNode;
}

const NAV_ITEMS: {
  id: AppModuleId;
  label: string;
  description: string;
  icon: typeof IconChartBar;
}[] = [
  {
    id: 'dashboard',
    label: 'Dashboard',
    description: 'Analítica de sitios, visitas y retención',
    icon: IconChartBar,
  },
  {
    id: 'editor',
    label: 'Editor CMS',
    description: 'Redacción modular con bloques y vista previa',
    icon: IconFileEdit,
  },
  {
    id: 'templates',
    label: 'Plantillas',
    description: 'Estéticas jerárquicas por blog, artículo y block',
    icon: IconLayers,
  },
];

const LIVE_SITE_LINKS = [
  { label: 'Blog Principal', href: 'https://blog-personal-d8so.vercel.app/', icon: Globe },
  { label: 'Portafolio Profesional', href: 'https://blog-personal-d8so.vercel.app/portafolio/', icon: Briefcase },
  { label: 'Landing de Producto', href: 'https://blog-personal-d8so.vercel.app/producto/', icon: Package },
  { label: 'Swagger API Docs', href: 'https://blog-personal-d8so.vercel.app/api/docs', icon: FileText },
];

export function AppShell({
  activeModule,
  theme,
  navCollapsed,
  toasts,
  onNavigate,
  onToggleTheme,
  onToggleNavCollapsed,
  children,
}: AppShellProps) {
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  const navigate = (moduleId: AppModuleId) => {
    onNavigate(moduleId);
    setMobileNavOpen(false);
  };

  return (
    <div className={`app-shell-layout ${navCollapsed ? 'nav-collapsed' : ''}`}>
      <header className="app-mobile-topbar">
        <button
          type="button"
          className="app-mobile-menu-button"
          aria-label={mobileNavOpen ? 'Cerrar navegación' : 'Abrir navegación'}
          aria-expanded={mobileNavOpen}
          aria-controls="app-primary-navigation"
          onClick={() => setMobileNavOpen((open) => !open)}
        >
          {mobileNavOpen ? <X size={21} /> : <Menu size={21} />}
        </button>
        <strong>Trazo Studio</strong>
      </header>
      {mobileNavOpen && (
        <button
          type="button"
          className="app-mobile-nav-backdrop"
          aria-label="Cerrar navegación"
          onClick={() => setMobileNavOpen(false)}
        />
      )}
      <aside
        id="app-primary-navigation"
        className={`app-nav-sidebar ${mobileNavOpen ? 'mobile-open' : ''}`}
        aria-label="Navegación de módulos"
      >
        <div className="app-nav-top">
          <div className="app-nav-brand">
            <div className="brand-icon">&lt;/&gt;</div>
            {!navCollapsed && (
              <div className="app-nav-brand-text">
                <strong>Trazo Studio</strong>
                <span>Panel administrativo</span>
              </div>
            )}
          </div>
          <button
            type="button"
            className="btn btn-icon btn-sm"
            data-tooltip={navCollapsed ? 'Expandir barra lateral' : 'Contraer barra lateral'}
            onClick={onToggleNavCollapsed}
          >
            <IconSidebarPanel size={15} />
          </button>
        </div>

        <nav className="app-nav-links">
          {!navCollapsed && <span className="app-nav-section-label">Módulos</span>}
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const isActive = activeModule === item.id;
            return (
              <button
                key={item.id}
                type="button"
                className={`app-nav-item ${isActive ? 'active' : ''}`}
                data-tooltip={navCollapsed ? `${item.label}: ${item.description}` : item.description}
                onClick={() => navigate(item.id)}
              >
                <Icon size={17} />
                {!navCollapsed && <span className="app-nav-item-label">{item.label}</span>}
              </button>
            );
          })}

          <div className="app-nav-live-sites">
            {!navCollapsed && <span className="app-nav-section-label">Sitios en Vivo</span>}
            {LIVE_SITE_LINKS.map((item) => {
              const Icon = item.icon;
              return (
                <a
                  key={item.href}
                  className="app-nav-item app-nav-live-link"
                  href={item.href}
                  target="_blank"
                  rel="noopener noreferrer"
                  aria-label={item.label}
                  title={item.label}
                  onClick={() => setMobileNavOpen(false)}
                >
                  <Icon size={17} />
                  {!navCollapsed && (
                    <>
                      <span className="app-nav-item-label">{item.label}</span>
                      <ExternalLink className="app-nav-external-icon" size={12} />
                    </>
                  )}
                </a>
              );
            })}
          </div>
        </nav>

        <div className="app-nav-footer">
          <button
            type="button"
            className="app-nav-item"
            data-tooltip="Alternar entre tema claro y oscuro"
            onClick={onToggleTheme}
          >
            <IconThemeContrast size={17} />
            {!navCollapsed && (
              <span className="app-nav-item-label">
                {theme === 'dark' ? 'Tema Oscuro' : 'Tema Claro'}
              </span>
            )}
          </button>
        </div>
      </aside>

      <div className="app-shell-main">{children}</div>

      <HoverTooltipOverlay />
      <ToastStack toasts={toasts} />
    </div>
  );
}
