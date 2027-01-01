# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Plant faults in the trial's comparisons. Run unchanged on the trial runner."""
import importlib.util
import json
import struct
import os
from pathlib import Path
import tempfile
import unittest


def load(name):
    spec=importlib.util.spec_from_file_location(name,Path(__file__).with_name(name+'.py'))
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

run=load('run')
audit=load('audit')
witness=load('witness')

class Check(unittest.TestCase):
    def setUp(self):
        old=os.environ.pop('ENGINE_ORDER',None)
        if old is not None:self.addCleanup(os.environ.__setitem__,'ENGINE_ORDER',old)
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.here=Path(tmp.name)

    def targets(self):
        return [dict(mnemonic='Rattle'+kind.title(),arguments=['rattle',kind,'--output','bin/'+name,'--threads','4'])
                for kind,name in run.MEASURE.values()]

    def get(self,actions):
        file=self.here/'a'
        file.write_text(json.dumps(dict(actions=actions)))
        return run.commands(file,run.MEASURE)

    def test_actions(self):
        rows=self.targets()
        self.assertEqual(set(self.get(rows)),set(run.MEASURE))
        with self.assertRaises(ValueError): self.get(rows[:-1])
        with self.assertRaises(ValueError): self.get(rows+rows[:1])
        for flag in ['--trial','--no-module-files','@missing.params']:
            broken=self.targets()
            broken[2]['arguments'].append(flag)
            with self.assertRaises(ValueError): self.get(broken)
        first=json.loads(json.dumps(self.get(rows)))
        run.check(self.here/'commands',first)
        rows[1]['arguments'][-1]='2'
        with self.assertRaises(ValueError):run.check(self.here/'commands',json.loads(json.dumps(self.get(rows))))

    def test_evidence(self):
        p=self.here/'files'
        run.check(p,{'theorem':'abc'})
        run.check(p,{'theorem':'abc'})
        with self.assertRaises(ValueError):run.check(p,{'theorem':'abd'})
        p.write_text('4,5,1,7,11,12,3,2,1,0,0')
        self.assertEqual(run.metrics(p)['cpu'],6)
        p.write_text('4,5,1,7,11,12,3,2,1,0,3')
        with self.assertRaises(ValueError):run.metrics(p)

    def test_counts(self):
        n=lambda *values:b''.join(i.to_bytes(8,'little') for i in values)
        p=self.here/'frames'
        record=b'K'+n(1,0)+b'D'+n(2,1)+b'X'+n(2,33,3,2)+b'\1abc\2q'
        p.write_bytes(record)
        self.assertEqual(audit.tally(p)['status_2'],1)
        for broken in [record[:-1],record[:34],b'?',b'']:
            p.write_bytes(broken)
            with self.assertRaises(ValueError):audit.tally(p)

    def test_weight(self):
        report={k:{'fresh':{'cpu':{'fraction_saved':0.25}}} for k in run.MEASURE}
        for small in [0,78.4]:
            self.assertAlmostEqual(sum(run.project(report,'fresh',small).values()),1972.073/4)
        report['small']['fresh']['cpu']['fraction_saved']=-0.5
        self.assertAlmostEqual(sum(run.project(report,'fresh',78.4).values()),1972.073/4-78.4*0.75)

    def test_raw_files(self):
        f=self.here/'made'
        f.write_bytes(b'proof')
        for t in 'ABCDE':
            for i in (1,2):
                folder=self.here/(t+str(i))
                folder.mkdir()
                for n in ['core.theorem','reports.theorem','core.contracts','reports.verdict','begun','libraries']:
                    run.compare(self.here,folder,t,n,f)
        with self.assertRaises(ValueError):run.require_equal(self.here,'ABCDE')
        for arm in 'BCD':(self.here/f'control-{arm}.exact').write_text('true')
        run.require_equal(self.here,'ABCDE')
        f.write_bytes(b'proOf')
        with self.assertRaises(ValueError):run.compare(self.here,self.here/'B2','Bcopy','core.theorem',f)
        run.compare(self.here,self.here/'E2','X','core.theorem',f)
        with self.assertRaises(ValueError):run.require_equal(self.here,'ABCDE')
        f.write_bytes(b'--@ kernel antt-checked-5/0/src-666.bid-abcd\n'*2)
        self.assertEqual(run.identities(f),{'abcd':2})

    def test_control(self):
        def elf(n,mark):
            data=bytearray(180)
            data[:6]=b'\x7fELF\x02\x01'
            struct.pack_into('<Q',data,32,64)
            struct.pack_into('<HH',data,54,56,1)
            struct.pack_into('<IIQQQQQQ',data,64,4,0,120,0,0,16+n,16+n,4)
            struct.pack_into('<III4s',data,120,4,n,3,b'GNU\0')
            data[136:136+n]=bytes([mark])*n
            data[-1]=mark
            return data
        for n in (8,20):
            a,b,f=[self.here/(str(n)+k) for k in 'abf']
            a.write_bytes(elf(n,3))
            b.write_bytes(elf(n,7))
            witness.controlled(a,b,f,False)
            self.assertEqual(f.read_bytes()[:-1],a.read_bytes()[:-1])
            self.assertEqual(f.read_bytes()[-1],7)
            self.assertEqual(b.read_bytes(),elf(n,7))
            with self.assertRaises(ValueError):witness.controlled(a,a,self.here/'x')
            with self.assertRaises(ValueError):witness.note(a.read_bytes()[:127])
        with self.assertRaises(ValueError):witness.match({'proof':[1,'a']},{'proof':[1,'b']})
        with self.assertRaises(ValueError):witness.match({'proof':[1,'a']},{})

    def test_two_stamps(self):
        a,b,c=[self.here/k for k in ('a','b','c')]
        for folder in (a,b):folder.mkdir()
        old=b'a'*64
        new=b'b'*64
        (a/'source').write_bytes(old)
        (b/'source').write_bytes(new)
        got,offsets=witness.source_control(a,b,b'prefix'+old,b'prefix'+new+b'tail')
        self.assertEqual((got,offsets),(b'prefix'+old+b'tail',[6]))
        with self.assertRaises(ValueError):witness.source_control(a,b,old,b'nothing')
        with self.assertRaises(ValueError):witness.source_control(a,b,old,new*2)

    def test_pages(self):
        result=audit.layout(['1ff0 11 t foo','2010 2f t bar'],audit.records(['  foo:\n','    Function count: 12\n']))
        self.assertEqual(result['pages_top_100'],2)
        self.assertEqual(result['matched'],1)
        result=audit.layout(['1000 10 t foo','2000 10 t bar'],
                            audit.records(['  crate;foo:\n','    Block counts: [0, 9]\n','  bar:\n','    Block counts: [0]\n']))
        self.assertEqual(result['pages_top_100'],1)
        self.assertEqual(result['matched'],1)

    def test_stale_records(self):
        old=audit.records(['  a:\n','    Hash: 0x1\n','    Block counts: [4, 11]\n',
                           '  b:\n','    Hash: 0x2\n','    Block counts: [7, 0]\n'])
        current={('a','0x1'):14,('b','0x5'):10}
        self.assertEqual(audit.drift(current,old),dict(fresh_live=2,old_live=2,common=1,
                                                       current_mass=24,retained_mass=14))

if __name__=='__main__':unittest.main()
