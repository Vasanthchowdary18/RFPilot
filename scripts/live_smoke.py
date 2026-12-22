"""Opt-in local test. Creates synthetic accounts and PDFs and uses live model quota."""

import secrets
import time

import httpx
import pymupdf as pdf

BASE = "http://127.0.0.1:8000/api/v1/"


def request(client, method, path, expected=200, **kw):
    response = client.request(method, path, **kw)
    print(method, path.split("?")[0], response.status_code, flush=True)
    assert response.status_code in (
        [expected] if isinstance(expected, int) else expected
    ), path
    return response


def account(client):
    user = {
        "email": f"qa{secrets.token_hex(7)}@example.com",
        "password": "A1!" + secrets.token_hex(16),
    }
    signup = dict(**user, full_name="Test Analyst", company_name="Synthetic Labs")
    request(client, "POST", "auth/signup", 201, json=signup)
    request(client, "POST", "auth/signup", 409, json=signup)
    request(
        client, "POST", "auth/login", 401, json=dict(user, password="WrongPassword123!")
    )
    tokens = request(client, "POST", "auth/login", json=user).json()
    body = {"refresh_token": tokens["refresh_token"]}
    fresh = request(client, "POST", "auth/refresh", json=body).json()
    request(client, "POST", "auth/refresh", 401, json=body)
    client.headers["Authorization"] = "Bearer " + fresh["access_token"]


def fixture(n):
    with pdf.open() as doc:
        for i in range(n):
            fact = [
                "Bidders must have ten years of experience and ISO 27001 certification.",
                "Deliver 346 monitors with a five year warranty.",
                "Submission deadline is 18 June 2027 at noon.",
                "Liquidated damages are 2 percent per week capped at 8 percent.",
                "Provide a signed price schedule and a compliance statement.",
            ][i % 5]
            doc.new_page().insert_textbox(
                (50, 50, 520, 740),
                f"{i + 1}. Procurement section {i + 1}\n{fact}\nAll items are mandatory for this synthetic procurement. Provide written proof of compliance with the requirements.",
            )
        return doc.tobytes()


def upload(c, data, name="fixture.pdf", mime="application/pdf", code=202):
    return request(
        c, "POST", "documents", code, files={"file": (name, data, mime)}
    ).json()


def wait(c, path):
    for _ in range(180):
        r = c.get(path)
        r.raise_for_status()
        row = r.json()
        if row["status"] not in ("queued", "running", "processing", "pending"):
            print(path, row["status"], (row.get("error") or "")[:100], flush=True)
            return row
        time.sleep(2)
    raise TimeoutError(path)


def main(a, b):
    request(a, "GET", "reports", [401, 403])
    account(a)
    account(b)
    profile = "me/company-profile"
    data = {
        "headcount": 100,
        "certifications": ["ISO 27001"],
        "past_projects": ["Five years total experience supplying monitors"],
    }
    for size in (100, 120):
        data["headcount"] = size
        request(a, "PUT", profile, json=data)
        assert request(a, "GET", profile).json()["headcount"] == size
    assert request(b, "GET", profile).json()["headcount"] is None
    upload(a, b"", code=400)
    upload(a, b"not pdf", "test.txt", "text/plain", 400)
    small = fixture(5)
    jobs = [upload(a, x) for x in (small, fixture(20), fixture(60))]
    doc = jobs[0]["doc_id"]
    for j in jobs:
        assert wait(a, "jobs/" + j["job_id"])["status"] == "done"
    request(a, "GET", f"documents/{doc}/status")
    request(b, "GET", f"documents/{doc}/status", [403, 404])
    request(b, "GET", "jobs/" + jobs[0]["job_id"], [403, 404])
    lib = "workspace/library"
    item = request(
        a,
        "POST",
        lib + "?category=Proposal",
        files={"file": ("bid.pdf", small, "application/pdf")},
    ).json()["id"]
    assert request(a, "GET", lib + "?q=monitors").json()
    assert not request(b, "GET", lib).json()
    request(b, "DELETE", lib + "/" + item, [403, 404])
    request(a, "DELETE", lib + "/" + item)
    assert not request(a, "GET", lib).json()
    question = {"doc_id": doc, "question": "How many monitors are required?"}
    request(b, "POST", "ask", [403, 404], json=question)
    for j in jobs:
        question["doc_id"] = j["doc_id"]
        result = request(a, "POST", "ask", json=question).json()
        assert any("346" in x["text"] for x in result["chunks"])
    assert request(a, "POST", "ask", json=question).json() == result
    rid = request(a, "POST", "reports", 202, json={"doc_id": doc}).json()["report_id"]
    path = "reports/" + rid
    with a.stream("GET", path + "/stream") as stream:
        stream.raise_for_status()
        assert "text/event-stream" in stream.headers["content-type"]
        events = [line for line in stream.iter_lines() if line.startswith("event:")]
        assert events[0] == "event: status" and events[-1] == "event: done"
    for method, suffix in [
        ("GET", ""),
        ("GET", "/pdf"),
        ("GET", "/evidence"),
        ("POST", "/approve"),
    ]:
        request(b, method, path + suffix, [403, 404, 409])
    assert not request(b, "GET", "reports").json()
    report = wait(a, path)
    if report["status"] == "failed":
        time.sleep(60)
        request(a, "POST", path + "/retry", 202)
        report = wait(a, path)
    assert report["status"] == "pending_review"
    print(report["report_md"][:1100])
    assert "346" in report["report_md"]
    assert request(a, "GET", path + "/pdf").content == small
    e = request(a, "GET", path + "/evidence").json()
    assert any("346" in x["text"] for x in e["sources"])
    body = {
        "revision": e["revision"],
        "checks": [
            {
                "page": 1,
                "requirement": "Ten years experience",
                "mandatory": True,
                "result": "Gap",
                "note": "Only five years documented",
            }
        ],
    }
    updated = request(a, "PUT", path + "/evidence", json=body).json()
    request(a, "PUT", path + "/evidence", 409, json=body)
    body.update(updated)
    assert request(a, "GET", path + "/evidence").json()["checks"] == body["checks"]
    assert request(a, "GET", "workspace/usage").json()["events"]
    assert request(a, "POST", path + "/approve").json()["status"] == "approved"
    request(a, "POST", path + "/approve", 409)
    request(a, "PUT", path + "/evidence", 409, json=body)
    for action, payload in [
        ("chat", {"question": "How many monitors are required?"}),
        ("score", {"files": []}),
    ]:
        r = a.post(f"workspace/{rid}/{action}", json=payload)
        print(action, r.status_code, r.text[:250])
        if r.is_success:
            if action == "chat":
                assert "346" in r.json()["answer"] and r.json()["sources"]
            else:
                assert r.json()["decision"].startswith("No bid")
        else:
            r.raise_for_status()


if __name__ == "__main__":
    with (
        httpx.Client(base_url=BASE, timeout=240) as a,
        httpx.Client(base_url=BASE, timeout=240) as b,
    ):
        main(a, b)
