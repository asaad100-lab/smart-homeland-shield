"""Build the two SUMO networks used by the Smart Homeland Shield rerun.

  desert : 50 km two-lane highway, 120 km/h limit, no signals (S-A analogue)
  urban  : 12 km two-lane arterial, 60 km/h limit, 8 signalized junctions,
           90 s cycle, 45 s green / 45 s red, random per-junction offset (S-B analogue)

netconvert is used so the network is generated from plain node/edge descriptions
and every generated file can be rebuilt from this script alone.
"""
import os
import subprocess
import sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
NETS = os.path.join(HERE, "nets")

DESERT_L = 50000.0
URBAN_L = 12000.0
URBAN_JUNCTIONS = 8


def _write(path, text):
    with open(path, "w") as f:
        f.write(text)


def build_desert():
    d = os.path.join(NETS, "desert")
    os.makedirs(d, exist_ok=True)
    nodes = ['<nodes>']
    nodes.append('  <node id="D0" x="0" y="0" type="priority"/>')
    nodes.append('  <node id="D1" x="%g" y="0" type="priority"/>' % DESERT_L)
    nodes.append('</nodes>')
    _write(os.path.join(d, "desert.nod.xml"), "\n".join(nodes))

    edges = ['<edges>']
    for eid, a, b in (("E0", "D0", "D1"), ("E1", "D1", "D0")):
        edges.append('  <edge id="%s" from="%s" to="%s" numLanes="2" speed="33.33" priority="1"/>'
                     % (eid, a, b))
    edges.append('</edges>')
    _write(os.path.join(d, "desert.edg.xml"), "\n".join(edges))

    net = os.path.join(d, "desert.net.xml")
    subprocess.run([NETCONVERT, "-n", os.path.join(d, "desert.nod.xml"),
                    "-e", os.path.join(d, "desert.edg.xml"),
                    "-o", net, "--no-turnarounds", "true", "--geometry.remove", "false",
                    "--junctions.corner-detail", "0", "--no-internal-links", "true"],
                   check=True, capture_output=True)
    return net


def build_urban():
    d = os.path.join(NETS, "urban")
    os.makedirs(d, exist_ok=True)
    seg = URBAN_L / (URBAN_JUNCTIONS + 1)
    nodes = ['<nodes>']
    for i in range(URBAN_JUNCTIONS + 2):
        ntype = "priority" if i in (0, URBAN_JUNCTIONS + 1) else "traffic_light"
        nodes.append('  <node id="U%d" x="%g" y="0" type="%s"/>' % (i, i * seg, ntype))
    nodes.append('</nodes>')
    _write(os.path.join(d, "urban.nod.xml"), "\n".join(nodes))

    edges = ['<edges>']
    for i in range(URBAN_JUNCTIONS + 1):
        edges.append('  <edge id="F%d" from="U%d" to="U%d" numLanes="2" speed="16.67" priority="1"/>'
                     % (i, i, i + 1))
        edges.append('  <edge id="B%d" from="U%d" to="U%d" numLanes="2" speed="16.67" priority="1"/>'
                     % (i, i + 1, i))
    edges.append('</edges>')
    _write(os.path.join(d, "urban.edg.xml"), "\n".join(edges))

    net = os.path.join(d, "urban.net.xml")
    subprocess.run([NETCONVERT, "-n", os.path.join(d, "urban.nod.xml"),
                    "-e", os.path.join(d, "urban.edg.xml"),
                    "-o", net, "--no-turnarounds", "true",
                    "--tls.default-type", "static", "--tls.cycle.time", "90",
                    "--junctions.corner-detail", "0", "--no-internal-links", "true"],
                   check=True, capture_output=True)
    return net


def build_rural():
    d = os.path.join(NETS, "rural")
    os.makedirs(d, exist_ok=True)
    _write(os.path.join(d, "rural.nod.xml"),
           '<nodes>\n  <node id="R0" x="0" y="0" type="priority"/>\n  <node id="R1" x="30000" y="0" type="priority"/>\n</nodes>')
    edges = ['<edges>']
    for eid, a, b in (("E0", "R0", "R1"), ("E1", "R1", "R0")):
        edges.append('  <edge id="%s" from="%s" to="%s" numLanes="1" speed="25.0" priority="1"/>' % (eid, a, b))
    edges.append('</edges>')
    _write(os.path.join(d, "rural.edg.xml"), "\n".join(edges))
    net = os.path.join(d, "rural.net.xml")
    subprocess.run([NETCONVERT, "-n", os.path.join(d, "rural.nod.xml"), "-e", os.path.join(d, "rural.edg.xml"),
                    "-o", net, "--no-turnarounds", "true", "--geometry.remove", "false",
                    "--junctions.corner-detail", "0", "--no-internal-links", "true"],
                   check=True, capture_output=True)
    return net


def tls_link_counts(net_path):
    """Number of controlled connections per traffic light, read back from the net."""
    tree = ET.parse(net_path)
    out = {}
    for tl in tree.getroot().findall("tlLogic"):
        out[tl.get("id")] = len(tl.findall("phase")[0].get("state"))
    return out


def write_tls_program(net_path, out_path, offsets, green=45, red=45):
    """90 s cycle, 45 s green then 45 s red on the arterial (both directions together).

    offsets: dict tls_id -> offset seconds (per-run random, from the run seed).
    """
    counts = tls_link_counts(net_path)
    lines = ['<additional>']
    for tid in sorted(counts):
        n = counts[tid]
        off = float(offsets.get(tid, 0.0))
        lines.append('  <tlLogic id="%s" type="static" programID="shield" offset="%.1f">' % (tid, off))
        lines.append('    <phase duration="%d" state="%s"/>' % (green, "G" * n))
        lines.append('    <phase duration="%d" state="%s"/>' % (red, "r" * n))
        lines.append('  </tlLogic>')
    lines.append('</additional>')
    _write(out_path, "\n".join(lines))
    return counts


NETCONVERT = os.path.join(os.path.expanduser("~"), ".local", "bin", "netconvert")
if not os.path.exists(NETCONVERT):
    NETCONVERT = "netconvert"


if __name__ == "__main__":
    os.makedirs(NETS, exist_ok=True)
    dn = build_desert()
    un = build_urban()
    rn = build_rural()
    print("desert net:", dn)
    print("urban  net:", un)
    print("rural  net:", rn)
    print("urban tls:", tls_link_counts(un))
    # default offsets = 0; real runs regenerate per seed
    write_tls_program(un, os.path.join(NETS, "urban", "tls_default.add.xml"), {})
    print("ok")
