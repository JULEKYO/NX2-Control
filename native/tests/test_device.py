import pathlib, subprocess, sys, time, unittest, ssl
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
from nx2_device import Device
ROOT=pathlib.Path(__file__).resolve().parents[1]
class TLS(unittest.TestCase):
 def setUp(self):
    self.p=subprocess.Popen([str(ROOT/'build/host_server')],stdout=subprocess.PIPE,text=True)
    self.pin=self.p.stdout.readline().strip();self.token=self.p.stdout.readline().strip();self.assertEqual(len(self.pin),64);self.assertEqual(len(self.token),32)
 def tearDown(self):
    if self.p.poll() is None:self.p.terminate()
    self.p.wait(timeout=5);self.p.stdout.close();time.sleep(.1)
 def test_valid(self):
    with Device('127.0.0.1',self.pin,self.token,_test=True) as d:
      self.assertEqual(d.state,(3,3,0,0));self.assertEqual(d.press('RIGHT'),(4,3,0,0));self.assertEqual(d.press('A'),(4,3,1,0));self.assertEqual(d.press('B'),(4,3,1,1));self.assertEqual(d.view(),(4,3,1,1));self.assertRaises(ValueError,d.press,'EXEC')
    self.assertEqual(self.p.wait(timeout=5),0)
 def test_wrong_code(self):
    wrong=('0' if self.token[0]!='0' else '1')+self.token[1:]
    with self.assertRaises((ConnectionError,OSError)):Device('127.0.0.1',self.pin,wrong,_test=True)
    self.assertEqual(self.p.wait(timeout=5),0)
 def test_wrong_fingerprint(self):
    wrong=('0' if self.pin[0]!='0' else '1')+self.pin[1:]
    with self.assertRaises(ssl.SSLError):Device('127.0.0.1',wrong,self.token,_test=True)
    self.assertEqual(self.p.wait(timeout=5),0)
if __name__=='__main__':unittest.main(verbosity=2)
