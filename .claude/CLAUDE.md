# Working in this repo

## Git
- Never open a pull request automatically. The maintainer opens every PR by hand.
- Never push unless asked to.
- Never add `Co-Authored-By` lines or any other tool attribution to commits or PRs.
- One change per commit. Subject only: lowercase, imperative, under 50 characters.

## Code
- Keep the layers in `ARCHITECTURE.md`. Services depend on the ABCs, never on MongoDB, Milvus or Ollama.
- Concrete classes are chosen only in `app/main.py`.
- Money is always `Decimal`, never `float`.
- Never add real statements or personal data. Extend `tests/fixtures/make_statement.py` instead.

## Before committing
- `ruff format .` and `ruff check .`
- `pytest`
