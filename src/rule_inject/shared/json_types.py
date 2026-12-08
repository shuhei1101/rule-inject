"""JSON から読み込んだ値の型。フックの入出力・MCP の引数・索引の引数の値を表す。"""

# JSON で表せる値（文字列・数・真偽値・null・配列・オブジェクト）
type JsonValue = str | int | float | bool | list[JsonValue] | dict[str, JsonValue] | None
# JSON のオブジェクト
type JsonObject = dict[str, JsonValue]
