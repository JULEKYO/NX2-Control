#!/usr/bin/env python3
"""NX2 Control: PC controller/viewer for the foreground NRO test canvas only."""
import argparse
import getpass
import hashlib
import hmac
import ipaddress
import json
from pathlib import Path
import re
import socket
import ssl
import time

PORT = 8443
BUTTONS = {'UP','DOWN','LEFT','RIGHT','A','B'}

class Device:
    def __init__(self, address, fingerprint, token, *, _test=False):
        ip=ipaddress.IPv4Address(address)
        private = any(ip in ipaddress.IPv4Network(n) for n in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16'))
        if not (private or (_test and ip.is_loopback)):
            raise ValueError('Private LAN IPv4 required')
        pin=''.join(fingerprint.lower().split())
        if not re.fullmatch('[0-9a-f]{64}',pin) or not re.fullmatch('[0-9a-f]{16}|[0-9a-f]{32}',token):
            raise ValueError('Use the exact displayed certificate fingerprint and pairing code')
        # Pin-based TLS: the freshly displayed fingerprint is the trust anchor.
        # Never transmit the session secret until the certificate equals that pin.
        context=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.minimum_version=context.maximum_version=ssl.TLSVersion.TLSv1_2
        context.check_hostname=False
        context.verify_mode=ssl.CERT_NONE
        context.set_ciphers('ECDHE-ECDSA-AES128-GCM-SHA256')
        raw=socket.create_connection((str(ip),PORT), timeout=5)
        self.sock=None
        self.file=None
        try:
            self.sock=context.wrap_socket(raw,server_hostname=None)
            received=hashlib.sha256(self.sock.getpeercert(binary_form=True)).hexdigest()
            if not hmac.compare_digest(received,pin):
                raise ssl.SSLError('Certificate fingerprint does not match the Switch display')
            self.file=self.sock.makefile('rb')
            self.seq=0
            self.state=self._request('PAIR '+token)
        except BaseException:
            self.close()
            raw.close()
            raise
    def _request(self, command):
        self.sock.sendall(command.encode('ascii')+b'\n')
        line=self.file.readline(96)
        if line==b'RATE\n':
            return None
        if not line.endswith(b'\n') or len(line)>=96:
            raise ConnectionError('Session closed or malformed response')
        m=re.fullmatch(rb'OK ([0-7]) ([0-7]) ([0-9]{1,10}) ([0-3])\n',line)
        if not m:
            raise ConnectionError('Unexpected response')
        x,y,score,color=map(int,m.groups())
        if score>0xffffffff:
            raise ConnectionError('Invalid score')
        return x,y,score,color
    def view(self):
        self.state=self._request('VIEW')
        return self.state
    def press(self, button):
        button=button.upper()
        if button not in BUTTONS:
            raise ValueError('Only test canvas buttons are accepted')
        self.seq+=1
        while True:
            v=self._request('INPUT '+str(self.seq)+' '+button)
            if v is not None:
                self.state=v
                return v
            time.sleep(.05)
    def close(self):
        if self.file is not None:
            self.file.close()
        if self.sock is not None:
            self.sock.close()
    def __enter__(self):return self
    def __exit__(self,*args):self.close()

def display(state):
    x,y,score,color=state
    for row in range(8):
        print(' '.join('@' if col==x and row==y else '.' for col in range(8)))
    print(f'Score: {score}   Color: {color}\n')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('ip',help='Private IPv4 shown on the Switch')
    p.add_argument('--pin',help='Read the exact 64 hex characters on Switch')
    p.add_argument('--pair-file',type=Path,help='USB-paired PC profile (private)')
    args=p.parse_args()
    if args.pair_file:
        profile=json.loads(args.pair_file.read_text(encoding='utf-8'))
        if set(profile)!={'version','pin','token'} or profile['version']!=1: raise ValueError('Invalid pair profile')
        pin,token=profile['pin'],profile['token']
    else:
        pin=args.pin or input('Certificate SHA256: ')
        token=getpass.getpass('Switch pairing code: ').strip().lower()
    try:
        with Device(args.ip,pin,token) as d:
            print('Connected to foreground test canvas only.\n');display(d.state)
            while True:
                cmd=input('UP/DOWN/LEFT/RIGHT/A/B, VIEW, QUIT: ').strip().upper()
                if cmd in ('QUIT','EXIT'):break
                if cmd=='VIEW':display(d.view())
                elif cmd in BUTTONS:display(d.press(cmd))
                else:print('Unknown canvas button.')
    except (OSError,ValueError) as e:
        print('Session ended:',e);return 1
    except (EOFError,KeyboardInterrupt):return 0
    return 0

if __name__=='__main__':raise SystemExit(main())
