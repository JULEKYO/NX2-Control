import json,pathlib,subprocess,sys,tempfile,time,unittest,ssl
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
from nx2_pair import generate
from nx2_device import Device
ROOT=pathlib.Path(__file__).resolve().parents[1]
class USBPair(unittest.TestCase):
 def test_reuse_identity_two_local_approvals(self):
  with tempfile.TemporaryDirectory() as tmp:
   device,pc=generate(tmp);profile=json.loads(pc.read_text());self.assertEqual(len(profile['token']),32)
   for _ in range(2):
    p=subprocess.Popen([str(ROOT/'build/host_server'),str(device)],stdout=subprocess.PIPE,text=True)
    try:
     self.assertEqual(p.stdout.readline().strip(),profile['pin']);self.assertEqual(p.stdout.readline().strip(),profile['token'])
     with Device('127.0.0.1',profile['pin'],profile['token'],_test=True) as d:
      self.assertEqual(d.state,(3,3,0,0));self.assertEqual(d.press('RIGHT'),(4,3,0,0));self.assertEqual(d.press('A'),(4,3,1,0));self.assertEqual(d.view(),(4,3,1,0))
     self.assertEqual(p.wait(timeout=5),0)
    finally:
     if p.poll() is None:p.terminate()
     p.wait(timeout=5);p.stdout.close();time.sleep(.12)
   self.assertRaises(FileExistsError,generate,tmp)
 def test_malformed_bundle(self):
  with tempfile.TemporaryDirectory() as tmp:
   f=pathlib.Path(tmp)/'bad';f.write_bytes(b'NX2PAIR1'+b'0'*32+b'\xff\xff\x00\x01')
   p=subprocess.run([str(ROOT/'build/host_server'),str(f)],capture_output=True,timeout=5);self.assertEqual(p.returncode,2)
if __name__=='__main__':unittest.main(verbosity=2)
