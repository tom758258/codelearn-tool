# Toolchain setup

Use **Settings → Compiler and debugger → Find installed tools** first. Working
GCC/GDB tools can come from MSYS2 or another installation. A tool is selected and
saved only when you click **Use GCC** or **Use GDB**. Startup validates saved tools
again; setup checks never choose a replacement automatically.

A failed MSYS2 check leaves the active tool choices and candidate list unchanged.
A completed check still invalidates tools that fail validation, following the
existing rules. Different paths resolving to the same executable keep the active
choice. Neither outcome overwrites saved tool paths; only **Use GCC** or **Use GDB** saves a choice.

On Windows, **Toolchain setup (Windows) → Check MSYS2** checks `C:\msys64` by default. Use
**Browse** or enter another absolute MSYS2 root directory. It does not scan drives.
The check requires the UCRT64 directory, pacman executable, MSYS runtime, pacman
configuration, and local package database within that root. Network/device roots,
components resolving outside the root, incomplete layouts, and an existing
package database lock are rejected. Layout and version checks are consistency
checks, not cryptographic proof that an executable is official; choose a trusted
installation.

The result distinguishes packages installed in this MSYS2 from working tools
already known to CodeLearn. A tool is checked by default only if neither is known.
Choose GCC and GDB individually, then **Refresh package preview**. The advisory
table shows repository names, versions, new dependencies, and any packages already
installed. Existing packages are always marked as prohibited changes, including
same-version reinstalls. Changing the path or selection invalidates the old
preview. Errors include details and a retry action.

**There is no Install action.** Even an all-new preview is insufficient to
authorize a transaction. The app does not refresh package databases, download,
install, update, replace, remove, repair, elevate privileges, or change the system
PATH. Only the child process receives a local MSYS2 PATH and UCRT64 environment.
Read-only queries have a 30-second limit and use the existing process supervisor;
this does not establish that terminating a package installation would be safe.

For a missing or outdated MSYS2, copy the official addresses shown in Settings
into your browser: [installation](https://www.msys2.org/) and
[updating](https://www.msys2.org/docs/updating/). Install or update manually using
those instructions, then return and check again. The app reuses its existing
discovery and validation to show candidates from the selected UCRT64 directory.
GCC must compile/link a probe; GDB must pass its version/startup check. Package
presence alone is not proof of usability. Choose **Use GCC / Use GDB** explicitly
to save a working candidate. Linux keeps its existing manual tool selection;
MSYS2 setup is Windows-only.

Settings also shows manual package commands. After completing the official update
instructions, run the command for each needed tool in an **MSYS2 UCRT64** terminal:

```sh
pacman -S --needed mingw-w64-ucrt-x86_64-gcc
pacman -S --needed mingw-w64-ucrt-x86_64-gdb
```

Review pacman's proposed changes before confirming: manual operations can change
existing packages. These commands are guidance only; the app never executes them.

## Installation safety boundary

The CLI preview cannot establish the required add-only transaction contract:

- pacman's [`--print` implementation](https://github.com/msys2/msys2-pacman/blob/e3dc296ba35d5039775c6e53decc7296b3bce396/src/pacman/pacman.c)
  enables `NOCONFLICTS` and `NOLOCK`: its checks differ from installation and it
  cannot hold the reviewed state until a separate install command.
- The [`sync` implementation](https://github.com/msys2/msys2-pacman/blob/e3dc296ba35d5039775c6e53decc7296b3bce396/src/pacman/sync.c)
  prints the transaction's **add** list and releases the transaction without
  committing it. This is not a complete machine-readable removal/replacement plan.
- [`--needed`](https://github.com/msys2/msys2-pacman/blob/e3dc296ba35d5039775c6e53decc7296b3bce396/doc/pacman.8.asciidoc)
  skips up-to-date targets; it does not forbid upgrading installed packages.
- MSYS2 [supports full system upgrades](https://www.msys2.org/docs/updating/).
  Cached repository metadata cannot establish current version consistency.
  Installation scripts/hooks and concurrent changes also require guarantees a
  separate preview does not provide.

Therefore this implementation stops at read-only assessment and manual guidance.
It does not add installation lifecycle or cancellation/close controls for an
unavailable operation. Enabling installation requires a separately verified
transaction mechanism that reliably enforces the existing no-update,
no-replacement, no-removal and prior-dependency-confirmation requirements; parsing
a successful preview or automatically answering pacman prompts is insufficient.

Other mechanisms were considered as well. `IgnorePkg`, pinned versions, a local
archive (`-U`), or download-only mode do not bind a user's reviewed dependency
list to an unchanged, add-only transaction. Feeding confirmation into a running
pacman would hold the transaction lock, but exposes a human-oriented prompt/table
protocol rather than a complete typed transaction contract; MSYS2 also
[patches question defaults to yes](https://github.com/msys2/MSYS2-packages/blob/1937b3b0268881eea0e687e824c52c97432aa667/pacman/0016-Change-default-answer-of-all-queries-to-yes.patch).
Neither automatic yes/no answers nor a prompt timeout is an installation policy.

libalpm does provide a possible foundation, rather than proving safe installation
impossible: [`alpm_trans_init/prepare/commit`, `alpm_trans_get_add/remove`](https://github.com/msys2/msys2-pacman/blob/e3dc296ba35d5039775c6e53decc7296b3bce396/lib/libalpm/alpm.h)
can keep one transaction locked while its complete package sets are checked and
approved. The same API exposes `NOHOOKS`/`NOSCRIPTLET`, but suppressing arbitrary
installation actions is not proof of a correct, supported tool installation.
Using it here would still require supported Windows/MSYS runtime integration,
configuration/signature handling, question callbacks, inspection of all package
archives and hooks, and a lifecycle that never force-kills a committing
transaction. None of those guarantees is established by the current CLI queries.

An all-new, fully verified set with no required scripts/hooks could in principle
be admitted within such a locked transaction. Package names and preview output
alone cannot identify that case reliably. The current app therefore admits no
installation case and makes no claim that half-automatic installation is complete.
