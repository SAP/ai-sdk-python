"""Tests for the shared base models in `_base_model`.

- At runtime, both `DefaultBaseModel` and `NoAdditionalPropertiesBaseModel` keep unknown fields
  (``extra="allow"``), at every nesting depth and for every validation path.
- `NoAdditionalPropertiesBaseModel` only differs for static type checkers, which see
  ``extra="forbid"`` (not testable at runtime).
"""

import unittest
from typing import Optional

from pydantic import TypeAdapter, ValidationError

from gen_ai_hub._base_model import DefaultBaseModel, NoAdditionalPropertiesBaseModel


class Nested(NoAdditionalPropertiesBaseModel):
    value: int


class Open(DefaultBaseModel):
    key: Optional[str] = None


class Example(NoAdditionalPropertiesBaseModel):
    name: str
    count: Optional[int] = None
    nested: Optional[Nested] = None
    items: Optional[list[Nested]] = None
    open: Optional[Open] = None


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
            {"name": "a", "surprise": "kept", "nested": {"value": 1, "deep": True}},
        )

    def test_declared_fields_are_still_validated(self):
        with self.assertRaises(ValidationError):
            Example.model_validate({"name": "a", "count": "not-an-int"})
