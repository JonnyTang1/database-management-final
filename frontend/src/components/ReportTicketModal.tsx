import { useState, type FormEvent } from "react";
import { Link, useLocation } from "react-router-dom";

import { createTicket } from "../api/endpoints";
import { ISSUE_TYPES } from "../api/types";
import { useAuth } from "../auth";
import { useAction } from "../lib/hooks";
import { ErrorNote, Field, InfoNote, Modal, PhotoInput } from "./ui";

/**
 * 新增問題回報（企畫書 1.1.2-1），從路樹查詢的地圖或路樹詳情頁開啟，路樹已選定。
 *
 * 匿名回報的 reporter_id 存為 NULL，送出後無法查詢後續進度，因此在勾選時明確提醒。
 * 未登入也可以回報，此時一律為匿名。
 */
export default function ReportTicketModal({
  tree,
  onClose,
  onDone,
}: {
  tree: { tree_id: number; address: string; open_ticket_count: number };
  onClose: () => void;
  /** 送出成功後呼叫（例如重新載入路樹的待處理案件數） */
  onDone?: (ticketId: number) => void;
}) {
  const { user } = useAuth();
  const location = useLocation();
  const [issueType, setIssueType] = useState<string>(ISSUE_TYPES[0]);
  const [customIssue, setCustomIssue] = useState("");
  const [description, setDescription] = useState("");
  const [photos, setPhotos] = useState<string[]>([]);
  const [anonymousChoice, setAnonymous] = useState(false);
  const anonymous = !user || anonymousChoice;
  const [created, setCreated] = useState<number | null>(null);
  const action = useAction();
  const finalIssueType = issueType === "其他" ? customIssue.trim() : issueType;
  const loginLink = `/login?next=${encodeURIComponent(location.pathname + location.search)}`;

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (!finalIssueType) {
      action.setError("請填寫問題類型");
      return;
    }
    await action.run(async () => {
      const ticket = await createTicket({
        tree_id: tree.tree_id,
        issue_type: finalIssueType,
        description,
        photo_urls: photos,
        anonymous,
      });
      setCreated(ticket.ticket_id);
      onDone?.(ticket.ticket_id);
    });
  }

  if (created !== null) {
    return (
      <Modal title="回報已送出" onClose={onClose} width={520}>
        <p>
          案件編號 <strong>#{created}</strong> 已建立，管理員受理後會安排處理人員。
        </p>
        <p className="muted small" style={{ marginTop: 6 }}>
          {anonymous
            ? "這是匿名回報，案件仍會進入處理流程，但無法在「我的案件」中追蹤進度。"
            : "可以在「我的案件」查看後續的處理進度與維護結果，結案前也可以在那裡取消。"}
        </p>
        <div className="btn-row" style={{ marginTop: 14 }}>
          {!anonymous && (
            <Link className="btn primary" to="/my/tickets">
              查看我的案件
            </Link>
          )}
          <button className="btn" onClick={onClose}>
            關閉
          </button>
        </div>
      </Modal>
    );
  }

  return (
    <Modal title={`回報路樹 #${tree.tree_id} 的問題`} onClose={onClose} width={620}>
      <p className="muted small">{tree.address}</p>
      {tree.open_ticket_count > 0 && (
        <InfoNote>
          這棵樹已有 {tree.open_ticket_count} 筆處理中的案件，若是同一個問題可以不必重複回報。
        </InfoNote>
      )}
      <form className="form" style={{ marginTop: 14 }} onSubmit={onSubmit}>
        <Field label="問題類型" required>
          <select value={issueType} onChange={(e) => setIssueType(e.target.value)}>
            {ISSUE_TYPES.map((type) => (
              <option key={type} value={type}>
                {type}
              </option>
            ))}
          </select>
        </Field>

        {issueType === "其他" && (
          <Field label="請說明問題類型" required>
            <input
              type="text"
              value={customIssue}
              maxLength={30}
              placeholder="例如：樹穴積水"
              onChange={(e) => setCustomIssue(e.target.value)}
            />
          </Field>
        )}

        <Field label="問題概述" hint="描述位置、嚴重程度與發生時間，有助於管理員判斷處理順序。">
          <textarea
            value={description}
            rows={4}
            placeholder="例如：主幹西側一根大枝條斷裂垂掛在人行道上方，颱風過後就一直是這樣。"
            onChange={(e) => setDescription(e.target.value)}
          />
        </Field>

        <Field label="現場照片" hint="最多 5 張，有照片可以大幅加快受理速度。">
          <PhotoInput prefix="tickets" value={photos} onChange={setPhotos} />
        </Field>

        {user ? (
          <label className="check">
            <input type="checkbox" checked={anonymousChoice} onChange={(e) => setAnonymous(e.target.checked)} />
            匿名回報
          </label>
        ) : (
          <InfoNote>
            目前未登入，這筆回報會以匿名方式送出。若想追蹤處理進度，請先<Link to={loginLink}>登入</Link>。
          </InfoNote>
        )}
        {user && anonymous && (
          <InfoNote>匿名回報一樣會進入處理流程，但系統不會記錄回報人，之後無法查詢這筆案件的進度。</InfoNote>
        )}

        {action.error && <ErrorNote message={action.error} />}

        <div className="btn-row">
          <button className="btn primary" disabled={action.busy}>
            {action.busy ? "送出中…" : "送出回報"}
          </button>
          <button type="button" className="btn" onClick={onClose}>
            取消
          </button>
        </div>
      </form>
    </Modal>
  );
}
