"""A tiny scripted offline player for Minecraft 1.21.11: players for test games without the memory a real game needs. It
joins, stands still (teleport it with RCON), follows server switches of the proxy, respawns by itself and remembers what
the server told it. It sees no blocks or entities: check those with RCON, and looks with a real client (mc_clients.py).

Usage:
  python tools/bot.py run <name> <host:port> <control port>    joins and stays (run it in the background)
  python tools/bot.py do <control port> <action> [text]        one of these:
    cmd <command>       runs a command and shows the answer
    slot <0-8>          holds that hotbar slot
    use                 right-clicks with the held item
    interact <x y z>    right-clicks the entity nearest to that spot (it must be within reach)
    place <x y z>       places the held block there, on top of the block below (it must be within reach)
    menu                lists the open menu: slot, amount, item id (registries.json of the data generator), texts
    click <slot>        left-clicks a slot of the open menu
    close               closes the menu
    log | clear | status | quit
Example: python tools/bot.py do 25571 cmd "bw join mini"
"""
import json
import socket
import struct
import sys
import threading
import time
import uuid
import zlib

PROTOCOL = 774  # 1.21.11; the packet ids below come from its data generator (net.minecraft.data.Main --reports)


def varint(value):
    value &= 0xFFFFFFFF
    out = b""
    while True:
        if value < 0x80:
            return out + bytes([value])
        out += bytes([value & 0x7F | 0x80])
        value >>= 7


def string(text):
    data = text.encode("utf-8")
    return varint(len(data)) + data


class Reader:
    def __init__(self, data):
        self.data, self.pos = data, 0

    def take(self, count):
        self.pos += count
        return self.data[self.pos - count:self.pos]

    def num(self, fmt):
        return struct.unpack(">" + fmt, self.take(struct.calcsize(fmt)))[0]

    def varint(self):
        value = shift = 0
        while True:
            byte = self.take(1)[0]
            value |= (byte & 0x7F) << shift
            if byte < 0x80:
                return value - (1 << 32) if value >= 1 << 31 else value
            shift += 7

    def nbt(self, kind=None):
        """One nameless NBT value (how texts are sent)."""
        kind = self.num("B") if kind is None else kind
        text = lambda: self.take(self.num("H")).decode("utf-8", "replace")
        if kind == 0:
            return None
        if kind in (1, 2, 3, 4, 5, 6):
            return self.num("bhiqfd"[kind - 1])
        if kind == 7:
            return list(self.take(self.num("i")))
        if kind == 8:
            return text()
        if kind == 9:
            inner, count = self.num("B"), self.num("i")
            return [self.nbt(inner) for _ in range(count)]
        if kind == 10:
            values = {}
            while (inner := self.num("B")) != 0:
                name = text()
                values[name] = self.nbt(inner)
            return values
        return [self.num("i" if kind == 11 else "q") for _ in range(self.num("i"))]


def item(r):
    """An item stack as (amount, item id, name, lore), or None for an empty slot."""
    amount = r.varint()
    if amount <= 0:
        return None
    kind, added, removed = r.varint(), r.varint(), r.varint()
    name, lore = "", []
    for _ in range(added):
        component = r.varint()
        if component == 0:  # custom_data
            r.nbt()
        elif component in (1, 2, 3, 19):  # max_stack_size, max_damage, damage, repair_cost
            r.varint()
        elif component in (6, 9):  # custom_name, item_name
            name = plain(r.nbt())
        elif component == 11:  # lore
            lore = [plain(r.nbt()) for _ in range(r.varint())]
        elif component == 13:  # enchantments
            for _ in range(2 * r.varint()):
                r.varint()
        elif component == 18:  # tooltip_display
            r.num("?")
            for _ in range(r.varint()):
                r.varint()
        elif component == 21:  # enchantment_glint_override
            r.num("?")
        elif component != 4:  # unbreakable has no data
            raise ValueError(f"component {component} is not known here")
    for _ in range(removed):
        r.varint()
    return amount, kind, name, lore


def plain(component):
    if isinstance(component, dict):
        own = component.get("text", component.get("", ""))
        if "translate" in component:
            own = component["translate"] + "(" + ", ".join(plain(part) for part in component.get("with", [])) + ")"
        return str(own) + "".join(plain(part) for part in component.get("extra", []))
    if isinstance(component, list):
        return "".join(plain(part) for part in component)
    return str(component)


class Bot:
    def __init__(self, name, address):
        self.name = name
        host, port = address.split(":")
        self.sock = socket.create_connection((host, int(port)), timeout=30)
        self.sock.settimeout(None)
        self.lock = threading.Lock()
        self.threshold = -1
        self.state = "login"
        self.entity = None
        self.position = None
        self.health = None
        self.pushes = 0
        self.entities = {}
        self.menu = None  # container id, state id, title, items
        self.sequence = 0
        self.log = []
        self.send(0, varint(PROTOCOL) + string(host) + struct.pack(">H", int(port)) + varint(2))
        self.send(0, string(name) + uuid.uuid4().bytes)

    def note(self, text):
        self.log.append(f"{time.strftime('%H:%M:%S')} {text}")
        print(self.log[-1], flush=True)

    def send(self, packet, body=b""):
        data = varint(packet) + body
        if self.threshold >= 0:
            data = varint(len(data)) + zlib.compress(data) if len(data) >= self.threshold else b"\x00" + data
        with self.lock:
            self.sock.sendall(varint(len(data)) + data)

    def exactly(self, count):
        data = b""
        while len(data) < count:
            chunk = self.sock.recv(count - len(data))
            if not chunk:
                raise ConnectionError("the server closed the connection")
            data += chunk
        return data

    def receive(self):
        length = shift = 0
        while True:
            byte = self.exactly(1)[0]
            length |= (byte & 0x7F) << shift
            shift += 7
            if byte < 0x80:
                break
        reader = Reader(self.exactly(length))
        if self.threshold >= 0:
            size = reader.varint()
            rest = reader.data[reader.pos:]
            reader = Reader(zlib.decompress(rest) if size else rest)
        return reader.varint(), reader

    def run(self):
        try:
            while True:
                packet, reader = self.receive()
                getattr(self, self.state)(packet, reader)
        except (ConnectionError, OSError) as e:
            self.note(f"[disconnected] {e}")
            self.state = "closed"

    def login(self, packet, r):
        if packet == 0:
            self.note("[login refused] " + r.take(r.varint()).decode("utf-8", "replace"))
        elif packet == 3:
            self.threshold = r.varint()
        elif packet == 4:
            self.send(2, varint(r.varint()) + b"\x00")
        elif packet == 2:
            self.send(3)
            self.state = "configuration"
            self.information()

    def information(self):
        self.send(0 if self.state == "configuration" else 13,
                  string("en_us") + b"\x04" + varint(0) + b"\x01\x7f" + varint(1) + b"\x00\x01" + varint(2))

    def configuration(self, packet, r):
        if packet == 2:
            self.note("[kicked] " + plain(r.nbt()))
        elif packet == 3:
            self.send(3)
            self.state = "play"
        elif packet == 4:
            self.send(4, r.take(8))
        elif packet == 5:
            self.send(5, r.take(4))
        elif packet == 9:
            pack = r.take(16)
            self.send(6, pack + varint(3))
            self.send(6, pack + varint(0))
        elif packet == 14:
            self.send(7, varint(0))
        elif packet == 19:
            self.send(9)

    def play(self, packet, r):
        if packet == 43:
            self.send(27, r.take(8))
        elif packet == 59:
            self.send(44, r.take(4))
        elif packet == 11:
            self.send(10, struct.pack(">f", 20.0))
        elif packet == 48:
            self.entity = r.num("i")
            self.entities.clear()
            self.note("[joined a world]")
        elif packet == 80:
            self.entities.clear()
            self.send(43)
        elif packet == 1:
            entity = r.varint()
            r.take(16)
            r.varint()
            self.entities[entity] = [r.num("d") for _ in range(3)]
        elif packet == 75:
            for _ in range(r.varint()):
                self.entities.pop(r.varint(), None)
        elif packet == 57:
            container = r.varint()
            r.varint()
            self.menu = [container, 0, plain(r.nbt()), {}]
            self.note(f"[menu] {self.menu[2]}")
        elif packet == 18:
            container, state = r.varint(), r.varint()
            if self.menu and self.menu[0] == container:
                self.menu[1] = state
                self.menu[3] = {}
                try:
                    for slot in range(r.varint()):
                        self.menu[3][slot] = item(r)
                except ValueError as e:
                    self.menu[3][slot] = (0, 0, f"[can't read this and later items: {e}]", [])
        elif packet == 17:
            self.menu = None
        elif packet == 116:
            self.send(15)
            self.state = "configuration"
            self.note("[switching server]")
        elif packet == 70:
            teleport = r.varint()
            self.position = [r.num("d") for _ in range(3)]
            self.send(0, varint(teleport))  # no move packets: it has no gravity, and the server kicks floating players
            self.send(43)
        elif packet == 102:
            self.health = r.num("f")
            if self.health <= 0:
                self.note("[died, respawning]")
                self.send(11, varint(0))
        elif packet == 99:
            if r.varint() == self.entity:
                self.pushes += 1
        elif packet == 119:
            text = plain(r.nbt())
            self.note(("(above the hotbar) " if r.num("?") else "") + text)
        elif packet == 112:
            self.note("(title) " + plain(r.nbt()))
        elif packet == 32:
            self.note("[kicked] " + plain(r.nbt()))

    def slot(self, number):
        self.send(52, struct.pack(">h", int(number)))

    def use(self):
        self.sequence += 1
        self.send(64, varint(0) + varint(self.sequence) + struct.pack(">ff", 0, 0))

    def interact(self, x, y, z):
        nearest = min(self.entities, key=lambda e: sum((a - b) ** 2 for a, b in zip(self.entities[e], (x, y, z))))
        self.send(25, varint(nearest) + varint(0) + varint(0) + b"\x00")

    def place(self, x, y, z):
        below = (int(x) & 0x3FFFFFF) << 38 | (int(z) & 0x3FFFFFF) << 12 | (int(y) - 1) & 0xFFF
        self.sequence += 1
        self.send(63, varint(0) + struct.pack(">Q", below) + varint(1) + struct.pack(">fff??", 0.5, 1, 0.5, False, False)
                  + varint(self.sequence))

    def click(self, number):
        if self.menu is None:
            self.note("[no menu is open]")
            return
        self.send(17, varint(self.menu[0]) + varint(self.menu[1]) + struct.pack(">hb", int(number), 0) + varint(0)
                  + varint(0) + b"\x00")

    def close(self):
        if self.menu:
            self.send(18, varint(self.menu[0]))
            self.menu = None

    def action(self, action, text):
        if action == "cmd":
            seen = len(self.log)
            self.send(6, string(text.lstrip("/")))
            time.sleep(1)
            return self.log[seen:]
        if action in ("slot", "use", "interact", "place", "click", "close"):
            seen = len(self.log)
            getattr(self, action)(*map(float, text.split()))
            time.sleep(0.5)
            return self.log[seen:]
        if action == "menu":
            return [f"{slot:2}: {found[0]}x #{found[1]} {found[2]}" + "".join(f" / {line}" for line in found[3] if line.strip())
                    for slot, found in (self.menu[3] if self.menu else {}).items() if found] or ["no menu is open"]
        if action == "log":
            return self.log[-60:]
        if action == "clear":
            self.log.clear()
            self.pushes = 0
        return [f"{self.name}: {self.state}, at {self.position}, health {self.health}, pushed {self.pushes} times"]


def run(name, address, control):
    bot = Bot(name, address)
    threading.Thread(target=bot.run, daemon=True).start()
    with socket.create_server(("127.0.0.1", control)) as server:
        while True:
            connection, _ = server.accept()
            with connection, connection.makefile("rw", encoding="utf-8") as stream:
                request = json.loads(stream.readline())
                if request["action"] == "quit":
                    stream.write(json.dumps(["bye"]) + "\n")
                    return
                try:
                    answer = bot.action(request["action"], request["text"])
                except OSError as e:
                    answer = [f"[error] {e}"]
                stream.write(json.dumps(answer) + "\n")


def do(control, action, text=""):
    with socket.create_connection(("127.0.0.1", control), timeout=20) as connection:
        with connection.makefile("rw", encoding="utf-8") as stream:
            stream.write(json.dumps({"action": action, "text": text}) + "\n")
            stream.flush()
            print("\n".join(json.loads(stream.readline())))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if len(sys.argv) == 5 and sys.argv[1] == "run":
        run(sys.argv[2], sys.argv[3], int(sys.argv[4]))
    elif len(sys.argv) in (4, 5) and sys.argv[1] == "do":
        do(int(sys.argv[2]), *sys.argv[3:])
    else:
        sys.exit(__doc__)
