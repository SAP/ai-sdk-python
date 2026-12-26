"""Tests for the shared base models in `_base_model`.

- At runtime, both `DefaultBaseModel` and `NoAdditionalPropertiesBaseModel` keep unknown fields
  (``extra="allow"``), at every nesting depth and for every validation path.
- `NoAdditionalPropertiesBaseModel` only differs for static type checkers, which see
  ``extra="forbid"`` (not testable at runtime).
"""

import unittest
from typing import Optional

from pydantic import Field, TypeAdapter, ValidationError

from gen_ai_hub._base_model import (
    DefaultBaseModel,
    ModelDumpMixin,
    NoAdditionalPropertiesBaseModel,
)


class Nested(NoAdditionalPropertiesBaseModel):
    value: int


class Open(DefaultBaseModel):
    key: Optional[str] = None
    type_: str = Field(default="open", alias="type")


class Example(NoAdditionalPropertiesBaseModel):
    name: str
    count: Optional[int] = None
    nested: Optional[Nested] = None
    items: Optional[list[Nested]] = None
    open: Optional[Open] = None


class StrictWithDumpMixin(ModelDumpMixin, NoAdditionalPropertiesBaseModel):
    type_: str = Field(default="strict", alias="type")
    optional: Optional[str] = None
    nested: Optional[Nested] = None


class OpenWithDumpMixin(ModelDumpMixin, DefaultBaseModel):
    type_: str = Field(default="open", alias="type")
    optional: Optional[str] = None


class TestExtraFieldsAllowedAtRuntime(unittest.TestCase):
    """Unknown fields are kept instead of raising validation errors."""

    def test_model_validate_keeps_top_level_extra(self):
        response = Example.model_validate({"name": "a", "surprise": "kept"})
        self.assertEqual(response.model_extra, {"surprise": "kept"})

    def test_model_validate_keeps_nested_extra(self):
        response = Example.model_validate(
            {
                "name": "a",
                "nested": {"value": 1, "deep": True},
                "items": [{"value": 2, "deeper": "x"}],
                "open": {"key": "k", "other": 1},
            }
        )
        self.assertEqual(response.nested.model_extra, {"deep": True})
        self.assertEqual(response.items[0].model_extra, {"deeper": "x"})
        self.assertEqual(response.open.model_extra, {"other": 1})

    def test_model_validate_json_keeps_nested_extra(self):
        response = Example.model_validate_json(
            '{"name": "a", "nested": {"value": 1, "deep": true}}'
        )
        self.assertEqual(response.nested.model_extra, {"deep": True})

    def test_init_keeps_extra(self):
        example = Example(name="a", nested={"value": 1, "deep": True}, surprise=1)
        self.assertEqual(example.model_extra, {"surprise": 1})
        self.assertEqual(example.nested.model_extra, {"deep": True})

    def test_type_adapter_keeps_extra(self):
        result = TypeAdapter(list[Example]).validate_python(
            [{"name": "a", "surprise": "kept"}]
        )
        self.assertEqual(result[0].model_extra, {"surprise": "kept"})

    def test_model_dump_includes_extra(self):
        response = Example.model_validate(
            {"name": "a", "surprise": "kept", "nested": {"value": 1, "deep": True}}
        )
        self.assertEqual(
            response.model_dump(),
            {
                "name": "a",
                "count": None,
                "nested": {"value": 1, "deep": True},
                "items": None,
                "open": None,
                "surprise": "kept",
            },
        )

    def test_model_dump_uses_standard_pydantic_defaults(self):
        model = Open()
        self.assertEqual(model.model_dump(), {"key": None, "type_": "open"})

    def test_declared_fields_are_still_validated(self):
        with self.assertRaises(ValidationError):
            Example.model_validate({"name": "a", "count": "not-an-int"})


class TestModelDumpMixin(unittest.TestCase):
    """Mixin defaults model_dump to by_alias=True and exclude_none=True while preserving extra='allow'."""

    def test_strict_with_mixin_defaults_by_alias_and_exclude_none(self):
        model = StrictWithDumpMixin()
        self.assertEqual(model.model_dump(), {"type": "strict"})

    def test_open_with_mixin_defaults_by_alias_and_exclude_none(self):
        model = OpenWithDumpMixin()
        self.assertEqual(model.model_dump(), {"type": "open"})

    def test_mixin_defaults_can_be_overridden(self):
        model = StrictWithDumpMixin()
        self.assertEqual(
            model.model_dump(by_alias=False, exclude_none=False),
            {"type_": "strict", "optional": None, "nested": None},
        )

    def test_mixin_keeps_extra_fields_at_runtime(self):
        strict_model = StrictWithDumpMixin.model_validate(
            {"surprise": "kept", "nested": {"value": 1, "deep": True}}
        )
        self.assertEqual(strict_model.model_extra, {"surprise": "kept"})
        self.assertEqual(
            strict_model.model_dump(),
            {
                "type": "strict",
                "nested": {"value": 1, "deep": True},
                "surprise": "kept",
            },
        )

        open_model = OpenWithDumpMixin.model_validate({"extra_param": 42})
        self.assertEqual(open_model.model_extra, {"extra_param": 42})
        self.assertEqual(open_model.model_dump(), {"type": "open", "extra_param": 42})
