# Final Test Checklist (Windows)

Use your own PC and sit at it: these faults cut its connection. Undo each fault
before creating the next.

## Before you start

- [ ] Run `ipconfig /all` and write down the IP address, subnet mask, gateway
      and DNS servers.
- [ ] Note whether IP and DNS assignment are Automatic or Manual
      (Settings > Network & internet > your network's properties).
- [ ] Run `python -m unittest -v`. All tests should pass.

## Tests

After each fault, run `python diagnose.py` and check the result and the ticket.

| Done | Test | How to create it | Expected result | How to undo it |
|---|---|---|---|---|
| [ ] | Healthy | Nothing | Five PASS lines; ticket matches `ipconfig /all` | Nothing |
| [ ] | Adapter | Unplug Ethernet and disconnect Wi-Fi | FAIL at Network adapter | Reconnect |
| [ ] | IP address | Set IP to Manual: `169.254.10.10`, mask `255.255.0.0`, no gateway | FAIL at IP address | Restore IP settings |
| [ ] | Router | Set IP to Manual: your own IP and mask, with an unused address as gateway | FAIL at Router | Restore IP settings |
| [ ] | Internet | Add the firewall rule below | FAIL at Internet | Remove the rule |
| [ ] | DNS | Set DNS to Manual: `192.0.2.1`, then run `ipconfig /flushdns` | FAIL at DNS | Restore DNS settings |

Firewall rule for the Internet test (PowerShell as administrator):

```powershell
New-NetFirewallRule -DisplayName "Diag Test Block" -Direction Outbound -RemoteAddress 8.8.8.8,1.1.1.1 -Action Block
Remove-NetFirewallRule -DisplayName "Diag Test Block"
```

The first line creates the fault. The second line undoes it.

## If a result is unexpected

- **Adapter test still passes:** another adapter is still connected.
- **Router fails on a healthy network:** the router may block ping.
- **DNS test still passes:** `ipconfig /all` may show an IPv6 DNS server that
  Windows is using instead.
- **`[ERROR]`:** the tool could not do its job. Read the message after it.

## When everything passes

- [ ] Restore the original settings and run the healthy test again.
- [ ] Update the Status note in `README.md`.
- [ ] Add any problems you found and fixed to `NOTES.md`.
