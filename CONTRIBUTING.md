# Contributing to Enterprise RAG Platform

Thanks for taking the time to contribute. This project is a small polyglot RAG system: a FastAPI backend, a Go reverse-proxy gateway, a Rust chunking/BM25 CLI, a TypeScript API client and a static frontend. Contributions of any size are welcome, from typo fixes to new retrieval features.

Please read our [Code of Conduct](CODE_OF_CONDUCT.md) before participating.

## Ways to contribute

- **Pick an issue.** Start with issues labelled [`good first issue`](https://github.com/YashSingh11042004/enterprise-rag-platform/labels/good%20first%20issue). Issues labelled [`help wanted`](https://github.com/YashSingh11042004/enterprise-rag-platform/labels/help%20wanted) are larger and still open to anyone.
- **Report a bug** using the bug report template.
- **Suggest a feature** using the feature request template. For open-ended questions and ideas, use [GitHub Discussions](https://github.com/YashSingh11042004/enterprise-rag-platform/discussions).
- **Improve the docs.** Clear README and API documentation help everyone.

Before starting on a larger change, please open an issue or a discussion so we can agree on the approach. This avoids duplicate work.

## Development setup

The Python backend targets **Python 3.11** (the version used in CI).

```bash
git clone https://github.com/YashSingh11042004/enterprise-rag-platform.git
cd enterprise-rag-platform

# Full backend (includes sentence-transformers, ChromaDB and FastAPI)
cd backend
pip install -r requirements.txt
cp ../.env.example ../.env     # optional: add ANTHROPIC_API_KEY for AI answers
uvicorn main:app --reload
```

The app serves the UI at http://localhost:8000/app and the API docs at http://localhost:8000/docs.

## Running the tests

Tests live in `tests/`.

```bash
pip install pytest==8.2.0

# Chunker unit tests: pure Python, no ML dependencies. This is what CI runs.
pytest -q tests/test_chunker.py

# API tests: need the full backend requirements installed.
# These are not run in CI yet (see the open issues for details).
pytest -q tests/test_api.py
```

Please make sure `tests/test_chunker.py` passes before you open a pull request. If you change behaviour in the backend, add or update a test for it.

### Other components

| Component | Location | Build / check |
|---|---|---|
| Rust chunking and BM25 CLI | `rust/chunk_engine/` | `cargo build` (needs a Rust toolchain) |
| Go reverse-proxy gateway | `go/gateway/` | `go build ./...` (needs Go) |
| TypeScript API client | `typescript/` | `npm install && npm run typecheck` |

## Code style

- Python: follow the existing style in `backend/`. Keep functions small, add type hints to public functions, and prefer explicit errors (`ValueError`) over silently changing behaviour on bad input.
- Keep changes focused. One logical change per pull request.
- Do not commit `.env` files, API keys, uploaded PDFs or generated databases. `.gitignore` covers the usual cases; check `git status` before committing.

## Commit messages

We use short [Conventional Commits](https://www.conventionalcommits.org/) prefixes, as in the existing history:

- `feat:` new behaviour
- `fix:` bug fix
- `docs:` documentation only
- `test:` tests only
- `chore:` tooling and maintenance

## Pull requests

1. Fork the repository (or create a branch if you have write access) and create a topic branch from `main`.
2. Make your change and run the tests listed above.
3. Open a pull request. The pull request template asks you to describe the change, how you tested it and any follow-up work.
4. Link the issue it resolves (for example `Closes #12`).
5. A maintainer will review the change. Please respond to review comments, and expect a few rounds for larger changes.

CI runs `pytest -q tests/test_chunker.py` on pushes to `main` and on every pull request. Your pull request should pass before review.

## Reporting security issues

Please do not open a public issue for security vulnerabilities. Contact the maintainer privately through their GitHub profile at https://github.com/YashSingh11042004 first.
