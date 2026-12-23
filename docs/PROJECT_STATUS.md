# RFPilot release status

The production rollout passed browser testing for registration, login, PDF indexing, AI report generation and approval. The approved report persisted after refresh. Two-account API tests verified that one account could not access the other account's document or report. The release CI run passed 92 backend tests and the retrieval benchmark. [Live application](https://rfpilot-livid.vercel.app) ? [Project walkthrough](../README.md#watch-rfpilot-in-15-seconds)

## Historical development notes from 17 December 2026

The following notes describe the local build before the production rollout.

## Verified locally

- The React production build passes after a clean npm install from the new lockfile.
- The backend suite covers 72 tests, including authenticated streaming, company profiles, report recovery and approval. The recovery test simulates provider responses.
- A synthetic five-page tender went through the API, Redis worker, PDF parser, embeddings, MongoDB search, reranking and passage retrieval. All five expected phrases appeared within the first five results. Four ranked first and one ranked second (MRR 0.90).
- The [35-second walkthrough](retrieval-demo.mp4) summarizes that benchmark. It is an illustrated result summary, not a recording of a live report.
- The original local MongoDB instance returned SearchNotEnabled. A separate fresh Atlas Local instance on port 27019 passed. No original database volume was removed.

## Implemented

The frontend now supports signed-in report streaming, profile editing, ranked passage search, retry and approval. The API runs its ARQ worker alongside FastAPI. A preparation step loads bidder details for the eligibility analyst. Four specialists, a critic and a writer produce the draft. The critic gets bounded source excerpts. Reports show a warning if the critic still has concerns after two rounds. MongoDB stores the next stage after each successful step. Approval remains a separate persisted user action.

## Release work

1. Confirm search is available in the target database and both indexes are queryable.
2. Verify the configured LLM on representative, authorized RFPs and compare citations with their source pages. The small synthetic benchmark cannot establish factual accuracy.
3. Exercise browser sign-in, retry and approval against a deployed API. Verify model memory use, hosting limits, streaming and cold starts.
4. Review production telemetry and provider budgets. Structured stage logging is available. External tracing and a global token budget remain open.
