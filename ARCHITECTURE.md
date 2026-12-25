# Architecture

Each layer depends only on the ones below it. Services see abstract classes, and `app/main.py` is the
only place that picks the real implementations.

| Layer | Folder | Responsibility |
|---|---|---|
| API | `api/` | HTTP, authentication, request limits |
| Services | `services/`, `rag/explain_service.py` | The two workflows: ingest and explain |
| Strategies and adapters | `parsing/`, `analysis/`, `rag/`, `repositories/` | Interfaces and their implementations |
| Domain | `domain/`, `core/` | Models, enums, exceptions, settings |

## Classes

```mermaid
classDiagram
    class IngestionService {
        +ingest(owner_id, pdf) IngestionResult
    }
    class ExplainService {
        +explain(owner_id, question) ExplainResponse
    }
    class StatementParser {
        <<abstract>>
        +parse(pdf) ParsedStatement
    }
    class CategorizerStrategy {
        <<abstract>>
        +categorize(transaction) Category
    }
    class AnomalyDetectorStrategy {
        <<abstract>>
        +detect(transactions) list~Anomaly~
    }
    class EmbeddingProvider {
        <<abstract>>
        +embed_documents(texts)
        +embed_query(text)
    }
    class VectorStore {
        <<abstract>>
        +upsert(owner_id, references, vectors)
        +search(owner_id, vector, top_k, min_score) list~SearchHit~
    }
    class LLMProvider {
        <<abstract>>
        +generate(system, prompt) str
    }
    class StatementRepository {
        <<abstract>>
    }
    class TransactionRepository {
        <<abstract>>
    }

    IngestionService --> StatementParser
    IngestionService --> Reconciler
    IngestionService --> CategorizerStrategy
    IngestionService --> AnomalyDetectorStrategy
    IngestionService --> EmbeddingProvider
    IngestionService --> VectorStore
    IngestionService --> StatementRepository
    IngestionService --> TransactionRepository

    ExplainService --> PromptGuard
    ExplainService --> EmbeddingProvider
    ExplainService --> VectorStore
    ExplainService --> TransactionRepository
    ExplainService --> LLMProvider
    ExplainService --> DeterministicExplainer

    StatementParser <|.. GPayPdfParser
    CategorizerStrategy <|.. RuleBasedCategorizer
    AnomalyDetectorStrategy <|.. CompositeAnomalyDetector
    AnomalyDetectorStrategy <|.. HighValueSpikeRule
    AnomalyDetectorStrategy <|.. DuplicateTransactionRule
    CompositeAnomalyDetector o-- AnomalyDetectorStrategy
    EmbeddingProvider <|.. OllamaEmbeddingProvider
    VectorStore <|.. MilvusVectorStore
    LLMProvider <|.. OllamaLLMProvider
    StatementRepository <|.. MongoStatementRepository
    TransactionRepository <|.. MongoTransactionRepository
```

## Ingestion

```mermaid
sequenceDiagram
    actor User
    participant API
    participant Service as IngestionService
    participant Parser as GPayPdfParser
    participant Ollama
    participant Mongo as MongoDB
    participant Milvus

    User->>API: POST /v1/statements/upload
    API->>Service: ingest(owner, pdf)
    Service->>Mongo: already uploaded?
    alt same file as before
        Service-->>User: 409
    end
    Service->>Parser: parse (in a worker thread)
    Service->>Service: reconcile with the printed totals
    alt totals differ
        Service-->>User: 422, nothing saved
    end
    Service->>Service: categorise, detect anomalies
    Service->>Ollama: embed transactions
    Service->>Mongo: upsert transactions, anomalies
    Service->>Milvus: upsert vectors
    Service->>Mongo: save statement (marks the upload complete)
    Service-->>User: 201 with transactions and anomalies
```

## Grounded answers

```mermaid
sequenceDiagram
    actor User
    participant Service as ExplainService
    participant Guard as PromptGuard
    participant Milvus
    participant Mongo as MongoDB
    participant LLM as Ollama LLM
    participant Fallback as DeterministicExplainer

    User->>Service: POST /v1/explain
    Service->>Guard: check(question)
    alt injection attempt
        Guard-->>User: 400
    end
    Service->>Milvus: search(owner, question vector, top_k, min_score)
    alt nothing scores high enough
        Service-->>User: INSUFFICIENT_CONTEXT, model never called
    end
    Service->>Mongo: load the matching transactions
    Service->>LLM: prompt with only those transactions and their totals
    alt model answers in time
        LLM-->>User: ANSWERED with citations
    else error, timeout or an invented number
        Service->>Fallback: explain(transactions, anomalies)
        Fallback-->>User: FALLBACK with exact figures
    end
```

## Bottlenecks and limits

| Where | Why it is slow or limited | What would fix it |
|---|---|---|
| PDF parsing | CPU-bound. A thread keeps the API responsive, but Python runs one parse at a time | A worker process with a job queue |
| Embedding during upload | The user waits while every transaction is embedded | Return at once and embed in the background |
| Two databases, no shared transaction | A crash can leave a half-saved upload. It is safe to retry, but nothing retries it for you | An outbox table with a background worker |
| Strong consistency in Milvus | New rows are searchable at once, but each search waits for the latest writes | Session consistency, once uploads and searches share a session |
| Top-k retrieval | Answers cover only the `top_k` best matches, so "total spent this year" can miss payments | Answer totals with a MongoDB aggregation, not a search |
| `min_score` | 0.57 was chosen from 16 sample questions. With `nomic-embed-text`, related ones peaked at 0.60 or more and unrelated ones at 0.55 or less, so the margin is thin | Tune it on a larger labelled set |
| Changing the embedding model | Stored vectors no longer match new questions, and the same statement cannot be uploaded twice | A command that rebuilds the vectors from MongoDB |
| Checking the answer | Every number must exist in the prompt, but a real amount can still be described wrongly | A larger model, or a structured answer checked field by field |
| `PromptGuard` | A pattern list only catches known phrasing | A trained classifier in front of it |
| One statement layout | Only Google Pay's English layout is supported. Any other is rejected, not guessed | Another `StatementParser` |
