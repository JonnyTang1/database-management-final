const PAGE_SIZE = 50;

export default function Pager({
  page,
  count,
  onChange,
}: {
  page: number;
  count: number;
  onChange: (page: number) => void;
}) {
  const pages = Math.max(1, Math.ceil(count / PAGE_SIZE));
  if (pages <= 1) return null;
  return (
    <div className="pager">
      <button className="btn small" disabled={page <= 1} onClick={() => onChange(page - 1)}>
        上一頁
      </button>
      <span className="muted small">
        第 {page} / {pages} 頁（共 {count} 筆）
      </span>
      <button className="btn small" disabled={page >= pages} onClick={() => onChange(page + 1)}>
        下一頁
      </button>
    </div>
  );
}
