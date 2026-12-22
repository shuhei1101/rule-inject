"""features/command/service.py の単体テスト。"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from rule_inject.features.command import service
from rule_inject.features.command.service import (
    FULL_READ_COMMANDS,
    READ_COMMANDS,
    extract_read_paths,
)


@pytest.fixture
def make_files(tmp_path: Path) -> Callable[[int], list[str]]:
    """連番の名前のファイルを tmp_path に配置し、名前のリストを返却する factory。"""

    def _make(count: int) -> list[str]:
        """f000.md から count 件のファイルを配置する。"""
        names = [f"f{number:03d}.md" for number in range(count)]
        for name in names:
            (tmp_path / name).write_text("# f\n", encoding="utf-8")
        return names

    return _make


def test_extract_read_paths(tmp_path: Path) -> None:
    """cd とパイプをまたいでパスを取り出す（正常系）。"""
    # 準備
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("print()\n", encoding="utf-8")
    # 実行
    result = extract_read_paths("cd src && cat app.py | head -n 5", tmp_path, READ_COMMANDS)
    # 検証
    assert result == [str(tmp_path / "src" / "app.py")]


def test_extract_read_paths_when_pattern_arg(tmp_path: Path) -> None:
    """実在しない引数を捨てる（正常系）。"""
    # 準備
    (tmp_path / "a.md").write_text("# a\n", encoding="utf-8")
    # 実行
    result = extract_read_paths("grep -n foo a.md", tmp_path, READ_COMMANDS)
    # 検証
    assert result == [str(tmp_path / "a.md")]


def test_extract_read_paths_when_not_full_read(tmp_path: Path) -> None:
    """対象外のコマンドは確認しない（正常系）。"""
    # 準備
    (tmp_path / "a.md").write_text("# a\n", encoding="utf-8")
    # 実行
    result = extract_read_paths("grep foo a.md", tmp_path, FULL_READ_COMMANDS)
    # 検証
    assert result == []


def test_extract_read_paths_when_unparsable(tmp_path: Path) -> None:
    """分けられないコマンドは空を返却する（正常系）。"""
    # 実行
    result = extract_read_paths('cat "a.md', tmp_path, READ_COMMANDS)
    # 検証
    assert result == []


def test_extract_read_paths_when_glob(tmp_path: Path) -> None:
    """引用符の外の glob を展開する（正常系）。"""
    # 準備
    (tmp_path / "src" / "tasks").mkdir(parents=True)
    (tmp_path / "src" / "tasks" / "b.py").write_text("print()\n", encoding="utf-8")
    (tmp_path / "src" / "tasks" / "a.py").write_text("print()\n", encoding="utf-8")
    (tmp_path / "src" / "tasks" / "c.md").write_text("# c\n", encoding="utf-8")
    # 実行
    result = extract_read_paths("cat src/tasks/*.py", tmp_path, READ_COMMANDS)
    # 検証
    assert result == [
        str(tmp_path / "src" / "tasks" / "a.py"),
        str(tmp_path / "src" / "tasks" / "b.py"),
    ]


def test_extract_read_paths_when_quoted_glob(tmp_path: Path) -> None:
    """引用符の中の glob は展開しない（正常系）。"""
    # 準備
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.py").write_text("print()\n", encoding="utf-8")
    # 実行
    result = extract_read_paths('cat "src/*.py"', tmp_path, READ_COMMANDS)
    # 検証
    assert result == []


def test_extract_read_paths_when_glob_no_match(tmp_path: Path) -> None:
    """該当するファイルが無い glob を捨てる（正常系）。"""
    # 準備
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.py").write_text("print()\n", encoding="utf-8")
    # 実行
    result = extract_read_paths("cat src/*.rs", tmp_path, READ_COMMANDS)
    # 検証
    assert result == []


def test_extract_read_paths_when_for_loop(tmp_path: Path) -> None:
    """for の単語の並びを読む対象にする（正常系）。"""
    # 準備
    (tmp_path / "src" / "tasks").mkdir(parents=True)
    (tmp_path / "tests" / "unit" / "tasks").mkdir(parents=True)
    (tmp_path / "src" / "tasks" / "text_rules.py").write_text("print()\n", encoding="utf-8")
    (tmp_path / "src" / "tasks" / "service.py").write_text("print()\n", encoding="utf-8")
    (tmp_path / "tests" / "unit" / "tasks" / "test_service.py").write_text(
        "print()\n", encoding="utf-8"
    )
    command = (
        'for f in src/tasks/*.py tests/unit/tasks/test_service.py; do echo "=== $f"; cat "$f"; done'
    )
    # 実行
    result = extract_read_paths(command, tmp_path, READ_COMMANDS)
    # 検証
    assert result == [
        str(tmp_path / "src" / "tasks" / "service.py"),
        str(tmp_path / "src" / "tasks" / "text_rules.py"),
        str(tmp_path / "tests" / "unit" / "tasks" / "test_service.py"),
    ]


def test_extract_read_paths_when_for_loop_multiline(tmp_path: Path) -> None:
    """改行で区切った for の単語の並びを読む対象にする（正常系）。"""
    # 準備
    (tmp_path / "a.md").write_text("# a\n", encoding="utf-8")
    (tmp_path / "b.md").write_text("# b\n", encoding="utf-8")
    command = 'for f in a.md b.md\ndo\n  cat "${f}"\ndone'
    # 実行
    result = extract_read_paths(command, tmp_path, READ_COMMANDS)
    # 検証
    assert result == [str(tmp_path / "a.md"), str(tmp_path / "b.md")]


def test_extract_read_paths_when_for_loop_not_read(tmp_path: Path) -> None:
    """読むコマンドが変数を取らない for は確認しない（正常系）。"""
    # 準備
    (tmp_path / "a.md").write_text("# a\n", encoding="utf-8")
    # 実行
    result = extract_read_paths('for f in a.md; do echo "$f"; done', tmp_path, READ_COMMANDS)
    # 検証
    assert result == []


def test_extract_read_paths_when_for_loop_full_read(tmp_path: Path) -> None:
    """全体を読むコマンドの for と glob を既読の対象にする（正常系）。"""
    # 準備
    (tmp_path / "src").mkdir()
    (tmp_path / "a.md").write_text("# a\n", encoding="utf-8")
    (tmp_path / "src" / "b.md").write_text("# b\n", encoding="utf-8")
    command = 'for f in a.md; do cat "$f"; done && cat src/*.md'
    # 実行
    result = extract_read_paths(command, tmp_path, FULL_READ_COMMANDS)
    # 検証
    assert result == [str(tmp_path / "a.md"), str(tmp_path / "src" / "b.md")]


def test_extract_read_paths_when_newline(tmp_path: Path) -> None:
    """改行をコマンドの区切りにする（正常系）。"""
    # 準備
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("print()\n", encoding="utf-8")
    # 実行
    result = extract_read_paths("cd src\ncat app.py", tmp_path, READ_COMMANDS)
    # 検証
    assert result == [str(tmp_path / "src" / "app.py")]


def test_extract_read_paths_when_line_continuation(tmp_path: Path) -> None:
    """行継続は区切りにしない（正常系）。"""
    # 準備
    (tmp_path / "a.md").write_text("# a\n", encoding="utf-8")
    (tmp_path / "b.md").write_text("# b\n", encoding="utf-8")
    command = "cat \\\n  a.md \\\n  b.md"
    # 実行
    result = extract_read_paths(command, tmp_path, READ_COMMANDS)
    # 検証
    assert result == [str(tmp_path / "a.md"), str(tmp_path / "b.md")]


def test_extract_read_paths_when_heredoc(tmp_path: Path) -> None:
    """ヒアドキュメントの本文の行は確認しない（正常系）。"""
    # 準備
    (tmp_path / "x.md").write_text("# x\n", encoding="utf-8")
    (tmp_path / "y.md").write_text("# y\n", encoding="utf-8")
    command = "cat <<'EOF' > out.md\ncat x.md\nEOF\ncat y.md"
    # 実行
    result = extract_read_paths(command, tmp_path, READ_COMMANDS)
    # 検証
    assert result == [str(tmp_path / "y.md")]


def test_extract_read_paths_when_escaped_or_inner_quoted(tmp_path: Path) -> None:
    """エスケープした空白・単語の途中の引用符・エスケープした引用符のパスを取り出す（正常系）。"""
    # 準備
    (tmp_path / "src" / "my dir").mkdir(parents=True)
    (tmp_path / "dir").mkdir()
    (tmp_path / "a b.md").write_text("# ab\n", encoding="utf-8")
    (tmp_path / "src" / "my dir" / "x.md").write_text("# x\n", encoding="utf-8")
    (tmp_path / "dir" / "it's.md").write_text("# it\n", encoding="utf-8")
    command = r'cat a\ b.md src/"my dir"/x.md dir/it\'s.md'
    # 実行
    result = extract_read_paths(command, tmp_path, READ_COMMANDS)
    # 検証
    assert result == [
        str(tmp_path / "a b.md"),
        str(tmp_path / "src" / "my dir" / "x.md"),
        str(tmp_path / "dir" / "it's.md"),
    ]


def test_extract_read_paths_when_escaped_glob(tmp_path: Path) -> None:
    """引用符の中と `\\` の直後の glob の文字は文字どおりに扱う（正常系）。"""
    # 準備
    (tmp_path / "[x].md").write_text("# bracket\n", encoding="utf-8")
    (tmp_path / "*.md").write_text("# star\n", encoding="utf-8")
    (tmp_path / "x.md").write_text("# x\n", encoding="utf-8")
    (tmp_path / "a.md").write_text("# a\n", encoding="utf-8")
    command = r'cat "[x].md" \*.md'
    # 実行
    result = extract_read_paths(command, tmp_path, READ_COMMANDS)
    # 検証
    assert result == [str(tmp_path / "[x].md"), str(tmp_path / "*.md")]


@pytest.mark.parametrize(
    "command",
    [
        pytest.param('cd "dir[1]" && cat r.md', id="quoted"),
        pytest.param(r"cd dir\[1\] && cat r.md", id="escaped"),
    ],
)
def test_extract_read_paths_when_cd_literal_glob(tmp_path: Path, command: str) -> None:
    """引用符で包んだ・エスケープした glob の文字を含むフォルダへ移る cd の後の読むコマンドを解く（正常系）。"""
    # 準備
    (tmp_path / "dir[1]").mkdir()
    (tmp_path / "dir[1]" / "r.md").write_text("# r\n", encoding="utf-8")
    # 実行
    result = extract_read_paths(command, tmp_path, READ_COMMANDS)
    # 検証
    assert result == [str(tmp_path / "dir[1]" / "r.md")]


def test_search_output_base(tmp_path: Path) -> None:
    """検索のコマンドの基準を返却する（正常系）。"""
    # 実行
    result = service.search_output_base("find src -type f | head", tmp_path)
    # 検証
    assert result == tmp_path


def test_search_output_base_when_cd(tmp_path: Path) -> None:
    """cd で基準を動かす（正常系）。"""
    # 準備
    (tmp_path / "sub").mkdir()
    # 実行
    result = service.search_output_base("cd sub && grep -rl foo .", tmp_path)
    # 検証
    assert result == tmp_path / "sub"


def test_search_output_base_when_ls_dir(tmp_path: Path) -> None:
    """ls のフォルダを基準にする（正常系）。"""
    # 準備
    (tmp_path / "src").mkdir()
    # 実行
    result = service.search_output_base("ls -1 src", tmp_path)
    # 検証
    assert result == tmp_path / "src"


@pytest.mark.parametrize(
    "command",
    [
        pytest.param("git merge main", id="git"),
        pytest.param("cat a.md", id="cat"),
        pytest.param("rgx foo", id="partial_name"),
    ],
)
def test_search_output_base_when_not_search(tmp_path: Path, command: str) -> None:
    """検索でないコマンドは None を返却する（正常系）。"""
    # 実行
    result = service.search_output_base(command, tmp_path)
    # 検証
    assert result is None


def test_search_output_base_when_unparsable(tmp_path: Path) -> None:
    """分けられないコマンドは例外を送出せず None を返却する（正常系）。"""
    # 実行
    result = service.search_output_base('grep "foo', tmp_path)
    # 検証
    assert result is None


def test_search_output_base_when_quoted_cd(tmp_path: Path) -> None:
    """引用符で包んだ cd の先を基準にする（正常系）。"""
    # 準備
    (tmp_path / "sub dir").mkdir()
    # 実行
    result = service.search_output_base('cd "sub dir" && grep -rl foo .', tmp_path)
    # 検証
    assert result == tmp_path / "sub dir"


def test_search_output_base_when_escaped_cd(tmp_path: Path) -> None:
    """エスケープした空白を含む cd の先を基準にする（正常系）。"""
    # 準備
    (tmp_path / "my dir").mkdir()
    # 実行
    result = service.search_output_base(r"cd my\ dir && grep -rl foo .", tmp_path)
    # 検証
    assert result == tmp_path / "my dir"


@pytest.mark.parametrize(
    "command",
    [
        pytest.param('cd "dir[1]" && ls', id="cd"),
        pytest.param('ls "dir[1]"', id="ls"),
    ],
)
def test_search_output_base_when_literal_glob(tmp_path: Path, command: str) -> None:
    """引用符で包んだ glob の文字を含む cd と ls のフォルダを基準にする（正常系）。"""
    # 準備
    (tmp_path / "dir[1]").mkdir()
    # 実行
    result = service.search_output_base(command, tmp_path)
    # 検証
    assert result == tmp_path / "dir[1]"


def test_extract_result_paths(tmp_path: Path) -> None:
    """パスだけの行と `{パス}:…` の行を取得する（正常系）。"""
    # 準備
    (tmp_path / "a.py").write_text("print()\n", encoding="utf-8")
    (tmp_path / "b.md").write_text("# b\n", encoding="utf-8")
    (tmp_path / "sub").mkdir()
    lines = ["a.py", "b.md:3:x", "b.md:1", "missing.py", "sub"]
    # 実行
    result = service.extract_result_paths(lines, tmp_path)
    # 検証
    assert result.paths == (str(tmp_path / "a.py"), str(tmp_path / "b.md"))
    assert result.unchecked == 0


def test_extract_result_paths_when_colon_in_name(tmp_path: Path) -> None:
    """名前に `:` を含むファイルを行全体で取得する（正常系）。"""
    # 準備
    (tmp_path / "a:b.md").write_text("# ab\n", encoding="utf-8")
    # 実行
    result = service.extract_result_paths(["a:b.md"], tmp_path)
    # 検証
    assert result.paths == (str(tmp_path / "a:b.md"),)


def test_extract_result_paths_when_over_limit(
    tmp_path: Path,
    make_files: Callable[[int], list[str]],
) -> None:
    """上限を超えた分を件数にする（正常系）。"""
    # 準備
    lines = make_files(105)
    # 実行
    result = service.extract_result_paths(lines, tmp_path, limit=100)
    # 検証
    assert len(result.paths) == 100
    assert result.paths[0] == str(tmp_path / "f000.md")
    assert result.paths[-1] == str(tmp_path / "f099.md")
    assert result.unchecked == 5


def test_extract_read_paths_when_heredoc_has_quote(tmp_path: Path) -> None:
    """本文に引用符があるヒアドキュメントの後ろのコマンドからパスを取り出す（正常系）。"""
    # 準備
    (tmp_path / "a.md").write_text("# a\n", encoding="utf-8")
    command = "cat > b.txt <<'EOF'\nIt doesn't work\nEOF\ncat a.md"
    # 実行・検証
    assert extract_read_paths(command, tmp_path, READ_COMMANDS) == [str(tmp_path / "a.md")]


def test_extract_read_paths_when_redirect(tmp_path: Path) -> None:
    """リダイレクトの番号・対象を読み込む対象にせず、後ろの引数は同じコマンドの引数にする（正常系）。"""
    # 準備
    for name in ("a.md", "b.md", "out.md", "2"):
        (tmp_path / name).write_text("# f\n", encoding="utf-8")
    # 実行
    result = extract_read_paths("cat a.md 2>/dev/null b.md > out.md", tmp_path, READ_COMMANDS)
    # 検証
    assert result == [str(tmp_path / "a.md"), str(tmp_path / "b.md")]


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        pytest.param(
            "cd x && gh issue create --body-file /tmp/a.md | cat; ls",
            ("cd x", "gh issue create --body-file /tmp/a.md", "cat", "ls"),
            id="operators",
        ),
        pytest.param("cd x\ngh issue create", ("cd x", "gh issue create"), id="newline"),
        pytest.param("sleep 1 & gh issue create", ("sleep 1", "gh issue create"), id="background"),
        pytest.param(
            "echo $(gh issue create)", ("echo $", "gh issue create"), id="command_substitution"
        ),
        pytest.param("", (), id="empty"),
    ],
)
def test_command_texts(command: str, expected: tuple[str, ...]) -> None:
    """つないだコマンドを区切る（正常系）。"""
    # 実行・検証
    assert service.command_texts(command) == expected


@pytest.mark.parametrize(
    "command",
    [
        pytest.param('GH_TOKEN=x A="1 2" gh issue create', id="assignment"),
        pytest.param("if true; then gh issue create; fi", id="then"),
        pytest.param("! time gh issue create", id="not_time"),
        pytest.param("{ gh issue create; }", id="group"),
    ],
)
def test_command_texts_when_prefixed(command: str) -> None:
    """代入と予約語を除く（正常系）。"""
    # 実行・検証
    assert "gh issue create" in service.command_texts(command)


@pytest.mark.parametrize(
    "command",
    [
        pytest.param("env A=1 gh issue create", id="env"),
        pytest.param("timeout 30 gh issue create", id="timeout"),
        pytest.param("sudo gh issue create", id="sudo"),
        pytest.param("echo a | xargs gh issue create", id="xargs"),
        pytest.param('bash -c "gh issue create"', id="bash_c"),
    ],
)
def test_command_texts_when_other_prefix(command: str) -> None:
    """`env`・`timeout`・`sudo`・`xargs`・`bash -c` は除かない（正常系）。"""
    # 実行
    texts = service.command_texts(command)
    # 検証
    assert texts
    assert not any(text.startswith("gh issue create") for text in texts)


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        pytest.param(
            'gh issue create --title "a* b?"', ("gh issue create --title a* b?",), id="glob"
        ),
        pytest.param(
            'git commit -m "gh issue create; [x]"',
            ("git commit -m gh issue create; [x]",),
            id="operator",
        ),
    ],
)
def test_command_texts_when_quoted(command: str, expected: tuple[str, ...]) -> None:
    """引用符の中は 1 つの単語のまま、記号を入力の文字で残す（正常系）。"""
    # 実行・検証
    assert service.command_texts(command) == expected


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        pytest.param("gh pr merge 2>&1", ("gh pr merge",), id="number"),
        pytest.param(
            "gh pr merge 5 > a.txt --squash", ("gh pr merge 5 --squash",), id="spaced_number"
        ),
        pytest.param("gh pr merge &> a.txt", ("gh pr merge",), id="both_outputs"),
        pytest.param("cat <<< x", ("cat",), id="here_string"),
    ],
)
def test_command_texts_when_redirect(command: str, expected: tuple[str, ...]) -> None:
    """リダイレクトの番号・記号・対象を除き、空白を挟む数字は残す（正常系）。"""
    # 実行・検証
    assert service.command_texts(command) == expected


def test_command_texts_when_process_substitution() -> None:
    """プロセス置換の中のコマンドを区切る（正常系）。"""
    # 実行・検証
    assert service.command_texts("diff <(gh issue list) a") == ("diff", "gh issue list", "a")


def test_command_texts_when_heredoc() -> None:
    """引用符の外で始まるヒアドキュメントの本文を除く（正常系）。"""
    # 準備
    command = "cat <<'EOF' > a.md\ngh issue create\nEOF\n"
    # 実行・検証
    assert service.command_texts(command) == ("cat",)


@pytest.mark.parametrize(
    "body",
    [
        pytest.param("It doesn't work", id="single_quote"),
        pytest.param('5" wide', id="double_quote"),
        pytest.param("a \\", id="backslash"),
    ],
)
@pytest.mark.parametrize(
    ("operator", "terminator"),
    [
        pytest.param("<<'EOF'", "EOF", id="quoted"),
        pytest.param("<<EOF", "EOF", id="plain"),
        pytest.param('<<-"EOF"', "\tEOF", id="strip_tabs"),
    ],
)
def test_command_texts_when_heredoc_has_quote(operator: str, terminator: str, body: str) -> None:
    """本文に引用符か `\\` があっても、後ろのコマンドを返却する（正常系）。"""
    # 準備
    command = f"cat > /tmp/b.md {operator}\n{body}\n{terminator}\ngh issue create -F /tmp/b.md"
    # 実行・検証
    assert service.command_texts(command) == ("cat", "gh issue create -F /tmp/b.md")


def test_command_texts_when_heredoc_repeated() -> None:
    """1 行に 2 つ宣言したヒアドキュメントの本文を、宣言の順に除く（正常系）。"""
    # 準備
    command = "cat <<A <<B\nit's\nA\n5\"\nB\ngh issue create"
    # 実行・検証
    assert service.command_texts(command) == ("cat", "gh issue create")


@pytest.mark.parametrize("body", ["it's", 'say "don\'t"', '5" wide'])
def test_command_texts_when_heredoc_in_double_quotes(body: str) -> None:
    """二重引用符の中のコマンド置換の本文は単語の一部として残し、後ろのコマンドを返却する（正常系）。"""
    # 準備
    document = f"$(cat <<'EOF'\n{body}\nEOF\n)"
    command = f'git commit -m "{document}" && gh issue create'
    # 実行・検証
    assert service.command_texts(command) == (f"git commit -m {document}", "gh issue create")


@pytest.mark.parametrize(
    "command",
    [
        pytest.param("echo $((1<<2))\ngh issue create", id="shift"),
        pytest.param('echo "a << b"\ngh issue create', id="quoted"),
        pytest.param('cat <<< "it\'s"\ngh issue create', id="here_string"),
    ],
)
def test_command_texts_when_not_heredoc(command: str) -> None:
    """ヒアドキュメントでない `<<` の後ろの行を捨てない（正常系）。"""
    # 実行・検証
    assert service.command_texts(command)[-1] == "gh issue create"


def test_command_texts_when_unparsable() -> None:
    """分けられないコマンドは入力の全体を返却する（正常系）。"""
    # 準備
    command = 'gh issue create --title "a'
    # 実行・検証
    assert service.command_texts(command) == (command,)


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        pytest.param(
            'gh issue create --title "|" --body x',
            ("gh issue create --title | --body x",),
            id="pipe",
        ),
        pytest.param('gh issue create -t ">" -b y', ("gh issue create -t > -b y",), id="redirect"),
        pytest.param(
            'gh issue create --title "" --label x',
            ("gh issue create --title  --label x",),
            id="empty_word",
        ),
        pytest.param(
            "find . -exec gh issue create \\; ; ls",
            ("find . -exec gh issue create ;", "ls"),
            id="escaped",
        ),
    ],
)
def test_command_texts_when_quoted_operator(command: str, expected: tuple[str, ...]) -> None:
    """引用符の中か `\\` の直後の記号と、空の文字列を区切りにしない（正常系）。"""
    # 実行・検証
    assert service.command_texts(command) == expected


@pytest.mark.parametrize(
    "command",
    [
        pytest.param("cd x && cat a.md 2>/dev/null | head -5", id="cd_and_pipe"),
        pytest.param("for f in a b; do cat $f; done", id="for"),
    ],
)
def test_reads_only(command: str) -> None:
    """読み込むコマンドと cd だけなら True（正常系）。"""
    # 実行・検証
    assert service.reads_only(command, READ_COMMANDS) is True


@pytest.mark.parametrize(
    "command",
    [
        pytest.param("cat a.md && gh issue create", id="other_command"),
        pytest.param("cat a.md $(gh issue create)", id="command_substitution"),
        pytest.param("while gh issue create; do cat a; done", id="loop_condition"),
        pytest.param('cat "a', id="unparsable"),
        pytest.param("", id="empty"),
    ],
)
def test_reads_only_when_other_command(command: str) -> None:
    """ほかのコマンドを含めば False（正常系）。"""
    # 実行・検証
    assert service.reads_only(command, READ_COMMANDS) is False
