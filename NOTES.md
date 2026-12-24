# Project Notes

## Step 1: Network adapter check

**What we built**
- `get_adapters()` asks Windows (through PowerShell) for its physical adapters.
- `check_adapter()` decides PASS or FAIL from that list.
- `main()` runs the check and prints the result.

**Why**
- The adapter is the lowest layer we check. Without a link, every later check fails.
- `Get-NetAdapter` can return JSON, which is safer to read than `ipconfig` text.
- Getting data and judging data are separate functions, so the decision can be
  tested with made-up adapters.
- ERROR (the tool could not check) is different from FAIL (a network fault).

**Problems faced and how we fixed them**
- PowerShell normally returns one item, not a list, when there is one adapter.
  We wrapped the command in `@( )` so Python always gets a list.
- VPN and other virtual adapters could look connected when the real card is not.
  We used `-Physical` to skip most of them.
- The code was written on Linux, which has no `Get-NetAdapter`. We tested the
  decision logic there with sample data. Still to do: test on a real Windows PC.

## Step 2: Valid IP address check

**What we built**
- `check_ip()` passes if a connected adapter has an IPv4 address that does not
  start with 169.254.
- `run_checks()` runs the checks in order and stops at the first failure.
- `run_powershell()` replaces `get_adapters()`, so both checks share one function.

**Why**
- A 169.254 address (APIPA) means Windows got no answer from a DHCP server.
- Stopping at the first failure points to the layer that is actually broken.

**Problems faced and how we fixed them**
- Windows also lists addresses for loopback (127.0.0.1) and can list 169.254
  addresses for disconnected adapters. We only look at adapters that are Up.
- Step 2 needed the same PowerShell and error handling code as step 1. We moved
  it into one shared function instead of copying it.
- Known limit: with a Hyper-V external switch, the IP can sit on a virtual
  adapter that `-Physical` skips, so this check could fail wrongly.
- Still to do: test steps 1 and 2 on a real Windows PC. So far only sample data
  has been used.

## Step 3: Router (default gateway) check

**What we built**
- `get_gateways()` finds the default gateway of each connected adapter.
- `ping()` returns True only if the address really replied.
- `check_gateway()` passes if a gateway replies to ping.

**Why**
- All traffic leaving the local network goes through the gateway. If it replies,
  the local network works and the fault is probably further out.
- "No gateway set" and "gateway does not reply" need different fixes, so they
  have different messages.

**Problems faced and how we fixed them**
- Windows ping can report success for "Destination host unreachable". We look
  for `TTL=` in the output, which only a real reply contains.
- `Get-NetRoute -DestinationPrefix` gives an error when nothing matches. That
  would show ERROR instead of FAIL, so we filter with `Where-Object`.
- Known limit: some routers block ping. This check would then fail even though
  the router works.
- Still to do: test steps 1 to 3 on a real Windows PC. So far only sample data
  has been used.

## Step 4: Internet check (by IP address)

**What we built**
- `check_internet()` pings 8.8.8.8 (Google) and 1.1.1.1 (Cloudflare). It passes
  as soon as one replies.

**Why**
- We ping IP addresses, not names, so a DNS fault cannot affect this check.
- If the router replies but both of these fail, the fault is probably in the
  router's internet connection, the ISP, or a firewall.
- We reused `ping()` from step 3, so no new ping code was needed.

**Problems faced and how we fixed them**
- One public server being down could look like an internet fault. We try two
  servers run by different companies.
- Known limit: some office firewalls block ping. This check would then fail even
  though websites work.
- Still to do: test steps 1 to 4 on a real Windows PC. So far only sample data
  has been used.

## Step 5: DNS check

**What we built**
- `check_dns()` asks Windows to turn a website name into an IP address. It tries
  www.google.com, then www.microsoft.com, and passes if either works.

**Why**
- Step 4 proved the internet works by IP address. If names then fail, the fault
  points to DNS.
- `socket.gethostbyname()` is built into Python and uses the normal Windows name
  lookup, so we did not need PowerShell or an extra library.

**Problems faced and how we fixed them**
- One website could be blocked by a filter. We try two different names.
- Known limit: Windows remembers recent DNS answers (the DNS cache), so this
  check can pass for a while after DNS breaks. Run `ipconfig /flushdns` before
  testing.
- Known limit: we check that a name gets an answer, not that the answer is right.
- Still to do: test steps 1 to 5 on a real Windows PC. The DNS lookup itself was
  tested on Linux. The rest has only been tested with sample data.

## Step 6: Support ticket

**What we built**
- `collect_info()` reads the adapters, IP, gateway and DNS servers at the start.
- `run_checks()` now loops through a list of checks and returns the results.
- `build_ticket()` writes the ticket text and `save_ticket()` saves it in the
  `tickets` folder.
- `ADVICE` holds the likely cause and next step for each failed check.

**Why**
- A ticket lets the next engineer continue without repeating the same questions.
- We save a ticket even if all checks pass, because that rules out these layers.
- The first failed check decides the advice, because later layers depend on it.

**Problems faced and how we fixed them**
- The ticket needs the IP, gateway and DNS servers even when an early check
  fails. We now read them all before the checks start.
- Windows does not allow ":" in file names. We use "-" in the time instead.
- Tickets contain computer names and IP addresses. Do not upload real tickets to
  a public place such as GitHub.
- Still to do: test the whole tool on a real Windows PC. The PowerShell commands
  and Windows ping have never been run. So far only sample data has been used.

## Final step: Tests and documents

**What we built**
- `test_diagnose.py` simulates a healthy PC and each fault.
- `README.md` and `TESTING.md`.

**Why**
- Automated tests show quickly if a later change breaks something. They use
  fake Windows data, so they work on any computer.
- They cannot prove the real Windows commands work. `TESTING.md` covers that.

**Problems faced and how we fixed them**
- We could not break a real network for every test. We used `patch` from
  Python's `unittest.mock` to replace ping and DNS with fake versions.
