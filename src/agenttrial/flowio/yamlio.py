"""Strict YAML loading: the surprises of YAML 1.1 are errors, not silent changes of meaning."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml


class YamlProblem(Exception):
    """The text is not acceptable YAML for a suite file."""


class _StrictLoader(yaml.SafeLoader):
    """Safe loader: no duplicate keys; only true and false are booleans."""


def _no_duplicates(
    loader: _StrictLoader, node: yaml.MappingNode, deep: bool = False
) -> dict[Any, Any]:
    seen: set[Any] = set()
    for key_node, _ in node.value:
        key = loader.construct_object(key_node, deep=True)
        if key in seen:
            why = f"duplicate key '{key}' (line {key_node.start_mark.line + 1})"
            raise YamlProblem(why)
        seen.add(key)
    return yaml.SafeLoader.construct_mapping(loader, node, deep=deep)


_StrictLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _no_duplicates)
# YAML 1.1 reads yes, no, on, off (and y, n) as booleans. Only true and false are booleans here.
_StrictLoader.yaml_implicit_resolvers = {
    first: [(tag, rx) for tag, rx in rules if tag != "tag:yaml.org,2002:bool"]
    for first, rules in yaml.SafeLoader.yaml_implicit_resolvers.items()
}
_StrictLoader.add_implicit_resolver(
    "tag:yaml.org,2002:bool", re.compile(r"^(?:true|false)$"), list("tf")
)


def load_text(text: str, where: str = "text") -> Any:
    """Parse one YAML document. Raises YamlProblem with a short reason."""
    try:
        has_alias = any(
            isinstance(e, yaml.AliasEvent) for e in yaml.parse(text, Loader=yaml.SafeLoader)
        )
    except yaml.YAMLError as exc:
        raise _problem(where, exc) from exc
    if has_alias:
        why = f"{where}: anchors and aliases are not allowed"
        raise YamlProblem(why)
    loader = _StrictLoader(text)
    try:
        return loader.get_single_data()
    except yaml.YAMLError as exc:
        raise _problem(where, exc) from exc
    except YamlProblem as exc:
        why = f"{where}: {exc}"
        raise YamlProblem(why) from exc
    finally:
        loader.dispose()


def _problem(where: str, exc: yaml.YAMLError) -> YamlProblem:
    mark = getattr(exc, "problem_mark", None)
    line = f" (line {mark.line + 1})" if mark else ""
    return YamlProblem(f"{where}: {getattr(exc, 'problem', None) or exc}{line}")


def load_file(path: Path, where: str) -> Any:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        why = f"{where}: cannot read as UTF-8 text ({type(exc).__name__})"
        raise YamlProblem(why) from exc
    return load_text(text, where)
