"""Read-only probe of a Rego 6xx controller through a raw TCP serial bridge.

Only read commands are allowed; anything else raises before it reaches the wire.
Usage: python probe_rego.py <host> <port>
"""
import socket
import sys
import time

READ_CMDS = {0x00, 0x02, 0x20, 0x40, 0x42, 0x7F}
GAP_S = 0.1


class Rego:
    def __init__(self, host, port):
        self.s = socket.create_connection((host, port), timeout=3)

    def _drain(self):
        self.s.settimeout(0.05)
        junk = b""
        try:
            while chunk := self.s.recv(256):
                junk += chunk
        except (socket.timeout, BlockingIOError):
            pass
        return junk

    def _read_exact(self, n, timeout=2.0):
        self.s.settimeout(timeout)
        buf = b""
        deadline = time.monotonic() + timeout
        while len(buf) < n and time.monotonic() < deadline:
            try:
                chunk = self.s.recv(n - len(buf))
            except socket.timeout:
                break
            if not chunk:
                raise ConnectionError("bridge closed the connection")
            buf += chunk
        return buf

    def request(self, cmd, addr=0, reply_len=5, retries=3):
        if cmd not in READ_CMDS:
            raise ValueError(f"refusing non-read command 0x{cmd:02X}")
        frame = bytes([0x81, cmd, (addr >> 14) & 3, (addr >> 7) & 0x7F, addr & 0x7F, 0, 0, 0])
        cs = 0
        for b in frame[2:]:
            cs ^= b
        frame += bytes([cs])
        last = None
        for _ in range(retries):
            time.sleep(GAP_S)
            junk = self._drain()
            if junk:
                print(f"    (drained {junk.hex(' ')})")
            self.s.sendall(frame)
            resp = self._read_exact(reply_len)
            last = resp
            if len(resp) == reply_len and resp[0] == 0x01:
                cs = 0
                for b in resp[1:-1]:
                    cs ^= b
                if cs == resp[-1]:
                    return resp
            time.sleep(0.2)
        raise IOError(f"no valid reply to {frame.hex(' ')}: got {last.hex(' ') if last else 'nothing'}")

    def read_int(self, cmd, addr):
        r = self.request(cmd, addr)
        v = ((r[1] & 3) << 14) | (r[2] << 7) | r[3]
        return v - 0x10000 if v & 0x8000 else v

    def read_text(self, cmd, addr=0):
        r = self.request(cmd, addr, reply_len=42)
        return bytes((r[1 + 2 * i] << 4) | r[2 + 2 * i] for i in range(20))


def show_text(raw):
    out = []
    for b in raw:
        if b == 0xDF:
            out.append("°")
        elif 0x20 <= b < 0x7F:
            out.append(chr(b))
        else:
            out.append(f"\\x{b:02x}")
    return "".join(out)


def scan(rego, title, cmd, addrs):
    print(f"== {title} (cmd 0x{cmd:02X})")
    for a in addrs:
        try:
            v = rego.read_int(cmd, a)
            print(f"  0x{a:04X}  raw={v:6d}  x0.1={v / 10:7.1f}  u16={v & 0xFFFF}")
        except IOError as e:
            print(f"  0x{a:04X}  ERROR {e}")


def main(host, port):
    rego = Rego(host, port)
    print("== version (cmd 0x7F):", rego.read_int(0x7F, 0))
    print("== firmware sysreg 0x0041:", rego.read_int(0x02, 0x0041))

    print("== display (cmd 0x20)")
    for line in range(4):
        print(f"  line {line}: |{show_text(rego.read_text(0x20, line))}|")

    print("== error log (cmd 0x40, then 0x42)")
    for i in range(6):
        raw = rego.read_text(0x40 if i == 0 else 0x42)
        code = raw[0]
        print(f"  [{i}] code={code:3d}  |{show_text(raw[1:])}|")
        if code == 255:
            break

    scan(rego, "front panel LEDs", 0x00, range(0x0012, 0x0017))
    scan(rego, "devices 0x01FB-0x0208", 0x02, range(0x01FB, 0x0209))
    scan(rego, "sensors 0x0209-0x0216", 0x02, range(0x0209, 0x0217))
    scan(rego, "control data 0x006B-0x0077", 0x02, range(0x006B, 0x0078))
    scan(rego, "settings 0x0000-0x0030", 0x02, range(0x0000, 0x0031))
    scan(rego, "misc settings", 0x02, [0x003C, 0x003D, 0x0042, 0x0043, 0x0052, 0x0076])
    scan(rego, "operating hours 0x0046-0x0051", 0x02, range(0x0046, 0x0052))


main(sys.argv[1], int(sys.argv[2]))
