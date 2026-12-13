import { useEffect, useId, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Download, Eye, FileText, Inbox, X } from 'lucide-react';
import { Btn, Chip } from '../../../../common/ui/index';
import { downloadMaterial } from './tienIch';
import { portalFileSource } from '../../../../api/studentPortal';
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";


export function EmptyState({ title = 'Chưa có dữ liệu', description, children }) {
  const { t: uiT } = useUiLanguage()
  return (
    <div className="sp-empty">
      <span>
        <Inbox size={30} strokeWidth={1.4} />
      </span>
      <h3>{uiT(title)}</h3>
      <p>{uiT(description)}</p>
      {children}
    </div>
  );
}

export function SectionHeader({ title, description, children }) {
  const { t: uiT } = useUiLanguage()
  return (
    <div className="sp-section-heading">
      <div>
        <h2>{uiT(title)}</h2>
        {description && <p>{uiT(description)}</p>}
      </div>
      {children}
    </div>
  );
}

const STATUS_LABELS = {
  dangHoc: ['Đang học', 'blue'],
  choXacNhan: ['Chờ xác nhận', 'amber'],
  hoanThanh: ['Hoàn thành', 'green'],
  sapToi: ['Sắp tới', 'muted'],
  sapHoc: ['Sắp học', 'blue'],
  daHoc: ['Đã học', 'green'],
  daHuy: ['Đã hủy', 'red'],
  daThanhToan: ['Đã thanh toán', 'green'],
  chuaThanhToan: ['Chưa thanh toán', 'amber'],
  daGui: ['Đã gửi', 'blue'],
  coMat: ['Có mặt', 'green'],
  diTre: ['Đi trễ', 'amber'],
  vangCoPhep: ['Vắng có phép', 'muted'],
  vangKhongPhep: ['Vắng không phép', 'red'],
};

export function StatusBadge({ status }) {
  const { t: uiT } = useUiLanguage()

  const [label, tone] = STATUS_LABELS[status] ?? [status, 'muted'];
  return <Chip tone={tone}>{uiT(label)}</Chip>;
}

export function Dialog({ title, subtitle: description, onClose, size = 'md', children }) {
  const { t: uiT } = useUiLanguage()

  const containerRef = useRef(null);
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;
  const titleId = useId();
  useEffect(() => {
    const previousElement = document.activeElement;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    const getFocusableElements = () =>
      [
        ...containerRef.current.querySelectorAll(
          'button, input, select, textarea, a[href], [tabindex]'
        ),
      ].filter(
        (element) => !element.disabled && element.tabIndex >= 0 && element.getClientRects().length
      );
    const focusableElements = getFocusableElements();
    (
      focusableElements.find((field) => field.matches('input,select,textarea')) ??
      focusableElements[0] ??
      containerRef.current
    ).focus({ preventScroll: true });
    function handleKeyDown(event) {
      const dialogs = document.querySelectorAll('.sp-dialog');
      if (dialogs[dialogs.length - 1] !== containerRef.current) return;
      if (event.key === 'Escape') {
        event.preventDefault();
        onCloseRef.current();
      }
      if (event.key !== 'Tab') return;
      const focusableElements = getFocusableElements();
      const firstElement = focusableElements[0];
      const lastElement = focusableElements.at(-1);
      if (!firstElement) {
        event.preventDefault();
        containerRef.current.focus();
      } else if (
        !focusableElements.includes(document.activeElement) ||
        (event.shiftKey && document.activeElement === firstElement)
      ) {
        event.preventDefault();
        (event.shiftKey ? lastElement : firstElement).focus();
      } else if (!event.shiftKey && document.activeElement === lastElement) {
        event.preventDefault();
        firstElement.focus();
      }
    }
    document.addEventListener('keydown', handleKeyDown);
    return () => {
      document.removeEventListener('keydown', handleKeyDown);
      document.body.style.overflow = previousOverflow;
      if (previousElement?.isConnected) previousElement.focus({ preventScroll: true });
    };
  }, []);
  return createPortal(
    <div
      className="u-overlay sp-dialog-overlay"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <section
        ref={containerRef}
        tabIndex={-1}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className={`u-modal u-modal--${size} sp-dialog`}
      >
        <header className="u-modal__head">
          <div>
            <h2 id={titleId} className="u-modal__title">
              {title}
            </h2>
            {description && <p className="u-modal__sub">{description}</p>}
          </div>
          <button type="button" className="u-modal__close" aria-label={uiT("Đóng")} onClick={onClose}>
            <X size={17} />
          </button>
        </header>
        {children}
      </section>
    </div>,
    document.body
  );
}

export function FileAttachment({ file }) {
  const { t: uiT } = useUiLanguage()

  const [isPreviewOpen, setIsPreviewOpen] = useState(false);
  const [previewUrl, setPreviewUrl] = useState('');
  const [fileError, setFileError] = useState('');
  const [downloading, setDownloading] = useState(false);
  useEffect(() => {
    if (!isPreviewOpen) return;
    let active = true;
    let url;
    setFileError('');
    portalFileSource(file).then((source) => {
      url = source;
      if (active) setPreviewUrl(source);
      else URL.revokeObjectURL(source);
    }).catch(() => { if (active) setFileError('Không tải được tài liệu. Vui lòng thử lại.'); });
    return () => { active = false; if (url) URL.revokeObjectURL(url); setPreviewUrl(''); };
  }, [isPreviewOpen, file.downloadPath]);
  async function download() {
    setFileError('');
    setDownloading(true);
    try { await downloadMaterial(file); }
    catch { setFileError('Không tải được tài liệu. Vui lòng kiểm tra quyền truy cập và thử lại.'); }
    finally { setDownloading(false); }
  }
  return (
    <>
      <div className="sp-file">
        <span className="sp-file-icon">
          <FileText size={21} />
        </span>
        <div className="sp-file-name">
          <strong>{file.ten}</strong>
          <small>
            {file.loai} · {file.dungLuong}
          </small>
        </div>
        <div className="sp-file-actions">
          <Btn size="xs" variant="ghost" icon={Eye} onClick={() => setIsPreviewOpen(true)}>{uiT("Xem")}</Btn>
          <Btn size="xs" variant="soft" icon={Download} onClick={download} disabled={downloading}>{uiT("Tải xuống")}</Btn>
        </div>
      </div>
      {fileError && <p className="sp-error" role="alert">{uiT(fileError)}</p>}
      {isPreviewOpen && (
        <Dialog
          title={file.ten}
          subtitle={uiT("Tài liệu từ trung tâm · NEKO EDU")}
          size="lg"
          onClose={() => setIsPreviewOpen(false)}
        >
          <div className="sp-dialog-body">
            {!previewUrl && !fileError && <p role="status">{uiT("Đang tải tài liệu…")}</p>}
            {previewUrl && file.loai === 'PDF' && <iframe title={file.ten} src={previewUrl} style={{ width: '100%', height: 500, border: 0 }} />}
            {previewUrl && !['PDF', 'MP3'].includes(file.loai) && <p>{uiT("Tải tài liệu để mở bằng ứng dụng phù hợp.")}</p>}
            {file.loai === 'MP3' && previewUrl && (
              <audio className="sp-audio" controls src={previewUrl}>{uiT("Trình duyệt chưa hỗ trợ phát âm thanh.")}</audio>
            )}
          </div>
          <div className="sp-dialog-actions">
            <Btn variant="ghost" onClick={() => setIsPreviewOpen(false)}>{uiT("Đóng")}</Btn>
            <Btn icon={Download} onClick={download} disabled={downloading}>{uiT("Tải tài liệu")}</Btn>
          </div>
        </Dialog>
      )}
    </>
  );
}
