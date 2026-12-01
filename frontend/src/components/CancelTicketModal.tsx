import { useState, type FormEvent } from "react";

import { cancelTicket } from "../api/endpoints";
import type { Ticket } from "../api/types";
import { formatDateTime } from "../lib/format";
import { useAction } from "../lib/hooks";
import { ErrorNote, Field, Modal } from "./ui";

/** 取消案件的確認對話框：必須填寫原因，送出後保留取消者、時間與原因。 */
export default function CancelTicketModal({
  ticket,
  onClose,
  onDone,
}: {
  ticket: Pick<Ticket, "ticket_id" | "issue_type" | "status" | "assignments">;
  onClose: () => void;
  onDone: (ticket: Ticket) => void;
}) {
  const [reason, setReason] = useState("");
  const action = useAction();
  const inProgress = ticket.assignments.length > 0;

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    let updated: Ticket | null = null;
    const ok = await action.run(async () => {
      updated = await cancelTicket(ticket.ticket_id, { reason: reason.trim() });
    });
    if (ok && updated) onDone(updated);
  }

  return (
    <Modal title={`取消案件 #${ticket.ticket_id}`} onClose={onClose} width={520}>
      <form className="form" onSubmit={onSubmit}>
        <div className="note note-warn small">
          取消後案件不會再進行處理，且無法復原。
          {inProgress && "此案件已指派處理人員，取消後對方的待辦會移除，尚未檢查的維護結果也不再需要檢查。"}
          原有的分派與處理紀錄都會保留。
        </div>
        <Field label="取消原因" required hint="例如：重複回報、問題已自行排除、誤報。">
          <textarea value={reason} rows={3} maxLength={500} onChange={(e) => setReason(e.target.value)} autoFocus />
        </Field>
        {action.error && <ErrorNote message={action.error} />}
        <div className="btn-row">
          <button className="btn danger" disabled={action.busy || !reason.trim()}>
            {action.busy ? "取消中…" : "確認取消案件"}
          </button>
          <button type="button" className="btn" onClick={onClose}>
            返回
          </button>
        </div>
      </form>
    </Modal>
  );
}

/** 時間軸上的取消紀錄。 */
export function CancelRecord({ ticket }: { ticket: Pick<Ticket, "cancelled_at" | "cancelled_by_name" | "cancel_reason"> }) {
  if (!ticket.cancelled_at) return null;
  return (
    <div className="note note-warn small" style={{ marginTop: 10, display: "block" }}>
      <strong>已取消</strong>
      {ticket.cancelled_by_name && `（${ticket.cancelled_by_name}）`} · {formatDateTime(ticket.cancelled_at)}
      <br />
      原因：{ticket.cancel_reason}
    </div>
  );
}
