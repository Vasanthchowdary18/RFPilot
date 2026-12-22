import { useEffect, useState } from "react";
import { request } from "./api";
import { inDemo } from "./demoSession";

type Profile = {
  turnover_usd: number | null;
  headcount: number | null;
  certifications: string[];
  tech_skills: string[];
  past_projects: string[];
};
type Passage = { chunk_id: string; text: string; page_start: number; page_end: number };
const path = "/api/v1/me/company-profile";
const lists = ["certifications", "tech_skills", "past_projects"] as const;
const input = { display: "block", width: "100%", margin: "6px 0 14px", padding: 8, boxSizing: "border-box" } as const;

export default function DocumentTools({ docId }: { docId: string }) {
  const [profile, setProfile] = useState<Profile>();
  const [note, setNote] = useState("");
  const [results, setResults] = useState<Passage[]>([]);
  const [message, setMessage] = useState("");
  useEffect(() => {
    request<Profile>(path).then(setProfile).catch(e => setNote(e.message));
  }, []);
  return <section style={{ background: "white", padding: 24, marginTop: 18, borderRadius: 12 }}>
    <details>
      <summary>Company profile for eligibility analysis</summary>
      <p>{inDemo()?"Edit the sample profile for this session. Verify qualifications against the source before marking a check as met.":"Saved details are included in the AI analysis. Leave unknown values blank."}</p>
      {profile && <form onSubmit={async e => {
        e.preventDefault();
        const data = new FormData(e.currentTarget);
        const body = Object.fromEntries(lists.map(key => [key, String(data.get(key)).split("\n").map(v => v.trim()).filter(Boolean)]));
        for (const key of ["turnover_usd", "headcount"]) {
          Object.assign(body, { [key]: data.get(key) ? Number(data.get(key)) : null });
        }
        setNote("Saving...");
        try {
          await request(path, { method: "PUT", body: JSON.stringify(body) });
          setNote("Profile saved");
        } catch (err) { setNote((err as Error).message); }
      }}>
        <label>Annual turnover (USD)<input style={input} name="turnover_usd" type="number" min="0" step="any" defaultValue={profile.turnover_usd ?? ""}/></label>
        <label>Employees<input style={input} name="headcount" type="number" min="1" defaultValue={profile.headcount ?? ""}/></label>
        {lists.map(key => <label key={key}>{key.replace("_", " ")} (one per line)
          <textarea name={key} style={input} defaultValue={profile[key].join("\n")}/>
        </label>)}
        <button>Save profile</button>
      </form>}
      <p role="status">{note}</p>
    </details>
    <h3>Search this RFP</h3>
    <form onSubmit={async e => {
      e.preventDefault();
      const question = new FormData(e.currentTarget).get("question");
      setMessage("Searching...");
      setResults([]);
      try {
        const { chunks } = await request<{ chunks: Passage[] }>("/api/v1/ask", {
          method: "POST", body: JSON.stringify({ doc_id: docId, question })
        });
        setResults(chunks);
        setMessage(chunks.length ? "" : "No matching passages");
      } catch (err) { setMessage((err as Error).message); }
    }}>
      <input style={input} name="question" aria-label="Search question" required minLength={5} maxLength={500} placeholder="What is the submission deadline?"/>
      <button>Find passages</button>
    </form>
    <p role="status">{message}</p>
    {results.map(p => <article key={p.chunk_id}><strong>Pages {p.page_start} to {p.page_end}</strong><p>{p.text}</p></article>)}
  </section>;
}
