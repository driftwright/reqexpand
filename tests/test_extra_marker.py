import pytest
from packaging.markers import Marker

from reqexpand import expand_requirements
from reqexpand.extra_marker import resolve_extra


def expand(parent, extras):
    return expand_requirements([parent], extras, name="my-app")


def test_own_extra_clause_is_dropped():
    assert expand("my-app[a]", {"a": ["x; extra == 'a'"]}) == ["x"]


def test_extra_name_is_compared_normalized():
    assert expand("my-app[Foo_Bar]", {"foo-bar": ["x; extra == 'foo.bar'"]}) == ["x"]


def test_other_extra_means_the_dependency_is_not_wanted():
    assert expand("my-app[a]", {"a": ["x; extra == 'b'", "y"]}) == ["y"]


def test_not_equal_to_own_extra_never_holds():
    assert expand("my-app[a]", {"a": ["x; extra != 'a'"]}) == []


def test_other_conditions_survive_next_to_the_extra_clause():
    result = expand("my-app[a]", {"a": ["x; extra == 'a' and os_name == 'nt'"]})
    assert result == ['x; os_name == "nt"']


def test_or_with_own_extra_is_always_true():
    result = expand("my-app[a]", {"a": ["x; sys_platform == 'win32' or extra == 'a'"]})
    assert result == ["x"]


def test_or_with_other_extra_keeps_the_rest():
    result = expand("my-app[a]", {"a": ["x; extra == 'b' or os_name == 'nt'"]})
    assert result == ['x; os_name == "nt"']


def test_reversed_comparison_and_groups():
    marker = "(python_version < '3.9' or extra == 'a') and 'a' == extra and os_name != 'nt'"
    assert expand("my-app[a]", {"a": [f"x; {marker}"]}) == ['x; os_name != "nt"']


def test_parent_marker_is_still_combined():
    result = expand("my-app[a]; os_name == 'nt'", {"a": ["x; extra == 'a'"]})
    assert result == ['x; os_name == "nt"']


def test_nested_extras_settle_each_level_for_its_own_extra():
    extras = {"a": ["my-app[b]; extra == 'a'"], "b": ["x; extra == 'b'", "y; extra == 'a'"]}
    assert expand("my-app[a]", extras) == ["x"]


def test_expanded_requirement_applies_without_any_extra():
    (item,) = expand("my-app[a]", {"a": ["x; extra == 'a' and os_name == 'nt'"]})
    marker = Marker(item.split("; ", 1)[1])
    assert marker.evaluate({"extra": "", "os_name": "nt"}) is True


def test_values_with_double_quotes_are_kept():
    marker = Marker("""platform_version == 'say "hi"' and extra == 'a'""")
    assert str(resolve_extra(marker, "a")) == """platform_version == 'say "hi"'"""


@pytest.mark.parametrize("text", ["os_name == 'nt'", "python_version >= '3.10'"])
def test_marker_without_extra_is_unchanged(text):
    marker = Marker(text)
    assert resolve_extra(marker, "a") is marker
    assert resolve_extra(None, "a") is None
