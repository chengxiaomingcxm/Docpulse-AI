import { useEffect, useMemo, useRef, useState } from 'react';
import {
  ChevronLeft,
  ChevronRight,
  Eye,
  EyeOff,
  Maximize2,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import { useI18n } from '../i18n';
import type { ExtractedFieldItem, PageMetaItem, QACitationItem } from '../types';

interface DocumentCanvasProps {
  pages: PageMetaItem[];
  fields: ExtractedFieldItem[];
  activeFieldKey: string | null;
  selectionNonce: number;
  activeCitation?: QACitationItem | null;
  citationNonce?: number;
  onSelectField: (fieldKey: string, source: 'canvas' | 'form') => void;
}

const LOW_CONF_THRESHOLD = 0.8;

export function DocumentCanvas({
  pages,
  fields,
  activeFieldKey,
  selectionNonce,
  activeCitation = null,
  citationNonce = 0,
  onSelectField,
}: DocumentCanvasProps) {
  const { t, localizeFieldLabel } = useI18n();

  const [currentPage, setCurrentPage] = useState(1);
  const [zoom, setZoom] = useState(1);
  const [showAllBoxes, setShowAllBoxes] = useState(true);
  const [hoveredKey, setHoveredKey] = useState<string | null>(null);

  const viewportRef = useRef<HTMLDivElement | null>(null);
  const boxRefs = useRef<Record<string, HTMLButtonElement | null>>({});
  const citationBoxRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    setCurrentPage(1);
    setZoom(1);
  }, [pages]);

  useEffect(() => {
    if (!activeFieldKey) return;
    const target = fields.find((f) => f.key === activeFieldKey);
    if (!target) return;

    if (target.page !== currentPage) {
      setCurrentPage(target.page);
    }

    const timer = window.setTimeout(() => {
      const el = boxRefs.current[activeFieldKey];
      if (el) {
        el.scrollIntoView({
          behavior: 'smooth',
          block: 'center',
          inline: 'center',
        });
      }
    }, 60);

    return () => window.clearTimeout(timer);
  }, [activeFieldKey, selectionNonce, fields]);

  // 当用户点击 Ask AI 回答中的溯源引用胶囊时，自动跨页跳转并居中高亮定位
  useEffect(() => {
    if (!activeCitation) return;
    if (activeCitation.page !== currentPage) {
      setCurrentPage(activeCitation.page);
    }
    const timer = window.setTimeout(() => {
      if (citationBoxRef.current) {
        citationBoxRef.current.scrollIntoView({
          behavior: 'smooth',
          block: 'center',
          inline: 'center',
        });
      }
    }, 80);
    return () => window.clearTimeout(timer);
  }, [activeCitation, citationNonce]);

  const pageMeta = useMemo(
    () => pages.find((p) => p.page === currentPage) ?? pages[0] ?? null,
    [pages, currentPage]
  );

  const currentPageFields = useMemo(
    () => fields.filter((f) => f.page === currentPage && f.bbox !== null),
    [fields, currentPage]
  );

  const visibleFields = useMemo(() => {
    if (showAllBoxes) return currentPageFields;
    return currentPageFields.filter((f) => f.key === activeFieldKey);
  }, [currentPageFields, showAllBoxes, activeFieldKey]);

  const totalPages = Math.max(1, pages.length);

  const baseWidthPx = useMemo(() => {
    if (!pageMeta) return 760;
    const isLandscape = pageMeta.width > pageMeta.height;
    return isLandscape ? 820 : 680;
  }, [pageMeta]);

  const handleZoomIn = () => setZoom((z) => Math.min(2.0, Number((z + 0.15).toFixed(2))));
  const handleZoomOut = () => setZoom((z) => Math.max(0.55, Number((z - 0.15).toFixed(2))));
  const handleFitWidth = () => {
    if (!viewportRef.current) {
      setZoom(1);
      return;
    }
    const availWidth = viewportRef.current.clientWidth - 48;
    if (availWidth > 200) {
      const fitted = Math.max(0.55, Math.min(1.6, availWidth / baseWidthPx));
      setZoom(Number(fitted.toFixed(2)));
    } else {
      setZoom(1);
    }
  };

  return (
    <div className="flex flex-col h-full bg-slate-100/90 border-r border-slate-200 select-none">
      {/* 顶部画布工具栏 */}
      <div className="h-11 px-3 bg-white border-b border-slate-200 flex items-center justify-between gap-2 shrink-0 text-xs">
        <div className="flex items-center gap-1">
          <button
            type="button"
            disabled={currentPage <= 1}
            onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
            className="p-1.5 rounded-md border border-slate-200 bg-white hover:bg-slate-50 disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer"
            title={t('prevPage')}
          >
            <ChevronLeft className="w-3.5 h-3.5" />
          </button>
          <span className="px-2 font-medium text-slate-700 tabular-nums">
            {t('pageIndicator', { current: currentPage, total: totalPages })}
          </span>
          <button
            type="button"
            disabled={currentPage >= totalPages}
            onClick={() => setCurrentPage((p) => Math.min(totalPages, p + 1))}
            className="p-1.5 rounded-md border border-slate-200 bg-white hover:bg-slate-50 disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer"
            title={t('nextPage')}
          >
            <ChevronRight className="w-3.5 h-3.5" />
          </button>
          <span className="hidden xl:inline-block ml-2 text-[11px] text-slate-400">
            {t('pageBoxesCount', { count: currentPageFields.length })}
          </span>
        </div>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => setShowAllBoxes((v) => !v)}
            className={`inline-flex items-center gap-1 px-2 py-1 rounded-md border transition cursor-pointer ${
              showAllBoxes
                ? 'bg-indigo-50 text-indigo-700 border-indigo-200'
                : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'
            }`}
            title={t('toggleBoxesTooltip')}
          >
            {showAllBoxes ? <Eye className="w-3.5 h-3.5" /> : <EyeOff className="w-3.5 h-3.5" />}
            <span className="hidden sm:inline">
              {showAllBoxes ? t('allBoxes') : t('activeBoxOnly')}
            </span>
          </button>

          <div className="h-4 w-px bg-slate-200 mx-0.5" />

          <button
            type="button"
            onClick={handleZoomOut}
            className="p-1.5 rounded-md border border-slate-200 bg-white hover:bg-slate-50 cursor-pointer"
            title={t('zoomOut')}
          >
            <ZoomOut className="w-3.5 h-3.5" />
          </button>
          <span className="w-11 text-center font-mono text-[11px] text-slate-700">
            {Math.round(zoom * 100)}%
          </span>
          <button
            type="button"
            onClick={handleZoomIn}
            className="p-1.5 rounded-md border border-slate-200 bg-white hover:bg-slate-50 cursor-pointer"
            title={t('zoomIn')}
          >
            <ZoomIn className="w-3.5 h-3.5" />
          </button>
          <button
            type="button"
            onClick={handleFitWidth}
            className="p-1.5 rounded-md border border-slate-200 bg-white hover:bg-slate-50 cursor-pointer"
            title={t('fitWidth')}
          >
            <Maximize2 className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {/* 主文档滚动视口 */}
      <div
        ref={viewportRef}
        className="flex-1 overflow-auto p-4 sm:p-6 flex justify-center items-start"
        style={{
          backgroundImage:
            'radial-gradient(rgba(148, 163, 184, 0.35) 1px, transparent 1px)',
          backgroundSize: '18px 18px',
        }}
      >
        {pageMeta ? (
          <div
            className="relative inline-block bg-white shadow-lg ring-1 ring-slate-300/80 rounded-xs transition-[width] duration-150"
            style={{ width: `${Math.round(baseWidthPx * zoom)}px` }}
          >
            <img
              src={pageMeta.image_url}
              alt={t('pageIndicator', { current: pageMeta.page, total: totalPages })}
              className="block w-full h-auto pointer-events-none"
              draggable={false}
            />

            <div className="absolute inset-0">
              {visibleFields.map((field) => {
                if (!field.bbox) return null;
                const [ymin, xmin, ymax, xmax] = field.bbox;
                const isActive = field.key === activeFieldKey;
                const isHovered = field.key === hoveredKey;
                const isEdited = Boolean(field.modified);
                const isReviewed = Boolean(field.reviewed);
                const isLowConf = field.confidence < LOW_CONF_THRESHOLD;
                const displayLabel = localizeFieldLabel(field.key, field.label);
                const percent = Math.round(field.confidence * 100);

                const top = `${ymin / 10}%`;
                const left = `${xmin / 10}%`;
                const height = `${Math.max(1.2, (ymax - ymin) / 10)}%`;
                const width = `${Math.max(1.2, (xmax - xmin) / 10)}%`;

                let boxClass =
                  'border border-blue-500/75 bg-blue-500/10 hover:bg-blue-500/20';
                let badgeBg = 'bg-indigo-600';

                if (isEdited) {
                  boxClass =
                    'border-2 border-violet-600 bg-violet-500/15 hover:bg-violet-500/25';
                  badgeBg = 'bg-violet-600';
                } else if (isReviewed) {
                  boxClass =
                    'border border-emerald-600 bg-emerald-500/12 hover:bg-emerald-500/22';
                  badgeBg = 'bg-emerald-600';
                } else if (isLowConf) {
                  boxClass =
                    'border-2 border-dashed border-amber-500 bg-amber-400/20 hover:bg-amber-400/30';
                  badgeBg = 'bg-amber-600';
                }

                if (isActive) {
                  if (isEdited) {
                    boxClass =
                      'border-2 border-violet-600 bg-violet-500/25 ring-4 ring-violet-500/30 z-20 shadow-md';
                  } else if (isReviewed) {
                    boxClass =
                      'border-2 border-emerald-600 bg-emerald-500/22 ring-4 ring-emerald-500/30 z-20 shadow-md';
                  } else if (isLowConf) {
                    boxClass =
                      'border-2 border-amber-600 bg-amber-400/30 ring-4 ring-amber-400/35 z-20 shadow-md';
                  } else {
                    boxClass =
                      'border-2 border-indigo-600 bg-indigo-500/22 ring-4 ring-indigo-500/30 z-20 shadow-md';
                  }
                }

                // 智能防遮挡标签避让：检测正上方 45 单位内是否存在紧邻的其他字段框（如发票金额区）
                const hasOverlapAbove = visibleFields.some((other) => {
                  if (other.key === field.key || !other.bbox) return false;
                  const [_oymin, oxmin, oymax, oxmax] = other.bbox;
                  const verticallyCloseAbove = oymax <= ymin + 8 && oymax >= ymin - 48;
                  const horizontallyOverlap = oxmin < xmax + 180 && oxmax > xmin - 20;
                  return verticallyCloseAbove && horizontallyOverlap;
                });

                let labelPosClass = 'left-0 bottom-full mb-1';
                if (ymin < 65 || hasOverlapAbove) {
                  if (xmax < 780) {
                    // 优先放到右侧，完全不挡上下行数字
                    labelPosClass = 'left-full ml-1.5 top-1/2 -translate-y-1/2';
                  } else if (xmin > 240) {
                    // 靠右边界时放到左侧
                    labelPosClass = 'right-full mr-1.5 top-1/2 -translate-y-1/2';
                  } else {
                    labelPosClass = 'left-0 top-full mt-1';
                  }
                }

                return (
                  <button
                    key={field.key}
                    ref={(el) => {
                      boxRefs.current[field.key] = el;
                    }}
                    type="button"
                    onClick={() => onSelectField(field.key, 'canvas')}
                    onMouseEnter={() => setHoveredKey(field.key)}
                    onMouseLeave={() => setHoveredKey((k) => (k === field.key ? null : k))}
                    style={{ top, left, width, height }}
                    className={`absolute rounded-[3px] transition-all duration-150 cursor-pointer focus:outline-none ${boxClass}`}
                    title={t('boxTooltip', { label: displayLabel, percent })}
                  >
                    {(isActive || isHovered) && (
                      <span
                        className={`pointer-events-none absolute whitespace-nowrap px-1.5 py-0.5 rounded text-[10px] font-semibold text-white shadow-sm z-30 ${labelPosClass} ${badgeBg}`}
                      >
                        {displayLabel} · {isEdited ? t('editedBadge') : `${percent}%`}
                      </span>
                    )}
                  </button>
                );
              })}

              {/* Ask AI 视觉溯源引用高亮框（高辨识度青蓝色脉冲外框） */}
              {activeCitation &&
                activeCitation.page === currentPage &&
                activeCitation.bbox && (() => {
                  const [ymin, xmin, ymax, xmax] = activeCitation.bbox;
                  const top = `${ymin / 10}%`;
                  const left = `${xmin / 10}%`;
                  const height = `${Math.max(1.4, (ymax - ymin) / 10)}%`;
                  const width = `${Math.max(1.4, (xmax - xmin) / 10)}%`;
                  const placeBelow = ymin < 70;
                  return (
                    <div
                      ref={citationBoxRef}
                      style={{ top, left, width, height }}
                      className="pointer-events-none absolute rounded-[4px] border-2 border-cyan-500 bg-cyan-400/20 ring-4 ring-cyan-400/35 shadow-lg z-30 animate-pulse"
                    >
                      <span
                        className={`absolute left-0 whitespace-nowrap px-2 py-0.5 rounded text-[10px] font-semibold text-white bg-cyan-600 shadow-sm ${
                          placeBelow ? 'top-full mt-1' : 'bottom-full mb-1'
                        }`}
                      >
                        {t('citationBoxPrefix', { index: activeCitation.index })} · {activeCitation.label}
                      </span>
                    </div>
                  );
                })()}
            </div>
          </div>
        ) : (
          <div className="my-auto text-sm text-slate-400">{t('noPreviewPage')}</div>
        )}
      </div>

      {/* 底部图例说明条 */}
      <div className="min-h-8 py-1 px-3 bg-white border-t border-slate-200 flex items-center justify-between gap-2 text-[11px] text-slate-500 shrink-0">
        <div className="flex items-center gap-2.5 flex-wrap">
          <span className="inline-flex items-center gap-1 whitespace-nowrap">
            <span className="w-3 h-2.5 rounded-[2px] border border-blue-500 bg-blue-500/15" />
            {t('legendHighConf')}
          </span>
          <span className="inline-flex items-center gap-1 whitespace-nowrap">
            <span className="w-3 h-2.5 rounded-[2px] border border-dashed border-amber-500 bg-amber-400/25" />
            {t('legendLowConf')}
          </span>
          <span className="inline-flex items-center gap-1 whitespace-nowrap">
            <span className="w-3 h-2.5 rounded-[2px] border border-emerald-600 bg-emerald-500/15" />
            {t('legendReviewed')}
          </span>
          <span className="inline-flex items-center gap-1 whitespace-nowrap">
            <span className="w-3 h-2.5 rounded-[2px] border-2 border-violet-600 bg-violet-500/20" />
            {t('legendEdited')}
          </span>
          <span className="inline-flex items-center gap-1 whitespace-nowrap">
            <span className="w-3 h-2.5 rounded-[2px] border-2 border-cyan-500 bg-cyan-400/25" />
            {t('legendAiSource')}
          </span>
        </div>
        <span className="hidden 2xl:inline text-slate-400 shrink-0">{t('canvasBottomTip')}</span>
      </div>
    </div>
  );
}
