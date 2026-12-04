"""Unit tests for backend/files/names.py: segment(), numbered() and free()."""

from __future__ import annotations

from pathlib import Path

import pytest

from backend.files.names import MAX_SEGMENT, free, numbered, segment

# --- segment() ----------------------------------------------------------------------------------


def test_plain_name_is_unchanged() -> None:
    assert segment("Folie 1.pdf") == "Folie 1.pdf"


@pytest.mark.parametrize("char", list('<>:"/\\|?*'))
def test_each_forbidden_character_becomes_underscore(char: str) -> None:
    assert segment(f"a{char}b") == "a_b"


def test_all_forbidden_characters_together() -> None:
    assert segment('<>:"/\\|?*') == "_" * 9


@pytest.mark.parametrize("control", ["\x00", "\x1f", "\x7f"])
def test_control_characters_are_dropped(control: str) -> None:
    assert segment(f"a{control}b.pdf") == "ab.pdf"


def test_tab_and_line_breaks_become_one_space() -> None:
    assert segment("a\tb") == "a b"
    assert segment("a\r\n\nb") == "a b"
    assert segment("\tWoche 1\n.pdf") == "Woche 1 .pdf"
    assert segment("a\x1cb\x85c") == "abc"  # other controls, even "whitespace" ones, are dropped


@pytest.mark.parametrize("name", ["COM¹", "lpt².txt", "COM³.pdf"])
def test_superscript_device_names_are_reserved_too(name: str) -> None:
    assert segment(name) == "_" + name


@pytest.mark.parametrize("fmt", ["\u202e", "\u200b", "\ufeff"])
def test_format_characters_are_dropped(fmt: str) -> None:
    assert segment(f"fdp{fmt}.exe") == "fdp.exe"


def test_text_direction_override_cannot_disguise_extension() -> None:
    # U+202E would make "fdp.exe" display as "exe.fdp" on screen; the override is removed.
    assert segment("invoice\u202egpj.exe") == "invoicegpj.exe"


def test_nfc_normalisation_composes_combining_diaeresis() -> None:
    decomposed = "U\u0308bung.pdf"  # "U" followed by COMBINING DIAERESIS
    assert decomposed != "\u00dcbung.pdf"
    assert segment(decomposed) == "\u00dcbung.pdf"


def test_whitespace_runs_collapse_to_one_space() -> None:
    assert segment("a   b") == "a b"
    assert segment("a \t \n b") == "a b"  # tab and newline become spaces, then all collapse
    assert segment("a\u2003\u2003b") == "a b"  # EM SPACE is Unicode whitespace


def test_leading_and_trailing_spaces_and_dots_are_stripped() -> None:
    assert segment("  .hidden. ") == "hidden"
    assert segment(" . name . ") == "name"


@pytest.mark.parametrize("name", ["", "   ", ".", "..", "...", " . . ", "\x00"])
def test_name_empty_after_cleaning_gets_fallback(name: str) -> None:
    assert segment(name) == "_"


def test_custom_fallback_is_returned_when_empty() -> None:
    assert segment("", "Folder") == "Folder"
    assert segment(" . ", fallback="Folder") == "Folder"


def test_custom_fallback_is_ignored_for_a_usable_name() -> None:
    assert segment("Blatt", "Folder") == "Blatt"


def test_parent_reference_loses_its_separator_and_leading_dots() -> None:
    # "/" becomes "_", giving ".._x"; the leading dots are then stripped.
    assert segment("../x") == "_x"


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("CON", "_CON"),
        ("con.txt", "_con.txt"),
        ("LPT9.pdf", "_LPT9.pdf"),
        ("COM1", "_COM1"),
        ("nul", "_nul"),
        ("Aux.tar.gz", "_Aux.tar.gz"),
        ("CON.", "_CON"),
        ("CONSOLE.txt", "CONSOLE.txt"),
        ("COM10", "COM10"),
        ("LPT0", "LPT0"),
    ],
)
def test_reserved_windows_names_get_underscore_prefix(name: str, expected: str) -> None:
    assert segment(name) == expected


def test_long_name_with_extension_is_cut_and_keeps_extension() -> None:
    result = segment("a" * 300 + ".pdf")
    assert len(result) == MAX_SEGMENT
    assert result == "a" * (MAX_SEGMENT - len(".pdf")) + ".pdf"


def test_long_name_without_dot_is_cut_to_max() -> None:
    assert segment("a" * 300) == "a" * MAX_SEGMENT


def test_long_extension_longer_than_ten_is_not_kept() -> None:
    assert segment("a" * 200 + "." + "b" * 20) == "a" * MAX_SEGMENT


def test_cut_never_ends_with_space() -> None:
    # The cut lands right after a space; the space is removed.
    assert segment("a" * 119 + " " + "b" * 50) == "a" * 119


def test_cut_never_ends_with_dot() -> None:
    # The cut lands on the dot of an over-long extension; the dot is removed.
    assert segment("a" * 119 + "." + "b" * 20) == "a" * 119


NASTY_INPUTS = [
    "a/../b",
    "..\\..\\x",
    "C:\\Windows",
    "\u202efdp.exe",
    "x" * 500,
    "nul",
    " . . ",
    "../../etc/passwd",
    "..",
    ".",
    "",
    "\x00",
    "CON.",
    'a\\b/c:d*e?f"g<h>i|j',
    "\u200b.",
    "\ufeff..\\x",
    "a" * 300 + ".pdf",
    "...",
    " ",
]


@pytest.mark.parametrize("raw", NASTY_INPUTS)
def test_result_is_one_safe_segment_inside_the_folder(raw: str) -> None:
    result = segment(raw)
    assert "/" not in result
    assert "\\" not in result
    assert result not in (".", "..")
    assert len(result) <= MAX_SEGMENT
    assert Path(result).parts == (result,)
    assert (Path("base") / result).parent == Path("base")


# --- numbered() ---------------------------------------------------------------------------------


def test_numbered_one_returns_the_path_itself() -> None:
    path = Path("d/Folie.pdf")
    assert numbered(path, 1) == path


@pytest.mark.parametrize(
    ("path", "n", "expected"),
    [
        ("d/Folie.pdf", 2, "d/Folie (2).pdf"),
        ("d/README", 3, "d/README (3)"),
        ("d/.env", 2, "d/.env (2)"),
        ("d/a.tar.gz", 2, "d/a.tar (2).gz"),
    ],
)
def test_numbered_inserts_number_before_last_extension(path: str, n: int, expected: str) -> None:
    assert numbered(Path(path), n) == Path(expected)


# --- free() -------------------------------------------------------------------------------------


def test_free_returns_path_when_nothing_is_taken() -> None:
    assert free(Path("d/x.pdf"), lambda p: False) == Path("d/x.pdf")


def test_free_skips_taken_names() -> None:
    taken = {Path("d/x.pdf"), Path("d/x (2).pdf")}
    assert free(Path("d/x.pdf"), lambda p: p in taken) == Path("d/x (3).pdf")


def test_free_default_checks_the_filesystem(tmp_path: Path) -> None:
    target = tmp_path / "f.txt"
    target.write_text("taken", encoding="utf-8")
    assert free(target) == tmp_path / "f (2).txt"


def test_free_default_returns_path_when_file_does_not_exist(tmp_path: Path) -> None:
    target = tmp_path / "new.txt"
    assert free(target) == target


def test_free_raises_when_every_name_is_taken() -> None:
    with pytest.raises(OSError):
        free(Path("d/x.pdf"), lambda p: True)
