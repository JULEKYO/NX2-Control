#!/usr/bin/env python3
"""Generate private per-install credentials for an app-only NX2 Control USB pair.
No network access, no certificate trust-store changes. Do not share generated files.
"""
import argparse, hashlib, json, os, pathlib, secrets, shutil, struct, subprocess, tempfile

def generate(destination):
    dest=pathlib.Path(destination); dest.mkdir(parents=True,exist_ok=True)
    device,pc=dest/'NX2-Control.pair',dest/'NX2-Control-PC.json'
    if device.exists() or pc.exists(): raise FileExistsError('Refusing to overwrite an existing pair; use a new directory')
    with tempfile.TemporaryDirectory() as temp:
        d=pathlib.Path(temp); cert=d/'cert.der';key=d/'key.der';pem=d/'private.pem'
        if (openssl:=shutil.which('openssl')):
            subprocess.run([openssl,'req','-new','-x509','-newkey','ec','-pkeyopt','ec_paramgen_curve:prime256v1','-nodes','-days','365','-subj','/CN=NX2-Control-Foreground','-keyout',str(pem),'-outform','DER','-out',str(cert)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            subprocess.run([openssl,'pkcs8','-topk8','-nocrypt','-in',str(pem),'-outform','DER','-out',str(key)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        elif os.name=='nt' and (pwsh:=shutil.which('pwsh')):
            # .NET in-memory ECDSA identity, no system certificate store installation.
            script=r'''
$ErrorActionPreference='Stop'
$ecdsa=[System.Security.Cryptography.ECDsa]::Create([System.Security.Cryptography.ECCurve]::CreateFromFriendlyName('nistP256'))
try {
 $req=[System.Security.Cryptography.X509Certificates.CertificateRequest]::new('CN=NX2-Control-Foreground',$ecdsa,[System.Security.Cryptography.HashAlgorithmName]::SHA256)
 $crt=$req.CreateSelfSigned([DateTimeOffset]::UtcNow.AddDays(-1),[DateTimeOffset]::UtcNow.AddDays(365))
 try {
  [IO.File]::WriteAllBytes($env:NX2_CERT_OUT,$crt.Export([System.Security.Cryptography.X509Certificates.X509ContentType]::Cert))
  [IO.File]::WriteAllBytes($env:NX2_KEY_OUT,$ecdsa.ExportPkcs8PrivateKey())
 } finally {$crt.Dispose()}
} finally {$ecdsa.Dispose()}
'''
            subprocess.run([pwsh,'-NoProfile','-NonInteractive','-Command',script],env=dict(os.environ,NX2_CERT_OUT=str(cert),NX2_KEY_OUT=str(key)),check=True,stdout=subprocess.DEVNULL,stderr=None)
        else: raise RuntimeError('OpenSSL or Windows PowerShell 7 required')
        c,k=cert.read_bytes(),key.read_bytes()
        if not (0<len(c)<=2048 and 0<len(k)<=2048):raise ValueError('Unexpected certificate/key size')
        token=secrets.token_hex(16)
        # Format: magic, 32 hex chars, BE uint16 cert length/key length, two DER blobs.
        blob=b'NX2PAIR1'+token.encode('ascii')+struct.pack('!HH',len(c),len(k))+c+k
        with device.open('xb') as f:f.write(blob)
        with pc.open('x',encoding='utf-8') as f:json.dump({'version':1,'pin':hashlib.sha256(c).hexdigest(),'token':token},f)
        if os.name!='nt':device.chmod(0o600);pc.chmod(0o600)
    print('Pair created (private). Copy only NX2-Control.pair to /switch/; keep PC profile local.')
    return device,pc

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('destination',type=pathlib.Path);generate(p.parse_args().destination)
