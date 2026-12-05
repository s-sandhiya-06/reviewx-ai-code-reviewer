import re

_HUNK_HEADER_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def extract_changed_lines(patch: str) -> set[int]:
    """Extract new-file line numbers of added lines from a unified diff patch."""
    if not isinstance(patch, str) or not patch.strip():
        return set()

    changed_lines: set[int] = set()
    current_line: int | None = None
    remaining_old = 0
    remaining_new = 0

    for line in patch.splitlines():
        if line.startswith("@@"):
            match = _HUNK_HEADER_RE.match(line)
            if match:
                remaining_old = int(match.group(2)) if match.group(2) is not None else 1
                current_line = int(match.group(3))
                remaining_new = int(match.group(4)) if match.group(4) is not None else 1
                if remaining_old == 0 and remaining_new == 0:
                    current_line = None
            else:
                current_line = None
                remaining_old = 0
                remaining_new = 0
            continue

        if current_line is None:
            continue

        if line.startswith("\\"):
            # Ignore diff metadata such as "\ No newline at end of file"
            continue

        if line.startswith("+"):
            changed_lines.add(current_line)
            current_line += 1
            if remaining_new > 0:
                remaining_new -= 1
        elif line.startswith("-"):
            if remaining_old > 0:
                remaining_old -= 1
        elif line.startswith(" ") or (line == "" and remaining_old > 0 and remaining_new > 0):
            current_line += 1
            if remaining_old > 0:
                remaining_old -= 1
            if remaining_new > 0:
                remaining_new -= 1
        else:
            continue

        if remaining_old == 0 and remaining_new == 0:
            current_line = None

    return changed_lines
