import lab,json,subprocess,sys,unittest
from unittest.mock import patch
from pathlib import Path
class Checks(unittest.TestCase):
    def test_routes(self):
        for model in ('wan5','wan14','animate','anisora','seedance'):
            for shot in lab.shots:
                p=subprocess.run([sys.executable,str(lab.ROOT/'lab.py'),'--model',model,'--shot',shot,'--image','sample.png','--motion','motion.mp4'],capture_output=True,text=True,check=True)
                if model=='animate':
                    prep,gen=json.loads(p.stdout)
                    self.assertEqual(prep[prep.index('--save_path')+1],gen[gen.index('--src_root_path')+1])
                elif model.startswith('wan'):
                    cmd=json.loads(p.stdout)[0]
                    self.assertEqual(cmd[cmd.index('--prompt')+1],lab.prompt(shot))
                    self.assertIn('1280*704' if model=='wan5' else '1280*720',cmd)
                else:self.assertIn(lab.prompt(shot),p.stdout)
    def test_no_service(self):
        for model in ('anisora','seedance'):
            with patch.object(sys,'argv',['lab.py','--run','--model',model]),patch('subprocess.run') as runner,self.assertRaises(SystemExit):
                lab.main()
            runner.assert_not_called()
    def test_inputs(self):
        self.assertTrue((lab.ROOT/'bridge.png').read_bytes().startswith(b'\x89PNG'))
        source=(lab.ROOT/'Review.html').read_text()
        for k in lab.shots:self.assertIn(lab.prompt(k),source)
if __name__=='__main__':unittest.main()
