from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Iterable


class TranscriptFormat(Enum):
    TXT = "txt"
    SRT = "srt"
    VTT = "vtt"


class TranscriptImportError(ValueError):
    """Raised when a transcript file cannot be imported or exported."""


@dataclass(slots=True)
class TranscriptSegment:
    text: str
    start_time: float | None = None
    end_time: float | None = None
    identifier: str | None = None
    settings: str | None = None


@dataclass(slots=True)
class ImportedTranscript:
    format: TranscriptFormat
    source_path: str | Path
    segments: list[TranscriptSegment] = field(default_factory=list)


_SRT_TIMESTAMP_PATTERN = re.compile(
    r"^(?P<start>\d{2}:\d{2}:\d{2},\d{3})"
    r"\s*-->\s*"
    r"(?P<end>\d{2}:\d{2}:\d{2},\d{3})$"
)

_VTT_TIMESTAMP_PATTERN = re.compile(
    r"^(?P<start>(?:\d{2}:)?\d{2}:\d{2}\.\d{3})"
    r"\s*-->\s*"
    r"(?P<end>(?:\d{2}:)?\d{2}:\d{2}\.\d{3})"
    r"(?:\s+(?P<settings>.*))?$"
)


def _detect_format(path: Path) -> TranscriptFormat:
    extension = path.suffix.lower()

    mapping = {
        ".txt": TranscriptFormat.TXT,
        ".srt": TranscriptFormat.SRT,
        ".vtt": TranscriptFormat.VTT,
    }

    try:
        return mapping[extension]
    except KeyError as exc:
        raise TranscriptImportError(
            f"unsupported transcript extension: {extension or '(none)'}"
        ) from exc


def _read_text(path: Path) -> str:
    if not path.exists():
        raise TranscriptImportError(
            f"transcript file not found or does not exist: {path}"
        )

    if not path.is_file():
        raise TranscriptImportError(
            f"transcript path does not reference a file: {path}"
        )

    try:
        # utf-8-sig supports normal UTF-8 files and removes an optional BOM.
        content = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as exc:
        raise TranscriptImportError(
            f"unable to decode transcript as UTF-8: {path}"
        ) from exc
    except OSError as exc:
        raise TranscriptImportError(
            f"unable to read transcript file: {path}"
        ) from exc

    # Normalize Windows and old Mac line endings.
    content = content.replace("\r\n", "\n").replace("\r", "\n")

    if not content.strip():
        raise TranscriptImportError("transcript file is empty")

    return content


def _parse_timestamp(
    value: str,
    *,
    separator: str,
) -> float:
    parts = value.split(":")

    if len(parts) == 3:
        hours_text, minutes_text, seconds_text = parts
    elif len(parts) == 2:
        hours_text = "0"
        minutes_text, seconds_text = parts
    else:
        raise TranscriptImportError(f"invalid timestamp: {value}")

    if separator not in seconds_text:
        raise TranscriptImportError(f"invalid timestamp: {value}")

    seconds_integer_text, milliseconds_text = seconds_text.split(separator, 1)

    try:
        hours = int(hours_text)
        minutes = int(minutes_text)
        seconds = int(seconds_integer_text)
        milliseconds = int(milliseconds_text)
    except ValueError as exc:
        raise TranscriptImportError(f"invalid timestamp: {value}") from exc

    if hours < 0:
        raise TranscriptImportError(f"invalid timestamp: {value}")

    if not 0 <= minutes <= 59:
        raise TranscriptImportError(f"invalid timestamp: {value}")

    if not 0 <= seconds <= 59:
        raise TranscriptImportError(f"invalid timestamp: {value}")

    if len(milliseconds_text) != 3 or not 0 <= milliseconds <= 999:
        raise TranscriptImportError(f"invalid timestamp: {value}")

    return (
        hours * 3600
        + minutes * 60
        + seconds
        + milliseconds / 1000
    )


def _validate_time_range(
    start_time: float,
    end_time: float,
) -> None:
    if end_time < start_time:
        raise TranscriptImportError(
            "invalid time range: end timestamp occurs before start timestamp"
        )


def _split_blocks(content: str) -> list[str]:
    return [
        block.strip("\n")
        for block in re.split(r"\n[ \t]*\n", content.strip())
        if block.strip()
    ]


def _parse_txt(
    content: str,
    path: Path,
) -> ImportedTranscript:
    return ImportedTranscript(
        format=TranscriptFormat.TXT,
        source_path=path,
        segments=[
            TranscriptSegment(
                text=content,
                start_time=None,
                end_time=None,
            )
        ],
    )


def _parse_srt(
    content: str,
    path: Path,
) -> ImportedTranscript:
    blocks = _split_blocks(content)
    segments: list[TranscriptSegment] = []

    for block_number, block in enumerate(blocks, start=1):
        lines = block.split("\n")

        if not lines:
            continue

        line_index = 0

        # Standard SRT files begin each cue with a numeric sequence number.
        if lines[0].strip().isdigit():
            line_index = 1

        if line_index >= len(lines):
            raise TranscriptImportError(
                f"incomplete SRT cue at block {block_number}"
            )

        timestamp_line = lines[line_index].strip()
        timestamp_match = _SRT_TIMESTAMP_PATTERN.fullmatch(timestamp_line)

        if timestamp_match is None:
            raise TranscriptImportError(
                f"invalid SRT timestamp at block {block_number}: "
                f"{timestamp_line}"
            )

        start_time = _parse_timestamp(
            timestamp_match.group("start"),
            separator=",",
        )
        end_time = _parse_timestamp(
            timestamp_match.group("end"),
            separator=",",
        )

        _validate_time_range(start_time, end_time)

        text_lines = lines[line_index + 1 :]
        text = "\n".join(text_lines).strip()

        if not text:
            raise TranscriptImportError(
                f"incomplete SRT cue or missing text at block {block_number}"
            )

        segments.append(
            TranscriptSegment(
                text=text,
                start_time=start_time,
                end_time=end_time,
            )
        )

    if not segments:
        raise TranscriptImportError(
            "SRT transcript does not contain any valid cue"
        )

    return ImportedTranscript(
        format=TranscriptFormat.SRT,
        source_path=path,
        segments=segments,
    )


def _parse_vtt(
    content: str,
    path: Path,
) -> ImportedTranscript:
    lines = content.split("\n")

    if not lines or lines[0].strip() != "WEBVTT":
        raise TranscriptImportError(
            "invalid WebVTT file: WEBVTT header is required"
        )

    body = "\n".join(lines[1:]).strip()

    if not body:
        raise TranscriptImportError(
            "WebVTT transcript is empty and contains no cue"
        )

    blocks = _split_blocks(body)
    segments: list[TranscriptSegment] = []

    for block_number, block in enumerate(blocks, start=1):
        cue_lines = block.split("\n")

        if not cue_lines:
            continue

        first_line = cue_lines[0].strip()

        # Ignore common WebVTT metadata blocks.
        if (
            first_line.startswith("NOTE")
            or first_line == "STYLE"
            or first_line == "REGION"
        ):
            continue

        identifier: str | None = None
        timestamp_index = 0

        if "-->" not in first_line:
            identifier = first_line or None
            timestamp_index = 1

        if timestamp_index >= len(cue_lines):
            raise TranscriptImportError(
                f"incomplete WebVTT cue at block {block_number}"
            )

        timestamp_line = cue_lines[timestamp_index].strip()
        timestamp_match = _VTT_TIMESTAMP_PATTERN.fullmatch(timestamp_line)

        if timestamp_match is None:
            raise TranscriptImportError(
                f"invalid WebVTT timestamp at block {block_number}: "
                f"{timestamp_line}"
            )

        start_time = _parse_timestamp(
            timestamp_match.group("start"),
            separator=".",
        )
        end_time = _parse_timestamp(
            timestamp_match.group("end"),
            separator=".",
        )

        _validate_time_range(start_time, end_time)

        text_lines = cue_lines[timestamp_index + 1 :]
        text = "\n".join(text_lines).strip()

        if not text:
            raise TranscriptImportError(
                f"incomplete WebVTT cue or missing text at block "
                f"{block_number}"
            )

        segments.append(
            TranscriptSegment(
                text=text,
                start_time=start_time,
                end_time=end_time,
                identifier=identifier,
                settings=timestamp_match.group("settings"),
            )
        )

    if not segments:
        raise TranscriptImportError(
            "WebVTT transcript does not contain any valid cue"
        )

    return ImportedTranscript(
        format=TranscriptFormat.VTT,
        source_path=path,
        segments=segments,
    )


def import_transcript(
    file_path: str | Path,
) -> ImportedTranscript:
    # Use Path internally for filesystem work, but preserve the exact object
    # supplied by the caller in ImportedTranscript.source_path.
    path = Path(file_path)
    transcript_format = _detect_format(path)
    content = _read_text(path)

    if transcript_format is TranscriptFormat.TXT:
        transcript = _parse_txt(content, path)
    elif transcript_format is TranscriptFormat.SRT:
        transcript = _parse_srt(content, path)
    elif transcript_format is TranscriptFormat.VTT:
        transcript = _parse_vtt(content, path)
    else:
        raise TranscriptImportError(
            f"unsupported transcript format: {transcript_format}"
        )

    transcript.source_path = file_path
    return transcript


def _validate_export_segments(
    segments: Iterable[TranscriptSegment],
    *,
    require_timestamps: bool,
) -> list[TranscriptSegment]:
    segment_list = list(segments)

    if not segment_list:
        raise TranscriptImportError(
            "cannot export an empty transcript"
        )

    for index, segment in enumerate(segment_list, start=1):
        if not segment.text.strip():
            raise TranscriptImportError(
                f"cannot export segment {index}: text is empty"
            )

        if require_timestamps:
            if (
                segment.start_time is None
                or segment.end_time is None
            ):
                raise TranscriptImportError(
                    f"cannot export segment {index}: timestamps are required"
                )

            _validate_time_range(
                segment.start_time,
                segment.end_time,
            )

    return segment_list


def _format_srt_timestamp(seconds: float) -> str:
    if seconds < 0:
        raise TranscriptImportError(
            "timestamp cannot be negative"
        )

    total_milliseconds = round(seconds * 1000)

    hours, remaining = divmod(total_milliseconds, 3_600_000)
    minutes, remaining = divmod(remaining, 60_000)
    whole_seconds, milliseconds = divmod(remaining, 1000)

    return (
        f"{hours:02d}:"
        f"{minutes:02d}:"
        f"{whole_seconds:02d},"
        f"{milliseconds:03d}"
    )


def _format_vtt_timestamp(seconds: float) -> str:
    return _format_srt_timestamp(seconds).replace(",", ".")


def _export_txt(transcript: ImportedTranscript) -> str:
    segments = _validate_export_segments(
        transcript.segments,
        require_timestamps=False,
    )

    if len(segments) == 1:
        return segments[0].text

    return "\n".join(segment.text for segment in segments)


def _export_srt(transcript: ImportedTranscript) -> str:
    segments = _validate_export_segments(
        transcript.segments,
        require_timestamps=True,
    )

    blocks: list[str] = []

    for index, segment in enumerate(segments, start=1):
        assert segment.start_time is not None
        assert segment.end_time is not None

        blocks.append(
            "\n".join(
                [
                    str(index),
                    (
                        f"{_format_srt_timestamp(segment.start_time)}"
                        " --> "
                        f"{_format_srt_timestamp(segment.end_time)}"
                    ),
                    segment.text,
                ]
            )
        )

    return "\n\n".join(blocks) + "\n"


def _export_vtt(transcript: ImportedTranscript) -> str:
    segments = _validate_export_segments(
        transcript.segments,
        require_timestamps=True,
    )

    blocks: list[str] = []

    for segment in segments:
        assert segment.start_time is not None
        assert segment.end_time is not None

        block_lines: list[str] = []

        if segment.identifier:
            block_lines.append(segment.identifier)

        timestamp_line = (
            f"{_format_vtt_timestamp(segment.start_time)}"
            " --> "
            f"{_format_vtt_timestamp(segment.end_time)}"
        )

        if segment.settings:
            timestamp_line += f" {segment.settings}"

        block_lines.append(timestamp_line)
        block_lines.append(segment.text)

        blocks.append("\n".join(block_lines))

    return "WEBVTT\n\n" + "\n\n".join(blocks) + "\n"


def export_transcript(
    transcript: ImportedTranscript,
    output_path: str | Path,
    output_format: TranscriptFormat,
) -> Path:
    path = Path(output_path)

    if not isinstance(output_format, TranscriptFormat):
        raise TranscriptImportError(
            f"unsupported export format: {output_format}"
        )

    if output_format is TranscriptFormat.TXT:
        content = _export_txt(transcript)
    elif output_format is TranscriptFormat.SRT:
        content = _export_srt(transcript)
    elif output_format is TranscriptFormat.VTT:
        content = _export_vtt(transcript)
    else:
        raise TranscriptImportError(
            f"unsupported export format: {output_format}"
        )

    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    except OSError as exc:
        raise TranscriptImportError(
            f"unable to export transcript to: {path}"
        ) from exc

    return path