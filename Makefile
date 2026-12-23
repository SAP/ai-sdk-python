.PHONY: install generate docs lint license-check test test-integration test-pkg test-pkg-integration

install:
	uv sync --all-packages --all-extras

# Build the custom OpenAPI generator and regenerate all clients (requires JDK 17+ and uv), see codegen/README.md
generate:
	cd codegen && ./mvnw -B -q -ntp package
	uv run ruff check --isolated --target-version py312 --config 'lint.isort.split-on-trailing-comma=false' --select F401,I,UP006,UP035 --per-file-ignores '**/__init__.py:F401' --fix packages/*/*/_generated/models

docs:
	uv run sphinx-apidoc -e -M -f -T \
		-o docs/sphinx/_autogen/base \
		packages/base/ai_api_client_sdk \
		packages/base/ai_api_client_sdk/helpers
	uv run sphinx-apidoc -e -M -f -T \
		-o docs/sphinx/_autogen/core \
		packages/core/ai_core_sdk \
		packages/core/ai_core_sdk/helpers \
		packages/core/ai_core_sdk/cli.py
	uv run sphinx-apidoc -e -M -f -T \
		-o docs/sphinx/_autogen/gen \
		packages/gen/gen_ai_hub \
		packages/gen/gen_ai_hub/evaluations/_internal \
		packages/gen/gen_ai_hub/evaluations/helpers
	uv run sphinx-build -b html docs/sphinx api-docs/

format:
	uv run ruff format

format-check:
	uv run ruff format --check

lint:
	uv run pylint ai_api_client_sdk ai_core_sdk gen_ai_hub sap_ai_sdk_context_registry --ignore=_generated --errors-only --output-format=colorized

license-check:
	uv run pip-licenses

sample-code-server:
	uv run uvicorn sample_code.server:app --env-file sample-code/.env --reload

test:
	uv run pytest packages/base/tests
	uv run pytest packages/core/tests
	uv run pytest packages/gen/tests
	uv run pytest packages/context-registry/tests

test-integration:
	uv run pytest packages/base/integration_tests
	uv run pytest packages/core/integration_tests
	uv run pytest packages/gen/integration_tests

test-pkg:
	uv run pytest packages/$(pkg)/tests

test-pkg-integration:
	uv run pytest packages/$(pkg)/integration_tests
