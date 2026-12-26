# Running a Linux phone as a small always-on host

These are observations from one Xiaomi Mi A2 with a custom 7.2.15 kernel,
ARM64 musl and systemd. The earlier 6.19 patches in this repository target a
different kernel. The measurements below use local workloads. They do not
measure model response time, predict storage failure or qualify a kernel
for another device.

## Count writes before tuning

```sh
python3 -B tools/emmc_health.py
python3 -B tools/emmc_health.py --seconds 60
python3 -B tools/journal_writes.py --seconds 75
```

The first tool selects a single MMC device automatically. For multiple
devices, identify the backing disk first and supply its whole name with
`--disk`. The optional `--ext4` argument is a separate directory name from
`/sys/fs/ext4`. A mapped root can have a different name from the eMMC.
Missing readings are null. The cached wear bands and reserve estimate
measure different aspects of wear. Keep a verified backup even if the
reserve indicator is normal. See [JEDEC JESD84-B51, tables 103–105](https://e2e.ti.com/cfs-file/__key/communityserver-discussions-components-files/791/JESD84_2D00_B51-_2800_1_2900_.pdf#page=202).

The journal tool reads systemd and procfs metadata. Access to another
process's accounting and mappings may be restricted. Run only reviewed
code with the appropriate privileges. It does not read message text.
Compare several similar windows and record the workload. Linux accounts
[process writes](https://docs.kernel.org/filesystems/proc.html) when pages
become dirty. Device statistics count host requests in
[512-byte sectors](https://docs.kernel.org/admin-guide/iostats.html).
Never add the process and device figures or double-count a loop device and
its underlying disk.

| 75-second sample | Journal events | journald write_bytes delta |
| --- | ---: | ---: |
| THP always | 81 | 92.00 MiB |
| THP madvise, after journal rotation | 101 | 1.79 MiB |
| Same policy, second window | 94 | 2.97 MiB |

After changing transparent huge pages to madvise and rotating the active
journals, large mappings disappeared from the active files. Older archives
still had large mappings. The daemon remained running. Background work
varied, so the table cannot isolate the effect of either intervention or
predict daily savings. A global THP change affects other applications.
Review [kernel guidance](https://docs.kernel.org/admin-guide/mm/transhuge.html)
and the [systemd report](https://github.com/systemd/systemd/issues/45288)
before considering it. The tools make no settings changes.

## Keep disposable test files in RAM

```sh
python3 -B tools/ram_test.py -- python3 -B -m unittest discover
```

Run this from the project containing your own trusted offline tests.
The child inherits your permissions, working directory and environment.
The wrapper redirects common temporary directories and disables Python
bytecode writes. Explicit output paths, databases and their recovery
journals can still use persistent storage. Use only short foreground tests
that finish before cleanup. The wrapper requires a writable tmpfs mount,
512 MiB free there and 1 GiB of available memory. These checks impose no
quota. Check swap placement because tmpfs pages can be swapped out.

A phone-specific precursor ran the same 41 offline tests in alternating
order after a warm-up. All passed. The eMMC counter included background
activity and one extra second after the child exited.

| Scratch location | Wall time (s) | Host writes (bytes) |
| --- | ---: | ---: |
| Disk | 9.817 | 30019584 |
| RAM | 7.926 | 425984 |
| RAM | 7.889 | 159744 |
| Disk | 11.415 | 31588352 |

Mean elapsed time fell from 10.62 to 7.91 seconds. Mean device writes fell
from 29.38 to 0.28 MiB. Treat this as a small workload-specific comparison.

## Reconnect to an interactive client

Use a non-root Linux account with a running systemd user manager, private
runtime directory and tmux. Run from the home directory, outside an existing
multiplexer. Use absolute paths to the scripts if the repository is elsewhere.

```sh
python3 -IB /path/to/tools/warm_chat.py hermes
python3 -IB /path/to/tools/warm_chat.py pi
python3 -IB /path/to/tools/warm_chat.py hermes status
```

Choose one client at a time. Ctrl+G detaches. Ctrl+B then g passes Ctrl+G
through. Rerun the same command to rejoin the same conversation. Use
`/exit` in Hermes or `/quit` in Pi to release memory. Each session has
a separate socket. There is no idle expiry. The wrapper refuses to take
over an attached client. Anyone with access to the same account can access
its sessions. Do not share the account. User manager lifetime determines
whether sessions survive the final SSH logout. Reboot ends them.

The generic wrapper expects `hermes` or `pi` in ~/.local/bin, ~/.npm-global/bin
or the standard system paths. It starts the CLI with a limited environment.
Use the standard CLI for custom profiles, project-specific contexts or
environment-only authentication. The phone version used custom local
launchers. After SSH was connected, the measured time to echo a fresh
input marker fell from 16.49 to 0.92 seconds for Hermes and 15.95 to 0.82
seconds for Pi on reattachment. The Python and Node processes still consume
memory while detached.

## Test GPU correctness before benchmarking

The two synthetic OpenGL ES 3.1 probes need EGL and GLES headers and libraries.
Build into a private directory on an executable filesystem. Run one program
at a time. The hardware mode checks the renderer before dispatch.

```sh
for backend in ssbo texture; do
    cc -O2 -Wall "tools/matvec_$backend.c" -lEGL -lGLESv2 -lm -o "matvec_$backend" || exit 1
done
EGL_PLATFORM=surfaceless LIBGL_ALWAYS_SOFTWARE=1 ./matvec_texture --software-test
EGL_PLATFORM=surfaceless ./matvec_texture --adreno-test
EGL_PLATFORM=surfaceless ./matvec_ssbo --adreno-test
```

Both programs check all 64 output rows against the CPU. The input uses
small binary fractions so exact equality is meaningful. On one FD512 with
Mesa 26.1.6, the SSBO version failed all 64 rows and left 47 sentinels.
Adding glFinish did not fix it. The R32F texture path matched all 64.
The public texture sample drops unused buffer setup from the original.
Both public sources passed on llvmpipe. The hardware cause remains open.
No local model acceleration is claimed.

## Test the Python tools

```sh
python3 -B -m unittest discover -s tools -p 'test_*.py'
```
