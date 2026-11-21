import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";

import { listMyTasks, submitMaintResult } from "../../api/endpoints";
import {
  MAINT_RESULT_STATUS_LABEL,
  MAINT_RESULT_STATUS_TONE,
  TICKET_TYPE_LABEL,
  type AssignmentTask,
} from "../../api/types";
import {
  AsyncBlock,
  EmptyState,
  ErrorNote,
  Field,
  Modal,
  Panel,
  PageHeader,
  PhotoGrid,
  PhotoInput,
  Pill,
  Segmented,
  Toolbar,
} from "../../components/ui";
import { daysUntil, dueText, formatDate, formatDateTime, todayString } from "../../lib/format";
import { useAction, useAsync } from "../../lib/hooks";

/**
 * 待辦工作（企畫書 1.1.2-5 與 1.1.3-2、1.1.3-3）。
 *
 * 認養人與維護人員的工作都是 ASSIGNMENT，流程相同，因此共用這個頁面；
 * 只有要求補件（need_more）的案件會重新出現在待處理清單中。
 */
export default function MyTasksPage() {
  const [tab, setTab] = useState<"open" | "done">("open");
  const [target, setTarget] = useState<AssignmentTask | null>(null);
  const state = useAsync(() => listMyTasks({ done: tab === "done" }), [tab]);

  return (
    <>
      <PageHeader
        title="待辦工作"
        description="管理員分派給你的案件。完成後請回報處理內容與照片，管理員檢查通過才算結案。"
      />

      <Toolbar>
        <Segmented<"open" | "done">
          value={tab}
          onChange={setTab}
          options={[
            { value: "open", label: "待處理" },
            { value: "done", label: "已完成" },
          ]}
        />
      </Toolbar>

      <AsyncBlock
        state={state}
        empty={
          <EmptyState
            title={tab === "open" ? "目前沒有待處理的工作" : "還沒有已完成的工作"}
            hint={tab === "open" ? "管理員分派案件後會出現在這裡。" : undefined}
          />
        }
      >
        {(tasks) => (
          <div className="stack">
            {tasks.map((task) => (
              <TaskCard key={task.assignment_id} task={task} onReport={() => setTarget(task)} />
            ))}
          </div>
        )}
      </AsyncBlock>

      {target && (
        <ReportResultModal
          task={target}
          onClose={() => setTarget(null)}
          onDone={() => {
            setTarget(null);
            state.reload();
          }}
        />
      )}
    </>
  );
}

function TaskCard({ task, onReport }: { task: AssignmentTask; onReport: () => void }) {
  const overdue = !task.resolved && task.latest_status !== "approved" && daysUntil(task.due_date) < 0;
  const needMore = task.latest_status === "need_more";
  const waiting = task.latest_status === "pending";

  return (
    <Panel>
      <div className="inline" style={{ justifyContent: "space-between", alignItems: "flex-start" }}>
        <div>
          <div className="inline">
            <strong>案件 #{task.ticket_id}</strong>
            <span>{task.issue_type}</span>
            {task.ticket_type === "scheduled" && <Pill>{TICKET_TYPE_LABEL.scheduled}</Pill>}
            {task.resolved && <Pill tone="ok">已結案</Pill>}
            {needMore && <Pill tone="warn">需補件</Pill>}
            {waiting && <Pill tone="info">等待檢查</Pill>}
            {overdue && <Pill tone="error">{dueText(task.due_date)}</Pill>}
          </div>
          <p className="muted small" style={{ marginTop: 4 }}>
            <Link to={`/trees/${task.tree_id}`}>#{task.tree_id}</Link> {task.tree_address} · {task.tree_zipcode}
          </p>
        </div>
        <div className="inline">
          {!task.resolved && (
            <button className="btn primary small" onClick={onReport}>
              {needMore ? "重新回報" : task.results.length ? "補充回報" : "回報處理結果"}
            </button>
          )}
        </div>
      </div>

      {task.description && <p className="small" style={{ marginTop: 10 }}>{task.description}</p>}

      <div className="inline small muted" style={{ marginTop: 8 }}>
        <span>分派人：{task.assigned_by_name}</span>
        <span>·</span>
        <span>分派時間：{formatDate(task.assigned_at)}</span>
        <span>·</span>
        <span className={overdue ? "error" : undefined}>完成期限：{formatDate(task.due_date)}（{dueText(task.due_date)}）</span>
      </div>

      <PhotoGrid photos={task.ticket_photos} label="回報照片" />

      {task.results.length > 0 && (
        <ul className="timeline" style={{ marginTop: 14 }}>
          {task.results.map((result) => (
            <li key={result.result_id} className={result.status === "approved" ? "done" : "active"}>
              <div className="timeline-head">
                {formatDate(result.work_date)} 回報
                <Pill tone={MAINT_RESULT_STATUS_TONE[result.status]}>{MAINT_RESULT_STATUS_LABEL[result.status]}</Pill>
                <span className="timeline-time">{formatDateTime(result.submitted_at)}</span>
              </div>
              <div className="timeline-body">
                <div className="small">{result.content}</div>
                {result.note && <div className="muted small">備註：{result.note}</div>}
                {result.review_comment && (
                  <div className={result.status === "need_more" ? "warn-text small" : "muted small"}>
                    管理員意見：{result.review_comment}
                  </div>
                )}
                <PhotoGrid photos={result.photos} label="處理照片" />
              </div>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}

function ReportResultModal({
  task,
  onClose,
  onDone,
}: {
  task: AssignmentTask;
  onClose: () => void;
  onDone: () => void;
}) {
  const [workDate, setWorkDate] = useState(todayString());
  const [content, setContent] = useState("");
  const [note, setNote] = useState("");
  const [photos, setPhotos] = useState<string[]>([]);
  const action = useAction();
  const needMore = task.latest_status === "need_more";
  const reviewComment = task.results.find((r) => r.status === "need_more")?.review_comment;

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    const ok = await action.run(() =>
      submitMaintResult(task.assignment_id, {
        work_date: workDate,
        content,
        note,
        photo_urls: photos,
      }),
    );
    if (ok) onDone();
  }

  return (
    <Modal title={`回報處理結果 — 案件 #${task.ticket_id}`} onClose={onClose}>
      {needMore && reviewComment && (
        <div className="note note-warn" style={{ marginBottom: 14 }}>
          管理員要求補件：{reviewComment}
        </div>
      )}

      <form className="form" onSubmit={onSubmit}>
        <Field label="維護日期" required>
          <input
            type="date"
            value={workDate}
            max={todayString()}
            onChange={(e) => setWorkDate(e.target.value)}
            required
          />
        </Field>

        <Field label="處理內容" required hint="說明實際做了什麼，例如鋸除的部位、清運數量、使用的材料。">
          <textarea value={content} rows={4} onChange={(e) => setContent(e.target.value)} required />
        </Field>

        <Field label="備註">
          <textarea value={note} rows={2} onChange={(e) => setNote(e.target.value)} />
        </Field>

        <Field label="完成照片" hint="管理員會依照片檢查，建議拍攝處理前後的對照。">
          <PhotoInput prefix="results" value={photos} onChange={setPhotos} />
        </Field>

        {action.error && <ErrorNote message={action.error} />}

        <div className="btn-row">
          <button className="btn primary" disabled={action.busy}>
            {action.busy ? "送出中…" : "送出"}
          </button>
          <button type="button" className="btn" onClick={onClose}>
            取消
          </button>
        </div>
      </form>
    </Modal>
  );
}
