#!/usr/bin/env python3
"""Checks for Imagine Kit that need no model and no network.

They run the real program with its stand-in engine, which draws a flat PNG in
place of a render, so every path around the model is exercised: planning a
request, the exact engine command, history, follow-ups, the web calls and the
command line. Run: python3 tests/test_kit.py
"""
import io
import json
import os
import pathlib
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

KIT = pathlib.Path(__file__).resolve().parents[1]
TMP = tempfile.mkdtemp(prefix="imagine-kit-test-")
os.environ.update(IMAGINE_KIT_FAKE="1", IMAGINE_KIT_NO_EXAMPLES="1", IMAGINE_KIT_DATA=TMP, IMAGINE_KIT_FAKE_STEP_S="0.01",
                  IMAGINE_KIT_FAKE_RAM_GB="64")
sys.path.insert(0, str(KIT))
import kit  # noqa: E402


def a_png(name="src.png", seed=7):
    path = pathlib.Path(TMP) / name
    kit.fake_png(path, seed, 320, 200)
    return path


class Planning(unittest.TestCase):
    def test_a_prompt_alone_is_a_new_image(self):
        p = kit.plan({"prompt": "a red bicycle"})
        self.assertEqual((p["mode"], p["sources"], p["width"], p["height"]), ("new", [], 1024, 1024))
        self.assertEqual(p["steps"], kit.MODELS["klein"]["steps"])

    def test_sources_make_it_an_edit_and_size_follows_the_source(self):
        p = kit.plan({"prompt": "make it blue", "sources": [str(a_png())]})
        self.assertEqual(p["mode"], "edit")
        self.assertEqual((p["width"], p["height"]), (1024, 640))

    def test_a_model_that_cannot_edit_starts_from_one_source(self):
        p = kit.plan({"prompt": "x", "model": "qwen", "sources": [str(a_png("a.png", 1)), str(a_png("b.png", 2))]})
        self.assertEqual((p["mode"], len(p["sources"])), ("start", 1))

    def test_an_empty_prompt_is_refused(self):
        with self.assertRaises(kit.KitError) as err:
            kit.plan({"prompt": "   "})
        self.assertEqual(err.exception.code, "empty_prompt")

    def test_quoted_words_get_more_steps_unless_steps_were_asked_for(self):
        self.assertEqual(kit.plan({"prompt": "a shop sign that reads \"OPEN\""})["steps"], 8)
        self.assertEqual(kit.plan({"prompt": "a shop sign that reads “OPEN”"})["steps"], 8)
        self.assertEqual(kit.plan({"prompt": "a shop sign"})["steps"], kit.MODELS["klein"]["steps"])
        self.assertEqual(kit.plan({"prompt": "a sign reading \"OPEN\"", "steps": 4})["steps"], 4)

    def test_options_out_of_range_are_refused_with_words(self):
        # Any caller can send these, not only the page, and 999 steps is most of an hour per image.
        for bad in ({"steps": 999}, {"steps": 0}, {"width": 100}, {"height": 4096}, {"seed": -5}, {"steps": "lots"}):
            with self.subTest(bad=bad):
                with self.assertRaises(kit.KitError) as err:
                    kit.plan(dict({"prompt": "a cat"}, **bad))
                self.assertEqual(err.exception.code, "bad_option")
        p = kit.plan({"prompt": "a cat", "steps": 60, "width": 256, "height": 2048, "seed": 1})
        self.assertEqual((p["steps"], p["width"], p["height"], p["seed"]), (60, 256, 2048, 1))

    def test_a_style_is_added_to_the_prompt_the_model_sees(self):
        p = kit.plan({"prompt": "a cat", "style": "watercolor"})
        self.assertIn("watercolour", p["full_prompt"])
        self.assertEqual(p["prompt"], "a cat")

    def test_a_rework_instruction_gets_no_style_sentence(self):
        p = kit.plan({"prompt": "make the jacket red", "style": "photo", "sources": [str(a_png())]})
        self.assertEqual((p["mode"], p["full_prompt"], p["style"]), ("edit", "make the jacket red", ""))

    def test_a_loose_start_still_takes_a_style(self):
        p = kit.plan({"prompt": "a cat", "style": "photo", "sources": [str(a_png())], "use": "start"})
        self.assertIn("photorealistic", p["full_prompt"])


class EngineCommand(unittest.TestCase):
    def test_an_edit_uses_the_edit_program_and_passes_every_source(self):
        a, b = str(a_png("a.png", 1)), str(a_png("b.png", 2))
        p = kit.plan({"prompt": "combine", "sources": [a, b], "seed": 5})
        cmd = kit.command(p, "/tmp/out.png")
        self.assertTrue(cmd[0].endswith("mflux-generate-flux2-edit"))
        at = cmd.index("--image-paths")
        self.assertEqual(len(cmd[at + 1:at + 3]), 2)
        self.assertIn("--mlx-cache-limit-gb", cmd)

    def test_a_loose_start_uses_strength_not_the_edit_program(self):
        p = kit.plan({"prompt": "x", "sources": [str(a_png())], "use": "start", "strength": 0.3})
        cmd = kit.command(p, "/tmp/out.png")
        self.assertTrue(cmd[0].endswith("mflux-generate-flux2"))
        self.assertEqual(cmd[cmd.index("--image-strength") + 1], "0.3")

    def test_guidance_is_sent_only_to_a_model_that_takes_it(self):
        self.assertNotIn("--guidance", kit.command(kit.plan({"prompt": "x"}), "/tmp/o.png"))
        self.assertIn("--guidance", kit.command(kit.plan({"prompt": "x", "model": "qwen"}), "/tmp/o.png"))


class RenderAndFollowUps(unittest.TestCase):
    def test_a_render_writes_a_file_and_a_full_record(self):
        e = kit.render(kit.plan({"prompt": "first", "seed": 11}))
        self.assertTrue(pathlib.Path(e["output"]).is_file())
        self.assertEqual(kit.get_entry(e["id"])["seed"], 11)

    def test_again_keeps_the_request_and_changes_the_seed(self):
        e = kit.render(kit.plan({"prompt": "again me", "seed": 21}))
        p = kit.plan(kit.follow_up("again", e["id"]))
        self.assertEqual(p["prompt"], "again me")
        self.assertNotEqual(p["seed"], 21)
        self.assertEqual((p["parent"], p["kind"]), (e["id"], "again"))

    def test_refine_keeps_the_seed_and_adds_to_the_prompt(self):
        e = kit.render(kit.plan({"prompt": "a house", "seed": 31}))
        p = kit.plan(kit.follow_up("refine", e["id"], "at night"))
        self.assertEqual((p["seed"], p["prompt"]), (31, "a house. at night"))

    def test_rework_uses_the_past_image_as_the_source(self):
        e = kit.render(kit.plan({"prompt": "a chair", "seed": 41}))
        p = kit.plan(kit.follow_up("rework", e["id"], "paint it green"))
        self.assertEqual((p["mode"], p["sources"], p["prompt"]), ("edit", [e["output"]], "paint it green"))

    def test_a_missing_model_is_refused_before_anything_runs(self):
        p = kit.plan({"prompt": "x"})
        old = kit.Settings.fake_missing
        kit.Settings.fake_missing = ["klein"]
        try:
            with self.assertRaises(kit.KitError) as err:
                kit.render(p)
            self.assertEqual(err.exception.code, "model_missing")
        finally:
            kit.Settings.fake_missing = old

    def test_delete_hides_the_image_and_keeps_the_file_in_trash(self):
        e = kit.render(kit.plan({"prompt": "delete me", "seed": 51}))
        kit.remove_entry(e["id"])
        self.assertNotIn(e["id"], [r["id"] for r in kit.read_history()])
        self.assertTrue((kit.TRASH / pathlib.Path(e["output"]).name).is_file())

    def test_a_render_keeps_its_details_in_a_file_beside_the_image(self):
        e = kit.render(kit.plan({"prompt": "with details", "seed": 61}))
        details = json.loads(kit.details_path(e["output"]).read_text())
        self.assertEqual((details["prompt"], details["seed"], details["id"]), ("with details", 61, e["id"]))
        self.assertNotIn("--metadata", kit.command(kit.plan({"prompt": "x"}), "/tmp/o.png"))

    def test_undo_puts_a_deleted_image_and_its_details_back(self):
        e = kit.render(kit.plan({"prompt": "bring me back", "seed": 81}))
        details = kit.details_path(e["output"])
        kit.remove_entry(e["id"])
        kit.restore_entry(e["id"])
        self.assertIn(e["id"], [r["id"] for r in kit.read_history()])
        self.assertTrue(pathlib.Path(e["output"]).is_file())
        self.assertTrue(details.is_file())
        self.assertFalse((kit.TRASH / pathlib.Path(e["output"]).name).exists())

    def test_undo_refuses_an_image_that_was_never_deleted(self):
        e = kit.render(kit.plan({"prompt": "still here", "seed": 82}))
        with self.assertRaises(kit.KitError) as err:
            kit.restore_entry(e["id"])
        self.assertEqual(err.exception.code, "not_deleted")

    def test_delete_takes_the_details_file_to_trash_with_the_image(self):
        e = kit.render(kit.plan({"prompt": "delete us both", "seed": 71}))
        details = kit.details_path(e["output"])
        kit.remove_entry(e["id"])
        self.assertFalse(details.exists())
        self.assertTrue((kit.TRASH / details.name).is_file())


class MachineAndEngines(unittest.TestCase):
    """The kit asks the machine what it can run, and hands each render to the model's engine."""

    def with_ram(self, gb):
        old = kit.Settings.fake_ram_gb
        kit.Settings.fake_ram_gb = gb
        self.addCleanup(setattr, kit.Settings, "fake_ram_gb", old)

    def test_a_large_machine_gets_the_full_tier(self):
        self.with_ram(64)
        m = kit.machine()
        self.assertEqual((m["tier"], m["ram_gb"]), ("full", 64))
        p = kit.plan({"prompt": "x"})
        self.assertEqual((p["quant"], p["low_ram"]), (8, False))

    def test_a_16_gb_machine_gets_the_tight_tier_and_a_lighter_load(self):
        self.with_ram(16)
        self.assertEqual(kit.machine()["tier"], "tight")
        p = kit.plan({"prompt": "x"})
        self.assertEqual((p["quant"], p["low_ram"]), (4, True))

    def test_a_machine_too_small_for_any_local_model_is_told_so(self):
        self.with_ram(8)
        m = kit.machine()
        self.assertEqual(m["tier"], "none")
        self.assertIn("8 GB", m["why"])

    def test_the_machine_report_names_its_system_and_memory_without_a_mac_only_tool(self):
        self.with_ram(0)                       # ask the real machine
        m = kit.machine()
        self.assertGreater(m["ram_gb"], 0)
        self.assertIn(m["os"], ("mac", "linux", "windows"))

    def test_a_render_is_handed_to_the_engine_its_model_names(self):
        calls = []

        class Stub:
            name = "a stand-in engine"

            def ready(self):
                return True, ""

            def run(self, p, out, on_step, should_stop):
                calls.append(p["prompt"])
                kit.fake_png(out, 1)

        kit.ENGINES["stub"] = Stub()
        kit.MODELS["stubby"] = dict(kit.MODELS["klein"], name="Stubby", engine="stub")
        self.addCleanup(kit.ENGINES.pop, "stub")
        self.addCleanup(kit.MODELS.pop, "stubby")
        e = kit.render(kit.plan({"prompt": "through the seam", "model": "stubby"}))
        self.assertEqual(calls, ["through the seam"])
        self.assertTrue(pathlib.Path(e["output"]).is_file())

    def test_an_engine_that_is_not_installed_refuses_with_its_own_fix(self):
        class Missing:
            name = "an absent engine"

            def ready(self):
                return False, "Install the absent engine."

            def run(self, *a):
                raise AssertionError("must not run")

        kit.ENGINES["missing"] = Missing()
        kit.MODELS["ghost"] = dict(kit.MODELS["klein"], name="Ghost", engine="missing")
        self.addCleanup(kit.ENGINES.pop, "missing")
        self.addCleanup(kit.MODELS.pop, "ghost")
        with self.assertRaises(kit.KitError) as err:
            kit.render(kit.plan({"prompt": "x", "model": "ghost"}))
        self.assertEqual((err.exception.code, err.exception.fix), ("not_installed", "Install the absent engine."))

    def test_a_small_graphics_card_gets_a_lighter_model_and_smaller_sources(self):
        self.assertEqual(kit.card_plan(24, 2), (16, 1024))
        self.assertEqual(kit.card_plan(16, 1), (4, 768))
        self.assertEqual(kit.card_plan(16, 2), (4, 512))
        self.assertIsNone(kit.card_plan(8, 0))

    def test_the_second_engine_says_what_card_it_needs_when_there_is_none(self):
        old = kit.machine
        kit.machine = lambda: {"os": "linux", "chip": "x86_64", "ram_gb": 32, "gpu_gb": 0, "tier": "full", "why": ""}
        self.addCleanup(setattr, kit, "machine", old)
        ok, fix = kit.ENGINES["diffusers"].ready()
        self.assertFalse(ok)
        self.assertIn("12 GB", fix)
        self.assertIn("./imagine servers", fix)

    def test_the_second_engine_hands_its_program_the_whole_job(self):
        seen = {}
        old_run, old_machine = kit.run_engine_process, kit.machine
        kit.run_engine_process = lambda cmd, p, out, on_step, should_stop: seen.update(cmd=cmd)
        kit.machine = lambda: {"os": "linux", "chip": "x86_64", "ram_gb": 32, "gpu_gb": 16, "tier": "full", "why": ""}
        self.addCleanup(setattr, kit, "run_engine_process", old_run)
        self.addCleanup(setattr, kit, "machine", old_machine)
        p = kit.plan({"prompt": "make it blue", "sources": [str(a_png())], "seed": 3})
        kit.ENGINES["diffusers"].run(p, "/tmp/o.png", None, None)
        job = json.loads(seen["cmd"][2])
        self.assertTrue(seen["cmd"][1].endswith("engine_diffusers.py"))
        self.assertEqual((job["bits"], job["ref_side"], job["seed"], len(job["sources"])), (4, 768, 3, 1))
        self.assertEqual(p["quant"], 4)

    def test_an_image_size_is_read_without_a_mac_only_tool(self):
        self.assertEqual(kit.image_size(a_png("sized.png", 9)), (320, 200))


try:
    from PIL import Image
except ImportError:
    Image = None


class HiDream(unittest.TestCase):
    """The optional slow model: its own environment, the generator script from its download, the seed last."""

    def test_the_command_runs_the_script_from_the_download_with_the_seed_last(self):
        p = kit.plan({"prompt": "five red circles", "model": "hidream", "seed": 7})
        self.assertEqual((p["steps"], p["model"]), (28, "hidream"))
        cmd = kit.HiDreamEngine().command(p, pathlib.Path("/tmp/out.png"), pathlib.Path("/snap"))
        self.assertTrue(cmd[1].endswith("scripts/hidream_o1/generate_hidream_o1_mlx.py"))
        self.assertEqual(cmd[-2:], ["--seed", "7"])
        self.assertEqual(cmd[cmd.index("--num-inference-steps") + 1], "28")
        self.assertEqual(cmd[cmd.index("--model-path") + 1], "/snap")

    def test_without_its_environment_it_names_the_install_step(self):
        from unittest import mock
        engine = kit.HiDreamEngine()
        with mock.patch.object(kit.HiDreamEngine, "python", pathlib.Path("/no/such/python")), \
                mock.patch.object(kit, "machine", return_value={"chip": "apple"}):
            ok, fix = engine.ready()
        self.assertEqual((ok, fix), (False, "Run: ./install.sh --hidream"))

    def test_it_draws_through_the_kit_and_is_checked_like_any_model(self):
        e = kit.render(kit.plan({"prompt": "five red circles on white", "model": "hidream", "seed": 8}))
        self.assertEqual(e["model"], "hidream")
        self.assertIn("checks", e)


class CloudModels(unittest.TestCase):
    """Two models run at a company. They need its key, and the kit says plainly where a request goes."""

    def test_a_cloud_model_says_where_it_runs_and_where_to_get_a_key(self):
        s = kit.model_status("gemini")
        self.assertEqual((s["cloud"], s["who"]), ("gemini", "Google"))
        self.assertIn("sent there", s["blurb"])
        self.assertTrue(s["key_page"].startswith("https://"))

    def test_a_cloud_model_without_a_key_is_refused_with_the_way_to_get_one(self):
        old = kit.Settings.fake_missing
        kit.Settings.fake_missing = ["gpt"]
        self.addCleanup(setattr, kit.Settings, "fake_missing", old)
        with self.assertRaises(kit.KitError) as err:
            kit.render(kit.plan({"prompt": "x", "model": "gpt"}))
        self.assertEqual(err.exception.code, "needs_key")
        self.assertIn("platform.openai.com", err.exception.fix)

    def test_a_computer_that_cannot_run_a_model_is_not_offered_its_download(self):
        """A small graphics card: the local model is marked as unable to run, and a cloud model becomes the default."""
        old = kit.Settings.fake_no_engine
        kit.Settings.fake_no_engine = True
        self.addCleanup(setattr, kit.Settings, "fake_no_engine", old)
        s = kit.model_status("klein")
        self.assertFalse(s["engine_ok"])
        self.assertIn("12 GB", s["engine_fix"])
        self.assertEqual(kit.default_model(), "gemini")
        self.assertFalse(kit.app_state()["installed"])

    def test_a_saved_key_is_private_and_can_be_forgotten(self):
        kit.save_key("gemini", "  k" + "x" * 30 + " \n")
        self.addCleanup(kit.save_key, "gemini", "")
        if not os.environ.get("GEMINI_API_KEY"):
            self.assertEqual(kit.api_key("gemini"), "k" + "x" * 30)
        if os.name == "posix":
            self.assertEqual((kit.DATA / "keys.json").stat().st_mode & 0o777, 0o600)
        kit.save_key("gemini", "")
        self.assertNotIn("gemini", kit._saved_keys())

    def test_a_scrap_of_a_key_is_refused(self):
        with self.assertRaises(kit.KitError) as err:
            kit.save_key("openai", "sk-short")
        self.assertEqual(err.exception.code, "bad_key")

    def test_a_request_to_google_carries_the_prompt_and_every_source(self):
        p = kit.plan({"prompt": "combine these", "model": "gemini",
                      "sources": [str(a_png("g1.png", 1)), str(a_png("g2.png", 2))]})
        parts = kit.GeminiEngine().request(p)["contents"][0]["parts"]
        self.assertEqual(parts[0]["text"], "combine these")
        self.assertEqual([part["inline_data"]["mime_type"] for part in parts[1:]], ["image/png", "image/png"])

    def test_a_request_to_openai_sends_each_source_as_a_file(self):
        body, kind = kit.OpenAIEngine().form({"model": "m", "prompt": "make it blue"}, [str(a_png("o1.png", 3))])
        self.assertIn("multipart/form-data; boundary=", kind)
        self.assertIn(b'name="image[]"; filename="o1.png"', body)
        self.assertIn(b"make it blue", body)
        self.assertTrue(body.rstrip().endswith(b"--"))

    def test_the_newest_settled_image_model_is_picked_from_what_the_service_lists(self):
        kit._picked.clear()
        self.addCleanup(kit._picked.clear)
        got = kit.cloud_model("openai", lambda: ["gpt-image-1", "gpt-image-2", "gpt-image-3-preview"])
        self.assertEqual(got, "gpt-image-2")


class ThreadsQueueAndAreas(unittest.TestCase):
    """Images belong to threads, requests wait in a queue, and a change can be kept to a marked area."""

    def test_a_follow_up_stays_in_its_images_thread_and_a_new_request_starts_one(self):
        first = kit.render(kit.plan({"prompt": "thread root", "seed": 1}))
        again = kit.render(kit.plan(kit.follow_up("again", first["id"])))
        rework = kit.render(kit.plan(kit.follow_up("rework", again["id"], "greener")))
        other = kit.render(kit.plan({"prompt": "another idea", "seed": 2}))
        self.assertEqual({first["thread"], again["thread"], rework["thread"]}, {first["thread"]})
        self.assertNotEqual(other["thread"], first["thread"])

    def test_using_a_past_image_as_a_source_joins_its_thread(self):
        first = kit.render(kit.plan({"prompt": "a base", "seed": 3}))
        built = kit.render(kit.plan({"prompt": "add a hat", "sources": [f"#{first['id']}"]}))
        self.assertEqual((built["thread"], built["parent"]), (first["thread"], first["id"]))

    def test_an_image_made_before_threads_existed_is_grouped_with_its_parent(self):
        kit.render(kit.plan({"prompt": "so the history file exists", "seed": 9}))
        with open(kit.HISTORY, "a") as f:       # two rows as the first version of the kit wrote them: no thread
            f.write(json.dumps({"id": 9001, "prompt": "old root", "output": "/nowhere/a.png", "sources": [],
                                "parent": None}) + "\n")
            f.write(json.dumps({"id": 9002, "prompt": "old child", "output": "/nowhere/b.png", "sources": [],
                                "parent": 9001}) + "\n")
        rows = {r["id"]: r for r in kit.read_history()}
        self.assertEqual(rows[9002]["thread"], rows[9001]["thread"])
        self.assertTrue(rows[9001]["thread"])
        kit.remove_entry(9001)
        kit.remove_entry(9002)

    def test_requests_wait_in_line_and_each_finishes(self):
        queue = kit.Queue()
        jobs = [queue.add("render", f"job {n}", lambda step, stop, n=n: kit.render(kit.plan({"prompt": f"queued {n}"})))
                for n in range(3)]
        self.assertEqual(len({j["id"] for j in jobs}), 3)
        for _ in range(400):
            if all(j["state"] == "done" for j in jobs):
                break
            time.sleep(0.01)
        self.assertEqual([j["state"] for j in jobs], ["done"] * 3)
        self.assertEqual(len({j["entry"] for j in jobs}), 3)

    def test_a_waiting_request_can_be_taken_out_of_the_line(self):
        queue = kit.Queue()
        gate = threading.Event()
        first = queue.add("render", "slow", lambda step, stop: gate.wait(5) and {})
        second = queue.add("render", "never runs", lambda step, stop: self.fail("a removed job ran"))
        queue.stop(second["id"])
        gate.set()
        for _ in range(300):
            if first["state"] != "running" and first["state"] != "queued":
                break
            time.sleep(0.01)
        self.assertEqual(second["state"], "stopped")

    def test_the_line_has_a_limit(self):
        queue = kit.Queue()
        gate = threading.Event()
        self.addCleanup(gate.set)
        for n in range(kit.Queue.LIMIT):
            queue.add("render", str(n), lambda step, stop: gate.wait(5) and {})
        with self.assertRaises(kit.KitError) as err:
            queue.add("render", "one too many", lambda step, stop: {})
        self.assertEqual(err.exception.code, "queue_full")

    def test_a_marked_area_must_be_a_sensible_box_on_one_source(self):
        with self.assertRaises(kit.KitError) as err:
            kit.plan({"prompt": "x", "region": [0.1, 0.1, 0.5, 0.5]})
        self.assertEqual(err.exception.code, "region_needs_source")
        with self.assertRaises(kit.KitError) as err:
            kit.plan({"prompt": "x", "sources": [str(a_png())], "region": [0.9, 0.9, 0.5, 0.5]})
        self.assertEqual(err.exception.code, "bad_region")

    @unittest.skipIf(Image is None, "needs Pillow, which the kit's own environment has")
    def test_a_change_to_a_marked_area_leaves_every_other_pixel_alone(self):
        base = pathlib.Path(TMP) / "striped.png"
        im = Image.new("RGB", (640, 480))
        for x in range(640):
            for y in range(0, 480, 8):
                im.paste((x % 256, y % 256, 90), (x, y, x + 1, y + 8))
        im.save(base)
        e = kit.render(kit.plan({"prompt": "change this bit", "sources": [str(base)], "region": [0.25, 0.25, 0.25, 0.25],
                                 "seed": 8}))
        out, before = Image.open(e["output"]).convert("RGB"), Image.open(base).convert("RGB")
        self.assertEqual(out.size, before.size)
        self.assertEqual(e["region"], [0.25, 0.25, 0.25, 0.25])
        for point in ((5, 5), (630, 470), (40, 400), (600, 30)):            # well outside the box and its margin
            self.assertEqual(out.getpixel(point), before.getpixel(point), point)
        self.assertNotEqual(out.getpixel((240, 180)), before.getpixel((240, 180)))      # the middle of the box
        report = kit.check_change(e["id"])
        self.assertEqual(report["outside_changed_pct"], 0)
        self.assertGreater(report["inside_changed_pct"], 50)

    def test_a_thread_can_be_named(self):
        first = kit.render(kit.plan({"prompt": "name me", "seed": 4}))
        kit.name_thread(first["thread"], "Bicycle poster")
        self.assertEqual(kit.thread_names()[first["thread"]], "Bicycle poster")


try:
    import numpy  # noqa: F401
    import scipy  # noqa: F401
    HAS_CHECKS = Image is not None
except ImportError:
    HAS_CHECKS = False
if HAS_CHECKS:
    import checks as _checks
    # The finger counter is a 3.4 GB model; tests stand in for it, so they never depend on one being installed.
    _checks.SAM3_PYTHON = pathlib.Path(TMP) / "no-sam3" / "python"


class RequestChecks(unittest.TestCase):
    """The kit reads a request for what can be measured, and checks the picture against it."""

    def test_the_reader_finds_counts_and_quoted_words(self):
        import asks
        self.assertEqual(asks.read("Exactly five red circles on a plain white background."),
                         [{"type": "count", "n": 5, "noun": "circles", "color": "red"}])
        self.assertEqual(asks.read("8 green triangles in two rows of four, on white"),
                         [{"type": "count", "n": 8, "noun": "triangles", "color": "green"}])
        self.assertEqual([a["text"] for a in asks.read('A poster with the headline "LOCAL MODELS" and the subtitle '
                                                        '“run it yourself”')], ["LOCAL MODELS", "run it yourself"])

    def test_a_colour_that_names_a_new_thing_is_not_a_recolour(self):
        import asks
        box = [0.1, 0.1, 0.3, 0.3]
        for prompt in ("Make the dog wear a red collar", "change it so the cat holds a blue ball",
                       "Make the sky red and orange"):
            self.assertEqual([a for a in asks.read(prompt, "edit", box) if a["type"] == "recolour"], [], prompt)

    def test_a_recolour_asks_for_the_new_colour_not_the_old_one(self):
        import asks
        box = [0.1, 0.1, 0.3, 0.3]
        for prompt in ("change the red car to blue", "make the car blue", "paint the red car blue",
                       "turn the red car into a deep blue one", "recolour the red car to the blue"):
            got = [a for a in asks.read(prompt, "edit", box) if a["type"] == "recolour"]
            self.assertEqual([a["now"] for a in got], ["blue"], prompt)
        self.assertEqual(asks.read("make the mug white", "edit", box), [])

    def test_colourless_things_are_not_given_a_layout_check(self):
        import asks
        self.assertEqual([a for a in asks.read("a white cube on the left and a red sphere on the right")
                          if a["type"] == "layout"], [])
        self.assertEqual(asks.read("five black circles on white")[0]["color"], "black")    # counts still work

    def test_not_checked_names_people_and_skips_hand_drawn(self):
        for who in ("a girl on a swing", "a boy with a kite", "a crowd at a concert"):
            self.assertIn("faces", kit.not_checked({"prompt": who}), who)
        self.assertNotIn("hands", kit.not_checked({"prompt": "a hand-drawn map"}))
        self.assertIn("hands", kit.not_checked({"prompt": "two hands holding a cup"}))

    @unittest.skipUnless(HAS_CHECKS and shutil.which("tesseract"), "needs the checks and Tesseract")
    def test_tesseract_can_pass_a_picture_but_never_fail_one(self):
        import checks
        from PIL import ImageDraw, ImageFont
        im = Image.new("RGB", (900, 300), "white")
        font = ImageFont.load_default(size=110)
        ImageDraw.Draw(im).text((40, 80), "HELLO", fill="black", font=font)
        path = pathlib.Path(TMP) / "hello.png"
        im.save(path)
        os.environ["IMAGINE_KIT_OCR"] = "tesseract"
        try:
            good = checks.run({"type": "text", "text": "HELLO"}, str(path), {})
            wrong = checks.run({"type": "text", "text": "GOODBYE"}, str(path), {})
        finally:
            del os.environ["IMAGINE_KIT_OCR"]
        self.assertEqual((good["pass"], good["detail"]["reader"]), (True, "tesseract"))
        self.assertIsNone(wrong["pass"])
        self.assertIn("not counted as a fail", wrong["detail"]["why"])

    def test_one_hand_asks_for_five_digits_and_two_hands_do_not(self):
        import asks
        digits = lambda p, mode="new": [a for a in asks.read(p, mode) if a["type"] == "digits"]
        self.assertEqual(digits("A close-up of one open hand, palm out"), [{"type": "digits", "n": 5}])
        for prompt in ("two hands holding a cup", "two hands, the left hand open and the right hand closed",
                       "a hand-drawn map", "a clenched fist", "a gloved hand"):
            self.assertEqual(digits(prompt), [], prompt)
        self.assertEqual(digits("make the hand bigger", "edit"), [])

    def test_the_digit_check_is_a_vision_models_read_and_says_so(self):
        import checks
        from unittest import mock
        self.assertEqual(checks.LEVELS["digits"], "vlm")
        fake = mock.Mock(returncode=0, stdout='{"count": 6, "scores": [], "secs": 1}\n', stderr="")
        with mock.patch.object(checks, "SAM3_PYTHON", pathlib.Path(sys.executable)), \
                mock.patch.object(checks.subprocess, "run", return_value=fake):
            r = checks.run({"type": "digits", "n": 5}, "x.png", {})
        self.assertEqual((r["pass"], r["level"], r["detail"]["counted"]), (False, "vlm", 6))
        words = kit.ask_words("5 digits on the hand", "digits", r)
        self.assertIn("a vision model (SAM 3) counted 6. Not 5.", words)
        with mock.patch.object(checks, "SAM3_PYTHON", pathlib.Path("/no/such/python")):
            off = checks.run({"type": "digits", "n": 5}, "x.png", {})
        self.assertIsNone(off["pass"])
        self.assertIn("./install.sh --sam3", off["detail"]["why"])

    def test_parts_of_one_thing_and_layout_words_are_not_counted(self):
        import asks
        for prompt in ("one open hand, all five fingers spread apart, on a plain grey background",
                       "Five separate digits: a short thumb, then four fingers",
                       "a car with four red wheels on white", "two lines of black text", "it's John's car",
                       "a tree with 3 brown branches", "an old car with 2 yellow headlights", "nine black lives"):
            self.assertEqual([a for a in asks.read(prompt) if a["type"] == "count"], [], prompt)

    def test_a_count_with_no_colour_is_not_read_because_the_instrument_cannot_tell_things_apart(self):
        import asks
        for prompt in ("two kids playing with 3 balls", "a woman with two children", "five guys on white"):
            self.assertEqual(asks.read(prompt), [], prompt)

    def test_numbers_inside_quoted_words_and_quotes_for_tone_are_not_asks(self):
        import asks
        self.assertEqual(asks.read('a poster that says "5 red cats"'), [{"type": "text", "text": "5 red cats", "extra": 99}])
        self.assertEqual(asks.read('a "vintage" cozy cafe'), [])

    def test_a_sign_changed_from_one_word_to_another_asks_only_for_the_new_word(self):
        import asks
        self.assertEqual([a["text"] for a in asks.read("change the sign from 'OPEN' to 'CLOSED'", "edit")], ["CLOSED"])

    def test_words_to_be_taken_away_are_never_asked_for(self):
        import asks
        texts = lambda p, m="edit": [a["text"] for a in asks.read(p, m)]
        self.assertEqual(texts("Remove the word 'SALE' from the sign"), [])
        self.assertEqual(texts("Say 'CLOSED' instead of 'OPEN'"), ["CLOSED"])
        self.assertEqual(texts("Replace 'SALE' with 'NEW'"), ["NEW"])
        self.assertEqual(texts("Translate 'EXIT' into French"), [])
        self.assertEqual(texts("the sign reads 'OPEN', not 'CLOSED'", "new"), ["OPEN"])
        self.assertEqual(texts("change the text, replace 'SALE' with 'NEW'"), ["NEW"])
        self.assertEqual(texts("a cafe with 'warm' lighting", "new"), [])
        self.assertEqual(texts("a 'vintage' sign", "new"), [])

    def test_the_reader_finds_positions_and_edits(self):
        import asks
        self.assertEqual(asks.read("A blue circle above a red square, on white")[0]["rules"],
                         [["blue circle", "above", "red square"]])
        self.assertEqual(asks.read("a red square below a blue circle")[0]["rules"],
                         [["blue circle", "above", "red square"]])
        self.assertEqual(asks.read("a yellow star in the top left corner and a green square in the bottom-right corner")[0]
                         ["rules"], [["yellow star", "in", "top-left"], ["green square", "in", "bottom-right"]])
        self.assertEqual(asks.read("a red cube left of a red ball"), [])           # one colour: cannot tell apart
        box = [0.2, 0.2, 0.3, 0.3]
        self.assertEqual([a["type"] for a in asks.read("make the mug blue", "edit", box)], ["recolour"])
        self.assertEqual([a["type"] for a in asks.read("make the mug blue", "edit")], [])     # no marked area
        self.assertEqual([a["type"] for a in asks.read("remove the mug", "edit", box)], ["calm", "continuous"])
        self.assertEqual([a["type"] for a in asks.read("Make it night.", "edit")], ["local", "structure"])

    @unittest.skipUnless(HAS_CHECKS, "needs Pillow, numpy and scipy, which the kit's own environment has")
    def test_a_position_check_passes_the_right_layout_fails_the_wrong_one_and_its_json_parses(self):
        from PIL import ImageDraw

        def pair(left, right):
            def draw(im):
                d = ImageDraw.Draw(im)
                d.rectangle((60, 200, 160, 300), fill=left)
                d.rectangle((340, 200, 440, 300), fill=right)
            return draw
        red, blue = (220, 30, 30), (30, 60, 230)
        good = self._drawn("a red square left of a blue square", pair(red, blue))
        bad = self._drawn("a red square left of a blue square", pair(blue, red))
        self.assertEqual([a["pass"] for a in kit.check_asks(good["id"])], [True])
        self.assertEqual([a["pass"] for a in kit.check_asks(bad["id"])], [False])
        out = subprocess.run([sys.executable, str(KIT / "kit.py"), "check", str(good["id"]), "--json"],
                             capture_output=True, text=True, env=os.environ, timeout=60)
        self.assertEqual(json.loads(out.stdout)["asks"][0]["type"], "layout", out.stderr)

    @unittest.skipUnless(HAS_CHECKS, "needs Pillow, numpy and scipy, which the kit's own environment has")
    def test_a_recolour_to_the_colour_it_already_was_says_it_cannot_tell(self):
        from PIL import ImageDraw
        src = pathlib.Path(TMP) / "blue-mug.png"
        im = Image.new("RGB", (400, 300), "white")
        ImageDraw.Draw(im).rectangle((120, 90, 260, 220), fill=(30, 60, 230))
        im.save(src)
        e = kit.render(kit.plan({"prompt": "make the mug blue", "sources": [str(src)], "region": [0.25, 0.25, 0.5, 0.5],
                                 "seed": 4}))
        got = kit.check_asks(e["id"])
        self.assertEqual([(a["type"], a["pass"]) for a in got], [("recolour", None)])
        self.assertIn("blue already", got[0]["words"])
        grey = pathlib.Path(TMP) / "grey-mug.png"
        Image.new("RGB", (400, 300), (128, 128, 128)).save(grey)
        g = kit.render(kit.plan({"prompt": "make the mug blue", "sources": [str(grey)], "region": [0.25, 0.25, 0.5, 0.5],
                                 "seed": 5}))
        self.assertIn("no hue", kit.check_asks(g["id"])[0]["words"])

    def test_a_number_that_adds_to_what_is_there_is_not_a_total(self):
        import asks
        self.assertEqual(asks.read("five red circles. add two more red circles"), [])
        self.assertEqual(asks.read("five red circles and two blue squares"),
                         [{"type": "count", "n": 5, "noun": "circles", "color": "red"},
                          {"type": "count", "n": 2, "noun": "squares", "color": "blue"}])

    def test_a_refine_with_new_quoted_words_asks_only_for_them(self):
        first = kit.render(kit.plan({"prompt": 'a shop sign that reads "OPEN"', "seed": 11}))
        second = kit.render(kit.plan(kit.follow_up("refine", first["id"], 'Make the sign read "CLOSED"')))
        found = kit.check_asks(second["id"]) if HAS_CHECKS else None
        if found is not None:
            self.assertEqual([a["asked"] for a in found], ['the words "CLOSED"'])

    def test_a_refined_prompt_asks_for_its_newest_number(self):
        import asks
        self.assertEqual(asks.read("five red circles on white. Make it three red circles"),
                         [{"type": "count", "n": 3, "noun": "circles", "color": "red"}])

    def test_a_rework_is_not_counted_because_its_source_already_holds_things(self):
        import asks
        self.assertEqual(asks.read("add three red apples to the table", "edit"), [])

    def _drawn(self, prompt, draw):
        e = kit.render(kit.plan({"prompt": prompt, "seed": 3}))
        im = Image.new("RGB", (512, 512), "white")
        draw(im)
        im.save(e["output"])
        return e

    @unittest.skipUnless(HAS_CHECKS, "needs Pillow, numpy and scipy, which the kit's own environment has")
    def test_a_count_that_is_right_passes_and_one_that_is_off_says_what_it_counted(self):
        from PIL import ImageDraw

        def dots(n):
            return lambda im: [ImageDraw.Draw(im).ellipse((40 + 90 * i, 200, 100 + 90 * i, 260), fill=(220, 30, 30))
                               for i in range(n)]
        right = kit.check_asks(self._drawn("five red circles on white", dots(5))["id"])
        self.assertEqual([a["pass"] for a in right], [True])
        off = kit.check_asks(self._drawn("five red circles on white", dots(4))["id"])
        self.assertEqual(off[0]["pass"], False)
        self.assertIn("counted 4", off[0]["words"])

    @unittest.skipUnless(HAS_CHECKS, "needs Pillow, numpy and scipy, which the kit's own environment has")
    def test_a_busy_picture_cannot_be_counted_and_never_passes(self):
        import random
        rnd = random.Random(1)

        def noise(im):
            px = im.load()
            for x in range(512):
                for y in range(512):
                    px[x, y] = (rnd.randrange(256), rnd.randrange(256), rnd.randrange(256))
        found = kit.check_asks(self._drawn("three blue squares", noise)["id"])
        self.assertIsNone(found[0]["pass"])
        self.assertIn("cannot tell", found[0]["words"])

    @unittest.skipUnless(HAS_CHECKS, "needs Pillow, numpy and scipy, which the kit's own environment has")
    def test_a_check_is_kept_on_the_image_record(self):
        from PIL import ImageDraw
        e = self._drawn("three blue squares on white",
                        lambda im: [ImageDraw.Draw(im).rectangle((40 + 150 * i, 200, 120 + 150 * i, 280),
                                                                 fill=(30, 60, 230)) for i in range(3)])
        kit.check_asks(e["id"])
        self.assertEqual([(c["asked"], c["pass"]) for c in kit.get_entry(e["id"])["checks"]], [("3 blue squares", True)])

    def test_several_tries_end_with_what_passed_or_what_to_change(self):
        tried = lambda n, *found: {"id": n, "checks": list(found)}
        self.assertIn("Nothing in this request could be checked", kit.tries_summary([tried(1), tried(2)]))
        passed, failed = {"type": "count", "pass": True}, {"type": "count", "pass": False}
        unknown = {"type": "text", "pass": None, "words": "Asked for the words \"HI\": cannot tell."}
        self.assertEqual(kit.tries_summary([tried(1, failed), tried(2, passed), tried(5, passed, unknown)]),
                         "Passed every check: #2.")
        missed = kit.tries_summary([tried(3, failed), tried(4, dict(unknown, type="count"))])
        self.assertTrue(missed.startswith("None passed every check."))
        self.assertIn("spelled out", missed)
        self.assertIn("cannot tell", kit.tries_summary([tried(6, unknown)]))
        in_a_row = dict(tried(7, failed), prompt="five red balls in a row")
        self.assertEqual(kit.tries_summary([in_a_row]), "None passed every check.")

    @unittest.skipUnless(HAS_CHECKS, "needs Pillow, numpy and scipy, which the kit's own environment has")
    def test_gen_with_tries_checks_each_and_sums_up(self):
        out = subprocess.run([sys.executable, str(KIT / "kit.py"), "gen", "five red circles on white", "--tries", "3",
                              "--seed", "40"], capture_output=True, text=True, env=os.environ, timeout=120)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout.count("Asked for 5 red circles"), 3)
        self.assertIn("None passed every check.", out.stdout)       # the stand-in engine draws no circles

    def _edit_of_texture(self, draw_on, prompt="add a ball", region=(0.3, 0.25, 0.35, 0.4)):
        import random
        rnd = random.Random(2)
        scene = Image.new("RGB", (400, 300))
        px = scene.load()
        for x in range(400):
            for y in range(300):
                v = 110 + rnd.randrange(-40, 40)
                px[x, y] = (v, v - 10, v - 20)
        src = pathlib.Path(TMP) / f"texture-{rnd.random()}.png"
        scene.save(src)
        req = {"prompt": prompt, "sources": [str(src)], "seed": 6}
        if region:
            req["region"] = list(region)
        e = kit.render(kit.plan(req))
        out = scene.copy()
        draw_on(out)
        out.save(e["output"])
        return e

    @unittest.skipUnless(HAS_CHECKS, "needs Pillow, numpy and scipy, which the kit's own environment has")
    def test_a_smooth_thing_pasted_into_a_textured_photo_gets_a_note(self):
        from PIL import ImageDraw
        e = self._edit_of_texture(lambda im: ImageDraw.Draw(im).ellipse((150, 100, 230, 180), fill=(200, 40, 40)))
        notes = kit.check_notes(e["id"])
        self.assertEqual(len(notes), 1)
        self.assertIn("smoother", notes[0])

    @unittest.skipUnless(HAS_CHECKS, "needs Pillow, numpy and scipy, which the kit's own environment has")
    def test_an_added_thing_with_the_scenes_grain_gets_no_note(self):
        import random
        rnd = random.Random(9)

        def grainy_disc(im):
            px = im.load()
            for x in range(150, 231):
                for y in range(100, 181):
                    if (x - 190) ** 2 + (y - 140) ** 2 <= 40 ** 2:
                        v = rnd.randrange(-40, 40)
                        px[x, y] = (200 + v // 2, 40 + v, 40 + v)
        self.assertEqual(kit.check_notes(self._edit_of_texture(grainy_disc)["id"]), [])

    @unittest.skipUnless(HAS_CHECKS, "needs Pillow, numpy and scipy, which the kit's own environment has")
    def test_a_change_to_the_whole_picture_is_not_judged_as_an_added_thing(self):
        e = self._edit_of_texture(lambda im: im.paste((20, 20, 60), (0, 0, 400, 210)),   # 70%, texture left below
                                  region=(0, 0, 1, 0.7))
        self.assertEqual(kit.check_notes(e["id"]), [])

    @unittest.skipUnless(HAS_CHECKS, "needs Pillow, numpy and scipy, which the kit's own environment has")
    def test_an_edit_with_no_marked_area_gets_no_note_because_the_added_part_cannot_be_found(self):
        from PIL import ImageDraw
        e = self._edit_of_texture(lambda im: ImageDraw.Draw(im).ellipse((150, 100, 230, 180), fill=(200, 40, 40)),
                                  region=None)
        self.assertEqual(kit.check_notes(e["id"]), [])

    @unittest.skipUnless(HAS_CHECKS, "needs Pillow, numpy and scipy, which the kit's own environment has")
    def test_a_removal_is_not_judged_as_an_addition(self):
        from PIL import ImageDraw
        e = self._edit_of_texture(lambda im: ImageDraw.Draw(im).ellipse((150, 100, 230, 180), fill=(110, 100, 90)),
                                  prompt="remove the ball")
        self.assertEqual(kit.check_notes(e["id"]), [])

    def test_every_check_says_what_it_did_not_look_at(self):
        self.assertEqual(kit.not_checked({"prompt": "five red circles"}), ["how it looks"])
        self.assertEqual(kit.not_checked({"prompt": "make him smile", "style": ""}), ["how it looks", "faces"])
        self.assertEqual(kit.not_checked({"prompt": "an open hand", "style": "watercolor"}),
                         ["how it looks", "hands", "the style"])
        e = kit.render(kit.plan({"prompt": "a lighthouse", "seed": 8}))
        out = subprocess.run([sys.executable, str(KIT / "kit.py"), "check", str(e["id"])], capture_output=True,
                             text=True, env=os.environ, timeout=60)
        self.assertIn("Not checked: how it looks.", out.stdout, out.stderr)

    def test_a_new_image_has_no_notes(self):
        e = kit.render(kit.plan({"prompt": "a lighthouse", "seed": 7}))
        self.assertEqual(kit.check_notes(e["id"]), [])

    @unittest.skipUnless(HAS_CHECKS, "needs Pillow, numpy and scipy, which the kit's own environment has")
    def test_a_request_with_nothing_measurable_gives_no_checks(self):
        e = kit.render(kit.plan({"prompt": "a lighthouse on a cliff", "seed": 5}))
        self.assertEqual(kit.check_asks(e["id"]), [])


class CheckDoorAndFix(unittest.TestCase):
    """Every picture is checked when it is drawn, and a failed check leads to the next try."""

    def test_a_render_carries_its_checks_whichever_door_made_it(self):
        e = kit.render(kit.plan({"prompt": "five red circles on white", "seed": 61}))
        self.assertIn("checks", e)
        self.assertEqual(kit.get_entry(e["id"])["checks"], e["checks"])
        if HAS_CHECKS:
            self.assertEqual([c["asked"] for c in e["checks"]], ["5 red circles"])

    def test_again_and_refine_keep_a_marked_area(self):
        first = kit.render(kit.plan({"prompt": "add a ball", "sources": [str(a_png("area-src.png", 5))],
                                     "region": [0.1, 0.1, 0.3, 0.3], "seed": 62}))
        self.assertEqual(kit.follow_up("again", first["id"])["region"], [0.1, 0.1, 0.3, 0.3])
        self.assertEqual(kit.follow_up("refine", first["id"], "a red ball")["region"], [0.1, 0.1, 0.3, 0.3])
        self.assertIsNone(kit.follow_up("rework", first["id"], "make it blue")["region"])
        again = kit.render(kit.plan(kit.follow_up("again", first["id"])))
        self.assertEqual(again["region"], [0.1, 0.1, 0.3, 0.3])

    def test_fix_adds_an_arrangement_to_a_failed_count_and_refuses_when_nothing_failed(self):
        e = kit.render(kit.plan({"prompt": "five red circles on white", "seed": 63}))
        kit.update_entry(e["id"], checks=[{"asked": "5 red circles", "type": "count", "pass": False, "words": ""}])
        req = kit.fix_request(e["id"])
        self.assertEqual((req["kind"], req["parent"]), ("fix", e["id"]))
        self.assertTrue(req["prompt"].endswith("Arranged in one row, evenly spaced."), req["prompt"])
        row = kit.render(kit.plan({"prompt": "five red circles in one row on white", "seed": 64}))
        kit.update_entry(row["id"], checks=[{"asked": "5 red circles", "type": "count", "pass": False, "words": ""}])
        self.assertEqual(kit.fix_request(row["id"])["prompt"], "five red circles in one row on white")
        for checks in ([{"asked": "x", "type": "count", "pass": True, "words": ""}],
                       [{"asked": "x", "type": "text", "pass": None, "words": ""}]):
            kit.update_entry(row["id"], checks=checks)
            with self.assertRaises(kit.KitError) as err:
                kit.fix_request(row["id"])
            self.assertEqual(err.exception.code, "nothing_to_fix")

    def test_tries_stop_at_the_first_picture_that_passes(self):
        import contextlib
        import io
        from unittest import mock
        before = len(kit.read_history())
        with mock.patch.object(kit, "passed", side_effect=lambda e: True if e["seed"] == 66 else None), contextlib.redirect_stdout(io.StringIO()) as out:
            kit.cli(["gen", "five red circles on white", "--tries", "4", "--seed", "65"])
        self.assertEqual(len(kit.read_history()) - before, 2)
        self.assertIn("Stopped: #", out.getvalue())


class VerdictsAndDoctor(unittest.TestCase):
    """A person's verdict is kept on the image, and doctor proves the checks work on this computer."""

    def test_a_verdict_is_kept_and_a_pass_judged_bad_is_counted_as_a_miss(self):
        e = kit.render(kit.plan({"prompt": "a verdict test", "seed": 81}))
        kit.update_entry(e["id"], checks=[{"asked": "x", "type": "count", "pass": True, "words": ""}])
        got = kit.judge(e["id"], "bad", "  the  hands are wrong ")
        self.assertEqual((got["verdict"]["verdict"], got["verdict"]["why"]), ("bad", "the hands are wrong"))
        self.assertIn(e["id"], kit.verdict_tally()[e["model"]]["passed_but_bad"])
        with self.assertRaises(kit.KitError):
            kit.judge(e["id"], "meh")

    @unittest.skipUnless(HAS_CHECKS, "needs Pillow, numpy and scipy, which the kit's own environment has")
    def test_doctor_runs_each_check_on_its_example_and_they_pass(self):
        got = {kind: ok for kind, ok, _ in kit.checks_on_examples()}
        self.assertEqual((got.get("count"), got.get("layout")), (True, True))
        self.assertIn(got.get("text"), (True, None))        # None where mac-ocr is missing, never False

    def test_doctor_counts_a_crashing_check_as_broken(self):
        from unittest import mock
        import checks
        crashed = {"pass": None, "detail": {"why": "the check itself failed: boom", "crashed": True}}
        with mock.patch.object(checks, "run", return_value=crashed):
            rows = kit.checks_on_examples()
        self.assertTrue(rows and all(ok is False for _, ok, _ in rows))

    def test_a_verdict_on_an_image_never_checked_checks_it_first(self):
        e = kit.render(kit.plan({"prompt": "never checked", "seed": 82}))
        rows = [r for r in kit.read_history(include_deleted=True)]
        for r in rows:
            if r["id"] == e["id"]:
                r.pop("checks", None)
        kit.write_history(rows)
        kit.judge(e["id"], "bad", "x")
        self.assertIn("checks", kit.get_entry(e["id"]))

    def test_a_bad_tries_value_is_a_usage_error_not_a_crash(self):
        for args in (["fix", "1", "--tries"], ["recipe", "count", "--tries", "three"]):
            out = subprocess.run([sys.executable, str(KIT / "kit.py"), *args, "--json"], capture_output=True,
                                 text=True, env=os.environ, timeout=60)
            self.assertEqual(out.returncode, 2, (args, out.stderr))
            self.assertEqual(json.loads(out.stdout)["code"], "bad_usage")

    def test_doctor_reports_a_check_that_gets_its_example_wrong(self):
        from unittest import mock
        import checks
        with mock.patch.object(checks, "run", return_value={"pass": False, "detail": {"counted": 9}}):
            rows = kit.checks_on_examples()
        self.assertTrue(rows and all(ok is False for _, ok, _ in rows))


class Recipes(unittest.TestCase):
    """Ready-made requests with slots, which carry their own checks."""

    def test_every_shipped_recipe_fills_and_says_what_is_missing(self):
        got = kit.recipes()
        self.assertTrue({"count", "sign", "product", "recolour", "remove", "night"} <= set(got))
        with self.assertRaises(kit.KitError) as err:
            kit.recipe_request("recolour", {"thing": "mug"}, ["x.png"], [0, 0, 0.5, 0.5])
        self.assertEqual(err.exception.code, "recipe_slot")
        self.assertIn("colour", err.exception.message)
        for name, code in (("night", "recipe_source"), ("remove", "recipe_area")):
            with self.assertRaises(kit.KitError) as err:
                kit.recipe_request(name, {"thing": "cup"}, ["x.png"] if name == "remove" else [])
            self.assertEqual(err.exception.code, code)
        req = kit.recipe_request("sign", {"material": "metal", "words": "  OPEN   LATE "})
        self.assertIn('reads "OPEN LATE"', req["prompt"])

    def test_a_recipes_own_check_is_run_and_kept_through_follow_ups(self):
        e = kit.render(kit.plan(kit.recipe_request("product", {"thing": "red kettle"}) | {"seed": 91}))
        self.assertEqual((e["recipe"], e["asks"][0]["noun"]), ("product", "object"))
        if HAS_CHECKS:
            self.assertIn("1 object", [c["asked"] for c in e["checks"]])
        again = kit.follow_up("again", e["id"])
        self.assertEqual((again["recipe"], again["asks"]), ("product", e["asks"]))

    def test_the_count_recipe_checks_its_count_even_when_the_words_do_not_read_as_one(self):
        req = kit.recipe_request("count", {"n": "twenty", "colour": "Red", "things": "cat"})
        self.assertEqual(req["asks"], [{"type": "count", "n": 20, "noun": "cat", "color": "red"}])
        for bad in ({"n": "lots", "colour": "red", "things": "x"}, {"n": "5", "colour": "white", "things": "x"}):
            with self.assertRaises(kit.KitError) as err:
                kit.recipe_request("count", bad)
            self.assertEqual(err.exception.code, "recipe_slot")

    def test_a_rework_of_a_recipe_image_drops_the_recipes_checks(self):
        e = kit.render(kit.plan(kit.recipe_request("product", {"thing": "red kettle"}) | {"seed": 93}))
        rework = kit.follow_up("rework", e["id"], "add a second kettle")
        self.assertEqual((rework["recipe"], rework["asks"]), ("", []))

    def test_a_saved_recipe_keeps_its_size_and_guidance(self):
        e = kit.render(kit.plan({"prompt": "a tall poster", "width": 768, "height": 1344, "seed": 94}))
        kit.save_recipe(e["id"], "tall poster")
        req = kit.recipe_request("tall-poster", {})
        self.assertEqual((req["width"], req["height"]), (768, 1344))

    def test_a_request_can_be_saved_as_a_recipe_but_not_over_a_built_in_one(self):
        e = kit.render(kit.plan({"prompt": "a {curly} poster", "seed": 92}))
        kit.save_recipe(e["id"], "My Poster")
        r = kit.recipes()["my-poster"]
        self.assertEqual(kit.recipe_request("my-poster", {})["prompt"], "a {curly} poster")
        self.assertTrue(r["saved"])
        with self.assertRaises(kit.KitError) as err:
            kit.save_recipe(e["id"], "sign")
        self.assertEqual(err.exception.code, "recipe_exists")


class Workspaces(unittest.TestCase):
    """Separate collections of images: make, list, rename, switch and delete them."""

    def tearDown(self):
        kit.ws_use("default")

    def test_a_new_workspace_starts_empty_and_keeps_its_own_images(self):
        made = kit.render(kit.plan({"prompt": "made in default", "seed": 21}))
        kit.ws_new("Posters A")
        kit.ws_use("posters a")
        self.assertEqual(kit.read_history(), [])
        there = kit.render(kit.plan({"prompt": "made in posters", "seed": 22}))
        self.assertTrue(str(kit.ws_path("posters-a")) in there["output"])
        kit.ws_use("Default")
        self.assertIn(made["id"], [r["id"] for r in kit.read_history()])
        self.assertNotIn(there["id"], [r["id"] for r in kit.read_history()])

    def test_numbers_run_across_workspaces_so_an_old_number_never_finds_another_picture(self):
        first = kit.render(kit.plan({"prompt": "one", "seed": 23}))
        kit.ws_new("Numbers")
        kit.ws_use("Numbers")
        second = kit.render(kit.plan({"prompt": "two", "seed": 24}))
        self.assertGreater(second["id"], first["id"])
        with self.assertRaises(kit.KitError) as err:
            kit.get_entry(first["id"])
        self.assertEqual(err.exception.code, "no_such_image")

    def test_rename_changes_the_name_not_the_folder_and_names_stay_unique(self):
        kit.ws_new("Drafts")
        got = kit.ws_rename("drafts", "Final drafts")
        self.assertEqual((got["slug"], got["name"]), ("drafts", "Final drafts"))
        self.assertTrue(kit.ws_path("drafts").is_dir())
        with self.assertRaises(kit.KitError):
            kit.ws_new("final DRAFTS")
        with self.assertRaises(kit.KitError):
            kit.ws_rename("Final drafts", "Default")

    def test_delete_moves_the_folder_to_the_trash_and_spares_default_and_the_one_in_use(self):
        kit.ws_new("Throwaway")
        kit.ws_delete("Throwaway")
        self.assertFalse(kit.ws_path("throwaway").exists())
        self.assertTrue(any(p.name.startswith("throwaway-") for p in (kit.WS_DIR / ".trash").iterdir()))
        for name in ("Default",):
            with self.assertRaises(kit.KitError):
                kit.ws_delete(name)
        kit.ws_new("In use")
        kit.ws_use("In use")
        with self.assertRaises(kit.KitError) as err:
            kit.ws_delete("In use")
        self.assertEqual(err.exception.code, "cannot_delete")

    def test_switching_is_refused_while_something_waits_to_be_drawn(self):
        kit.ws_new("Busy")
        job = {"id": 999, "state": "queued"}
        kit.QUEUE.jobs.append(job)
        try:
            with self.assertRaises(kit.KitError) as err:
                kit.ws_use("Busy")
            self.assertEqual(err.exception.code, "busy")
            self.assertEqual(kit.WORKSPACE, "default")
        finally:
            kit.QUEUE.jobs.remove(job)

    def test_records_keep_paths_inside_the_workspace_relative_so_the_folder_can_move(self):
        e = kit.render(kit.plan({"prompt": "portable", "sources": [str(a_png("portable.png", 9))], "seed": 75}))
        raw = json.loads(kit.HISTORY.read_text().splitlines()[-1])
        self.assertFalse(pathlib.Path(raw["output"]).is_absolute(), raw["output"])
        self.assertFalse(any(pathlib.Path(src).is_absolute() for src in raw["sources"]))
        got = kit.get_entry(e["id"])
        self.assertTrue(pathlib.Path(got["output"]).is_absolute() and pathlib.Path(got["output"]).is_file())
        old = dict(raw, id=raw["id"] + 1000, output=got["output"])          # a record written before this change
        with open(kit.HISTORY, "a") as f:
            f.write(json.dumps(old) + "\n")
        self.assertEqual(kit.get_entry(old["id"])["output"], got["output"])

    def test_an_old_absolute_path_is_found_again_after_the_folder_moved(self):
        e = kit.render(kit.plan({"prompt": "moved", "seed": 76}))
        name = pathlib.Path(e["output"]).name
        rows = kit.read_history(include_deleted=True)
        stale = dict(next(r for r in rows if r["id"] == e["id"]), id=e["id"] + 2000,
                     output=f"/somewhere/that/moved/images/{name}")
        with open(kit.HISTORY, "a") as f:
            f.write(json.dumps(stale) + "\n")
        self.assertEqual(kit.get_entry(stale["id"])["output"], e["output"])

    def test_saved_keys_belong_to_the_computer_not_the_workspace(self):
        kit.save_key("gemini", "k" * 30)
        kit.ws_new("Keys")
        kit.ws_use("Keys")
        self.assertEqual(kit._saved_keys().get("gemini"), "k" * 30)
        kit.save_key("gemini", "")

    def test_one_command_can_run_in_another_workspace_without_switching(self):
        kit.ws_new("Side")
        env = dict(os.environ, IMAGINE_KIT_WORKSPACE="Side")
        out = subprocess.run([sys.executable, str(KIT / "kit.py"), "gen", "side job", "--seed", "25", "--json"],
                             capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn(str(kit.ws_path("side")), json.loads(out.stdout.splitlines()[-1])["output"])
        self.assertEqual(kit.ws_state()["current"], "default")

    def test_a_name_wins_over_a_renamed_workspaces_folder(self):
        old = kit.ws_new("Placards")["slug"]          # one word, so its folder is spelled like its name
        kit.ws_rename("Placards", "Hounds")
        new = kit.ws_new("Placards")["slug"]
        self.assertEqual((old, new), ("placards", "placards-2"))
        self.assertEqual(kit.ws_find("Placards"), new)
        self.assertEqual(kit.ws_find("Hounds"), old)
        self.assertEqual(kit.ws_delete("Placards")["slug"], new)
        self.assertTrue(kit.ws_path(old).is_dir())

    def test_a_deleted_workspaces_numbers_are_never_given_out_again(self):
        kit.ws_new("Gone soon")
        kit.ws_use("Gone soon")
        high = kit.render(kit.plan({"prompt": "in the doomed one", "seed": 71}))["id"]
        kit.ws_use("Default")
        kit.ws_delete("Gone soon")
        self.assertGreater(kit.render(kit.plan({"prompt": "after", "seed": 72}))["id"], high)

    def test_drawing_into_a_workspace_deleted_elsewhere_is_refused(self):
        kit.ws_new("Deleted elsewhere")
        kit.ws_use("Deleted elsewhere")
        state = kit.ws_state()
        state["names"].pop("deleted-elsewhere")
        kit.ws_save(state)                       # what another process's delete leaves behind
        with self.assertRaises(kit.KitError) as err:
            kit.render(kit.plan({"prompt": "orphan", "seed": 73}))
        self.assertEqual(err.exception.code, "workspace_gone")
        kit.ws_bind("default")

    def test_a_mistyped_workspace_for_one_command_stops_instead_of_drawing_in_default(self):
        before = len(kit.read_history())
        env = dict(os.environ, IMAGINE_KIT_WORKSPACE="No such place")
        out = subprocess.run([sys.executable, str(KIT / "kit.py"), "gen", "lost", "--seed", "74"],
                             capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual(out.returncode, 2, out.stderr)
        self.assertIn("No such place", out.stderr)
        self.assertEqual(len(kit.read_history()), before)

    def test_the_command_line_lists_makes_and_switches(self):
        run = lambda *a: subprocess.run([sys.executable, str(KIT / "kit.py"), "workspace", *a, "--json"],
                                        capture_output=True, text=True, env=os.environ, timeout=60)
        self.assertEqual(json.loads(run("new", "From", "the", "CLI").stdout)["name"], "From the CLI")
        names = [w["name"] for w in json.loads(run().stdout)]
        self.assertIn("From the CLI", names)
        self.assertEqual(json.loads(run("use", "From the CLI").stdout)["slug"], "from-the-cli")
        run("use", "Default")


class Examples(unittest.TestCase):
    """The built-in examples: real images a new workspace starts with, which cannot be deleted."""

    def setUp(self):
        self.slug = kit.ws_new(f"Examples {time.time_ns()}")["slug"]
        kit.seed_examples(self.slug)
        kit.ws_use(self.slug)

    def tearDown(self):
        kit.ws_use("default")

    def shown(self):
        return {r["example"]: r for r in kit.read_history() if r.get("example")}

    def test_a_workspace_gets_each_example_once(self):
        shipped = {e["key"] for e in json.loads((KIT / "examples" / "examples.json").read_text())["examples"]}
        self.assertEqual(set(self.shown()), shipped)
        self.assertEqual(kit.seed_examples(self.slug), 0)
        self.assertEqual(len(kit.read_history()), len(shipped))
        for r in self.shown().values():
            self.assertTrue(pathlib.Path(r["output"]).is_file())
            for src in r["sources"]:
                self.assertTrue(pathlib.Path(src).is_file())

    def test_an_example_cannot_be_deleted_one_at_a_time_or_with_its_thread(self):
        ex = self.shown()["count"]
        with self.assertRaises(kit.KitError) as err:
            kit.remove_entry(ex["id"])
        self.assertEqual(err.exception.code, "example_kept")
        self.assertTrue(pathlib.Path(ex["output"]).is_file())
        child = kit.render(kit.plan(kit.follow_up("again", ex["id"])))
        server = kit.ThreadingHTTPServer(("127.0.0.1", 0), kit.Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            req = urllib.request.Request(f"http://127.0.0.1:{server.server_address[1]}/api/thread/delete",
                                         data=json.dumps({"id": ex["thread"]}).encode())
            with urllib.request.urlopen(req, timeout=10) as r:
                got = json.loads(r.read())
        finally:
            server.shutdown()
            server.server_close()
        self.assertEqual((got["ids"], got["kept"]), ([child["id"]], [ex["id"]]))
        self.assertIn(ex["id"], [r["id"] for r in kit.read_history()])

    def test_an_example_reworks_with_the_model_this_computer_has(self):
        ex = self.shown()["area"]
        from unittest import mock
        real = kit.model_status
        no_klein = lambda m: dict(real(m), ready=False) if m == "klein" else real(m)
        with mock.patch.object(kit, "model_status", side_effect=no_klein), \
                mock.patch.object(kit, "default_model", return_value="gemini"):
            self.assertEqual(kit.follow_up("rework", ex["id"], "make it blue")["model"], "gemini")
            again = kit.follow_up("again", ex["id"])
        self.assertEqual((again["model"], again["steps"]), ("gemini", None))

    def test_follow_ups_work_on_an_example_by_number(self):
        ex = self.shown()["layout"]
        got = kit.render(kit.plan(kit.follow_up("again", ex["id"])))
        self.assertEqual((got["parent"], got["thread"]), (ex["id"], ex["thread"]))
        self.assertNotIn("example", got)

    @unittest.skipUnless(HAS_CHECKS, "checks need numpy and scipy")
    def test_the_examples_pass_their_own_checks(self):
        shown = self.shown()
        counted = kit.check_asks(shown["count"]["id"])
        self.assertEqual([(a["type"], a["pass"]) for a in counted], [("count", True)])
        placed = kit.check_asks(shown["layout"]["id"])
        self.assertTrue(placed and all(a["pass"] for a in placed if a["type"] == "layout"), placed)
        change = kit.check_change(shown["area"]["id"])
        self.assertEqual(change["outside_changed_pct"], 0)

    def test_switched_off_examples_leave_a_new_workspace_empty(self):
        kit.ws_use("default")
        before = kit.Settings.no_examples
        kit.Settings.no_examples = True
        try:
            slug = kit.ws_new(f"Bare {time.time_ns()}")["slug"]
        finally:
            kit.Settings.no_examples = before
        self.assertEqual(kit.examples_in(slug), set())


class Prompts(unittest.TestCase):
    def test_the_template_keeps_the_idea_and_says_who_wrote_it(self):
        got = kit.improve_prompt("a fox")
        self.assertTrue(got["prompt"].startswith("a fox"))
        self.assertIn("template", got["by"])

    def test_an_edit_instruction_says_what_to_keep(self):
        self.assertIn("Keep everything else", kit.improve_prompt("make the hat red", editing=True)["prompt"])


class WebCalls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = kit.Server(("127.0.0.1", 0), kit.Handler)
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def call(self, path, body=None, raw=None, headers=None):
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        req = urllib.request.Request(self.base + path, data=data, headers=headers or {})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read()) if "json" in r.headers.get("Content-Type", "") else r.read()
        except urllib.error.HTTPError as err:
            return err.code, json.loads(err.read())

    def wait_done(self):
        for _ in range(300):
            job = self.call("/api/state")[1]["job"]
            if job and job["state"] != "running":
                return job
            time.sleep(0.02)
        self.fail("the job never finished")

    def test_the_page_is_served(self):
        status, body = self.call("/")
        self.assertEqual(status, 200)
        self.assertIn(b"Imagine Kit", body)

    def test_upload_then_generate_then_the_image_is_in_history(self):
        status, up = self.call("/api/upload", raw=a_png("up.png", 3).read_bytes(), headers={"X-Filename": "up.png"})
        self.assertEqual(status, 200)
        status, got = self.call("/api/generate", {"prompt": "from the web", "sources": [up["source"]]})
        self.assertEqual((status, got["plan"]["mode"]), (200, "edit"))
        job = self.wait_done()
        self.assertEqual(job["state"], "done")
        newest = self.call("/api/state")[1]["history"][0]
        self.assertEqual((newest["id"], newest["prompt"]), (job["entry"], "from the web"))
        self.assertEqual(self.call(newest["url"])[0], 200)
        self.assertEqual(self.call(newest["source_urls"][0])[0], 200)

    def test_a_file_that_is_not_an_image_is_refused(self):
        status, got = self.call("/api/upload", raw=b"hello", headers={"X-Filename": "notes.txt"})
        self.assertEqual((status, got["code"]), (400, "not_an_image"))

    def test_a_page_full_of_pictures_loses_none(self):
        busy = kit.Server(("127.0.0.1", 0), kit.Handler)       # takes no calls yet, as when they all come at once
        calls = []
        try:
            for _ in range(40):
                calls.append(socket.create_connection(busy.server_address, timeout=2))
        finally:
            for c in calls:
                c.close()
            busy.server_close()

    def test_a_thumbnail_is_small_and_the_picture_is_not(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow is not installed")
        big = io.BytesIO()
        Image.effect_noise((1200, 900), 80).convert("RGB").save(big, "PNG")
        url = self.call("/api/upload", raw=big.getvalue(), headers={"X-Filename": "big.png"})[1]["url"]
        full, small = self.call(url)[1], self.call(url + "?small")[1]
        self.assertEqual(Image.open(io.BytesIO(small)).size, (320, 240))
        self.assertGreater(len(full), 10 * len(small))

    def test_a_request_cannot_read_outside_the_image_folder(self):
        self.assertEqual(self.call("/img/..%2f..%2fkit.py")[0], 404)

    def test_a_request_from_another_host_name_is_refused(self):
        status, got = self.call("/api/generate", {"prompt": "x"}, headers={"Host": "evil.example"})
        self.assertEqual((status, got["code"]), (403, "forbidden"))

    def test_star_flips_and_delete_removes(self):
        self.call("/api/generate", {"prompt": "star me"})
        entry = self.wait_done()["entry"]
        self.assertTrue(self.call("/api/star", {"id": entry})[1]["star"])
        self.assertFalse(self.call("/api/star", {"id": entry})[1]["star"])
        self.call("/api/delete", {"id": entry})
        self.assertNotIn(entry, [r["id"] for r in self.call("/api/state")[1]["history"]])

    def test_deleting_a_thread_removes_its_images_and_no_others(self):
        self.call("/api/generate", {"prompt": "keep me"})
        keep = self.wait_done()["entry"]
        self.call("/api/generate", {"prompt": "drop me"})
        first = self.wait_done()["entry"]
        self.call("/api/generate", {"follow": "again", "id": first})
        second = self.wait_done()["entry"]
        rows = self.call("/api/state")[1]["history"]
        thread = next(r["thread"] for r in rows if r["id"] == first)
        self.assertEqual(thread, next(r["thread"] for r in rows if r["id"] == second))
        self.assertEqual(self.call("/api/thread/delete", {"id": thread})[1]["removed"], 2)
        left = [r["id"] for r in self.call("/api/state")[1]["history"]]
        self.assertIn(keep, left)
        self.assertNotIn(first, left)
        self.assertNotIn(second, left)

    def test_restore_takes_only_a_list_of_numbers(self):
        for bad in ({}, {"ids": "12"}, {"ids": 5}, {"ids": ["abc"]}, {"ids": []}):
            status, got = self.call("/api/restore", bad)
            self.assertEqual((status, got["code"]), (400, "bad_request"), bad)

    def test_restore_is_all_or_none(self):
        self.call("/api/generate", {"prompt": "pair one"})
        one = self.wait_done()["entry"]
        self.call("/api/generate", {"prompt": "pair two"})
        two = self.wait_done()["entry"]
        self.call("/api/delete", {"id": one})
        status, got = self.call("/api/restore", {"ids": [one, two]})        # two was never deleted
        self.assertEqual((status, got["code"]), (400, "not_deleted"))
        self.assertNotIn(one, [r["id"] for r in self.call("/api/state")[1]["history"]])
        row = next(r for r in kit.read_history(include_deleted=True) if r["id"] == one)
        self.assertTrue((kit.TRASH / pathlib.Path(row["output"]).name).is_file())
        self.assertTrue((kit.TRASH / kit.details_path(row["output"]).name).is_file())

    def test_a_deleted_thread_comes_back_whole_on_undo(self):
        self.call("/api/generate", {"prompt": "undo me"})
        first = self.wait_done()["entry"]
        self.call("/api/generate", {"follow": "again", "id": first})
        second = self.wait_done()["entry"]
        thread = next(r["thread"] for r in self.call("/api/state")[1]["history"] if r["id"] == first)
        gone = self.call("/api/thread/delete", {"id": thread})[1]
        self.assertEqual(sorted(gone["ids"]), sorted([first, second]))
        self.assertEqual(self.call("/api/restore", {"ids": gone["ids"]})[1]["restored"], 2)
        rows = self.call("/api/state")[1]["history"]
        self.assertEqual({r["thread"] for r in rows if r["id"] in (first, second)}, {thread})

    def test_a_thread_deleted_while_it_draws_does_not_come_back(self):
        self.call("/api/generate", {"prompt": "draw, then delete the thread"})
        first = self.wait_done()["entry"]
        thread = next(r["thread"] for r in self.call("/api/state")[1]["history"] if r["id"] == first)
        quick, kit.Settings.fake_step_s = kit.Settings.fake_step_s, 0.3      # slow enough to delete mid-render
        try:
            self.call("/api/generate", {"follow": "again", "id": first})
            self.call("/api/generate", {"follow": "again", "id": first})      # one drawing, one waiting its turn
            self.call("/api/thread/delete", {"id": thread})
            for _ in range(400):
                if not any(j["state"] in ("queued", "running") for j in self.call("/api/state")[1]["jobs"]):
                    break
                time.sleep(0.02)
            else:
                self.fail("the line never emptied")
        finally:
            kit.Settings.fake_step_s = quick
        self.assertEqual([r["id"] for r in self.call("/api/state")[1]["history"] if r["thread"] == thread], [])


class Install(unittest.TestCase):
    def test_the_installer_and_the_pin_list_name_the_same_engine_version(self):
        installer = (KIT / "install.sh").read_text()
        pins = (KIT / "constraints.txt").read_text()
        version = installer.split('MFLUX_VERSION="')[1].split('"')[0]
        self.assertIn(f"mflux=={version}\n", pins)
        self.assertIn("--constraint", installer)

    def test_the_pin_list_holds_the_package_that_once_broke_a_fresh_install(self):
        self.assertRegex((KIT / "constraints.txt").read_text(), r"(?m)^pillow==12\.")


class CommandLine(unittest.TestCase):
    def run_kit(self, *args):
        return subprocess.run([str(KIT / "imagine"), *args], capture_output=True, text=True, env=os.environ)

    def test_help_three_ways_is_the_same_and_starts_with_the_name(self):
        outs = [self.run_kit(flag).stdout for flag in ("-h", "--help", "help")]
        self.assertEqual(len(set(outs)), 1)
        self.assertTrue(outs[0].startswith("imagine \u00b7 "))
        self.assertLessEqual(len(outs[0].splitlines()), 40)

    def test_gen_prints_the_file_and_json_gives_the_record(self):
        r = self.run_kit("gen", "a cli image", "--seed", "77", "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)["seed"], 77)

    def test_a_refusal_is_json_with_a_stable_code_when_json_was_asked_for(self):
        r = self.run_kit("gen", "x", "--from", "/no/such/file.png", "--json")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(json.loads(r.stdout)["code"], "source_missing")

    def test_doctor_as_json_says_what_this_computer_can_use(self):
        got = json.loads(self.run_kit("doctor", "--json").stdout)
        self.assertTrue(got["can_draw"])
        self.assertIn(got["default_model"], [m["id"] for m in got["models"]])
        self.assertIn("tier", got["machine"])

    def test_an_area_on_the_command_line_must_be_four_numbers(self):
        r = self.run_kit("rework", "1", "greener", "--area", "0.2,0.2")
        self.assertEqual(r.returncode, 2)
        self.assertIn("left,top,width,height", r.stderr)

    def test_a_follow_up_can_name_the_machine_that_draws_it(self):
        self.run_kit("gen", "a base for a follow-up", "--seed", "5")
        newest = kit.read_history()[-1]["id"]
        r = self.run_kit("again", str(newest), "--on", "nowhere", "--json")
        self.assertEqual(json.loads(r.stdout)["code"], "no_such_server")

    def test_an_unknown_command_exits_2(self):
        self.assertEqual(self.run_kit("frobnicate").returncode, 2)

    def test_a_bad_size_exits_2_and_says_the_shape(self):
        r = self.run_kit("gen", "x", "--size", "big")
        self.assertEqual(r.returncode, 2)
        self.assertIn("WIDTHxHEIGHT", r.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=1)
