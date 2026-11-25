import { useEffect, useRef, useState, type ReactNode } from "react";

import { errorMessage, uploadPhoto } from "../api/client";

import type { Tone } from "../api/types";

// ---------------------------------------------------------------- 版面

export function PageHeader({
  title,
  description,
  actions,
}: {
  title: string;
  description?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <header className="page-header">
      <div>
        <h1>{title}</h1>
        {description && <p className="page-desc">{description}</p>}
      </div>
      {actions && <div className="page-actions">{actions}</div>}
    </header>
  );
}

export function Section({
  title,
  description,
  actions,
  children,
}: {
  title: string;
  description?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="section">
      <div className="section-head">
        <div>
          <h2>{title}</h2>
          {description && <p className="section-desc">{description}</p>}
        </div>
        {actions && <div className="section-actions">{actions}</div>}
      </div>
      {children}
    </section>
  );
}

export function Panel({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <div className={`panel ${className}`.trim()}>{children}</div>;
}

// ---------------------------------------------------------------- 狀態

export function Pill({ tone = "neutral", children }: { tone?: Tone; children: ReactNode }) {
  return <span className={`pill pill-${tone}`}>{children}</span>;
}

export function Loading({ label = "載入中…" }: { label?: string }) {
  return (
    <div className="loading" role="status">
      <span className="spinner" aria-hidden="true" />
      {label}
    </div>
  );
}

export function ErrorNote({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="note note-error" role="alert">
      <span>{message}</span>
      {onRetry && (
        <button className="btn small" onClick={onRetry}>
          重試
        </button>
      )}
    </div>
  );
}

export function SuccessNote({ message }: { message: string }) {
  return (
    <div className="note note-ok" role="status">
      {message}
    </div>
  );
}

export function InfoNote({ children }: { children: ReactNode }) {
  return <div className="note note-info">{children}</div>;
}

export function EmptyState({ title, hint, action }: { title: string; hint?: ReactNode; action?: ReactNode }) {
  return (
    <div className="empty">
      <p className="empty-title">{title}</p>
      {hint && <p className="muted small">{hint}</p>}
      {action}
    </div>
  );
}

/** 載入 / 錯誤 / 空清單三種狀態的統一處理。 */
export function AsyncBlock<T>({
  state,
  empty,
  children,
}: {
  state: { data: T | null; loading: boolean; error: string | null; reload: () => void };
  empty?: ReactNode;
  children: (data: T) => ReactNode;
}) {
  if (state.loading && state.data === null) return <Loading />;
  if (state.error) return <ErrorNote message={state.error} onRetry={state.reload} />;
  if (state.data === null) return empty ? <>{empty}</> : null;
  if (Array.isArray(state.data) && state.data.length === 0 && empty) return <>{empty}</>;
  return <>{children(state.data)}</>;
}

// ---------------------------------------------------------------- 數字卡

export function MetricGrid({ children }: { children: ReactNode }) {
  return <div className="metric-grid">{children}</div>;
}

export function Metric({
  label,
  value,
  sub,
  tone,
}: {
  label: string;
  value: ReactNode;
  sub?: ReactNode;
  tone?: Tone;
}) {
  return (
    <div className={`metric${tone ? ` metric-${tone}` : ""}`}>
      <span className="metric-label">{label}</span>
      <span className="metric-value">{value}</span>
      {sub && <span className="metric-sub">{sub}</span>}
    </div>
  );
}

// ---------------------------------------------------------------- 表單

export function Field({
  label,
  hint,
  required,
  children,
}: {
  label: string;
  hint?: ReactNode;
  required?: boolean;
  children: ReactNode;
}) {
  return (
    <label className="field">
      <span className="field-label">
        {label}
        {required && <span className="req" aria-hidden="true"> *</span>}
      </span>
      {children}
      {hint && <span className="field-hint">{hint}</span>}
    </label>
  );
}

export function Toolbar({ children }: { children: ReactNode }) {
  return <div className="toolbar">{children}</div>;
}

/** 幾個選項之間切換（狀態篩選、分頁標籤）。 */
export function Segmented<T extends string>({
  value,
  options,
  onChange,
}: {
  value: T;
  options: { value: T; label: string; count?: number }[];
  onChange: (value: T) => void;
}) {
  return (
    <div className="segmented" role="tablist">
      {options.map((opt) => (
        <button
          key={opt.value}
          type="button"
          role="tab"
          aria-selected={value === opt.value}
          className={value === opt.value ? "on" : ""}
          onClick={() => onChange(opt.value)}
        >
          {opt.label}
          {opt.count !== undefined && <span className="seg-count">{opt.count}</span>}
        </button>
      ))}
    </div>
  );
}

// ---------------------------------------------------------------- 表格

export function TableWrap({ children }: { children: ReactNode }) {
  return <div className="table-wrap">{children}</div>;
}

export function Pager({
  page,
  count,
  pageSize,
  onChange,
}: {
  page: number;
  count: number;
  pageSize: number;
  onChange: (page: number) => void;
}) {
  const pages = Math.max(1, Math.ceil(count / pageSize));
  if (pages <= 1) return null;
  return (
    <div className="pager">
      <button className="btn small" disabled={page <= 1} onClick={() => onChange(page - 1)}>
        上一頁
      </button>
      <span className="muted small">
        第 {page} / {pages} 頁 · 共 {count} 筆
      </span>
      <button className="btn small" disabled={page >= pages} onClick={() => onChange(page + 1)}>
        下一頁
      </button>
    </div>
  );
}

// ---------------------------------------------------------------- 對話框

export function Modal({
  title,
  onClose,
  children,
  width,
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
  width?: number;
}) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }
    document.addEventListener("keydown", onKey);
    ref.current?.focus();
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div className="modal-backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div
        className="modal"
        style={width ? { maxWidth: width } : undefined}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        tabIndex={-1}
        ref={ref}
      >
        <div className="modal-head">
          <h2>{title}</h2>
          <button className="icon-btn" onClick={onClose} aria-label="關閉">
            ✕
          </button>
        </div>
        <div className="modal-body">{children}</div>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- 照片

/**
 * 照片欄位。
 *
 * 資料字典中照片以 VARCHAR(255) 的路徑儲存（TICKET_PHOTO / RESULT_PHOTO /
 * LOG_PHOTO）。選檔後立即呼叫 `POST /api/uploads/` 上傳，取得的路徑在送出表單時
 * 以 photo_urls 一併傳給 API。
 */
export function PhotoInput({
  prefix,
  value,
  onChange,
  max = 5,
}: {
  prefix: string;
  value: string[];
  onChange: (value: string[]) => void;
  max?: number;
}) {
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onFiles(files: File[]) {
    setError(null);
    setUploading(true);
    try {
      const urls: string[] = [];
      for (const file of files.slice(0, Math.max(0, max - value.length))) {
        urls.push(await uploadPhoto(file, prefix));
      }
      onChange([...value, ...urls].slice(0, max));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setUploading(false);
    }
  }

  return (
    <div className="photo-input">
      <div className="photo-input-row">
        <label className={`btn small${uploading || value.length >= max ? " disabled" : ""}`}>
          {uploading ? "上傳中…" : "選擇照片"}
          <input
            type="file"
            accept="image/jpeg,image/png,image/gif,image/webp"
            multiple
            hidden
            disabled={uploading || value.length >= max}
            onChange={(e) => {
              const files = [...(e.target.files ?? [])];
              e.target.value = "";
              void onFiles(files);
            }}
          />
        </label>
        <span className="muted small">
          最多 {max} 張（{value.length}/{max}）
        </span>
      </div>
      {error && <p className="error small">{error}</p>}
      {value.length > 0 && (
        <ul className="photo-list">
          {value.map((url) => (
            <li key={url}>
              <span className="photo-name" title={url}>
                {url.split("/").pop()}
              </span>
              <button type="button" className="icon-btn" onClick={() => onChange(value.filter((u) => u !== url))} aria-label="移除">
                ✕
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/** 後端實際提供的檔案（/media/...）可直接顯示；mock 的假路徑只顯示檔名。 */
function isServedUrl(url: string): boolean {
  return url.startsWith("/media/") || /^https?:\/\//.test(url);
}

/** 顯示已儲存的照片路徑。 */
export function PhotoGrid({ photos, label = "照片" }: { photos: string[]; label?: string }) {
  if (!photos.length) return null;
  return (
    <div className="photo-grid">
      <span className="muted small">
        {label}（{photos.length}）
      </span>
      <ul>
        {photos.map((url) => (
          <li key={url} title={url}>
            {isServedUrl(url) ? (
              <a href={url} target="_blank" rel="noreferrer">
                <img className="photo-img" src={url} alt={url.split("/").pop()} loading="lazy" />
              </a>
            ) : (
              <>
                <span className="photo-thumb" aria-hidden="true">
                  🖼
                </span>
                {url.split("/").pop()}
              </>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

// ---------------------------------------------------------------- 其他

/** 鍵值對的細節清單。 */
export function DetailList({ items }: { items: { label: string; value: ReactNode }[] }) {
  return (
    <dl className="detail-list">
      {items.map((item) => (
        <div key={item.label}>
          <dt>{item.label}</dt>
          <dd>{item.value}</dd>
        </div>
      ))}
    </dl>
  );
}

/** 樹木的問題旗標（root_stone / trunk_wire / brch_light / brch_shoe）。 */
export function TreeFlags({
  tree,
}: {
  tree: { root_stone: boolean; trunk_wire: boolean; brch_light: boolean; brch_shoe: boolean };
}) {
  const flags = [
    tree.root_stone && "根部受限",
    tree.trunk_wire && "樹幹纏繞",
    tree.brch_light && "枝碰路燈",
    tree.brch_shoe && "枝掛異物",
  ].filter(Boolean) as string[];
  if (!flags.length) return <span className="muted small">無</span>;
  return (
    <span className="flag-row">
      {flags.map((f) => (
        <span key={f} className="flag">
          {f}
        </span>
      ))}
    </span>
  );
}
