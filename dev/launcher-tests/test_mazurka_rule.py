"""Mazurka rule: puts the flag back only where the base data has it, and off undoes only its own work."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import mazurka_rule


def put(tmp, rel, text):
    p = tmp / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(text)
    return p


def test_on_and_off(tmp_path):
    put(tmp_path, "server/data/zones/tower/zone.yaml", b"misc: [escape, mazurka]\n")
    put(tmp_path, "server/data/zones/city/zone.yaml", b"misc: [escape]\n")
    put(tmp_path, "server/data/zones/field/zone.yaml", b"misc: [mazurka]\n")
    t = put(tmp_path, "server/modules/phoenix/data/zones/tower/zone.yaml", b"a: 1\r\nmisc: [escape, pet]\r\nb: 2\r\n")
    c = put(tmp_path, "server/modules/phoenix/data/zones/city/zone.yaml", b"misc: [escape]\n")
    f = put(tmp_path, "server/modules/phoenix/data/zones/field/zone.yaml", b"misc: [mazurka]\n")
    assert len(mazurka_rule.apply(str(tmp_path), True)) == 1
    assert t.read_bytes() == b"a: 1\r\nmisc: [escape, pet, mazurka]\r\nb: 2\r\n"
    assert c.read_bytes() == b"misc: [escape]\n"
    assert mazurka_rule.apply(str(tmp_path), True) == []
    assert len(mazurka_rule.apply(str(tmp_path), False)) == 1
    assert t.read_bytes() == b"a: 1\r\nmisc: [escape, pet]\r\nb: 2\r\n"
    assert f.read_bytes() == b"misc: [mazurka]\n"
