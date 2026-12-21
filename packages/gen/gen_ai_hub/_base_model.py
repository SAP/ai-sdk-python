"""
Shared Pydantic base models for all `gen_ai_hub` models.

At runtime, `DefaultBaseModel` and `NoAdditionalPropertiesBaseModel` use `extra="allow"`,
meaning unknown fields are kept during validation.

`NoAdditionalPropertiesBaseModel` sets `extra="forbid"` during type checking (but not at runtime)
and should be used for models with schemas with `additionalProperties: false`.

`ModelDumpMixin` can be mixed in alongside a base model for models whose `model_dump()`
should default to `by_alias=True` and `exclude_none=True`.
"""

from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict


class DefaultBaseModel(BaseModel):
    """
    Abstract base model that extends Pydantic's BaseModel.

    - `extra="allow"` keeps unknown fields, since the API may add new
      attributes to its responses.
    """

    model_config = ConfigDict(extra="allow", frozen=False)


class ModelDumpMixin(BaseModel):
    """
    Mixin that overrides `model_dump` to default `by_alias=True` and `exclude_none=True`.

    - `exclude_none=True` ensures optional fields that were not provided are
      omitted from the payload instead of being serialized as None.
    - `by_alias=True` guarantees aliases are used during serialization, which is
      required because some API field names conflict with Pydantic's built-ins.
    """

    def model_dump(self, **kwargs):
        """Dumps the model to a dictionary with default settings."""
        kwargs.setdefault("by_alias", True)
        kwargs.setdefault("exclude_none", True)
        return super().model_dump(**kwargs)


if TYPE_CHECKING:

    class NoAdditionalPropertiesBaseModel(DefaultBaseModel):
        """Static view of `NoAdditionalPropertiesBaseModel`."""

        model_config = ConfigDict(extra="forbid")

else:

    class NoAdditionalPropertiesBaseModel(DefaultBaseModel):
        """
        Base model for schemas with `additionalProperties: false`.

        Behaves like `DefaultBaseModel` at runtime (unknown fields are kept), but static
        type checkers treat its constructor as strict, flagging unknown keyword arguments.
        """
