# Native foreground test — v0.1.1 development

This standalone test NRO shares its own simple 8×8 text canvas only. It is not a system remote-control app, screen capturer, controller injector, or kernel tool. The Python controller can display the same canvas and send a restricted set of buttons. No NAND, firmware, system settings, loader, or filesystem modifications are made by the NRO. No Internet-facing listener, UPnP, proxy, relay or Nintendo service access is used.

## Run the test

1. Copy `NX2-Control.nro` to `sdmc:/switch/NX2-Control.nro` and launch it through a known working homebrew launcher. Do not replace root `hbmenu.nro`.
2. Put the console and PC on the same private LAN. Press **A** locally on the console to approve a session. The console displays its private IP, a fresh SHA-256 certificate fingerprint (two 32-character lines), and a one-time 16-character pairing code. Verify the fingerprint from the device screen, not from an untrusted message. Do not post the code publicly.
3. On PC with Python 3.10+ and TLS support, run `python nx2_device.py <IP>`. Enter the complete fingerprint and pairing code. The certificate is pinned before any application data or authentication token is sent. The connection is TLS 1.2 with ECDHE/ECDSA and AES-GCM.
4. The PC displays the board. Type `UP`, `DOWN`, `LEFT`, `RIGHT`, `A` or `B` to control it, `VIEW` to see current state, `QUIT` to end the connection. The app closes its session when disconnected. Press **B** physically on the console to revoke or **+** to exit. You can reopen a session only with another local **A** press.

The device binds exclusively to a private IPv4 address, accepts one peer on the same LAN subnet, closes on a failed pairing, and uses a fresh in-memory key and code per local session. Sessions expire after 90 seconds before pairing, 30 seconds idle after pairing, or 5 minutes total. No keys are saved. The device stops polling when focus is lost; HOME suspension also prevents the foreground NRO from processing inputs. The server rejects unknown or replayed commands and limits input frequency. This is intentionally a small development experiment, not a production remote-access service.

## Build

Use the official [ounce-devkit](https://github.com/ouncebrew/ounce-devkit) with `libounce` and devkitA64, plus devkitPro `switch-mbedtls` (2.28.10 used for this test). In `native/` run `make DEVKITPRO=/opt/devkitpro`. It emits `build/NX2-Control.nro`. The source uses a standard devkitpro default icon; SDK and Mbed TLS libraries retain their upstream licenses ([Mbed TLS](https://github.com/Mbed-TLS/mbedtls/tree/mbedtls-2.28.10)).

Tests: `cc -std=gnu11 -Wall -Wextra -Werror -I src src/canvas.c tests/test_canvas.c -o build/test_canvas && build/test_canvas`. To test the same server on Linux, build Mbed TLS 2.28.10, compile `src/server.c`, `src/canvas.c`, and `tests/host_server.c` with `-DNX2_HOST_TEST -I src` and Mbed TLS headers/libraries, to `build/host_server`; run `python tests/test_device.py`. `NX2_HOST_TEST` only enables the test loopback address in the Linux harness; never use it for the NRO. Host tests exercised real TLS on loopback, positive input/view, bad code and bad fingerprint. Actual Switch 2 display, networking, controls, and exit remain unverified until tested on physical hardware.
