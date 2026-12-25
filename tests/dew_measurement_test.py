"""Tests for quantities that can easily be miscounted in lab reports."""
from unittest import TestCase,main
from unittest.mock import patch

from dew_first_input import clipped, sample_clock, collections
from dew_memory import MIB, metrics, aggregate_kernel, passive_sample
from dew_retention import trend
from dew_pauses import marks, align


class Measurements(TestCase):
    def test_overlapping_intervals(self):
        self.assertEqual(clipped([(30,61),(5,21),(29,41),(8,9),(19,21)],10,55),
                         [(10,21),(29,55)])
        self.assertEqual(clipped([(10,10),(1,10),(17,20)],10,17),[])

    def test_timeline_clips_partial_bins_and_skips_unobserved_cpu(self):
        from dew_first_input import bins
        clock=sample_clock({'samples':{'schema':{'time':0,'threadCPUDelta':1},
            'data':[[0,None],[4,400000],[26,500000],[27,300000]]}})
        windows=bins(dict(folder='x',variant='a',run=1,primedTabs=0),1,52.5,
                     {'main':clock},{'job':[(5,27),(14,40),(52,55)]})
        self.assertEqual([w['jobWallMs'] for w in windows],[21,14,.5])
        self.assertEqual([w['mainCPUMs'] for w in windows],[.9,.3,None])
        self.assertEqual(windows[-1]['endMs'],51.5)

    def test_cpu_uses_sample_end(self):
        stats = sample_clock({'samples':{'schema':{'time':0,'threadCPUDelta':1},
                             'data':[[0,None],[1,1_000_000],[4,80_000],[5,50_000]]}})
        self.assertEqual(stats(1,4),(.08,1,3))
        self.assertEqual(stats(1,2),(0,0,1))

    def test_private_report_has_only_known_aggregate_names(self):
        def info(proc,path,amount,kind=2,unit=0):
            return dict(process=proc,path=path,amount=amount,kind=kind,units=unit)
        first='Main Process (pid 3)'
        second='Web Content (pid 4)'
        data=metrics({'reports':[
            info(first,'heap-allocated',10*MIB),info(second,'heap-allocated',5*MIB),
            info(first,'explicit/window-objects/synthetic-page',5*MIB,1),
            info(first,'explicit/window-objects/a-private-filename',MIB,0),
            info(second,'explicit/private-resource/a',2*MIB,1),
            info(first,'ghost-windows',2,2,1),info(second,'imaginary',50,2,1),
        ]})
        for secret in ('synthetic-page','a-private-filename','private-resource',first,second):
            self.assertNotIn(secret,str(data))
        self.assertEqual(data['all.processes'],2)
        self.assertEqual(data['all.heap-allocated'],15)
        self.assertEqual(data['all.heapClassified'],7)
        self.assertEqual(data['all.unknownHeap'],8)
        self.assertEqual(data['all.estimatedExplicit'],16)
        self.assertEqual(data['children.explicit.other'],2)
        self.assertEqual(data['parent.ghost-windows'],2)
        self.assertNotIn('children.ghost-windows',data)

    def test_aggregate_only_sums_present_browser_children(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        with TemporaryDirectory() as d:
            for pid,kids in [(1,'2 2 3'),(2,'4'),(3,''),(4,'')]:
                f=Path(d,str(pid),'task','main','children')
                f.parent.mkdir(parents=True)
                f.write_text(kids)
            def local(name):
                self.assertTrue(name.startswith('/proc/'))
                return Path(d,name.removeprefix('/proc/'))
            with (patch('dew_memory.Path',side_effect=local),patch('dew_memory.kernel',
                    side_effect=lambda pid:{'parent.Pss':pid,'parent.Pss_File':pid*10})):
                result=aggregate_kernel(1)
                self.assertEqual(result['all.processes'],4)
                self.assertEqual(result['all.Pss'],10)
                self.assertEqual(result['children.Pss_File'],90)
                Path(d,'2/task/main/children').write_text('5')
                partial=aggregate_kernel(1)
                self.assertEqual(partial,dict([('parent.Pss',1),('parent.Pss_File',10)]))

    def test_partial_memory_sample_is_not_an_observation(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        with TemporaryDirectory() as d:
            root=Path(d)
            (root/'passive-request.json').write_text('{"clock":250000,"cycles":30}')
            with (patch('dew_memory.aggregate_kernel',return_value={'parent.Pss':323}),
                  patch('dew_memory.time.monotonic_ns',return_value=2250000000)):
                self.assertEqual(passive_sample(root,12,15),15)
                self.assertFalse((root/'passive-memory.jsonl').exists())

    def test_passive_sample_once_per_quiet_period(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        import json
        with TemporaryDirectory() as d:
            root=Path(d)
            marker=root/'passive-request.json'
            self.assertEqual(passive_sample(root,12,0),0)
            marker.write_text('{"clock":250000,"cycles":15}')
            with (patch('dew_memory.aggregate_kernel',return_value={'all.Pss':451}) as kernel,
                  patch('dew_memory.time.monotonic_ns',side_effect=[2249999000,2250000000,2256100000])):
                self.assertEqual(passive_sample(root,12,0),0)
                self.assertEqual(passive_sample(root,12,0),15)
                self.assertEqual(passive_sample(root,12,15),15)
                kernel.assert_called_once_with(12)
                observed=json.loads((root/'passive-memory.jsonl').read_bytes())
                self.assertEqual(observed,dict(clock=250000,cycles=15,begin=2250000,finish=2256100,
                    measurements={'all.Pss':451}))
                marker.write_text('{"clock":3200000,"cycles":45}')
                with self.assertRaisesRegex(ValueError,'Missed'):
                    passive_sample(root,12,15)

    def test_profile_mark_names_and_truncation(self):
        import io
        import struct
        header=bytes.fromhex('5e97cafd0101')+bytes(250)
        frame=struct.pack('<HhiqB7xq24s40s16s',112,-1,1,508,10,100,
                          b'GJS\0padding',b'Garbage collection\0padding',b'Big Hammer hit')
        self.assertEqual(list(marks(io.BytesIO(header+frame))),[(508,608,'Big Hammer')])
        self.assertEqual(list(marks(io.BytesIO(header+frame.replace(b'GJS',b'Qt5')))),[])
        sample=struct.pack('<HhiqB7x',24,-1,1,310,2)
        samples=[]
        self.assertEqual(list(marks(io.BytesIO(header+sample),samples)),[])
        self.assertEqual(samples,[310])
        with self.assertRaisesRegex(ValueError,'Incomplete'):
            list(marks(io.BytesIO(header+frame[:-1])))
        with self.assertRaisesRegex(ValueError,'supported'):
            list(marks(io.BytesIO(bytes(256))))

    def test_probe_refuses_unknown_sources(self):
        from pathlib import Path
        from dew_bms_probe import transform, experiment, ORIGINAL
        with self.assertRaisesRegex(ValueError, 'Unexpected'):
            transform(ORIGINAL.encode())
        with self.assertRaisesRegex(ValueError, 'temporary'):
            experiment(Path('/tmp'))
        with self.assertRaisesRegex(ValueError, 'temporary'):
            experiment(Path('/somewhere/dwn-lab-12345678'))

    def test_gecko_collection_windows_exclude_outer_span(self):
        data=[[0,90,1,{'type':'GCMajor'}],[20,32,1,{'type':'GCSlice'}],
              [26,39,1,{'type':'CCSlice'}],[60,70,1,{'type':'GCMinor'}],
              [10,62,1],[37,53,1,{'type':'CC'}]]
        thread=dict(markers=dict(schema={'startTime':0,'endTime':1,'phase':2,'data':3},data=data))
        values=collections(thread,21,25,62)
        self.assertEqual(values,dict(geckoCollectionMarkers=3,intersectionCount=3,
                         inputBeforePayloadGcMs=4,payloadGcMs=16))
        self.assertEqual(collections(thread,41,43,45)['payloadGcMs'],0)
        data.clear()
        self.assertIsNone(collections(thread,0,1,2)['payloadGcMs'])

    def test_parent_markers_keep_only_timing_and_heap_fields(self):
        from dew_memory import collection_metrics
        from dew_collections import overlap
        markers=[[1,5,1,dict(type='GCMajor',timings=dict(status='completed',allocated_bytes=3000,
                      reason='PAGE_HIDE',names=['never retain']))],
                 [1,2,1,dict(type='GCSlice')],[1.5,1.9,1,dict(type='GCMinor')],
                 [4,4.5,1,dict(type='CCSlice')],[10,0,2,dict(type='GCSlice')],
                 [2,5,1,dict(type='Styles',name='never retain')]]
        thread=dict(name='GeckoMain',samples=dict(schema=dict(time=0),data=[[0],[12]]),
            markers=dict(schema=dict(startTime=0,endTime=1,phase=2,data=3),data=markers))
        raw=dict(meta=dict(startTime=35),threads=[thread],processes=[dict(threads=[thread])])
        summary=collection_metrics(raw,33000,33007)
        self.assertNotIn('never retain',str(summary))
        self.assertEqual(summary['coverage'],[2000,14000])
        self.assertEqual(summary['driftUs'],7)
        self.assertEqual(summary['events'][0],
            dict(kind='GCMajor',start=3000,end=7000,allocated_bytes=3000,reason='PAGE_HIDE'))
        self.assertEqual(overlap(summary['events'],3500,7000),
                         dict(GCMajor=1,GCSlice=1,GCMinor=1,CCSlice=1,pauseMs=1.0))
        self.assertEqual(overlap(summary['events'],7000,10000)['GCMajor'],0)

    def test_profile_temporal_coverage(self):
        events=[(1,10,'before'),(10,25,'x'),(20,24,'x'),(22,40,'y'),(42,52,'z'),(50,55,'end')]
        self.assertEqual(align(10,50,events),(38,'x,y,z'))
        self.assertEqual(align(60,100,events),(0,''))

    def test_retention_slope_is_per_hundred(self):
        self.assertEqual(trend([(15,90),(30,93),(45,96)]),20)
        self.assertEqual(trend([(15,1),(30,1),(45,1)]),0)


if __name__=='__main__':
    main()
