"""標準入力の手順書の YAML 1 件を、テンプレートのセクション順の Markdown にして標準出力へ出力する。

Usage:
# 手順書 1 件を Markdown にする
uv run --frozen python scripts/guide_markdown.py < docs/guide/導入/guide-setup-install.yaml
"""

from __future__ import annotations

import argparse
import sys
import traceback
from collections.abc import Mapping, Sequence
from typing import cast

from ruamel.yaml.error import YAMLError

from rule_inject.shared.ruamel_yaml import YamlFormat, load_yaml

# 手順書のキーと、セクションの見出しの対応。並びがセクションの並びになる
SECTION_TITLES = {
    "mechanism": "仕組み",
    "prerequisites": "前提",
    "steps": "手順",
    "tips": "Tips",
    "troubleshooting": "トラブルシューティング",
    "related": "関連",
}
# 前提の表のキーと列名の対応
PREREQUISITE_COLUMNS = {"item": "項目", "description": "説明"}
# トラブルシューティングの表のキーと列名の対応
TROUBLESHOOTING_COLUMNS = {"problem": "問題", "solution": "対処"}

# 終了コード
_EXIT_OK = 0
_EXIT_INPUT_ERROR = 2
_EXIT_UNEXPECTED = 3

# 値が無いセルに出力する文字
_EMPTY_CELL = "-"


class GuideDocumentError(Exception):
    """手順書の YAML が、Markdown にできる構造でないことを表す例外。"""


def _required_text(mapping: Mapping[str, object], key: str, label: str) -> str:
    """必須の文字列を取り出す。無いか空なら入力の誤りにする。"""
    value = mapping.get(key)
    if not isinstance(value, str) or not value:
        msg = f"手順書に {label} がありません"
        raise GuideDocumentError(msg)
    return value.rstrip("\n")


def _rows(document: Mapping[str, object], key: str) -> Sequence[Mapping[str, object]]:
    """リストのキーの値を取り出す。無いキーは 0 件にする。"""
    return cast("Sequence[Mapping[str, object]]", document.get(key) or [])


def render_table(rows: Sequence[Mapping[str, object]], columns: Mapping[str, str]) -> str:
    """マップのリストを、指定した列の mdmark の表にする。"""
    # 列名の行と区切りの行
    lines = [
        f"| {' | '.join(columns.values())} |",
        f"| {' | '.join('---' for _ in columns)} |",
    ]
    for row in rows:
        # 表の行を壊す `|` と改行を置き換える
        cells = [
            str(row.get(key, _EMPTY_CELL)).rstrip("\n").replace("|", "\\|").replace("\n", "<br>")
            for key in columns
        ]
        lines.append(f"| {' | '.join(cells)} |")
    return "\n\n".join(['<!-- table: {"kind": "data"} -->', "\n".join(lines), "<!-- /table -->"])


def render_steps(steps: Sequence[Mapping[str, object]]) -> str:
    """手順を、リストの順に番号を付けた番号付きリストにし、mdmark のステップの範囲で囲む。"""
    entries: list[str] = []
    for number, step in enumerate(steps, start=1):
        marker = f"{number}. "
        body = _required_text(step, "body", f"steps の {number} 件目の body")
        # 2 行目以降を番号の幅で字下げし、コードブロックも番号の中に入れる
        indent = " " * len(marker)
        first, *rest = body.split("\n")
        entries.append(
            "\n".join([f"{marker}{first}", *(f"{indent}{line}" if line else "" for line in rest)])
        )
    return "\n\n".join(["<!-- steps -->", *entries, "<!-- /steps -->"])


def _render_mechanism(document: Mapping[str, object]) -> str:
    """仕組みの構成図と、あれば補足を並べる。"""
    mechanism = document.get("mechanism")
    if not isinstance(mechanism, Mapping):
        msg = "手順書に mechanism がありません"
        raise GuideDocumentError(msg)
    mechanism = cast("Mapping[str, object]", mechanism)
    diagram = _required_text(mechanism, "diagram", "mechanism.diagram")
    return f"{diagram}\n\n{mechanism['body']}" if mechanism.get("body") else diagram


def _render_related(row: Mapping[str, object]) -> str:
    """関連の 1 件を、リンクの行にする。"""
    link = f"- [{row['to']}](id:{row['to']})"
    return f"{link}: {row['when']}" if row.get("when") else link


def render_guide(document: Mapping[str, object]) -> str:
    """手順書の文書を、テンプレートのセクション順の Markdown にする。"""
    steps = _rows(document, "steps")
    if not steps:
        msg = "手順書に steps がありません"
        raise GuideDocumentError(msg)
    prerequisites = _rows(document, "prerequisites")
    troubleshooting = _rows(document, "troubleshooting")

    # キーごとの本文。0 件のリストは空文字にする
    sections = {
        "mechanism": _render_mechanism(document),
        "prerequisites": render_table(prerequisites, PREREQUISITE_COLUMNS) if prerequisites else "",
        "steps": render_steps(steps),
        "tips": "\n\n".join(
            f"### {tip['title']}\n\n{str(tip['body']).rstrip()}" for tip in _rows(document, "tips")
        ),
        "troubleshooting": (
            render_table(troubleshooting, TROUBLESHOOTING_COLUMNS) if troubleshooting else ""
        ),
        "related": "\n".join(_render_related(row) for row in _rows(document, "related")),
    }

    blocks = [
        f"# {_required_text(document, 'name', 'name')}",
        _required_text(document, "lead", "lead"),
    ]
    for key, title in SECTION_TITLES.items():
        # 本文の無いセクションは、見出しも出力しない
        if sections[key]:
            blocks += [f"## {title}", sections[key].rstrip()]
    return "\n\n".join(blocks) + "\n"


def main(argv: list[str] | None = None) -> int:
    """標準入力の手順書の YAML を Markdown にして標準出力へ出力し、終了コードを返却する。"""
    argparse.ArgumentParser(
        description="標準入力の手順書の YAML 1 件を Markdown にして標準出力へ出力する"
    ).parse_args(argv)
    try:
        document = load_yaml(sys.stdin.read(), YamlFormat(typ="safe"))
        # 最上位がマップでない入力は、手順書ではない
        if not isinstance(document, Mapping):
            msg = "手順書の最上位がマップではありません"
            raise GuideDocumentError(msg)
        markdown = render_guide(cast("Mapping[str, object]", document))
    except (YAMLError, GuideDocumentError) as error:
        print(error, file=sys.stderr)
        return _EXIT_INPUT_ERROR
    except Exception:  # noqa: BLE001 - スクリプトの入口が、想定していない例外を終了コードで区別する
        traceback.print_exc()
        return _EXIT_UNEXPECTED
    sys.stdout.write(markdown)
    return _EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
