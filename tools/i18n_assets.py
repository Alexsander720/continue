"""Read-only localization extraction helpers; never decrypt game assets.

Used by refresh_reader_i18n.py. Optional UnityPy/lz4 are authoring dependencies,
not reader/runtime dependencies. No extracted archive is written to disk.
"""
from __future__ import annotations

import hashlib
import io
import struct
import zlib
from pathlib import Path


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def file_sha256(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


class Binary:
    def __init__(self, data):
        self.stream = io.BytesIO(data)

    def read(self, size):
        data = self.stream.read(size)
        if len(data) != size:
            raise ValueError("Truncated localization asset")
        return data

    def unpack(self, fmt):
        return struct.unpack(fmt, self.read(struct.calcsize(fmt)))

    def u32(self):
        return self.unpack("<I")[0]

    def fstring(self):
        size = self.unpack("<i")[0]
        if abs(size) > 16 * 1024 * 1024:
            raise ValueError("Oversized FString")
        if not size:
            return ""
        raw = self.read(abs(size) * (2 if size < 0 else 1))
        terminator = b"\0\0" if size < 0 else b"\0"
        if not raw.endswith(terminator):
            raise ValueError("Unterminated FString")
        return raw[:-len(terminator)].decode("utf-16-le" if size < 0 else "utf-8")


class Pak:
    """UE PAK v10/v11 full-directory index and plaintext members only."""
    def __init__(self, path):
        self.path = Path(path)
        with self.path.open("rb") as stream:
            stream.seek(-221, 2)
            footer = stream.read()
            if footer[16] != 0:
                raise ValueError("blocked: encrypted PAK index")
            magic, version, offset, size = struct.unpack_from("<IIQQ", footer, 17)
            if magic != 0x5A6F12E1 or version not in (10, 11):
                raise ValueError("Unsupported PAK version")
            self.methods = [footer[61+i*32:93+i*32].split(b"\0")[0].decode("ascii") for i in range(5)]
            stream.seek(offset)
            index_data = stream.read(size)
            if hashlib.sha1(index_data).digest() != footer[41:61]:
                raise ValueError("PAK index hash mismatch")
            index = Binary(index_data)
            self.mount = index.fstring().removeprefix("../../../")
            self.count = index.u32()
            index.read(8)  # path hash seed
            if index.u32():
                index.read(36)  # optional path hash index descriptor
            if not index.u32():
                raise ValueError("PAK has no full directory index")
            full_offset, full_size = index.unpack("<QQ")
            full_hash = index.read(20)
            self.encoded = index.read(index.u32())
            stream.seek(full_offset)
            directory_data = stream.read(full_size)
            if hashlib.sha1(directory_data).digest() != full_hash:
                raise ValueError("PAK directory hash mismatch")
        directory = Binary(directory_data)
        self.entries = {}
        for _ in range(directory.u32()):
            dirname = directory.fstring()
            for _ in range(directory.u32()):
                name = directory.fstring()
                location = directory.unpack("<i")[0]
                self.entries[self.mount + dirname + name] = location

    def read(self, name):
        location = self.entries[name]
        if location < 0:
            raise ValueError("Unsupported non-encoded PAK entry")
        encoded = Binary(self.encoded[location:])
        bits = encoded.u32()
        if (bits & 0x3F) == 0x3F:
            encoded.u32()  # UE5 explicit compression block size before offset
        offset = encoded.unpack("<I" if bits & 0x80000000 else "<Q")[0]
        with self.path.open("rb") as stream:
            stream.seek(offset)
            header = Binary(stream.read(53))
            _, size, uncompressed, method = header.unpack("<QQQI")
            expected_hash = header.read(20)
            blocks = []
            if method:
                stream.seek(offset + 48)
                count = struct.unpack("<I", stream.read(4))[0]
                blocks = [struct.unpack("<QQ", stream.read(16)) for _ in range(count)]
                flags = stream.read(1)[0]
                block_size = struct.unpack("<I", stream.read(4))[0]
            else:
                flags = header.read(1)[0]
                stream.seek(offset + 53)
            if flags & 1:
                raise ValueError("blocked: encrypted PAK member")
            if method:
                method_name = self.methods[method-1]
                if method_name not in ("Zlib", "Oodle"):
                    raise ValueError(f"Unsupported PAK compression: {method_name}")
                chunks = []
                compressed_chunks = []
                for number, (start, end) in enumerate(blocks):
                    stream.seek(offset + start)
                    compressed = stream.read(end-start)
                    compressed_chunks.append(compressed)
                    if method_name == "Zlib":
                        chunks.append(zlib.decompress(compressed))
                    else:
                        import ooz
                        chunks.append(ooz.decompress(compressed, min(block_size, uncompressed-number*block_size)))
                data = b"".join(chunks)
                stored = b"".join(compressed_chunks)
            else:
                data = stream.read(size)
                stored = data
            if len(data) != uncompressed:
                raise ValueError("PAK member size mismatch")
            if hashlib.sha1(stored).digest() != expected_hash:
                raise ValueError("PAK member hash mismatch")
            return data


def locres(data):
    """UE optimized locres v1-v3, keyed by namespace::key."""
    source = Binary(data)
    if source.read(16) != bytes.fromhex("0e147475674a03fc4a15909dc3377f1b"):
        raise ValueError("Unsupported locres header")
    version = source.read(1)[0]
    if version not in (1, 2, 3):
        raise ValueError(f"Unsupported locres version {version}")
    string_offset = source.unpack("<q")[0]
    if version >= 2:
        source.u32()  # total entry count
    namespaces = source.u32()
    refs = []
    for _ in range(namespaces):
        if version >= 2:
            source.u32()  # namespace hash
        namespace = source.fstring()
        for _ in range(source.u32()):
            if version >= 2:
                source.u32()  # key hash
            key = source.fstring()
            source.u32()  # source string hash
            refs.append((namespace + "::" + key, source.u32()))
    source.stream.seek(string_offset)
    strings = []
    for _ in range(source.u32()):
        strings.append(source.fstring())
        if version >= 2:
            source.u32()  # ref count
    return {key: strings[index] for key, index in refs}


def dat1_sections(data):
    if data[:4] != b"1TAD":
        raise ValueError("Not a DAT1 asset")
    count = struct.unpack_from("<H", data, 12)[0]
    return {tag: data[offset:offset+size] for tag, offset, size in
            struct.iter_unpack("<III", data[16:16+count*12])}


class Dsar:
    """Insomniac DSAR v3 LZ4 blocks, using virtual uncompressed offsets."""
    def __init__(self, path):
        self.path = Path(path)
        with self.path.open("rb") as stream:
            header = stream.read(32)
            if header[:8] != b"DSAR\x03\x00\x01\x00":
                raise ValueError("Unsupported DSAR header")
            count = struct.unpack_from("<I", header, 8)[0]
            self.blocks = list(struct.iter_unpack("<QQIIB7x", stream.read(count*32)))

    def read(self, offset, size):
        import lz4.block
        chunks = []
        with self.path.open("rb") as stream:
            for start, compressed_offset, uncompressed, compressed_size, method in self.blocks:
                if start >= offset+size:
                    break
                if start+uncompressed <= offset:
                    continue
                stream.seek(compressed_offset)
                data = stream.read(compressed_size)
                if method == 3:
                    data = lz4.block.decompress(data, uncompressed_size=uncompressed)
                elif method != 0:
                    raise ValueError(f"Unsupported DSAR compression {method}")
                if len(data) != uncompressed:
                    raise ValueError("DSAR block size mismatch")
                chunks.append(data[max(0, offset-start):min(uncompressed, offset+size-start)])
        result = b"".join(chunks)
        if len(result) != size:
            raise ValueError("Truncated DSAR resource")
        return result
