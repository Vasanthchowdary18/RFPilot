import { useEffect, useState } from "react";
import {Library,Usage} from "./Intelligence";
import Compare from "./Compare";
import {Frame,views} from "./Frame";
import { Link,useSearchParams } from "react-router-dom";
import { request } from "./api";

import Portfolio, {Bid,labels} from "./Portfolio";

export default function Dashboard() {
  const [params]=useSearchParams();
  const view=views[Number(params.get("view"))]||views[0];
  const [rows, setRows] = useState<Bid[]>([]);
  const [query, search] = useState("");
  const [filter, select] = useState("");
  const [message, setMessage] = useState("Loading bids…");
  useEffect(() => {
    const controller = new AbortController();
    async function refresh() {
      try {
        setRows(
          await request<Bid[]>("/api/v1/reports", {
            signal: controller.signal,
          }),
        );
        setMessage("");
      } catch (e) {
        if (!controller.signal.aborted) setMessage((e as Error).message);
      }
    }
    refresh();
    const timer = setInterval(refresh, 15000);
    return () => {
      controller.abort();
      clearInterval(timer);
    };
  }, []);
  useEffect(() => { search(""); select(""); }, [view]);
  const shown = rows.filter(
    (b) =>
      (!filter || filter === b.status) &&
      b.name.toLowerCase().includes(query.toLowerCase()),
  );
  return (
    <Frame title={view}>
      <p className="eyebrow">BID INTELLIGENCE</p>
      <h1>{view}</h1>
      {view==="Knowledge base"?<Library/>:view==="AI activity"?<Usage/>:<>
      {view==="Overview"&&!message&&<Portfolio rows={rows} filter={filter} select={select}/>}
      <Compare bids={rows} />
      <section className="tenders"><div className="listhead"><h2>{view==="Overview"?"Recent bids":"Tender register"}</h2>{filter&&<button onClick={()=>select("")}>{labels[filter]} / Clear filter</button>}
        <input
          placeholder="Search by PDF name"
          aria-label="Search bids"
          value={query}
          onChange={(e) => search(e.target.value)}
        />
        <select value={filter} aria-label="Status" onChange={e=>select(e.target.value)}><option value="">All statuses</option>{Object.entries(labels).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></div>
        <p role="status">
          {message ||
            (rows.length === 100 && shown.length>0
              ? "Showing the latest 100 bids"
              : !shown.length
                ? rows.length
                  ? "No matching bids"
                  : "Upload a tender to start your first analysis."
                : "")}
        </p>
        {shown.map((b) => (
          <Link className="bid" key={b.report_id} to={"/report/" + b.report_id}>
            <i className="pdfTag">PDF</i><strong>{b.name}</strong>
            <small>{new Date(b.created_at).toLocaleString()}</small>
            <span className={b.status}>{labels[b.status] || b.status}</span> →
          </Link>
        ))}
      </section>
    </>}</Frame>
  );
}
