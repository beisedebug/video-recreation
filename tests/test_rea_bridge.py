"""Semantic regressions for optional analysis import; no network or generated media."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import rea_bridge as bridge


def source():
    return {'schema':'rea_video.breakdown.v1', 'source':{'duration':4},
            'shots':[{'id':'shot_001', 'start':0, 'end':4, 'start_frame':0, 'end_frame':120,
                      'base':{'label':'ai_video','confidence':.64}, 'review':None,
                      'deterministic':{'probs':{'ai_video':.64,'live_action':.36}},
                      'layers':[{'type':'text','text':'OCR candidate'}]}],
            'audio':{'voice':{'present':False}}, 'stems':{'ok':True}}


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.b=source()
        self.r=bridge.review_template(self.b,'snapshot')

    def checked(self):
        self.r['by']='fixture reviewer'
        self.r['shots'][0].update(visual_status='checked',evidence=['frames 0,30,119'])
        return self.r['shots'][0]

    def normalize(self):
        return bridge.normalize(self.b,'snapshot','fixture.json',self.r)

    def test_full_duration_does_not_confirm_origin(self):
        d=self.normalize();s=d['shots'][0]
        self.assertEqual(s['machine']['duration_share'],1)
        self.assertEqual(s['conclusion']['status'],'needs_review')
        self.assertIsNone(s['conclusion']['label'])
        self.assertEqual(d['validation']['generated_video'],'not_checked')

    def test_review_conflict_preserves_both_opinions(self):
        self.b['shots'][0]['review']={'raw_probs':{'live_action':.6,'ai_video':.4},'evidence':['sampled frames']}
        d=bridge.normalize(self.b,'snapshot','fixture.json')
        s=d['shots'][0]
        self.assertEqual(s['conclusion']['status'],'disputed')
        self.assertIsNone(s['conclusion']['label'])
        self.assertTrue(s['upstream_review']['stored'])
        self.assertFalse(s['upstream_review']['decision_changed_from_deterministic'])
        self.assertEqual(s['upstream_review']['fusion_used'],'not_exposed_by_upstream')

    def test_stems_and_negative_detection_do_not_replace_listening(self):
        d=self.normalize()
        self.assertEqual(d['audio']['listening'],'not_checked')
        self.assertEqual(d['audio']['source_status'],'unresolved')
        self.assertEqual(d['validation']['audio_listening'],'not_checked')

    def test_mismatched_snapshot_cannot_apply_review(self):
        self.r['input_sha256']='different'
        with self.assertRaises(ValueError):self.normalize()

    def test_overlay_review_does_not_mutate_source(self):
        original=copy.deepcopy(self.b)
        self.checked()['layers_review']={'status':'checked','rejected_indices':[0],'reason':'scene text, not an overlay'}
        d=self.normalize()
        self.assertEqual(d['shots'][0]['layers'][0]['review_status'],'rejected')
        self.assertEqual(self.b,original)
        self.assertIn('已排除误报 1 项',bridge.report(d))

    def test_unreviewed_overlay_removal_is_rejected(self):
        self.r['shots'][0]['layers_review']={'status':'checked','rejected_indices':[0],'reason':'guess'}
        with self.assertRaises(ValueError):self.normalize()

    def test_user_confirmation_requires_user_statement(self):
        self.checked()['conclusion']={'status':'user_confirmed','label':'live_action','reason':'guess'}
        with self.assertRaises(ValueError):self.normalize()
        self.r['shots'][0]['conclusion']['user_quote']='I recorded this myself.'
        self.assertEqual(self.normalize()['shots'][0]['conclusion']['status'],'user_confirmed')

    def test_reviewed_estimate_requires_visual_evidence(self):
        self.r['shots'][0]['conclusion']={'status':'reviewed_estimate','label':'live_action','reason':'looks plausible'}
        with self.assertRaises(ValueError):self.normalize()

    def test_multiple_action_events_remain_in_one_shot(self):
        events=[{'id':str(i),'source_start_s':i,'source_end_s':i+1,'evidence':['sampled frame'],
                 'visibility':'partial','description':'phase'} for i in range(4)]
        self.checked()['action_events']=events
        d=self.normalize()
        self.assertEqual(len(d['shots']),1)
        self.assertEqual(len(d['shots'][0]['action_events']),4)
        events[-1]['source_end_s']=4.5
        with self.assertRaises(ValueError):self.normalize()

    def test_overlapping_source_shots_are_rejected(self):
        second=copy.deepcopy(self.b['shots'][0]);second.update(id='shot_002',start=3)
        self.b['shots'].append(second)
        with self.assertRaises(ValueError):self.normalize()

    def test_frame_bounds_and_unknown_labels_are_rejected(self):
        s=self.checked();s['action_events']=[{'id':'a','source_start_s':0,'source_end_s':1,
            'source_start_frame':0,'source_end_frame':121,'evidence':['frame 0'],'visibility':'visible'}]
        with self.assertRaises(ValueError):self.normalize()
        s['action_events']=[];self.b['shots'][0]['base']['label']='made_up'
        with self.assertRaises(ValueError):self.normalize()

    def test_output_is_new_and_reports_share_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);src=root/'source.json';bridge.write(src,self.b)
            review=bridge.review_template(self.b,bridge.digest(src))
            review['by']='fixture reviewer'
            review['shots'][0].update(visual_status='checked',evidence=['frame 0'],
                                      observations=['<script>alert(1)</script>'])
            review['shots'][0]['conclusion']={'status':'unresolved','reason':'source unknown'}
            rp=root/'review.json';bridge.write(rp,review)
            out=root/'output';bridge.import_result(src,out,rp)
            self.assertEqual(bridge.read(out/'analysis.json')['shots'][0]['conclusion']['status'],'unresolved')
            self.assertIn('来源未定',(out/'report.md').read_text())
            self.assertIn('本次独立复核记录：已应用',(out/'report.md').read_text())
            html=(out/'report.html').read_text()
            self.assertIn('来源未定',html)
            self.assertNotIn('<script>',html)
            self.assertIn('&lt;script&gt;',html)
            self.assertEqual(src.read_bytes(),(out/'source_breakdown.json').read_bytes())
            with self.assertRaises(FileExistsError):bridge.import_result(src,out,rp)


if __name__=='__main__':unittest.main()
