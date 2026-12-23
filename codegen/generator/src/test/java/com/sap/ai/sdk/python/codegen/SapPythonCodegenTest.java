package com.sap.ai.sdk.python.codegen;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.File;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.Map;
import java.util.ServiceLoader;
import java.util.stream.StreamSupport;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.openapitools.codegen.ClientOptInput;
import org.openapitools.codegen.CodegenConfig;
import org.openapitools.codegen.DefaultGenerator;
import org.openapitools.codegen.config.CodegenConfigurator;

class SapPythonCodegenTest {

  private static final String OPERATION_NAMES_SPEC = "src/test/resources/operation-names.yaml";
  private static final String MODELS_SPEC = "src/test/resources/pydantic-models.yaml";

  @TempDir Path output;

  @Test
  void isRegisteredViaServiceLoader() {
    boolean registered =
        StreamSupport.stream(ServiceLoader.load(CodegenConfig.class).spliterator(), false)
            .anyMatch(c -> SapPythonCodegen.NAME.equals(c.getName()));
    assertTrue(registered, "sap-python must be discoverable via META-INF/services");
  }

  @Test
  void operationNameExtensionDrivesMethodNames() throws IOException {
    generate(OPERATION_NAMES_SPEC, Map.of());

    String vector = read("test_pkg/api/vector_api.py");
    String retrieval = read("test_pkg/api/retrieval_api.py");

    // Unique name: used as-is (snake_cased by the python generator).
    assertTrue(vector.contains("def get_all_items("), vector);
    // Name colliding across tags: short name inside each class.
    assertTrue(vector.contains("def search("), vector);
    assertTrue(retrieval.contains("def search("), retrieval);
    // Operations without the extension keep their operationId.
    assertTrue(vector.contains("def create_item_v1_items_post("), vector);
    // The original operationIds must be gone.
    assertFalse(vector.contains("search_vectors_v1_post"), vector);
    assertFalse(vector.contains("list_items_v1_items_get"), vector);
  }

  @Test
  void oneOfAndAnyOfGenerateNativePep695Unions() throws IOException {
    generate(MODELS_SPEC, Map.of("disallowAdditionalPropertiesIfNotPresent", false));

    // When every branch has a disjoint Literal discriminator, emit native Field(discriminator=...).
    String node = read("test_pkg/models/node.py");
    assertTrue(node.contains("type Node = Annotated["), node);
    assertTrue(node.contains("Field(discriminator=\"node_type\")"), node);
    assertFalse(node.contains("_discriminate"), node);
    assertFalse(node.contains("actual_instance"), node);
    // Cyclic union branch is imported at the bottom after the PEP 695 `type` declaration.
    assertTrue(
        node.indexOf("type Node =")
            < node.indexOf("from test_pkg.models.branch_node import BranchNode"),
        node);

    // Discriminator-narrowed $ref enum union also uses native Field(discriminator=...).
    String shared = read("test_pkg/models/shared_union.py");
    assertTrue(shared.contains("Field(discriminator=\"kind\")"), shared);

    // When branches use plain `str` instead of Literal, fall back to a plain Union.
    String fallback = read("test_pkg/models/fallback_union.py");
    assertTrue(fallback.contains("type FallbackUnion = Union["), fallback);
    assertFalse(fallback.contains("Field(discriminator="), fallback);
    assertFalse(fallback.contains("_discriminate"), fallback);

    String patch = read("test_pkg/models/patch_choice.py");
    assertTrue(patch.contains("type PatchChoice = Union["), patch);
    assertFalse(patch.contains("actual_instance"), patch);
  }

  @Test
  void genericModelsUseNativePydanticExtraAndMinProperties() throws IOException {
    generate(MODELS_SPEC, Map.of("disallowAdditionalPropertiesIfNotPresent", false));

    // allOf propagates additionalProperties: false from StrictBase to StrictChild.
    String strictChild = read("test_pkg/models/strict_child.py");
    assertTrue(strictChild.contains("extra=\"forbid\""), strictChild);
    assertTrue(strictChild.contains("description=\"Secret credential value\""), strictChild);
    assertFalse(strictChild.contains("additional_properties"), strictChild);
    assertFalse(strictChild.contains("def to_dict("), strictChild);
    assertFalse(strictChild.contains("__properties"), strictChild);

    // Response schema without explicit additionalProperties: false allows extra fields.
    String apiError = read("test_pkg/models/api_error.py");
    assertTrue(apiError.contains("extra=\"allow\""), apiError);

    // minProperties emits a model validator.
    String blob = read("test_pkg/models/blob_payload.py");
    assertTrue(blob.contains("_validate_min_properties"), blob);
    assertTrue(blob.contains("< 1:"), blob);
  }

  @Test
  void componentResponseErrorSchemasUseResponseKeyTitles() throws IOException {
    generate(MODELS_SPEC, Map.of("disallowAdditionalPropertiesIfNotPresent", false));

    assertTrue(Files.exists(output.resolve("test_pkg/models/bad_request.py")));
    assertTrue(Files.exists(output.resolve("test_pkg/models/not_found.py")));
    assertTrue(Files.exists(output.resolve("test_pkg/models/server_error.py")));
    String api = read("test_pkg/api/nodes_api.py");
    assertTrue(api.contains("'400': \"BadRequest\""), api);
    assertTrue(api.contains("'404': \"NotFound\""), api);
    assertTrue(api.contains("'500': \"ServerError\""), api);
    assertFalse(api.contains("PutNode400Response"), api);
  }

  @Test
  void inlineEnumsAndDiscriminatorRefsUseLiteralAndRegexesUseFieldValidators()
      throws IOException {
    generate(MODELS_SPEC, Map.of("disallowAdditionalPropertiesIfNotPresent", false));

    // Inline single-value enum gets Literal + default, dropping @field_validator.
    String branch = read("test_pkg/models/branch_node.py");
    assertTrue(
        branch.contains(
            "node_type: Literal['BRANCH'] = Field(default='BRANCH', alias=\"nodeType\")"),
        branch);
    assertFalse(branch.contains("@field_validator"), branch);

    // Discriminator-mapped $ref enum narrows to Literal[Enum.MEMBER] with default.
    String first = read("test_pkg/models/first_variant.py");
    assertTrue(first.contains("kind: Literal[SharedKind.FIRST] = SharedKind.FIRST"), first);

    // Enum models omit legacy from_json boilerplate and unused imports.
    String sharedKind = read("test_pkg/models/shared_kind.py");
    assertTrue(sharedKind.contains("class SharedKind(str, Enum):"), sharedKind);
    assertFalse(sharedKind.contains("def from_json("), sharedKind);
    assertFalse(sharedKind.contains("import json"), sharedKind);
    assertFalse(sharedKind.contains("typing_extensions"), sharedKind);
    assertFalse(sharedKind.contains("allowed enum values"), sharedKind);

    // Model field regexes validate via @field_validator + re.
    String leaf = read("test_pkg/models/leaf_node.py");
    assertTrue(leaf.contains("def value_validate_regular_expression"), leaf);
    assertTrue(leaf.contains("import re"), leaf);
  }

  private void generate(String spec, Map<String, Object> additionalProperties) {
    CodegenConfigurator configurator =
        new CodegenConfigurator()
            .setGeneratorName(SapPythonCodegen.NAME)
            .setInputSpec(new File(spec).getAbsolutePath())
            .setOutputDir(output.toString())
            .setPackageName("test_pkg")
            .setLibrary("httpx")
            .addAdditionalProperty("generateSourceCodeOnly", true);
    additionalProperties.forEach(configurator::addAdditionalProperty);

    ClientOptInput input = configurator.toClientOptInput();
    List<File> files = new DefaultGenerator().opts(input).generate();
    assertFalse(files.isEmpty(), "generator produced no files");
  }

  private String read(String relativePath) throws IOException {
    return Files.readString(output.resolve(relativePath));
  }
}
