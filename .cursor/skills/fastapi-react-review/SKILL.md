---
name: fastapi-react-review
description: Conducts a full-stack code review tailored for FastAPI (Python) backends and React (TypeScript) frontends. Use when reviewing pull requests, git diffs, API endpoints, or UI components before merging.
---

# FastAPI + React (TypeScript) Code Review Guidelines

Review the provided git diff or code changes across both the FastAPI backend and React frontend. Focus on async safety, API contract alignment, type accuracy, state management, and security. Ignore formatting handled by Ruff, Black, ESLint, or Prettier.

---

## 1. Full-Stack & API Contract Checks
- **Contract Alignment:** Do the React frontend TypeScript interfaces/types match the FastAPI Pydantic request/response schemas (field names, nullability, status codes)?
- **Error Handling Across the Wire:** Does the frontend gracefully handle FastAPI HTTP error responses (`401`, `403`, `404`, `422` validation errors, `500`)?
- **Secrets & Exposure:** Ensure no API keys, JWT secrets, or internal stack traces are hardcoded or leaked to the client.

---

## 2. Backend: FastAPI & Python (`.py`)
- **Route Placement & UI Grouping:** Require endpoint handlers under `backend/routes/`
  and group them by the corresponding React section/page. For sections with multiple
  route functions, use nested packages with focused modules (such as
  `backend/routes/transport/` and `backend/routes/transit/`). Verify nested routers
  are registered by their package aggregator and all top-level routers are included
  by `backend/routes/__init__.py`; flag endpoint definitions in `backend/main.py`,
  unregistered routers, or modules mixing unrelated UI sections.
- **Async vs. Sync Route Safety (CRITICAL):**
  - Inside `async def` endpoints/dependencies, ensure there is **no blocking I/O** (e.g., synchronous `requests`, `time.sleep()`, synchronous SQLAlchemy sessions, or CPU-heavy loops) that blocks the Uvicorn event loop.
  - Ensure blocking I/O is either converted to async (`httpx`, `AsyncSession`) or defined as a standard `def` route so FastAPI runs it in a threadpool.
- **Pydantic & Validation:**
  - Verify request bodies, query params, and path params use Pydantic models or FastAPI `Query`/`Path` constraints instead of raw `dict` or `Request.json()`.
  - Ensure sensitive internal fields (like password hashes) are stripped out via explicit `response_model` definitions.
- **Dependency Injection (`Depends`):**
  - Check that database sessions, auth checks, and shared clients use `Depends()` with proper `yield` cleanup rather than global singletons or manual instantiation inside routes.
- **Database & Performance:**
  - Flag N+1 query patterns in ORM relationships (missing `selectinload`/`joinedload`).
  - Ensure all external HTTP calls have explicit timeouts configured.
- **Python Pitfalls:**
  - Flag mutable default arguments (`def fn(items=[]):`) and bare `except:` blocks that swallow exceptions without logging.

---

## 3. Frontend: React & TypeScript (`.ts`, `.tsx`)
- **Type Safety:**
  - Flag `any`, `@ts-ignore`, and unsafe type assertions (`as MyType`)—especially on API response payloads where runtime validation or proper generics should be used.
  - Check for unsafe non-null assertions (`!`) instead of optional chaining (`?.`) or nullish coalescing (`??`).
- **Data Fetching & Async State:**
  - Check for race conditions in `useEffect` fetches (missing `AbortController` or cleanup flag)—prefer a data-fetching library (TanStack Query/SWR) if already used in the repo.
  - Ensure loading, empty, and error states are all handled in UI components.
  - Flag floating promises (unawaited async functions without `.catch()`).
- **React Hooks & Rendering:**
  - Verify `useEffect` dependency arrays are accurate and don't trigger infinite re-render loops.
  - Ensure cleanup functions are returned for event listeners, WebSockets, or timers.
  - Flag derived state duplicated in `useState` when it can be computed directly during render.
  - Check list renders for stable, unique `key` props (avoid array index `key={i}` on dynamic lists).
- **Security:**
  - Flag any usage of `dangerouslySetInnerHTML` without sanitization, or tokens stored insecurely if `HttpOnly` cookies are the repo standard.

---

## 4. Testing
- **Backend:** Are new endpoints covered by `TestClient` or `AsyncClient` tests (including `422` validation and auth failure cases)?
- **Frontend:** Are critical user flows, form validations, and error states covered by component/unit tests?

---

## Output Format

Group findings by severity level and include the **file path and line number** for each item:

1. **[CRITICAL]** — Event loop blocking in `async def`, auth bypasses, leaked secrets/data, XSS, or runtime crashes (Must fix).
2. **[REQUIRED]** — Frontend/backend schema mismatches, unhandled promise/API errors, `useEffect` bugs, or `any`/type safety bypasses (Must fix).
3. **[OPTIONAL]** — Query optimizations, cleaner `Depends` structure, component decomposition, or readability improvements.

End with:
- **Verdict:** `Approve` or `Request Changes`
- **Summary:** A concise 1–2 sentence overview of the PR quality and any cross-stack risks.
