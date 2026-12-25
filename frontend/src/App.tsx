import { ChangeEvent, useEffect, useState } from "react";

const API =
  (import.meta as ImportMeta & { env: Record<string, string> }).env.VITE_API_BASE_URL ||
  "http://localhost:8000";

type Dict = Record<string, any>;

const statusLabel: Record<string, string> = {
  analyzing: "分析中",
  pending_approval: "待人工审批",
  approved_posting: "审批通过 · 入账中",
  completed: "已入账",
  rejected: "已驳回",
  failed: "分析失败",
  posting_failed: "入账失败",
};
const riskLabel: Record<string, string> = { low: "低风险", medium: "中风险", high: "高风险" };
const actionLabel: Record<string, string> = {
  approve_for_payment: "建议提交人工审批",
  hold_for_review: "暂缓并人工调查",
  return_to_vendor: "退回供应商修改",
};
const nodeLabel: Record<string, string> = {
  extract_invoice: "提取发票字段",
  gather_context: "检索制度并查询 ERP",
  validate: "执行确定性规则校验",
  assess_risk: "评估风险与审批权限",
  open_approval: "创建人工审批任务",
};

async function api<T = Dict>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(API + path, init);
  let payload: any = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }
  if (!response.ok) {
    throw new Error(payload?.detail || "请求失败，HTTP " + response.status);
  }
  return payload as T;
}

function money(value: number | null | undefined, currency = "USD") {
  if (value === null || value === undefined) return "—";
  try {
    return new Intl.NumberFormat("en-US", {
      style: "currency",
      currency: currency || "USD",
    }).format(value);
  } catch {
    return (currency || "USD") + " " + Number(value).toFixed(2);
  }
}

function shortId(id: string) {
  return id.slice(0, 8).toUpperCase();
}

function timeText(value: string) {
  if (!value) return "";
  return new Date(value).toLocaleString("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function App() {
  const [dashboard, setDashboard] = useState<Dict | null>(null);
  const [samples, setSamples] = useState<Dict[]>([]);
  const [detail, setDetail] = useState<Dict | null>(null);
  const [health, setHealth] = useState<Dict | null>(null);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [reviewer, setReviewer] = useState("Finance Reviewer");
  const [comment, setComment] = useState("");
  const [toast, setToast] = useState("");

  const loadDetail = async (id: string) => {
    try {
      setDetail(await api("/api/workflows/" + id));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  const refresh = async (selectId?: string, preserveDetail = true) => {
    try {
      const [dash, samplePayload, healthPayload] = await Promise.all([
        api("/api/dashboard"),
        api("/api/samples"),
        api("/api/health"),
      ]);
      setDashboard(dash);
      setSamples(samplePayload.samples);
      setHealth(healthPayload);
      const chosen =
        selectId ||
        (preserveDetail ? detail?.workflow?.id : undefined) ||
        dash.recent_workflows?.[0]?.id;
      if (chosen) await loadDetail(chosen);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  useEffect(() => {
    void refresh();
  }, []);

  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(""), 4500);
    return () => window.clearTimeout(timer);
  }, [toast]);

  const runSample = async (sampleId: string) => {
    setBusy("sample:" + sampleId);
    setError("");
    setToast("");
    try {
      const result = await api("/api/workflows/demo/" + sampleId, { method: "POST" });
      setDetail(result);
      await refresh(result.workflow.id);
      const sample = samples.find((item) => item.id === sampleId);
      setToast("已完成核对：" + (sample?.title || sampleId));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy("");
    }
  };

  const upload = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    setBusy("upload");
    setError("");
    setToast("");
    const body = new FormData();
    body.append("file", file);
    try {
      const result = await api("/api/workflows/process", { method: "POST", body });
      setDetail(result);
      await refresh(result.workflow.id);
      setToast("已分析文件 " + file.name);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy("");
    }
  };

  const decide = async (decision: "approve" | "reject") => {
    if (!detail?.workflow?.id) return;
    if (!reviewer.trim()) {
      setError("请填写审批人姓名");
      return;
    }
    setBusy("decision:" + decision);
    setError("");
    try {
      const result = await api("/api/workflows/" + detail.workflow.id + "/decision", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ decision, reviewer: reviewer.trim(), comment: comment.trim() }),
      });
      setDetail(result);
      setComment("");
      await refresh(result.workflow.id);
      setToast(decision === "approve" ? "审批已记录，模拟 ERP 入账完成" : "已驳回并保留审批记录");
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy("");
    }
  };

  const workflow = detail?.workflow as Dict | undefined;
  const assessment = workflow?.assessment as Dict | undefined;
  const fields = workflow?.extracted_fields as Dict | undefined;
  const checks = (workflow?.checks || []) as Dict[];
  const evidence = (workflow?.policy_evidence || []) as Dict[];
  const trace = (workflow?.trace || []) as Dict[];
  const audit = (detail?.audit_events || []) as Dict[];
  const recent = (dashboard?.recent_workflows || []) as Dict[];
  const usage = (workflow?.usage || {}) as Dict;
  const counts = (dashboard?.counts || {}) as Record<string, number>;
  const pending = (counts.pending_approval || 0) + (counts.approved_posting || 0);
  const risk = workflow?.risk_level || "";
  const working = Boolean(busy);

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <div className="brand-mark">DF</div>
          <div>
            <div className="brand-name">DocFlow Agent</div>
            <div className="brand-sub">财务文档核对与审批工作台</div>
          </div>
        </div>
        <div className="system-status">
          <span className={"dot " + (health?.status === "ok" ? "online" : "offline")} />
          <span>{health?.status === "ok" ? "服务正常" : "服务检查中"}</span>
          <span className="sep" />
          <span>{health?.chat_model || "deepseek-flash"}</span>
          <span className="mcp-pill">{(health?.mcp_tools?.length || 0) + " 个 MCP 工具"}</span>
        </div>
      </header>

      <main className="workspace">
        <section className="hero">
          <div>
            <div className="eyebrow">HUMAN-IN-THE-LOOP ACCOUNTS PAYABLE</div>
            <h1>
              把发票核对做完，
              <br />
              <span>把最终决定交给财务人员。</span>
            </h1>
            <p>
              Agent 读取单据、检索制度、查询采购订单并完成一致性校验；只有明确记录人工审批后，系统才会写入模拟 ERP。
            </p>
          </div>
          <div className="hero-meter">
            <div className="meter-ring">
              <strong>{dashboard?.policy_sections ?? "—"}</strong>
              <span>条制度切片</span>
            </div>
            <div className="meter-copy">
              <div><b>{dashboard?.purchase_orders ?? "—"}</b> 张模拟采购订单</div>
              <div><b>{dashboard?.notifications ?? 0}</b> 条模拟通知</div>
              <div><b>{health?.embedding_model || "bge-small"}</b> 本地向量模型</div>
            </div>
          </div>
        </section>

        {error && (
          <div className="alert error">
            <b>操作未完成</b><span>{error}</span><button onClick={() => setError("")}>关闭</button>
          </div>
        )}
        {toast && <div className="alert success"><b>完成</b><span>{toast}</span></div>}

        <section className="stats-grid">
          <div className="stat-card"><span>全部流程</span><strong>{dashboard?.total_workflows ?? 0}</strong><small>已上传并分析的发票</small></div>
          <div className="stat-card amber"><span>等待人工</span><strong>{pending}</strong><small>Agent 不会自动批准</small></div>
          <div className="stat-card green"><span>已完成入账</span><strong>{counts.completed || 0}</strong><small>通过审批门的模拟记录</small></div>
          <div className="stat-card rose"><span>已驳回</span><strong>{counts.rejected || 0}</strong><small>保留审批意见与审计轨迹</small></div>
        </section>

        <section className="launch-panel">
          <div className="section-heading">
            <div><span className="step-index">01</span><h2>选择演示发票或上传自己的文件</h2></div>
            <label className={"upload-button " + (working ? "disabled" : "")}>
              {busy === "upload" ? "正在分析…" : "上传 PDF / TXT / MD"}
              <input type="file" accept=".pdf,.txt,.md" onChange={upload} disabled={working} />
            </label>
          </div>
          <div className="sample-grid">
            {samples.map((sample, index) => (
              <button key={sample.id} className="sample-card" onClick={() => runSample(sample.id)} disabled={working}>
                <span className={"sample-number tone-" + index}>0{index + 1}</span>
                <span className="sample-body"><b>{sample.title}</b><small>{sample.expected}</small></span>
                <span className="sample-arrow">{busy === "sample:" + sample.id ? "…" : "→"}</span>
              </button>
            ))}
          </div>
          {working && (
            <div className="working-strip">
              <span className="spinner" /> Agent 正在读取单据、检索制度、核对 ERP 并生成审批材料，通常需要 10–30 秒…
            </div>
          )}
        </section>

        <div className="content-grid">
          <aside className="recent-panel">
            <div className="section-heading compact">
              <div><span className="step-index">02</span><h2>最近流程</h2></div>
              <button className="ghost" onClick={() => refresh(undefined, true)}>刷新</button>
            </div>
            <div className="recent-list">
              {recent.length === 0 && <div className="empty">还没有流程。选择上方任意一张演示发票开始。</div>}
              {recent.map((item) => (
                <button
                  key={item.id}
                  className={"recent-item " + (workflow?.id === item.id ? "selected" : "")}
                  onClick={() => loadDetail(item.id)}
                >
                  <span className={"risk-bar risk-" + (item.risk_level || "pending")} />
                  <span className="recent-main">
                    <b>{item.original_filename}</b>
                    <small>#{shortId(item.id)} · {timeText(item.created_at)}</small>
                  </span>
                  <span className={"status-chip status-" + item.status}>{statusLabel[item.status] || item.status}</span>
                </button>
              ))}
            </div>
          </aside>

          <section className="detail-panel">
            {!workflow && <div className="empty large">选择一条流程查看提取结果、规则校验、制度依据与审批记录。</div>}
            {workflow && (
              <>
                <div className="detail-top">
                  <div>
                    <div className="eyebrow">WORKFLOW #{shortId(workflow.id)}</div>
                    <h2>{fields?.supplier_name || workflow.original_filename}</h2>
                    <p>{workflow.original_filename} · 创建于 {timeText(workflow.created_at)}</p>
                  </div>
                  <div className="badges">
                    <span className={"status-chip big status-" + workflow.status}>{statusLabel[workflow.status] || workflow.status}</span>
                    {risk && <span className={"risk-chip risk-" + risk}>{riskLabel[risk]}</span>}
                  </div>
                </div>

                {workflow.status === "failed" && <div className="alert error"><b>分析失败</b><span>{workflow.error}</span></div>}

                {assessment && (
                  <div className={"assessment-box assessment-" + risk}>
                    <div className="assessment-icon">{risk === "low" ? "✓" : "!"}</div>
                    <div>
                      <small>Agent 建议 · {actionLabel[workflow.recommended_action] || workflow.recommended_action}</small>
                      <p>{assessment.summary}</p>
                      <div className="assignee">
                        建议审批人：<b>{assessment.assigned_to}</b>
                        {assessment.guardrail_applied && <span>已由规则护栏校正</span>}
                      </div>
                    </div>
                  </div>
                )}

                {fields && (
                  <div className="detail-section">
                    <h3>发票提取结果</h3>
                    <div className="field-grid">
                      <div><small>供应商</small><b>{fields.supplier_name || "—"}</b></div>
                      <div><small>发票号码</small><b>{fields.invoice_number || "—"}</b></div>
                      <div><small>发票日期</small><b>{fields.invoice_date || "—"}</b></div>
                      <div><small>采购订单</small><b>{fields.po_number || "未提供"}</b></div>
                      <div><small>供应商税号</small><b>{fields.tax_id || "—"}</b></div>
                      <div><small>币种</small><b>{fields.currency || "—"}</b></div>
                      <div><small>未税金额</small><b>{money(fields.net_amount, fields.currency)}</b></div>
                      <div><small>税额</small><b>{money(fields.tax_amount, fields.currency)}</b></div>
                      <div className="total"><small>含税总额</small><b>{money(fields.total_amount, fields.currency)}</b></div>
                    </div>
                  </div>
                )}

                {checks.length > 0 && (
                  <div className="detail-section">
                    <h3>确定性规则校验 <span>{checks.filter((check) => check.passed).length}/{checks.length} 通过</span></h3>
                    <div className="check-list">
                      {checks.map((check) => (
                        <div key={check.code} className={"check-row " + (check.passed ? "pass" : "fail")}>
                          <span className="check-icon">{check.passed ? "✓" : "×"}</span>
                          <div><b>{check.code.replaceAll("_", " ")}</b><p>{check.message}</p></div>
                          <span>{check.passed ? "通过" : check.severity === "critical" ? "严重异常" : "需关注"}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {workflow.purchase_order && (
                  <div className="detail-section">
                    <h3>ERP 采购订单</h3>
                    <div className="erp-card">
                      <div><small>订单号</small><b>{workflow.purchase_order.po_number}</b></div>
                      <div><small>供应商</small><b>{workflow.purchase_order.supplier_name}</b></div>
                      <div><small>授权金额</small><b>{money(workflow.purchase_order.authorized_amount, workflow.purchase_order.currency)}</b></div>
                      <div><small>成本中心</small><b>{workflow.purchase_order.cost_center}</b></div>
                    </div>
                  </div>
                )}

                {evidence.length > 0 && (
                  <div className="detail-section">
                    <h3>制度依据 <span>pgvector 检索 · top {evidence.length}</span></h3>
                    <div className="evidence-list">
                      {evidence.map((item, index) => (
                        <details key={item.policy_id + "-" + item.section + "-" + index} open={index === 0}>
                          <summary>
                            <span>{item.policy_id}</span><b>{item.section}</b>
                            <em>{Math.round((item.similarity || 0) * 100)}% 相关</em>
                          </summary>
                          <p>{item.content}</p>
                        </details>
                      ))}
                    </div>
                    {assessment?.policy_findings && assessment.policy_findings.length > 0 && (
                      <div className="policy-findings">
                        <b>本次适用的制度要点</b>
                        {assessment.policy_findings.map((item: string, i: number) => <p key={i}>• {item}</p>)}
                      </div>
                    )}
                  </div>
                )}

                {workflow.status === "pending_approval" && (
                  <div className="decision-box">
                    <div className="decision-title">
                      <span>03</span>
                      <div><h3>人工审批</h3><p>Agent 已准备材料，但不能代替审批人。批准后只会写入本地模拟 ERP。</p></div>
                    </div>
                    {assessment?.recommended_action !== "approve_for_payment" && (
                      <div className="review-warning">
                        建议先处理异常：{actionLabel[workflow.recommended_action] || workflow.recommended_action}。仍可选择人工批准并记录理由。
                      </div>
                    )}
                    <div className="decision-form">
                      <label>审批人<input value={reviewer} onChange={(event) => setReviewer(event.target.value)} placeholder="请输入姓名或岗位" /></label>
                      <label>
                        审批意见
                        <textarea
                          value={comment}
                          onChange={(event) => setComment(event.target.value)}
                          placeholder={risk === "low" ? "例如：已核对收货记录，同意入账。" : "请说明异常如何处理，以及为何批准或驳回。"}
                        />
                      </label>
                    </div>
                    <div className="decision-actions">
                      <button className="reject" disabled={working} onClick={() => decide("reject")}>
                        {busy === "decision:reject" ? "处理中…" : "驳回"}
                      </button>
                      <button className="approve" disabled={working} onClick={() => decide("approve")}>
                        {busy === "decision:approve" ? "记录审批并写入 ERP…" : "批准并入账"}
                      </button>
                    </div>
                  </div>
                )}

                {workflow.status === "completed" && workflow.erp_posting && (
                  <div className="completed-box">
                    <div className="completed-mark">✓</div>
                    <div>
                      <h3>审批完成并已写入模拟 ERP</h3>
                      <p>审批人 <b>{workflow.reviewer}</b> · 入账编号 <b>{workflow.erp_posting.id}</b></p>
                      <span>幂等键绑定工作流：重复提交不会产生第二笔记录。</span>
                    </div>
                  </div>
                )}
                {workflow.status === "rejected" && (
                  <div className="rejected-box">
                    <h3>流程已驳回</h3>
                    <p>审批人 <b>{workflow.reviewer}</b> · 意见：{workflow.decision_comment || "未填写"}</p>
                  </div>
                )}
                {workflow.status === "posting_failed" && <div className="alert error"><b>ERP 入账失败</b><span>{workflow.error}</span></div>}

                {(trace.length > 0 || audit.length > 0) && (
                  <div className="detail-section">
                    <h3>执行与审计轨迹</h3>
                    <div className="timeline">
                      {trace.filter((item) => item.type === "graph_node").map((item, index) => (
                        <div className="timeline-item" key={"node-" + index}>
                          <span className="timeline-dot" />
                          <div><b>{nodeLabel[item.node] || item.node}</b><small>{item.latency_ms} ms</small></div>
                        </div>
                      ))}
                      {audit.map((event) => (
                        <div className={"timeline-item audit audit-" + event.event_type} key={"audit-" + event.id}>
                          <span className="timeline-dot" />
                          <div><b>{event.actor}</b><small>{event.event_type} · {timeText(event.created_at)}</small></div>
                        </div>
                      ))}
                    </div>
                    <div className="run-meta">
                      LLM 调用 {usage.llm_calls ?? "—"} 次 · MCP 工具 {usage.tool_calls ?? "—"} 次 · 输入 {usage.input_tokens ?? "—"} tokens · 输出 {usage.output_tokens ?? "—"} tokens
                    </div>
                  </div>
                )}
              </>
            )}
          </section>
        </div>
      </main>
      <footer>
        <span>DocFlow Agent · portfolio demonstration</span>
        <span>本地模拟 ERP、邮箱与审批数据，不连接真实支付系统</span>
      </footer>
    </div>
  );
}

export default App;
