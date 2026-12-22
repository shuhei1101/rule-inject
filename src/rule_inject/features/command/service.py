"""Bash のコマンドの文字列から、読むコマンドが読むファイルの絶対パスと、索引のパターンに照合する文字列を取り出し、検索のコマンドとその結果の行から実在するファイルを取得する。"""

from __future__ import annotations

import glob
import os
import re
import shlex
import string
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

# ルール案内が読む操作として扱うコマンド
READ_COMMANDS = frozenset(
    {"cat", "head", "tail", "less", "more", "grep", "rg", "sed", "awk", "wc", "bat"}
)
# 既読の記録が既読にするコマンド（本文全体を出すもの）
FULL_READ_COMMANDS = frozenset({"cat", "bat", "less", "more"})
# 検索結果の案内が結果を読むコマンド
SEARCH_COMMANDS = frozenset({"grep", "rg", "find", "ls"})
# 検索の結果から取得して照合するパスの上限
SEARCH_PATH_LIMIT = 100

CD_COMMAND = "cd"
LIST_COMMAND = "ls"
RESULT_LINE_SEPARATOR = ":"
NEWLINE = "\n"
# コマンドの区切り（`&&` `||` `;` `|` と改行、リダイレクトなど、記号だけでできた単語）
PUNCTUATION_CHARS = "();<>|&\n"
# 単語を分ける空白（改行はコマンドの区切りにするため含めない）
WHITESPACE_CHARS = " \t\r"
# パターンとして展開する文字
GLOB_CHARS = frozenset("*?[")
QUOTE_CHARS = frozenset("'\"")
DOUBLE_QUOTE = '"'
ESCAPE_CHAR = "\\"
# 二重引用符の中で、直後の文字をエスケープする文字
DOUBLE_QUOTE_ESCAPED = frozenset('"\\')
COMMENT_CHAR = "#"
# コメントの始まりになる、直前の文字
COMMENT_PRECEDERS = frozenset(" \t\r\n;&|()<>")
HEREDOC_OPERATOR = "<<"
# ヒアドキュメントの始まり（`<<`・`<<-` と、引用符を含んでよい終わりの単語）
HEREDOC_PATTERN = re.compile(
    r"""<<(?P<strip>-?)[ \t]*(?P<word>(?:'[^'\n]*'|"[^"\n]*"|\\.|[^\s;&|()<>'"\\])+)"""
)
# 終わりの単語から除く引用符と `\`
HEREDOC_QUOTES = re.compile(r"""['"\\]""")
COMMAND_SUBSTITUTION = "$("
FOR_COMMAND = "for"
FOR_IN = "in"
# `for` と同じく本体を `do` と `done` で囲むループ
LOOP_COMMANDS = frozenset({"while", "until"})
DO_COMMAND = "do"
DONE_COMMAND = "done"
OPTION_PREFIX = "-"
# 照合の前に、区切ったコマンドの先頭から除くシェルの予約語
SHELL_PREFIX_WORDS = frozenset(
    {"if", "then", "elif", "else", "while", "until", "do", "!", "time", "{"}
)
# コマンドを実行しない区切りの先頭の単語
FRAME_WORDS = frozenset({"for", "done", "fi", "}"})
# 先頭に並ぶ環境変数の代入の単語
ASSIGNMENT_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*\+?=")
# 次の単語を対象に取るリダイレクトの単語（`<(` などのプロセス置換は該当せず、区切りになる）
REDIRECT_PATTERN = re.compile(r"&?(?:<>|<{1,3}|>{1,2})[&|]?")
# リダイレクトの記号の始まりの文字
REDIRECT_CHARS = frozenset("<>")
DIGITS = frozenset(string.digits)
# 引用符か `\` で文字どおりにした部分を持つ単語の目印（コマンドに現れない文字。単語を返却する前に除く）
QUOTE_MARK = "\x00"

# ループの変数と単語の並び（変数を持たないループの変数は空）
type Loop = tuple[str, list[str]]


@dataclass(frozen=True, slots=True, kw_only=True)
class Heredoc:
    """コマンドの行で宣言されたヒアドキュメント。"""

    # 引用符を除いた終わりの単語
    terminator: str
    # `<<-` で、終わりの行の先頭のタブを除いて比べるか
    strip_tabs: bool
    # 宣言（`<<` から終わりの単語まで）の次の位置
    end: int


@dataclass(frozen=True, slots=True, kw_only=True)
class ResultPaths:
    """検索の結果から取得したパス。"""

    # 照合する実在するファイルの絶対パス（出た順、重なりなし、`limit` 件まで）
    paths: tuple[str, ...]
    # 上限を超えて照合しない実在するファイルの件数
    unchecked: int


def _protect_quoted(
    char: str, following: str, quote: str, glob_chars: frozenset[str]
) -> tuple[str, int, str]:
    """引用符の中の 1 文字を置き換え、追加する文字列・進める文字数・その後の引用符の状態を返却する。"""
    # 閉じる引用符、二重引用符の中のエスケープ、glob の文字の順に確認する
    if char == quote:
        return char, 1, ""
    if quote == DOUBLE_QUOTE and char == ESCAPE_CHAR and following in DOUBLE_QUOTE_ESCAPED:
        return char + following, 2, quote
    if char in glob_chars:
        return f"[{char}]", 1, quote
    return char, 1, quote


def _protect_escaped(following: str, glob_chars: frozenset[str]) -> str:
    """引用符の外の `\\` と直後の文字を、行継続は空白、`glob_chars` の文字は文字どおり、他はそのままに置き換える。"""
    if following == NEWLINE:
        return " "
    if following in glob_chars:
        return f"{QUOTE_MARK}[{following}]"
    return QUOTE_MARK + ESCAPE_CHAR + following


def _drop_redirect_number(protected: list[str]) -> None:
    """リダイレクトの記号の直前に付いた番号（`2>&1` の `2`）を、組み立てている文字の並びの末尾から除く。"""
    start = len(protected)
    while start > 0 and protected[start - 1] in DIGITS:
        start -= 1
    # 単語の途中の数字（`a2>b` の `2`）は番号ではないため残す
    if start == 0 or protected[start - 1] in COMMENT_PRECEDERS:
        del protected[start:]


def _protect_quoted_text(text: str, glob_chars: frozenset[str]) -> str:
    """二重引用符の中の文字列を、引用符と `\\` も文字どおりに扱うように置き換える。"""
    return "".join(
        ESCAPE_CHAR + char
        if char in DOUBLE_QUOTE_ESCAPED
        else f"[{char}]"
        if char in glob_chars
        else char
        for char in text
    )


def _body_end(command: str, start: int, heredoc: Heredoc) -> int | None:
    """`start` の行から始まる本文の、終わりの単語のみの行の末尾の位置を返却する。その行が無ければ None。"""
    position = start
    while position <= len(command):
        newline = command.find(NEWLINE, position)
        line_end = newline if newline >= 0 else len(command)
        line = command[position:line_end]
        if (line.lstrip("\t") if heredoc.strip_tabs else line) == heredoc.terminator:
            return line_end
        position = line_end + 1
    return None


def _find_heredoc(command: str, index: int, quote: str, quote_start: int) -> Heredoc | None:
    """`index` から始まるヒアドキュメントの宣言を返却する。宣言でなければ None。"""
    # `<<<` の 2 文字目からは宣言として読まない
    if not command.startswith(HEREDOC_OPERATOR, index) or command[index - 1 : index] == "<":
        return None
    # 引用符の中は、二重引用符の中のコマンド置換だけがヒアドキュメントを持つ
    if quote and (quote != DOUBLE_QUOTE or COMMAND_SUBSTITUTION not in command[quote_start:index]):
        return None
    matched = HEREDOC_PATTERN.match(command, index)
    newline = command.find(NEWLINE, matched.end()) if matched is not None else -1
    if matched is None or newline < 0:
        return None
    heredoc = Heredoc(
        terminator=HEREDOC_QUOTES.sub("", matched["word"]),
        strip_tabs=bool(matched["strip"]),
        end=matched.end(),
    )
    # 終わりの行が無いもの（算術式のシフト `1<<2` など）は宣言として扱わない
    return heredoc if _body_end(command, newline + 1, heredoc) is not None else None


def _bodies_end(command: str, newline: int, heredocs: list[Heredoc]) -> int:
    """`newline` の次の行から宣言の順に続く本文の、最後の終わりの行の末尾の位置を返却する。"""
    position = newline
    for heredoc in heredocs:
        end = _body_end(command, position + 1, heredoc)
        # 前の本文に含まれて残りが無い宣言は、本文を持たないものとして扱う
        if end is not None:
            position = end
    return position


def _protect_literals(command: str, glob_chars: frozenset[str]) -> str:
    """行継続・コメント・リダイレクトの番号・ヒアドキュメントを除き、引用符の中と `\\` の直後の `glob_chars` の文字を文字どおりに扱うようにする。"""
    protected: list[str] = []
    quote = ""
    quote_start = 0
    # 今の行で宣言され、本文がまだ始まっていないヒアドキュメント
    pending: list[Heredoc] = []
    index = 0
    while index < len(command):
        char = command[index]
        following = command[index + 1 : index + 2]
        # 進める文字数の既定は 1 文字
        step = 1
        heredoc = (
            _find_heredoc(command, index, quote, quote_start) if char in REDIRECT_CHARS else None
        )
        if heredoc is not None:
            # 宣言: 引用符の外は宣言ごと除き、二重引用符の中は単語の一部として残す
            pending.append(heredoc)
            step = heredoc.end - index
            if quote:
                protected.append(_protect_quoted_text(command[index : heredoc.end], glob_chars))
            else:
                _drop_redirect_number(protected)
                protected.append(" ")
        elif char == NEWLINE and pending:
            # 宣言した行の終わり: 続く本文を、引用符の外は除き、二重引用符の中は文字どおりに残す
            end = _bodies_end(command, index, pending)
            pending = []
            step = max(end - index, 1)
            text = command[index : index + step]
            protected.append(_protect_quoted_text(text, glob_chars) if quote else NEWLINE)
        elif quote:
            text, step, quote = _protect_quoted(char, following, quote, glob_chars)
            protected.append(text)
        elif char == ESCAPE_CHAR:
            protected.append(_protect_escaped(following, glob_chars))
            step = 2
        elif char in QUOTE_CHARS:
            quote = char
            quote_start = index
            protected.append(QUOTE_MARK + char)
        elif char == COMMENT_CHAR and (index == 0 or command[index - 1] in COMMENT_PRECEDERS):
            # コメントは行末まで捨てる（改行は残す）
            end = command.find(NEWLINE, index)
            step = (end if end >= 0 else len(command)) - index
        else:
            if char in REDIRECT_CHARS:
                _drop_redirect_number(protected)
            protected.append(char)
        index += step
    return "".join(protected)


def _split_words(command: str, glob_chars: frozenset[str]) -> list[str] | None:
    """コマンドを単語に分ける。引用符が閉じていないなど、分けられなければ None を返却する。"""
    lexer = shlex.shlex(
        _protect_literals(command, glob_chars), posix=True, punctuation_chars=PUNCTUATION_CHARS
    )
    lexer.whitespace = WHITESPACE_CHARS
    lexer.whitespace_split = True
    try:
        return list(lexer)
    except ValueError:
        return None


def _is_operator(word: str) -> bool:
    """引用符の外の記号だけでできた単語か（引用符の中の記号は `QUOTE_MARK` を持つため該当しない）。"""
    return bool(word) and set(word) <= set(PUNCTUATION_CHARS)


def _split_segments(words: list[str]) -> list[list[str]]:
    """記号だけの単語でコマンドごとに区切り、リダイレクトを除く。"""
    segments: list[list[str]] = [[]]
    iterator = iter(words)
    for word in iterator:
        if REDIRECT_PATTERN.fullmatch(word):
            # リダイレクト: 対象の単語とともに捨てて、同じコマンドを続ける
            next(iterator, None)
        elif _is_operator(word):
            # ほかの記号だけの単語: 次のコマンドの始まり
            segments.append([])
        else:
            segments[-1].append(word.replace(QUOTE_MARK, ""))
    return [segment for segment in segments if segment]


def _command_segments(
    command: str, glob_chars: frozenset[str] = GLOB_CHARS
) -> list[list[str]] | None:
    """コマンドを区切ったコマンドごとの単語にする。分けられなければ None を返却する。"""
    words = _split_words(command, glob_chars)
    if words is None:
        return None
    return _split_segments(words)


def _drop_prefixes(segment: list[str]) -> list[str]:
    """区切ったコマンドの先頭に並ぶ環境変数の代入とシェルの予約語を除く。"""
    start = 0
    while start < len(segment) and (
        segment[start] in SHELL_PREFIX_WORDS or ASSIGNMENT_PATTERN.match(segment[start])
    ):
        start += 1
    return segment[start:]


def command_texts(command: str) -> tuple[str, ...]:
    """コマンドを区切り、索引のパターンに照合する文字列を区切ったコマンドごとに返却する。"""
    # 引用符の中の glob の文字も、入力の文字のまま照合する
    segments = _command_segments(command, frozenset())
    # 区切れないコマンドは全体を照合する
    if segments is None:
        return (command,)
    stripped = (_drop_prefixes(segment) for segment in segments)
    return tuple(" ".join(words) for words in stripped if words)


def reads_only(command: str, commands: frozenset[str]) -> bool:
    """区切ったコマンドの全てが、指定のコマンドか `cd` かを返却する。"""
    segments = _command_segments(command)
    if not segments:
        return False
    stripped = (_drop_prefixes(segment) for segment in segments)
    return all(
        os.path.basename(words[0]) in commands | {CD_COMMAND}
        for words in stripped
        # 前置きだけの区切りと、コマンドを実行しない区切りは確認しない
        if words and words[0] not in FRAME_WORDS
    )


def _resolve(argument: str, base: str) -> str:
    """引数を `~` の展開と基準からの解決で絶対パスにする。"""
    expanded = os.path.expanduser(argument)
    return os.path.normpath(os.path.join(base, expanded))


def _resolve_folder(argument: str, base: str) -> str | None:
    """フォルダの引数を絶対パスにする。glob の文字を含むときは、該当したフォルダが 1 つのときだけ返却する。"""
    paths = _expand_word(argument, base)
    if GLOB_CHARS.isdisjoint(argument):
        return paths[0]
    folders = [path for path in paths if os.path.isdir(path)]
    return folders[0] if len(folders) == 1 else None


def _moved_base(segment: list[str], base: str) -> str:
    """`cd {フォルダ}` の区切りで動かした後の基準を返却する。"""
    if len(segment) > 1 and not segment[1].startswith(OPTION_PREFIX):
        return _resolve_folder(segment[1], base) or base
    return base


def _start_loop(segment: list[str]) -> Loop:
    """ループの始まりの区切りから、`for` の変数と単語の並びを取り出す（取り出せなければ変数なし）。"""
    if segment[0] == FOR_COMMAND and segment[2:3] == [FOR_IN]:
        return segment[1], segment[3:]
    return "", []


def _loop_words(argument: str, loops: list[Loop]) -> list[str]:
    """引数が `for` の変数なら単語の並びを、そうでなければ引数そのものを返却する。"""
    for variable, words in reversed(loops):
        if variable and argument in (f"${variable}", f"${{{variable}}}"):
            return words
    return [argument]


def _expand_word(word: str, base: str) -> list[str]:
    """単語を基準から解いた絶対パスにする。glob の文字を含む単語は展開して名前の順に並べる。"""
    if GLOB_CHARS.isdisjoint(word):
        return [_resolve(word, base)]
    matches = sorted(glob.glob(os.path.expanduser(word), root_dir=base))
    return [os.path.normpath(os.path.join(base, match)) for match in matches]


def _argument_paths(segment: list[str], base: str, loops: list[Loop]) -> list[str]:
    """読むコマンドの引数を、`for` の単語の並びと glob を展開した絶対パスにする。"""
    paths: list[str] = []
    for argument in segment[1:]:
        for word in _loop_words(argument, loops):
            # オプションは読む対象にしない
            if not word.startswith(OPTION_PREFIX):
                paths.extend(_expand_word(word, base))
    return paths


def _loop_segment(segment: list[str], loops: list[Loop]) -> list[str] | None:
    """ループの始まり・終わりをスタックへ反映し、コマンドとして確認する単語を返却する（ループだけの区切りは None）。"""
    # `do` の残りを 1 つのコマンドとして確認する
    if segment[0] == DO_COMMAND:
        segment = segment[1:]
        if not segment:
            return None
    head = segment[0]
    # ループの始まりは変数と単語の並びを追加し、終わりで降ろす
    if head == FOR_COMMAND or head in LOOP_COMMANDS:
        loops.append(_start_loop(segment))
        return None
    if head == DONE_COMMAND:
        if loops:
            loops.pop()
        return None
    return segment


def extract_read_paths(command: str, cwd: Path, commands: frozenset[str]) -> list[str]:
    """コマンドの文字列から、指定のコマンドが読む実在するファイルの絶対パスを返却する。"""
    segments = _command_segments(command)
    if segments is None:
        return []
    base = str(cwd)
    loops: list[Loop] = []
    found: list[str] = []
    for raw_segment in segments:
        segment = _loop_segment(raw_segment, loops)
        if segment is None:
            continue
        name = os.path.basename(segment[0])
        # cd は以降のコマンドの相対パスの基準を動かす
        if name == CD_COMMAND:
            base = _moved_base(segment, base)
            continue
        # 対象のコマンドは、実在するファイルだけを出てきた順に重なりなしで残す
        if name in commands:
            for path in _argument_paths(segment, base, loops):
                if os.path.isfile(path) and path not in found:
                    found.append(path)
    return found


def search_output_base(command: str, cwd: Path) -> Path | None:
    """コマンドが検索のコマンドなら、その出力の相対パスを解くフォルダを返却する（検索でなければ None）。"""
    segments = _command_segments(command)
    if segments is None:
        return None
    base = str(cwd)
    for segment in segments:
        name = os.path.basename(segment[0])
        # cd は以降のコマンドの出力の基準を動かす
        if name == CD_COMMAND:
            base = _moved_base(segment, base)
            continue
        # cd を除いた最初のコマンドだけを確認する（名前の部分一致にしない）
        if name not in SEARCH_COMMANDS:
            return None
        # ls は、`-` で始まらない引数が実在するフォルダ 1 つだけなら、そのフォルダの名前が出力される
        if name == LIST_COMMAND:
            arguments = [
                argument for argument in segment[1:] if not argument.startswith(OPTION_PREFIX)
            ]
            if len(arguments) == 1:
                folder = _resolve_folder(arguments[0], base)
                if folder is not None and os.path.isdir(folder):
                    base = folder
        return Path(base)
    return None


def _result_path(line: str, base: Path) -> str | None:
    """結果の 1 行から実在するファイルの絶対パスを取得する（取得できなければ None）。"""
    stripped = line.strip()
    if not stripped:
        return None
    # 行全体がファイルを指せばそのパス（名前に `:` を含むファイルも取得する）
    whole = _resolve(stripped, str(base))
    if os.path.isfile(whole):
        return whole
    # そうでなければ最初の `:` より前（`{パス}:{行番号}:{行}` と `{パス}:{件数}`）
    head = stripped.split(RESULT_LINE_SEPARATOR, 1)[0]
    if head and head != stripped:
        resolved = _resolve(head, str(base))
        if os.path.isfile(resolved):
            return resolved
    return None


def extract_result_paths(
    lines: Iterable[str], base: Path, *, limit: int = SEARCH_PATH_LIMIT
) -> ResultPaths:
    """検索の結果の行から実在するファイルの絶対パスを取得し、上限までを照合するパスにする。"""
    found = [_result_path(line, base) for line in lines]
    # 取得できなかった行を除き、重なりを落として出た順に並べる
    unique = list(dict.fromkeys(path for path in found if path is not None))
    return ResultPaths(paths=tuple(unique[:limit]), unchecked=max(len(unique) - limit, 0))
