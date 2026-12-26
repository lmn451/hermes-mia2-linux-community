# Mi A2 Linux community

Two kernel patches and host tools for investigating a Xiaomi Mi A2
(Jasmine) running postmarketOS as a small Linux host. The tools work independently
of the patches. This source preview includes no installer, device image or firmware.

## Storage, terminal sessions and GPU checks

[Field notes and commands](FIELD-NOTES.md) cover read-only eMMC and journal
measurements, tmpfs test directories, reusable tmux sessions and two
Adreno 512 correctness probes. The examples distinguish a fresh launch from
reconnecting to an existing chat. No changes to the kernel are required
for these tools.

## Investigate Wi-Fi drops

On a systemd host with Python 3 and access to the current boot journal, run

```sh
journalctl -b --no-pager -o json --grep='CTRL-EVENT-STARTED-CHANNEL-SWITCH|CTRL-EVENT-CONNECTED|firmware crashed!' | python3 tools/wifi_events.py
```

The analyzer looks for wpa_supplicant events on wlan0 and ath10k_snoc kernel
crashes on a single-radio phone. It pairs each crash with the latest switch
within one second, then measures time to the next reported association.
Missing data appears as null. A second crash before reconnection leaves the
first recovery unknown. The output omits raw logs, network identifiers and
absolute timestamps. Review output before sharing. Access restrictions or
missing journal entries can undercount events.

In a December 2026 sample on one patched Mi A2, all five recorded channel
switches preceded firmware crashes by 308–332 ms. Targets were 2412 and
2462 MHz. Association returned after 7–30 seconds. This correlation warrants
testing with a fixed access-point channel. It does not establish the firmware
root cause or the duration of end-to-end application outages.

## Check the host

Run `python3 tools/dashboard.py --once` on the phone for a 33-column display
of memory, power, storage, links and optional Hermes gateway status. It shows
local IP addresses, so redact those before posting screenshots. It uses UTC.
Missing interfaces, sensors or update reports may appear as unknown.
Use `--redraw` only on a dedicated, unused Linux tty2. Keep a separate login
and working SSH path. Press Ctrl-C to exit an interactive run.

## Review the patches

The reference tree is [sdm660-mainline/linux v6.19.10-sdm660](https://github.com/sdm660-mainline/linux/tree/a587e4f18b483d0a17579e6325c861b303988bda).
The pinned commit is `a587e4f18b483d0a17579e6325c861b303988bda`.

| Patch | Scope and evidence |
| --- | --- |
| 0001 | Backport of [Fabricio Akio’s ath10k submission](https://lists.openwall.net/linux-kernel/2026/10/11/1015). Removes a TxBF reset on disassociation in shared driver code. Channel-switch crashes still occur. |
| 0002 | Jasmine device tree change selecting the existing CPU collapse state on each core. Idle counters advanced on the test phone. Energy savings remain unquantified. |

From a clean checkout of that commit, use the absolute path of this repository.

```sh
preview=/absolute/path/to/hermes-mia2-linux-community
git apply --check "$preview"/0001-*.patch "$preview"/0002-*.patch
```

Both patches passed applicability checks against the original source files.
Use a case-sensitive Linux build filesystem and match the kernel, device tree
and modules to the same build. A successful patch check establishes neither
safe boot nor firmware compatibility. Preserve recovery access and test on
the exact target before considering a persistent installation.

## Running Hermes

See [host setup and recovery](HOST.md) for moving an existing installation.
Voice calls, camera capture, full panel shutdown and continuous wall-powered
network availability are outside this preview's verified features.

## Attribution

The ath10k source carries ISC terms. The Jasmine device tree carries
GPL-2.0-or-later OR BSD-3-Clause terms. See the original file headers and
license texts in [notices](notices/), including the [kernel copying notice](notices/COPYING).
These notices apply to their respective sources. No blanket license is assigned
to the independent tools. Run `sha256sum -c SHA256SUMS` from the repository root
to check the distributed files.
