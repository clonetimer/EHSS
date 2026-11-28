"""Local handoff fixtures only; no raw simulation or field evidence."""
import sys,unittest,tempfile,json
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'DOR/src/dor'),str(ROOT/'autogen/source_product/scripts')]
from multi_action_policy import cost_matrix,decide,GainEstimator,allocate
from ehss_sensor_design import features,SENSORS,GROUPS,load
class HandoffTests(unittest.TestCase):
    def setUp(self):
        self.t=np.arange(121)*.01
        self.x={k:np.sin(self.t+i)+i for i,k in enumerate(SENSORS)}
        self.cmd=self.t*.1
    def test_same_dimension(self):
        for g in GROUPS:self.assertEqual(features(self.t,self.x,self.cmd,g,'raw').shape,features(self.t,self.x,self.cmd,g,'physics').shape)
    def test_no_extra_leakage(self):
        a=features(self.t,self.x,self.cmd,'initial','physics')
        self.x[SENSORS[-1]]*=100
        np.testing.assert_equal(a,features(self.t,self.x,self.cmd,'initial','physics'))
    def test_invalid_measurement(self):
        self.x[SENSORS[0]][80]=np.nan
        with self.assertRaises(ValueError):features(self.t,self.x,self.cmd,'initial','raw')
    def test_clock(self):
        with self.assertRaises(ValueError):features(self.t+1,self.x,self.cmd,'initial','raw')
    def test_protected_role(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            (p/'dataset_manifest.json').write_text(json.dumps(dict(schema_version='ehss-diagnosis-dataset/1.3',scenario_count=1,finite=True)))
            (p/'scenario_index.csv').write_text('split,experiment_id\ntest,motion\n')
            with self.assertRaisesRegex(ValueError,'protected'):load(p)
    def test_cost_sensitive(self):
        self.assertEqual(decide([[.7,.3]],cost_matrix(2))[0],1)
    def test_positive_stop(self):
        self.assertEqual(allocate([[.8,.2],[.4,.6]],['x','y'],{'a':[.2,-1],'b':[.1,-2]},{'a':.1,'b':.1},2,'positive'),{'x':'a'})
    def test_unequal_cost_refused(self):
        with self.assertRaises(ValueError):allocate([[.5,.5]],['a'],{'x':[1],'y':[2]},{'x':1,'y':2},1)
    def test_gain_estimator(self):
        p=np.array([[.99,.01],[.99,.01]]);q=np.array([[.01,.99],[.99,.01]])
        e=GainEstimator().fit(p,{'a':q},[1,0],cost_matrix(2))
        self.assertGreater(e.predict(p)['a'][0],0)
    def test_e7_fail_closed(self):
        r=json.loads((ROOT/'E7_READINESS.json').read_text())
        self.assertEqual(r['state'],'BLOCKED_EXTERNAL_EVIDENCE')
        self.assertFalse(r['trial_executed']);self.assertFalse(r['live_execution_allowed'])
        self.assertFalse(r['site_authorization_verified'])
if __name__=='__main__':unittest.main()
