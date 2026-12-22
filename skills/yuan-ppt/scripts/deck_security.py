"""Input boundaries shared by PPTX ingress and deck asset readers."""
import stat
from urllib.parse import unquote, urlsplit
from contextlib import contextmanager
from io import BytesIO
from pathlib import Path, PureWindowsPath
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

from lxml import etree
from PIL import Image

from prose_gate import input_path, scan_secrets_text


MAX_PACKAGE = 128 * 1024 * 1024
MAX_EXPANDED = 256 * 1024 * 1024
MAX_MEMBER = 32 * 1024 * 1024
MAX_XML = 8 * 1024 * 1024
MAX_ENTRIES = 4096
MAX_RATIO = 250
IMAGE_TYPES = {"PNG": "image/png", "JPEG": "image/jpeg", "GIF": "image/gif", "WEBP": "image/webp"}


def asset_path(base_dir: Path, reference: str) -> Path:
    relative = Path(str(reference))
    foreign = PureWindowsPath(str(reference))
    if relative.is_absolute() or foreign.anchor or "\\" in str(reference) or ".." in relative.parts:
        raise ValueError("asset path must be relative to the deck directory")
    base = base_dir.resolve()
    resolved = (base / relative).resolve()
    if not resolved.is_relative_to(base):
        raise ValueError("asset path resolves outside the deck directory")
    return input_path(resolved)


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


def _check_relationships(root, name: str) -> None:
    for rel in root.iter("{*}Relationship"):
        if rel.get("TargetMode", "Internal") != "Internal":
            raise ValueError("external OOXML relationship not permitted")
        target = unquote(rel.get("Target", ""))
        if (not target or target.startswith("//") or "\\" in target or ":" in target
                or target != target.strip() or urlsplit(target).netloc):
            raise ValueError("invalid OOXML relationship target")
        # Relative targets start in the owning part's directory (not _rels).
        depth = 0 if target.startswith("/") else max(0, name.count("/") - 1)
        for part in urlsplit(target).path.split("/"):
            if part == "..":
                depth -= 1
                if depth < 0:
                    raise ValueError("OOXML relationship leaves package")
            elif part not in ("", "."):
                depth += 1


def _check_archive(archive: ZipFile, *, nested=False, count=0, expanded=0) -> tuple[int, int]:
    entries = archive.infolist()
    count += len(entries)
    if count > MAX_ENTRIES:
        raise ValueError("OOXML archive contains too many entries")
    names = set()
    for entry in entries:
        name = entry.filename.removesuffix("/")
        decoded = unquote(name)
        if (not name or any(p in ("", ".", "..") for p in decoded.split("/"))
                or ":" in decoded or "\\" in decoded or decoded.casefold() in names
                or entry.orig_filename != entry.filename or "\x00" in decoded):
            raise ValueError("unsafe or duplicate OOXML member name")
        if stat.S_IFMT(entry.external_attr >> 16) not in (0, stat.S_IFREG, stat.S_IFDIR):
            raise ValueError("OOXML member is a link or special file")
        names.add(decoded.casefold())
        if entry.compress_type not in (ZIP_STORED, ZIP_DEFLATED) or entry.flag_bits & 1:
            raise ValueError("unsupported OOXML compression or encryption")
        expanded += entry.file_size
        if (entry.file_size > MAX_MEMBER or expanded > MAX_EXPANDED
                or entry.file_size > MAX_RATIO * max(1, entry.compress_size)):
            raise ValueError("OOXML archive exceeds an expansion limit")
        if name.lower().endswith((".xml", ".rels", ".vml")) and entry.file_size > MAX_XML:
            raise ValueError("OOXML XML part exceeds the size limit")

    for entry in entries:
        name = entry.filename.lower()
        if name.endswith((".xml", ".rels", ".vml")):
            root = parse_package_xml(archive.read(entry))
            if name.endswith(".rels"):
                _check_relationships(root, name)
            # Join runs within a paragraph or shared string before scanning.
            for paragraph in root.iter("{*}p", "{*}si"):
                if scan_secrets_text("".join(paragraph.itertext())):
                    raise ValueError("credential detected in OOXML text")
        elif name.endswith((".xlsx", ".pptx", ".docx")):
            if nested:
                raise ValueError("deeply nested OOXML package")
            with ZipFile(BytesIO(archive.read(entry))) as embedded:
                count, expanded = _check_archive(embedded, nested=True, count=count, expanded=expanded)
    return count, expanded


@contextmanager
def checked_package(path: Path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("OOXML input must be a regular file")
    with input_path(path).open("rb") as source:
        source.seek(0, 2)
        if source.tell() > MAX_PACKAGE:
            raise ValueError("OOXML archive exceeds the compressed size limit")
        source.seek(0)
        with ZipFile(source) as archive:
            _check_archive(archive)
        source.seek(0)
        yield source


@contextmanager
def checked_template(path: Path):
    """python-pptx accepts presentation content types, not a POTX main part."""
    with checked_package(path) as source:
        if path.suffix.lower() != ".potx":
            yield source
            return
        prefix = "application/vnd.openxmlformats-officedocument.presentationml."
        with BytesIO() as stream:
            with ZipFile(source) as original, ZipFile(stream, "w", ZIP_DEFLATED) as copy:
                for name in original.namelist():
                    data = original.read(name)
                    if name == "[Content_Types].xml":
                        root = parse_package_xml(data)
                        for part in root.iter("{*}Override"):
                            if part.get("ContentType") == prefix + "template.main+xml":
                                part.set("ContentType", prefix + "presentation.main+xml")
                        data = etree.tostring(root, encoding="UTF-8", xml_declaration=True)
                    copy.writestr(name, data)
            stream.seek(0)
            yield stream
