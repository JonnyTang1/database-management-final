import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { createTicket, getTree } from "../../api/endpoints";
import { ISSUE_TYPES, type Tree } from "../../api/types";
import TreePicker from "../../components/TreePicker";
import MapSearch from "../../components/map/MapSearch";
import TreeMap, { type FocusTarget } from "../../components/map/TreeMap";
import { MAP_COLORS } from "../../components/map/colors";
import { mapStatusText, useTreesInView } from "../../components/map/useTreesInView";
import { ErrorNote, Field, InfoNote, Panel, PageHeader, PhotoInput } from "../../components/ui";
import { useAuth } from "../../auth";
import { useAction } from "../../lib/hooks";

/**
 * 新增問題回報（企畫書 1.1.2-1）。
 *
 * 可從路樹詳情頁帶 `?tree=<tree_id>` 進來自動選好路樹。
 * 匿名回報的 reporter_id 存為 NULL，送出後無法查詢後續進度，
 * 因此在勾選時明確提醒。未登入也可以回報，此時一律為匿名。
 * 路樹可在地圖上點選，或以編號、地址、地點搜尋。
 */

const MAP_LEGEND = [
  { label: "路樹", color: MAP_COLORS.green },
  { label: "已有處理中的案件", color: MAP_COLORS.orange },
];
export default function ReportPage() {
  const [params] = useSearchParams();
  const presetTreeId = Number(params.get("tree"));

  const [tree, setTree] = useState<Tree | null>(null);
  const [issueType, setIssueType] = useState<string>(ISSUE_TYPES[0]);
  const [customIssue, setCustomIssue] = useState("");
  const [description, setDescription] = useState("");
  const [photos, setPhotos] = useState<string[]>([]);
  const { user } = useAuth();
  const [anonymousChoice, setAnonymous] = useState(false);
  const anonymous = !user || anonymousChoice;
  const [created, setCreated] = useState<number | null>(null);
  const action = useAction();
  const mapFilters = useMemo(() => ({}), []);
  const map = useTreesInView(mapFilters);
  const [focus, setFocus] = useState<FocusTarget | null>(null);

  useEffect(() => {
    if (!presetTreeId) return;
    getTree(presetTreeId)
      .then((detail) => {
        setTree(detail);
        setFocus({ lat: Number(detail.latitude), lng: Number(detail.longitude), key: Date.now() });
      })
      .catch(() => setTree(null));
  }, [presetTreeId]);

  /** 從地圖或搜尋結果選樹：表單需要完整資料，另外向後端取一次。 */
  function pickTree(treeId: number, fly = false) {
    getTree(treeId)
      .then((detail) => {
        setTree(detail);
        if (fly) setFocus({ lat: Number(detail.latitude), lng: Number(detail.longitude), key: Date.now() });
      })
      .catch((err: unknown) => action.setError(err instanceof Error ? err.message : "無法載入路樹"));
  }

  const finalIssueType = issueType === "其他" ? customIssue.trim() : issueType;

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (!tree) {
      action.setError("請先選擇發生問題的路樹");
      return;
    }
    if (!finalIssueType) {
      action.setError("請填寫問題類型");
      return;
    }
    const ok = await action.run(async () => {
      const ticket = await createTicket({
        tree_id: tree.tree_id,
        issue_type: finalIssueType,
        description,
        photo_urls: photos,
        anonymous,
      });
      setCreated(ticket.ticket_id);
    });
    if (ok) {
      setDescription("");
      setPhotos([]);
    }
  }

  if (created !== null) {
    return (
      <>
        <PageHeader title="回報已送出" />
        <Panel>
          <p>
            案件編號 <strong>#{created}</strong> 已建立，管理員受理後會安排處理人員。
          </p>
          <p className="muted small" style={{ marginTop: 6 }}>
            {anonymous
              ? "這是匿名回報，案件仍會進入處理流程，但無法在「我的案件」中追蹤進度。"
              : "可以在「我的案件」查看後續的處理進度與維護結果。"}
          </p>
          <div className="btn-row" style={{ marginTop: 14 }}>
            {!anonymous && (
              <Link className="btn primary" to="/my/tickets">
                查看我的案件
              </Link>
            )}
            <button
              className="btn"
              onClick={() => {
                setCreated(null);
                setTree(null);
                action.reset();
              }}
            >
              再回報一筆
            </button>
            <Link className="btn" to="/trees">
              回到路樹查詢
            </Link>
          </div>
        </Panel>
      </>
    );
  }

  return (
    <>
      <PageHeader
        title="回報路樹問題"
        description="選擇發生問題的路樹，填寫問題類型與概述並上傳照片。同一棵樹可以有多筆回報，各自有獨立的案件編號。"
      />

      <div className="map-layout">
        <TreeMap
          trees={map.trees}
          selectedId={tree?.tree_id}
          onSelectTree={(t) => pickTree(t.tree_id)}
          styleFor={(t) => ({ color: t.open_ticket_count ? MAP_COLORS.orange : MAP_COLORS.green })}
          onViewChange={map.onViewChange}
          focus={focus}
          legend={MAP_LEGEND}
          overlay={mapStatusText(map)}
        />
        <div className="map-side">
          <MapSearch
            onPickTree={(t) => pickTree(t.tree_id, true)}
            onPickPlace={(p) => setFocus({ lat: p.lat, lng: p.lng, zoom: 18, key: Date.now() })}
          />
          <p className="muted small">
            在地圖上點選發生問題的路樹，或以路樹編號、地址、地點搜尋；橘色標記代表已有尚未結案的案件。
          </p>
          {tree && tree.open_ticket_count > 0 && (
            <InfoNote>
              路樹 #{tree.tree_id} 已有 {tree.open_ticket_count} 筆處理中的案件，若是同一個問題可以不必重複回報。
            </InfoNote>
          )}
        </div>
      </div>

      <div className="split">
        <Panel>
          <form className="form" onSubmit={onSubmit}>
            <Field label="發生問題的路樹" required hint="在上方地圖點選，或輸入路樹編號、地址搜尋。">
              <TreePicker
                value={tree}
                onChange={(t) => {
                  setTree(t);
                  if (t) setFocus({ lat: Number(t.latitude), lng: Number(t.longitude), key: Date.now() });
                }}
                filter={{ is_active: true }}
              />
            </Field>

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
                rows={5}
                placeholder="例如：主幹西側一根大枝條斷裂垂掛在人行道上方，颱風過後就一直是這樣。"
                onChange={(e) => setDescription(e.target.value)}
              />
            </Field>

            <Field label="現場照片" hint="最多 5 張，有照片可以大幅加快受理速度。">
              <PhotoInput prefix="tickets" value={photos} onChange={setPhotos} />
            </Field>

            {user ? (
              <label className="check">
                <input type="checkbox" checked={anonymous} onChange={(e) => setAnonymous(e.target.checked)} />
                匿名回報
              </label>
            ) : (
              <InfoNote>
                目前未登入，這筆回報會以匿名方式送出。若想追蹤處理進度，請先<Link to="/login?next=%2Freport">登入</Link>。
              </InfoNote>
            )}
            {user && anonymous && (
              <InfoNote>匿名回報一樣會進入處理流程，但系統不會記錄回報人，之後無法查詢這筆案件的進度。</InfoNote>
            )}

            {action.error && <ErrorNote message={action.error} />}

            <button className="btn primary" disabled={action.busy}>
              {action.busy ? "送出中…" : "送出回報"}
            </button>
          </form>
        </Panel>

        <Panel className="sticky">
          <h2>處理流程</h2>
          <ul className="timeline" style={{ marginTop: 12 }}>
            <li className="active">
              <div className="timeline-head">提出回報</div>
              <div className="timeline-body small">系統建立案件編號並記錄提出時間。</div>
            </li>
            <li>
              <div className="timeline-head">管理員受理</div>
              <div className="timeline-body small">確認問題後受理，並依難易度與認養狀態指派處理人員與期限。</div>
            </li>
            <li>
              <div className="timeline-head">人員處理並回報</div>
              <div className="timeline-body small">認養人或維護人員完成工作後上傳處理內容與照片。</div>
            </li>
            <li>
              <div className="timeline-head">管理員檢查結案</div>
              <div className="timeline-body small">資料不足時會要求補件，確認完成後更新案件狀態。</div>
            </li>
          </ul>
        </Panel>
      </div>
    </>
  );
}
