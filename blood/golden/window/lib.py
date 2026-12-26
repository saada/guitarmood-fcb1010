"""What the golden makers and replays of blood/window share: the built library behind ctypes, called as the host calls it, and
a folder's files as data."""
import ctypes
import json


class Bridge:
    """One bridge of LIB, its state kept between calls as guitarmood-host does."""

    def __init__(self, path, name):
        self.lib, self.name, self.state = ctypes.CDLL(path), name, b""
        p, n = ctypes.c_char_p, ctypes.c_size_t
        self.lib.gm_call.argtypes = [p, n, p, n, p, n, p, n, ctypes.POINTER(ctypes.c_int64), n]
        self.out, self.after = ctypes.create_string_buffer(8 << 20), ctypes.create_string_buffer(8 << 20)

    def about(self, name):
        """What the library says of the bridge QML knows as `name`."""
        self.lib.gm_describe.argtypes, self.lib.gm_describe.restype = [ctypes.c_char_p, ctypes.c_size_t], ctypes.c_int64
        n = self.lib.gm_describe(self.out, len(self.out))
        return next(d for d in json.loads(ctypes.string_at(self.out, n)) if d["name"] == name)

    def call(self, slot, args=(), at=None, read=None):
        q = json.dumps({"bridge": self.name, "slot": slot, "args": list(args), "read": read or {}, "mono": 0.0,
                        **(at or {"now": 0.0, "ns": "0", "hex": "0000"})}, ensure_ascii=False).encode()
        lens = (ctypes.c_int64 * 2)()
        ok = self.lib.gm_call(q, len(q), self.state, len(self.state), self.out, len(self.out), self.after, len(self.after), lens, 2)
        if ok != 1:
            return {"error": f"trapped, or too big: {list(lens)}"}
        r = json.loads(ctypes.string_at(self.out, lens[0]))
        if "error" not in r:
            self.state = ctypes.string_at(self.after, lens[1])
        return r


def tree(root, dated=lambda p: False):
    """{path: [text, mode, mtime or 0]} of every file under root."""
    out = {}
    for p in sorted(root.rglob("*")):
        if p.is_file() and not p.is_symlink():
            st = p.stat()
            out[str(p.relative_to(root))] = [p.read_text(), st.st_mode & 0o777, st.st_mtime_ns if dated(p) else 0]
    return out


class Tally:
    def __init__(self):
        self.checks = self.wrong = 0

    def check(self, what, got, want):
        self.checks += 1
        if got != want:
            self.wrong += 1
            if self.wrong <= 8:
                if isinstance(got, list) and isinstance(want, list) and len(got) == len(want):
                    got, want = dict(enumerate(got)), dict(enumerate(want))
                while isinstance(got, dict) and isinstance(want, dict) and got.keys() | want.keys():
                    k = next(k for k in {**want, **got} if got.get(k, "missing") != want.get(k, "missing"))
                    what, got, want = f"{what}.{k}", got.get(k, "missing"), want.get(k, "missing")
                    if isinstance(got, list) and isinstance(want, list) and len(got) == len(want):
                        got, want = dict(enumerate(got)), dict(enumerate(want))
                print(f"MISMATCH {what}:\n  got  {str(got)[:300]}\n  want {str(want)[:300]}")

    def end(self):
        print(f"{self.checks} checks, {self.wrong} wrong")
        raise SystemExit(1 if self.wrong else 0)
