# OpenAPI Generator Setup

## Status

proposed

## Context

[ADR 0004](0004-openapi-generators.md) selected the OpenAPI Generator, and [ADR 0006](0006-openapi-generator-for-new-clients.md) decided that new clients are generated.
A [PoC](https://github.com/SAP/ai-sdk-python/tree/poc-openapi-generator) explored three ways of customizing the generator output:

- Python pre-processing of the spec plus post-processing of the generated code
- a custom Java generator
- Kiota

The custom Java generator was the most robust. Its customizations hook into the generator directly instead of patching specs or regex-editing the generated code.
This ADR decides how the generator is structured and run in the repository.

## Decision

- **Custom generator in Java.** `SapPythonCodegen` extends the stock `python` generator and is registered as `sap-python`. Template overrides are bundled in the same jar.
- **Separate `codegen/` directory.** The tooling lives in a top-level Maven multi-module project. It is dev-only, never published, and not a uv workspace member, which keeps it separate from the shipped packages in `packages/`.
- **Maven only.** Clients are generated with `openapi-generator-maven-plugin`, one execution per client, and invoked through the Maven wrapper (`make generate`). There is no Python driver script.
- **Output committed to `_generated/`.** Each generated client lives inside its SDK package (per [ADR 0007](0007-gen-package-split.md), one package per service) in a private `_generated/` subpackage, next to the spec in `spec/`. Hand-written code (public API, convenience wrappers) lives outside `_generated/`.
- **CI enforces freshness.** CI regenerates all clients and fails if the result differs from the committed code.

## Consequences

- Contributors who regenerate clients need a JDK. Maven itself comes with the wrapper. Contributors who don't touch generated code are unaffected.
- Customizations are written in Java against the generator's internal API, which may change between generator versions. The generator's unit tests detect breakage on version bumps.
- Generated code is visible in PRs and reviewable. Spec changes show up as reviewable diffs.
- Generated code is excluded from formatting (`ruff`) and linting (`pylint`).
- Adding a client requires editing `codegen/clients/pom.xml` (three executions) in addition to creating the package.
