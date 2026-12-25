#!/usr/bin/python3
"""Synthetic fixtures only, no host processes, browser, GPU or GUI required."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import dew_meter as meter
from dew_stats import aggregate, read_events, summarize_data

MIB = 1 << 20
META = dict(hz=100, samples=5, monitor='1440x900@120', periodMs=250)
EVENTS = [dict(t=0, variant='aurora', run=1, phase='warmup'),
          dict(t=200_000, phase='idle'), dict(t=800_000, phase='end')]


def samples():
    rows = []
    for i in range(5):
        info = dict(roots=[[1,1]], count=1, ticks=100+2*i, rss=(30+i)*MIB)
        t = i*250_000
        rows.append(dict(t=t, gpuT=t, wall=t+70_000_000,
                         board=dict(gpuPct=36, usedBytes=128*MIB),
                         acquireUs=1200, shell=info, issues={}, firefox=dict(
                             info, roots=[[10,2]], count=4, ticks=200+40*i)))
    return rows


class Fixture(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.proc = Path(folder.name)

    def fake(self, pid, parent, name, children='', pss=10):
        directory = self.proc/str(pid)
        (directory/'task'/str(pid)).mkdir(parents=True)
        (directory/'task'/str(pid)/'children').write_text(children)
        (directory/'stat').write_text(
            f'{pid} ({name}) S {parent} 0 0 0 0 0 0 0 0 0 11 5 6 7 0 0 0 0 100 99 32 0')
        if pss is not None:
            (directory/'smaps_rollup').write_text(f'Rss: 200 kB\nPss: {pss} kB\n')
        return meter.task(pid,self.proc)

    def test_ancestry(self):
        shell = self.fake(1,0,'gnome-shell','2 3')
        self.fake(2,1,'background')
        self.fake(3,1,'bwrap','5 6')
        self.fake(5,3,'firefox-esr')
        self.fake(6,7,'firefox-bin')   # changed parent between reads
        self.fake(8,5,'Web ) Content\n','9')
        self.fake(9,8,'Web Isolated',pss=None)
        self.fake(20,12,'firefox')     # no relation to lab
        (self.proc/'5/task/7').mkdir()
        (self.proc/'5/task/7/children').write_text('8')
        family, issues = meter.browser_tree(shell,20,self.proc)
        self.assertEqual([p.pid for p in family],[5,8,9])
        self.assertEqual(issues['missed'],1)
        firefox = meter.metrics(family,True,True,self.proc)
        self.assertEqual(firefox['roots'],[(5,100)])
        self.assertEqual(firefox['ticks'],(11+5+6+7)*3)
        self.assertEqual(firefox['pssMissing'],1)
        self.assertNotIn('pss',firefox)
        info = meter.metrics([shell],False,True,self.proc)
        self.assertEqual(info['ticks'],16)
        self.assertEqual(info['pss'],10*1024)
        self.assertEqual(info['rss'],32*meter.PAGE_SIZE)

    def test_detached_helper_contributes_once(self):
        tasks=[self.fake(7,3,'firefox','8'),self.fake(9,3,'private-content-name'),
               self.fake(8,7,'Web Content','10'),self.fake(10,8,'Utility Process')]
        group=meter.tree_breakdown(tasks,[40,5,60,35])
        self.assertEqual({g['label'] for g in group},{'firefox','other'})
        self.assertEqual(sum(x['pss'] for x in group),140)
        browser=next(row for row in group if row['label']=='firefox')
        self.assertEqual((browser['ownPss'],browser['count'],browser['pss']),(40,3,135))
        missing=meter.tree_breakdown(tasks,[40,5,None,35])
        self.assertIsNone(next(g for g in missing if g['label']=='firefox')['pss'])
        self.assertNotIn('private-content-name',str(group))

    def test_refuse_unrelated_shell(self):
        with patch.dict(os.environ, {'DWN_LAB':str(self.proc),'HOME':str(self.proc/'user')}):
            with patch.object(meter,'task',return_value=self.fake(80,0,'gnome-shell')):
                with self.assertRaisesRegex(ValueError,'calling session'):
                    meter.main(self.proc/'result',80)
        self.assertFalse((self.proc/'result').exists())

    def test_launcher_pid_hint_can_cross_nested_wrappers(self):
        shell = self.fake(1,0,'gnome-shell','2 10')
        self.fake(2,1,'bwrap','3')
        self.fake(3,2,'bwrap','4')
        self.fake(4,3,'MainThread')
        self.fake(10,1,'MainThread')
        family,_ = meter.browser_tree(shell,2,self.proc)
        self.assertEqual([p.pid for p in family],[4])

    def test_meter_file_protocol_with_missing_driver(self):
        result = self.proc/'result'
        result.mkdir()
        events = result/'dew-events.jsonl'
        events.write_text(json.dumps(dict(t=0,phase='idle'))+'\n')
        shell = self.fake(1,0,'gnome-shell','2')
        ff = self.fake(2,1,'firefox-esr')

        def end_phase(delay):
            with events.open('a') as f:
                f.write(json.dumps(dict(t=meter.time.monotonic_ns()//1000,phase='end'))+'\n')

        real_metrics = meter.metrics
        with (patch.dict(os.environ, {'DWN_LAB':str(self.proc),'HOME':str(self.proc/'user')}),
              patch.object(meter.os,'getppid',return_value=0),
              patch.object(meter.signal,'signal'),
              patch.object(meter.time,'sleep',side_effect=end_phase),
              patch.object(meter,'task',return_value=shell),
              patch.object(meter,'Driver',side_effect=OSError('missing driver')),
              patch.object(meter,'browser_tree',return_value=([ff],{})),
              patch.object(meter,'metrics',side_effect=lambda *args: real_metrics(*args,self.proc))):
            meter.main(result,1)
        meta = json.loads((result/'dew-meter.json').read_text())
        summary = json.loads((result/'dew-stats.json').read_text())
        self.assertEqual(meta['reason'],'end')
        self.assertEqual(meta['nvml'],'missing driver')
        self.assertTrue(summary['complete'])
        self.assertEqual(summary['phases']['idle']['firefox']['samples'],1)
        self.assertIsNone(summary['phases']['idle']['firefox']['gpuPct'])

    def test_boundaries_and_sparse_gpu(self):
        rows = samples()
        # Last sample was received after the phase. Its own hardware
        # timestamp is inside the phase, so it must be included exactly once.
        rows[-1]['gpu'] = {1:dict(role='shell',busy=[dict(stamp=70_700_000,gpuPct=25)])}
        rows[1]['gpu'] = {1:dict(role='shell',vramBytes=16*MIB)}
        data = summarize_data(META,EVENTS,rows)
        self.assertTrue(data['complete'])
        idle = data['phases']['idle']
        self.assertEqual(idle['samples'],3)
        self.assertEqual(idle['shell']['cpuPct'],8)
        self.assertEqual(idle['firefox']['cpuPct'],160)
        self.assertEqual(idle['shell']['gpuPct'],25)
        self.assertEqual(idle['shell']['vramMiB'],16)
        self.assertIsNone(idle['firefox']['gpuPct'])
        self.assertIsNone(idle['firefox']['vramMiB'])
        self.assertEqual(idle['firefox']['rssMiB'],32)
        self.assertEqual(idle['board']['gpuPct'],36)
        rows[-1]['wall'] -= 200_000
        self.assertIsNone(summarize_data(META,EVENTS,rows)['phases']['idle']['shell']['gpuPct'])

    def test_restarts_and_gaps(self):
        rows = samples()
        rows[1]['firefox']['roots'] = [[10,1]]
        rows[1]['firefox']['ticks'] = 0
        trial = summarize_data(META,EVENTS,rows)
        self.assertEqual(trial['phases']['idle']['firefox']['cpuSkipped'],1)
        self.assertEqual(trial['phases']['idle']['firefox']['cpuPct'],160)
        del rows[2]['firefox']
        trial = summarize_data(META,EVENTS,rows)
        self.assertIsNone(trial['phases']['idle']['firefox']['cpuPct'])
        self.assertFalse(summarize_data(META,EVENTS[:-1],rows)['complete'])
        with self.assertRaises(ValueError):
            summarize_data(META,EVENTS,rows[:-1])
        with self.assertRaises(ValueError):
            summarize_data(META,EVENTS[::-1],rows)

    def test_unfinished_event_write(self):
        p = self.proc/'dew-events.jsonl'
        p.write_text(json.dumps(EVENTS[0])+'\n{"phase":"id')
        self.assertEqual(read_events(self.proc,partial=True),EVENTS[:1])
        with self.assertRaises(ValueError):
            read_events(self.proc)

    def test_three_variants_and_repetitions(self):
        dirs = []
        for variant in ('stock','aurora','iseul'):
            for i in (1,2,3):
                root = self.proc/(variant+str(i))
                dirs.append(root)
                root.mkdir()
                rows = samples()
                events = [dict(EVENTS[0],variant=variant,run=i),*EVENTS[1:]]
                (root/'dew-meter.json').write_text(json.dumps(META))
                for stem,values in [('events',events),('meter',rows)]:
                    (root/f'dew-{stem}.jsonl').write_text(''.join(json.dumps(v)+'\n' for v in values))
        data = aggregate(dirs)
        for v in data['variants'].values():
            self.assertEqual(v['n'],3)
            self.assertNotIn('warmup',v['phases'])
            self.assertEqual(v['phases']['idle']['firefox']['cpuPct']['median'],160)
        with self.assertRaisesRegex(ValueError,'Duplicate'):
            aggregate([*dirs,dirs[0]])
        (dirs[-1]/'dew-meter.json').write_text(json.dumps(dict(META,monitor='1440x900@60')))
        with self.assertRaisesRegex(ValueError,'Conditions'):
            aggregate(dirs)


if __name__ == '__main__':
    unittest.main(verbosity=2)
