---
paths:
  - "<src/server/**>"
  - "<src/domain/**>"
---

# Backend code

Full rules: `docs/decisions/` (architecture ADR), skills `code-quality`, `security`.

- **Layers**: <ui/routes> → <application> → <domain> → <infrastructure>. Domain code imports no
  framework, ORM or HTTP library. Enforced by `<architecture test path>`.
- **Every route** checks authentication and object-level authorization on the server, and is listed
  in the authorization matrix `<authz test path>`; an id from another user/tenant gives 404.
- Input is validated with `<Zod/Pydantic/...>` schemas at the boundary.
- Only `<module>` changes `<critical state>` (one owner per state change).
- Errors: expected failures are typed `<DomainError>` with a user-facing message; no empty catches.
- Lists use pagination and have a query budget in `<query budget test path>`.
