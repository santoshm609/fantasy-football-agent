# Fantasy GM - Engineering Guidelines

## Objective

Build an extensible fantasy sports intelligence platform, starting with ESPN Fantasy Football and an MCP server.

## Engineering Principles

- Follow test-driven development (Red, Green, Refactor).
- Follow SOLID principles without unnecessary abstractions.
- Separate data retrieval, domain logic, analytics, and MCP interfaces.
- Use typed Python and Pydantic models.
- Favor deterministic calculations over LLM-generated calculations.
- Never fabricate player statistics or projections.
- Surface data freshness and missing information.
- Keep all ESPN operations read-only.

## Security

- Never hardcode, log, or commit credentials.
- Store local secrets in environment variables.
- Mock external API calls in unit tests.

## Development Workflow

- Read `requirements.md` and relevant design documents before implementing.
- Ask for clarification on material architectural or product decisions.
- Do not silently expand the project scope.
- Write failing tests before implementation.
- Run tests after each implementation.
- Explain architectural decisions and tradeoffs.
- Do not commit changes without approval.


## Secret Handling and Security

- Never read, inspect, modify, or print actual credential files.
- Never access ~/.fantasy-agent-secrets/.
- Never read populated .env files.
- Only inspect .env.example for configuration requirements.
- Never print environment variable values containing secrets.
- Never dump HTTP headers, cookies, or raw private API responses.
- Use synthetic credentials and mocked responses in tests.
- Never commit credentials, private payloads, or logs.
- Live authenticated verification must be executed
  manually by the user.
- Request sanitized results when debugging live integrations.