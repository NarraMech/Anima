import pytest

from anima.core.values import freeze_value


def test_freezes_nested_mappings_and_sequences() -> None:
    frozen = freeze_value({"a": [1, {"b": 2}], "c": (3, 4)})

    assert frozen["a"] == (1, {"b": 2})
    assert frozen["c"] == (3, 4)
    with pytest.raises(TypeError):
        frozen["a"][1]["b"] = 3  # type: ignore[index]
    with pytest.raises(TypeError):
        frozen["a"][0] = 9  # type: ignore[index]
    with pytest.raises(TypeError):
        frozen["new"] = 1  # type: ignore[index]


def test_freezes_sets() -> None:
    assert freeze_value({1, 2}) == frozenset({1, 2})
    assert freeze_value(frozenset({"a", "b"})) == frozenset({"a", "b"})


def test_requires_string_mapping_keys() -> None:
    with pytest.raises(TypeError):
        freeze_value({1: "value"})


def test_rejects_unsupported_objects() -> None:
    with pytest.raises(TypeError):
        freeze_value(object())


def test_rejects_cycles() -> None:
    values: list[object] = []
    values.append(values)
    with pytest.raises(ValueError):
        freeze_value(values)

    mapping: dict[str, object] = {}
    mapping["self"] = mapping
    with pytest.raises(ValueError):
        freeze_value(mapping)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_rejects_non_finite_floats(value: float) -> None:
    with pytest.raises(ValueError):
        freeze_value(value)
