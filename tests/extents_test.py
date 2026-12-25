#!/usr/bin/python3
"""Fail closed on untrusted extent messages. This service accepts no client writes."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"studio"))
from extents import parse_snapshot

def example():
    return dict(zoom=1,cards=[['todo',320,277],['calendar',312,402]],outputs=[
        [1,'DP-1',False,1080,1920,0,0,1080,1912],
        [0,'eDP-1',True,1280,800,0,24,1280,744]])

class Reader(unittest.TestCase):
    def test_connector_wins_over_index(self):
        state = parse_snapshot(json.dumps(example()))
        m = state.match(dict(index=0,connector='dp-1',width=1080,height=1920))
        self.assertEqual(m.index,1)
        self.assertEqual(m.area,(0,0,1080,1912))
        self.assertFalse(m.primary)
        self.assertIsNone(state.match(dict(index=0,connector='Other',width=1280,height=800)))

    def test_ignore_stale_size_on_rotation(self):
        state = parse_snapshot(json.dumps(example()))
        self.assertIsNone(state.match(dict(index=1,connector='DP-1',width=1920,height=1080)))

    def test_bad_envelope(self):
        for message in ['true','', '{}','[2]', '{', '['*17920,'['*4000+']'*4000,
                        json.dumps(dict(**example(),values={'paths':[]}))]:
            self.assertIsNone(parse_snapshot(message))

    def test_malformed_snapshot(self):
        for field,values in [
            ('zoom',[True,0,-1,100,'1',float('inf'),float('nan')]),
            ('outputs',[{},[],['bad'],[[1,None,True,256,512,0,0,256,512]]]),
            ('cards',[[['calendar',False,12]],[['todo',5,12],['todo',5,12]],[['external',1,2]],
                      [['music',123,2.5]], [['storage',0,5]], [['todo',512,2**53]], 'bad'])
        ]:
            for v in values:
                obj=example()
                obj[field]=v
                self.assertIsNone(parse_snapshot(json.dumps(obj)),str(v))

    def test_monitor_identity_and_bounds(self):
        for i, values in enumerate([[0,-1],['x'*260,None],[True,1],[0,20],[0,-1],[-1,4],[-1,9],
                                    [1081,0,False],[1980,0,'x']]):
            for value in values:
                obj=example()
                obj["outputs"][0][i]=value
                self.assertIsNone(parse_snapshot(json.dumps(obj)),(i,value))

    def test_no_cards_is_valid(self):
        obj=example()
        obj["cards"]=[]
        self.assertEqual(parse_snapshot(json.dumps(obj)).cards,{})

if __name__=="__main__":
    unittest.main()
