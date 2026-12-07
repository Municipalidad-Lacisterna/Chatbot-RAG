"""Lista y descarga los formatos admitidos de una carpeta pública de Drive."""
import argparse
from collections import Counter
import json
from pathlib import Path, PurePosixPath
import re

import gdown
import requests
from bs4 import BeautifulSoup


DEFAULT_FOLDER = "16paTbHeCuQw9YWH-ldniMJbxzuQvjBLD"
FORMATS = {".pdf", ".md", ".csv", ".xls", ".xlsx"}


def inventory(folder):
    folder_id = folder.rstrip("/").split("/")[-1].split("?")[0]
    if not re.fullmatch(r"[\w-]+", folder_id):
        raise ValueError("Carpeta de Drive inválida")

    def walk(session, current, parent):
        response = session.get(
            "https://drive.google.com/embeddedfolderview",
            params={"id": current},
            timeout=30,
        )
        response.raise_for_status()
        page = BeautifulSoup(response.text, "html.parser")
        if not page.select_one(".flip-entries"):
            raise ValueError("Drive no devolvió un listado de carpeta válido")
        for link in page.select(".flip-entries a[href]"):
            name = link.get_text(strip=True)
            if not name or name in {".", ".."} or "/" in name or "\\" in name:
                raise ValueError("Drive devolvió un nombre de archivo inválido")
            href = link["href"]
            subfolder = re.match(r"https://drive\.google\.com/drive/folders/([\w-]+)", href)
            if subfolder:
                if name.lower() not in {"chats", "inbox"}:
                    yield from walk(session, subfolder[1], parent / name)
                continue
            file = re.match(r"https://drive\.google\.com/file/d/([\w-]+)/view", href)
            if file and PurePosixPath(name).suffix.lower() in FORMATS:
                yield parent / name, file[1]

    with requests.Session() as session:
        entries = list(walk(session, folder_id, PurePosixPath()))
    counts = Counter(path for path, _ in entries)
    return [
        (path.with_stem(f"{path.stem} [{file_id}]") if counts[path] > 1 else path, file_id)
        for path, file_id in entries
    ]



def download(file_id, destination):
    try:
        with requests.get(
            "https://drive.usercontent.google.com/download",
            params={"id": file_id, "export": "download", "confirm": "t"},
            stream=True,
            timeout=30,
        ) as response:
            response.raise_for_status()
            mime = response.headers.get("Content-Type", "").split(";", 1)[0].lower()
            if mime not in {"text/html", "application/xhtml+xml"}:
                with destination.open("wb") as output:
                    for chunk in response.iter_content(chunk_size=1024 * 1024):
                        output.write(chunk)
                if destination.stat().st_size:
                    return True
    except requests.RequestException:
        pass
    destination.unlink(missing_ok=True)
    return bool(gdown.download(id=file_id, output=str(destination), use_cookies=False, timeout=30))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", nargs="?", default=DEFAULT_FOLDER)
    parser.add_argument("--download-to", type=Path)
    args = parser.parse_args()
    entries = inventory(args.folder)
    if args.download_to is None:
        print(json.dumps(sorted(path.as_posix() for path, _ in entries)))
        return 0

    failed = False
    for path, file_id in entries:
        destination = args.download_to / path
        destination.parent.mkdir(parents=True, exist_ok=True)
        try:
            if download(file_id, destination):
                continue
        except Exception as exc:
            print(f"ERROR al descargar {path}: {exc}", flush=True)
        print(f"Descarga pendiente: {path}", flush=True)
        destination.unlink(missing_ok=True)
        failed = True
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
