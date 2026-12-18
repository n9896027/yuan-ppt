"""Input boundaries shared by PPTX ingress and deck asset readers."""
from contextlib import contextmanager
from io import BytesIO
from pathlib import Path, PureWindowsPath
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

from lxml import etree
from PIL import Image


MAX_PACKAGE = 128 * 1024 * 1024
MAX_EXPANDED = 256 * 1024 * 1024
MAX_MEMBER = 32 * 1024 * 1024
MAX_XML = 8 * 1024 * 1024
MAX_ENTRIES = 4096
MAX_RATIO = 250
IMAGE_TYPES = {"PNG": "image/png", "JPEG": "image/jpeg", "GIF": "image/gif", "WEBP": "image/webp"}
REL_TAG = "{http://schemas.openxmlformats.org/package/2006/relationships}Relationship"


def asset_path(base_dir: Path, reference: str) -> Path:
    relative = Path(str(reference))
    foreign = PureWindowsPath(str(reference))
    if relative.is_absolute() or foreign.anchor or "\\" in str(reference) or ".." in relative.parts:
        raise ValueError("asset path must be relative to the deck directory")
    base = base_dir.resolve()
    resolved = (base / relative).resolve()
    if not resolved.is_relative_to(base):
        raise ValueError("asset path resolves outside the deck directory")
    return resolved


def read_image(path: Path) -> tuple[str, bytes]:
    with path.open("rb") as fp:
        data = fp.read(MAX_MEMBER + 1)
    if len(data) > MAX_MEMBER:
        raise ValueError("image asset exceeds the byte limit")
    with Image.open(BytesIO(data), formats=list(IMAGE_TYPES)) as image:
        if image.width * image.height > 32_000_000:
            raise ValueError("image asset exceeds the pixel limit")
        mime = IMAGE_TYPES[image.format]
        image.verify()
    return mime, data


def parse_package_xml(data: bytes):
    parser = etree.XMLParser(resolve_entities=False, load_dtd=False, no_network=True, huge_tree=False)
    root = etree.fromstring(data, parser=parser)
    if root.getroottree().docinfo.doctype:
        raise ValueError("DTD is not permitted in OOXML")
    return root


@contextmanager
def checked_package(path: Path):
    with path.open("rb") as source:
        source.seek(0, 2)
        if source.tell() > MAX_PACKAGE:
            raise ValueError("OOXML archive exceeds the compressed size limit")
        source.seek(0)
        with ZipFile(source) as archive:
            entries = archive.infolist()
            if len(entries) > MAX_ENTRIES:
                raise ValueError("OOXML archive contains too many entries")
            names = set()
            expanded = 0
            for entry in entries:
                name = entry.filename.rstrip("/")
                parts = name.split("/")
                if (not name or any(p in ("", ".", "..") for p in parts)
                        or ":" in name or "\\" in name or name.casefold() in names
                        or entry.orig_filename != entry.filename):
                    raise ValueError("unsafe or duplicate OOXML member name")
                names.add(name.casefold())
                if entry.compress_type not in (ZIP_STORED, ZIP_DEFLATED) or entry.flag_bits & 1:
                    raise ValueError("unsupported OOXML compression or encryption")
                expanded += entry.file_size
                if (entry.file_size > MAX_MEMBER or expanded > MAX_EXPANDED
                        or entry.file_size > MAX_RATIO * max(1, entry.compress_size)):
                    raise ValueError("OOXML archive exceeds an expansion limit")
                if name.lower().endswith((".xml", ".rels")) and entry.file_size > MAX_XML:
                    raise ValueError("OOXML XML part exceeds the size limit")
            for entry in entries:
                if entry.filename.lower().endswith((".xml", ".rels")):
                    root = parse_package_xml(archive.read(entry))
                    if entry.filename.lower().endswith(".rels"):
                        if any(rel.get("TargetMode", "").casefold() == "external"
                               for rel in root.iter(REL_TAG)):
                            raise ValueError("external OOXML relationship requires a trusted-template workflow")
        source.seek(0)
        yield source
