# Velar

## 1. Quick Overview

* **What it is:** a backend that turns Google Pay statements into categorised, searchable transactions and answers questions about them.
* **Type:** REST API
* **Stack:** Python, FastAPI, MongoDB, Milvus, Ollama
* **Status:** runs locally with Docker Compose. Not deployed.

## 2. Problem / Motivation

* A payment statement is a long PDF. It lists every payment but explains none of them.
* Copying it by hand is slow, and a parser that silently skips a line gives wrong totals without anyone noticing.
* A language model can describe spending, but it can also invent payments that never happened.

## 3. Solution

* Read the PDF and **prove** the result by matching it against the statement's own printed totals.
* Categorise each payment and flag unusual ones with rules that can be read and tested.
* Let the model explain only payments that were actually found, and refuse when there are none.

## 4. Technical Stack

| Area | Choice | Why |
|---|---|---|
| API | FastAPI, Pydantic v2 | Async, with validation built in |
| Documents | MongoDB | Transactions are read back whole, by ID |
| Vectors | Milvus | Similarity search with a filter on the owner |
| Models | Ollama | Runs locally, so payment data stays on the machine |
| PDF | pdfplumber | Gives control over word spacing |
| Tests | pytest | Fakes replace every external system |

## 5. Architecture

See [ARCHITECTURE.md](../ARCHITECTURE.md) for the class and sequence diagrams.

`API -> services -> interfaces -> domain`, with real implementations chosen only in `app/main.py`.

## 6. Technical Implementation

### Object-oriented design

* **Encapsulation:** domain models are immutable, and services keep their collaborators private.
* **Abstraction:** eight abstract classes describe what the services need, not how it is done.
* **Inheritance:** each implementation extends one of them, such as `GPayPdfParser(StatementParser)`.
* **Polymorphism:** `CompositeAnomalyDetector` runs any list of rules and is itself a rule.

### Design patterns

* **Strategy:** parser, categoriser, anomaly rules, embedding model, language model
* **Composite:** several anomaly rules behave as one
* **Repository:** services never see a MongoDB query
* **Dependency injection:** everything arrives through the constructor, so tests can pass in fakes

### Authentication

* An API key is exchanged for a JWT that lasts 30 minutes.
* The token names the owner, and every query is limited to that owner.

## 7. Algorithms & Data Structures

| Step | Approach | Cost |
|---|---|---|
| Categorise | One compiled whole-word pattern per category | One pass over the name per category |
| High-value rule | Median per category | O(n log n) |
| Duplicate rule | Sort by time, then a dictionary keyed by merchant and amount | O(n log n) |
| Retrieval | Cosine similarity in Milvus, cut off at `min_score` | Approximate nearest neighbour |

## 8. Engineering Decisions

### Decision 1 — Reject a statement that does not reconcile

* **Options:** save what was parsed with a warning, or save nothing.
* **Choice:** save nothing.
* **Reason:** every later answer depends on these numbers, so a quiet gap is worse than a clear error.
* **Trade-off:** one unreadable line blocks the whole file.

### Decision 2 — Save the statement record last

* **Options:** undo earlier writes on failure, or make every write repeatable.
* **Choice:** every write is an upsert, and the statement record marks the upload as finished.
* **Reason:** MongoDB and Milvus share no transaction, and an undo step can itself fail.
* **Trade-off:** a failed upload leaves partial data until the file is uploaded again.

### Decision 3 — Refuse before calling the model

* **Options:** tell the model to say "I don't know", or never call it.
* **Choice:** if nothing scores above `min_score`, the model is not called.
* **Reason:** an instruction can be ignored. Code that never makes the call cannot be.
* **Trade-off:** a cut-off that is too high refuses fair questions.

### Decision 4 — Keep only vectors in Milvus

* **Options:** copy transaction details into Milvus, or look them up in MongoDB.
* **Choice:** Milvus returns references, and MongoDB supplies the details.
* **Reason:** there is one source of truth, and the owner is checked twice.
* **Trade-off:** one extra query per question.

## 9. Challenges

### Challenge 1 — Questions right after an upload found nothing

* **Problem:** the first search after an upload came back empty, then worked two seconds later.
* **Cause:** by default, Milvus lets a search run on slightly old data.
* **Fix:** the collection uses strong consistency.
* **Lesson:** the in-memory fake could not show this. Only a real server did.

### Challenge 2 — Words joined together in the PDF

* **Problem:** "Paid to Swiggy" can be read as "PaidtoSwiggy", which no pattern matches.
* **Cause:** the statement's words sit closer together than pdfplumber expects.
* **Fix:** a smaller `x_tolerance`, backed by the reconciliation check.

### Challenge 3 — Money that does not add up

* **Problem:** in floating point, 0.10 + 0.10 + 0.10 is not 0.30, so an exact check can fail on correct data.
* **Fix:** amounts are `Decimal` in Python and `Decimal128` in MongoDB.

### Challenge 4 — Instructions hidden in a payee's name

* **Problem:** anyone can choose their own display name, and that name ends up in the prompt.
* **Fix:** stored text goes through the same guard as the question, and hostile lines are blanked out.

### Challenge 5 — The model made up amounts

* **Problem:** a small test model reported the wrong food total and turned a payment ID into an amount in the trillions.
* **Cause:** it had to add numbers up itself, and IDs in the prompt looked like money.
* **Fix:** totals are worked out in code and given to the model, IDs are left out, and any answer with an amount that is not in the prompt is replaced by the exact figures.
* **Still open:** the model can attach a real amount to the wrong thing, such as quoting the overall total for one category.
* **Lesson:** giving a model the right facts does not mean it will repeat them correctly.

## 10. Bottlenecks

The full table is in [ARCHITECTURE.md](../ARCHITECTURE.md#bottlenecks-and-limits). The main ones:

1. **PDF parsing** uses one CPU core at a time. Next step: a worker process and a job queue.
2. **Embedding** happens while the user waits. Next step: do it in the background.
3. **Top-k search** cannot total a whole year. Next step: answer totals with a database query.

## 11. Testing

* Unit tests cover parsing, reconciliation, rules, the prompt guard, both services, the adapters and the API.
* They need no Docker, network or model.
* The sample statement is generated, so no real payment data is in the repo.

## 12. Security

* The app will not start with a short JWT secret or a short API key.
* Uploads are limited to 10 MB and 200 pages.
* Database ports are open to the local machine only, because the databases have no passwords.
* `PromptGuard` catches known phrasing. The model also has no tools, so it can only return text.

## 13. Future Improvements

* Answer totals and date ranges with MongoDB queries
* Learn from category corrections
* Support more statement layouts
* Move parsing and embedding to a background worker
