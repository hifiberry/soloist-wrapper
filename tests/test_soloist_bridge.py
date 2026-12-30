"""Translation tests for soloist-bridge.

PLAYBACK_STATE below is a REAL capture from `soloist ctl trace` against the
paired, logged-in daemon on the hardware test device (tannoy,
192.168.1.12), captured 2026-08-19 while a track sat paused. It is used
verbatim (only reformatted for readability) rather than the documentation's
hand-written example, per the spike note: "where a real capture disagrees
with the brief's fixture, the capture wins."

The other event shapes below (track_changed, playback_changed,
position_sync, queue_changed, options_changed) were NOT captured live in
this session -- the paired device sat paused and idle throughout, and
producing them organically would have needed either waiting on someone
else's Spotify session or sending it play/queue/shuffle commands, which
this task treats as out of bounds without saying so up front (only the
already-running `get_state` on connect and read-only `ctl` queries were
sent to the live daemon). Their fixtures below reuse the exact entity-
envelope shapes confirmed by the real PLAYBACK_STATE capture and by the
2026-08-19 spike notes (docs/superpowers/notes/2026-08-19-soloist-spike.md),
which already exercised the full event set once against this same device.
"""
import importlib.util
import pathlib

spec = importlib.util.spec_from_loader("soloist_bridge", loader=None)
bridge = importlib.util.module_from_spec(spec)
exec(pathlib.Path(__file__).parent.parent.joinpath("scripts/soloist-bridge").read_text(),
     bridge.__dict__)


# Real capture, `soloist ctl trace` on tannoy, 2026-08-19. Device was paused
# and idle -- status, position.speed=0 reflect that faithfully.
PLAYBACK_STATE = {
    "type": "playback_state",
    "status": "paused",
    "item": {
        "uri": "spotify:track:0jVo3e34A15l6MNu1O3cfa",
        "entity_type": "track",
        "decorations": {
            "identity": {"name": "Red Right Hand - 2011 Remaster"},
            "visual_identity": {"cover": [
                {"url": "https://i.scdn.co/image/ab67616d0000485199249d4ab96f4760017c40ae",
                 "size": "small"},
                {"url": "https://i.scdn.co/image/ab67616d00001e0299249d4ab96f4760017c40ae",
                 "size": "default"},
                {"url": "https://i.scdn.co/image/ab67616d0000b27399249d4ab96f4760017c40ae",
                 "size": "large"},
                {"url": "https://i.scdn.co/image/ab67616d0000b27399249d4ab96f4760017c40ae",
                 "size": "xlarge"},
            ]},
            "parent": {"entity": {
                "uri": "spotify:album:3OlT3zr0bvzYYg2Dwn6Fkx",
                "entity_type": "album",
                "decorations": {"identity": {"name": "Let Love In (2011 Remaster)"}},
            }},
            "creators": [
                {"entity": {
                    "uri": "spotify:artist:4UXJsSlnKd7ltsrHebV79Q",
                    "entity_type": "artist",
                    "decorations": {"identity": {"name": "Nick Cave & The Bad Seeds"}},
                }},
            ],
            "playback": {"duration_ms": 370573, "content_ratings": []},
        },
    },
    # Real capture: a populated context. Note the spike also observed
    # context can be `{"uri": ""}` when nothing is playing from a context --
    # song_from_item() never reads "context" at all, so that shape does not
    # affect the code under test either way.
    "context": {
        "uri": "spotify:playlist:37i9dQZF1E8RiNOwdmj9jd",
        "entity_type": "playlist",
        "decorations": {"identity": {"name": "Red Right Hand - 2011 Remaster Radio"}},
    },
    "position": {"position_ms": 310404, "timestamp_ms": 1787156496351, "speed": 0},
    "volume": 100,
    "is_active": True,
    "options": {
        "shuffle": False, "repeat": "off", "playback_speed": 1,
        # Real capture: "modes" carries an undocumented key. translate() and
        # song_from_item() never read "modes" or "available_actions", so
        # neither affects the code under test -- included here only so the
        # fixture is an honest, unmodified copy of the wire payload.
        "modes": {"context_enhancement": "NONE"},
    },
    "available_actions": {
        "add_to_queue": {}, "play": {}, "seek": {}, "seek_backward": {"step_ms": 15000},
        "seek_forward": {"step_ms": 15000}, "set_repeat": {}, "shuffle": {}, "skip_next": {},
        # Real capture notably has NO "skip_prev" key here, confirming the
        # spike's warning that available_actions is advisory and must never
        # be treated as a fixed/complete key set. Nothing in this module
        # reads available_actions at all, precisely to avoid that trap.
    },
}


def test_song_from_item_maps_all_fields():
    song = bridge.song_from_item(PLAYBACK_STATE["item"])
    assert song["title"] == "Red Right Hand - 2011 Remaster"
    assert song["artist"] == "Nick Cave & The Bad Seeds"
    assert song["album"] == "Let Love In (2011 Remaster)"
    assert song["duration"] == 370.573
    assert song["uri"] == "spotify:track:0jVo3e34A15l6MNu1O3cfa"
    # large and xlarge carry the identical URL in this real capture (the
    # spike noted this is common); xlarge still wins by COVER_SIZE_ORDER.
    assert song["cover_art_url"] == (
        "https://i.scdn.co/image/ab67616d0000b27399249d4ab96f4760017c40ae")


def test_song_from_item_tolerates_a_bare_entity():
    song = bridge.song_from_item({"uri": "spotify:track:x", "entity_type": "track"})
    assert song["title"] is None
    assert song["uri"] == "spotify:track:x"
    assert song["cover_art_url"] is None


def test_song_from_item_returns_none_for_no_item():
    assert bridge.song_from_item(None) is None


def test_best_cover_url_picks_the_largest_of_distinct_sizes():
    # The real PLAYBACK_STATE capture above has large == xlarge (same URL),
    # so it cannot by itself distinguish "picks the largest" from "picks
    # any of the top two". A synthetic fixture with four DISTINCT URLs
    # closes that gap (fix-round-1, Minor D).
    decorations = {"visual_identity": {"cover": [
        {"url": "https://example.com/small.jpg", "size": "small"},
        {"url": "https://example.com/default.jpg", "size": "default"},
        {"url": "https://example.com/large.jpg", "size": "large"},
        {"url": "https://example.com/xlarge.jpg", "size": "xlarge"},
    ]}}
    assert bridge.best_cover_url(decorations) == "https://example.com/xlarge.jpg"


def test_song_from_item_tolerates_explicit_nulls():
    # Real Soloist payloads have been observed to carry an explicit JSON
    # null for a key that is present but not populated (fix-round-1,
    # Important A/the reviewer's "playback": null repro). `.get(key, {})`
    # would raise on this -- only `.get(key) or {}` tolerates it -- because
    # the default in `.get(key, {})` only applies when the key is MISSING,
    # not when it is present with value None.
    item = {
        "uri": "spotify:track:nulltest",
        "decorations": {
            "identity": {"name": "Null Test"},
            "playback": None,
            "visual_identity": None,
            "parent": None,
            "creators": [None, {"entity": {"decorations": {"identity": {"name": "A"}}}}],
        },
    }
    song = bridge.song_from_item(item)
    assert song["title"] == "Null Test"
    assert song["duration"] is None
    assert song["cover_art_url"] is None
    assert song["album"] is None
    assert song["artist"] == "A"


def test_playback_state_expands_to_several_acr_events():
    events = bridge.translate(PLAYBACK_STATE)
    kinds = [e["type"] for e in events]
    assert "song_changed" in kinds
    assert "state_changed" in kinds
    assert "position_changed" in kinds
    assert "shuffle_changed" in kinds
    assert "loop_mode_changed" in kinds
    # Volume is never translated: audiocontrol's volume is global, not a
    # property of a player. VolumeLink handles it.
    assert "volume_changed" not in kinds
    assert not any(k.startswith("volume") for k in kinds)

    state = next(e for e in events if e["type"] == "state_changed")
    assert state["state"] == "paused"
    position = next(e for e in events if e["type"] == "position_changed")
    assert position["position"] == 310.404


def test_playback_changed_maps_status():
    assert bridge.translate({"type": "playback_changed", "status": "paused"}) == [
        {"type": "state_changed", "state": "paused"}
    ]


def test_position_sync_converts_to_seconds():
    events = bridge.translate({
        "type": "position_sync",
        "position": {"position_ms": 90500, "timestamp_ms": 1, "speed": 1.0},
    })
    assert events == [{"type": "position_changed", "position": 90.5}]


def test_repeat_modes_map_to_acr_loop_modes():
    assert bridge.loop_mode_from_repeat("off") == "none"
    assert bridge.loop_mode_from_repeat("track") == "track"
    assert bridge.loop_mode_from_repeat("context") == "playlist"
    assert bridge.loop_mode_from_repeat("something-new") == "none"


def test_queue_changed_maps_upcoming_only():
    events = bridge.translate({
        "type": "queue_changed",
        "previous": [{"uid": "a", "item": {
            "decorations": {"identity": {"name": "Played Already"}}}}],
        "upcoming": [
            {"uid": "b", "source": "queue", "item": {
                "uri": "spotify:track:next",
                "decorations": {
                    "identity": {"name": "Next Song"},
                    "creators": [{"entity": {"decorations": {"identity": {"name": "A"}}}}],
                }}},
        ],
    })
    assert len(events) == 1
    queue = events[0]
    assert queue["type"] == "queue_changed"
    assert len(queue["queue"]) == 1
    assert queue["queue"][0]["title"] == "Next Song"
    assert queue["queue"][0]["artist"] == "A"
    assert queue["queue"][0]["uri"] == "spotify:track:next"


def test_volume_changed_is_not_a_player_event():
    # audiocontrol's volume is global, so this goes to VolumeLink instead.
    assert bridge.translate({"type": "volume_changed", "volume": 40}) == []


def test_unknown_event_produces_nothing():
    assert bridge.translate({"type": "something_unheard_of"}) == []


def test_error_event_produces_nothing():
    assert bridge.translate({"type": "error", "message": "boom"}) == []


def test_command_translation_covers_the_acr_vocabulary():
    assert bridge.soloist_command({"command": "play"}) == [{"type": "command", "command": "play"}]
    assert bridge.soloist_command({"command": "next"}) == [
        {"type": "command", "command": "skip_next"}]
    assert bridge.soloist_command({"command": "previous"}) == [
        {"type": "command", "command": "skip_prev"}]
    assert bridge.soloist_command({"command": "seek", "position": 12.5}) == [
        {"type": "command", "command": "seek", "position_ms": 12500}]
    assert bridge.soloist_command({"command": "set_shuffle", "shuffle": True}) == [
        {"type": "command", "command": "set_shuffle", "enabled": True}]


def test_no_command_ever_sets_volume():
    # audiocontrol never sends one player a volume command; only VolumeLink
    # sends set_volume.
    for command in ("play", "pause", "stop", "next", "previous", "set_shuffle",
                     "set_loop_mode", "seek", "set_volume", "volume"):
        for message in bridge.soloist_command({"command": command, "position": 1,
                                                "shuffle": True, "loop_mode": "song",
                                                "volume": 50}):
            assert message["command"] != "set_volume"


def test_set_volume_command_is_explicitly_ignored():
    # fix-round-1, Minor C: the sweep above never exercises the
    # "set_volume"/"volume"/unknown branches, since soloist_command()
    # emits nothing for them and the inner loop body never runs -- so
    # those cases were previously untested despite being iterated over.
    # Make the intent explicit.
    assert bridge.soloist_command({"command": "set_volume", "volume": 50}) == []
    assert bridge.soloist_command({"command": "volume", "volume": 50}) == []


def test_stop_pauses_and_releases_the_device():
    # Soloist has no stop; pausing and deactivating is the graceful equivalent
    # of librespot's kill-the-unit behaviour, and keeps the device visible.
    assert bridge.soloist_command({"command": "stop"}) == [
        {"type": "command", "command": "pause"},
        {"type": "command", "command": "deactivate"},
    ]


def test_loop_mode_maps_to_the_right_repeat_command():
    assert bridge.soloist_command({"command": "set_loop_mode", "loop_mode": "song"}) == [
        {"type": "command", "command": "set_repeat_track", "enabled": True}]
    assert bridge.soloist_command({"command": "set_loop_mode", "loop_mode": "playlist"}) == [
        {"type": "command", "command": "set_repeat_context", "enabled": True}]
    assert bridge.soloist_command({"command": "set_loop_mode", "loop_mode": "no"}) == [
        {"type": "command", "command": "set_repeat_track", "enabled": False},
        {"type": "command", "command": "set_repeat_context", "enabled": False}]


def test_loop_mode_accepts_track_as_a_song_alias():
    # fix-round-1, Minor B: loop_mode_from_repeat() (our own outbound
    # translation) emits "track", matching ACR's documented
    # none|song|track|playlist vocabulary, so a caller echoing that value
    # back must round-trip to the same command as "song".
    assert bridge.soloist_command({"command": "set_loop_mode", "loop_mode": "track"}) == [
        {"type": "command", "command": "set_repeat_track", "enabled": True}]


def test_unknown_command_is_ignored():
    assert bridge.soloist_command({"command": "teleport"}) == []


# -- inactive-device gating ----------------------------------------------
#
# Soloist reports the Spotify account's Connect state, so with playback on a
# phone it still says "playing". Forwarding that made audiocontrol stop every
# other player (e.g. an AirPlay session from that same phone).

class FakePoster:
    def __init__(self):
        self.events = []

    def submit(self, event):
        self.events.append(event)


def _connection(active):
    poster = FakePoster()
    conn = bridge.SoloistConnection(poster)
    conn.is_active = active
    conn.sent = []
    conn.send = lambda message: conn.sent.append(message) or True
    return conn, poster


def _states(poster):
    return [e["state"] for e in poster.events if e["type"] == "state_changed"]


def test_inactive_device_never_reports_playing():
    conn, poster = _connection(active=False)
    conn._handle_event({"type": "playback_changed", "status": "playing"})
    conn._handle_event(dict(PLAYBACK_STATE, status="playing"))
    assert _states(poster) == ["paused", "paused"]


def test_active_device_reports_playing():
    conn, poster = _connection(active=True)
    conn._handle_event({"type": "playback_changed", "status": "playing"})
    assert _states(poster) == ["playing"]


def test_inactive_device_still_forwards_metadata():
    conn, poster = _connection(active=False)
    conn._handle_event(dict(PLAYBACK_STATE, status="playing"))
    assert any(e["type"] == "song_changed" for e in poster.events)


def test_becoming_active_requests_fresh_state():
    conn, poster = _connection(active=False)
    conn._handle_event({"type": "device_changed", "is_active": True,
                        "device_name": "tannoy"})
    assert conn.sent == [{"type": "command", "command": "get_state"}]
    assert _states(poster) == []


def test_becoming_inactive_reports_paused():
    conn, poster = _connection(active=True)
    conn._handle_event({"type": "device_changed", "is_active": False,
                        "device_name": "tannoy"})
    assert _states(poster) == ["paused"]
    assert conn.sent == []


def test_unchanged_activity_sends_nothing_extra():
    conn, poster = _connection(active=True)
    conn._handle_event({"type": "auth_state", "logged_in": True,
                        "is_active": True, "device_name": "tannoy"})
    assert conn.sent == [] and _states(poster) == []


# -- volume sync ----------------------------------------------------------
#
# Times are seconds. SETTLE is 1.0, so "later" below is always past it.

def _linked(level=30):
    """A VolumeSync with both sides at `level`, some time after the start."""
    sync = bridge.VolumeSync()
    assert sync.device_report(level, 0) == []
    assert sync.link(0) == [("soloist", level), ("ask", None)]
    sync.soloist_state(level)
    assert sync.poll(1.0) == []
    assert sync.next_deadline() is None
    return sync


def test_device_volume_wins_when_the_link_starts():
    # Soloist's own default is 40 and a stored value can be anything: until it
    # has taken over the device volume, nothing it says may reach the speaker.
    sync = bridge.VolumeSync()
    sync.device_report(20.1, 0)
    assert sync.link(0) == [("soloist", 20), ("ask", None)]
    assert sync.soloist_report(100, 0.1) == []
    sync.soloist_state(100)
    assert sync.poll(1.0) == [("soloist", 20), ("ask", None)]
    assert sync.soloist_report(100, 1.1) == []
    assert sync.soloist_report(20, 1.2) == []
    sync.soloist_state(20)
    assert sync.soloist_report(25, 1.3) == [("device", 25)]


def test_app_works_right_after_a_start_with_equal_volumes():
    # The usual start: start-soloist passes the device volume. Soloist does
    # not answer a set_volume to the volume it has; only its state confirms.
    sync = bridge.VolumeSync()
    sync.device_report(20, 0)
    sync.link(0)
    sync.soloist_state(20)
    assert sync.soloist_report(26, 0.2) == [("device", 26)]
    assert sync.soloist_report(20, 0.5) == [("device", 20)]


def test_link_waits_for_a_device_volume():
    sync = bridge.VolumeSync()
    assert sync.link(0) == []
    sync.soloist_state(100)
    assert sync.soloist_report(100, 0.1) == []
    assert sync.device_report(20, 0.2) == [("soloist", 20), ("ask", None)]


def test_unanswered_soloist_is_asked_again_with_growing_delay():
    sync = bridge.VolumeSync()
    sync.device_report(20, 0)
    sync.link(0)
    now, delays = 0, []
    for _ in range(8):
        delays.append(sync.next_deadline() - now)
        now = sync.next_deadline()
        assert sync.poll(now) == [("soloist", 20), ("ask", None)]
    assert delays == [1, 2, 4, 8, 16, 30, 30, 30]


def test_spotify_slider_moves_the_device_without_feedback():
    sync = _linked()
    assert sync.soloist_report(37, 2.0) == [("device", 37)]
    assert sync.soloist_report(44, 2.3) == [("device", 44)]
    # audiocontrol's reports arrive late and twice, 37 even after 44 was set.
    for value, now in ((37, 2.31), (44, 2.35), (37, 2.4), (44.3, 2.5)):
        assert sync.device_report(value, now) == []
    assert sync.poll(3.2) == []
    assert sync.poll(3.3) == []
    assert sync.next_deadline() is None


def test_device_change_moves_the_spotify_slider_without_feedback():
    sync = _linked()
    assert sync.device_report(40.4, 2.0) == [("soloist", 40)]
    assert sync.device_report(45.2, 2.1) == [("soloist", 45)]
    assert sync.soloist_report(40, 2.2) == []
    assert sync.soloist_report(45, 2.3) == []
    assert sync.poll(3.1) == []
    assert sync.next_deadline() is None


def test_answers_to_a_fast_device_change_are_not_app_changes():
    # audiocontrol delivers its events in batches, so several set_volume are
    # on their way before the first answer. The 20 in the middle looks like
    # the final value, and the 40 after it like a change made in the app.
    sync = _linked(80)
    for value in (40, 20, 40, 20):
        assert sync.device_report(value, 2.0) == [("soloist", value)]
    for value in (40, 20, 40, 20):
        assert sync.soloist_report(value, 2.1) == []
    assert sync.soloist_report(25, 2.2) == [("device", 25)]


def test_lost_answer_is_not_taken_for_a_later_app_change():
    sync = _linked(80)
    sync.device_report(40, 2.0)
    sync.device_report(20, 2.1)
    assert sync.soloist_report(20, 2.2) == []
    assert sync.poll(3.1) == []
    assert sync.soloist_report(40, 4.0) == [("device", 40)]


def test_app_change_to_a_volume_that_is_on_its_way():
    # The app moves to 23 just before Soloist gets 77 and 23. Its report looks
    # like the answer to the 23, but the 77 is still not a change in the app.
    sync = _linked()
    assert sync.device_report(77, 2.0) == [("soloist", 77)]
    assert sync.device_report(23, 2.0) == [("soloist", 23)]
    assert sync.soloist_report(23, 2.001) == []
    assert sync.soloist_report(77, 2.002) == []
    assert sync.soloist_report(23, 2.003) == [("device", 23)]


def test_start_is_repeated_until_the_state_confirms_it():
    sync = bridge.VolumeSync()
    sync.device_report(20, 0)
    sync.link(0)
    assert sync.soloist_report(20, 0.1) == []
    assert sync.poll(1.0) == [("soloist", 20), ("ask", None)]
    sync.soloist_state(20)
    assert sync.poll(3.0) == []
    assert sync.next_deadline() is None


def test_refused_set_volume_is_repeated():
    sync = _linked(80)
    assert sync.device_report(40, 2.0) == [("soloist", 40)]
    assert sync.poll(3.0) == [("soloist", 40)]
    assert sync.soloist_report(40, 3.1) == []
    assert sync.poll(5.0) == []
    assert sync.next_deadline() is None


def test_change_on_both_sides_at_once_ends_with_equal_volumes():
    # The app sends 35 while a set_volume 40 is on its way: the speaker goes
    # to 35, Soloist ends at 40, and the slider has to follow the speaker.
    sync = _linked()
    assert sync.device_report(40, 2.0) == [("soloist", 40)]
    assert sync.soloist_report(35, 2.001) == [("device", 35)]
    assert sync.soloist_report(40, 2.002) == []
    assert sync.device_report(35, 2.1) == []
    assert sync.poll(3.0) == [("soloist", 35)]
    assert sync.soloist_report(35, 3.01) == []


def test_outdated_device_volume_is_not_sent_to_spotify():
    # audiocontrol restarts at 80; the app then sets 20 before its events are
    # back. The slider must not return to 80: the next touch would be loud.
    sync = _linked(80)
    sync.device_unknown()
    assert sync.soloist_report(20, 2.0) == [("device", 20)]
    assert sync.poll(3.0) == []
    sync.unlink()
    assert sync.link(4.0) == []
    assert sync.device_report(20, 5.0) == [("soloist", 20), ("ask", None)]


def test_rounding_of_the_mixer_is_not_a_change():
    sync = _linked()
    assert sync.device_report(30.9, 2.0) == []
    assert sync.device_report(29.2, 2.1) == []


def test_mixer_with_coarse_steps_has_the_last_word():
    sync = _linked()
    assert sync.soloist_report(50, 2.0) == [("device", 50)]
    assert sync.device_report(53.3, 2.1) == []
    assert sync.poll(3.0) == [("soloist", 53)]
    assert sync.soloist_report(53, 3.1) == []
    assert sync.poll(4.0) == []
    assert sync.next_deadline() is None


def test_device_change_while_the_slider_settles_is_not_lost():
    sync = _linked()
    sync.soloist_report(50, 2.0)
    assert sync.device_report(50, 2.1) == []
    assert sync.device_report(35, 2.4) == []
    assert sync.poll(3.0) == [("soloist", 35)]


def test_failed_device_write_moves_the_slider_back():
    # The slider must show what the speaker does. audiocontrol reported 30
    # last, so after a write it never confirmed the slider returns to 30.
    sync = _linked()
    assert sync.soloist_report(50, 2.0) == [("device", 50)]
    assert sync.poll(3.0) == [("soloist", 30)]


def test_unlinked_soloist_never_changes_the_device():
    sync = _linked()
    sync.unlink()
    assert sync.soloist_report(100, 2.0) == []
    assert sync.device_report(45, 2.1) == []
    assert sync.next_deadline() is None
    # The change made in between is what the next link starts with.
    assert sync.link(5.0) == [("soloist", 45), ("ask", None)]
    assert sync.soloist_report(100, 5.1) == []


def test_unlink_during_a_pending_change_leaves_nothing_behind():
    sync = _linked()
    sync.soloist_report(50, 2.0)
    sync.unlink()
    assert sync.next_deadline() is None and sync.poll(9.0) == []
    sync.device_report(50, 2.1)
    assert sync.link(10.0) == [("soloist", 50), ("ask", None)]


class FakeVolumeLink:
    def __init__(self):
        self.calls = []

    def link(self):
        self.calls.append("link")

    def unlink(self):
        self.calls.append("unlink")

    def soloist_report(self, kind, percent):
        self.calls.append((kind, percent))


def test_volume_is_linked_only_while_this_device_is_active():
    # Soloist's events describe the account's Connect session (see above), so
    # the volume must not follow them while another device is playing.
    conn, _ = _connection(active=False)
    conn._volume = FakeVolumeLink()
    conn._handle_event({"type": "auth_state", "logged_in": True,
                        "is_active": False, "device_name": "tannoy"})
    conn._handle_event({"type": "volume_changed", "volume": 90})
    conn._handle_event({"type": "device_changed", "is_active": True,
                        "device_name": "tannoy"})
    conn._handle_event({"type": "volume_changed", "volume": 40})
    conn._handle_event(PLAYBACK_STATE)
    conn._handle_event({"type": "device_changed", "is_active": False,
                        "device_name": "tannoy"})
    conn._handle_event({"type": "volume_changed", "volume": 95})
    assert conn._volume.calls == ["link", ("volume_changed", 40),
                                  ("playback_state", 100), "unlink"]


def test_device_write_uses_the_volume_audiocontrol_answers(monkeypatch):
    # The event WebSocket can be down while the HTTP API works.
    sync = _linked(80)
    sync.device_unknown()
    sync.soloist_report(20, 2.0)
    link = bridge.VolumeLink(send=None)
    monkeypatch.setattr(bridge, "write_device_volume", lambda percent: 23.4)
    link._do(sync, "device", 20)
    assert sync.poll(3.0) == [("soloist", 23)]


def test_refused_device_write_is_survived(monkeypatch):
    def refuse(percent):
        raise RuntimeError("Volume control not available")
    monkeypatch.setattr(bridge, "write_device_volume", refuse)
    sync = _linked(30)
    sync.soloist_report(50, 2.0)
    bridge.VolumeLink(send=None)._do(sync, "device", 50)
    assert sync.poll(3.0) == [("soloist", 30)]


def _volume_link(monkeypatch, tmp_path, mode):
    monkeypatch.setattr(bridge, "VOLUME_MODE_FILE", tmp_path / "volume-mode")
    if mode is not None:
        (tmp_path / "volume-mode").write_text(mode + "\n")
    started = []
    monkeypatch.setattr(bridge.threading, "Thread", lambda target, daemon: type(
        "FakeThread", (), {"start": lambda self: started.append(target.__name__)})())
    return bridge.VolumeLink(send=None), started


def test_a_new_link_asks_soloist_for_its_state():
    sent = []
    link = bridge.VolumeLink(send=sent.append)
    sync = bridge.VolumeSync()
    sync.device_report(20, 0)
    for action, percent in link._decide(sync, ("link", None), 0):
        link._do(sync, action, percent)
    assert sent == [{"type": "command", "command": "set_volume", "volume": 20},
                    {"type": "command", "command": "get_state"}]


def test_software_mode_never_syncs(monkeypatch, tmp_path):
    # Soloist attenuates by itself there; syncing would attenuate twice.
    for mode in ("software", None):
        link, started = _volume_link(monkeypatch, tmp_path, mode)
        link.link()
        link.soloist_report("volume_changed", 40)
        link.unlink()
        assert started == [] and link._events.empty()


def test_passthrough_mode_starts_the_threads_once(monkeypatch, tmp_path):
    link, started = _volume_link(monkeypatch, tmp_path, "passthrough")
    link.link()
    link.link()
    link.soloist_report("volume_changed", None)
    assert started == ["_run", "_watch_device"]
    assert link._events.qsize() == 2
