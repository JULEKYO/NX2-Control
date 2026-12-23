# NX2 Control — local host proof of concept

**v0.1.0 development demo — PC only, not a Switch 2 NRO.**

An interactive test of the control session for a foreground homebrew
application. The demo drives an eight-by-eight toy canvas, not the PC or
console. It uses no Nintendo services, controller injection, privileged
commands, remote shell, framebuffer capture, device files or firmware access.

## Try it locally

Python 3.10+ and OpenSSL on your PATH (or PowerShell 7 on Windows) are required. No third-party Python modules or system certificate store changes.

1. Extract the ZIP and open a terminal in the folder.
2. Run `python nx2_control.py demo`.
3. At the local prompt, type `approve`. The app shows a fresh, random token and
   the path to its temporary TLS certificate.
4. Open another terminal on the **same PC**, run:
   `python nx2_control.py controller --ca "<certificate path shown by demo>"`
5. Paste the token when prompted (it is not echoed or placed in command history).
6. To watch a live view of just the demo canvas, open a third terminal and run
   `python nx2_control.py watch --ca "<certificate path>"`, then paste the same
   token. Changes appear immediately on each poll (10 Hz); Ctrl+C closes the view.
7. Type UP, DOWN, LEFT, RIGHT, A or B. They only affect the test canvas.
   A increases the test score; B changes the token color.
8. At the demo's **local** prompt, type `revoke` to immediately revoke the token,
   or `quit` to shut down the server. Type `state` to show the current canvas.

The token expires after 30 seconds idle or five minutes total.
A new local approval invalidates any previous token.
The server binds exclusively to loopback (127.0.0.1), and the client verifies a
fresh TLS certificate. It limits accepted events to 25/s, validates the button
and sequence number, rejects replays, and never handles commands or files.

If a port is already in use, pass `--port 8444` to both commands.
The demo deliberately does not implement Internet listener, port forwarding,
firewall changes, remote system services, display capture, launch/exit of real
console apps, or global controls.

## Validation

`python -m unittest -v`

Tests cover local approval, expiry, revocation, rejection of old tokens and
replayed actions, authenticated live canvas view, malformed JSON, unrecognized commands, bounded requests, TLS
certificate mismatches, and actual encrypted loopback requests.

## Switch 2 status

The separate v0.1.2 native test compiles against the Switch 2 SDK and has host TLS tests; the physical foreground-canvas TLS session has been verified. It has a local approval UI, optional provisioned USB pairing, and disconnect control.
This demo is an isolated starting point for the consent and input protocol;
it does not modify or reproduce the system's controller stack.

## License

MIT. This repository contains no proprietary Nintendo assets.

## Console-wide viewing and controls (not part of this demo)

Normal dock HDMI output plus a separate capture device can show the supported
video output on a PC. A compatible standard controller, connected externally
as documented by Nintendo, is distinct from any software input injection.
This project neither captures unrelated applications nor injects controller
events outside its own canvas.

- [Nintendo: wired controllers](https://en-americas-support.nintendo.com/app/answers/detail/a_id/68551)

## Physical test status

v0.1.2: tested on a physical Switch 2 over a private LAN from Windows. USB-provisioned authentication, in-app remote button input and board-state readback passed. This is a foreground app test only, not control or video capture of unrelated applications.
