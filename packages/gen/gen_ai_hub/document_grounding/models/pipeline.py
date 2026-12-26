"""Pydantic models for Pipeline API.

This module defines data models for the Pipeline API, which manages document
vectorization pipelines from various data sources (Microsoft SharePoint, AWS S3, SFTP).

Model categories:
    - Pipeline configuration models (create/get requests and responses)
    - Pipeline execution models (tracking pipeline runs)
    - Document models (tracking document processing status)
    - Search and metadata models (filtering pipelines by metadata)
    - Trigger models (manual pipeline execution)

All models use Pydantic for validation and serialization.
"""

from typing import List, Optional, Union, Annotated, Literal
from pydantic import Field
from datetime import datetime
from enum import Enum

from gen_ai_hub._base_model import DefaultBaseModel

# --- Models for Pipeline API ---


class MetaData(DefaultBaseModel):
    destination: str


class SharePointSite(DefaultBaseModel):
    name: str
    includePaths: Optional[List[str]] = None


class SharePointConfig(DefaultBaseModel):
    site: SharePointSite


class MSSharePointConfiguration(DefaultBaseModel):
    destination: str
    sharePoint: SharePointConfig


class CommonConfiguration(DefaultBaseModel):
    destination: str


class MSSharePointPipelineCreateRequest(DefaultBaseModel):
    type: Literal["MSSharePoint"] = "MSSharePoint"
    configuration: MSSharePointConfiguration
    metadata: Optional[MetaData] = None


class S3PipelineCreateRequest(DefaultBaseModel):
    type: Literal["S3"] = "S3"
    configuration: CommonConfiguration
    metadata: Optional[MetaData] = None


class SFTPPipelineCreateRequest(DefaultBaseModel):
    type: Literal["SFTP"] = "SFTP"
    configuration: CommonConfiguration
    metadata: Optional[MetaData] = None


CreatePipelineRequest = Union[
    MSSharePointPipelineCreateRequest,
    S3PipelineCreateRequest,
    SFTPPipelineCreateRequest,
]


class PipelineIdResponse(DefaultBaseModel):
    pipelineId: str


class BasePipelineResponse(DefaultBaseModel):
    id: str
    type: str
    metadata: Optional[MetaData] = None


class MSSharePointConfigurationGetResponse(DefaultBaseModel):
    destination: str
    sharePoint: SharePointConfig


class MSSharePointPipelineGetResponse(BasePipelineResponse):
    type: Literal["MSSharePoint"] = "MSSharePoint"
    configuration: MSSharePointConfigurationGetResponse


class S3PipelineGetResponse(BasePipelineResponse):
    type: Literal["S3"] = "S3"
    configuration: CommonConfiguration


class SFTPPipelineGetResponse(BasePipelineResponse):
    type: Literal["SFTP"] = "SFTP"
    configuration: CommonConfiguration


GetPipelineResponse = Annotated[
    MSSharePointPipelineGetResponse | S3PipelineGetResponse | SFTPPipelineGetResponse,
    Field(discriminator="type"),
]


class GetPipelinesResponse(DefaultBaseModel):
    count: Optional[int]
    resources: List[GetPipelineResponse]


class GetPipelineStatusResponse(DefaultBaseModel):
    lastStarted: Optional[str]
    status: Optional[str]


# --- Search ---


class DataRepositoryMetadataItem(DefaultBaseModel):
    key: str
    value: List[str]


class SearchPipelineRequest(DefaultBaseModel):
    dataRepositoryMetadata: List[DataRepositoryMetadataItem]


class SearchPipelineData(DefaultBaseModel):
    pipelineId: str


class SearchPipelinesResponse(DefaultBaseModel):
    count: Optional[int]
    resources: List[SearchPipelineData]


# --- Executions (Pipeline Runs) ---


class PipelineExecutionStatus(str, Enum):
    NEW = "NEW"
    UNKNOWN = "UNKNOWN"
    INPROGRESS = "INPROGRESS"
    FINISHED = "FINISHED"
    FINISHED_WITH_ERRORS = "FINISHEDWITHERRORS"
    TIMEOUT = "TIMEOUT"


class PipelineExecution(DefaultBaseModel):
    id: str
    status: Optional[PipelineExecutionStatus] = None
    createdAt: Optional[datetime] = None
    modifiedAt: Optional[datetime] = None


class GetPipelineExecutionsResponse(DefaultBaseModel):
    count: Optional[int]
    resources: List[PipelineExecution]


# --- Documents ---


class DocumentStatus(str, Enum):
    TO_BE_PROCESSED = "TO_BE_PROCESSED"
    INDEXED = "INDEXED"
    REINDEXED = "REINDEXED"
    DEINDEXED = "DEINDEXED"
    FAILED = "FAILED"
    FAILED_TO_BE_RETRIED = "FAILED_TO_BE_RETRIED"
    TO_BE_SCHEDULED = "TO_BE_SCHEDULED"


class Document(DefaultBaseModel):
    id: str
    status: Optional[DocumentStatus] = None
    viewLocation: Optional[str] = None
    downloadLocation: Optional[str] = None
    absoluteUrl: Optional[str] = None
    title: Optional[str] = None
    metadataId: Optional[str] = None
    createdTimestamp: Optional[datetime] = None
    lastUpdatedTimestamp: Optional[datetime] = None


class DocumentsStatusResponse(DefaultBaseModel):
    count: Optional[int]
    resources: List[Document]


# --- Trigger ---


class ManualPipelineTrigger(DefaultBaseModel):
    pipelineId: str
    metadataOnly: Optional[bool] = None
