# Contributing to Legal RAG

## Development Environment

### Prerequisites

| Tool | Version | Install |
|---|---|---|
| Python | 3.12+ | `brew install python@3.12` |
| Node.js | 20+ | `brew install node@20` |
| Docker Desktop | Latest | [docker.com](https://docker.com) |
| Ollama | Latest | `brew install ollama` |

### First-Time Setup

```bash
# 1. Start infrastructure
make services-up

# 2. Setup Python environment
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
python -m spacy download en_core_web_trf

# 3. Setup environment variables
cp .env.example .env

# 4. Run database migrations
alembic upgrade head

# 5. Create admin user
python ../scripts/create_admin.py

# 6. Pull LLM model
ollama pull llama3.3

# 7. Setup frontend
cd ../frontend
npm install
```

## Code Standards

### Python (Backend)

- **Formatter/Linter**: ruff (config in `pyproject.toml`)
- **Type checking**: mypy (strict mode)
- **Line length**: 100 characters
- **Imports**: sorted by ruff (isort-compatible)
- **Docstrings**: Google style
- **Type hints**: Required on all function signatures
- **Async**: Use `async/await` for all I/O operations
- **Models**: Pydantic for all data contracts, SQLAlchemy for ORM

### TypeScript (Frontend)

- **Formatter/Linter**: ESLint + Prettier
- **Components**: Functional components with hooks
- **State management**: React Query (TanStack Query) for server state
- **Styling**: Tailwind CSS utility classes

### Common Rules

- No hardcoded values — use `config.py` / environment variables
- No raw dicts crossing service boundaries — use Pydantic models
- No print statements — use `structlog` logger
- No `# type: ignore` without explanation comment
- All text processing: **never lowercase, never strip punctuation** (legal semantics)

## Git Workflow

### Branch Naming

```
feature/module-1-ingestion
fix/ocr-fallback-crash
refactor/retrieval-mmr
docs/api-reference
```

### Commit Messages

```
feat(ingestion): add parallel OCR processing for scanned PDFs
fix(retrieval): handle Qdrant timeout gracefully
refactor(comparison): switch to sentence-level diff
docs(api): add redline endpoint examples
test(embedding): add cache hit/miss tests
```

### Pull Request Checklist

- [ ] All tests pass (`make test`)
- [ ] Linting passes (`make lint`)
- [ ] New code has tests
- [ ] Pydantic schemas updated if API changes
- [ ] Alembic migration added if DB schema changes
- [ ] Documentation updated if behavior changes

## Testing

### Running Tests

```bash
# All tests
make test

# Unit tests only
cd backend && pytest tests/unit/ -v

# Integration tests (requires Docker services)
cd backend && pytest tests/integration/ -v

# With coverage
cd backend && pytest --cov=app --cov-report=html tests/
```

### Writing Tests

- Unit tests: mock all external dependencies (DB, Redis, Qdrant, LLM)
- Integration tests: use real Docker services, test full request flow
- Evaluation tests: retrieval quality benchmarks against golden dataset
- Use `factory-boy` for test data factories
- Use `pytest-asyncio` for async test functions

### Test File Structure

```
tests/
├── conftest.py          # Shared fixtures
├── unit/
│   ├── test_ingestion.py
│   ├── test_segmentation.py
│   ├── test_embedding.py
│   ├── test_retrieval.py
│   ├── test_comparison.py
│   └── test_redline.py
├── integration/
│   ├── test_pipeline.py
│   └── test_api.py
└── eval/
    └── test_retrieval_quality.py
```

## Project Architecture

See [docs/architecture/ARCHITECTURE.md](docs/architecture/ARCHITECTURE.md) for the full system design.

### Key Design Principles

1. **Clause-level granularity** — every operation works at the clause level
2. **Grounded generation** — LLM output must cite retrieved precedent
3. **Graceful degradation** — system continues (degraded) if a component is down
4. **Configurable thresholds** — no magic numbers in code, everything in config
5. **Async by default** — long operations run as Celery tasks
6. **Structured output** — every inter-module contract is a Pydantic model
