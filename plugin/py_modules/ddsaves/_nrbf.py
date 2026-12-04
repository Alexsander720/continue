"""Bounded data-only subset of MS-NRBF; never loads .NET classes or executes code."""
import base64
import struct


_I32 = struct.Struct('<i').unpack_from
_HDR = struct.Struct('<iiii').unpack_from
_MAX_DEPTH = 64
_MAX_RESOLVE_NODES = 1_500_000
_MAX_UNIQUE_OIDS = 500_000
_EMPTY_SET = frozenset()
_PRIM_FMTS = {1: '?', 2: 'B', 3: 'H', 6: 'd', 7: 'h', 8: 'i', 9: 'q', 10: 'b', 11: 'f', 12: 'q', 13: 'Q', 14: 'H', 15: 'I', 16: 'Q'}
_PRIMS = {
    k: (struct.Struct('<' + v).unpack_from, struct.calcsize('<' + v), v)
    for k, v in _PRIM_FMTS.items()
}


class Reader:
    def __init__(self, b):
        self.b, self.n, self.p, self.objects, self.meta = b, len(b), 0, {}, {}
        self.root = None
        self._depth = 0

    def take(self, n):
        p = self.p
        end = p + n
        if n < 0 or end > self.n:
            raise ValueError('truncated NRBF')
        self.p = end
        return self.b[p:end]

    def u8(self):
        p = self.p
        if p >= self.n:
            raise ValueError('truncated NRBF')
        self.p = p + 1
        return self.b[p]

    def i32(self):
        p = self.p
        end = p + 4
        if end > self.n:
            raise ValueError('truncated NRBF')
        self.p = end
        return _I32(self.b, p)[0]

    def count(self):
        n = self.i32()
        if not 0 <= n <= 1000000:
            raise ValueError('NRBF count')
        return n

    def string(self):
        b, n, p = self.b, self.n, self.p
        size, shift = 0, 0
        for _ in range(5):
            if p >= n:
                raise ValueError('truncated NRBF')
            v = b[p]
            p += 1
            size |= (v & 127) << shift
            if not v & 128:
                end = p + size
                if end > n:
                    raise ValueError('truncated NRBF')
                self.p = end
                return b[p:end].decode('utf-8')
            shift += 7
        raise ValueError('NRBF string length')

    def primitive(self, t):
        spec = _PRIMS.get(t)
        if spec is not None:
            unpack, sz, _ = spec
            p = self.p
            end = p + sz
            if end > self.n:
                raise ValueError('truncated NRBF')
            self.p = end
            return unpack(self.b, p)[0]
        if t in (5, 18):
            return self.string()
        if t == 17:
            return None
        raise ValueError(f'NRBF primitive {t}')

    def additional(self, t):
        if t in (0, 7):
            return self.u8()
        if t == 3:
            return self.string()
        if t == 4:
            return (self.string(), self.i32())
        if t in (1, 2, 5, 6):
            return None
        raise ValueError('NRBF member type')

    def value(self, t, info):
        return self.primitive(info) if t == 0 else self.record()

    def class_values(self, oid, meta):
        name, compiled = meta
        obj = {'__class__': name}
        self.objects[oid] = obj
        b, n = self.b, self.n
        rec = self.record
        for field, kind, unpack, sz in compiled:
            if kind == 1:
                p = self.p
                end = p + sz
                if end > n:
                    raise ValueError('truncated NRBF')
                self.p = end
                obj[field] = unpack(b, p)[0]
            elif kind == 0:
                obj[field] = rec()
            elif kind == 2:
                obj[field] = self.string()
            elif kind == 3:
                obj[field] = None
            else:
                raise ValueError(f'NRBF primitive {sz}')
        return obj

    def record(self):
        if self._depth >= _MAX_DEPTH:
            raise ValueError('NRBF nesting depth limit')
        self._depth += 1
        try:
            return self._record_inner()
        finally:
            self._depth -= 1

    def _record_inner(self):
        b, n, p = self.b, self.n, self.p
        if p >= n:
            raise ValueError('truncated NRBF')
        typ = b[p]
        self.p = p + 1
        while typ == 12:
            self.i32()
            self.string()
            p = self.p
            if p >= n:
                raise ValueError('truncated NRBF')
            typ = b[p]
            self.p = p + 1
        if typ == 0:
            p = self.p
            if p + 16 > n:
                raise ValueError('truncated NRBF')
            root, header, major, minor = _HDR(b, p)
            self.p = p + 16
            if (major, minor) != (1, 0):
                raise ValueError('NRBF version')
            self.root = root
            return None
        if typ in (4, 5):
            oid = self.i32()
            name = self.string()
            cnt = self.count()
            fields = [self.string() for _ in range(cnt)]
            types = list(self.take(cnt))
            infos = [self.additional(t) for t in types]
            if typ == 5:
                self.i32()
            compiled = []
            for field, t, info in zip(fields, types, infos):
                if t == 0:
                    spec = _PRIMS.get(info)
                    if spec is not None:
                        compiled.append((field, 1, spec[0], spec[1]))
                    elif info in (5, 18):
                        compiled.append((field, 2, None, 0))
                    elif info == 17:
                        compiled.append((field, 3, None, 0))
                    else:
                        compiled.append((field, 4, None, info))
                else:
                    compiled.append((field, 0, None, 0))
            meta = (name, tuple(compiled))
            self.meta[oid] = meta
            return self.class_values(oid, meta)
        if typ == 1:
            oid = self.i32()
            mid = self.i32()
            meta = self.meta.get(mid)
            if meta is None:
                raise ValueError('invalid NRBF class reference')
            return self.class_values(oid, meta)
        if typ == 6:
            oid = self.i32()
            v = self.string()
            self.objects[oid] = v
            return v
        if typ == 8:
            return self.primitive(self.u8())
        if typ == 9:
            return {'__ref__': self.i32()}
        if typ == 10:
            return None
        if typ in (13, 14):
            return {'__nulls__': self.u8() if typ == 13 else self.count()}
        if typ == 11:
            return {'__end__': True}
        if typ in (15, 16, 17, 7):
            oid = self.i32()
            if typ == 7:
                arraytype = self.u8()
                rank = self.count()
                dims = [self.count() for _ in range(rank)]
                if arraytype >= 3:
                    for _ in range(rank):
                        self.i32()
                total = 1
                for dim in dims:
                    total *= dim
                if total > 1000000:
                    raise ValueError('NRBF array size')
                t = self.u8()
                info = self.additional(t)
            else:
                total = self.count()
                t = 0 if typ == 15 else 2
                info = self.u8() if typ == 15 else None
            # Bulk unpack fast path for fixed-size primitive arrays (typ == 15 or typ == 7 with t == 0)
            if t == 0:
                spec = _PRIMS.get(info)
                if spec is not None:
                    _, sz, fmt = spec
                    p = self.p
                    end = p + total * sz
                    if end > n:
                        raise ValueError('truncated NRBF')
                    self.p = end
                    if total == 0:
                        arr = []
                    elif info == 2:
                        arr = list(b[p:end])
                    else:
                        arr = list(struct.unpack_from(f'<{total}{fmt}', b, p))
                    self.objects[oid] = arr
                    return arr
            arr = []
            self.objects[oid] = arr
            val = self.value
            while len(arr) < total:
                v = val(t, info)
                if type(v) is dict and '__nulls__' in v:
                    arr.extend([None] * v['__nulls__'])
                else:
                    arr.append(v)
            if len(arr) != total:
                raise ValueError('NRBF array length')
            return arr
        raise ValueError(f'NRBF record {typ}')

    def resolve(self, v, seen=None):
        objects = self.objects
        if seen is None:
            seen = set()
        # Context-aware memo: oid -> (ancestor_cycle_deps, resolved_value).
        # An oid that does not cycle back onto itself can be safely reused whenever all
        # ancestor oids that triggered {'__cycle__': a} inside it remain on the active stack.
        memo = {}
        unique_oids = set()
        nodes = [0]

        def _res(x, depth):
            if depth > _MAX_DEPTH:
                raise ValueError('NRBF resolve depth limit')
            nodes[0] += 1
            if nodes[0] > _MAX_RESOLVE_NODES:
                raise ValueError('NRBF resolve node limit')
            tx = type(x)
            if tx is dict:
                oid = x.get('__ref__')
                if oid is not None:
                    if oid in seen:
                        return {'__cycle__': oid}, frozenset((oid,))
                    cached = memo.get(oid)
                    if cached is not None:
                        c_deps, c_val = cached
                        if not c_deps or c_deps <= seen:
                            return c_val, c_deps
                    target = objects.get(oid)
                    if target is None and oid not in objects:
                        raise ValueError('invalid NRBF reference')
                    unique_oids.add(oid)
                    if len(unique_oids) > _MAX_UNIQUE_OIDS:
                        raise ValueError('NRBF unique object limit')
                    seen.add(oid)
                    try:
                        resolved, deps = _res(target, depth + 1)
                    finally:
                        seen.remove(oid)
                    if oid not in deps:
                        memo[oid] = (deps, resolved)
                        return resolved, deps
                    # Self-cycle closed at oid: remove oid from propagated ancestor deps
                    # and do not cache across unrelated traversal paths.
                    return resolved, deps - frozenset((oid,))
                out = {}
                deps = _EMPTY_SET
                for k, val in x.items():
                    tv = type(val)
                    if tv is dict or tv is list:
                        rv, d = _res(val, depth + 1)
                        out[k] = rv
                        if d:
                            deps = d if not deps else (deps | d)
                    else:
                        out[k] = val
                return out, deps
            if tx is list:
                out_list = []
                deps = _EMPTY_SET
                for val in x:
                    tv = type(val)
                    if tv is dict or tv is list:
                        rv, d = _res(val, depth + 1)
                        out_list.append(rv)
                        if d:
                            deps = d if not deps else (deps | d)
                    else:
                        out_list.append(val)
                return out_list, deps
            return x, _EMPTY_SET

        return _res(v, 0)[0]


def decode(b):
    if not b.startswith(b'Binary'):raise ValueError('not AC Binary save')
    b=b[6:].split(b'||',1)[0].rstrip(b'\0\r\n ')
    r=Reader(base64.b64decode(b,validate=True));r.record()
    while True:
        v=r.record()
        if isinstance(v,dict) and '__end__' in v:break
    if any(r.b[r.p:]):raise ValueError('NRBF nonzero residual bytes')
    if r.root is None or r.root not in r.objects:
        raise ValueError('NRBF missing root object')
    return r.resolve(r.objects[r.root])
