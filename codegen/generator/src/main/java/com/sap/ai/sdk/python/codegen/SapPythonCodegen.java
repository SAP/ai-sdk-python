package com.sap.ai.sdk.python.codegen;

import static org.openapitools.codegen.utils.StringUtils.underscore;

import io.swagger.v3.oas.models.Components;
import io.swagger.v3.oas.models.OpenAPI;
import io.swagger.v3.oas.models.Operation;
import io.swagger.v3.oas.models.PathItem;
import io.swagger.v3.oas.models.media.MediaType;
import io.swagger.v3.oas.models.media.Schema;
import java.util.ArrayList;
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
import org.openapitools.codegen.languages.PythonClientCodegen;
import org.openapitools.codegen.model.ModelMap;
import org.openapitools.codegen.model.ModelsMap;
import org.openapitools.codegen.utils.ModelUtils;

/**
 * Custom openapi-generator codegen for the SAP Cloud SDK for AI (Python),
 * registered as {@code
 * sap-python}.
 *
 * <p>
 * Extends the stock {@code python} generator. Customizations:
 *
 * <ul>
 * <li>{@code x-sap-cloud-sdk-operation-name} replaces the {@code operationId}
 * and thereby the
 * generated method name.
 * <li>Untitled inline schemas in {@code components.responses} receive a {@code
 *       title} from the response key before {@code InlineModelResolver} runs so
 * response models get clean names (e.g. {@code BadRequest}, {@code NotFound})
 * instead of the first operation's name.
 * <li>{@code additionalProperties: false} is propagated through {@code allOf}
 * compositions so
 * composed request models retain strict extra-field validation.
 * <li>Native Pydantic v2 model templates ({@code sap-python/model_*.mustache}
 * and {@code
 *       api_client.mustache}) emit PEP 695 {@code type} unions with native
 * {@code
 *       Field(discriminator=...)} and native
 * {@code ConfigDict(extra="allow" | "forbid")} (requires
 * Python 3.12+).
 * </ul>
 */
public class SapPythonCodegen extends PythonClientCodegen {

  static final String NAME = "sap-python";
  static final String OPERATION_NAME_EXTENSION = "x-sap-cloud-sdk-operation-name";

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
  public void setOpenAPI(OpenAPI openAPI) {
    // Must run before super/InlineModelResolver: inline schemas are named after the
    // operationId,
    // and component response schemas would otherwise be named after the first
    // referencing operation.
    applyOperationNameExtension(openAPI);
    setComponentResponseSchemaTitles(openAPI);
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
    Map<String, CodegenModel> allModels = collectModelsByName(result);
    enhanceGenericModels(allModels);
    configureDiscriminatedUnions(allModels);
    return result;
  }

  /**
   * Sets {@code operationId} from {@code x-sap-cloud-sdk-operation-name}.
   *
   * <p>
   * operationIds must be globally unique, but operations of different API classes
   * (tags) may
   * want the same method name. Colliding names are therefore scoped as
   * {@code <tag>_<name>} and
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
   * Assigns a {@code title} to untitled inline schemas under
   * {@code components.responses} before {@code InlineModelResolver} runs so
   * generated response models are named after the response key (e.g.
   * {@code BadRequest}, {@code NotFound}) rather than the first referencing
   * operation.
   */
  @SuppressWarnings("rawtypes")
  void setComponentResponseSchemaTitles(OpenAPI openAPI) {
    Components components = openAPI.getComponents();
    if (components == null || components.getResponses() == null) {
      return;
    }
    components.getResponses().forEach((key, response) -> {
      if (response == null || response.getContent() == null) {
        return;
      }
      Map<String, MediaType> content = response.getContent();
      content.forEach((mediaType, media) -> {
        Schema schema = media == null ? null : media.getSchema();
        if (schema != null && schema.get$ref() == null && schema.getTitle() == null) {
          schema.setTitle(content.size() > 1 ? key + " " + mediaType : key);
        }
      });
    });
  }

  /**
   * Propagates {@code additionalProperties: false} from {@code allOf} branches to
   * the composed
   * schema when the composed schema does not declare {@code additionalProperties}
   * itself.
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

  /**
   * Configures {@code oneOf} union templates: enables native Pydantic v2 {@code
   * Field(discriminator=...)} when every branch exposes a required, disjoint
   * {@code Literal[...]}
   * discriminator field matching the OpenAPI mapping, falling back to a plain
   * {@code Union[...]}
   * otherwise.
   */
  void configureDiscriminatedUnions(Map<String, CodegenModel> allModels) {
    for (CodegenModel model : allModels.values()) {
      if (model.oneOf == null || model.oneOf.isEmpty()) {
        continue;
      }
      CodegenDiscriminator disc = model.discriminator;
      if (disc == null || disc.getMappedModels() == null || disc.getMappedModels().isEmpty()) {
        continue;
      }
      Set<String> mappedModelNames = disc.getMappedModels().stream()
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
      CodegenProperty prop = branch.vars.stream().filter(v -> pyFieldName.equals(v.name)).findFirst().orElse(null);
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

  private static final Pattern ANNOTATED_SCALAR_TYPE = Pattern
      .compile("^(Optional\\[)?Annotated\\[(?:str|int), Field\\([^)]*\\)\\](\\])?$");

  /**
   * Upgrades generic Pydantic models to use native {@code Literal[...]} for
   * inline enums and
   * discriminator-mapped enum fields (with defaults when required and
   * single-valued) instead of
   * imperative {@code @field_validator}s.
   */
  void enhanceGenericModels(Map<String, CodegenModel> allModels) {
    // Collect discriminator mappings from all oneOf models: (targetModelName,
    // pyFieldName) -> values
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

      Map<String, Set<String>> modelDiscriminators = discriminatorValuesByModel.getOrDefault(model.classname, Map.of());

      for (CodegenProperty prop : model.vars) {
        // 1a. Inline scalar enums -> Literal[...]
        if (prop.isEnum && !prop.isContainer && !prop.isEnumRef) {
          List<String> literalValues = extractInlineEnumLiterals(prop);
          if (!literalValues.isEmpty() && applyLiteralTyping(prop, literalValues, null)) {
            prop.vendorExtensions.put("x-sap-literal-enum", Boolean.TRUE);
            Set<String> wireValues = literalValues.stream()
                .map(this::unwrapPythonStringLiteral)
                .collect(Collectors.toCollection(LinkedHashSet::new));
            prop.vendorExtensions.put("x-sap-literal-wire-values", wireValues);
          }
        }
        // 1b. Discriminator-mapped $ref enum fields (e.g. DefinitionType ->
        // Literal[DefinitionType.AUTO])
        else if (prop.isEnumRef && modelDiscriminators.containsKey(prop.name)) {
          CodegenModel enumModel = allModels.get(prop.dataType);
          Set<String> mappedWireValues = modelDiscriminators.get(prop.name);
          List<String> enumMemberLiterals = resolveEnumMemberLiterals(enumModel, mappedWireValues);
          if (enumMemberLiterals.size() == mappedWireValues.size()
              && !enumMemberLiterals.isEmpty()
              && applyLiteralTyping(prop, enumMemberLiterals, prop.dataType)) {
            prop.vendorExtensions.put(
                "x-sap-literal-wire-values", new LinkedHashSet<>(mappedWireValues));
          }
        }
      }
    }
  }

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
    List<String> candidates = explicitBaseType != null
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

  private static String operationName(Operation operation) {
    Map<String, Object> extensions = operation.getExtensions();
    Object value = extensions == null ? null : extensions.get(OPERATION_NAME_EXTENSION);
    return value instanceof String ? (String) value : null;
  }

  private static String firstTag(Operation operation) {
    List<String> tags = operation.getTags();
    return tags == null || tags.isEmpty() ? "default" : tags.get(0);
  }
}
