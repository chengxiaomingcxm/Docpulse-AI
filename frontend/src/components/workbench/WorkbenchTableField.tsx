import { Plus, Table2, Trash2 } from 'lucide-react';
import { useI18n } from '../../i18n';
import type { ExtractedFieldItem, QACitationItem, TableColumnDef } from '../../types';

interface WorkbenchTableFieldProps {
  field: ExtractedFieldItem;
  displayLabel: string;
  tableRows: Record<string, unknown>[];
  tableCols: TableColumnDef[];
  canEdit: boolean;
  tableCellIssuesMap: Record<string, 'missing' | 'invalid'>;
  registerTableCellRef: (cellKey: string, el: HTMLInputElement | null) => void;
  onSelectField: (fieldKey: string, source: 'canvas' | 'form', shouldFocusInput?: boolean) => void;
  onFocusCitation: (citation: QACitationItem) => void;
  onTableRowsChange: (fieldKey: string, nextRows: Record<string, unknown>[]) => void;
}

/**
 * 工作台多行明细表字段编辑器：支持行级原文坐标高亮、单元格校验告警定位与增删行。
 */
export function WorkbenchTableField({
  field,
  displayLabel,
  tableRows,
  tableCols,
  canEdit,
  tableCellIssuesMap,
  registerTableCellRef,
  onSelectField,
  onFocusCitation,
  onTableRowsChange,
}: WorkbenchTableFieldProps) {
  const { locale } = useI18n();

  return (
    <div className="space-y-2" onClick={(e) => e.stopPropagation()}>
      <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
        <table className="w-full text-left border-collapse text-[11px]">
          <thead>
            <tr className="bg-slate-50 border-b border-slate-200 text-slate-500 font-semibold">
              <th className="py-1.5 px-2 w-7 text-center">#</th>
              {tableCols.map((col) => (
                <th key={col.key} className="py-1.5 px-2 whitespace-nowrap">
                  {locale === 'en'
                    ? col.key === 'description'
                      ? 'Description'
                      : col.key === 'qty'
                        ? 'Qty'
                        : col.key === 'unit_price'
                          ? 'Unit Price'
                          : col.key === 'amount'
                            ? 'Amount'
                            : col.label
                    : col.label}
                </th>
              ))}
              {canEdit && <th className="py-1.5 px-1.5 w-7" />}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {tableRows.map((row, rowIdx) => {
              const rowBbox = Array.isArray(row._bbox)
                ? (row._bbox as [number, number, number, number])
                : null;
              const rowPage = typeof row._page === 'number' ? row._page : field.page;
              return (
                <tr
                  key={`${field.key}_row_${rowIdx}`}
                  onClick={() => {
                    if (rowBbox) {
                      onFocusCitation({
                        index: rowIdx + 1,
                        page: rowPage,
                        quote: String(row[tableCols[0]?.key] ?? ''),
                        bbox: rowBbox,
                        label: `${displayLabel} #${rowIdx + 1}`,
                      });
                    } else {
                      onSelectField(field.key, 'form');
                    }
                  }}
                  className="hover:bg-indigo-50/40 transition cursor-pointer"
                >
                  <td className="py-1 px-1.5 text-center text-slate-400 font-mono">
                    <span
                      title={
                        rowBbox
                          ? locale === 'zh'
                            ? '点击定位此行原文'
                            : 'Click to highlight row on document'
                          : ''
                      }
                      className={rowBbox ? 'text-indigo-600 font-semibold' : ''}
                    >
                      {rowIdx + 1}
                    </span>
                  </td>
                  {tableCols.map((col) => {
                    const cellIssueKey = `${field.key}:${rowIdx + 1}:${col.key}`;
                    const cellIssue = tableCellIssuesMap[cellIssueKey];
                    return (
                      <td key={col.key} className="py-1 px-1">
                        <input
                          ref={(el) => {
                            registerTableCellRef(cellIssueKey, el);
                          }}
                          type="text"
                          disabled={!canEdit}
                          value={String(row[col.key] ?? '')}
                          placeholder={
                            cellIssue === 'missing'
                              ? locale === 'zh'
                                ? '金额缺失'
                                : 'Missing'
                              : ''
                          }
                          title={
                            cellIssue === 'missing'
                              ? locale === 'zh'
                                ? `第 ${rowIdx + 1} 行金额缺失`
                                : `Row ${rowIdx + 1} amount missing`
                              : cellIssue === 'invalid'
                                ? locale === 'zh'
                                  ? `第 ${rowIdx + 1} 行格式无效`
                                  : `Row ${rowIdx + 1} invalid format`
                                : ''
                          }
                          onChange={(e) => {
                            const next = tableRows.map((r, idx) =>
                              idx === rowIdx ? { ...r, [col.key]: e.target.value } : r
                            );
                            onTableRowsChange(field.key, next);
                          }}
                          className={`w-full h-7 px-1.5 rounded border focus:bg-white text-[11px] text-slate-800 focus:outline-none disabled:text-slate-500 ${
                            cellIssue
                              ? 'border-rose-400 bg-rose-50/70 text-rose-900 placeholder:text-rose-500 focus:border-rose-500'
                              : 'border-transparent hover:border-slate-200 focus:border-indigo-400 bg-transparent'
                          } ${
                            col.type === 'number' || col.type === 'currency'
                              ? 'text-right font-mono min-w-14'
                              : 'min-w-28'
                          }`}
                        />
                      </td>
                    );
                  })}
                  {canEdit && (
                    <td className="py-1 px-1 text-center">
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          const next = tableRows.filter((_, idx) => idx !== rowIdx);
                          onTableRowsChange(field.key, next);
                        }}
                        className="p-1 rounded text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition cursor-pointer"
                        title={locale === 'zh' ? '删除此行' : 'Delete row'}
                      >
                        <Trash2 className="w-3 h-3" />
                      </button>
                    </td>
                  )}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <div className="flex items-center justify-between gap-2 text-[11px]">
        <div className="flex items-center gap-1.5 text-slate-500">
          <Table2 className="w-3.5 h-3.5 text-indigo-500" />
          <span>
            {locale === 'zh'
              ? `共 ${tableRows.length} 行（点击任意行高亮左侧原文）`
              : `${tableRows.length} row(s) — click any row to highlight source`}
          </span>
        </div>
        {canEdit && (
          <button
            type="button"
            onClick={() => {
              const blankRow: Record<string, unknown> = {
                _page: field.page,
                _bbox: null,
              };
              for (const col of tableCols) {
                blankRow[col.key] =
                  col.type === 'number' ? '1' : col.type === 'currency' ? '0.00' : '';
              }
              onTableRowsChange(field.key, [...tableRows, blankRow]);
            }}
            className="inline-flex items-center gap-1 px-2 py-1 rounded-md border border-indigo-200 bg-indigo-50 hover:bg-indigo-100 text-indigo-700 font-semibold transition cursor-pointer"
          >
            <Plus className="w-3 h-3" />
            {locale === 'zh' ? '新增明细行' : 'Add Row'}
          </button>
        )}
      </div>
    </div>
  );
}
