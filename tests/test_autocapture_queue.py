"""Execute the actual queue controller under Lua, with no game/native APIs."""
import os
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT=Path(__file__).resolve().parents[1]
LUA=os.environ.get('ATLAS_LUA') or shutil.which('lua')


@unittest.skipUnless(LUA,'Lua runtime not installed; run with ATLAS_LUA to exercise the controller')
class AutoCaptureQueueTests(unittest.TestCase):
    def run_lua(self,scenario):
        source=(ROOT/'exporter/FC26_AutoCapture_v1.1.1.lua').read_text(encoding='utf-8')
        controller=source[source.index('local function log_pending_snapshot'):source.index('state.on_match_stats_hub_finish = function()')]
        setup='''
local now, calls, count, signature = 100, 0, 4, 'finished'
local in_career, team, fingerprint, active, started, verified = true, 1929, 'career', true, false, true
local state = {managed_team_id=1929,managed_team_name='Club',last_count=4,last_snapshot_count=3,
    next_retry_time=0,last_completed_capture_id='finished_capture',active_capture_fingerprint='career'}
local logs={}
local function append_log(row) logs[#logs+1]=row end
local function hash32(s) return s end
local function IsInCM() return in_career end
local function get_managed_team_id() return team end
local function career_identity() return {fingerprint=fingerprint} end
local function match_stats_active() return active,{match_started=started} end
local function completed_state(_) return count,signature end
local function defer_post_match_snapshot(_,_) end
local function publish_hub_result(_,_) return verified end
local function publish_hub_season_stats(capture) assert(capture=='finished_capture');return true end
local function ensure_match_stats_armed(_)
    state.active_capture_id='next_capture'
    return active
end
local exports={}
local function run_export(reason)
    calls=calls+1
    exports[#exports+1]={reason=reason,capture=state.last_completed_capture_id}
    state.pending_snapshot=nil
    return true
end
local os={time=function() return now end,date=function() return 'time' end}
local NEXT_MATCH_EVENTS={[37]=true,[42]=true}
local HUB_ENTERED,SCREEN_LOADED,SNAPSHOT_SETTLE_SECONDS,MIN_STABLE_CHECKS=26,68,5,2
local ENUM_CM_EVENT_MSG_PREPARE_FOR_SAVE=28
local ENUM_CM_EVENT_MSG_PREPARE_FOR_FIRST_SAVE=30
local ENUM_CM_EVENT_MSG_POST_LOAD_PREPARE=29
'''
        routine='''
local function queued()
    assert(state.rearm_after_hub(count,signature,'test'))
    assert(calls==0)
    assert(state.pending_snapshot.capture_id=='finished_capture')
    assert(state.active_capture_id=='next_capture')
end
local function loaded()
    now=101;assert(not process_pending_snapshot(68));assert(calls==0)
end
local function finish()
    now=106;assert(process_pending_snapshot(68));assert(calls==1)
end
'''
        result=subprocess.run([LUA,'-'],input=setup+controller+routine+scenario,text=True,capture_output=True)
        self.assertEqual(result.returncode,0,result.stderr)

    def test_first_settled_loaded_screen_confirms_hub_and_exports(self):
        self.run_lua("queued();now=106;assert(not process_pending_snapshot(80));assert(calls==0);finish()")

    def test_early_screen_waits_for_settle_and_reports_blocker_on_cancel(self):
        self.run_lua("""queued();loaded()
assert(logs[#logs][2]=='snapshot_queue_waiting' and logs[#logs][7]:find('reason=settling'))
now=104;assert(not process_pending_snapshot(80));assert(#logs==3)
assert(not process_pending_snapshot(37))
assert(logs[#logs][2]=='snapshot_queue_cancelled' and logs[#logs][7]:find('previous_wait=settling'))
assert(calls==0)""")

    def test_hub_save_and_load_transition_never_export(self):
        self.run_lua("queued();loaded();now=106;for _,event in ipairs({26,28,29,30}) do assert(not process_pending_snapshot(event)) end;assert(calls==0);finish()")

    def test_next_match_cancels_old_queue(self):
        self.run_lua("queued();loaded();now=108;assert(not process_pending_snapshot(37));assert(state.pending_snapshot==nil);assert(calls==0)")

    def test_changed_career_or_team_does_not_export(self):
        for change in ("fingerprint='other'","team=10","in_career=false"):
            with self.subTest(change=change):
                self.run_lua("queued();loaded();now=106;"+change+";assert(not process_pending_snapshot(68));assert(state.pending_snapshot==nil);assert(calls==0)")

    def test_armed_match_and_unverified_receipt_never_export(self):
        self.run_lua("verified=false;state.rearm_after_hub(count,signature,'test');assert(state.pending_snapshot==nil);assert(calls==0)")
        self.run_lua("queued();loaded();now=106;started=true;assert(not process_pending_snapshot(68));assert(calls==0)")

    def test_changed_signature_restarts_stability(self):
        self.run_lua("queued();loaded();now=107;signature='changed';assert(not process_pending_snapshot(68));assert(state.pending_snapshot.stable_checks==0);signature='finished';now=108;assert(not process_pending_snapshot(68));assert(not process_pending_snapshot(68));now=109;assert(process_pending_snapshot(68))")

    def test_retry_time_and_same_second_do_not_repeat_export(self):
        self.run_lua("queued();loaded();state.next_retry_time=110;now=106;assert(not process_pending_snapshot(68));now=111;assert(process_pending_snapshot(68));assert(not process_pending_snapshot(68));now=120;assert(not process_pending_snapshot(68));assert(calls==1)")

    def test_pairs_finished_capture_instead_of_next_armed_capture(self):
        self.run_lua("queued();loaded();finish();assert(exports[1].capture=='finished_capture');assert(exports[1].reason=='auto_stable_screen_after_hub')")

    def test_hub_dispatch_wakes_atlas_and_publishes_only_managed_team_totals(self):
        source = (ROOT / 'exporter/FC26_AutoCapture_v1.1.1.lua').read_text(encoding='utf-8')
        producer = source[source.index('local function request_atlas_service'):source.index('-- Only queue work here.')]
        setup = r'''
local now, launches, closed, ready = 100, 0, 0, nil
local csv
local state = {managed_team_id=1929,managed_team_name="Plymouth"}
local HUB_RESULTS_ROOT = "hub"
local function csv_escape(value) return '"' .. tostring(value or '') .. '"' end
local function append_log(_) end
local function GetPlayersStats()
    return {
        {teamid=1929,playerid=246723,compobjid=824,app=4,avg=320,goals=1,compname="Championship"},
        {teamid=1806,playerid=1,compobjid=824,app=4,avg=300},
        {teamid=1929,playerid=2,compobjid=824,app=0},
    }
end
local io = {
    open=function(path, mode)
        if mode=="rb" then
            assert(path:find("atlas-hub-launch.cmd",1,true))
            return {close=function() return true end}
        end
        assert(path=="hub\\capture.season.csv.partial" and mode=="wb")
        return {write=function(_, value) csv=value;return true end,close=function() closed=closed+1;return true end}
    end
}
local os = {
    getenv=function(key) assert(key=="LOCALAPPDATA");return "test" end,
    time=function() return now end,
    date=function() return "" end,
    execute=function(command) assert(command:find('start "" /b cmd.exe',1,true));launches=launches+1;return true end,
    rename=function(src,dst) assert(closed==1 and src==dst..".partial");ready=dst;return true end
}
'''
        checks = r'''
request_atlas_service()
now=109;request_atlas_service()
now=130;request_atlas_service()
assert(launches==2)
assert(publish_hub_season_stats("capture"))
assert(ready=="hub\\capture.season.csv")
assert(csv:find('capture,1929,246723,824,"Championship",8.00,4,0,1,',1,true))
assert(not csv:find("capture,1806,",1,true))
assert(not csv:find("capture,1929,2,824,",1,true))
'''
        result = subprocess.run([LUA, '-'], input=setup + producer + checks, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__=='__main__':unittest.main()
