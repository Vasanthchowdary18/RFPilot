import { useState } from "react";
import { getReport } from "./api";
import ReactMarkdown from "react-markdown";

const sections = {
  eligibility_section: "Eligibility",
  technical_section: "Technical scope",
  dates_section: "Dates and documents",
  risk_section: "Risks",
};
type Report = Awaited<ReturnType<typeof getReport>>;
export default function Compare({
  bids,
}: {
  bids: { report_id: string; name: string; status: string }[];
}) {
  const [reports, set] = useState<Report[]>([]);
  const [msg, message] = useState("");
  const available = bids.filter((b) =>
    ["pending_review", "approved"].includes(b.status),
  );
  if (available.length < 2) return null;
  return (
    <details className="review">
      <summary>Compare two bids</summary>
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          const ids = new FormData(e.currentTarget).getAll("bid").map(String);
          if (ids[0] === ids[1])
            return message("Choose two different reports.");
          message("Loading comparison…");
          try {
            set(await Promise.all(ids.map(getReport)));
            message("");
          } catch (err) {
            message((err as Error).message);
          }
        }}
      >
        {[0, 1].map((i) => (
          <select
            key={i}
            name="bid"
            aria-label={"Tender " + (i + 1)}
            defaultValue={available[i].report_id}
            onChange={() => set([])}
          >
            {available.map((b) => (
              <option key={b.report_id} value={b.report_id}>
                {b.name} · {b.report_id.slice(-5)}
              </option>
            ))}
          </select>
        ))}
        <button>Compare</button>
      </form>
      <p role="status">{msg}</p>
      {reports.length === 2 && (
        <div style={{ overflowX: "auto" }}>
          <table style={{ tableLayout: "fixed", minWidth: 650, width: "100%" }}>
            <thead>
              <tr>
                {reports.map((r) => (
                  <th key={r.report_id}>
                    {available.find((b) => b.report_id === r.report_id)?.name}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {Object.entries(sections).map(([key, title]) => (
                <tr key={key}>
                  {reports.map((r) => (
                    <td
                      key={r.report_id}
                      style={{ verticalAlign: "top", padding: 12 }}
                    >
                      <h3>{title}</h3>
                      <ReactMarkdown skipHtml components={{ img: () => null }}>
                        {r[key as keyof typeof sections] ||
                          "No findings recorded"}
                      </ReactMarkdown>
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </details>
  );
}
