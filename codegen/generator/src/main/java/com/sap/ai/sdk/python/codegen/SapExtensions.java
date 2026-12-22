package com.sap.ai.sdk.python.codegen;

/** Keys of the SAP Cloud SDK vendor extensions understood by {@link SapPythonCodegen}. */
final class SapExtensions {

  private SapExtensions() {}

  /**
   * Overrides the generated method name of an operation (takes precedence over {@code
   * operationId}).
   */
  static final String OPERATION_NAME = "x-sap-cloud-sdk-operation-name";
}
