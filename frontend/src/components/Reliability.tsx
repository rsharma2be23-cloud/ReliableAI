import { useRef, useState } from "react";
import { AuthApiError, fetchMetrics } from "../api/auth";

type Snapshot = Awaited<ReturnType<typeof fetchMetrics>>;

export default function Reliability({ token, logout }: { token: string; logout: (message: string) => void }) {
  const [snapshot, setSnapshot] = useState<Snapshot>();
  const [loading, setLoading] = useState(false);
  const [open, setOpen] = useState(false);
  const button = useRef<HTMLButtonElement>(null);

  async function refresh() {
    setLoading(true);
    try {
      setSnapshot(await fetchMetrics(token));
    } catch (error) {
      if (button.current && error instanceof AuthApiError && error.status === 401) {
        logout("Your demo session expired. Please sign in again.");
      }
      setSnapshot(undefined);
    } finally {
      setLoading(false);
    }
  }

  return <section className="reliability" aria-label="Reliability checks">
    <button ref={button} className="inspect" aria-expanded={open} onClick={() => {
      if (!open) void refresh();
      setOpen(!open);
    }}>{open ? "Hide reliability" : "View reliability"} <span aria-hidden="true">{open ? "−" : "+"}</span></button>
    {open && <div className="inspection">
      <div>
        <h2>API snapshot</h2>
        <p>All demo traffic since this process started. Latency covers the latest 1,024 requests.</p>
        {loading ? <p role="status">Reading metrics…</p> : snapshot ? <dl className="rail-metrics">
          <div><dt>API requests</dt><dd>{snapshot.counts.requests}</dd></div>
          <div><dt>p95 latency</dt><dd>{snapshot.latency_ms.p95.toFixed(1)} ms</dd></div>
          <div><dt>HTTP errors</dt><dd>{(snapshot.http_error_rate * 100).toFixed(1)}%</dd></div>
          <div><dt>Low confidence</dt><dd>{snapshot.counts.classifications ? (snapshot.classifier_fallback_rate * 100).toFixed(1) + "%" : "No predictions"}</dd></div>
          <div><dt>Tool calls</dt><dd>{snapshot.counts.tool_calls ?? 0}</dd></div>
          <div><dt>Provider retries</dt><dd>{snapshot.counts.provider_retries ?? 0}</dd></div>
        </dl> : <p role="alert">Metrics unavailable. Your chat is still open.</p>}
        <button className="inspect" onClick={refresh} disabled={loading}>Refresh metrics</button>
      </div>
      <div>
        <h2>Offline evaluations</h2>
        <p>Recorded on revision 1aeb157 with a deterministic provider. These checks cover tool choices, arguments, stopping and outcomes.</p>
        <p><b>50/50</b> customer support tasks passed</p>
        <p><b>16/16</b> scripted reliability checks passed</p>
        <p>On a separate handwritten set the classifier matched only 8 of 24 labels. A high benchmark score does not guarantee accurate intent recognition.</p>
      </div>
    </div>}
  </section>;
}
