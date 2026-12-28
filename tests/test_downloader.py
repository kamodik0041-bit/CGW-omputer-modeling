from __future__ import annotations

import hashlib
from datetime import date
from pathlib import Path

import pytest
import requests

from ionex_viewer.downloader import (
    CDDIS_IONEX_BASE,
    DownloadError,
    TokenError,
    _day_url,
    _parse_checksum_manifest,
    download_date_range,
    download_one,
    list_remote_files,
    read_token,
    select_igs_final,
    utc_dates,
)
from tests.helpers import make_ionex


class FakeResponse:
    def __init__(
        self,
        *,
        status: int = 200,
        url: str = CDDIS_IONEX_BASE,
        text: str = "",
        content: bytes | None = None,
        headers: dict[str, str] | None = None,
        chunks: list[bytes] | None = None,
    ) -> None:
        self.status_code = status
        self.url = url
        self.text = text
        self.content = content if content is not None else text.encode("utf-8")
        self.headers = headers or {"Content-Type": "text/html; charset=UTF-8"}
        self._chunks = chunks if chunks is not None else [self.content]
        self.closed = False

    def iter_content(self, chunk_size: int = 65536):
        del chunk_size
        yield from self._chunks

    def close(self) -> None:
        self.closed = True


class FakeSession:
    def __init__(self, routes: dict[str, FakeResponse | Exception]) -> None:
        self.routes = routes
        self.calls: list[tuple[str, dict]] = []

    def get(self, url: str, **kwargs):
        self.calls.append((url, kwargs))
        result = self.routes[url]
        if isinstance(result, Exception):
            raise result
        return result

    def close(self) -> None:
        pass


def test_read_token_never_returns_surrounding_formatting(tmp_path: Path) -> None:
    path = tmp_path / "token.txt"
    path.write_bytes("\ufeff  Bearer abc.def-123_XYZ  \r\n".encode("utf-8"))
    assert read_token(path) == "abc.def-123_XYZ"
    path.write_text("", encoding="utf-8")
    with pytest.raises(TokenError, match="пуст"):
        read_token(path)
    path.write_text("abc def", encoding="utf-8")
    with pytest.raises(TokenError, match="без пробелов"):
        read_token(path)
    with pytest.raises(TokenError):
        read_token(tmp_path / "missing.txt")


def test_inclusive_utc_dates_include_leap_day() -> None:
    days = utc_dates(date(2024, 2, 28), date(2024, 3, 1))
    assert days == [date(2024, 2, 28), date(2024, 2, 29), date(2024, 3, 1)]
    assert utc_dates(date(2025, 12, 31), date(2025, 12, 31)) == [date(2025, 12, 31)]
    with pytest.raises(ValueError):
        utc_dates(date(2025, 1, 2), date(2025, 1, 1))
    assert _day_url(date(2025, 12, 31)).endswith("/2025/365/")
    assert _day_url(date(2024, 12, 31)).endswith("/2024/366/")


def test_igs_final_selection_supports_legacy_short_and_current_long_names() -> None:
    names = [
        "igsg2300.22i.Z",
        "igrg2300.22i.Z",  # rapid is not Final
        "igsg2310.22i.Z",  # next day
        "IGS0OPSFIN_20223650000_01D_02H_GIM.INX.gz",
        "IGS0OPSRAP_20222300000_01D_02H_GIM.INX.gz",
        "IGS0OPSFIN_20222300000_01D_01D_ROT.INX.gz",
        "igsg2300.22i.Z.part",
    ]
    assert select_igs_final(names, date(2022, 8, 18)) == ["igsg2300.22i.Z"]
    current = [
        "IGS0OPSFIN_20253650000_01D_02H_GIM.INX.gz",
        "IGS0OPSFIN_20253650000_01D_01H_GIM.INX.gz",
        "IGS0OPSRAP_20253650000_01D_02H_GIM.INX.gz",
        "igsg3650.25i.Z",
    ]
    # Both generations can coexist during a naming transition; current wins.
    assert select_igs_final(current, date(2025, 12, 31)) == [
        "IGS0OPSFIN_20253650000_01D_02H_GIM.INX.gz",
        "igsg3650.25i.Z",
    ]
    assert select_igs_final(current, date(2025, 12, 30)) == []


def test_directory_listing_is_parsed_and_external_links_ignored() -> None:
    url = "https://cddis.nasa.gov/archive/gnss/products/ionex/2025/365/"
    html = """
        <a href="../">..</a>
        <a href="IGS0OPSFIN_20253650000_01D_02H_GIM.INX.gz">download</a>
        <a href='igsg3650.25i.Z'>legacy</a>
        <a href="https://example.org/not-ours.gz">external</a>
        <a href="SHA512SUMS">checksums</a>
    """
    session = FakeSession({url: FakeResponse(url=url, text=html)})
    assert list_remote_files(session, date(2025, 12, 31)) == [
        "IGS0OPSFIN_20253650000_01D_02H_GIM.INX.gz",
        "igsg3650.25i.Z",
        "SHA512SUMS",
    ]
    assert session.calls[0][1]["timeout"] == (20, 90)


def test_auth_failure_and_login_redirect_are_token_errors() -> None:
    url = "https://cddis.nasa.gov/archive/gnss/products/ionex/2025/365/"
    session = FakeSession({url: FakeResponse(status=401, url=url)})
    with pytest.raises(TokenError, match="отклонил токен"):
        list_remote_files(session, date(2025, 12, 31))

    redirected = FakeResponse(url="https://urs.earthdata.nasa.gov/oauth/authorize", text="<html>login</html>")
    session = FakeSession({url: redirected})
    with pytest.raises(TokenError, match="страницу входа"):
        list_remote_files(session, date(2025, 12, 31))


def test_missing_day_directory_is_not_a_crash() -> None:
    url = "https://cddis.nasa.gov/archive/gnss/products/ionex/2025/365/"
    session = FakeSession({url: FakeResponse(status=404, url=url)})
    assert list_remote_files(session, date(2025, 12, 31)) == []


def test_checksum_manifests_sha512_sha256_and_md5() -> None:
    sha512 = "a" * 128
    sha256 = "b" * 64
    md5 = "c" * 32
    manifest = f"{sha512}  IGS0OPSFIN_20253650000_01D_02H_GIM.INX.gz\n{sha256} *file.bin\n{md5}  legacy.Z\n"
    parsed = _parse_checksum_manifest(manifest)
    assert parsed["IGS0OPSFIN_20253650000_01D_02H_GIM.INX.gz"] == ("sha512", sha512)
    assert parsed["file.bin"] == ("sha256", sha256)
    assert parsed["legacy.Z"] == ("md5", md5)


def _gzip_bytes(tmp_path: Path) -> tuple[str, bytes]:
    name = "IGS0OPSFIN_20240010000_01D_02H_GIM.INX.gz"
    source = make_ionex(tmp_path / "source.gz")
    return name, source.read_bytes()


def test_download_one_verifies_checksum_parses_and_skips_existing(tmp_path: Path) -> None:
    name, content = _gzip_bytes(tmp_path)
    directory = CDDIS_IONEX_BASE + "2024/001/"
    url = directory + name
    chunks = [content[:70_000], content[70_000:]]
    response = FakeResponse(
        url=url,
        content=content,
        chunks=chunks,
        headers={"Content-Type": "application/x-gzip", "Content-Length": str(len(content))},
    )
    session = FakeSession({url: response})
    digest = hashlib.sha512(content).hexdigest()
    target = tmp_path / "downloads"
    path, existed = download_one(
        session, name, directory, target, expected=("sha512", digest)  # type: ignore[arg-type]
    )
    assert path == target / name and not existed and path.is_file()
    assert path.read_bytes() == content
    assert not path.with_name(name + ".part").exists()
    assert len(session.calls) == 1
    # Second call reads the already downloaded product and does not hit the network.
    path2, existed2 = download_one(
        session, name, directory, target, expected=("sha512", digest)  # type: ignore[arg-type]
    )
    assert path2 == path and existed2 and len(session.calls) == 1


def test_download_rejects_bad_checksum_and_leaves_no_partial_file(tmp_path: Path) -> None:
    name, content = _gzip_bytes(tmp_path)
    directory = CDDIS_IONEX_BASE + "2024/001/"
    url = directory + name
    response = FakeResponse(
        url=url,
        content=content,
        headers={"Content-Type": "application/x-gzip", "Content-Length": str(len(content))},
    )
    session = FakeSession({url: response})
    target = tmp_path / "downloads"
    with pytest.raises(DownloadError, match="Контрольная сумма"):
        download_one(session, name, directory, target, expected=("sha512", "0" * 128))
    assert not (target / name).exists()
    assert not (target / (name + ".part")).exists()


def test_download_rejects_truncated_stream(tmp_path: Path) -> None:
    name, content = _gzip_bytes(tmp_path)
    directory = CDDIS_IONEX_BASE + "2024/001/"
    url = directory + name
    response = FakeResponse(
        url=url,
        content=content[:500],
        headers={"Content-Type": "application/x-gzip", "Content-Length": str(len(content))},
    )
    session = FakeSession({url: response})
    target = tmp_path / "downloads"
    with pytest.raises(DownloadError, match="размер"):
        download_one(session, name, directory, target)
    assert not (target / name).exists()
    assert not (target / (name + ".part")).exists()


def test_download_range_reports_downloaded_missing_and_existing(tmp_path: Path) -> None:
    name, content = _gzip_bytes(tmp_path)
    directory = CDDIS_IONEX_BASE + "2024/001/"
    digest = hashlib.sha512(content).hexdigest()
    base_routes = {
        directory: FakeResponse(
            url=directory,
            text=f'<a href="{name}">{name}</a>',
            headers={"Content-Type": "text/html; charset=UTF-8"},
        ),
        directory + "SHA512SUMS": FakeResponse(
            url=directory + "SHA512SUMS",
            text=f"{digest}  {name}\n",
            headers={"Content-Type": "text/plain"},
        ),
        directory + name: FakeResponse(
            url=directory + name,
            content=content,
            headers={"Content-Type": "application/x-gzip", "Content-Length": str(len(content))},
        ),
    }
    session = FakeSession(base_routes)
    target = tmp_path / "downloads"
    messages: list[tuple[int, int, str]] = []
    summary = download_date_range(
        date(2024, 1, 1),
        date(2024, 1, 1),
        target,
        "dummy-token-not-used-by-fake",
        progress=lambda done, total, message: messages.append((done, total, message)),
        session=session,  # type: ignore[arg-type]
    )
    assert summary.downloaded == 1 and summary.errors == 0 and summary.missing == 0
    assert summary.existing == 0
    assert (target / name).is_file()
    assert messages[-1] == (1, 1, "")
    assert any("Загрузка" in message for _, _, message in messages)

    second = download_date_range(
        date(2024, 1, 1),
        date(2024, 1, 1),
        target,
        "dummy-token-not-used-by-fake",
        session=session,  # type: ignore[arg-type]
    )
    assert second.existing == 1 and second.downloaded == 0 and second.errors == 0


def test_download_range_marks_unavailable_day(tmp_path: Path) -> None:
    directory = CDDIS_IONEX_BASE + "2025/001/"
    session = FakeSession(
        {directory: FakeResponse(url=directory, text="<html>empty directory</html>")}
    )
    summary = download_date_range(
        date(2025, 1, 1),
        date(2025, 1, 1),
        tmp_path,
        "dummy-token",
        session=session,  # type: ignore[arg-type]
    )
    assert summary.missing == 1 and summary.errors == 0 and summary.downloaded == 0
    assert "не опубликован" in summary.results[0].message


def test_network_error_is_reported_as_download_error() -> None:
    url = "https://cddis.nasa.gov/archive/gnss/products/ionex/2025/365/"
    session = FakeSession({url: requests.Timeout("timed out")})
    with pytest.raises(DownloadError, match="ожидания"):
        list_remote_files(session, date(2025, 12, 31))  # type: ignore[arg-type]
