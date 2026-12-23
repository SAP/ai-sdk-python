# Code Generation

Generates the low-level Python clients in `packages/*` from OpenAPI specs, using the
[OpenAPI Generator](https://openapi-generator.tech/) with a custom `sap-python` generator.
See [ADR 0008](../adr/0008-openapi-generator-setup.md) for the reasoning behind this setup.

This directory is dev tooling only. Nothing in here is published.

## Prerequisites

A JDK 17+ and `uv` on the `PATH`. Maven is not needed, because `./mvnw` downloads the pinned version.

## Usage

From the repository root:

```sh
make generate            # runs ./mvnw package, then cleans up generated model imports with ruff
```

This compiles the generator, runs its tests and regenerates **all** clients.
Commit the regenerated code. CI fails if the committed code differs from what the generator produces.

## Layout

```
codegen/
├── pom.xml       parent: pins the openapi-generator version and plugin versions
├── generator/    the custom generator (SapPythonCodegen, extends the stock python generator)
└── clients/      one set of executions per generated client
```

The generated code lives in the SDK package, next to its spec:

```
packages/<service>/
├── spec/<service>.yaml
└── sap_ai_sdk_<service>/
    ├── __init__.py   hand-written public API
    └── _generated/   generated, never edit by hand
```

## Generator customizations

`SapPythonCodegen` (`generator/src/main/java/.../SapPythonCodegen.java`) and the template overrides in `generator/src/main/resources/sap-python/` add the following to the stock `python` generator (generated clients require Python 3.12+):

| Customization | Effect |
|---|---|
| `x-sap-cloud-sdk-operation-name` | Replaces the `operationId`, which determines the method name. Names that collide across API classes are scoped internally and still render with the short name. |
| Component response schema titles | Assigns a `title` from the response key to untitled inline schemas in `components.responses` before `InlineModelResolver` runs (e.g. `BadRequest`, `NotFound`) so response models aren't named after the first referencing operation. |
| `allOf` `additionalProperties: false` | Propagates `additionalProperties: false` from `allOf` base schemas to composed models. |
| `Literal[...]` inline & discriminator enums | Emits `Literal[...]` (with defaults for required single-value fields, including discriminator-mapped `$ref` enums like `AutoDefinition.definition_type`) instead of `StrictStr` + `@field_validator`. |
| Native Pydantic v2 models (`sap-python/model_*.mustache`, `api_client.mustache`) | Emits plain `BaseModel` classes with `ConfigDict(extra="allow" \| "forbid")`, clean `Enum`s without `from_json`, and PEP 695 `type` union aliases using native `Field(discriminator=...)`. |

### Overriding templates

Templates are resolved from `generator/src/main/resources/sap-python/` first, then from the stock `python/`
templates. To override a template, copy it from the
[upstream python templates](https://github.com/OpenAPITools/openapi-generator/tree/master/modules/openapi-generator/src/main/resources/python)
(matching the version in `pom.xml`) into that folder and modify it there.

## Adding a new client

1. Create the package `packages/<service>/` (see `packages/context-registry` as an example) and put the spec into `spec/`.
2. In `clients/pom.xml`, add the service properties plus one execution each for:
   - `openapi-generator-maven-plugin` (spec, output, `packageName`)
   - `maven-clean-plugin` (a fileset for the `_generated/` directory)
   - `maven-resources-plugin` (copy into `_generated/`)
3. Run `make generate`.
4. Add the package to the `unit-tests` matrix in `.github/workflows/ci.yml`, and to `[tool.uv.sources]` in the root `pyproject.toml`.

## Updating the OpenAPI generator

Bump `openapi-generator.version` in `pom.xml` (Renovate does this automatically), run `make generate` and review the diff.

## Debugging

- Run only the generator tests: `./mvnw -pl generator test`
- See the data passed to the templates: add `<verbose>true</verbose>` to the plugin configuration, or use
  `<globalProperties><debugModels>true</debugModels><debugOperations>true</debugOperations></globalProperties>`.
- The full raw generator output, including files that are not copied, is under `clients/target/generated/<service>/`.
