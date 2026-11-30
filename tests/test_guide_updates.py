import json
import shutil
import subprocess
import unittest
from unittest import mock

from tests.creator_fixture import app
import ChannelForge_TV as tv


class GuideUpdateTests(unittest.TestCase):
    def setUp(self):
        app.DATA_DIR.mkdir(parents=True, exist_ok=True)
        app.atomic_json(app.CONFIG_FILE, {"plex_url": "http://127.0.0.1:1", "plex_token": "fixture", "auto_publish_channels": False})
        app.atomic_json(app.CHANNELS_FILE, [])

    def test_every_preset_saves_and_updates_the_public_guide_and_revision(self):
        items = [dict(id="a2", title="A episode 2", type="episode", series="A", season=1, episode=2, year="2001"),
                 dict(id="a1", title="A episode 1", type="episode", series="A", season=1, episode=1, year="2001"),
                 dict(id="b1", title="B episode 1", type="episode", series="B", season=1, episode=1, year="2002"),
                 dict(id="film", title="Film", type="movie", release_date="2001-02-01")]
        current = app.save_channel(dict(name="Any Studio", number="1", items=items, branding={"enabled": False}))
        sessions = dict(app.FFMPEG_SESSIONS)
        for mode in ("custom", "ordered", "shuffle", "shuffle_in_order", "mixed_rotation", "franchise_rotation", "marathon", "franchise"):
            with self.subTest(mode=mode):
                before = app.public_guide_revision()
                app.PUBLISH_CHANGED.clear()
                handler = object.__new__(app.Handler)
                handler.path = "/api/channels/" + current["id"]
                handler.body = mock.Mock(return_value=dict(name="Any Studio", number="1", items=items, playback_mode=mode,
                    restore_preset=True, branding={"enabled": False}, lineup_seed="a" * 32))
                handler.send_json = mock.Mock()
                handler.do_PUT()
                status, result = handler.send_json.call_args.args
                self.assertEqual(status, 200, result)
                saved = result["channel"]
                self.assertEqual(saved["playback_mode"], "mixed_rotation" if mode == "shuffle" else mode)
                self.assertEqual(saved["id"], current["id"])
                self.assertNotEqual(result["guide_revision"], before)
                self.assertTrue(app.PUBLISH_CHANGED.is_set())
                catalog = app.public_channel_catalog(extended=True)
                self.assertEqual(catalog["guide_revision"], result["guide_revision"])
                self.assertEqual(catalog["channels"][0]["programs"][0]["title"], app.scheduled_items(saved)[0]["title"])
        self.assertEqual(app.FFMPEG_SESSIONS, sessions)

    def test_unknown_preset_is_rejected_instead_of_silently_saving_a_different_order(self):
        with self.assertRaisesRegex(ValueError, "Unsupported playback preset"):
            app.save_channel(dict(name="Test", number="1", items=[{"id": "one"}], playback_mode="unsupported_future_value"))
        self.assertEqual(app.channels(), [])

    def test_legacy_finished_channels_repeat_without_resetting_the_clock_or_identity(self):
        anchor = "2026-01-01T00:00:00+00:00"
        row = dict(id="existing", name="Existing", number="1", items=[dict(id="film", duration_ms=7200000)],
                   schedule_anchor=anchor, repeat_on_air=False, air_until="2026-01-01T02:00:00+00:00", branding={"enabled": False})
        app.atomic_json(app.CHANNELS_FILE, [row])
        revived = app.channels()[0]
        self.assertTrue(revived["repeat_on_air"])
        self.assertEqual(revived["air_until"], "")
        self.assertEqual(revived["schedule_anchor"], anchor)
        self.assertEqual(revived["id"], "existing")
        moment = app.parse_timestamp(anchor) + app.timedelta(days=300, minutes=15)
        self.assertFalse(app.run_finished(revived, moment))
        self.assertEqual(app.schedule_position(revived, moment)["offset_ms"], 15 * 60000)

    def test_long_movies_supply_eight_real_programs_at_the_twelve_hour_boundary(self):
        channel = app.save_channel(dict(name="Long movies", number="1", items=[
            dict(id="a", title="A", type="movie", duration_ms=10800000),
            dict(id="b", title="B", type="movie", duration_ms=14400000)], branding={"enabled": True, "seconds": 18}))
        catalog = app.public_channel_catalog(extended=True)["channels"][0]
        horizon = app.datetime.now(app.timezone.utc) + app.timedelta(hours=12)
        real = [p for p in catalog["programs"] if p["type"] != "interstitial" and app.parse_timestamp(p["stop"]) > horizon]
        self.assertGreaterEqual(len(real), 8)
        starts = [p["start"] for p in catalog["programs"]]
        self.assertEqual(starts, sorted(set(starts)))
        self.assertTrue(channel["repeat_on_air"])

    def test_revision_endpoint_does_not_scan_libraries_or_start_encoders(self):
        handler = object.__new__(app.PublicMediaHandler)
        handler.path = "/api/public/channels?guide=revision"
        handler.send_json = mock.Mock()
        with (mock.patch.object(app, "public_channel_catalog", side_effect=AssertionError("Full catalog requested")),
              mock.patch.object(app, "start_playback_route", side_effect=AssertionError("Encoder requested"))):
            handler.do_GET()
        status, payload = handler.send_json.call_args.args
        self.assertEqual(status, 200)
        self.assertEqual(set(payload), {"guide_revision"})

    @unittest.skipUnless(shutil.which("node"), "Node required for viewer refresh regression")
    def test_viewer_detects_edits_and_fences_late_responses(self):
        def js(start, end):
            offset = tv.HTML.index(start)
            return tv.HTML[offset:tv.HTML.index(end, offset)]
        script = r'''
const assert=require('node:assert/strict');
const creator={id:'studio',name:'Studio',status_url:'https://studio.example/api/public/channels',playlist_url:'https://studio.example/exports/channels.m3u'};
const allCreators=[creator],channelsByStudio=new Map(),studioGuideStates=new Map(),unreachableStudioOrigins=new Set();
const document={hidden:false};let directoryScan=null,refreshes=0,revision='one';
const refreshGuideFromStudios=()=>refreshes++;
const creatorMedia=value=>value||'';const creatorArtwork=value=>value||'';
const parsePlaylist=()=>[];
let deferred=null;
async function readStudioGuide(url){
  if(new URL(url).searchParams.get('guide')==='revision')return {guide_revision:revision};
  if(deferred)return new Promise(resolve=>deferred.push(resolve));
  return {guide_revision:revision,channels:[{id:'c',stream_url:'https://studio.example/live/c.m3u8',online:true,programs:[{title:revision}]}]};
}
'''
        script += js("function prohibitedAdultMedia(", "async function refreshDirectory(")
        script += r'''
(async()=>{
 const numbered={...creator,channel_numbers:[{id:'c',number:'21'}]};
 const content={channels:[{id:'c',number:'9999',stream_url:'https://studio.example/live/c.m3u8',online:true}]};
 assert.equal(studioGuideRows(numbered,content)[0].number,'21','Older Studio oversized numbers use the directory assignment');
 assert.equal(studioGuideRows(numbered,{...content,automatic_channel_numbers:true,channels:[{...content.channels[0],number:'3'}]})[0].number,'3','A fresh Studio reorder wins over a stale directory snapshot');
  await scanStudio(creator);
  assert.equal(channelsByStudio.get(creator.playlist_url)[0].programs[0].title,'one');
  revision='two';await pollGuideRevisions();
  assert.equal(channelsByStudio.get(creator.playlist_url)[0].programs[0].title,'two');
  assert.equal(refreshes,2);
  deferred=[];const old=scanStudio(creator);const fresh=scanStudio(creator);
  deferred[1]({guide_revision:'fresh',channels:[{id:'fresh',stream_url:'https://studio.example/live/fresh.m3u8',online:true}]});await fresh;
  deferred[0]({guide_revision:'stale',channels:[{id:'stale',stream_url:'https://studio.example/live/stale.m3u8',online:true}]});await old;
  assert.equal(channelsByStudio.get(creator.playlist_url)[0].id,'fresh');
  assert.equal(studioGuideStates.get(creator.playlist_url).revision,'fresh');
})().catch(error=>{console.error(error);process.exitCode=1});
'''
        result = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    @unittest.skipUnless(shutil.which("node"), "Node required for guide row regression")
    def test_interstitials_do_not_make_an_empty_current_program_cell(self):
        source = tv.HTML[tv.HTML.index("function guideDisplayPrograms("):tv.HTML.index("function renderCompactGuide(")]
        script = "const assert=require('node:assert/strict');\n" + tv.HTML[tv.HTML.index("function programAt("):tv.HTML.index("const GUIDE_STEP=")] + source
        script += r'''
const at=n=>new Date(n).toISOString();
const row={programs:[{title:'First',type:'movie',start:at(0),stop:at(1000)},
 {title:'Up Next',type:'interstitial',start:at(1000),stop:at(19000)},
 {title:'Second',type:'movie',start:at(19000),stop:at(30000)}]};
assert.deepEqual(guideDisplayPrograms(row,5000).map(p=>p.title),['First','Second']);
assert.deepEqual(guideDisplayPrograms(row,20000).map(p=>p.title),['Second']);
assert.deepEqual(guideDisplayPrograms(row,31000),[]);
'''
        result = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
