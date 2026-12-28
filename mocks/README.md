# Agent Boundary synthetic capability examples

These fixtures support local tests of governed capability discovery and
execution for AI agents; they are not real business integrations.

These deterministic examples never contact business systems. Build status,
ticket creation, release deployment and hardware ordering return synthetic
results only.

`mocks.server` is a local metadata/tool fixture for adapter development.
`mocks.secured` demonstrates independent policy, identity, exact-call lease
and replay checks. Its A2A endpoint accepts a synthetic handoff.

Do not expose the unprotected fixture as a business execution route. Supply
your own deployment configuration and real approval authority before adapting
the secured example to real side effects.
See [security and verification](../docs/security.md) for deployment boundaries
and the distinction between implementation tests and independent conformance.
