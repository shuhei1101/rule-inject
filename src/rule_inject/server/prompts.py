"""クローンのプロンプトファイルを id で読み込み、注入する言語の本文を描画する。"""

from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import cast

from jinja2 import Environment, StrictUndefined, TemplateError
from ruamel.yaml.error import YAMLError

from rule_inject.shared.errors import PromptLoadError
from rule_inject.shared.ruamel_yaml import YamlFormat, load_yaml

# クローンの直下からのプロンプトファイルのフォルダ
PROMPTS_DIR = Path("content") / "prompts"
# 部品の本文と when を描画・評価する設定（project-index の描画とそろえる）
ENVIRONMENT = Environment(
    undefined=StrictUndefined,
    autoescape=False,
    keep_trailing_newline=True,
    trim_blocks=True,
    lstrip_blocks=True,
)


def load_prompt(clone: Path, prompt_id: str, *, values: Mapping[str, object] | None = None) -> str:
    """id のプロンプトファイルを読み込み、`when` が真の部品の `lang` の本文を描画してつないだ文を返却する。"""
    path = clone / PROMPTS_DIR / f"{prompt_id}.yaml"
    # ファイルを読み、YAML として読み込む
    try:
        # YAML の読み込み結果は型が決まらないため object で受け、直後の isinstance で絞る
        loaded = load_yaml(path.read_text(encoding="utf-8"), YamlFormat(typ="safe"))
    except (OSError, YAMLError) as exc:
        raise PromptLoadError(str(path), f"読めない: {exc}") from exc
    # 最上位が lang（文字列）と parts（配列）を持つ辞書か
    if not isinstance(loaded, dict):
        raise PromptLoadError(str(path), "最上位に lang（文字列）と parts（配列）がありません")
    document = cast("Mapping[str, object]", loaded)
    lang = document.get("lang")
    parts = document.get("parts")
    if not isinstance(lang, str) or not isinstance(parts, list):
        raise PromptLoadError(str(path), "最上位に lang（文字列）と parts（配列）がありません")
    # 指定されなかった変数は None にする（vars の名前だけを埋め、vars に無い変数は未定義のまま）
    declared_names = cast("Iterable[object]", document.get("vars") or {})
    variables: dict[str, object] = {str(name): None for name in declared_names}
    variables.update(values or {})
    rendered: list[str] = []
    for raw_part in cast("list[object]", parts):
        part, items = _part_texts(path, raw_part)
        part_id = part.get("id")
        when = part.get("when")
        # when がある: 評価して偽ならこの部品を使わない（未定義の変数は None にせず例外にする）
        if when is not None:
            try:
                matched = bool(
                    ENVIRONMENT.compile_expression(str(when), undefined_to_none=False)(**variables)
                )
            except TemplateError as exc:
                raise PromptLoadError(str(path), f"部品 {part_id} を描画できません: {exc}") from exc
            if not matched:
                continue
        texts = [item["text"] for item in items if item.get("lang") == lang]
        # 注入する言語の本文が無い: 読み込みの失敗
        if not texts:
            raise PromptLoadError(str(path), f"部品 {part_id} に {lang} の本文がありません")
        try:
            rendered.append(ENVIRONMENT.from_string(texts[0]).render(**variables))
        except TemplateError as exc:
            raise PromptLoadError(str(path), f"部品 {part_id} を描画できません: {exc}") from exc
    return "".join(rendered).rstrip("\n")


def _part_texts(
    path: Path, raw_part: object
) -> tuple[Mapping[str, object], list[Mapping[str, str]]]:
    """部品が辞書で、texts[] の要素が text を持つ辞書かを確かめ、部品と texts[] の要素を返却する。"""
    if isinstance(raw_part, dict):
        part = cast("Mapping[str, object]", raw_part)
        raw_texts = cast("list[object]", part.get("texts") or [])
        # texts[] の全ての要素が、文字列の text を持つ辞書か
        if all(
            isinstance(item, dict)
            and isinstance(cast("Mapping[str, object]", item).get("text"), str)
            for item in raw_texts
        ):
            return part, [cast("Mapping[str, str]", item) for item in raw_texts]
    raise PromptLoadError(str(path), "部品か texts[] の要素の構造が違います")
