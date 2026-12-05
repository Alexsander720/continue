"""Bounded data-only subset of MS-NRBF; never loads .NET classes or executes code."""
import base64
import struct


_I32 = struct.Struct('<i').unpack_from
_HDR = struct.Struct('<iiii').unpack_from
_MAX_DEPTH = 64
_MAX_RESOLVE_NODES = 400_000
_MAX_UNIQUE_OIDS = 500_000
_MAX_EXPANDED_NODES = 1_000_000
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
        self._prim_array_oids = set()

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
                if not 1 <= rank <= 32:
                    raise ValueError('NRBF array rank')
                dims = [self.count() for _ in range(rank)]
                if arraytype >= 3:
                    for _ in range(rank):
                        self.i32()
                total = 1
                for dim in dims:
                    if dim == 0:
                        total = 0
                        break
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
                    self._prim_array_oids.add(oid)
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
        # Context-aware memo: oid -> (ext_cycle_deps, expanded_oids_with_cycles, height, tree_size, resolved_value).
        # Theorem: resolve(oid, seen') == resolve(oid, seen) iff:
        #   1) every ancestor that triggered {'__cycle__': a} inside oid is still in seen' (ext_deps <= seen'), AND
        #   2) no oid expanded along any cyclic path inside oid is now in seen' (seen'.isdisjoint(c_vis)).
        # Pure acyclic subgraphs have c_deps == empty and c_vis == empty (zero set overhead).
        # Depth & size safety: height enforces depth + c_height <= _MAX_DEPTH, and tree_size enforces
        # expanded_nodes <= _MAX_EXPANDED_NODES even across memoized DAG hits so callers (e.g. json.dumps)
        # can never hit exponential blowup / MemoryError.
        memo = {}
        unique_oids = set()
        prim_oids = self._prim_array_oids
        nodes = [0]
        expanded = [0]

        def _merge_vis(acc, cv):
            if not cv:
                return acc
            if not acc:
                return cv
            if type(acc) is set:
                acc.update(cv)
                return acc
            if len(cv) > len(acc):
                merged = set(cv)
                merged.update(acc)
                return merged
            merged = set(acc)
            merged.update(cv)
            return merged

        def _res(x, depth, count_node=True):
            if depth > _MAX_DEPTH or len(seen) > _MAX_DEPTH:
                raise ValueError('NRBF resolve depth limit')
            if count_node:
                nodes[0] += 1
                if nodes[0] > _MAX_RESOLVE_NODES:
                    raise ValueError('NRBF resolve node limit')
            tx = type(x)
            if tx is dict:
                oid = x.get('__ref__')
                if oid is not None:
                    if oid in seen:
                        if depth + 1 > _MAX_DEPTH:
                            raise ValueError('NRBF resolve depth limit')
                        expanded[0] += 1
                        if expanded[0] > _MAX_EXPANDED_NODES:
                            raise ValueError('NRBF expanded tree size limit')
                        return {'__cycle__': oid}, frozenset((oid,)), _EMPTY_SET, 1, 1
                    cached = memo.get(oid)
                    if cached is not None:
                        c_deps, c_vis, c_height, c_size, c_val = cached
                        if (not c_deps or c_deps <= seen) and (not c_vis or seen.isdisjoint(c_vis)):
                            if depth + c_height > _MAX_DEPTH:
                                raise ValueError('NRBF resolve depth limit')
                            expanded[0] += c_size
                            if expanded[0] > _MAX_EXPANDED_NODES:
                                raise ValueError('NRBF expanded tree size limit')
                            return c_val, c_deps, c_vis, c_height, c_size
                    target = objects.get(oid)
                    if target is None and oid not in objects:
                        raise ValueError('invalid NRBF reference')
                    unique_oids.add(oid)
                    if len(unique_oids) > _MAX_UNIQUE_OIDS:
                        raise ValueError('NRBF unique object limit')
                    if oid in prim_oids:
                        # Primitive array (no child refs): first visit is already bounded by input size,
                        # so charge 1 structural node and record full length as dup_sz for DAG memo hits.
                        if depth + 1 > _MAX_DEPTH:
                            raise ValueError('NRBF resolve depth limit')
                        expanded[0] += 1
                        if expanded[0] > _MAX_EXPANDED_NODES:
                            raise ValueError('NRBF expanded tree size limit')
                        resolved = list(target)
                        dup_sz = max(1, len(resolved))
                        memo[oid] = (_EMPTY_SET, _EMPTY_SET, 1, dup_sz, resolved)
                        return resolved, _EMPTY_SET, _EMPTY_SET, 1, dup_sz
                    seen.add(oid)
                    try:
                        # Count logical target node once (ref + target share one logical node).
                        resolved, deps, vis, h, sz = _res(target, depth, False)
                    finally:
                        seen.remove(oid)
                    if depth + h > _MAX_DEPTH:
                        raise ValueError('NRBF resolve depth limit')
                    ext_deps = (deps - frozenset((oid,))) if oid in deps else deps
                    if deps or vis:
                        if not vis:
                            node_vis = frozenset((oid,))
                        elif oid in vis:
                            node_vis = vis
                        elif type(vis) is set:
                            vis.add(oid)
                            node_vis = vis
                        else:
                            node_vis = vis | frozenset((oid,))
                    else:
                        node_vis = _EMPTY_SET
                    if len(node_vis) <= 8192:
                        frozen_vis = node_vis if type(node_vis) is frozenset else frozenset(node_vis)
                        memo[oid] = (ext_deps, frozen_vis, h, sz, resolved)
                        return resolved, ext_deps, frozen_vis, h, sz
                    return resolved, ext_deps, node_vis, h, sz
                if depth + 1 > _MAX_DEPTH:
                    raise ValueError('NRBF resolve depth limit')
                expanded[0] += 1
                if expanded[0] > _MAX_EXPANDED_NODES:
                    raise ValueError('NRBF expanded tree size limit')
                out = {}
                deps = _EMPTY_SET
                vis = _EMPTY_SET
                max_h = 0
                tree_sz = 1
                next_depth = depth + 1
                for k, val in x.items():
                    tv = type(val)
                    if tv is dict or tv is list:
                        rv, d, cv, ch, cs = _res(val, next_depth, True)
                        out[k] = rv
                        tree_sz += cs
                        if d:
                            deps = d if not deps else (deps | d)
                        if cv:
                            vis = _merge_vis(vis, cv)
                        if ch > max_h:
                            max_h = ch
                    else:
                        out[k] = val
                        tree_sz += 1
                        expanded[0] += 1
                        if expanded[0] > _MAX_EXPANDED_NODES:
                            raise ValueError('NRBF expanded tree size limit')
                height = 1 + max_h
                if depth + height > _MAX_DEPTH:
                    raise ValueError('NRBF resolve depth limit')
                return out, deps, vis, height, tree_sz
            if tx is list:
                if depth + 1 > _MAX_DEPTH:
                    raise ValueError('NRBF resolve depth limit')
                expanded[0] += 1
                if expanded[0] > _MAX_EXPANDED_NODES:
                    raise ValueError('NRBF expanded tree size limit')
                out_list = []
                deps = _EMPTY_SET
                vis = _EMPTY_SET
                max_h = 0
                tree_sz = 1
                next_depth = depth + 1
                for val in x:
                    tv = type(val)
                    if tv is dict or tv is list:
                        rv, d, cv, ch, cs = _res(val, next_depth, True)
                        out_list.append(rv)
                        tree_sz += cs
                        if d:
                            deps = d if not deps else (deps | d)
                        if cv:
                            vis = _merge_vis(vis, cv)
                        if ch > max_h:
                            max_h = ch
                    else:
                        out_list.append(val)
                        tree_sz += 1
                        expanded[0] += 1
                        if expanded[0] > _MAX_EXPANDED_NODES:
                            raise ValueError('NRBF expanded tree size limit')
                height = 1 + max_h
                if depth + height > _MAX_DEPTH:
                    raise ValueError('NRBF resolve depth limit')
                return out_list, deps, vis, height, tree_sz
            expanded[0] += 1
            if expanded[0] > _MAX_EXPANDED_NODES:
                raise ValueError('NRBF expanded tree size limit')
            return x, _EMPTY_SET, _EMPTY_SET, 0, 1

        return _res(v, 0, True)[0]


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
    return r.resolve({'__ref__': r.root})
