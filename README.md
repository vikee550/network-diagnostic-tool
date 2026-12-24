# Layered Network Fault Diagnostic Tool

A Python command-line tool for Windows that finds which network layer has
failed and saves a support ticket.

Users often report "internet not working" with no other details. This tool
checks the connection one layer at a time and stops at the first failure, so
support staff know where to start.

> **Status:** tested with simulated faults. Testing on a real Windows PC is
> still to be done.

## What it checks

| Order | Check | How | A failure suggests |
|---|---|---|---|
| 1 | Network adapter | `Get-NetAdapter` | Cable unplugged, Wi-Fi not joined, or adapter disabled |
| 2 | IP address | `Get-NetIPAddress` | No address from DHCP (169.254.x.x) |
| 3 | Router | Ping the default gateway | Wrong gateway, or router off |
| 4 | Internet | Ping 8.8.8.8, then 1.1.1.1 | Router's internet link, ISP, or firewall |
| 5 | DNS | Look up a website name | Wrong or unresponsive DNS server |

Each layer depends on the ones before it, so the first failure is the best
place to start.

## How to run it

You need Windows and Python 3.7 or later. There is nothing else to install.

```
python diagnose.py
```

The tool does not change any system settings. It only writes the ticket file.

To run the automated tests on any computer:

```
python -m unittest -v
```

## Example ticket

A ticket is saved in the `tickets` folder on every completed run, even if no
fault is found. This example shows a DNS fault:

```
NETWORK SUPPORT TICKET
Time:          2026-01-15 10:30:00
Computer name: OFFICE-PC-01
IP address:    192.168.1.20
Gateway:       192.168.1.1
DNS servers:   192.168.1.1

Results (checks stop at the first failure):
[PASS] Network adapter: Connected: Wi-Fi
[PASS] IP address: Valid: 192.168.1.20
[PASS] Router: 192.168.1.1 replied to ping.
[PASS] Internet: 8.8.8.8 replied to ping.
[FAIL] DNS: Could not resolve www.google.com, www.microsoft.com

Likely cause: The DNS server is wrong or not answering.
Next step:    Check the DNS settings, then test with 'nslookup www.google.com'.
```

Tickets contain computer names and IP addresses, so `.gitignore` keeps the
`tickets` folder out of Git.

## Known limits

- Some routers and firewalls block ping. Checks 3 and 4 can then fail even
  though the connection works.
- Windows remembers recent DNS answers, so check 5 can pass for a while after
  DNS breaks.
- It checks IPv4 only.
- With a Hyper-V external switch, the IP address can sit on a virtual adapter
  that the tool skips.

## Project files

- `diagnose.py`: the tool
- `test_diagnose.py`: automated tests that simulate each fault
- `TESTING.md`: checklist for testing on a real Windows PC
- `NOTES.md`: what was built at each step, why, and the problems solved
