"""features/document/service.py の単体テスト。"""

from __future__ import annotations

import pytest

from rule_inject.features.document.service import extract_documents, has_returned_document
from rule_inject.features.document.types import ResultDocument


def test_extract_documents_when_markdown() -> None:
    """閉じた `<document>` を順に取り出す（正常系）。"""
    # 準備
    response = (
        '<document path="a.md" scope="full">本文 A</document>\n'
        '<document path="b.md" scope="summary">説明 B</document>'
    )
    # 実行
    result = extract_documents(response)
    # 検証
    assert result == (
        ResultDocument(path="a.md", scope="full"),
        ResultDocument(path="b.md", scope="summary"),
    )


def test_extract_documents_when_unclosed() -> None:
    """閉じタグの無い `<document>` は数えない（正常系）。"""
    # 準備
    response = '<document path="a.md" scope="full">閉じていない本文\n<document path="b.md" scope="full">本文 B</document>'
    # 実行
    result = extract_documents(response)
    # 検証
    assert result == (ResultDocument(path="b.md", scope="full"),)


def test_extract_documents_when_nested() -> None:
    """本文に入れ子で載った `<document>` は数えず、外側の文書を取り出す（正常系）。"""
    # 準備
    response = (
        '<document path="a.md" scope="full">'
        '例: <document path="b.md" scope="full">本文 B</document>'
        "</document>"
    )
    # 実行
    result = extract_documents(response)
    # 検証
    assert result == (ResultDocument(path="a.md", scope="full"),)


def test_extract_documents_when_json_items() -> None:
    """どの深さのオブジェクトの `path`・`scope` も取り出す（正常系）。"""
    # 準備
    response = {
        "items": [{"path": "a.md", "scope": "full", "body": "本文 A"}],
        "meta": {"child": {"path": "b.md", "scope": "section"}},
    }
    # 実行
    result = extract_documents(response)
    # 検証
    assert result == (
        ResultDocument(path="a.md", scope="full"),
        ResultDocument(path="b.md", scope="section"),
    )


def test_extract_documents_when_json_string() -> None:
    """文字列に入った JSON もたどる（正常系）。"""
    # 準備
    response = {"result": '{"items": [{"path": "a.md", "scope": "full"}]}'}
    # 実行
    result = extract_documents(response)
    # 検証
    assert result == (ResultDocument(path="a.md", scope="full"),)


def test_extract_documents_when_text_in_json() -> None:
    """JSON の値の文字列から `<document>` を取り出す（正常系）。"""
    # 準備
    response = {"result": '<document path="a.md" scope="full">本文 A</document>'}
    # 実行
    result = extract_documents(response)
    # 検証
    assert result == (ResultDocument(path="a.md", scope="full"),)


def test_extract_documents_when_not_json() -> None:
    """JSON として読めない文字列はテキストとして探す（正常系）。"""
    # 準備
    response = '{broken <document path="a.md" scope="full">本文 A</document>'
    # 実行
    result = extract_documents(response)
    # 検証
    assert result == (ResultDocument(path="a.md", scope="full"),)


def test_extract_documents_when_attribute_missing() -> None:
    """`path` か `scope` が欠けたものは文書にしない（正常系）。"""
    # 準備
    response = [
        '<document path="a.md">本文 A</document>',
        {"path": "b.md", "scope": 1},
    ]
    # 実行
    result = extract_documents(response)
    # 検証
    assert result == ()


@pytest.mark.parametrize(
    "response",
    [
        pytest.param(None, id="none"),
        pytest.param(1, id="integer"),
    ],
)
def test_extract_documents_when_not_container(response: object) -> None:
    """文字列・オブジェクト・配列でなければ文書は無い（正常系）。"""
    # 実行
    result = extract_documents(response)
    # 検証
    assert result == ()


def test_extract_documents_when_returned() -> None:
    """中身が返却済みのマーカーだけの `<document>` は、属性を持っていても数えない（正常系）。"""
    # 準備
    response = (
        '<document path="a.md" scope="full">\n- id: a\n（この会話で返却済み）\n</document>\n'
        '<document path="b.md" scope="full">本文 B</document>'
    )
    # 実行
    result = extract_documents(response)
    # 検証
    assert result == (ResultDocument(path="b.md", scope="full"),)


def test_has_returned_document() -> None:
    """メタデータの行と返却済みのマーカーだけの文書を見つける（正常系）。"""
    # 準備
    response = "<document>\n- id: python\n- version: abc123\n\n（この会話で返却済み）\n</document>"
    # 実行
    result = has_returned_document(response)
    # 検証
    assert result is True


def test_has_returned_document_when_json_string() -> None:
    """JSON の値の文字列から返却済みの文書を見つける（正常系）。"""
    # 準備
    response = {
        "result": "<document>\n- id: python\n- version: abc123\n\n（この会話で返却済み）\n</document>"
    }
    # 実行
    result = has_returned_document(response)
    # 検証
    assert result is True


def test_has_returned_document_when_attributes() -> None:
    """属性を持つ文書も判定する（正常系）。"""
    # 準備
    response = '<document path="a.md" scope="full">（この会話で返却済み）</document>'
    # 実行
    result = has_returned_document(response)
    # 検証
    assert result is True


def test_has_returned_document_when_body() -> None:
    """本文を持つ文書は返却済みにしない（正常系）。"""
    # 準備
    response = "<document>\n- id: python\n（この会話で返却済み）\n# Python\n</document>"
    # 実行
    result = has_returned_document(response)
    # 検証
    assert result is False


def test_has_returned_document_when_unclosed() -> None:
    """閉じタグの無い文書は数えない（正常系）。"""
    # 準備
    response = "<document>\n（この会話で返却済み）\n"
    # 実行
    result = has_returned_document(response)
    # 検証
    assert result is False


@pytest.mark.parametrize(
    "response",
    [
        pytest.param(None, id="none"),
        pytest.param(1, id="integer"),
    ],
)
def test_has_returned_document_when_not_container(response: object) -> None:
    """文字列・オブジェクト・配列でなければ文書は無い（正常系）。"""
    # 実行
    result = has_returned_document(response)
    # 検証
    assert result is False
