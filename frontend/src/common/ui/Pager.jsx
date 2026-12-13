
import { useLanguage as useUiLanguage } from "../../i18n/LanguageContext";
// Chân bảng: "Hiển thị x / y ..." bên trái, phân trang gọn bên phải.
function pageItems(pages, current) {
  if (pages <= 7) return Array.from({ length: pages }, (_, i) => i + 1)
  const items = [1]
  const start = Math.max(2, current - 1)
  const end = Math.min(pages - 1, current + 1)
  if (start > 2) items.push('left-ellipsis')
  for (let p = start; p <= end; p += 1) items.push(p)
  if (end < pages - 1) items.push('right-ellipsis')
  items.push(pages)
  return items
}

export default function Pager({ text, pages = 0, page = 1, onPage }) {
  const { t: uiT } = useUiLanguage()

  const safePages = Number.isFinite(pages) && pages > 0 ? Math.floor(pages) : 0
  const safePage = Math.min(Math.max(1, page), Math.max(1, safePages))
  return (
    <div className="u-foot">
      <span>{uiT(text)}</span>
      {safePages > 1 && (
        <div className="u-pager">
          <button type="button" disabled={safePage <= 1} onClick={() => onPage?.(Math.max(1, safePage - 1))} aria-label={uiT("Trang trước")}>‹</button>
          {pageItems(safePages, safePage).map((item) => (
            typeof item === 'number'
              ? <button key={item} type="button" className={item === safePage ? 'is-active' : ''} onClick={() => onPage?.(item)}>{item}</button>
              : <span key={item} style={{ padding: '0 4px', color: 'var(--muted, #64748b)' }}>…</span>
          ))}
          <button type="button" disabled={safePage >= safePages} onClick={() => onPage?.(Math.min(safePages, safePage + 1))} aria-label="Trang sau">›</button>
        </div>
      )}
    </div>
  )
}
