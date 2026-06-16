from __future__ import annotations

from pathlib import Path

import pytest

try:
    from buzz.transcript_importer import (
        TranscriptFormat,
        TranscriptImportError,
        export_transcript,
        import_transcript,
    )
except ModuleNotFoundError:
    TranscriptFormat = None
    TranscriptImportError = Exception
    export_transcript = None
    import_transcript = None


@pytest.fixture(autouse=True)
def require_transcript_importer() -> None:
    assert TranscriptFormat is not None, (
        "buzz.transcript_importer has not been implemented"
    )
    assert import_transcript is not None
    assert export_transcript is not None


# ============================================================
# Helpers
# ============================================================


def write_file(
    tmp_path: Path,
    filename: str,
    content: str,
    *,
    encoding: str = "utf-8",
) -> Path:
    """Create a temporary transcript file and return its path."""
    file_path = tmp_path / filename
    file_path.write_text(content, encoding=encoding)
    return file_path


# ============================================================
# TXT import
# ============================================================


def test_import_txt_file(tmp_path: Path) -> None:
    file_path = write_file(
        tmp_path,
        "transcript.txt",
        "Hello world.\nThis is a plain text transcript.",
    )

    transcript = import_transcript(file_path)

    assert transcript.format is TranscriptFormat.TXT
    assert transcript.source_path == file_path
    assert len(transcript.segments) == 1

    segment = transcript.segments[0]

    assert segment.text == "Hello world.\nThis is a plain text transcript."
    assert segment.start_time is None
    assert segment.end_time is None


def test_import_txt_preserves_unicode(tmp_path: Path) -> None:
    file_path = write_file(
        tmp_path,
        "unicode.txt",
        "مرحبا بالعالم\nBonjour le monde\nHello world 🌍",
    )

    transcript = import_transcript(file_path)

    assert len(transcript.segments) == 1
    assert transcript.segments[0].text == (
        "مرحبا بالعالم\nBonjour le monde\nHello world 🌍"
    )


# ============================================================
# SRT import
# ============================================================


def test_import_srt_file(tmp_path: Path) -> None:
    file_path = write_file(
        tmp_path,
        "transcript.srt",
        """1
00:00:01,000 --> 00:00:03,500
Hello world.

2
00:00:04,000 --> 00:00:06,250
This is the second subtitle.
""",
    )

    transcript = import_transcript(file_path)

    assert transcript.format is TranscriptFormat.SRT
    assert len(transcript.segments) == 2

    first = transcript.segments[0]
    assert first.text == "Hello world."
    assert first.start_time == pytest.approx(1.0)
    assert first.end_time == pytest.approx(3.5)

    second = transcript.segments[1]
    assert second.text == "This is the second subtitle."
    assert second.start_time == pytest.approx(4.0)
    assert second.end_time == pytest.approx(6.25)


def test_import_srt_multiline_cue(tmp_path: Path) -> None:
    file_path = write_file(
        tmp_path,
        "multiline.srt",
        """1
00:00:01,000 --> 00:00:05,000
This subtitle has
multiple lines
of text.
""",
    )

    transcript = import_transcript(file_path)

    assert len(transcript.segments) == 1
    assert transcript.segments[0].text == (
        "This subtitle has\nmultiple lines\nof text."
    )


def test_import_srt_supports_windows_line_endings(tmp_path: Path) -> None:
    content = (
        "1\r\n"
        "00:00:01,000 --> 00:00:02,000\r\n"
        "First subtitle.\r\n"
        "\r\n"
        "2\r\n"
        "00:00:03,000 --> 00:00:04,000\r\n"
        "Second subtitle.\r\n"
    )

    file_path = write_file(tmp_path, "windows.srt", content)

    transcript = import_transcript(file_path)

    assert len(transcript.segments) == 2
    assert transcript.segments[0].text == "First subtitle."
    assert transcript.segments[1].text == "Second subtitle."


def test_import_srt_preserves_source_path(tmp_path: Path) -> None:
    file_path = write_file(
        tmp_path,
        "source-path.srt",
        """1
00:00:01,000 --> 00:00:02,000
Hello.
""",
    )

    transcript = import_transcript(file_path)

    assert transcript.source_path == file_path


# ============================================================
# WebVTT import
# ============================================================


def test_import_webvtt_file(tmp_path: Path) -> None:
    file_path = write_file(
        tmp_path,
        "transcript.vtt",
        """WEBVTT

00:00:01.000 --> 00:00:03.500
Hello from WebVTT.

00:00:04.000 --> 00:00:06.250
This is another cue.
""",
    )

    transcript = import_transcript(file_path)

    assert transcript.format is TranscriptFormat.VTT
    assert len(transcript.segments) == 2

    first = transcript.segments[0]
    assert first.text == "Hello from WebVTT."
    assert first.start_time == pytest.approx(1.0)
    assert first.end_time == pytest.approx(3.5)

    second = transcript.segments[1]
    assert second.text == "This is another cue."
    assert second.start_time == pytest.approx(4.0)
    assert second.end_time == pytest.approx(6.25)


def test_import_webvtt_with_cue_identifier_and_settings(
    tmp_path: Path,
) -> None:
    file_path = write_file(
        tmp_path,
        "identified.vtt",
        """WEBVTT

intro-cue
00:00:01.000 --> 00:00:04.000 align:start position:10%
First line
Second line
""",
    )

    transcript = import_transcript(file_path)

    assert len(transcript.segments) == 1

    segment = transcript.segments[0]

    assert segment.identifier == "intro-cue"
    assert segment.text == "First line\nSecond line"
    assert segment.start_time == pytest.approx(1.0)
    assert segment.end_time == pytest.approx(4.0)


def test_webvtt_header_is_required(tmp_path: Path) -> None:
    file_path = write_file(
        tmp_path,
        "invalid.vtt",
        """00:00:01.000 --> 00:00:02.000
Missing WebVTT header.
""",
    )

    with pytest.raises(
        TranscriptImportError,
        match="WEBVTT",
    ):
        import_transcript(file_path)


def test_import_webvtt_rejects_invalid_time_range(
    tmp_path: Path,
) -> None:
    file_path = write_file(
        tmp_path,
        "invalid-range.vtt",
        """WEBVTT

00:00:05.000 --> 00:00:02.000
Invalid range.
""",
    )

    with pytest.raises(
        TranscriptImportError,
        match="time range",
    ):
        import_transcript(file_path)


def test_import_webvtt_preserves_source_path(tmp_path: Path) -> None:
    file_path = write_file(
        tmp_path,
        "source-path.vtt",
        """WEBVTT

00:00:01.000 --> 00:00:02.000
Hello.
""",
    )

    transcript = import_transcript(file_path)

    assert transcript.source_path == file_path


# ============================================================
# UTF-8 BOM handling
# ============================================================


@pytest.mark.parametrize(
    ("filename", "content", "expected_text"),
    [
        (
            "bom.txt",
            "Text with a byte-order mark.",
            "Text with a byte-order mark.",
        ),
        (
            "bom.srt",
            """1
00:00:01,000 --> 00:00:02,000
SRT with a byte-order mark.
""",
            "SRT with a byte-order mark.",
        ),
        (
            "bom.vtt",
            """WEBVTT

00:00:01.000 --> 00:00:02.000
VTT with a byte-order mark.
""",
            "VTT with a byte-order mark.",
        ),
    ],
)
def test_import_supports_utf8_bom(
    tmp_path: Path,
    filename: str,
    content: str,
    expected_text: str,
) -> None:
    file_path = write_file(
        tmp_path,
        filename,
        content,
        encoding="utf-8-sig",
    )

    transcript = import_transcript(file_path)

    assert transcript.segments[0].text == expected_text


# ============================================================
# Invalid input
# ============================================================


@pytest.mark.parametrize(
    "timestamp_line",
    [
        "not-a-time --> 00:00:02,000",
        "00:00:01,000 --> not-a-time",
        "00:61:01,000 --> 00:61:02,000",
        "00:00:03,000 --> 00:00:02,000",
        "00:00:01 --> 00:00:02",
    ],
)
def test_import_srt_rejects_invalid_timestamps(
    tmp_path: Path,
    timestamp_line: str,
) -> None:
    file_path = write_file(
        tmp_path,
        "invalid.srt",
        f"""1
{timestamp_line}
Invalid subtitle.
""",
    )

    with pytest.raises(
        TranscriptImportError,
        match="timestamp|time range",
    ):
        import_transcript(file_path)


def test_import_webvtt_rejects_invalid_timestamp(tmp_path: Path) -> None:
    file_path = write_file(
        tmp_path,
        "invalid.vtt",
        """WEBVTT

invalid --> 00:00:03.000
Invalid cue.
""",
    )

    with pytest.raises(
        TranscriptImportError,
        match="timestamp",
    ):
        import_transcript(file_path)


@pytest.mark.parametrize(
    "filename",
    [
        "empty.txt",
        "empty.srt",
        "empty.vtt",
    ],
)
def test_import_rejects_empty_files(
    tmp_path: Path,
    filename: str,
) -> None:
    file_path = write_file(tmp_path, filename, "")

    with pytest.raises(
        TranscriptImportError,
        match="empty",
    ):
        import_transcript(file_path)


def test_import_rejects_whitespace_only_file(tmp_path: Path) -> None:
    file_path = write_file(
        tmp_path,
        "whitespace.txt",
        "   \n\n\t",
    )

    with pytest.raises(
        TranscriptImportError,
        match="empty",
    ):
        import_transcript(file_path)


@pytest.mark.parametrize(
    "filename",
    [
        "whitespace.srt",
        "whitespace.vtt",
    ],
)
def test_import_rejects_whitespace_only_timed_files(
    tmp_path: Path,
    filename: str,
) -> None:
    file_path = write_file(
        tmp_path,
        filename,
        " \n\t\n ",
    )

    with pytest.raises(
        TranscriptImportError,
        match="empty",
    ):
        import_transcript(file_path)


@pytest.mark.parametrize(
    "filename",
    [
        "transcript.docx",
        "transcript.pdf",
        "transcript.json",
        "transcript.csv",
    ],
)
def test_import_rejects_unsupported_extension(
    tmp_path: Path,
    filename: str,
) -> None:
    file_path = write_file(
        tmp_path,
        filename,
        "Unsupported content",
    )

    with pytest.raises(
        TranscriptImportError,
        match="unsupported",
    ):
        import_transcript(file_path)


def test_import_rejects_missing_file(tmp_path: Path) -> None:
    missing_file = tmp_path / "missing.srt"

    with pytest.raises(
        TranscriptImportError,
        match="not found|does not exist",
    ):
        import_transcript(missing_file)


def test_srt_rejects_incomplete_cue(tmp_path: Path) -> None:
    file_path = write_file(
        tmp_path,
        "incomplete.srt",
        """1
00:00:01,000 --> 00:00:03,000
""",
    )

    with pytest.raises(
        TranscriptImportError,
        match="cue|text|incomplete",
    ):
        import_transcript(file_path)


# ============================================================
# Import/export compatibility
# ============================================================


def test_txt_import_export_round_trip(tmp_path: Path) -> None:
    source_path = write_file(
        tmp_path,
        "source.txt",
        "First line.\nSecond line.\nUnicode: مرحبا 🌍",
    )

    original = import_transcript(source_path)
    exported_path = tmp_path / "exported.txt"

    export_transcript(
        transcript=original,
        output_path=exported_path,
        output_format=TranscriptFormat.TXT,
    )

    imported_again = import_transcript(exported_path)

    assert imported_again.format is TranscriptFormat.TXT
    assert len(imported_again.segments) == 1
    assert imported_again.segments[0].text == original.segments[0].text


def test_txt_round_trip_preserves_surrounding_whitespace(
    tmp_path: Path,
) -> None:
    content = "\n First line.\nSecond line. \n\n"
    source_path = write_file(tmp_path, "whitespace.txt", content)

    original = import_transcript(source_path)
    exported_path = tmp_path / "whitespace-exported.txt"

    export_transcript(
        transcript=original,
        output_path=exported_path,
        output_format=TranscriptFormat.TXT,
    )

    imported_again = import_transcript(exported_path)

    assert original.segments[0].text == content
    assert exported_path.read_text(encoding="utf-8") == content
    assert imported_again.segments[0].text == content


def test_srt_import_export_round_trip(tmp_path: Path) -> None:
    source_path = write_file(
        tmp_path,
        "source.srt",
        """1
00:00:01,000 --> 00:00:03,500
Hello world.

2
00:00:04,000 --> 00:00:06,250
Second subtitle
with multiple lines.
""",
    )

    original = import_transcript(source_path)

    exported_path = tmp_path / "exported.srt"

    export_transcript(
        transcript=original,
        output_path=exported_path,
        output_format=TranscriptFormat.SRT,
    )

    imported_again = import_transcript(exported_path)

    assert len(imported_again.segments) == len(original.segments)

    for expected, actual in zip(
        original.segments,
        imported_again.segments,
        strict=True,
    ):
        assert actual.start_time == pytest.approx(expected.start_time)
        assert actual.end_time == pytest.approx(expected.end_time)
        assert actual.text == expected.text


def test_webvtt_import_export_round_trip(tmp_path: Path) -> None:
    source_path = write_file(
        tmp_path,
        "source.vtt",
        """WEBVTT

00:00:01.000 --> 00:00:03.500
Hello from WebVTT.

00:00:04.000 --> 00:00:06.250
Another WebVTT cue.
""",
    )

    original = import_transcript(source_path)

    exported_path = tmp_path / "exported.vtt"

    export_transcript(
        transcript=original,
        output_path=exported_path,
        output_format=TranscriptFormat.VTT,
    )

    imported_again = import_transcript(exported_path)

    assert len(imported_again.segments) == len(original.segments)

    for expected, actual in zip(
        original.segments,
        imported_again.segments,
        strict=True,
    ):
        assert actual.start_time == pytest.approx(expected.start_time)
        assert actual.end_time == pytest.approx(expected.end_time)
        assert actual.text == expected.text

