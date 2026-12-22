"""Refresh the LTA traffic-camera ID mapping from DataMall Annex G."""

import argparse
import json
import os
import re
import subprocess
import tempfile
from http.client import HTTPMessage
from io import BytesIO
from pathlib import Path
from typing import IO
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

PROJECT_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_OUTPUT = PROJECT_ROOT / "data" / "lta_camera_id_mapping.json"
GUIDE_URL = (
    "https://datamall.lta.gov.sg/content/dam/datamall/datasets/"
    "LTA_DataMall_API_User_Guide.pdf"
)
GUIDE_REFERER = "https://datamall.lta.gov.sg/content/datamall/en.html"
ANNEX_TITLE = "LOCATION DESCRIPTION OF CAMERA ID FOR 2.17 TRAFFIC IMAGES"
CAMERA_ID_PATTERN = re.compile(r"(?<!\d)(\d{4})(?!\d)")
MAX_GUIDE_BYTES = 10 * 1024 * 1024
CURL_FIRST = os.name == "nt"
HTTPS_SCHEME = "https"


def _require_https(url: str) -> None:
    parsed = urlsplit(url)
    if parsed.scheme != HTTPS_SCHEME or not parsed.hostname:
        raise ValueError("Camera guide URL must use HTTPS")


class _HttpsRedirectHandler(HTTPRedirectHandler):
    """Keep guide downloads on HTTPS when following redirects."""

    def redirect_request(
        self,
        req: Request,
        fp: IO[bytes],
        code: int,
        msg: str,
        headers: HTTPMessage,
        newurl: str,
    ) -> Request | None:
        _require_https(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download_guide(url: str = GUIDE_URL) -> bytes:
    """Download the official DataMall guide with a bounded HTTPS request.

    Args:
        url: HTTPS URL of the guide, defaulting to the official DataMall PDF.

    Returns:
        The downloaded PDF bytes.

    Raises:
        OSError: If the download fails.
        ValueError: If the URL is not HTTPS or the response is invalid.

    Examples:
        >>> pdf = download_guide()
    """
    _require_https(url)
    request = Request(
        url,
        headers={
            "User-Agent": "lta-transport-dashboard-camera-map/1.0",
            "Referer": GUIDE_REFERER,
        },
    )
    if CURL_FIRST:
        content = _download_with_curl(url)
    else:
        try:
            content = _download_with_urllib(request)
        except (OSError, URLError):
            content = _download_with_curl(url)
    if len(content) > MAX_GUIDE_BYTES:
        raise ValueError("DataMall guide exceeds the 10 MiB download limit")
    if not content.startswith(b"%PDF-"):
        raise ValueError("DataMall guide response is not a PDF")
    return content


def _download_with_urllib(request: Request) -> bytes:
    """Create the TLS opener only on platforms using Python for downloads."""
    opener = build_opener(_HttpsRedirectHandler())
    with opener.open(request, timeout=5) as response:
        return response.read(MAX_GUIDE_BYTES + 1)


def _download_with_curl(url: str) -> bytes:
    """Retry using curl for Windows environments with incompatible OpenSSL."""
    try:
        result = subprocess.run(
            [
                "curl",
                "--fail",
                "--location",
                "--proto",
                f"={HTTPS_SCHEME}",
                "--proto-redir",
                f"={HTTPS_SCHEME}",
                "--silent",
                "--show-error",
                "--max-time",
                "30",
                "--max-filesize",
                str(MAX_GUIDE_BYTES),
                "--user-agent",
                "Go-http-client/1.1",
                "--referer",
                GUIDE_REFERER,
                url,
            ],
            check=True,
            capture_output=True,
            timeout=35,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise OSError("Unable to download the official DataMall guide") from error
    return result.stdout


def parse_camera_mapping(pdf_content: bytes) -> dict[str, str]:
    """Extract camera IDs and location descriptions from Annex G.

    Args:
        pdf_content: Bytes of the LTA DataMall API User Guide PDF.

    Returns:
        Camera IDs mapped to the location descriptions in Annex G.

    Raises:
        ValueError: If the expected annex or camera table cannot be found.

    Examples:
        >>> mapping = parse_camera_mapping(download_guide())
    """
    # The parser is installed only in the build and mapping refresh environments.
    from pypdf import PdfReader  # type: ignore[import-not-found]

    reader = PdfReader(BytesIO(pdf_content))
    for page in reversed(reader.pages):
        page_text = page.extract_text() or ""
        normalized_text = re.sub(r"\s+", " ", page_text).upper()
        if "ANNEX G" not in normalized_text or ANNEX_TITLE not in normalized_text:
            continue
        mapping = _parse_annex_table(page_text)
        if mapping:
            return mapping
        raise ValueError("DataMall Annex G camera table was empty or malformed")
    raise ValueError("DataMall guide did not contain the expected Annex G table")


def _parse_annex_table(page_text: str) -> dict[str, str]:
    """Parse row-based or text-wrapped Annex G table output."""
    mapping: dict[str, str] = {}
    current_id: str | None = None
    description_parts: list[str] = []
    table_started = False
    header_labels: set[str] = set()

    def save_current() -> None:
        if current_id is None:
            return
        description = " ".join(description_parts).strip()
        if not description:
            raise ValueError(f"Camera ID {current_id} has no location description")
        if current_id in mapping:
            raise ValueError(f"Duplicate camera ID in Annex G: {current_id}")
        mapping[current_id] = description

    for raw_line in page_text.splitlines():
        line = re.sub(r"\s+", " ", raw_line).strip()
        if not table_started:
            upper_line = line.upper()
            header_line = re.sub(
                r"\s+",
                " ",
                re.sub(r"[|:]+", " ", upper_line).strip(),
            )
            if header_line == "CAMERA ID":
                header_labels.add("camera_id")
            if header_line == "LOCATION DESCRIPTION":
                header_labels.add("location_description")
            if header_line == "CAMERA ID LOCATION DESCRIPTION":
                header_labels.update({"camera_id", "location_description"})
            if len(header_labels) == 2:
                table_started = True
            continue
        if not line:
            continue
        if "LTA DATAMALL" in line.upper():
            break
        if re.fullmatch(r"\d{1,3}", line):
            continue

        matches = list(CAMERA_ID_PATTERN.finditer(line))
        if matches:
            prefix = line[: matches[0].start()].strip(" |")
            if prefix and current_id is not None:
                description_parts.append(prefix)
            for index, match in enumerate(matches):
                save_current()
                current_id = match.group(1)
                end = (
                    matches[index + 1].start()
                    if index + 1 < len(matches)
                    else len(line)
                )
                row_description = line[match.end() : end].strip(" |")
                description_parts = [row_description] if row_description else []
            continue

        if current_id is not None:
            description_parts.append(line.strip(" |"))

    save_current()
    return mapping


def write_mapping(mapping: dict[str, str], output_path: Path) -> None:
    """Atomically replace the JSON file after successful PDF validation."""
    if not mapping:
        raise ValueError("Refusing to write an empty camera mapping")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w",
        encoding="utf-8",
        newline="\n",
        dir=output_path.parent,
        delete=False,
    ) as temporary_file:
        json.dump(mapping, temporary_file, ensure_ascii=False, indent=2)
        temporary_file.write("\n")
        temporary_path = Path(temporary_file.name)
    temporary_path.replace(output_path)


def main() -> None:
    """Download, validate, and update the configured camera mapping JSON."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--pdf",
        type=Path,
        help="use a previously downloaded PDF instead of fetching the live guide",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="JSON file to update (defaults to the repository camera mapping)",
    )
    arguments = parser.parse_args()

    pdf_content = arguments.pdf.read_bytes() if arguments.pdf else download_guide()
    mapping = parse_camera_mapping(pdf_content)
    write_mapping(mapping, arguments.output)
    print(f"Updated {arguments.output} with {len(mapping)} camera locations")


if __name__ == "__main__":
    main()
