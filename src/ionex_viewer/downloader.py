"""Download IGS Final combined IGS ionospheric maps from NASA CDDIS.

Dates are interpreted as UTC calendar days, both ends inclusive.  Current
CDDIS products (``IGS0OPSFIN_..._02H_GIM.INX.gz``) and legacy daily files
(``igsgDDD0.YYi.Z``) are handled automatically.
"""

from __future__ import annotations

import hashlib
import os
import re
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Callable
from urllib.parse import unquote, urljoin, urlparse

import requests


CDDIS_IONEX_BASE = "https://cddis.nasa.gov/archive/gnss/products/ionex/"
_LEGACY_FINAL = re.compile(r"^igsg(\d{3})0\.(\d{2})i\.Z$", re.IGNORECASE)
_LONG_FINAL = re.compile(
    r"^IGS0OPSFIN_(\d{4})(\d{3})0000_01D_02H_GIM\.INX\.(?:gz|Z)$", re.IGNORECASE
)


class DownloadError(Exception):
    """Network or filesystem problem for one download."""


class TokenError(Exception):
    """The supplied Earthdata token is missing or rejected."""


@dataclass(slots=True)
class DownloadResult:
    day: date
    status: str  # downloaded / existing / missing / error
    filename: str | None = None
    message: str = ""
    path: str | None = None


@dataclass(slots=True)
class DownloadSummary:
    results: list[DownloadResult] = field(default_factory=list)

    def count(self, status: str) -> int:
        return sum(1 for result in self.results if result.status == status)

    @property
    def downloaded(self) -> int:
        return self.count("downloaded")

    @property
    def existing(self) -> int:
        return self.count("existing")

    @property
    def missing(self) -> int:
        return self.count("missing")

    @property
    def errors(self) -> int:
        return self.count("error")


class _LinkCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "a":
            return
        for key, value in attrs:
            if key.lower() == "href" and value:
                self.links.append(value)


def read_token(path: str | Path) -> str:
    """Read a personal access token without exposing it in error messages."""

    token_path = Path(path)
    try:
        token = token_path.read_text(encoding="utf-8-sig").strip()
    except OSError as exc:
        raise TokenError(f"Не удалось прочитать файл токена: {token_path}") from exc
    if token.lower().startswith("bearer "):
        token = token[7:].strip()
    if not token:
        raise TokenError("Файл токена пуст.")
    if any(ch.isspace() for ch in token):
        raise TokenError("Токен должен быть одной строкой без пробелов и переносов.")
    return token


def make_session(token: str) -> requests.Session:
    if not token:
        raise TokenError("Токен Earthdata не указан.")
    session = requests.Session()
    session.headers.update(
        {
            "Authorization": f"Bearer {token}",
            "User-Agent": "CGW-IONEXViewer/1.0 (Windows; local research application)",
            "Accept-Encoding": "identity",
        }
    )
    return session


def utc_dates(start: date, end: date) -> list[date]:
    """Inclusive list of UTC calendar dates."""

    if end < start:
        raise ValueError("Дата окончания раньше даты начала.")
    count = (end - start).days + 1
    return [start + timedelta(days=offset) for offset in range(count)]


def _day_url(day: date, base_url: str = CDDIS_IONEX_BASE) -> str:
    doy = day.timetuple().tm_yday
    return f"{base_url.rstrip('/')}/{day.year}/{doy:03d}/"


def _check_identity(response: requests.Response) -> None:
    parsed = urlparse(response.url)
    host = (parsed.hostname or "").lower()
    if "urs.earthdata.nasa.gov" in host or "earthdata.nasa.gov" in host and host != "cddis.nasa.gov":
        raise TokenError("CDDIS перенаправил на страницу входа Earthdata: токен не принят или истёк.")


def _request(session: requests.Session, url: str, **kwargs: object) -> requests.Response:
    try:
        response = session.get(url, timeout=kwargs.pop("timeout", (20, 90)), **kwargs)
    except requests.Timeout as exc:
        raise DownloadError("Превышено время ожидания ответа CDDIS.") from exc
    except requests.ConnectionError as exc:
        raise DownloadError("Нет соединения с CDDIS. Проверьте доступ к сети.") from exc
    except requests.RequestException as exc:
        raise DownloadError(f"Ошибка сети: {type(exc).__name__}") from exc
    _check_identity(response)
    if response.status_code in (401, 403):
        response.close()
        raise TokenError(
            "CDDIS отклонил токен (нет доступа к архиву). Проверьте срок действия токена и разрешение Earthdata."
        )
    return response


def list_remote_files(
    session: requests.Session, day: date, base_url: str = CDDIS_IONEX_BASE
) -> list[str]:
    """List filenames in the CDDIS day directory; an absent day gives []."""

    response = _request(session, _day_url(day, base_url))
    try:
        if response.status_code == 404:
            return []
        if response.status_code != 200:
            raise DownloadError(f"CDDIS ответил HTTP {response.status_code}.")
        content_type = response.headers.get("Content-Type", "").lower()
        if "html" not in content_type:
            raise DownloadError("CDDIS вернул не HTML-список каталога.")
        text = response.text
    finally:
        response.close()
    parser = _LinkCollector()
    parser.feed(text)
    names: list[str] = []
    for href in parser.links:
        raw = href.strip()
        if raw in {".", ".."} or raw.startswith("?") or raw.startswith("#"):
            continue
        full = urljoin(response.url, href)
        if urlparse(full).netloc != urlparse(response.url).netloc:
            continue
        full_path = urlparse(full).path
        if full_path.endswith("/"):
            continue
        name = unquote(full_path.rsplit("/", 1)[-1]).strip()
        if name and name not in {".", ".."}:
            names.append(name)
    return names


def select_igs_final(names: list[str], day: date) -> list[str]:
    """Return matching IGS combined final products, newest naming first."""

    doy = day.timetuple().tm_yday
    yy = day.year % 100
    long_names: list[str] = []
    legacy_names: list[str] = []
    for name in names:
        long_match = _LONG_FINAL.fullmatch(name)
        if long_match and int(long_match.group(1)) == day.year and int(long_match.group(2)) == doy:
            long_names.append(name)
            continue
        legacy_match = _LEGACY_FINAL.fullmatch(name)
        if legacy_match and int(legacy_match.group(1)) == doy and int(legacy_match.group(2)) == yy:
            legacy_names.append(name)
    return sorted(set(long_names)) + sorted(set(legacy_names))


def _parse_checksum_manifest(text: str) -> dict[str, tuple[str, str]]:
    """Return {filename: (algorithm, lowercase hex digest)}."""

    result: dict[str, tuple[str, str]] = {}
    for line in text.splitlines():
        parts = line.strip().split(None, 1)
        if len(parts) != 2:
            continue
        digest, name = parts
        name = name.lstrip("*").strip()
        if re.fullmatch(r"[0-9a-fA-F]{64}", digest):
            result[name] = ("sha256", digest)
        elif re.fullmatch(r"[0-9a-fA-F]{128}", digest):
            result[name] = ("sha512", digest)
        elif re.fullmatch(r"[0-9a-fA-F]{32}", digest):
            result[name] = ("md5", digest)
    return result


def _fetch_manifest(session: requests.Session, directory_url: str) -> dict[str, tuple[str, str]]:
    for name in ("SHA512SUMS", "MD5SUMS"):
        try:
            response = _request(session, urljoin(directory_url, name), timeout=(15, 45))
        except TokenError:
            raise
        except DownloadError:
            continue
        try:
            if response.status_code == 200:
                manifest = _parse_checksum_manifest(response.text)
                if manifest:
                    return manifest
        finally:
            response.close()
    return {}


def _latin_english_fallback(message: str) -> str:
    return message


def download_one(
    session: requests.Session,
    filename: str,
    directory_url: str,
    target_dir: Path,
    expected: tuple[str, str] | None = None,
    bytes_callback: Callable[[int, int | None], None] | None = None,
) -> tuple[Path, bool]:
    """Download one file atomically. Return (path, already_existed)."""

    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / filename
    # Validate an existing file before treating it as already downloaded.
    if target.is_file() and target.stat().st_size > 0:
        from .ionex import inspect_file

        if inspect_file(target).ok:
            return target, True
    url = urljoin(directory_url, filename)
    part = target.with_name(target.name + ".part")
    try:
        if part.exists():
            part.unlink()
        response = _request(session, url, stream=True, timeout=(20, 120))
        try:
            if response.status_code != 200:
                raise DownloadError(f"CDDIS ответил HTTP {response.status_code} для {filename}.")
            total_header = response.headers.get("Content-Length")
            total = int(total_header) if total_header and total_header.isdigit() else None
            digest_name = expected[0] if expected else None
            hasher = hashlib.new(digest_name) if digest_name else None
            received = 0
            with part.open("wb") as handle:
                for chunk in response.iter_content(chunk_size=65536):
                    if not chunk:
                        continue
                    handle.write(chunk)
                    received += len(chunk)
                    if hasher is not None:
                        hasher.update(chunk)
                    if bytes_callback is not None:
                        bytes_callback(received, total)
            if received == 0:
                raise DownloadError("CDDIS вернул пустой файл.")
            if total is not None and received != total:
                raise DownloadError("Загрузка прервана: размер файла меньше заявленного.")
            if expected and hasher is not None and hasher.hexdigest().lower() != expected[1]:
                raise DownloadError("Контрольная сумма загруженного файла не совпала с CDDIS.")
        finally:
            response.close()
        os.replace(part, target)
        # Validate with the same reader that the viewer uses. A truncated archive
        # must never appear as a successful download.
        from .ionex import inspect_file

        checked = inspect_file(target)
        if not checked.ok:
            try:
                target.unlink()
            except OSError:
                pass
            raise DownloadError(f"Файл скачан, но не прошёл проверку IONEX: {checked.error}")
        return target, False
    except TokenError:
        raise
    except DownloadError:
        raise
    except OSError as exc:
        raise DownloadError(f"Ошибка записи файла: {exc.strerror or exc}") from exc
    except requests.RequestException as exc:
        raise DownloadError(f"Ошибка сети при загрузке: {type(exc).__name__}") from exc
    finally:
        try:
            if part.exists():
                part.unlink()
        except OSError:
            pass


def download_date_range(
    start: date,
    end: date,
    target_dir: str | Path,
    token: str,
    progress: Callable[[int, int, str], None] | None = None,
    bytes_progress: Callable[[int, int | None], None] | None = None,
    base_url: str = CDDIS_IONEX_BASE,
    session: requests.Session | None = None,
) -> DownloadSummary:
    """Download IGS Final files for every UTC day in [start, end]."""

    days = utc_dates(start, end)
    summary = DownloadSummary()
    own_session = session is None
    session = session or make_session(token)
    target_dir = Path(target_dir)
    try:
        for index, day in enumerate(days):
            label = day.strftime("%d.%m.%Y")
            try:
                if progress:
                    progress(index, len(days), f"Поиск IGS Final за {label}…")
                directory_url = _day_url(day, base_url)
                names = list_remote_files(session, day, base_url)
                candidates = select_igs_final(names, day)
                if not candidates:
                    summary.results.append(
                        DownloadResult(
                            day,
                            "missing",
                            message="IGS Final за эту дату не найден (файл мог ещё не опубликован).",
                        )
                    )
                    continue
                filename = candidates[0]
                manifest = _fetch_manifest(session, directory_url)
                expected = manifest.get(filename)
                if progress:
                    progress(index, len(days), f"Загрузка {filename} ({index + 1} из {len(days)})…")
                path, existed = download_one(
                    session,
                    filename,
                    directory_url,
                    target_dir,
                    expected=expected,
                    bytes_callback=bytes_progress,
                )
                summary.results.append(
                    DownloadResult(
                        day,
                        "existing" if existed else "downloaded",
                        filename=filename,
                        path=str(path),
                        message="Файл уже был загружен и корректен." if existed else "Загружено и проверено.",
                    )
                )
            except TokenError:
                raise
            except DownloadError as exc:
                summary.results.append(DownloadResult(day, "error", message=str(exc)))
            finally:
                if progress:
                    progress(index + 1, len(days), "")
    finally:
        if own_session:
            session.close()
    return summary
