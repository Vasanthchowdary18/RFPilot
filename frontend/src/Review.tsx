import {Intelligence} from "./Intelligence";
import { useEffect, useState } from "react";
import { apiFetch, authHeaders, request } from "./api";

type Row = {
  requirement: string;
  page: number;
  mandatory: boolean;
  result: string;
  note: string;
};
type Source = {
  chunk_id: string;
  page_start: number;
  page_end: number;
  text: string;
};
type Data = { sources: Source[]; checks: Row[]; revision: number };

export function download(name: string, data: string) {
  const url = URL.createObjectURL(
    new Blob([data], { type: "text/plain;charset=utf-8" }),
  );
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export default function Review({
  id,
  locked,
  dirty,
}: {
  id: string;
  locked: boolean;
  dirty: (v: boolean) => void;
}) {
  const path = "/api/v1/reports/" + id;
  const [data, set] = useState<Data>();
  const [msg, message] = useState("");
  const [pdf, url] = useState("");
  const [page, show] = useState(0);
  const [draft, edit] = useState("");
  const [busy, saving] = useState(false);
  useEffect(() => {
    request<Data>(path + "/evidence")
      .then(set)
      .catch((e) => message(e.message));
  }, [path]);
  useEffect(
    () => () => {
      if (pdf) URL.revokeObjectURL(pdf);
    },
    [pdf],
  );
  async function open(p: number) {
    try {
      if (!pdf) {
        const res = await apiFetch(path + "/pdf", {
          headers: authHeaders(),
        });
        if (!res.ok) throw Error("Unable to open PDF");
        url(URL.createObjectURL(await res.blob()));
      }
      show(p);
      requestAnimationFrame(()=>document.querySelector("iframe")?.scrollIntoView({behavior:"smooth"}));
    } catch (e) {
      message((e as Error).message);
    }
  }
  if (!data) return <p>{msg || "Loading evidence…"}</p>;
  const rows = data.checks;
  const change = (checks: Row[]) => {
    set({ ...data, checks });
    dirty(true);
    message("Unsaved changes");
  };
  const add = (requirement = "", page = 1) =>
    change([
      ...rows,
      { requirement, page, mandatory: false, result: "Review", note: "" },
    ]);
  const decision = rows.some((r) => r.mandatory && r.result === "Gap")
    ? "No bid · mandatory gap"
    : !rows.length || rows.some((r) => r.result !== "Met" || !r.note.trim())
      ? "Review needed"
      : "Bid candidate · verify completeness";
  function csv() {
    const quote = (s: string) =>
      '"' + (/^[\s=+@-]/.test(s) ? "'" : "") + s.replace(/"/g, '""') + '"';
    download(
      "compliance.csv",
      "Requirement,Page,Mandatory,Result,Evidence\r\n" +
        rows
          .map((r) =>
            [
              r.requirement,
              String(r.page),
              String(r.mandatory),
              r.result,
              r.note,
            ]
              .map(quote)
              .join(","),
          )
          .join("\r\n"),
    );
  }
  return (
    <section className="review">
      <Intelligence id={id} open={open} revision={data.revision}/>
      <h2>Compliance review</h2>
      <strong>{decision}</strong>
      <p>
        Based only on the checks below. Verify all requirements against the
        original PDF before bidding.
      </p>
      <button onClick={() => open(1)}>Open PDF</button>
      <details>
        <summary>Retrieved passages ({data.sources.length})</summary>
        {data.sources.map((s) => (
          <article key={s.chunk_id}>
            <button onClick={() => open(s.page_start)}>
              Pages {s.page_start}–{s.page_end}
            </button>
            <p>
              {s.text
                .split(/(\b(?:must|shall|required|mandatory)\b)/gi)
                .map((x, i) => (i % 2 ? <mark key={i}>{x}</mark> : x))}
            </p>
            {!locked &&
              s.text
                .split(/(?<=[.!?])\s+|\n/)
                .filter(
                  (x) =>
                    /\b(must|shall|required|mandatory)\b/i.test(x) &&
                    x.length <= 1500,
                )
                .map((x, i) => (
                  <button
                    key={i}
                    disabled={busy || rows.some((r) => r.requirement === x)}
                    onClick={() => add(x, s.page_start)}
                  >
                    + {x}
                  </button>
                ))}
          </article>
        ))}
      </details>
      {page > 0 && (
        <>
          <button onClick={() => show(0)}>Close PDF</button>
          <iframe
            title="Tender PDF"
            key={page}
            src={pdf + "#page=" + page}
            width="100%"
            height="540"
          />
        </>
      )}
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          saving(true);
          try {
            const saved = await request<{ revision: number }>(
              path + "/evidence",
              {
                method: "PUT",
                body: JSON.stringify({ checks: rows, revision: data.revision }),
              },
            );
            set({ ...data, ...saved });
            dirty(false);
            message("Saved");
          } catch (err) {
            message((err as Error).message);
          } finally {
            saving(false);
          }
        }}
      >
        {rows.map((r, i) => {
          const update = (v: Partial<Row>) =>
            change(rows.map((item, j) => (j === i ? { ...item, ...v } : item)));
          return (
            <fieldset key={i} disabled={locked || busy}>
              <textarea
                required
                maxLength={1500}
                aria-label="Requirement"
                placeholder="Requirement"
                value={r.requirement}
                onChange={(e) => update({ requirement: e.target.value })}
              />
              <label>
                Page{" "}
                <input
                  required
                  type="number"
                  min="1"
                  max="100000"
                  value={r.page || ""}
                  onChange={(e) => update({ page: Number(e.target.value) })}
                />
              </label>
              <label>
                <input
                  type="checkbox"
                  checked={r.mandatory}
                  onChange={(e) => update({ mandatory: e.target.checked })}
                />{" "}
                Mandatory
              </label>
              <select
                aria-label="Assessment"
                value={r.result}
                onChange={(e) => update({ result: e.target.value })}
              >
                {["Review", "Met", "Gap"].map((v) => (
                  <option key={v}>{v}</option>
                ))}
              </select>
              <input
                placeholder="Evidence or gap"
                aria-label="Evidence or gap"
                maxLength={500}
                value={r.note}
                onChange={(e) => update({ note: e.target.value })}
              />
              {!locked && (
                <button
                  type="button"
                  onClick={() => change(rows.filter((_, j) => i !== j))}
                >
                  Remove
                </button>
              )}
            </fieldset>
          );
        })}
        {!locked && (
          <>
            <button disabled={busy} type="button" onClick={() => add()}>
              + Requirement
            </button>
            <button disabled={busy}>Save checks</button>
          </>
        )}
        <button type="button" onClick={csv}>
          Export CSV
        </button>
        <span role="status">{msg}</span>
      </form>
      <details>
        <summary>Proposal working draft</summary>
        <p>
          Edits stay in this tab. Download before leaving. Only checks marked
          Met with evidence are included.
        </p>
        {!draft && (
          <button
            onClick={() =>
              edit(
                [
                  "# Draft proposal",
                  "## Executive summary",
                  "[Describe the outcome and approach]",
                  "## Response to requirements",
                  ...rows
                    .filter((r) => r.result === "Met" && r.note.trim())
                    .map(
                      (r) =>
                        "### " +
                        r.requirement +
                        " (p. " +
                        r.page +
                        ")\n" +
                        r.note,
                    ),
                  "## Delivery plan",
                  "[Confirm milestones and staffing]",
                  "## Commercial terms",
                  "[Pending authorized pricing review]",
                ].join("\n\n"),
              )
            }
          >
            Create from reviewed checks
          </button>
        )}
        {draft && (
          <>
            <textarea
              aria-label="Proposal draft"
              rows={14}
              value={draft}
              onChange={(e) => edit(e.target.value)}
            />
            <button onClick={() => download("proposal-draft.md", draft)}>
              Download draft
            </button>
          </>
        )}
      </details>
    </section>
  );
}
