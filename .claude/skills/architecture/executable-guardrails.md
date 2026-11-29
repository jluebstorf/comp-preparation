# Executable guardrails — rules that are tests

Written rules get forgotten; tests don't. During `/kickoff` (Step 8), turn the most important
architecture and security rules into **automated tests that run in `scripts/verify`**. A failing
guardrail test means the code is in the wrong place or a protection is missing, **never** that the
test is wrong. Changing a guardrail test requires an ADR.

Create the ones that apply to the project; keep each one small and readable, with a comment at the
top saying which ADR or rule it enforces.

## 1. Architecture (module boundaries)
Enforce the layering from the architecture ADR: UI → application → domain → infrastructure,
domain code free of framework/database imports, modules importing only allowed neighbours.

| Stack | Tool |
|---|---|
| TypeScript / JavaScript | `dependency-cruiser` rules (`.dependency-cruiser.cjs`) or `eslint-plugin-boundaries` |
| Python | `import-linter` contracts (`[tool.importlinter]` in pyproject) or a pytest that walks the AST of each module |
| Java / Kotlin | ArchUnit tests |
| C# / .NET | NetArchTest or ArchUnitNET tests |

Typical rules: domain imports no framework/ORM/HTTP; feature modules don't import each other's
internals; only one module may change a given state (e.g. `billing` alone writes subscription
status); no cycles.

## 2. Authorization matrix (every route, every role)
One test that lists **every route/endpoint** and, for **each role** (anonymous, user, other
tenant's user, admin…), the expected outcome (200/302/403/404). The test also **fails when a route
exists that is missing from the matrix**, so a new endpoint can't ship without an explicit access
decision. Include "an id from another user/tenant gives 404" cases.
- Web frameworks expose their route table (Next.js app directory scan, Express/Fastify route list,
  Django URL resolver, Spring mappings): enumerate it, compare with the matrix.
- Also assert that GET requests never change data (where feasible: compare a DB checksum).

## 3. Security rules
Static checks over the source that fail on dangerous patterns, each with an explicit allowlist
(file + reason):
- raw SQL / string-built queries; `eval`; HTML injection sinks (`dangerouslySetInnerHTML`,
  `innerHTML`, `|safe`, `mark_safe`) outside approved places;
- lookups by id without scoping to the current user/tenant (in multi-user apps);
- CSRF exemptions; public environment-variable prefixes holding secret-looking names
  (`NEXT_PUBLIC_*SECRET*`).

## 4. Query budgets (performance)
For every page or endpoint that lists data: a test asserting the **maximum number of database
queries** (catches N+1 regressions). Raising a budget needs a comment with the reason.
- Django: `django_assert_max_num_queries`; Rails: `assert_queries`; Prisma/Drizzle/TypeORM: wrap
  the client with a counter in tests; SQLAlchemy: event listener counting statements.

## 5. Oracle tests for critical calculations
If the app computes money, scores, taxes, grades or anything legally relevant, keep a set of
**known-correct examples** (golden data: inputs + expected outputs, ideally from a real external
source) and test against them. Differences are either a fix (documented) or a bug.

## 6. Contract tests
For public APIs: the OpenAPI/GraphQL schema is committed; a test fails when the implementation and
the schema diverge, and breaking changes need a version bump.

Add each created test file to the list in the README "Guardrails" section so future developers
(and agents) know they exist.
