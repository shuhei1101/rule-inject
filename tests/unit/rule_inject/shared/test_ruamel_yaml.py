"""shared/ruamel_yaml.py の単体テスト。"""

from __future__ import annotations

from typing import cast

import pytest
from ruamel.yaml.comments import CommentedMap, CommentedSeq
from ruamel.yaml.error import YAMLError


def test_load_yaml_when_safe() -> None:
    """safe で読み込むと dict と list になる（正常系）。"""
    from rule_inject.shared.ruamel_yaml import YamlFormat, load_yaml

    # 準備
    text = "a: [1, 2]\n"
    # 実行
    result = load_yaml(text, YamlFormat(typ="safe"))
    # 検証
    assert type(result) is dict
    assert result == {"a": [1, 2]}


def test_load_yaml_when_invalid() -> None:
    """YAML として解析できない（異常系）。"""
    from rule_inject.shared.ruamel_yaml import YamlFormat, load_yaml

    # 準備
    text = "a: [\n"
    # 実行・検証
    with pytest.raises(YAMLError):
        load_yaml(text, YamlFormat())


def test_dump_yaml_round_trip() -> None:
    """round-trip で読み込んだ値をそのまま書き込むと元の内容に戻る（正常系）。"""
    from rule_inject.shared.ruamel_yaml import YamlFormat, dump_yaml, load_yaml

    # 準備
    text = (
        "# ルールの索引\n"
        "default_on: [write]  # 既定\n"
        "rules:\n"
        "- rule: 'python.md'\n"
        '  paths: ["**/*.py", "**/*.pyi"]\n'
    )
    yaml_format = YamlFormat(preserve_quotes=True)
    # 実行
    result = dump_yaml(load_yaml(text, yaml_format), yaml_format)
    # 検証
    assert result == text


def test_dump_yaml_when_block_style() -> None:
    """設定した字下げとブロック形式で書き込む（正常系）。"""
    from rule_inject.shared.ruamel_yaml import YamlFormat, YamlIndent, dump_yaml

    # 準備
    data = {"rules": [{"rule": "a.md", "paths": ["x"]}]}
    yaml_format = YamlFormat(
        typ="safe", indent=YamlIndent(mapping=2, sequence=4, offset=2), block_style=True
    )
    # 実行
    result = dump_yaml(data, yaml_format)
    # 検証
    assert result == "rules:\n  - paths:\n      - x\n    rule: a.md\n"


def test_guess_indent() -> None:
    """字下げを推定する（正常系）。"""
    from rule_inject.shared.ruamel_yaml import guess_indent

    # 準備
    text = "rules:\n  - rule: a.md\n    paths: [x]\n"
    # 実行
    result = guess_indent(text)
    # 検証
    assert result == (4, 2)


def test_set_flow_style() -> None:
    """1 行のフロー形式で書き込む（正常系）。"""
    from rule_inject.shared.ruamel_yaml import YamlFormat, dump_yaml, set_flow_style

    # 準備
    node = CommentedSeq(["a", "b"])
    document = CommentedMap()
    document["k"] = node
    # 実行
    set_flow_style(node)
    # 検証
    assert dump_yaml(document, YamlFormat()) == "k: [a, b]\n"


def test_set_block_style() -> None:
    """フロー形式で読み込んだリストをブロック形式で書き込む（正常系）。"""
    from rule_inject.shared.ruamel_yaml import (
        YamlFormat,
        dump_yaml,
        load_yaml,
        set_block_style,
    )

    # 準備
    yaml_format = YamlFormat()
    document = load_yaml("k: []\n", yaml_format)
    assert isinstance(document, CommentedMap)
    node = cast("object", document["k"])
    assert isinstance(node, CommentedSeq)
    # 実行
    set_block_style(node)
    cast("list[str]", node).append("a")
    # 検証
    assert dump_yaml(document, yaml_format) == "k:\n- a\n"


def test_key_line() -> None:
    """キーの行番号を返却する（正常系）。"""
    from rule_inject.shared.ruamel_yaml import YamlFormat, key_line, load_yaml

    # 準備
    document = load_yaml("# c\na: 1\nrules:\n  - x\n", YamlFormat())
    assert isinstance(document, CommentedMap)
    # 実行
    result = key_line(document, "rules")
    # 検証
    assert result == 2


def test_item_line() -> None:
    """要素の行番号を返却する（正常系）。"""
    from rule_inject.shared.ruamel_yaml import YamlFormat, item_line, load_yaml

    # 準備
    document = load_yaml("rules:\n  - a\n  # c\n  - b\n", YamlFormat())
    assert isinstance(document, CommentedMap)
    rules = cast("object", document["rules"])
    assert isinstance(rules, CommentedSeq)
    # 実行
    result = item_line(rules, 1)
    # 検証
    assert result == 3


def test_insert_key() -> None:
    """指定した位置へ挿入する（正常系）。"""
    from rule_inject.shared.ruamel_yaml import YamlFormat, dump_yaml, insert_key, load_yaml

    # 準備
    yaml_format = YamlFormat()
    document = load_yaml("a: 1\nc: 3\n", yaml_format)
    assert isinstance(document, CommentedMap)
    # 実行
    insert_key(document, 1, "b", 2)
    # 検証
    assert dump_yaml(document, yaml_format) == "a: 1\nb: 2\nc: 3\n"
