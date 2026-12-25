# Velar

Velar turns a Google Pay statement into categorised, searchable transactions, and answers questions
about them using only your own data.

- **Exact ingestion:** a statement is accepted only if its payments add up to the printed totals, to the paisa.
- **Categories and alerts:** keyword rules sort each payment, and unusual or repeated ones are flagged.
- **Grounded answers:** if nothing relevant is found, Velar says so and never calls the language model.
- **Checked answers:** if the model is down or mentions an amount that is not in your data, you get exact
  figures instead.

Built with FastAPI, MongoDB, Milvus and Ollama. See [ARCHITECTURE.md](ARCHITECTURE.md) for the design
and [docs/PROJECT.md](docs/PROJECT.md) for the full project notes.

## Run it

You need Docker and [Ollama](https://ollama.com).

```bash
ollama pull nomic-embed-text
ollama pull llama3.2:3b

cp .env.example .env      # then fill in JWT_SECRET and API_KEYS
docker compose up --build
```

The API is at `http://localhost:8000`, with interactive docs at `/docs`. On Linux, start Ollama with
`OLLAMA_HOST=0.0.0.0` so the container can reach it.

## Use it

```bash
curl localhost:8000/health

# Exchange your API key for a 30-minute token
TOKEN=$(curl -s -X POST localhost:8000/v1/auth/token -H "X-API-Key: $API_KEY" \
  | python -c "import sys, json; print(json.load(sys.stdin)['access_token'])")

# Upload the sample statement
curl -X POST localhost:8000/v1/statements/upload \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@tests/fixtures/gpay_statement.pdf"

# Ask about it
curl -X POST localhost:8000/v1/explain \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"question": "Why was the Flipkart payment flagged?"}'
```

`API_KEY` is the part before the colon in your `API_KEYS` entry.

## Test it

The tests need no Docker, database or model.

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest
```
