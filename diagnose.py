"""Layered Network Fault Diagnostic Tool (Windows).

Step 1: check that a network adapter is connected.
Step 2: check that a connected adapter has a valid IP address.
Step 3: check that the router (default gateway) replies to ping.
Step 4: check that the internet is reachable by IP address.
Step 5: check that DNS can resolve a website name.
Step 6: save a support ticket as a text file.
This script does not change any system settings. It only writes the ticket.
"""

import json
import socket
import subprocess
from datetime import datetime
from pathlib import Path

# -Physical skips most virtual adapters (such as VPNs), which could look
# connected even when the real network card is not.
ADAPTER_COMMAND = "Get-NetAdapter -Physical | Select-Object Name, Status"

# InterfaceAlias is the adapter name, so we can match it with step 1.
IP_COMMAND = (
    "Get-NetIPAddress -AddressFamily IPv4 | "
    "Select-Object InterfaceAlias, IPAddress"
)

# 0.0.0.0/0 is the default route: "send everything else here".
# We filter with Where-Object because Get-NetRoute -DestinationPrefix gives an
# error when there is no match, and "no gateway" is a result we want to report.
GATEWAY_COMMAND = (
    "Get-NetRoute -AddressFamily IPv4 | "
    "Where-Object DestinationPrefix -eq '0.0.0.0/0' | "
    "Select-Object InterfaceAlias, NextHop"
)

# -join turns the list of servers into one piece of text.
DNS_COMMAND = (
    "Get-DnsClientServerAddress -AddressFamily IPv4 | "
    "Select-Object InterfaceAlias, "
    "@{Name='Servers'; Expression={$_.ServerAddresses -join ', '}}"
)

# Public DNS servers run by Google and Cloudflare. We use two companies so
# that one of them being down does not look like an internet fault.
INTERNET_IPS = ["8.8.8.8", "1.1.1.1"]

# Two names, so that one blocked website does not look like a DNS fault.
WEBSITE_NAMES = ["www.google.com", "www.microsoft.com"]

# Tickets are saved in a "tickets" folder next to this script.
TICKET_FOLDER = Path(__file__).parent / "tickets"

# For each check that can fail: (likely cause, next step).
ADVICE = {
    "Network adapter": (
        "Cable unplugged, Wi-Fi not joined, or adapter disabled.",
        "Check the cable or Wi-Fi, and that the adapter is enabled.",
    ),
    "IP address": (
        "The PC did not get an address from the DHCP server.",
        "Run 'ipconfig /renew'. If it fails, check the DHCP server or router.",
    ),
    "Router": (
        "Gateway missing or wrong, or the router is off or blocks ping.",
        "Check the gateway setting, then check that the router is on.",
    ),
    "Internet": (
        "Router's internet link or ISP is down, or a firewall blocks ping.",
        "Check if other devices are affected, then the router and the ISP.",
    ),
    "DNS": (
        "The DNS server is wrong or not answering.",
        "Check the DNS settings, then test with 'nslookup www.google.com'.",
    ),
}
NO_FAULT_ADVICE = (
    "No fault found in these five checks.",
    "Check the browser, proxy, VPN, and the website the user needs.",
)


def run_powershell(command):
    """Run a read-only PowerShell command and return its output as a list."""
    # @( ) makes sure we always get a list, even with one item or none.
    full_command = (
        "$ErrorActionPreference = 'Stop'; "
        f"ConvertTo-Json -InputObject @({command})"
    )
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", full_command],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=30,
        )
    except FileNotFoundError:
        raise RuntimeError("PowerShell was not found. Run this tool on Windows.")
    except subprocess.TimeoutExpired:
        raise RuntimeError("Windows took too long to answer.")

    if result.returncode != 0:
        raise RuntimeError(f"PowerShell failed: {result.stderr.strip()}")

    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError:
        raise RuntimeError("Windows returned data we could not read.")


def ping(address):
    """Return True if the address replies to ping."""
    try:
        result = subprocess.run(
            # -n 2 sends two pings, -w 1000 waits up to 1 second for each.
            ["ping", "-n", "2", "-w", "1000", address],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=15,
        )
    except FileNotFoundError:
        raise RuntimeError("The ping command was not found.")
    except subprocess.TimeoutExpired:
        return False

    # Windows ping can report success for "Destination host unreachable".
    # Only a real reply contains "TTL=".
    return "TTL=" in result.stdout


def get_connected_names(adapters):
    """Return the names of the adapters that are Up."""
    return [a["Name"] for a in adapters if a["Status"] == "Up"]


def check_adapter(adapters):
    """Return (passed, message) for the adapter check."""
    if not adapters:
        return False, "No physical network adapter was found."

    connected = get_connected_names(adapters)
    if connected:
        return True, "Connected: " + ", ".join(connected)

    details = ", ".join(f"{a['Name']} is {a['Status']}" for a in adapters)
    return False, "No adapter is connected. " + details


def get_ips(addresses, connected_names):
    """Return the IP addresses that belong to connected adapters."""
    # This ignores loopback and disconnected adapters.
    return [
        a["IPAddress"] for a in addresses
        if a["InterfaceAlias"] in connected_names
    ]


def check_ip(ips):
    """Return (passed, message) for the IP address check."""
    if not ips:
        return False, "The connected adapter has no IPv4 address."

    valid_ips = [ip for ip in ips if not ip.startswith("169.254.")]
    if valid_ips:
        return True, "Valid: " + ", ".join(valid_ips)

    return False, f"{ips[0]} is self-assigned (APIPA). DHCP did not answer."


def get_gateways(routes, connected_names):
    """Return the gateway addresses used by connected adapters."""
    # A NextHop of 0.0.0.0 means there is no router address on that route.
    return [
        r["NextHop"] for r in routes
        if r["InterfaceAlias"] in connected_names and r["NextHop"] != "0.0.0.0"
    ]


def get_dns_servers(dns_settings, connected_names):
    """Return the DNS servers set on connected adapters."""
    return [
        d["Servers"] for d in dns_settings
        if d["InterfaceAlias"] in connected_names and d["Servers"]
    ]


def check_gateway(gateways):
    """Return (passed, message) for the router check."""
    if not gateways:
        return False, "No default gateway is set."

    for gateway in gateways:
        if ping(gateway):
            return True, f"{gateway} replied to ping."

    return False, "No ping reply from " + ", ".join(gateways)


def check_internet():
    """Return (passed, message) for the internet check."""
    for address in INTERNET_IPS:
        if ping(address):
            return True, f"{address} replied to ping."

    return False, "No ping reply from " + ", ".join(INTERNET_IPS)


def check_dns():
    """Return (passed, message) for the DNS check."""
    for name in WEBSITE_NAMES:
        try:
            address = socket.gethostbyname(name)
        except OSError:
            continue  # This name failed, so try the next one.
        return True, f"{name} is {address}"

    return False, "Could not resolve " + ", ".join(WEBSITE_NAMES)


def collect_info():
    """Read the network details used by the checks and the ticket."""
    adapters = run_powershell(ADAPTER_COMMAND)
    names = get_connected_names(adapters)
    return {
        "adapters": adapters,
        "ips": get_ips(run_powershell(IP_COMMAND), names),
        "gateways": get_gateways(run_powershell(GATEWAY_COMMAND), names),
        "dns_servers": get_dns_servers(run_powershell(DNS_COMMAND), names),
    }


def run_checks(info):
    """Run the checks in order, stop at the first failure, return results."""
    # Each entry is: name, function to call, list of values to give it.
    checks = [
        ("Network adapter", check_adapter, [info["adapters"]]),
        ("IP address", check_ip, [info["ips"]]),
        ("Router", check_gateway, [info["gateways"]]),
        ("Internet", check_internet, []),
        ("DNS", check_dns, []),
    ]
    results = []
    for name, check, values in checks:
        passed, message = check(*values)
        results.append((name, passed, message))
        print(format_result(name, passed, message))
        if not passed:
            break
    return results


def format_result(name, passed, message):
    """Return one check result as a line of text."""
    status = "PASS" if passed else "FAIL"
    return f"[{status}] {name}: {message}"


def get_advice(results):
    """Return (likely cause, next step) based on the last check that ran."""
    name, passed, _ = results[-1]
    return NO_FAULT_ADVICE if passed else ADVICE[name]


def build_ticket(info, results, now):
    """Return the full ticket as text."""
    cause, next_step = get_advice(results)
    lines = [
        "NETWORK SUPPORT TICKET",
        f"Time:          {now:%Y-%m-%d %H:%M:%S}",
        f"Computer name: {socket.gethostname()}",
        f"IP address:    {', '.join(info['ips']) or 'Not found'}",
        f"Gateway:       {', '.join(info['gateways']) or 'Not found'}",
        f"DNS servers:   {', '.join(info['dns_servers']) or 'Not found'}",
        "",
        "Results (checks stop at the first failure):",
    ]
    lines += [format_result(*result) for result in results]
    lines += ["", f"Likely cause: {cause}", f"Next step:    {next_step}"]
    return "\n".join(lines) + "\n"


def save_ticket(text, now):
    """Save the ticket as a text file and return its path."""
    # Windows does not allow ":" in file names, so the time uses "-".
    path = TICKET_FOLDER / f"ticket_{now:%Y-%m-%d_%H-%M-%S}.txt"
    try:
        TICKET_FOLDER.mkdir(exist_ok=True)
        path.write_text(text, encoding="utf-8")
    except OSError as error:
        raise RuntimeError(f"Could not save the ticket: {error}")
    return path


def main():
    print("Network Fault Diagnostic Tool")
    try:
        info = collect_info()
        results = run_checks(info)
        cause, next_step = get_advice(results)
        print(f"\nLikely cause: {cause}\nNext step:    {next_step}")

        now = datetime.now()
        path = save_ticket(build_ticket(info, results, now), now)
        print(f"\nTicket saved: {path}")
    except RuntimeError as error:
        # The tool itself failed. This is not the same as a network fault.
        print(f"[ERROR] {error}")


if __name__ == "__main__":
    main()
