import ipaddress
import re
import sys
try:
    if not re.fullmatch(r"[0-9.]+/[0-9]+", sys.argv[1]):
        raise ValueError
    net = ipaddress.IPv4Network(sys.argv[1], strict=False)
    address = ipaddress.IPv4Address(sys.argv[2]) if len(sys.argv) > 2 else None
except ValueError:
    sys.exit("Invalid")
if address:
    print("yes" if address in net else "no")
else:
    print(f"network: {net[0]}\nbroadcast: {net[-1]}\nmask: {net.netmask}\naddresses: {net.num_addresses}")
