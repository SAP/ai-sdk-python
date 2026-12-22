"""Tests for the generated Context Registry client and native Pydantic v2 models."""

import json
import typing

import httpx
import pytest
import respx
from pydantic import TypeAdapter, ValidationError

from sap_ai_sdk_context_registry import (
    ApiClient,
    ApiException,
    Configuration,
    DataDestinationsApi,
    ScenarioConfigurationManagerApi,
    TabularArtifactsApi,
    models,
)

HOST = "https://ai.example.com/v2/tcr"
RESOURCE_GROUP = "default"
LIST_RESPONSE = {"count": 0, "resources": []}
S3_DESTINATION_WIRE = {
    "name": "my-s3",
    "type": "S3",
    "adapterType": "File",
    "status": "ACTIVE",
    "createdAt": "2024-02-15T12:45:00Z",
    "updatedAt": "2024-02-15T12:45:00Z",
}
HDL_DESTINATION_WIRE = {
    "name": "my-hdl",
    "type": "HDL",
    "adapterType": "File",
    "status": "ACTIVE",
    "subjectPatterns": ["CN=client"],
    "createdAt": "2024-02-15T12:45:00Z",
    "updatedAt": "2024-02-15T12:45:00Z",
}


def test_default_host_comes_from_spec_servers():
    assert (
        Configuration().host
        == "https://api.ai.prod.eu-central-1.aws.ml.hana.ondemand.com/v2/tcr"
    )


def test_operation_names_from_vendor_extension():
    assert hasattr(DataDestinationsApi, "get_all_data_destinations")
    assert hasattr(DataDestinationsApi, "get_all_data_destinations_sync")
    assert not hasattr(
        DataDestinationsApi,
        "controllers_data_destination_v1_endpoints_list_data_destinations",
    )


def test_all_model_classes_resolve_type_hints():
    for name in dir(models):
        obj = getattr(models, name)
        if isinstance(obj, type):
            typing.get_type_hints(obj)


@respx.mock
def test_sync_request():
    route = respx.get(f"{HOST}/dataDestinations").mock(
        return_value=httpx.Response(200, json=LIST_RESPONSE)
    )
    api = DataDestinationsApi(ApiClient(Configuration(host=HOST)))

    result = api.get_all_data_destinations_sync(ai_resource_group=RESOURCE_GROUP, top=5)

    assert result.count == 0
    assert result.resources == []
    request = route.calls.last.request
    assert request.headers["AI-Resource-Group"] == RESOURCE_GROUP
    assert request.url.params["$top"] == "5"


@pytest.mark.asyncio
@respx.mock
async def test_async_request():
    respx.get(f"{HOST}/dataDestinations").mock(
        return_value=httpx.Response(200, json=LIST_RESPONSE)
    )
    async with ApiClient(Configuration(host=HOST)) as client:
        result = await DataDestinationsApi(client).get_all_data_destinations(
            ai_resource_group=RESOURCE_GROUP
        )

    assert result.count == 0


@respx.mock
def test_oneof_response_returns_concrete_model_directly():
    respx.get(f"{HOST}/dataDestinations/my-s3").mock(
        return_value=httpx.Response(200, json=S3_DESTINATION_WIRE)
    )
    respx.get(f"{HOST}/dataDestinations").mock(
        return_value=httpx.Response(
            200,
            json={"count": 2, "resources": [S3_DESTINATION_WIRE, HDL_DESTINATION_WIRE]},
        )
    )
    api = DataDestinationsApi(ApiClient(Configuration(host=HOST)))

    dest = api.get_data_destination_by_name_sync(
        ai_resource_group=RESOURCE_GROUP, data_destination_name="my-s3"
    )
    assert isinstance(dest, models.ObjectStoreDataDestinationGetResponse)
    assert dest.name == "my-s3"
    assert dest.status == models.DataDestinationStatus.ACTIVE

    listed = api.get_all_data_destinations_sync(ai_resource_group=RESOURCE_GROUP)
    assert isinstance(listed.resources[0], models.ObjectStoreDataDestinationGetResponse)
    assert isinstance(listed.resources[1], models.HDLDataDestinationGetResponse)
    assert listed.resources[1].subject_patterns == ["CN=client"]

    # Native model_dump() / model_dump_json() produce clean wire-shaped data without wrappers.
    dumped = listed.model_dump(mode="json", by_alias=True, exclude_none=True)
    assert dumped["resources"][0]["name"] == "my-s3"
    assert dumped["resources"][1]["subjectPatterns"] == ["CN=client"]
    assert "actual_instance" not in json.dumps(dumped)
    assert "additional_properties" not in json.dumps(dumped)
    round_tripped = models.GetDataDestinations.model_validate_json(
        listed.model_dump_json()
    )
    assert round_tripped == listed


@respx.mock
def test_oneof_request_accepts_concrete_model_and_dict():
    route = respx.put(f"{HOST}/dataDestinations/my-s3").mock(
        return_value=httpx.Response(202, json={"name": "my-s3"})
    )
    api = DataDestinationsApi(ApiClient(Configuration(host=HOST)))

    # Single-value discriminator defaults mean `type="S3"` can be omitted.
    req = models.S3DataDestinationCreateRequest(
        config=models.S3ConnectionConfig(
            bucket="b",
            region="eu-central-1",
            access_key_id="key",
            secret_access_key="secret",
        )
    )
    assert req.type == "S3"
    api.create_update_data_destination_sync(
        ai_resource_group=RESOURCE_GROUP,
        data_destination_name="my-s3",
        create_data_destination=req,
    )
    body = json.loads(route.calls.last.request.content)
    assert body["type"] == "S3"
    assert body["adapterType"] == "File"
    assert body["config"]["bucket"] == "b"

    # Raw dict input is also validated and serialized properly (never silently dropped).
    api.create_update_data_destination_sync(
        ai_resource_group=RESOURCE_GROUP,
        data_destination_name="my-s3",
        create_data_destination={
            "type": "S3",
            "config": {
                "bucket": "b2",
                "region": "eu-central-1",
                "access_key_id": "key",
                "secret_access_key": "secret",
            },
        },
    )
    body2 = json.loads(route.calls.last.request.content)
    assert body2["config"]["bucket"] == "b2"


def test_csn_definition_discriminates_camel_and_snake_case_and_rejects_invalid():
    ta = TypeAdapter(models.CSNDefinition)

    auto_from_wire = ta.validate_python({"definitionType": "AUTO"})
    assert isinstance(auto_from_wire, models.AutoDefinition)

    auto_from_snake = ta.validate_python({"definition_type": "AUTO"})
    assert isinstance(auto_from_snake, models.AutoDefinition)

    doc = ta.validate_python(
        {"definitionType": "DOCUMENT", "document": {"definitions": {}}}
    )
    assert isinstance(doc, models.DocumentDefinition)

    # Malformed DOCUMENT missing `document` must fail, not fall through to AutoDefinition.
    with pytest.raises(ValidationError):
        ta.validate_python({"definitionType": "DOCUMENT"})

    # Discriminator-narrowed $ref enums provide defaults and reject mismatched values directly.
    assert models.AutoDefinition().definition_type == models.DefinitionType.AUTO
    with pytest.raises(ValidationError):
        models.AutoDefinition(definition_type=models.DefinitionType.DOCUMENT)


def test_literal_enums_and_field_validation_appear_in_json_schema_and_validate():
    s3_schema = models.S3DataDestinationCreateRequest.model_json_schema()
    assert s3_schema["properties"]["type"]["const"] == "S3"
    assert s3_schema["properties"]["type"]["default"] == "S3"

    ta_schema = models.CreateTARequest.model_json_schema()
    assert ta_schema["properties"]["type"]["enum"] == ["CSV", "PARQUET", "DELTA"]

    auto_schema = models.AutoDefinition.model_json_schema()
    assert auto_schema["properties"]["definitionType"]["const"] == "AUTO"

    # Field descriptions and examples populate Pydantic metadata and JSON Schema.
    assert (
        models.GCSConnectionConfig.model_fields["bucket"].description
        == "GCS bucket name"
    )
    assert (
        models.GCSConnectionConfig.model_json_schema()["properties"]["bucket"][
            "description"
        ]
        == "GCS bucket name"
    )
    assert (
        models.DetailsErrorResponse.model_json_schema()["properties"]["code"][
            "description"
        ]
        == "Descriptive error code (not http status code)"
    )
    assert models.Label.model_json_schema()["properties"]["key"]["examples"] == [
        "ext.ai.sap.com/environment"
    ]

    create_dest_schema = TypeAdapter(models.CreateDataDestination).json_schema()
    assert create_dest_schema["discriminator"]["propertyName"] == "type"
    assert set(create_dest_schema["discriminator"]["mapping"]) == {
        "AZURE",
        "DELTA_SHARING",
        "GCS",
        "HDL",
        "S3",
    }

    csn_schema = TypeAdapter(models.CSNDefinition).json_schema()
    assert csn_schema["discriminator"]["propertyName"] == "definitionType"
    assert set(csn_schema["discriminator"]["mapping"]) == {
        "AUTO",
        "DOCUMENT",
        "REFERENCE",
    }

    with pytest.raises(ValidationError):
        models.CreateTARequest(
            data_destination_name="my-s3",
            type="CSV",
            path="missing-leading-slash.csv",
            csn_metadata=models.CreateTARequestCsnMetadata(
                definition=models.AutoDefinition()
            ),
        )
    with pytest.raises(ValidationError):
        models.Label(key="invalid-prefix/env", value="prod")


def test_anyof_patch_config_and_extra_field_rules():
    patch = models.PatchDataDestination.model_validate(
        {"config": {"sas_token": "my-sas"}}
    )
    assert isinstance(patch.config, models.AzurePatchConfig)
    assert patch.config.sas_token == "my-sas"
    assert patch.model_dump(by_alias=True, exclude_none=True) == {
        "config": {"sas_token": "my-sas"}
    }

    # allOf propagated additionalProperties: false to S3ConnectionConfig.
    with pytest.raises(ValidationError):
        models.S3ConnectionConfig(
            bucket="b",
            region="r",
            access_key_id="k",
            secret_access_key="s",
            unexpected="nope",
        )

    # Response models keep extra="allow" for forward compatibility and dump extras at top level.
    dest = TypeAdapter(models.GetDataDestination).validate_python(
        {**S3_DESTINATION_WIRE, "futureField": 42}
    )
    assert dest.model_extra == {"futureField": 42}
    assert dest.model_dump(by_alias=True)["futureField"] == 42


@respx.mock
def test_patch_scenario_enforces_min_properties_and_preserves_explicit_null():
    with pytest.raises(ValidationError):
        models.PatchScenarioConfiguration()

    route = respx.patch(f"{HOST}/scenarioConfigurations/my-scenario").mock(
        return_value=httpx.Response(204)
    )
    api = ScenarioConfigurationManagerApi(ApiClient(Configuration(host=HOST)))

    api.patch_scenario_configuration_by_name_sync(
        ai_resource_group=RESOURCE_GROUP,
        scenario_configuration_name="my-scenario",
        patch_scenario_configuration=models.PatchScenarioConfiguration(
            description=None
        ),
    )
    assert json.loads(route.calls.last.request.content) == {"description": None}


@respx.mock
def test_error_responses_deserialize_as_error_response():
    respx.get(f"{HOST}/tabularArtifacts/missing").mock(
        return_value=httpx.Response(
            404,
            json={
                "error": {
                    "code": "NOT_FOUND",
                    "message": "Artifact not found",
                    "requestId": "req-1",
                }
            },
        )
    )
    api = TabularArtifactsApi(ApiClient(Configuration(host=HOST)))

    with pytest.raises(ApiException) as exc_info:
        api.get_tabular_artifact_by_name_sync(
            ai_resource_group=RESOURCE_GROUP, tabular_artifact_name="missing"
        )

    assert isinstance(exc_info.value.data, models.ErrorResponse)
    assert exc_info.value.data.error is not None
    assert exc_info.value.data.error.code == "NOT_FOUND"
    assert exc_info.value.data.error.request_id == "req-1"
    assert not hasattr(models, "GetAllDataDestinations400Response")
