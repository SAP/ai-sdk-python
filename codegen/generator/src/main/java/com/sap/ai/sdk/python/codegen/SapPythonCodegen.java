package com.sap.ai.sdk.python.codegen;

import static org.openapitools.codegen.utils.StringUtils.underscore;

import com.fasterxml.jackson.core.JsonProcessingException;
import io.swagger.v3.core.util.Json;
import io.swagger.v3.oas.models.Components;
import io.swagger.v3.oas.models.OpenAPI;
import io.swagger.v3.oas.models.Operation;
import io.swagger.v3.oas.models.PathItem;
import io.swagger.v3.oas.models.media.MediaType;
import io.swagger.v3.oas.models.media.Schema;
import io.swagger.v3.oas.models.responses.ApiResponse;
import java.util.ArrayList;
import java.util.Collection;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.regex.Pattern;
import java.util.stream.Collectors;
import org.openapitools.codegen.CodegenDiscriminator;
import org.openapitools.codegen.CodegenModel;
import org.openapitools.codegen.CodegenProperty;
import org.openapitools.codegen.CodegenType;
import org.openapitools.codegen.languages.PythonClientCodegen;
import org.openapitools.codegen.model.ModelMap;
import org.openapitools.codegen.model.ModelsMap;
import org.openapitools.codegen.utils.ModelUtils;

/**
 * Custom openapi-generator codegen for the SAP Cloud SDK for AI (Python), registered as {@code
 * sap-python}.
 *
 * <p>Extends the stock {@code python} generator. Customizations:
 *
 * <ul>
 *   <li>{@code x-sap-cloud-sdk-operation-name} replaces the {@code operationId} and thereby the
 *       generated method name.
 *   <li>Inline object schemas in {@code components.responses} are lifted into {@code
 *       components.schemas} before {@code InlineModelResolver} runs so shared error wrappers get a
 *       clean name (e.g. {@code ErrorResponse}) instead of the first operation's name.
 *   <li>{@code additionalProperties: false} is propagated through {@code allOf} compositions so
 *       composed request models retain strict extra-field validation.
 *   <li>Native Pydantic v2 model templates ({@code sap-python/model_*.mustache} and {@code
 *       api_client.mustache}) emit PEP 695 {@code type} unions with native {@code
 *       Field(discriminator=...)} and native {@code ConfigDict(extra="allow" | "forbid")} (requires
 *       Python 3.12+).
 * </ul>
 */
public class SapPythonCodegen extends PythonClientCodegen {

  static final String NAME = "sap-python";

  public SapPythonCodegen() {
    super();
    // embeddedTemplateDir stays "python" and serves as the fallback.
    templateDir = NAME;
  }

  @Override
  public String getName() {
    return NAME;
  }

  @Override
  public CodegenType getTag() {
    return CodegenType.CLIENT;
  }

  @Override
  public String getHelp() {
    return "Generates a Python client for the SAP Cloud SDK for AI.";
  }

  @Override
  public void setOpenAPI(OpenAPI openAPI) {
    // Must run before super/InlineModelResolver: inline schemas are named after the operationId,
    // and component response schemas would otherwise be named after the first referencing operation.
    applyOperationNameExtension(openAPI);
    liftComponentResponseSchemas(openAPI);
    super.setOpenAPI(openAPI);
  }

  @Override
  public void preprocessOpenAPI(OpenAPI openAPI) {
    propagateAllOfAdditionalProperties(openAPI);
    super.preprocessOpenAPI(openAPI);
  }

  @Override
  public Map<String, ModelsMap> postProcessAllModels(Map<String, ModelsMap> objs) {
    Map<String, ModelsMap> result = super.postProcessAllModels(objs);
    enhanceGenericModels(result);
    configureDiscriminatedUnions(result);
    return result;
  }

  /**
   * Sets {@code operationId} from {@code x-sap-cloud-sdk-operation-name}.
   *
   * <p>operationIds must be globally unique, but operations of different API classes (tags) may
   * want the same method name. Colliding names are therefore scoped as {@code <tag>_<name>} and
   * mapped back to the short name via {@code operationIdNameMapping}.
   */
  void applyOperationNameExtension(OpenAPI openAPI) {
    if (openAPI.getPaths() == null) {
      return;
    }
    List<Operation> operations = new ArrayList<>();
    Map<String, Integer> nameCounts = new HashMap<>();
    for (PathItem pathItem : openAPI.getPaths().values()) {
      for (Operation operation : pathItem.readOperations()) {
        String name = operationName(operation);
        if (name != null) {
          operations.add(operation);
          nameCounts.merge(name, 1, Integer::sum);
        }
      }
    }
    for (Operation operation : operations) {
      String name = operationName(operation);
      if (nameCounts.get(name) > 1) {
        String scoped = underscore(firstTag(operation)) + "_" + underscore(name);
        operation.setOperationId(scoped);
        operationIdNameMapping.put(scoped, underscore(name));
      } else {
        operation.setOperationId(name);
      }
    }
  }

  /**
   * Lifts inline object schemas inside {@code components.responses} into {@code components.schemas}
   * before {@code InlineModelResolver} runs. Identical schemas shared across multiple responses are
   * deduplicated (named {@code ErrorResponse} when wrapping a single {@code error} property).
   */
  @SuppressWarnings("rawtypes")
  void liftComponentResponseSchemas(OpenAPI openAPI) {
    Components components = openAPI.getComponents();
    if (components == null || components.getResponses() == null) {
      return;
    }
    Map<String, Schema> schemas = components.getSchemas();
    if (schemas == null) {
      schemas = new LinkedHashMap<>();
      components.setSchemas(schemas);
    }

    record ResponseMediaRef(String responseKey, MediaType mediaType, Schema schema) {}

    Map<String, List<ResponseMediaRef>> bySignature = new LinkedHashMap<>();
    for (Map.Entry<String, ApiResponse> entry : components.getResponses().entrySet()) {
      ApiResponse response = entry.getValue();
      if (response == null || response.getContent() == null) {
        continue;
      }
      for (MediaType mediaType : response.getContent().values()) {
        Schema schema = mediaType.getSchema();
        if (schema != null
            && schema.get$ref() == null
            && schema.getProperties() != null
            && !schema.getProperties().isEmpty()) {
          String sig = schemaSignature(schema);
          if (sig != null) {
            bySignature
                .computeIfAbsent(sig, k -> new ArrayList<>())
                .add(new ResponseMediaRef(entry.getKey(), mediaType, schema));
          }
        }
      }
    }

    for (List<ResponseMediaRef> group : bySignature.values()) {
      ResponseMediaRef first = group.get(0);
      Schema schema = first.schema();
      String baseName;
      if (group.size() > 1
          && schema.getProperties().size() == 1
          && schema.getProperties().containsKey("error")) {
        baseName = "ErrorResponse";
      } else {
        baseName =
            first.responseKey().endsWith("Response")
                ? first.responseKey()
                : first.responseKey() + "Response";
      }
      String schemaName = uniqueSchemaName(baseName, schemas);
      schemas.put(schemaName, schema);
      String ref = "#/components/schemas/" + schemaName;
      for (ResponseMediaRef item : group) {
        item.mediaType().setSchema(new Schema<>().$ref(ref));
      }
    }
  }

  /**
   * Propagates {@code additionalProperties: false} from {@code allOf} branches to the composed
   * schema when the composed schema does not declare {@code additionalProperties} itself.
   */
  @SuppressWarnings("rawtypes")
  void propagateAllOfAdditionalProperties(OpenAPI openAPI) {
    Components components = openAPI.getComponents();
    if (components == null || components.getSchemas() == null) {
      return;
    }
    Map<String, Schema> schemas = components.getSchemas();
    for (Schema schema : schemas.values()) {
      if (schema != null
          && schema.getAdditionalProperties() == null
          && schema.getAllOf() != null
          && !schema.getAllOf().isEmpty()
          && allOfDisallowsAdditionalProperties(schema, schemas, new HashSet<>())) {
        schema.setAdditionalProperties(Boolean.FALSE);
      }
    }
  }

  @SuppressWarnings("rawtypes")
  private static boolean allOfDisallowsAdditionalProperties(
      Schema schema, Map<String, Schema> schemas, Set<String> visitedRefs) {
    boolean foundFalse = false;
    List<Schema> allOf = schema.getAllOf();
    if (allOf == null) {
      return false;
    }
    for (Schema branch : allOf) {
      if (branch == null) {
        continue;
      }
      Schema resolved = branch;
      if (branch.get$ref() != null) {
        String refName = ModelUtils.getSimpleRef(branch.get$ref());
        if (!visitedRefs.add(refName)) {
          continue;
        }
        resolved = schemas.get(refName);
        if (resolved == null) {
          continue;
        }
      }
      Object ap = resolved.getAdditionalProperties();
      if (Boolean.TRUE.equals(ap) || ap instanceof Schema) {
        return false;
      }
      if (Boolean.FALSE.equals(ap)
          || (ap == null
              && resolved.getAllOf() != null
              && allOfDisallowsAdditionalProperties(resolved, schemas, visitedRefs))) {
        foundFalse = true;
      }
    }
    return foundFalse;
  }

  private static final Set<String> UNUSED_UNION_PYDANTIC_IMPORTS =
      Set.of(
          "BaseModel",
          "ConfigDict",
          "Field",
          "StrictStr",
          "ValidationError",
          "field_validator");

  /**
   * Configures {@code oneOf}/{@code anyOf} union templates: enables native Pydantic v2 {@code
   * Field(discriminator=...)} when every branch exposes a required, disjoint {@code Literal[...]}
   * discriminator field matching the OpenAPI mapping, falling back to a plain {@code Union[...]}
   * otherwise. Also strips unused stock wrapper imports.
   */
  @SuppressWarnings("unchecked")
  void configureDiscriminatedUnions(Map<String, ModelsMap> modelsByName) {
    Map<String, CodegenModel> allModels = collectModelsByName(modelsByName);
    for (CodegenModel model : allModels.values()) {
      boolean isOneOf = model.oneOf != null && !model.oneOf.isEmpty();
      boolean isAnyOf = model.anyOf != null && !model.anyOf.isEmpty();
      if (!isOneOf && !isAnyOf) {
        continue;
      }
      Set<String> branches = isOneOf ? model.oneOf : model.anyOf;
      boolean needsList = branches.stream().anyMatch(b -> b.contains("List["));
      Object otherImportsObj = model.vendorExtensions.get("x-py-other-imports");
      if (otherImportsObj instanceof Collection<?> rawImports) {
        List<String> imports = new ArrayList<>();
        for (Object item : rawImports) {
          if (item instanceof String s) {
            imports.add(s);
          }
        }
        stripSymbolsFromImports(
            imports, "from pydantic import ", UNUSED_UNION_PYDANTIC_IMPORTS);
        Set<String> dropTyping = new HashSet<>(Set.of("Any", "Optional", "Union"));
        if (!needsList) {
          dropTyping.add("List");
        }
        stripSymbolsFromImports(imports, "from typing import ", dropTyping);
        model.vendorExtensions.put("x-py-other-imports", imports);
      }
      if (!isOneOf) {
        continue;
      }
      CodegenDiscriminator disc = model.discriminator;
      if (disc == null || disc.getMappedModels() == null || disc.getMappedModels().isEmpty()) {
        continue;
      }
      Set<String> mappedModelNames =
          disc.getMappedModels().stream()
              .map(CodegenDiscriminator.MappedModel::getModelName)
              .collect(Collectors.toSet());
      if (!mappedModelNames.equals(model.oneOf)) {
        continue;
      }
      String pyName = toVarName(disc.getPropertyBaseName());
      if (canUseFieldDiscriminator(model, allModels, pyName)) {
        disc.getVendorExtensions().put("x-sap-discriminator-py-name", pyName);
        model.vendorExtensions.put("x-sap-has-field-discriminator", Boolean.TRUE);
      }
    }
  }

  @SuppressWarnings("unchecked")
  private static boolean canUseFieldDiscriminator(
      CodegenModel unionModel, Map<String, CodegenModel> allModels, String pyFieldName) {
    Map<String, Set<String>> expectedByBranch = new HashMap<>();
    for (CodegenDiscriminator.MappedModel mapped : unionModel.discriminator.getMappedModels()) {
      expectedByBranch
          .computeIfAbsent(mapped.getModelName(), k -> new LinkedHashSet<>())
          .add(mapped.getMappingName());
    }
    Set<String> seenValues = new HashSet<>();
    for (String branchName : unionModel.oneOf) {
      CodegenModel branch = allModels.get(branchName);
      Set<String> expected = expectedByBranch.get(branchName);
      if (branch == null || expected == null || expected.isEmpty()) {
        return false;
      }
      CodegenProperty prop =
          branch.vars.stream().filter(v -> pyFieldName.equals(v.name)).findFirst().orElse(null);
      if (prop == null || !prop.required || prop.isNullable) {
        return false;
      }
      Object literalWireValuesObj = prop.vendorExtensions.get("x-sap-literal-wire-values");
      if (!(literalWireValuesObj instanceof Set<?> rawValues)) {
        return false;
      }
      Set<String> branchValues = (Set<String>) rawValues;
      if (!branchValues.equals(expected) || !Collections.disjoint(seenValues, branchValues)) {
        return false;
      }
      seenValues.addAll(branchValues);
    }
    return true;
  }

  private static Map<String, CodegenModel> collectModelsByName(
      Map<String, ModelsMap> modelsByName) {
    Map<String, CodegenModel> allModels = new LinkedHashMap<>();
    for (ModelsMap modelsMap : modelsByName.values()) {
      for (ModelMap modelMap : modelsMap.getModels()) {
        CodegenModel m = modelMap.getModel();
        if (m != null && m.classname != null) {
          allModels.put(m.classname, m);
        }
      }
    }
    return allModels;
  }

  private static final Pattern ANNOTATED_SCALAR_TYPE =
      Pattern.compile("^(Optional\\[)?Annotated\\[(?:str|int), Field\\([^)]*\\)\\](\\])?$");

  /**
   * Upgrades generic Pydantic models to use native {@code Literal[...]} for inline enums and
   * discriminator-mapped enum fields (with defaults when required and single-valued) instead of
   * imperative {@code @field_validator}s.
   */
  @SuppressWarnings("unchecked")
  void enhanceGenericModels(Map<String, ModelsMap> modelsByName) {
    Map<String, CodegenModel> allModels = collectModelsByName(modelsByName);

    // Collect discriminator mappings from all oneOf models: (targetModelName, pyFieldName) -> values
    Map<String, Map<String, Set<String>>> discriminatorValuesByModel = new HashMap<>();
    for (CodegenModel model : allModels.values()) {
      if (model.oneOf == null
          || model.oneOf.isEmpty()
          || model.discriminator == null
          || model.discriminator.getMappedModels() == null) {
        continue;
      }
      String pyFieldName = toVarName(model.discriminator.getPropertyBaseName());
      for (CodegenDiscriminator.MappedModel mapped : model.discriminator.getMappedModels()) {
        discriminatorValuesByModel
            .computeIfAbsent(mapped.getModelName(), k -> new HashMap<>())
            .computeIfAbsent(pyFieldName, k -> new LinkedHashSet<>())
            .add(mapped.getMappingName());
      }
    }

    for (CodegenModel model : allModels.values()) {
      if (model.isEnum
          || (model.oneOf != null && !model.oneOf.isEmpty())
          || (model.anyOf != null && !model.anyOf.isEmpty())) {
        continue;
      }

      boolean needsLiteral = false;
      boolean needsFieldValidator = false;
      boolean needsRe = false;
      boolean needsStrictStr = false;
      boolean needsAnnotated = false;
      boolean needsField = false;

      Map<String, Set<String>> modelDiscriminators =
          discriminatorValuesByModel.getOrDefault(model.classname, Map.of());

      for (CodegenProperty prop : model.vars) {
        // 1a. Inline scalar enums -> Literal[...]
        if (prop.isEnum && !prop.isContainer && !prop.isEnumRef) {
          List<String> literalValues = extractInlineEnumLiterals(prop);
          if (!literalValues.isEmpty() && applyLiteralTyping(prop, literalValues, null)) {
            prop.vendorExtensions.put("x-sap-literal-enum", Boolean.TRUE);
            Set<String> wireValues =
                literalValues.stream()
                    .map(this::unwrapPythonStringLiteral)
                    .collect(Collectors.toCollection(LinkedHashSet::new));
            prop.vendorExtensions.put("x-sap-literal-wire-values", wireValues);
            needsLiteral = true;
          }
        }
        // 1b. Discriminator-mapped $ref enum fields (e.g. DefinitionType -> Literal[DefinitionType.AUTO])
        else if (prop.isEnumRef && modelDiscriminators.containsKey(prop.name)) {
          CodegenModel enumModel = allModels.get(prop.dataType);
          Set<String> mappedWireValues = modelDiscriminators.get(prop.name);
          List<String> enumMemberLiterals = resolveEnumMemberLiterals(enumModel, mappedWireValues);
          if (enumMemberLiterals.size() == mappedWireValues.size()
              && !enumMemberLiterals.isEmpty()
              && applyLiteralTyping(prop, enumMemberLiterals, prop.dataType)) {
            prop.vendorExtensions.put(
                "x-sap-literal-wire-values", new LinkedHashSet<>(mappedWireValues));
            needsLiteral = true;
          }
        }

        Object regexObj = prop.vendorExtensions.get("x-regex");
        if (regexObj instanceof String regex && !regex.isEmpty()) {
          needsFieldValidator = true;
          needsRe = true;
        }
        if (prop.isEnum && !Boolean.TRUE.equals(prop.vendorExtensions.get("x-sap-literal-enum"))) {
          needsFieldValidator = true;
        }
        Object notEnum = prop.vendorExtensions.get("x-python-not-string-enum-values");
        if (notEnum instanceof Collection<?> col && !col.isEmpty()) {
          needsFieldValidator = true;
        }
        Object typingObj = prop.vendorExtensions.get("x-py-typing");
        if (typingObj instanceof String typing) {
          if (typing.contains("StrictStr")) {
            needsStrictStr = true;
          }
          if (typing.contains("Annotated[")) {
            needsAnnotated = true;
          }
          if (typing.contains("Field(")) {
            needsField = true;
          }
        }
      }

      if (needsRe) {
        model.vendorExtensions.put("x-sap-needs-re", Boolean.TRUE);
      }

      Object otherImportsObj = model.vendorExtensions.get("x-py-other-imports");
      if (otherImportsObj instanceof Collection<?> rawImports) {
        List<String> imports = new ArrayList<>();
        for (Object item : rawImports) {
          if (item instanceof String s) {
            imports.add(s);
          }
        }
        Set<String> dropPydantic = new HashSet<>();
        if (!needsFieldValidator) {
          dropPydantic.add("field_validator");
        }
        if (!needsStrictStr) {
          dropPydantic.add("StrictStr");
        }
        if (!needsField) {
          dropPydantic.add("Field");
        }
        if (!dropPydantic.isEmpty()) {
          stripSymbolsFromImports(imports, "from pydantic import ", dropPydantic);
        }
        stripSymbolsFromImports(imports, "from typing_extensions import ", Set.of("Annotated"));
        if (needsAnnotated) {
          addSymbolToImports(imports, "from typing import ", "Annotated");
        }
        if (needsLiteral) {
          addSymbolToImports(imports, "from typing import ", "Literal");
        }
        model.vendorExtensions.put("x-py-other-imports", imports);
      }
    }
  }

  @SuppressWarnings("unchecked")
  private static List<String> extractInlineEnumLiterals(CodegenProperty prop) {
    if (!(prop.isString || prop.isInteger || prop.isLong || prop.isShort || prop.isBoolean)) {
      return List.of();
    }
    if (prop.allowableValues == null) {
      return List.of();
    }
    Object enumVarsObj = prop.allowableValues.get("enumVars");
    if (!(enumVarsObj instanceof List<?> enumVars)) {
      return List.of();
    }
    List<String> values = new ArrayList<>();
    for (Object item : enumVars) {
      if (item instanceof Map<?, ?> map && map.get("value") != null) {
        values.add(map.get("value").toString());
      }
    }
    return values;
  }

  @SuppressWarnings("unchecked")
  private List<String> resolveEnumMemberLiterals(
      CodegenModel enumModel, Set<String> mappedWireValues) {
    if (enumModel == null || !enumModel.isEnum || enumModel.allowableValues == null) {
      return List.of();
    }
    Object enumVarsObj = enumModel.allowableValues.get("enumVars");
    if (!(enumVarsObj instanceof List<?> enumVars)) {
      return List.of();
    }
    Map<String, String> wireToMember = new HashMap<>();
    for (Object item : enumVars) {
      if (item instanceof Map<?, ?> map
          && map.get("name") != null
          && map.get("value") != null) {
        String rawValue = unwrapPythonStringLiteral(map.get("value").toString());
        wireToMember.put(rawValue, enumModel.classname + "." + map.get("name"));
      }
    }
    List<String> members = new ArrayList<>();
    for (String wireValue : mappedWireValues) {
      String member = wireToMember.get(wireValue);
      if (member == null) {
        return List.of();
      }
      members.add(member);
    }
    return members;
  }

  private static boolean applyLiteralTyping(
      CodegenProperty prop, List<String> literalValues, String explicitBaseType) {
    Object typingObj = prop.vendorExtensions.get("x-py-typing");
    if (!(typingObj instanceof String typing)) {
      return false;
    }
    String literalType = "Literal[" + String.join(", ", literalValues) + "]";
    int eqIdx = typing.indexOf(" = ");
    String typePart = eqIdx >= 0 ? typing.substring(0, eqIdx) : typing;
    String valuePart = eqIdx >= 0 ? typing.substring(eqIdx + 3) : null;

    String newTypePart = replaceScalarBaseType(typePart, literalType, explicitBaseType);
    if (newTypePart == null) {
      return false;
    }

    String newValuePart = valuePart;
    if (literalValues.size() == 1 && prop.required && !prop.isNullable) {
      String singleDefault = literalValues.get(0);
      if (valuePart == null) {
        newValuePart = singleDefault;
      } else if (valuePart.startsWith("Field(") && !valuePart.contains("default=")) {
        newValuePart = "Field(default=" + singleDefault + ", " + valuePart.substring("Field(".length());
      }
    }

    String updated = newValuePart == null ? newTypePart : newTypePart + " = " + newValuePart;
    prop.vendorExtensions.put("x-py-typing", updated);
    return true;
  }

  private static String replaceScalarBaseType(
      String typePart, String replacement, String explicitBaseType) {
    List<String> candidates =
        explicitBaseType != null
            ? List.of(explicitBaseType)
            : List.of("StrictStr", "StrictInt", "StrictBool");
    for (String base : candidates) {
      if (typePart.equals(base)) {
        return replacement;
      }
      if (typePart.equals("Optional[" + base + "]")) {
        return "Optional[" + replacement + "]";
      }
    }
    if (explicitBaseType == null && ANNOTATED_SCALAR_TYPE.matcher(typePart).matches()) {
      return typePart.startsWith("Optional[") ? "Optional[" + replacement + "]" : replacement;
    }
    return null;
  }

  private static void addSymbolToImports(List<String> imports, String prefix, String symbol) {
    for (int i = 0; i < imports.size(); i++) {
      String imp = imports.get(i);
      if (imp.startsWith(prefix)) {
        List<String> existing =
            new ArrayList<>(
                java.util.Arrays.stream(imp.substring(prefix.length()).split(","))
                    .map(String::trim)
                    .filter(s -> !s.isEmpty())
                    .toList());
        if (!existing.contains(symbol)) {
          existing.add(symbol);
          Collections.sort(existing);
          imports.set(i, prefix + String.join(", ", existing));
        }
        return;
      }
    }
    imports.add(prefix + symbol);
  }

  private static void stripSymbolsFromImports(
      List<String> imports, String prefix, Set<String> symbolsToRemove) {
    List<String> cleaned = new ArrayList<>(imports.size());
    for (String imp : imports) {
      if (imp.startsWith(prefix)) {
        String updated = stripSymbols(imp, prefix, symbolsToRemove);
        if (updated != null) {
          cleaned.add(updated);
        }
      } else {
        cleaned.add(imp);
      }
    }
    imports.clear();
    imports.addAll(cleaned);
  }

  private static String stripSymbols(String imp, String prefix, Set<String> symbolsToRemove) {
    String symbols = imp.substring(prefix.length());
    List<String> kept =
        java.util.Arrays.stream(symbols.split(","))
            .map(String::trim)
            .filter(s -> !symbolsToRemove.contains(s) && !s.isEmpty())
            .toList();
    return kept.isEmpty() ? null : prefix + String.join(", ", kept);
  }

  @SuppressWarnings("rawtypes")
  private static String schemaSignature(Schema schema) {
    try {
      return Json.mapper().writeValueAsString(schema);
    } catch (JsonProcessingException e) {
      return null;
    }
  }

  @SuppressWarnings("rawtypes")
  private static String uniqueSchemaName(String baseName, Map<String, Schema> existing) {
    if (!existing.containsKey(baseName)) {
      return baseName;
    }
    int i = 2;
    while (existing.containsKey(baseName + i)) {
      i++;
    }
    return baseName + i;
  }

  private static String operationName(Operation operation) {
    Map<String, Object> extensions = operation.getExtensions();
    Object value = extensions == null ? null : extensions.get(SapExtensions.OPERATION_NAME);
    return value instanceof String ? (String) value : null;
  }

  private static String firstTag(Operation operation) {
    List<String> tags = operation.getTags();
    return tags == null || tags.isEmpty() ? "default" : tags.get(0);
  }
}
