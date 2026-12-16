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
        controller=source[source.index('local function log_pending_snapshot'):source.index('-- Register MatchStats first')]
        setup='''
local now, calls, count, signature = 100, 0, 4, 'finished'
local in_career, team, fingerprint, active, started, verified = true, 1929, 'career', true, false, true
local fixture_reads=0
local state = {managed_team_id=1929,managed_team_name='Club',last_count=3,last_snapshot_count=3,
    last_completed_capture_id='finished_capture',last_completed_capture_fingerprint='career'}
local logs={}
local function append_log(row) logs[#logs+1]=row end
local function hash32(s) return s end
local function IsInCM() return in_career end
local function get_managed_team_id() return team end
local function career_identity() return {fingerprint=fingerprint} end
local function match_stats_active() return active,{match_started=started} end
local function completed_state(_) fixture_reads=fixture_reads+1;return count,signature end
local function defer_post_match_snapshot(count,signature) state.last_count=count;state.last_signature=signature end
local function publish_hub_result(count,signature)
    if verified then state.last_hub_count=count;state.last_hub_signature=signature end
    return verified
end
local hub_publications=0
local official_ready=true
local function publish_hub_season_stats(_) hub_publications=hub_publications+1;return official_ready end
local function request_atlas_service(_) end
local function ensure_match_stats_armed(_)
    state.active_capture_id='next_capture'
    state.active_capture_fingerprint='armed_career'
    return active
end
local exports={}
local export_ok=true
local function run_export(reason, pending)
    calls=calls+1
    exports[#exports+1]={reason=reason,capture=pending.capture_id}
    if export_ok then state.pending_snapshot=nil else pending.next_retry_time=now+60 end
    return export_ok
end
local os={time=function() return now end,date=function() return 'time' end}
local PREMATCH_MENU,SNAPSHOT_MAX_ATTEMPTS=37,3
local NEXT_MATCH_EVENTS={[42]=true}
local HUB_ENTERED,SCREEN_LOADED,SNAPSHOT_SETTLE_SECONDS,MIN_STABLE_CHECKS=26,68,5,2
local ENUM_CM_EVENT_MSG_PREPARE_FOR_SAVE=28
local ENUM_CM_EVENT_MSG_PREPARE_FOR_FIRST_SAVE=30
local ENUM_CM_EVENT_MSG_POST_LOAD_PREPARE=29
local ENUM_CM_EVENT_MSG_USER_MATCH_COMPLETED=7
local ENUM_CM_EVENT_MSG_USER_INTERNATIONAL_MATCH_COMPLETED=10
'''
        routine='''
local function queued()
    state.last_hub_count=count-1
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
local function enter_post_match_hub(finalized_at)
    state.active=true
    state.last_hub_count=count-1
    state.post_match_candidate_finalized=true
    state.last_completed_capture_at=finalized_at
    FC26ExportAutoCapture_PostCareerModeEvent(nil,HUB_ENTERED)
end
'''
        result=subprocess.run([LUA,'-'],input=setup+controller+routine+scenario,text=True,capture_output=True)
        self.assertEqual(result.returncode,0,result.stderr)

    def test_first_settled_loaded_screen_confirms_hub_and_exports(self):
        self.run_lua("queued();now=106;assert(not process_pending_snapshot(80));assert(calls==0);finish()")

    def test_native_hub_publishes_without_any_screen_loaded_event(self):
        self.run_lua("""
enter_post_match_hub(95)
assert(calls==1 and hub_publications==1 and state.pending_snapshot==nil)
assert(exports[1].reason=='auto_verified_post_match_hub')
assert(exports[1].capture=='finished_capture' and state.active_capture_id=='next_capture')
FC26ExportAutoCapture_PostCareerModeEvent(nil,HUB_ENTERED)
assert(calls==1 and hub_publications==1)
""")

    def test_early_hub_retains_eligibility_until_a_later_hub_event(self):
        self.run_lua("""
enter_post_match_hub(96)
assert(calls==0 and state.pending_snapshot.attempts==0)
assert(state.pending_snapshot.post_hub_ready and state.pending_snapshot.wait_until==101)
now=101
FC26ExportAutoCapture_PostCareerModeEvent(nil,HUB_ENTERED)
assert(calls==1 and state.pending_snapshot==nil)
assert(exports[1].reason=='auto_verified_post_match_hub' and exports[1].capture=='finished_capture')
""")

    def test_save_preparation_moves_the_deadline_and_a_hub_event_can_retry(self):
        self.run_lua("""
now=98; process_pending_snapshot(28)
now=100; enter_post_match_hub(90)
assert(calls==0 and state.pending_snapshot.wait_until==103)
now=102; FC26ExportAutoCapture_PostCareerModeEvent(nil,30)
assert(state.pending_snapshot.wait_until==107 and state.pending_snapshot.post_hub_ready)
now=106; FC26ExportAutoCapture_PostCareerModeEvent(nil,HUB_ENTERED)
assert(calls==0 and state.pending_snapshot.attempts==0)
now=107; FC26ExportAutoCapture_PostCareerModeEvent(nil,HUB_ENTERED)
assert(calls==1 and state.pending_snapshot==nil and hub_publications==1)
""")

    def test_time_and_an_unrelated_callback_cannot_export_in_an_idle_hub(self):
        self.run_lua("""
now=98; process_pending_snapshot(28)
now=100; enter_post_match_hub(90)
local reads=fixture_reads
now=108
assert(calls==0 and state.pending_snapshot.attempts==0)
FC26ExportAutoCapture_PostCareerModeEvent(nil,80)
assert(calls==0 and fixture_reads==reads and state.pending_snapshot.post_hub_ready)
assert(logs[#logs][2]=='snapshot_queue_callback_ignored' and logs[#logs][7]:find('retry_not_before=103'))
local previous_logs=#logs
FC26ExportAutoCapture_PostCareerModeEvent(nil,81)
assert(#logs==previous_logs)
""")

    def test_missing_native_hub_prerequisites_preserve_the_stable_screen_fallback(self):
        for setup in (
            "enter_post_match_hub(nil)",
            "official_ready=false;enter_post_match_hub(90)",
        ):
            with self.subTest(setup=setup):
                self.run_lua(setup + """
assert(calls==0 and state.pending_snapshot.capture_id=='finished_capture')
now=106
FC26ExportAutoCapture_PostCareerModeEvent(nil,HUB_ENTERED)
assert(calls==0)
finish()
""")

    def test_native_hub_refuses_started_match_or_changed_fixture(self):
        self.run_lua("started=true;enter_post_match_hub(90);assert(calls==0)")
        self.run_lua("""
state.last_completed_capture_at=90
queued()
signature='changed'
assert(not process_pending_snapshot(HUB_ENTERED) and calls==0)
assert(state.pending_snapshot.wait_reason=='fixture_state_changed')
""")

    def test_finalization_time_belongs_to_the_finished_capture(self):
        source = (ROOT / 'exporter/FC26_AutoCapture_v1.1.1.lua').read_text(encoding='utf-8')
        handoff = source[source.index('local function defer_post_match_snapshot'):source.index('local function publish_hub_result')]
        setup = """
local state = {active_capture_id='current',active_capture_fingerprint='career',
    last_completed_capture_id='previous',last_completed_capture_at=90}
local function append_log(_) end
local function hash32(value) return value end
FC26_EXPORT_MATCH_STATS_LAST_EXPORT_RESULT = {success=true,capture_id='previous',finalized_before_hub_at=90}
"""
        checks = """
defer_post_match_snapshot(4,'fixture','test')
assert(state.last_completed_capture_id==nil and state.last_completed_capture_at==nil)
defer_post_match_snapshot(5,'new fixture','test')
assert(state.last_completed_capture_id==nil and state.last_completed_capture_at==nil)
state.active_capture_id='current'
FC26_EXPORT_MATCH_STATS_LAST_EXPORT_RESULT.capture_id='current'
defer_post_match_snapshot(6,'confirmed','test')
assert(state.last_completed_capture_id=='current' and state.last_completed_capture_at==90)
"""
        run = subprocess.run([LUA, '-'], input=setup+handoff+checks, text=True, capture_output=True)
        self.assertEqual(run.returncode, 0, run.stderr)

    def test_failed_native_hub_attempt_cannot_run_again_from_hub(self):
        self.run_lua("""
export_ok=false
enter_post_match_hub(90)
assert(calls==1 and state.pending_snapshot.attempts==1)
now=161; export_ok=true
FC26ExportAutoCapture_PostCareerModeEvent(nil,HUB_ENTERED)
assert(calls==1)
assert(process_pending_snapshot(SCREEN_LOADED) and calls==2)
""")

    def test_early_screen_waits_for_settle_and_reports_blocker_on_cancel(self):
        self.run_lua("""queued();loaded()
assert(logs[#logs][2]=='snapshot_queue_waiting' and logs[#logs][7]:find('reason=settling'))
now=104;assert(not process_pending_snapshot(80));assert(#logs==3)
assert(not process_pending_snapshot(42))
assert(logs[#logs][2]=='snapshot_queue_cancelled' and logs[#logs][7]:find('previous_wait=settling'))
assert(calls==0)""")

    def test_hub_save_and_load_transition_never_export(self):
        self.run_lua("queued();loaded();now=106;for _,event in ipairs({26,28,30}) do assert(not process_pending_snapshot(event)) end;assert(calls==0);now=109;assert(not process_pending_snapshot(68));now=111;assert(process_pending_snapshot(68));assert(calls==1)")
        self.run_lua("queued();loaded();now=106;assert(not process_pending_snapshot(29));assert(state.pending_snapshot==nil);assert(calls==0)")

    def test_next_match_cancels_old_queue(self):
        self.run_lua("queued();loaded();now=108;assert(not process_pending_snapshot(42));assert(state.pending_snapshot==nil);assert(calls==0)")

    def test_prematch_menu_does_not_cancel_and_cannot_release_export(self):
        self.run_lua("""
queued(); now=106
assert(not process_pending_snapshot(37))
assert(not process_pending_snapshot(68))
assert(state.pending_snapshot.capture_id=='finished_capture' and calls==0)
assert(not process_pending_snapshot(26))
now=110; assert(not process_pending_snapshot(68))
now=111; assert(process_pending_snapshot(68) and calls==1)
""")

    def test_no_loaded_event_keeps_pending_without_touching_evidence(self):
        self.run_lua("""
assert(not process_pending_snapshot(68))
queued(); now=110
for _,event in ipairs({26,80,26,80}) do assert(not process_pending_snapshot(event)) end
assert(state.pending_snapshot.capture_id=='finished_capture' and calls==0)
assert(state.resume_pending_snapshot() and calls==1)
""")

    def test_duplicate_receipt_and_consecutive_verified_capture_keep_their_ids(self):
        self.run_lua("""
queued(); now=101
local pending=state.pending_snapshot
assert(state.rearm_after_hub(count,signature,'duplicate'))
assert(state.pending_snapshot == pending and hub_publications==1)
count=5; signature='next fixture'; state.last_completed_capture_id='second_capture'
assert(state.rearm_after_hub(count,signature,'next'))
assert(state.pending_snapshot ~= pending and hub_publications==2)
now=107; assert(process_pending_snapshot(68))
assert(exports[1].capture=='second_capture' and calls==1)
""")

    def test_snapshot_failures_are_bounded_per_capture(self):
        self.run_lua("""
queued(); export_ok=false
for _,at in ipairs({106,166,226,286}) do now=at; assert(not process_pending_snapshot(68)) end
assert(calls==3 and state.pending_snapshot.wait_reason=='retry_exhausted')
now=287; export_ok=true
assert(state.resume_pending_snapshot() and calls==4)
""")

    def test_changed_career_or_team_does_not_export(self):
        for change in ("fingerprint='other'","team=10","in_career=false"):
            with self.subTest(change=change):
                self.run_lua("queued();loaded();now=106;"+change+";assert(not process_pending_snapshot(68));assert(state.pending_snapshot==nil);assert(calls==0)")

    def test_armed_match_and_unverified_receipt_never_export(self):
        self.run_lua("verified=false;state.last_hub_count=count;state.rearm_after_hub(count,signature,'test');assert(state.pending_snapshot==nil);assert(calls==0)")
        self.run_lua("queued();loaded();now=106;started=true;assert(not process_pending_snapshot(68));assert(calls==0)")

    def test_changed_signature_restarts_stability(self):
        self.run_lua("queued();loaded();now=107;signature='changed';assert(not process_pending_snapshot(68));assert(state.pending_snapshot.stable_checks==0);signature='finished';now=108;assert(not process_pending_snapshot(68));assert(not process_pending_snapshot(68));now=109;assert(process_pending_snapshot(68))")

    def test_retry_time_and_same_second_do_not_repeat_export(self):
        self.run_lua("queued();loaded();state.pending_snapshot.next_retry_time=110;now=106;assert(not process_pending_snapshot(68));now=111;assert(process_pending_snapshot(68));assert(not process_pending_snapshot(68));now=120;assert(not process_pending_snapshot(68));assert(calls==1)")

    def test_pairs_finished_capture_instead_of_next_armed_capture(self):
        self.run_lua("queued();loaded();finish();assert(exports[1].capture=='finished_capture');assert(exports[1].reason=='auto_stable_screen_after_hub')")

    def test_hub_dispatch_wakes_atlas_and_publishes_only_managed_team_totals(self):
        source = (ROOT / 'exporter/FC26_AutoCapture_v1.1.1.lua').read_text(encoding='utf-8')
        producer = source[source.index('request_atlas_service = function(update_id)'):source.index('-- The early match and save events')]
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
request_atlas_service("a")
now=109;request_atlas_service("a")
now=110;request_atlas_service()
now=111;request_atlas_service("b")
assert(launches==2)
assert(publish_hub_season_stats("capture"))
assert(ready=="hub\\capture.season.csv")
assert(csv:find('capture,1929,246723,824,"Championship",8.00,4,0,1,',1,true))
assert(not csv:find("capture,1806,",1,true))
assert(not csv:find("capture,1929,2,824,",1,true))
'''
        result = subprocess.run([LUA, '-'], input=setup + producer + checks, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_idle_hub_events_do_not_read_game_or_request_atlas(self):
        source = (ROOT / 'exporter/FC26_AutoCapture_v1.1.1.lua').read_text(encoding='utf-8')
        dispatch = source[source.index('local function finish_hub_update()'):source.index('-- Register MatchStats first')]
        setup = '''
local state = {active=true,managed_team_id=1929,last_count=8,last_hub_count=8}
local reads, updates = 0, 0
local function IsInCM() return true end
local function get_managed_team_id() reads=reads+1;return 1929 end
local function completed_state(_) reads=reads+1;return 9,"new" end
local function match_stats_active() return true,{match_started=true} end
local function process_pending_snapshot(_) return false end
local function append_log(_) error("unexpected failure") end
local function reset_for_team() error("unexpected reset") end
function state.rearm_after_hub() updates=updates+1;state.last_hub_count=9 end
local HUB_ENTERED=26
local ENUM_CM_EVENT_MSG_USER_MATCH_COMPLETED=7
local ENUM_CM_EVENT_MSG_USER_INTERNATIONAL_MATCH_COMPLETED=10
local ENUM_CM_EVENT_MSG_POST_LOAD_PREPARE=29
'''
        checks = '''
for _,event in ipairs({26,68,80,26}) do FC26ExportAutoCapture_PostCareerModeEvent(nil,event) end
assert(reads==0 and updates==0)
FC26ExportAutoCapture_PostCareerModeEvent(nil,7)
FC26ExportAutoCapture_PostCareerModeEvent(nil,26)
assert(reads==0 and state.match_update_pending)
state.post_match_candidate_finalized=true
state.on_match_stats_hub_finish()
FC26ExportAutoCapture_PostCareerModeEvent(nil,26)
assert(reads==2 and updates==1)
'''
        result = subprocess.run([LUA, '-'], input=setup + dispatch + checks, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)

if __name__=='__main__':unittest.main()
